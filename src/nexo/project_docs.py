"""Who each document of a project is for, and where it therefore belongs (``nexo project docs``).

There are two audiences. **Public** documents help people outside the project and live in its repository. **Private**
ones help its owner and live in the project's notebook in the vault (``notebook.py``). The place decides: everything in
the vault is private. In the repository a document counts as public only when something says so, in this order:

1. ``audience: public`` or ``audience: private`` in its frontmatter;
2. a pattern of ``[docs] public`` in ``.nexo-project.toml`` (the path rules of task contracts);
3. a name that means the same in every repository (``README.md``, ``CONTRIBUTING.md``...).

Anything else is unclassified, and reported instead of assumed. ``check`` reads the repository only, never the vault, so
it can run in CI. Findings name a place and a rule, never the text.
"""

import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from . import notebook, privacy
from .config import load_project_config
from .contracts import match_rule
from .errors import ConflictError, ValidationError
from .osfiles import is_link, remove
from .paths import checked_target, safe_relative
from .projects import discover_project, find_profile, git
from .transaction import recover_unfinished, vault_lock

AUDIENCES = ("public", "private")
SUFFIXES = (".md", ".markdown", ".mdx")
MAX_BYTES = 2 * 1024 * 1024
WELL_KNOWN = {"readme", "contributing", "changelog", "code_of_conduct", "security", "support", "governance", "license", "licence",
              "authors", "maintainers", "notice", "third-party", "agents", "claude", "gemini", "skill"}
# Names of files and folders that usually hold the owner's plans: only a rule that names them makes them public.
_OWNER_WHOLE = (r"(?:my|project|dev|internal|private|personal)?[-_ ]?(?:todos?|status|estado|ideas?|notes?|notas?|scratch|roadmap|"
                r"plan(?:s|ning)?|decision(?:e?s)?|audit(?:s|oria)?|risks?|research|journal|diario|backlog)(?:[-_ ]?(?:private|internal|\d[\d_-]*))?")
_OWNER_PART = r"(?:.*[-_. ])?(?:private|privado|personal|internal|handoffs?|wrap-?ups?|brainstorm(?:ing)?|next-steps|retrospective)(?:[-_. ].*)?"
OWNER_NAME = re.compile("(?:{}|{})".format(_OWNER_WHOLE, _OWNER_PART), re.I)
# Sentences that speak to the owner of a project. Few and telling: ordinary guides also say "remember to".
OWNER_TEXT = tuple(re.compile(p, re.I) for p in (
    r"\bnote to (?:my)?self\b", r"\bnota (?:para m[ií]|personal)\b",
    r"\byou still (?:need|have) to (?:implement|build|decide|write|finish)\b",
    r"\bbefore (?:reaching|releasing|publishing) v?\d+\.\d+[^.\n]{0,20},? you (?:should|must|need)\b",
    r"\byour next step (?:should|would) be to (?:implement|build|decide|refactor)\b",
    r"\b(?:discuss|review) (?:this )?with the (?:ai )?agent (?:later|next|tomorrow)\b",
    r"\b(?:my|the owner's) (?:private|personal) (?:roadmap|plans?|notes)\b",
    r"\btodav[ií]a (?:te )?falta (?:implementar|decidir|escribir)\b"))
QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”|«[^»\n]*»")  # what somebody says, such as an example of a request
VAULT_LINK = re.compile(r"\bobsidian://(?:open|vault|advanced-uri)[^\s)\"'`<>]*[?/=][\w%]", re.I)
_LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'(][^)\n]*)?\)")
_FENCE = re.compile(r"^ {0,3}(`{3,}(?!.*`)|~{3,})")


def policy(root, info=None):
    """The ``[docs]`` table of the project profile, or the empty one."""
    path = find_profile(info or discover_project(root))
    return (load_project_config(path) if path else {}).get("docs") or {}


