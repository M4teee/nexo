"""The private notebook of a project: the notes its owner keeps in the vault, apart from the public repository.

A project of the workspace (``nexo work``) has one notebook: a folder of Markdown notes beside the workspace folder,
``20-Projects/<Name>/`` on a standard vault. ``Project.json`` records the folder (``notebook``) and the README of the
notebook records the project's id, so each finds the other when the folder is moved or the project renamed.

The notes belong to the user. Nexo writes each one once, from ``data/project-notebook``, and never replaces it. The only
notes it changes later are DECISIONS.md and IDEAS.md, to add an entry when asked (``add_decision``, ``add_idea``). Tasks, requirements and evidence
stay in the workspace files: the notebook links to them and keeps no copy.
"""

import os
import re
from datetime import datetime, timedelta, timezone
from importlib import resources
from pathlib import Path, PurePosixPath

from .errors import ConflictError, ValidationError
from .notes import single_line
from .osfiles import is_link
from .paths import checked_target, safe_relative
from .projects import discover_project, git
from .transaction import file_state

# In reading order. README.md is the way in, and carries the project's id.
NOTES = ("README.md", "PROJECT.md", "STATUS.md", "ROADMAP.md", "ARCHITECTURE.md", "DECISIONS.md", "RESEARCH.md", "IDEAS.md",
         "RISKS.md", "HISTORY.md", "references/README.md")
IMPORTED = "references/imported"
PLACEHOLDER = "_Nothing here yet._"
ENTRIES = "## Entries"
STALE_DAYS = 30
_NEW = {"exists": False, "sha256": None, "mode": None}
_LINK = re.compile(r"\]\([^)]*\)")
_FRONTMATTER = re.compile(r"\A\ufeff?---[ \t]*\r?\n(.*?)^(?:---|\.\.\.)[ \t]*\r?$", re.S | re.M)


def properties(text):
    """The simple ``key: value`` lines of a note's frontmatter. Lists and nested values are left out."""
    match = _FRONTMATTER.match(text)
    found = {}
    for line in match.group(1).splitlines() if match else ():
        key, colon, value = line.partition(":")
        if colon and key and not key[0].isspace() and not key.startswith(("#", "-")):
            found[key.strip().casefold()] = re.sub(r"\s+#.*$", "", value).strip().strip("\"'")
    return found


def folder_name(name):
    """A folder that every system and Obsidian's links accept, as close to the project's name as possible."""
    text = " ".join(re.sub(r"[\\/:*?\"<>|#^\[\]\x00-\x1f]", " ", name).split()).strip(". ")[:80].strip(". ")
    try:
        safe_relative(text, check_windows_reserved=True)
    except ValidationError:
        return "Project" if not text else text + " project"
    return text


def _parent(ws):
    """Where notebooks go: beside the workspace folder, or inside it when it is at the top of the vault."""
    parent = PurePosixPath(ws.folder).parent.as_posix()
    return ws.folder if parent == "." else parent


def _owner(root, folder):
    """The project id written in the README of a notebook, or None."""
    try:
        path = checked_target(root, folder + "/README.md")
        return properties(path.read_bytes().decode("utf-8", "replace")).get("project") if path.is_file() else None
    except (OSError, ValidationError):
        return None


def _search(root, base, pid):
    """The first folder under ``base`` whose README says that it is the notebook of ``pid``."""
    for current, dirs, files in os.walk(checked_target(root, base) if base else root):
        # every note carries the id, so the README of references/ is not a notebook
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "references" and not is_link(Path(current) / d))
        relative = Path(current).relative_to(root).as_posix()
        if "README.md" in files and relative != "." and _owner(root, relative) == pid:
            return relative
    return None


def _recorded(project):
    folder = project.get("notebook")
    if folder is not None and not isinstance(folder, str):
        raise ValidationError("Project.json of {} is damaged: `notebook` must be a folder of the vault.".format(project["id"]))
    return folder


