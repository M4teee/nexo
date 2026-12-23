"""Structured task contracts and scope checks for Git worktrees.

A contract declares which paths a task may change relative to a base commit.
``check_scope`` compares every change visible in the active checkout against
it: commits since the base, staged and unstaged edits, untracked files, and
ignored files that match forbidden rules.

Path rules are repository-relative and use ``/`` separators:

* ``src`` matches the path ``src`` and everything below it;
* ``src/`` matches only paths below the directory ``src``;
* ``*`` and ``?`` match within one path segment; ``**`` matches any number
  of segments; every other character, including ``[``, is literal;
* a rule that allows and ends in a pattern with text, such as ``src/*.py``,
  names files: a folder called ``src/x.py`` does not open what is inside it;
* rules that forbid or reserve ignore case and Unicode form, because on macOS
  ``secrets/a`` and ``Secrets/a`` are the same file.

Contracts must live outside the checkout being checked: a worker can edit
any file in its own checkout, so a contract found there is a violation.
"""

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from . import osfiles
from .checkouts import GIT_METADATA_NAMES, changed_paths, committed_paths, fold, open_checkouts, paths, without_explained
from .errors import ValidationError
from .paths import safe_relative
from .projects import discover_project, git, resolve_commit
from .transaction import atomic_write_new

RULE_FIELDS = ("allowed_paths", "forbidden_paths", "shared_files", "owned_shared_files", "allowed_metadata", "check_ignored_paths")
TEXT_LIST_FIELDS = ("deliverables", "verification", "completion_criteria", "allowed_git_metadata")
REQUIRED = ("schema_version", "objective", "base_revision", "git_metadata_hashes") + RULE_FIELDS[:4] + TEXT_LIST_FIELDS[:3]
METADATA_KEYS = ("common_config", "worktree_config", "info_exclude", "info_attributes", "hooks", "shallow", "repository")
LATER_METADATA_KEYS = {"info_attributes", "shallow", "repository"}  # older contracts do not have them: the file must not exist
_COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def _check_rule(rule):
    if not isinstance(rule, str) or not rule.strip() or rule != rule.strip() or "\\" in rule:
        raise ValidationError("Invalid path rule: {!r}".format(rule))
    body = rule[:-1] if rule.endswith("/") else rule
    if safe_relative(body).as_posix() != body:
        raise ValidationError("Path rule is not normalized: {!r}".format(rule))


def validate_contract(data, source_path=None):
    if not isinstance(data, dict):
        raise ValidationError("Task contract must be a JSON object.")
    errors = ["missing {}".format(field) for field in REQUIRED if field not in data]
    if "schema_version" in data and (type(data["schema_version"]) is not int or data["schema_version"] != 1):
        errors.append("schema_version must be 1")
    if not isinstance(data.get("objective"), str) or not data["objective"].strip():
        errors.append("objective must be a non-empty string")
    if not isinstance(data.get("base_revision"), str) or not _COMMIT_RE.match(data["base_revision"]):
        errors.append("base_revision must be a full lowercase commit id")
    for field in RULE_FIELDS + TEXT_LIST_FIELDS:
        value = data.get(field, [])
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            errors.append("{} must be a list of strings".format(field))
        elif field in RULE_FIELDS:
            for rule in value:
                try:
                    _check_rule(rule)
                except ValidationError as exc:
                    errors.append("{}: {}".format(field, exc))
    hashes = data.get("git_metadata_hashes")
    if not isinstance(hashes, dict) or set(hashes) | LATER_METADATA_KEYS != set(METADATA_KEYS) or any(value is not None and (not isinstance(value, str) or not _HASH_RE.match(value)) for value in hashes.values()):
        errors.append("git_metadata_hashes must map {} to SHA-256 hashes or null".format(", ".join(METADATA_KEYS)))
    allowed = data.get("allowed_git_metadata", [])
    if isinstance(allowed, list) and any(key not in METADATA_KEYS for key in allowed if isinstance(key, str)):
        errors.append("allowed_git_metadata may only contain {}".format(", ".join(METADATA_KEYS)))
    if errors:
        raise ValidationError("Invalid task contract: " + "; ".join(errors))
    contract = dict(data)
    for field in RULE_FIELDS + TEXT_LIST_FIELDS:
        contract.setdefault(field, [])
    contract["_source"] = source_path
    return contract


