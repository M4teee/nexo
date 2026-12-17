"""Structured task contracts and scope checks for Git worktrees.

A contract declares which paths a task may change relative to a base commit.
``check_scope`` compares every change visible in the active checkout against
it: commits since the base, staged and unstaged edits, untracked files, and
ignored files that match forbidden rules.

Path rules are repository-relative and use ``/`` separators:

* ``src`` matches the path ``src`` and everything below it;
* ``src/`` matches only paths below the directory ``src``;
* ``*`` and ``?`` match within one path segment; ``**`` matches any number
  of segments; every other character, including ``[``, is literal.

Contracts must live outside the checkout being checked: a worker can edit
any file in its own checkout, so a contract found there is a violation.
"""

import hashlib
import json
import posixpath
import re
from pathlib import Path

from .errors import ValidationError
from .paths import safe_relative
from .projects import discover_project, git, resolve_commit
from .transaction import atomic_write_new

RULE_FIELDS = ("allowed_paths", "forbidden_paths", "shared_files", "owned_shared_files", "allowed_metadata", "check_ignored_paths")
TEXT_LIST_FIELDS = ("deliverables", "verification", "completion_criteria", "allowed_git_metadata")
REQUIRED = ("schema_version", "objective", "base_revision", "git_metadata_hashes") + RULE_FIELDS[:4] + TEXT_LIST_FIELDS[:3]
METADATA_KEYS = ("common_config", "worktree_config", "info_exclude", "hooks")
GIT_METADATA_NAMES = {".gitignore", ".gitattributes", ".gitmodules"}
_COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_DIFF_OPTIONS = ("--name-only", "--no-renames", "-z", "--no-ext-diff", "--no-textconv", "--ignore-submodules=none")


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
    if not isinstance(hashes, dict) or set(hashes) != set(METADATA_KEYS) or any(value is not None and (not isinstance(value, str) or not _HASH_RE.match(value)) for value in hashes.values()):
        errors.append("git_metadata_hashes must map {} to SHA-256 hashes or null".format(", ".join(METADATA_KEYS)))
    if any(key not in METADATA_KEYS for key in data.get("allowed_git_metadata", []) if isinstance(key, str)):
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


def match_rule(path, rule):
    """True when ``rule`` names ``path`` or one of its parent directories."""
    directory_only = rule.endswith("/")
    pattern = _compile_rule(rule.rstrip("/"))
    parts = path.split("/")
    candidates = ["/".join(parts[:end]) for end in range(1, len(parts))]
    if not directory_only:
        candidates.append(path)
    return any(pattern.fullmatch(candidate) for candidate in candidates)


def _matches_any(path, rules):
    return any(match_rule(path, rule) for rule in rules)


def _paths(cwd, *args):
    output = git(cwd, *args, binary=True).stdout
    return [item.decode("utf-8", "surrogateescape") for item in output.split(b"\x00") if item]


def _hidden_index_changes(cwd):
    """Tracked files whose edits Git hides (skip-worktree or assume-unchanged)."""
    hidden = []
    for entry in _paths(cwd, "ls-files", "-v", "-z"):
        tag, path = entry[:1], entry[2:]
        if tag == "S" or tag.islower():
            hidden.append(path)
    if not hidden:
        return []
    staged = {}
    for entry in _paths(cwd, "ls-files", "-s", "-z"):
        meta, _, path = entry.partition("\t")
        fields = meta.split()
        if len(fields) == 3:
            staged[path] = (fields[0], fields[1])
    changed = []
    for path in hidden:
        disk = Path(cwd) / path
        if not disk.exists() and not disk.is_symlink():
            continue  # sparse checkout: the file is simply not checked out
        mode, oid = staged.get(path, (None, None))
        if disk.is_symlink() or mode not in ("100644", "100755"):
            changed.append(path)
            continue
        on_disk = git(cwd, "hash-object", "--path=" + path, "--", path, check=False).stdout.strip()
        executable = bool(disk.stat().st_mode & 0o111)
        if on_disk != oid or executable != (mode == "100755"):
            changed.append(path)
    return changed