def locate(ws, project):
    """The folder of the project's notebook, or None. It is searched by id when it is not where it was recorded."""
    recorded, pid = _recorded(project), project["id"]
    if recorded:
        owner = _owner(ws.root, recorded)
        # Without its README, or with another one, the record still says whose notes these are.
        if owner == pid or owner is None and any(checked_target(ws.root, "{}/{}".format(recorded, n)).is_file() for n in NOTES):
            return recorded
    found = _search(ws.root, _parent(ws), pid) or _search(ws.root, None, pid)
    if found is None and recorded and owner is None and checked_target(ws.root, recorded).is_dir():
        return recorded
    return found


def _choose(ws, project):
    """A folder for a new notebook that nothing else uses, compared without case as macOS and Windows do."""
    parent, name = _parent(ws), folder_name(project["name"])
    base = checked_target(ws.root, parent)
    taken = {entry.name.casefold() for entry in base.iterdir()} if base.is_dir() else set()
    if parent == ws.folder:
        taken.add(project["id"])  # the folder of its data, which may not exist yet
    for candidate in (name, "{} ({})".format(name, project["id"]), "{} ({}) notebook".format(name, project["id"])):
        if candidate.casefold() not in taken:
            return "{}/{}".format(parent, candidate)
    raise ConflictError("There are already folders called {} in {}; choose one with --folder.".format(name, parent))


def _refuse_published(ws, folder, repository):
    """Notes inside the project's own repository would be published with it."""
    if not repository or not Path(repository).is_dir():
        return
    inside = Path(os.path.realpath(ws.root / folder))
    try:
        info = discover_project(repository)
        roots = {info["active_root"], info["canonical_root"]} - {None}
        listed = git(info["active_root"], "worktree", "list", "--porcelain", "-z", check=False).stdout
        roots |= {line[len("worktree "):] for line in listed.split("\0") if line.startswith("worktree ")}
    except ValidationError:
        roots = {Path(os.path.realpath(repository))}
    if any(inside.is_relative_to(os.path.realpath(root)) for root in roots):
        raise ValidationError("The vault is inside the project's repository, so its private notes would be published with it. "
                              "Move the vault or the repository.")


def _render(ws, project, folder, relative):
    source = resources.files("nexo").joinpath("data", "project-notebook", *relative.split("/"))
    overview = os.path.relpath(ws.rel("Project.md", project["id"]), folder).replace(os.sep, "/").replace(" ", "%20")
    body = source.read_bytes().decode("utf-8").replace("{{name}}", project["name"]).replace("{{overview}}", overview)
    return "---\naudience: private\nproject: {}\n---\n\n{}".format(project["id"], body).encode("utf-8")


def _says_something(ws, project, folder, relative, text):
    """Whether a note has anything besides what Nexo wrote in it. A note that Nexo did not create always does."""
    if relative not in NOTES or relative == "README.md":
        return True
    given = _FRONTMATTER.sub("", _render(ws, project, folder, relative).decode("utf-8"), count=1)
    # the link to the overview changes when the notebook moves
    given = {_LINK.sub("", line).strip() for line in given.splitlines()} | {"", PLACEHOLDER}
    return any(_LINK.sub("", line).strip() not in given for line in _FRONTMATTER.sub("", text, count=1).splitlines())


def untouched(ws, project):
    """The notes of a notebook where nobody wrote, as ``{path: state}``, to delete them with their project."""
    folder = locate(ws, project)
    if folder is None:
        return {}
    base, found = checked_target(ws.root, folder), {}
    for path in sorted(base.rglob("*")):
        relative = path.relative_to(base).as_posix()
        if path.name == ".DS_Store" or path.is_dir() and not is_link(path):
            continue
        name = "{}/{}".format(folder, relative)
        if is_link(path) or relative not in NOTES or path.read_bytes() != _render(ws, project, folder, relative):
            raise ValidationError("The notebook has something of yours ({}): archive the project instead.".format(name))
        found[name] = file_state(ws.root, name)
    return found