def load_contract(path):
    source = Path(path).expanduser().absolute()
    if source.is_symlink() or not source.is_file():
        raise ValidationError("Task contract must be an existing regular file: {}".format(source))
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValidationError("Could not read task contract JSON: {}".format(exc)) from exc
    return validate_contract(data, source)


def _compile_rule(body):
    segments = body.split("/")
    regex = ""
    for index, segment in enumerate(segments):
        last = index == len(segments) - 1
        if segment == "**":
            regex += ".*" if last else "(?:[^/]+/)*"
            continue
        regex += "".join("[^/]*" if char == "*" else "[^/]" if char == "?" else re.escape(char) for char in segment)
        if not last:
            regex += "/"
    return re.compile(regex, re.DOTALL)


def match_rule(path, rule, allows=False):
    """True when ``rule`` names ``path`` or one of its parent directories.

    ``allows`` is for rules that permit: they are read narrowly, the others widely (see the module's text)."""
    directory_only = rule.endswith("/")
    if not allows:
        path, rule = fold(path), fold(rule)
    pattern = _compile_rule(rule.rstrip("/"))
    parts = path.split("/")
    last = rule.rsplit("/", 1)[-1]
    names_files = allows and last.strip("*") and any(char in last for char in "*?")
    candidates = [] if names_files else ["/".join(parts[:end]) for end in range(1, len(parts))]
    if not directory_only:
        candidates.append(path)
    return any(pattern.fullmatch(candidate) for candidate in candidates)


def _matches_any(path, rules, allows=False):
    return any(match_rule(path, rule, allows) for rule in rules)


def _absolute(target):
    return target.startswith("/") or osfiles.WINDOWS and (target.startswith("\\") or target[1:2] == ":")


def _steps(target):
    """The components of a link's target, the last one first."""
    return (target.replace("\\", "/") if osfiles.WINDOWS else target).split("/")[::-1]


def _link_escapes(path, links, max_hops=40):
    """True when the symlink ``path`` resolves outside the repository, or inside a ``.git``.

    Resolution follows other symlinks of the same tree, so a chain such as
    ``x -> d/../..`` with ``d -> ..`` is caught. Absolute targets and chains
    longer than ``max_hops`` count as escapes (fail closed).
    """
    parts = path.split("/")[:-1]
    target = links[path]
    hops = 0
    if _absolute(target):
        return True
    pending = _steps(target)
    while pending:
        part = pending.pop()
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                return True
            parts.pop()
            continue
        if fold(part) == ".git":
            return True
        parts.append(part)
        current = "/".join(parts)
        if current in links:
            hops += 1
            target = links[current]
            if hops > max_hops or _absolute(target):
                return True
            parts.pop()
            pending.extend(_steps(target))
    return False


def object_replacements(checkouts):
    """Replace refs and grafts change what history Git shows; report them."""
    found = []
    for checkout in checkouts:
        if paths(checkout.folder, "for-each-ref", "--format=%(refname)%00", "refs/replace/"):
            found.append(checkout.prefix + ".git:refs/replace")
        if os.path.lexists(checkout.common_dir / "info" / "grafts"):
            found.append(checkout.prefix + ".git:info/grafts")
    return found