def changed_paths(cwd, base):
    """Every path that differs from ``base`` anywhere in the checkout."""
    changed = set()
    changed.update(_paths(cwd, "diff", *_DIFF_OPTIONS, base, "HEAD", "--"))
    changed.update(_paths(cwd, "diff", *_DIFF_OPTIONS, "--cached", base, "--"))
    changed.update(_paths(cwd, "diff", *_DIFF_OPTIONS, base, "--"))
    changed.update(_paths(cwd, "ls-files", "--others", "--exclude-standard", "-z"))
    changed.update(_hidden_index_changes(cwd))
    # An untracked .gitignore can ignore itself (and everything else); ignored
    # Git metadata files are therefore always reported.
    changed.update(path for path in _paths(cwd, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
                   if path.rsplit("/", 1)[-1] in GIT_METADATA_NAMES)
    return sorted(changed)


def _committed_symlinks(cwd):
    """All symlinks recorded in HEAD and in the index, as two {path: target} maps."""
    maps = []
    # ls-tree: "<mode> <type> <oid>\t<path>"; ls-files -s: "<mode> <oid> <stage>\t<path>".
    for listing, oid_field in ((_paths(cwd, "ls-tree", "-r", "-z", "HEAD"), 2), (_paths(cwd, "ls-files", "-s", "-z"), 1)):
        links = {}
        for entry in listing:
            meta, _, path = entry.partition("\t")
            fields = meta.split()
            if len(fields) == 3 and fields[0] == "120000":
                links[path] = git(cwd, "cat-file", "blob", fields[oid_field], binary=True).stdout.decode("utf-8", "surrogateescape")
        maps.append(links)
    return maps


def _link_escapes(path, links, max_hops=40):
    """True when the symlink ``path`` resolves outside the repository.

    Resolution follows other symlinks of the same tree, so a chain such as
    ``x -> d/../..`` with ``d -> ..`` is caught. Absolute targets and chains
    longer than ``max_hops`` count as escapes (fail closed).
    """
    parts = path.split("/")[:-1]
    target = links[path]
    hops = 0
    if target.startswith("/"):
        return True
    pending = list(reversed(target.split("/")))
    while pending:
        part = pending.pop()
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                return True
            parts.pop()
            continue
        parts.append(part)
        current = "/".join(parts)
        if current in links:
            hops += 1
            target = links[current]
            if hops > max_hops or target.startswith("/"):
                return True
            parts.pop()
            pending.extend(reversed(target.split("/")))
    return False


def object_replacements(info):
    """Replace refs and grafts change what history Git shows; report them."""
    found = []
    if _paths(info["active_root"], "for-each-ref", "--format=%(refname)%00", "refs/replace/"):
        found.append(".git:refs/replace")
    if (info["common_dir"] / "info" / "grafts").exists():
        found.append(".git:info/grafts")
    return found


def ignored_paths(cwd, rules):
    if not rules:
        return []
    found = _paths(cwd, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    return sorted(path for path in found if _matches_any(path.rstrip("/"), rules))


def _file_hash(path):
    if path.is_symlink() or not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hooks_hash(directory):
    """One hash over hook names, executable bits, and contents (symlinks by target)."""
    if not directory.is_dir():
        return None
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            entry = b"link:" + str(path.readlink()).encode("utf-8", "surrogateescape")
        elif path.is_file():
            entry = b"file:%d:" % (path.stat().st_mode & 0o111) + hashlib.sha256(path.read_bytes()).digest()
        else:
            continue
        digest.update(path.relative_to(directory).as_posix().encode("utf-8", "surrogateescape") + b"\x00" + entry + b"\x00")
    return digest.hexdigest()


def git_metadata_hashes(info):
    """Hashes (never contents) of local Git files that can change repository behavior."""
    root = info["active_root"]
    hooks = Path(git(root, "rev-parse", "--path-format=absolute", "--git-path", "hooks").stdout.strip())
    return {
        "common_config": _file_hash(info["common_dir"] / "config"),
        "worktree_config": _file_hash(info["git_dir"] / "config.worktree"),
        "info_exclude": _file_hash(info["common_dir"] / "info" / "exclude"),
        "hooks": _hooks_hash(hooks),
    }


def write_contract_template(start, output, objective):
    """Create a contract for the current HEAD; ``allowed_paths`` starts empty (nothing allowed)."""
    if not isinstance(objective, str) or not objective.strip():
        raise ValidationError("Contract objective must not be empty.")
    info = discover_project(start)
    data = {
        "schema_version": 1,
        "objective": objective.strip(),
        "base_revision": resolve_commit(info["active_root"], "HEAD"),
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
        "git_metadata_hashes": git_metadata_hashes(info),
    }
    target = Path(output).expanduser().absolute()
    atomic_write_new(target.parent, target.name, (json.dumps(data, indent=2) + "\n").encode("utf-8"))
    result = {"path": str(target), "base_revision": data["base_revision"]}
    if _inside(info["active_root"], target.resolve()) is not None:
        result["warning"] = "The contract is inside the checkout it governs; scope checks reject it there. Move it outside the checkout."
    return result


def _inside(root, path):
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None


def check_scope(start, contract):
    """Compare the active checkout with a contract (a path or a contract mapping)."""
    contract = load_contract(contract) if isinstance(contract, (str, Path)) else validate_contract(contract, contract.get("_source") if isinstance(contract, dict) else None)
    info = discover_project(start)
    root = info["active_root"]
    base = resolve_commit(root, contract["base_revision"])
    changed = changed_paths(root, base)
    ignored = [path for path in ignored_paths(root, contract["forbidden_paths"] + contract["check_ignored_paths"]) if path not in changed]
    violations = []

    source = contract.get("_source")
    if source is not None:
        relative = _inside(root, Path(source).resolve())
        if relative is not None:
            # A worker can edit any file in its own checkout, contracts included.
            violations.append({"path": relative, "reason": "contract_inside_worktree"})

    for path in object_replacements(info):
        violations.append({"path": path, "reason": "git_object_replacement"})
    link_maps = _committed_symlinks(root)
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
        elif not _matches_any(path, contract["allowed_paths"]):
            violations.append({"path": path, "reason": "outside_allowed_paths"})
        if _matches_any(path, contract["shared_files"]) and not _matches_any(path, contract["owned_shared_files"]):
            violations.append({"path": path, "reason": "shared_file_without_exclusive_ownership"})
        if path.rsplit("/", 1)[-1] in GIT_METADATA_NAMES and not _matches_any(path, contract["allowed_metadata"]):
            violations.append({"path": path, "reason": "git_metadata_change_not_declared"})
        target = root / path
        if (target.is_symlink() and _inside(root.resolve(), target.resolve()) is None) or any(path in links and _link_escapes(path, links) for links in link_maps):
            violations.append({"path": path, "reason": "symlink_outside_repository"})

    current = git_metadata_hashes(info)
    for key in METADATA_KEYS:
        if current[key] != contract["git_metadata_hashes"][key] and key not in contract["allowed_git_metadata"]:
            violations.append({"path": ".git:" + key, "reason": "git_metadata_changed_from_contract"})

    return {
        "ok": not violations,
        "repository": str(info["common_dir"]),
        "active_worktree": str(root),
        "base_revision": base,
        "changed_paths": changed,
        "ignored_paths": ignored,
        "violations": violations,
    }


def public_contract(contract):
    return {key: value for key, value in contract.items() if not key.startswith("_")}