def plan(ws, project, folder=None):
    """What creating the notebook writes: ``{"folder", "changes", "keep", "moved_from"}``. Notes that exist are kept."""
    found = locate(ws, project)
    if folder is not None:
        folder = safe_relative(str(folder).strip().strip("/")).as_posix()
        if any(part.startswith(".") for part in folder.split("/")):
            raise ValidationError("Obsidian does not show hidden folders; choose another one.")
        if folder != found and any(folder_name(part) != part for part in folder.split("/")):
            raise ValidationError("A name in {} does not work in every system or in Obsidian's links; choose another "
                                  "one.".format(folder))
        if found and folder != found:
            raise ConflictError("The project already has its notebook in {}; move that folder and run this again without "
                                "--folder.".format(found))
        data = [ws.folder.casefold()]  # without case, as macOS and Windows compare
        data += ["{}/{}".format(data[0], pid.casefold()) for pid in {*ws.projects(), project["id"]}]
        if folder.casefold() == data[0] or any((folder.casefold() + "/").startswith(place + "/") for place in data[1:]):
            raise ValidationError("That folder holds the workspace's data; choose another one for the notes.")
        owner = _owner(ws.root, folder)
        if owner and owner != project["id"]:
            raise ConflictError("{} is the notebook of project {}.".format(folder, owner))
    chosen = found or folder or _choose(ws, project)
    _refuse_published(ws, chosen, project.get("repository"))
    target = checked_target(ws.root, chosen)
    if target.exists() and not target.is_dir():
        raise ValidationError("Not a folder: {}".format(chosen))
    changes, keep = {}, []
    for relative in NOTES:
        path = "{}/{}".format(chosen, relative)
        if checked_target(ws.root, path).exists():
            keep.append(path)
        else:
            changes[path] = _render(ws, project, chosen, relative)
    recorded = _recorded(project)
    return {"folder": chosen, "changes": changes, "keep": keep,
            "moved_from": recorded if recorded and recorded != chosen else None}


def expected_new(changes):
    return {path: dict(_NEW) for path in changes}


def projects_of(ws, path, besides=None):
    """The ids of the workspace projects whose repository is the one of ``path``, from any of its worktrees."""
    from .work_model import PROJECT, read_json, MAX_FILE_BYTES
    try:
        here = discover_project(path)
    except ValidationError:
        return []  # not a repository: nothing is shared
    matches = []
    for pid in ws.projects():
        if pid == besides:
            continue
        relative = ws.rel(PROJECT, pid)
        try:
            data = read_json(checked_target(ws.root, relative), relative, MAX_FILE_BYTES)[0]
            repository = data["project"].get("repository")
            if repository and Path(repository).is_dir() and discover_project(repository)["common_dir"] == here["common_dir"]:
                matches.append(pid)
        except (ValidationError, OSError, KeyError, TypeError, AttributeError):
            continue  # a damaged project, or a folder that is not a repository: it is not this one
    return matches


def find_project(vault, path):
    """The id of the workspace project whose repository is the one of ``path``, or None."""
    from .work_model import Workspace
    discover_project(path)
    matches = projects_of(Workspace(vault), path)
    if len(matches) > 1:
        raise ValidationError("Several projects use this repository ({}); name one with --project.".format(", ".join(matches)))
    return matches[0] if matches else None