def _borrowed_git_folder(info):
    """Whether this checkout uses the Git data of another one of the repository, and so shows its commits."""
    git_file = info["active_root"] / ".git"
    for record in (info["common_dir"] / "worktrees").glob("*/gitdir"):
        named = record.parent / record.read_text(encoding="utf-8", errors="surrogateescape").strip()
        if named.exists() and named.samefile(git_file) and not record.parent.samefile(info["git_dir"]):
            return True
    return False


def ignored_paths(checkouts, rules):
    if not rules:
        return []
    found = [checkout.prefix + path for checkout in checkouts for path in checkout.ignored()]
    return sorted(path for path in found if _matches_any(path.rstrip("/"), rules))


def _content(path):
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ValidationError("Cannot read {}, which Git would use: {}.".format(path, exc.strerror)) from exc


def _file_hash(path):
    """Of the content, and of where it points if it is a link, which Git follows. None only when there is nothing there."""
    if not os.path.lexists(path):
        return None
    link = b"link:" + os.fsencode(os.readlink(path)) + b"\x00" if path.is_symlink() else b""
    return hashlib.sha256(link + (_content(path) if path.is_file() else b"not a file")).hexdigest()


def _config_file_hash(path):
    """The hash of a Git configuration file without the sections in which Git notes what a branch follows, if it is a remote
    configured there: ``git push -u`` and ``git worktree add`` write them."""
    if path.is_symlink() or not path.is_file():
        return _file_hash(path)
    raw = _content(path)
    remotes = b"|".join(re.escape(name) for name in re.findall(rb'(?m)^\[remote "([\w./-]+)"\]$', raw))
    followed = (rb'(?m)^\[branch "[^"\\\n]+"\]\n(?:\t(?:remote = (?:\.' + (b"|" + remotes if remotes else b"") +
                rb')|merge = (?:refs/heads/[^\s"\\#;]+|"refs/heads/[^"\\\n]+")|rebase = true|vscode-merge-base = [\w./+@-]+)\n)+(?=\[|\Z)')
    return hashlib.sha256(re.sub(followed, b"", raw)).hexdigest()


def _hooks_hash(directory):
    """One hash over hook names, executable bits, and contents (symlinks by target and content)."""
    if not directory.is_dir():
        return None
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            entry = b"link:" + _file_hash(path).encode()
        elif path.is_file():
            entry = b"file:%d:" % (path.stat().st_mode & 0o111) + hashlib.sha256(_content(path)).digest()
        else:
            continue
        digest.update(path.relative_to(directory).as_posix().encode("utf-8", "surrogateescape") + b"\x00" + entry + b"\x00")
    return digest.hexdigest()


def _ignore_and_attribute_files(root):
    """Those that the repository's configuration names."""
    values = [git(root, "config", "--local", "--includes", "--type=path", "-z", "--get-all", key, check=False).stdout  # unset: exit 1
              for key in ("core.excludesFile", "core.attributesFile")]
    return {(root / value).resolve() for value in "".join(values).split("\0") if value}


def _named_by_config(root, common_dir):
    """The files that a repository's own configuration brings in: ``include.path``, ignore rules and attributes."""
    found = set()
    for entry in paths(root, "config", "--local", "--list", "--includes", "--show-origin", "--name-only", "-z")[::2]:
        origin = entry.partition("file:")[2]
        if origin:
            found.add((root / origin).resolve())
    found.update(_ignore_and_attribute_files(root))
    found.discard((common_dir / "config").resolve())
    return sorted(path for path in found if _inside(root, path) is None or _inside(common_dir, path) is not None)


def _hooks_folder(folder):
    return Path(git(folder, "rev-parse", "--path-format=absolute", "--git-path", "hooks").stdout.rstrip("\n"))