def _prose(text):
    """(line number, line) without code: what is in a block or between backticks is an example, not a statement."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        mark = _FENCE.match(line)
        if fence:
            if mark and mark.group(1).startswith(fence) and not line.strip().strip(fence[0]):
                fence = None
            continue
        if mark:
            fence = mark.group(1)
            continue
        yield number, re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", "", line)


def classify(relative, text, rules=()):
    """``{"audience", "reason"}`` of a document of a repository; the audience is None when nothing declares it."""
    declared = notebook.properties(text).get("audience")
    if declared is not None:
        if declared.casefold() in AUDIENCES:
            return {"audience": declared.casefold(), "reason": "its properties say so"}
        return {"audience": None, "reason": "invalid"}
    name = relative.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    if relative in rules:
        return {"audience": "public", "reason": "listed in [docs] public"}
    names = [*relative.split("/")[:-1], name]
    owners = [part for part in names if OWNER_NAME.fullmatch(part)]
    if not owners and (name.casefold() in WELL_KNOWN or relative.startswith(".github/")):
        return {"audience": "public", "reason": "well-known name"}
    for rule in rules:
        parts = rule.split("/")
        if match_rule(relative, rule, True) and all(part in parts or part == parts[-1].rsplit(".", 1)[0] for part in owners):
            return {"audience": "public", "reason": "[docs] public: " + rule}
    return {"audience": None, "reason": "owner_name" if owners else "undeclared"}


def _documents(root, names):
    """Every Markdown file that Git would publish, as (path, text or None if it cannot be read)."""
    for relative in names:
        path = root / relative
        if not relative.casefold().endswith(SUFFIXES) or path.is_dir():
            continue
        try:
            read = not is_link(path) and path.is_file() and path.stat().st_size <= MAX_BYTES
            yield relative, privacy.decode_text(path.read_bytes())[0] if read else None
        except OSError:
            yield relative, None


def _places(root, names):
    """Whether a path is a file or folder that Git publishes, or is inside a submodule that is there."""
    known = {"."}
    for name in names:
        name = unicodedata.normalize("NFC", name.rstrip("/"))
        while name and name not in known:
            known.add(name)
            name = name.rpartition("/")[0]
    modules = tuple(name.rstrip("/") + "/" for name in names if (root / name).is_dir() and not is_link(root / name))
    return lambda path: path in known or path.startswith(modules) and (root / path).exists()


def _broken_links(published, relative, prose):
    for number, line in prose:
        for target in _LINK.findall(line):
            if re.match(r"[a-z][a-z0-9+.-]*:|#|/", target, re.I) or any(char in target for char in "{}<>*"):
                continue
            wanted = os.path.normpath(os.path.join(os.path.dirname(relative), unquote(target.split("#")[0].split("?")[0])))
            if not published(unicodedata.normalize("NFC", wanted).replace(os.sep, "/")):
                yield number


def _finding(severity, rule, path, message, line=None):
    return {"severity": severity, "rule": rule, "path": path, **({"line": line} if line else {}), "message": message}


def _check_document(published, relative, text, rules):
    row = {"path": relative, **classify(relative, text, rules)}
    found = []
    if row["audience"] == "private":
        found.append(_finding("error", "private_in_repository", relative, "It says that it is private and Git would publish it. "
                              "`nexo project docs migrate` takes it to the vault."))
    elif row["reason"] == "invalid":
        found.append(_finding("error", "invalid_audience", relative, "Its `audience` must be public or private."))
    elif row["reason"] == "owner_name":
        found.append(_finding("warning", "looks_private", relative, "Its name suggests notes for the owner. If it is private, take it to "
                              "the vault with `nexo project docs migrate`; if it was written for the public, name the file or its "
                              "folder in [docs] public."))
    elif row["audience"] is None:
        found.append(_finding("warning", "unclassified", relative, "Nothing says who it is for: add its path or its folder to [docs] "
                              "public in .nexo-project.toml, or take it to the vault with `nexo project docs migrate`."))
    prose = list(_prose(text))
    for number, line in prose:
        if VAULT_LINK.search(line):
            found.append(_finding("error", "vault_link", relative, "It links to a note of a vault, which nobody else can open.", number))
        if row["audience"] != "private" and any(pattern.search(QUOTED.sub("", line)) for pattern in OWNER_TEXT):
            found.append(_finding("warning", "speaks_to_the_owner", relative, "This line seems to be addressed to the owner of the "
                                  "project; that belongs in the notebook.", number))
    found += [_finding("warning", "broken_link", relative, "A link of this line leads to no file.", number)
              for number in _broken_links(published, relative, prose)]
    return row, found


def check(path=".", strict=False):
    """The audience of every Markdown document that Git would publish, and what crosses the boundary or needs a decision.

    ``ok`` is false with an error; with ``strict``, also with a warning."""
    info = discover_project(path)
    root = info["active_root"]
    rules = policy(root, info).get("public") or []
    names = privacy.git_files(root)
    if names is None:
        raise ValidationError("Not a folder that Git tracks: {}".format(root))
    published = _places(root, names)
    documents, findings = [], []
    for relative, text in _documents(root, names):
        if text is None:
            documents.append({"path": relative, "audience": None, "reason": "unread"})
            findings.append(_finding("warning", "unread", relative, "It is a link, too large or without permission, so it was not read."))
            continue
        row, found = _check_document(published, relative, text, rules)
        documents.append(row)
        findings += found
    for relative, raw in privacy.staged_versions(root):  # the next commit takes this version, not the one on disk
        if relative.casefold().endswith(SUFFIXES):
            found = _check_document(published, relative, privacy.decode_text(raw)[0], rules)[1]
            findings += [dict(f, message="In the version that Git has staged: " + f["message"]) for f in found if f["severity"] == "error"]
    paths = [d["path"] for d in documents]
    findings += [_finding("warning", "unused_pattern", ".nexo-project.toml", "[docs] public names nothing: {}".format(rule))
                 for rule in rules if not any(match_rule(p, rule, True) for p in paths)]
    if not any("/" not in p and p.casefold().startswith("readme.") for p in paths):
        findings.append(_finding("warning", "missing_readme", "README.md", "The repository has no README for the people who find it."))
    findings.sort(key=lambda f: (f["severity"] != "error", f["path"], f.get("line", 0)))
    counts = {"public": 0, "private": 0, "unclassified": 0}
    for row in documents:
        counts[row["audience"] or "unclassified"] += 1
    errors = sum(f["severity"] == "error" for f in findings)
    return {"ok": not (findings if strict else errors), "path": str(root), "counts": counts, "errors": errors,
            "warnings": len(findings) - errors, "documents": documents, "findings": findings}


def render_check(result):
    """Each kind of finding once, with the places where it happens."""
    counts, groups = result["counts"], {}
    for f in result["findings"]:
        groups.setdefault((f["severity"], f["message"]), []).append(f["path"] + (":{}".format(f["line"]) if "line" in f else ""))
    lines = ["{} public, {} private, {} without a declared audience".format(counts["public"], counts["private"], counts["unclassified"])]
    for (severity, message), places in groups.items():
        lines += ["", "{}: {}".format(severity, message), *("  " + place for place in places)]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- the notebook of a repository

def _project_id(path, project, vault):
    if project:
        return project
    found = notebook.find_project(vault, path)
    if found is None:
        raise ValidationError("No project of the workspace uses this repository. `nexo project docs init` sets it up; if the "
                              "repository moved, change its folder with `nexo work change` (project.update, \"repository\").")
    return found


def _new_id(ws, name):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:40].strip("-") or "project"
    taken, ident, n = {p.name.casefold() for p in (ws.root / ws.folder).iterdir()} if (ws.root / ws.folder).is_dir() else set(), base, 2
    while ident in taken:
        ident, n = "{}-{}".format(base, n), n + 1
    return ident


def init(path=".", project=None, name=None, folder=None, vault=None, yes=False):
    """Register the repository as a project, if it is not one yet, and create the notes its notebook lacks."""
    from . import work
    from .work_model import Workspace
    ws = Workspace(vault)
    ident = project or notebook.find_project(vault, path)
    if ident is None:
        info = discover_project(path)
        root = info["canonical_root"] or info["active_root"]
        profile = find_profile(info)
        name = name or (load_project_config(profile)["name"] if profile else root.name)
        op = {"action": "project.create", "id": _new_id(ws, name), "name": name[:120].strip(), "repository": str(root)}
        if folder is not None:
            op["notebook"] = folder
        result = work.change(op, None, vault, yes)
        result["registered"] = True
    else:
        result = work.create_notebook(ident, folder, vault, yes)
        result["registered"] = False
    result.setdefault("ok", True)
    return result


def status(path=".", project=None, vault=None):
    from .work_model import Workspace
    ws = Workspace(vault).load(_project_id(path, project, vault))
    return dict(notebook.status(ws, ws.project["project"]), ok=True)


def render_status(result):
    if result["folder"] is None:
        return "\n".join(result["attention"]) + "\n"
    lines = ["Private notebook of {}: {}".format(result["project"], result["folder"])]
    lines += ["  {:<22} {}{}".format(n["note"], n["state"], " · " + n["modified"] if "modified" in n else "") for n in result["notes"]]
    return "\n".join(lines + ["- " + text for text in result["attention"]]) + "\n"


# ---------------------------------------------------------------- migration

def migration_plan(path="."):
    """Which documents of the repository probably belong in the vault. It decides nothing: a person reads them."""
    result = check(path)
    mixed = {f["path"] for f in result["findings"] if f["rule"] == "speaks_to_the_owner"}
    groups = {"move": [], "review": [], "split": [], "keep": []}
    for row in result["documents"]:
        group = ("move" if row["audience"] == "private" else "split" if row["path"] in mixed and row["audience"] else
                 "review" if row["audience"] is None else "keep")
        groups[group].append(row["path"])
    return {"ok": True, "status": "planned", **groups,
            "means": {"move": "declared private: take them to the vault", "review": "nobody said who they are for: read them and decide",
                      "split": "public, with lines that seem addressed to the owner: keep the public part and note the rest",
                      "keep": "public"},
            "next": "Read the documents of move, review and split with the user. `nexo project docs migrate FILE... ` previews the copy "
                    "to the vault; --remove also takes them out of the checkout."}


def _in_last_commit(root, relative):
    """Whether Git can give the file back: it is committed, and neither the index nor the disk has another version."""
    listed = git(root, "ls-tree", "--name-only", "-z", "HEAD", "--", ":(literal)" + relative, check=False).stdout
    changed = git(root, "status", "--porcelain", "-z", "--", ":(literal)" + relative, check=False)
    # H: tracked without a flag (assume-unchanged, skip-worktree) that hides its edits from status
    plain = git(root, "ls-files", "-v", "-z", "--", ":(literal)" + relative, check=False).stdout.startswith("H ")
    return bool(listed) and plain and not changed.returncode and not changed.stdout


def _relative(root, path, name, published):
    """The path in the repository of a file that the user named, without following links inside it."""
    given = Path(os.path.abspath(os.path.join(Path(path).expanduser(), Path(name).expanduser())))
    for parent in given.parents:
        if os.path.realpath(parent) == os.path.realpath(root):
            relative = given.relative_to(parent).as_posix()
            same = [p for p in published if unicodedata.normalize("NFC", p) == unicodedata.normalize("NFC", relative)]
            return same[0] if same else relative
    raise ValidationError("Not in the repository: {}".format(name))


def migrate(files, path=".", project=None, vault=None, remove_originals=False, yes=False):
    """Copy documents of the repository, byte for byte, to ``references/imported`` of the notebook.

    With ``remove_originals`` each one is then deleted from the checkout, only if the vault has the same bytes and the
    last commit has them too. Running it again finishes what was interrupted."""
    from . import work
    from .work_model import Workspace
    info = discover_project(path)
    root = info["active_root"]
    ident = _project_id(path, project, vault)
    published = set(privacy.git_files(root) or ())
    contents, gone = {}, []
    for name in files:
        relative = _relative(root, path, name, published)
        source = checked_target(root, safe_relative(relative))
        if remove_originals and not source.exists():
            gone.append(relative)
            continue
        if not source.is_file() or not relative.casefold().endswith(SUFFIXES):
            raise ValidationError("Not a Markdown file of the repository: {}".format(relative))
        if relative not in published:
            raise ValidationError("Git ignores {}, so it is not published; move it by hand if you want it in the vault.".format(relative))
        contents[relative] = source.read_bytes()
    unsaved = [r for r in contents if remove_originals and not _in_last_commit(root, r)]
    if unsaved:
        raise ConflictError("Not removed, because the last commit does not have them as they are: {}. Commit them or leave out "
                            "--remove.".format(", ".join(unsaved)))
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        ws.load(ident)
        plan = notebook.import_plan(ws, ws.project["project"], contents)
        for relative in gone:  # an earlier run copied and removed it, or it never existed
            copy = "{}/{}/{}".format(plan["folder"], notebook.IMPORTED, relative)
            if not checked_target(ws.root, copy).is_file():
                raise ValidationError("Not a Markdown file of the repository: {}".format(relative))
            plan["present"].append(copy)
        result = {"ok": True, "project": ident, "copy": sorted(plan["changes"]), "already_there": plan["present"],
                  "remove": sorted(contents) if remove_originals else [], "applied": False, "status": "planned", "transaction": None}
        if not yes:
            result["next"] = "Review this with the user, then repeat with --yes."
            return result
        if plan["changes"]:
            result["transaction"] = work.write_notes(ws, plan["changes"], notebook.expected_new(plan["changes"]),
                                                     "imported " + ", ".join(sorted(contents)))
        for relative, data in contents.items() if remove_originals else ():
            copy = checked_target(ws.root, "{}/{}/{}".format(plan["folder"], notebook.IMPORTED, relative))
            if copy.read_bytes() != data or (root / relative).read_bytes() != data:
                raise ConflictError("{} changed meanwhile, so it was not removed.".format(relative))
            remove(root / relative)
    result.update(applied=True, status="migrated", next=(
        "Move what is useful to the notes and delete the copies. " + ("The files are still in the history of Git: if they had "
        "something sensitive, removing them is not enough." if remove_originals else "The repository was not changed.")))
    return result


def record_private_decision(path, title, context, decision, alternatives="", consequences="", project=None, vault=None):
    from . import work
    from .work_model import Workspace
    ident = _project_id(path, project, vault)
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        ws.load(ident)
        note, data, state = notebook.add_decision(ws, ws.project["project"], title, context, decision, alternatives, consequences)
        transaction = work.write_notes(ws, {note: data}, {note: state}, "decision: " + title)
    return {"path": note, "audience": "private", "project": ident, "transaction": transaction}