def status(ws, project, now=None):
    """Which notes exist, which are still empty, and what needs attention. Contents are never returned."""
    folder = locate(ws, project)
    result = {"project": project["id"], "folder": folder, "path": str(ws.root / folder) if folder else None, "notes": [],
              "imported": [], "attention": []}
    if folder is None:
        result["attention"].append("The project has no notebook: `nexo project docs init --project {}` creates it.".format(project["id"]))
        return result
    if folder != project.get("notebook"):
        result["attention"].append("The notebook is now in {}: `nexo project docs init --project {}` records the new "
                                   "place.".format(folder, project["id"]))
    updated = {}
    for relative in NOTES:
        path = checked_target(ws.root, "{}/{}".format(folder, relative))
        if not path.is_file():
            result["notes"].append({"note": relative, "state": "missing"})
            continue
        text = path.read_bytes().decode("utf-8", "replace")
        updated[relative] = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        # the way in has something to say from the first day
        state = "written" if _says_something(ws, project, folder, relative, text) else "empty"
        result["notes"].append({"note": relative, "state": state, "modified": updated[relative].date().isoformat()})
        if properties(text).get("audience", "private") != "private":
            result["attention"].append("{} says that it is for another audience. Everything in the vault is private: write the "
                                       "public text in the repository.".format(relative))
    missing = [n["note"] for n in result["notes"] if n["state"] == "missing"]
    if missing:
        result["attention"].append("Missing: {}. `nexo project docs init --project {}` creates them again.".format(
            ", ".join(missing), project["id"]))
    copies = checked_target(ws.root, "{}/{}".format(folder, IMPORTED))
    if copies.is_dir():
        result["imported"] = sorted(p.relative_to(copies).as_posix() for p in copies.rglob("*") if p.is_file() and not p.name.startswith("."))
    if result["imported"]:
        result["attention"].append("{} imported file(s) wait in {}: move what is useful to the notes, then delete them.".format(
            len(result["imported"]), IMPORTED))
    result["attention"] += _stale(project.get("repository"), updated.get("STATUS.md"), result["notes"], now)
    return result


def _stale(repository, written, notes, now):
    """Whether the project moved on after STATUS.md was last written."""
    if written is None or any(n["note"] == "STATUS.md" and n["state"] != "written" for n in notes):
        return []
    if not repository or not Path(repository).is_dir():
        return []
    last = git(repository, "log", "-1", "--format=%ct", check=False).stdout.strip()
    if not last.isdigit():
        return []
    committed = min(datetime.fromtimestamp(int(last), timezone.utc), now or datetime.now(timezone.utc))
    if committed - written <= timedelta(days=STALE_DAYS):
        return []
    return ["STATUS.md is from {} and the repository has commits from {}: check whether it still holds.".format(
        written.date().isoformat(), committed.date().isoformat())]


def _existing(ws, project):
    folder = locate(ws, project)
    if folder is None:
        raise ValidationError("Project {0} has no private notebook yet; create it with `nexo project docs init --project "
                              "{0}`.".format(project["id"]))
    return folder


def _open_note(ws, project, name):
    """A note that is about to get an entry: ``(path, text, line ending, state of the file as read)``."""
    folder = _existing(ws, project)
    path = "{}/{}".format(folder, name)
    state = file_state(ws.root, path)
    raw = checked_target(ws.root, path).read_bytes() if state["exists"] else _render(ws, project, folder, name)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("{} is not UTF-8 text; Nexo will not rewrite it.".format(path)) from exc
    return path, text, "\r\n" if "\r\n" in text else "\n", state


def listing(ws, project):
    """The notes at the top of the notebook, for a page that shows them: file, title and whether it says something; and
    how many files its folders hold.

    The recorded folder is enough here: a project without one is not searched for in the whole vault on every reading."""
    folder = locate(ws, project) if _recorded(project) else None
    if folder is None:
        return None
    base = checked_target(ws.root, folder)
    names = [p.name for p in base.iterdir() if p.suffix == ".md" and p.is_file() and not is_link(p)] if base.is_dir() else []
    known = [n for n in NOTES if n in names]
    notes = []
    for name in known + sorted(set(names) - set(known)):
        text = (base / name).read_bytes().decode("utf-8", "replace")
        heading = re.search(r"^# +(.+?)\s*$", _FRONTMATTER.sub("", text, count=1), re.M)
        notes.append({"note": name, "title": heading.group(1) if heading else name[:-3],
                      "empty": not _says_something(ws, project, folder, name, text)})
    inside = [p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()] if base.is_dir() else []
    more = [n for n in inside if "/" in n and n not in NOTES and not any(part.startswith(".") for part in n.split("/"))]
    return {"folder": folder, "notes": notes, "folders": {top: sum(n.startswith(top + "/") for n in more) for top in sorted({n.split("/")[0] for n in more})}}