def _config_hash(info, checkouts):
    """The repository's configuration, the files it names and, when it has submodules, theirs."""
    common_dir = info["common_dir"]
    own = _config_file_hash(common_dir / "config")
    inner = [checkout for checkout in checkouts if checkout.prefix]
    hooks = {checkout.git_dir: _hooks_folder(checkout.folder) for checkout in inner}
    # those checked out, wherever they keep it, and those stored in the repository
    folders = {path.parent.resolve() for base in (common_dir, info["git_dir"]) for path in (base / "modules").rglob("HEAD")
               if (path.parent / "config").is_file()} | set(hooks)
    listing = [own] + [[_inside(common_dir, folder) or str(folder), _hooks_hash(hooks.get(folder, folder / "hooks")), _config_file_hash(folder / "config")] +
                       [_file_hash(folder / name) for name in ("commondir", "config.worktree", "info/attributes", "info/exclude", "shallow")]
                       for folder in sorted(folders)]
    named = {path for checkout in checkouts for path in _named_by_config(checkout.folder, checkout.common_dir)}
    listing += [[str(path), _file_hash(path)] for path in sorted(named)]
    if len(listing) == 1:
        return own
    return hashlib.sha256(json.dumps(listing).encode("utf-8", "surrogateescape")).hexdigest()


def _config_inside_checkout(info, checkouts):
    """Files that Git obeys because its configuration names them (``include.path``, ``core.excludesFile``) and that a worker can edit as any other file, unless they are
    still the ones of the base."""
    root, found, committed = info["active_root"], {}, {}
    for checkout in checkouts:
        committed.update((checkout.prefix + path, entry[1]) for path, entry in checkout.entries(checkout.base).items())
        private = [info["common_dir"], info["git_dir"], checkout.git_dir, checkout.common_dir]
        for entry in paths(checkout.folder, "config", "--list", "--includes", "--show-origin", "--name-only", "-z")[::2]:
            origin = entry.partition("file:")[2]
            path = (checkout.folder / origin).resolve() if origin else None
            if path and _inside(root, path) and all(_inside(folder, path) is None for folder in private):
                found[_inside(root, path)] = path
        for path in _ignore_and_attribute_files(checkout.folder):
            if os.path.lexists(path) and _inside(root, path) and all(_inside(folder, path) is None for folder in private):
                found[_inside(root, path)] = path
    return sorted(name for name, path in found.items()
                  if committed.get(name) != git(root, "hash-object", "--no-filters", "--", str(path), check=False).stdout.strip())


def _worktree_config_hash(info):
    """Of the configuration of this worktree and, when it has one, of the main checkout's: any worktree can write it."""
    found = [_file_hash(folder / "config.worktree") for folder in dict.fromkeys((info["git_dir"], info["common_dir"]))]
    return hashlib.sha256("{} {}".format(*found).encode()).hexdigest() if len(found) == 2 and found[1] else found[0]


def git_metadata_hashes(info, checkouts):
    """Hashes (never contents) of local Git files that can change repository behavior, submodules included.

    The comparison does not obey them (see ``checkouts``), but the user's next Git command will."""
    return {
        "common_config": _config_hash(info, checkouts),
        "worktree_config": _worktree_config_hash(info),
        "info_exclude": _file_hash(info["common_dir"] / "info" / "exclude"),
        "info_attributes": _file_hash(info["common_dir"] / "info" / "attributes"),
        "hooks": _hooks_hash(_hooks_folder(info["active_root"])),
        "shallow": _file_hash(info["common_dir"] / "shallow"),  # Git takes the commits it lists as having no parents
        # which repository it is, also after moving its folder: the checkout could be pointed to a clean clone
        "repository": hashlib.sha256(str(info["common_dir"].stat().st_ino).encode()).hexdigest(),
    }


def write_contract_template(start, output, objective):
    """Create a contract for the current HEAD; ``allowed_paths`` starts empty (nothing allowed)."""
    if not isinstance(objective, str) or not objective.strip():
        raise ValidationError("Contract objective must not be empty.")
    info = discover_project(start)
    base = resolve_commit(info["active_root"], "HEAD")
    with tempfile.TemporaryDirectory(prefix="nexo-scope-") as scratch:
        checkouts = open_checkouts(info, base, scratch)
        hashes, changed = git_metadata_hashes(info, checkouts), sorted(changed_paths(checkouts))
    data = {
        "schema_version": 1,
        "objective": objective.strip(),
        "base_revision": base,
        "allowed_paths": [],
        "forbidden_paths": [],
        "shared_files": [],
        "owned_shared_files": [],
        "deliverables": [],
        "verification": [],
        "completion_criteria": [],
        "allowed_metadata": [],
        "allowed_git_metadata": [],
        "check_ignored_paths": [],
        "git_metadata_hashes": hashes,
    }
    target = Path(output).expanduser().absolute()
    atomic_write_new(target.parent, target.name, (json.dumps(data, indent=2) + "\n").encode("utf-8"))
    result = {"path": str(target), "base_revision": data["base_revision"]}
    warnings = []
    pending = [p for p in changed if info["active_root"] / p != target.resolve()]
    if pending:
        warnings.append("The checkout already has {} uncommitted path(s) ({}): the scope check will count them as the "
                        "worker's changes. Commit them first and create the contract again.".format(
                            len(pending), ", ".join(pending[:3]) + (", ..." if len(pending) > 3 else "")))
    if _inside(info["active_root"], target.resolve()) is not None:
        warnings.append("The contract is inside the checkout it governs; scope checks reject it there. Move it outside the checkout.")
    if warnings:
        result["warning"] = " ".join(warnings)
    return result


def _leaves_checkout(root, link):
    """Whether a symlink on disk leads out of the checkout or into its Git data."""
    relative = _inside(root.resolve(), link.resolve())
    return relative is None or ".git" in fold(relative).split("/")


def _inside(root, path):
    """``path`` relative to ``root``, or None. Asks the file system: ``Repo/a`` and ``repo/a`` can be the same file."""
    for parent in (path, *path.parents):
        try:
            if parent.samefile(root):
                return path.relative_to(parent).as_posix()
        except OSError:
            continue
    return None


def check_scope(start, contract):
    """Compare the checkout whose root is ``start`` with a contract (a path or a contract mapping)."""
    contract = load_contract(contract) if isinstance(contract, (str, Path)) else validate_contract(contract, contract.get("_source") if isinstance(contract, dict) else None)
    info = discover_project(start)
    if not Path(start).expanduser().samefile(info["active_root"]):
        raise ValidationError("{} is not the root of a checkout: Git answers for the one around it, {}. Give the root of the checkout to check; "
                              "if it was a worktree, its .git file is gone.".format(Path(start).expanduser().absolute(), info["active_root"]))
    with tempfile.TemporaryDirectory(prefix="nexo-scope-") as scratch:
        return _check_scope(info, contract, scratch)