def read_note(ws, project, name):
    """One note of ``listing``, without its frontmatter."""
    found = listing(ws, project)
    if not found or name not in [n["note"] for n in found["notes"]]:
        raise ValidationError("The notebook of {} has no note called {}.".format(project["id"], name))
    path = "{}/{}".format(found["folder"], name)
    text = checked_target(ws.root, path).read_bytes().decode("utf-8", "replace")
    return {"note": name, "path": path, "text": _FRONTMATTER.sub("", text, count=1).lstrip("\r\n")}


def add_idea(ws, project, idea, day=None):
    """The change that adds a line at the end of the first section of IDEAS.md: ``(path, new bytes, state as read)``."""
    idea = single_line(idea, "Idea")
    path, text, end, state = _open_note(ws, project, "IDEAS.md")
    lines = text.splitlines()
    heads = [n for n, line in enumerate(lines) if line.startswith("## ")]
    start = heads[0] + 1 if heads else len(lines)
    stop = heads[1] if len(heads) > 1 else len(lines)
    section = [line for line in lines[start:stop] if line.strip() != PLACEHOLDER]
    while section and not section[-1].strip():
        section.pop()
    entry = "- {} ({})".format(idea, day or datetime.now().date().isoformat())
    lines = lines[:start] + (section or [""]) + [entry] + ([""] + lines[stop:] if lines[stop:] else [])
    return path, (end.join(lines).rstrip() + end).encode("utf-8"), state


def add_decision(ws, project, title, context, decision, alternatives="", consequences="", day=None):
    """The change that adds an entry at the top of DECISIONS.md: ``(path, new bytes, state of the file as read)``."""
    title = single_line(title, "Decision title")
    if not context.strip() or not decision.strip():
        raise ValidationError("Decision requires context and decision text.")
    path, text, end, state = _open_note(ws, project, "DECISIONS.md")
    heading = "### {} · {}".format(day or datetime.now().date().isoformat(), title)
    if heading in text.splitlines():
        raise ConflictError("DECISIONS.md already has \"{}\"; edit that entry.".format(heading[4:]))
    entry = [heading, "", "- **Status:** accepted"]
    entry += ["- **{}:** {}".format(label, " ".join(value.split())) for label, value in (
        ("Context", context), ("Decision", decision), ("Alternatives", alternatives), ("Consequences", consequences)) if value and value.strip()]
    lines = [line for line in text.splitlines() if line.strip() != PLACEHOLDER]
    if ENTRIES in lines:
        at = lines.index(ENTRIES) + 1
        before, after = lines[:at], lines[at:]
        while after and not after[0].strip():
            after.pop(0)
        lines = before + [""] + entry + ([""] + after if after else [])
    else:  # the user gave the note another shape: add at the end
        lines = [*lines, "", *entry]
    return path, (end.join(lines).rstrip() + end).encode("utf-8"), state


def import_plan(ws, project, files):
    """Copies of repository documents for the notebook: ``files`` is ``{repository path: bytes}``.

    A file that is already there with the same bytes is not written again; one with other bytes is a conflict."""
    folder = _existing(ws, project)
    changes, present = {}, []
    for relative, data in files.items():
        path = "{}/{}/{}".format(folder, IMPORTED, relative)
        safe_relative(relative, check_windows_reserved=True)
        target = checked_target(ws.root, path)
        if not target.exists():
            changes[path] = data
        elif target.is_file() and target.read_bytes() == data:
            present.append(path)
        else:
            raise ConflictError("{} is already in the vault with other contents; finish with that copy first.".format(path))
    return {"folder": folder, "changes": changes, "present": present}