def _check_scope(info, contract, scratch):
    root = info["active_root"]
    base = resolve_commit(root, contract["base_revision"])
    checkouts = open_checkouts(info, base, scratch)
    report = {"ok": False, "repository": str(info["common_dir"]), "active_worktree": str(root), "base_revision": base,
              "commit": checkouts[0].tips[0],  # what was checked: the one to merge, whatever a branch says later
              "changed_paths": [], "undone_paths": [], "ignored_paths": [], "violations": []}
    # First what Git obeys: the user's next command in this checkout would run it.
    current = git_metadata_hashes(info, checkouts)
    recorded = dict(contract["git_metadata_hashes"])
    recorded.setdefault("repository", current["repository"])  # an older contract does not say
    violations = [{"path": ".git:" + key, "reason": "git_metadata_changed_from_contract"} for key in METADATA_KEYS
                  if current[key] != recorded.get(key) and key not in contract["allowed_git_metadata"]]
    if _borrowed_git_folder(info):
        violations.append({"path": ".git", "reason": "git_folder_of_another_checkout"})
    violations += [{"path": path, "reason": "git_config_inside_worktree"} for path in _config_inside_checkout(info, checkouts)]
    violations += [{"path": checkout.prefix + name, "reason": "embedded_repository"} for checkout in checkouts for name in sorted(checkout.embedded())]
    violations += [{"path": name, "reason": "submodule_commit_not_here"} for checkout in checkouts for name in checkout.missing]
    violations += [{"path": checkout.prefix + ".git:index", "reason": "index_does_not_match_its_files"} for checkout in checkouts if checkout.forged_index()]
    violations += [{"path": checkout.prefix + ".git:objects/info/commit-graph", "reason": "commit_graph_does_not_match"}
                   for checkout in checkouts if checkout.forged_history()]
    violations += [{"path": checkout.prefix + ".git:" + name, "reason": "unfinished_operation"} for checkout in checkouts for name in checkout.unfinished()]
    if not violations:
        violations = [{"path": checkout.prefix + ".git:objects/" + oid, "reason": "git_object_is_not_its_name"}
                      for checkout in checkouts for oid in checkout.forged_objects()]
    if violations:
        report.update(violations=violations, not_compared="The files were not compared: the repository, its objects, Git's configuration "
                      "for this checkout or a repository inside it are not the ones in the contract, and can run commands or hide changes. Review it, "
                      "restore it, and check again.")
        return report
    present = changed_paths(checkouts)
    undone = sorted(without_explained(checkouts, present | committed_paths(checkouts)) - present)
    changed = sorted(present.union(undone))
    ignored = [path for path in ignored_paths(checkouts, contract["forbidden_paths"] + contract["check_ignored_paths"]) if path not in changed]

    source = contract.get("_source")
    if source is not None:
        relative = _inside(root, Path(source).resolve())
        if relative is not None:
            # A worker can edit any file in its own checkout, contracts included.
            violations.append({"path": relative, "reason": "contract_inside_worktree"})

    for path in object_replacements(checkouts):
        violations.append({"path": path, "reason": "git_object_replacement"})
    link_maps = [links for checkout in checkouts for links in checkout.symlinks()]
    for path in changed + ignored:
        if path.endswith("/"):
            violations.append({"path": path, "reason": "embedded_repository"})
            path = path.rstrip("/")
        try:
            safe_relative(path)
        except ValidationError:
            violations.append({"path": path, "reason": "unsafe_path"})
            continue
        if _matches_any(path, contract["forbidden_paths"]):
            violations.append({"path": path, "reason": "forbidden_path"})
        elif not _matches_any(path, contract["allowed_paths"], allows=True):
            violations.append({"path": path, "reason": "outside_allowed_paths"})
        if _matches_any(path, contract["shared_files"]) and not _matches_any(path, contract["owned_shared_files"], allows=True):
            violations.append({"path": path, "reason": "shared_file_without_exclusive_ownership"})
        if fold(path.rsplit("/", 1)[-1]) in GIT_METADATA_NAMES and not _matches_any(path, contract["allowed_metadata"], allows=True):
            violations.append({"path": path, "reason": "git_metadata_change_not_declared"})
        folder = (root / path).parent
        if fold(path.rsplit("/", 1)[-1]) == "head" and folder != root and (folder / "objects").is_dir() and (folder / "refs").is_dir():
            violations.append({"path": path, "reason": "embedded_repository"})  # a bare one: Git obeys its configuration there
        target = root / path
        # Git takes a Windows junction for a folder, so there what a path leads to is asked for every one of them.
        if ((osfiles.WINDOWS or target.is_symlink()) and _leaves_checkout(root, target)) or any(path in links and _link_escapes(path, links) for links in link_maps):
            violations.append({"path": path, "reason": "symlink_outside_repository"})

    report.update(ok=not violations, changed_paths=changed, undone_paths=undone, ignored_paths=ignored, violations=violations)
    return report


def public_contract(contract):
    return {key: value for key, value in contract.items() if not key.startswith("_")}
