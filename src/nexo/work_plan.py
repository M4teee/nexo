"""Changes to a project, its tasks and its milestones, and the rules that make their progress honest."""

import copy
import os
import shlex
from pathlib import Path

from . import kickoff as ko
from . import notebook
from . import workflows as wf
from .errors import ConflictError, ValidationError
from .paths import checked_target, safe_relative
from .projects import inspect_repository
from .work_library import all_roles
from .work_model import (
    ACTIVITY, Check, MAX_BODY, OPEN_STATES, PRIORITIES, PROJECT, PROJECT_ID, PROJECT_STAGES, PROJECT_STATUS,
    PROJECT_TYPES, RUNS, TASK_KINDS, TASK_STATES, TASK_TRANSITIONS, accepted, actor, by_ident, criteria_of, current,
    dependency_cycle, dependency_status, empty_activity, empty_project, empty_runs, find_item, next_id, require_user,
    verification)

AGREE = ("show the user the command and, once they agree, record it with project.update "
          "{\"check_commands\": {\"<kind>\": [\"<command>\"]}, \"by\": \"user\"}")
PROJECT_FIELDS = ("name", "description", "purpose", "objectives", "type", "stage", "status", "priority", "rigor",
                  "start", "target", "completed", "repository", "docs", "stack", "instructions", "related",
                  "approvals", "check_commands", "labels", "course", "sources", "worker_commits")


def _project_fields(op, check, base):
    out = dict(base)
    if not base and op.get("type") == "personal":
        out["rigor"] = "light"  # something of one's own needs no formal definitions before it starts
    if "name" in op or not base:
        out["name"] = check.text(op.get("name"), "name", required=True, limit=120)
    if "description" in op:
        out["description"] = check.text(op.get("description"), "description", limit=4000, multiline=True)
    if "purpose" in op:
        out["purpose"] = check.text(op.get("purpose"), "purpose", limit=2000, multiline=True)
    if "objectives" in op:
        out["objectives"] = check.texts(op.get("objectives"), "objectives", 30)
    for key, options, default in (("type", PROJECT_TYPES, "software"), ("stage", PROJECT_STAGES, "idea"),
                                  ("status", PROJECT_STATUS, "active"), ("priority", PRIORITIES, "medium"),
                                  ("rigor", wf.RIGOR, "standard")):
        if key in op or key not in out:
            out[key] = check.choice(op.get(key), key, options, out.get(key, default))
    for key in ("start", "target", "completed"):
        if key in op:
            out[key] = check.day(op.get(key), key)
    if "repository" in op:
        repo = op.get("repository")
        if repo in (None, ""):
            out["repository"] = None
        elif not isinstance(repo, str) or not os.path.isabs(os.path.expanduser(repo)):
            check.fail("repository", "must be an absolute path to the project's checkout")
        else:
            out["repository"] = os.path.normpath(os.path.expanduser(repo))
    for key, limit in (("docs", 30), ("stack", 30), ("related", 30), ("labels", 50)):
        if key in op:
            out[key] = check.texts(op.get(key), key, limit)
    if "instructions" in op:
        out["instructions"] = check.text(op.get("instructions"), "instructions", limit=8000, multiline=True)
    if "approvals" in op:
        values = check.texts(op.get("approvals"), "approvals", 20, 40)
        unknown = [v for v in values if v not in wf.DEFAULT_APPROVALS]
        if unknown:
            check.fail("approvals", "unknown action(s) {}; known: {}".format(", ".join(unknown),
                                                                             ", ".join(wf.DEFAULT_APPROVALS)))
        out["approvals"] = values
    if "check_commands" in op:
        out["check_commands"] = _check_commands(check, op.get("check_commands"))
    if "worker_commits" in op:
        out["worker_commits"] = check.flag(op.get("worker_commits"), "worker_commits", None)
    if "course" in op:
        out["course"] = _vault_path(check, op.get("course"), "course")
    if "sources" in op:
        out["sources"] = _sources(check, op.get("sources"))
    return out


def _check_commands(check, value):
    """The commands that verify this project, by kind of evidence: {"test": ["python -m unittest"]}."""
    if not isinstance(value, dict) or not set(value) <= set(wf.COMMAND_KINDS):
        check.fail("check_commands", "must be an object of lists of commands by kind ({})".format(", ".join(wf.COMMAND_KINDS)))
        return {}
    out = {}
    for kind, commands in value.items():
        lines = check.texts(commands, "check_commands." + kind, 20, 500)
        try:
            normal = [_command_line(line) for line in lines]
        except ValueError as exc:
            check.fail("check_commands." + kind, "is not a command line ({})".format(exc))
            continue
        if normal:
            out[kind] = normal
    return out


def _words(line):
    if os.name != "nt":
        return shlex.split(line)
    lexer = shlex.shlex(line, posix=True, punctuation_chars=False)
    lexer.whitespace_split, lexer.escape, lexer.commenters = True, "", ""  # there a backslash belongs to a path
    return list(lexer)


def _command_line(line):
    """The command with one spelling. "cd <folder> && <command>" is a command of a folder of the repository."""
    words = _words(line)
    if len(words) > 3 and words[0] == "cd" and words[2] == "&&":
        folder = os.path.normpath(words[1])
        return shlex.join(words[3:]) if folder == "." else "cd {} && {}".format(shlex.quote(folder), shlex.join(words[3:]))
    return shlex.join(words)


def _vault_path(check, value, label):
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        check.fail(label, "must be a path inside the vault")
        return None
    try:
        return safe_relative(value.strip().rstrip("/")).as_posix()
    except ValidationError as exc:
        check.fail(label, "must be a path inside the vault, for example \"25-Courses/<Course>\" ({})".format(exc))
        return None


def _sources(check, value):
    """Course material the project relies on: where it is and what it is for. Nexo stores the path, never the content."""
    out = []
    if not isinstance(value, list) or len(value) > 60 or not all(isinstance(v, dict) for v in value):
        check.fail("sources", "must be a list (up to 60) of {\"path\", \"role\", \"note\"}")
        return out
    for n, item in enumerate(value, 1):
        label = "sources[{}]".format(n)
        check.unknown(item, ("path", "role", "note"), label)
        path = _vault_path(check, item.get("path"), label + ".path")
        if path is None:
            check.fail(label, "needs a path")
        role = check.choice(item.get("role"), label + ".role", ko.SOURCE_ROLES, "reference")
        note = check.text(item.get("note"), label + ".note", limit=300)
        out.append({"path": path, "role": role, **({"note": note} if note else {})})
    return out


def _keep_the_rules(ctx, op, fields, before):
    """What decides whether work is done, and what waits for the user, is not the agent's to loosen."""
    if wf.RIGOR.index(fields["rigor"]) < wf.RIGOR.index(before.get("rigor", "standard")):
        require_user(op, "lower the rigor of a project")
    gone = set(before.get("approvals", wf.DEFAULT_APPROVALS)) - set(fields.get("approvals", wf.DEFAULT_APPROVALS))
    if gone:
        require_user(op, "stop approving " + ", ".join(sorted(gone)))
    if before.get("repository") and fields.get("repository") != before["repository"] and (ctx.data["evidence"] or before.get("check_commands")):
        require_user(op, "change the repository of a project that has evidence or agreed commands")
    _agree_commands(op, fields, before)


def _agree_commands(op, fields, before):
    if fields.get("check_commands", {}) != before.get("check_commands", {}):
        require_user(op, "agree which commands verify a project (`check_commands`)")


def _check_course(ctx, fields, op):
    """The course folder and its material must exist in the vault when they are recorded."""
    if "course" in op and fields.get("course") and not checked_target(ctx.ws.root, fields["course"]).is_dir():
        raise ValidationError("The vault has no course folder {}; create the course first (the nexo-course "
                              "skill).".format(fields["course"]))
    gone = _missing_sources(ctx.ws.root, fields) if "sources" in op else []
    if gone:
        raise ValidationError("Not found in the vault: {}.".format(", ".join(gone)))


def _doubts(ctx, fields, before):
    """What is accepted but is probably a mistake: the page asks the user about it before it writes."""
    repository = fields.get("repository")
    if repository and repository != before.get("repository"):
        if not Path(repository).is_dir():
            ctx.warn("The repository folder does not exist on this machine: {}".format(repository))
        else:
            others = notebook.projects_of(ctx.ws, repository, besides=fields.get("id") or ctx.ws.project_id)
            if others:
                ctx.warn("Another project already uses this repository: {}".format(", ".join(others)))
    dates = fields.get("start"), fields.get("target")
    if all(dates) and dates[1] < dates[0] and dates != (before.get("start"), before.get("target")):
        ctx.warn("The target date ({}) is before the start ({}).".format(dates[1], dates[0]))


def _missing_sources(root, fields):
    gone = []
    for source in fields.get("sources") or []:
        try:
            found = checked_target(root, source["path"]).exists()
        except ValidationError:
            found = False
        if not found:
            gone.append(source["path"])
    return gone


def kickoff_state(root, data):
    """The kickoff checklist with the checks that need the disk: the repository and the course material."""
    repo, state = data["project"].get("repository"), None
    if repo:
        path = Path(repo)
        if not path.is_dir():
            state = "missing"
        elif Path(os.path.realpath(path)).is_relative_to(os.path.realpath(root)):
            state = "in_vault"
        else:
            state = "ok" if inspect_repository(repo)["git"] else "not_git"
    return dict(ko.checklist(data, {"repository": state, "sources_missing": _missing_sources(root, data["project"])}), repository=state)


def _project_create(ctx, op):
    check = Check()
    check.unknown(op, ("id", "notebook") + PROJECT_FIELDS, "project.create")
    pid = op.get("id")
    if not isinstance(pid, str) or not PROJECT_ID.match(pid):
        check.fail("id", "must be lowercase letters, digits and '-' (up to 48), for example \"billing-api\"")
    fields = _project_fields(op, check, {})
    wanted = op.get("notebook", True)
    if type(wanted) is not bool and not isinstance(wanted, str):
        check.fail("notebook", "must be a folder of the vault, or false for a project without private notes")
    check.done()
    _agree_commands(op, fields, {})
    if pid in ctx.ws.projects() or ctx.created_project:
        raise ValidationError("Project {} already exists.".format(pid))
    _check_course(ctx, fields, op)
    fields.setdefault("approvals", list(wf.DEFAULT_APPROVALS))
    data = empty_project()
    data["project"] = dict({"id": pid, "created": ctx.now, "updated": ctx.now}, **fields)
    ctx.ws.project_id = pid
    ctx.ws.data.update({PROJECT: data, RUNS: empty_runs(), ACTIVITY: empty_activity()})
    for name in (PROJECT, RUNS, ACTIVITY):
        ctx.ws.raw[name] = b""
        ctx.ws.states[name] = {"exists": False, "sha256": None, "mode": None}
    ctx.data, ctx.runs, ctx.activity = data, ctx.ws.data[RUNS], ctx.ws.data[ACTIVITY]
    ctx.created_project = pid
    ctx.result["project"] = pid
    _doubts(ctx, fields, {})
    ctx.log(actor(op), "project.create", pid, "created project " + fields["name"])
    if wanted is not False:
        _create_notebook(ctx, data["project"], wanted if isinstance(wanted, str) else None)


def _create_notebook(ctx, project, folder):
    try:
        ctx.notes = notebook.plan(ctx.ws, project, folder)
    except (ValidationError, ConflictError) as exc:
        if folder is not None:
            raise
        ctx.warn("The project has no private notebook: {}".format(exc))
        return
    project["notebook"] = ctx.notes["folder"]
    ctx.result["notebook"] = {"folder": ctx.notes["folder"], "create": sorted(ctx.notes["changes"]), "keep": ctx.notes["keep"]}


def _project_update(ctx, op):
    check = Check()
    check.unknown(op, PROJECT_FIELDS, "project.update")
    before = ctx.data["project"]
    fields = _project_fields(op, check, before)
    check.done()
    _keep_the_rules(ctx, op, fields, before)
    _check_course(ctx, fields, op)
    _doubts(ctx, fields, before)
    if fields.get("status") == "completed" and before.get("status") != "completed":
        open_tasks = [t["id"] for t in ctx.data["tasks"] if t["status"] in OPEN_STATES and not t.get("archived")]
        if open_tasks:
            raise ValidationError("The project still has open tasks ({}); finish, cancel or archive them before "
                                  "completing it.".format(", ".join(open_tasks[:10])))
        require_user(op, "complete a project")
        fields.setdefault("completed", ctx.now[:10])
    changed = sorted(k for k in fields if fields.get(k) != before.get(k))
    fields["updated"] = ctx.now
    ctx.data["project"] = fields
    ctx.result["changed"] = changed
    ctx.log(actor(op), "project.update", fields["id"], "changed " + (", ".join(changed) or "nothing"))


def _project_delete(ctx, op):
    """Take out a project that was created by mistake. One with anything in it is archived instead."""
    check = Check()
    check.unknown(op, (), "project.delete")
    check.done()
    require_user(op, "delete a project")
    project = ctx.data["project"]
    kept = [key for key in ("tasks", "milestones", "artifacts", "evidence", "prompts", "sessions") if ctx.data[key]]
    kept += ["runs"] if ctx.runs["runs"] or ctx.ws.lost else []
    if kept:
        raise ValidationError("Project {} is not empty ({}): archive it instead.".format(project["id"], ", ".join(kept)))
    ctx.delete = notebook.untouched(ctx.ws, project)
    ctx.result["deleted"] = project["id"]


TASK_FIELDS = ("title", "description", "priority", "kind", "role", "assignee", "labels", "milestone", "parent",
               "depends_on", "related", "acceptance", "due", "estimate", "actual", "requirements", "artifacts",
               "paths", "checks", "run", "prompt")


def _task_fields(ctx, op, check, base):
    out = dict(base)
    if "title" in op or not base:
        out["title"] = check.text(op.get("title"), "title", required=True, limit=200)
    if "description" in op:
        out["description"] = check.text(op.get("description"), "description", limit=MAX_BODY, multiline=True)
    for key, options, default in (("priority", PRIORITIES, "medium"), ("kind", TASK_KINDS, "feature")):
        if key in op or key not in out:
            out[key] = check.choice(op.get(key), key, options, out.get(key, default))
    for key in ("role", "assignee", "milestone", "parent", "run", "prompt"):
        if key in op:
            out[key] = check.text(op.get(key), key, limit=80) or None
    if out.get("role"):
        roles = all_roles(ctx.library)
        if out["role"] not in roles:
            check.fail("role", "unknown role {!r}; known: {}".format(out["role"], ", ".join(sorted(roles))))
    for key in ("labels", "depends_on", "related", "requirements", "artifacts"):
        if key in op:
            out[key] = sorted(set(check.texts(op.get(key), key, 100, 80)))
    if "paths" in op:
        paths = check.texts(op.get("paths"), "paths", 50, 200)
        for p in paths:
            if p.startswith("/") or ".." in p.split("/"):
                check.fail("paths", "must be repository-relative globs without '..': {}".format(p))
        out["paths"] = paths
    if "checks" in op:
        checks = check.texts(op.get("checks"), "checks", 10, 20)
        bad = [c for c in checks if c not in wf.EVIDENCE_KINDS]
        if bad:
            check.fail("checks", "unknown evidence kind(s) {}".format(", ".join(bad)))
        out["checks"] = checks
    if "acceptance" in op:
        texts = check.texts(op.get("acceptance"), "acceptance", 40, 600)
        previous = {c["text"]: c for c in base.get("acceptance") or []}
        out["acceptance"] = []
        for n, text in enumerate(texts, 1):
            old = previous.get(text)
            out["acceptance"].append(old if old else {"id": "c{}".format(n), "text": text, "met": False})
        for n, crit in enumerate(out["acceptance"], 1):
            crit["id"] = "c{}".format(n)
    if "due" in op:
        out["due"] = check.day(op.get("due"), "due")
    for key in ("estimate", "actual"):
        if key in op:
            out[key] = check.number(op.get(key), key, 0, 10000)
    return out


def _task_add(ctx, op):
    check = Check()
    check.unknown(op, TASK_FIELDS + ("status", "id"), "task.add")
    fields = _task_fields(ctx, op, check, {})
    status = check.choice(op.get("status"), "status", ("backlog", "ready"), "backlog")
    check.done()
    tid = next_id(ctx.data, "T")
    task = dict({"id": tid, "status": status, "created": ctx.now, "updated": ctx.now, "comments": [],
                 "history": [{"at": ctx.now, "to": status, "by": actor(op)}]}, **fields)
    ctx.data["tasks"].append(task)
    _check_task_refs(ctx, task)
    ctx.result.setdefault("created", []).append(tid)
    ctx.log(actor(op), "task.add", tid, task["title"])


def _check_task_refs(ctx, task):
    by_id = by_ident(ctx.data["tasks"])
    for dep in task.get("depends_on") or []:
        if dep not in by_id:
            raise ValidationError("Task {} depends on unknown task {}.".format(task["id"], dep))
    if task.get("parent") and task["parent"] not in by_id:
        raise ValidationError("Task {} has an unknown parent {}.".format(task["id"], task["parent"]))
    if task.get("milestone"):
        find_item(ctx.data["milestones"], task["milestone"], "milestone")
    for art in task.get("requirements") or []:
        find_item(ctx.data["artifacts"], art, "artifact")
    if task.get("run"):
        find_item(ctx.runs["runs"], task["run"], "run")
    cycle = dependency_cycle(ctx.data["tasks"])
    if cycle:
        raise ValidationError("That would create a dependency cycle: " + " -> ".join(cycle))


def _task_update(ctx, op):
    check = Check()
    check.unknown(op, TASK_FIELDS + ("id",), "task.update")
    task = find_item(ctx.data["tasks"], op.get("id"), "task")
    if task.get("archived"):
        raise ValidationError("Task {} is archived.".format(task["id"]))
    fields = _task_fields(ctx, op, check, copy.deepcopy(task))
    check.done()
    changed = sorted(k for k in fields if fields.get(k) != task.get(k))
    if any(h.get("to") not in ("backlog", "ready") for h in task.get("history") or ()):  # before it starts, it is still planning
        if set(task.get("checks") or ()) - set(fields.get("checks") or ()):
            require_user(op, "take a check out of a task that has started")
        if {c["text"] for c in criteria_of(task) if not c.get("met")} - {c["text"] for c in criteria_of(fields)}:
            require_user(op, "take out or reword an acceptance criterion that is not met in a task that has started")
    task.update(fields, updated=ctx.now)
    _check_task_refs(ctx, task)
    if task["status"] == "done" and set(changed) & {"acceptance", "requirements", "depends_on"}:
        ctx.warn("Task {} is done; its acceptance criteria or references changed, so reopen it if it must be "
                 "verified again.".format(task["id"]))
    ctx.log(actor(op), "task.update", task["id"], "changed " + (", ".join(changed) or "nothing"))


def _task_move(ctx, op):
    check = Check()
    check.unknown(op, ("id", "to", "reason", "force", "mistake"), "task.move")
    task = find_item(ctx.data["tasks"], op.get("id"), "task")
    to = check.choice(op.get("to"), "to", TASK_STATES)
    reason = check.text(op.get("reason"), "reason", limit=600)
    mistake = check.flag(op.get("mistake"), "mistake")
    check.done()
    by = actor(op)
    frm = task["status"]
    if mistake:
        require_user(op, "say that a task was finished by mistake")
    if task.get("archived"):
        raise ValidationError("Task {} is archived.".format(task["id"]))
    if to == frm:
        raise ValidationError("Task {} is already {}.".format(task["id"], to))
    if to not in TASK_TRANSITIONS[frm]:
        raise ValidationError("Task {} cannot go from {} to {}; from {} it can go to: {}.".format(
            task["id"], frm, to, frm, ", ".join(TASK_TRANSITIONS[frm])))
    by_id = by_ident(ctx.data["tasks"])
    if to == "in_progress":
        blockers = dependency_status(by_id, task)
        if blockers:
            raise ValidationError("Task {} waits for {} (not done yet); finish them first or move it to blocked "
                                  "with a reason.".format(task["id"], ", ".join(blockers)))
    if to == "blocked" and not reason:
        raise ValidationError("Say what blocks task {} (\"reason\").".format(task["id"]))
    if frm in ("done", "cancelled") and not reason:
        raise ValidationError("Say why task {} is reopened (\"reason\").".format(task["id"]))
    if to == "cancelled":
        dependents = [t["id"] for t in ctx.data["tasks"] if task["id"] in (t.get("depends_on") or [])
                      and t["status"] in OPEN_STATES]
        if dependents:
            ctx.warn("Open tasks depend on {}: {}; remove the dependency or cancel them too.".format(
                task["id"], ", ".join(dependents)))
    if to == "done":
        _done_guard(ctx, task, by_id, by)
    task["status"] = to
    task["updated"] = ctx.now
    entry = {"at": ctx.now, "from": frm, "to": to, "by": by}
    if reason:
        entry["reason"] = reason
    task.setdefault("history", []).append(entry)
    if frm == "done" and not mistake:  # finished by mistake: its checks still hold
        task["reopened_after"] = ctx.data.get("counters", {}).get("E", 0)
    if frm in ("done", "cancelled") and task.pop("waiver", None):
        ctx.warn("The waiver of {} ended with its reopening: it has to be verified, or waived again.".format(task["id"]))
    ctx.result.setdefault("moved", []).append({"task": task["id"], "from": frm, "to": to})
    if to == "done" and frm in ("in_review", "verification"):
        for dep in ctx.data["tasks"]:
            if task["id"] in (dep.get("depends_on") or []) and dep["status"] in ("backlog", "blocked") and \
                    not dependency_status(by_id, dep):
                ctx.result.setdefault("unblocked", []).append(dep["id"])
    ctx.log(by, "task.move", task["id"], "{} -> {}{}".format(frm, to, ": " + reason if reason else ""))


def _done_guard(ctx, task, by_id, by):
    problems = []
    rigor = ctx.data["project"].get("rigor", "standard")
    criteria = criteria_of(task)
    unmet = [c["id"] + " " + c["text"][:60] for c in criteria if not c.get("met")]
    if unmet:
        problems.append("acceptance criteria not met: " + "; ".join(unmet[:5]))
    if not criteria and rigor != "light":
        problems.append("it has no acceptance criteria (the project's rigor is {}); add them".format(rigor))
    state = verification(current(ctx.data), task)
    if not accepted(ctx.data, state["state"]):
        detail = {"none": "no evidence recorded" + (" since it was reopened ({} is from before)".format(
            ", ".join(state["earlier"])) if state.get("earlier") else ""), "reviewed": "only an agent's review is on record; run an agreed check with "
                  "`nexo work evidence run`, or record the user's own review (\"by\": \"user\") or waiver", "pending": "evidence missing for {}".format(
            ", ".join(state.get("missing") or []) or "a passing check"), "failed": "checks failed: {}".format(
            ", ".join(state.get("failed") or []))}[state["state"]]
        if state.get("stale"):
            unreadable = {e["id"]: e["unreadable"] for e in current(ctx.data)["evidence"] if e.get("unreadable") and e["id"] in state["stale"]}
            detail += " (the code that {} checked cannot be compared: {})".format(", ".join(unreadable), next(iter(unreadable.values()))) \
                if unreadable else " (the code changed after {} passed: run the check again)".format(", ".join(state["stale"]))
        unproven = [e for e in current(ctx.data)["evidence"] if e["id"] in state.get("unverified_claims", ())]
        moved = [e["id"] for e in unproven if e.get("changed_while_running")]
        other = [e["id"] for e in unproven if (e.get("agreed") is False or e.get("superseded")) and e["id"] not in moved]
        claims = [e["id"] for e in unproven if e["id"] not in other + moved]
        if moved:
            detail += " (the code changed while {} ran: run the check again)".format(", ".join(moved))
        if claims:
            detail += " (reported passes {} are claims: run the checks with `nexo work evidence run`)".format(
                ", ".join(claims))
        if other:
            detail += " ({} ran a command the user has not agreed as a check of this project: {})".format(
                ", ".join(other), AGREE)
        problems.append("verification has not passed: " + detail)
    children = [t["id"] for t in ctx.data["tasks"] if t.get("parent") == task["id"] and t["status"] not in
                ("done", "cancelled") and not t.get("archived")]
    if children:
        problems.append("subtasks still open: " + ", ".join(children))
    if dependency_status(by_id, task):
        problems.append("dependencies not done: " + ", ".join(dependency_status(by_id, task)))
    if problems:
        raise ValidationError("Task {} cannot be done yet: {}.".format(task["id"], "; ".join(problems)))
    if state.get("not_run"):
        ctx.warn("{} was verified without running {}, agreed for this project too: run it if this task can affect it.".format(
            task["id"], ", ".join("`{}`".format(c) for c in state["not_run"][:5])))


def _task_criteria(ctx, op):
    check = Check()
    check.unknown(op, ("id", "criterion", "met", "note"), "task.criteria")
    task = find_item(ctx.data["tasks"], op.get("id"), "task")
    met = check.flag(op.get("met"), "met", True)
    note = check.text(op.get("note"), "note", limit=600)
    check.done()
    wanted = op.get("criterion")
    crit = None
    for c in criteria_of(task):
        if wanted in (c["id"], c["text"]) or (type(wanted) is int and c["id"] == "c{}".format(wanted)):
            crit = c
    if crit is None:
        raise ValidationError("Task {} has no criterion {!r} (ids: {}).".format(
            task["id"], wanted, ", ".join(c["id"] for c in criteria_of(task)) or "none"))
    crit.update(met=met, by=actor(op), at=ctx.now)
    if note:
        crit["note"] = note
    task["updated"] = ctx.now
    ctx.log(actor(op), "task.criteria", task["id"], "{} {}".format(crit["id"], "met" if met else "not met"))


def _task_comment(ctx, op):
    check = Check()
    check.unknown(op, ("id", "text"), "task.comment")
    task = find_item(ctx.data["tasks"], op.get("id"), "task")
    text = check.text(op.get("text"), "text", required=True, limit=8000, multiline=True)
    check.done()
    task.setdefault("comments", []).append({"at": ctx.now, "by": actor(op), "text": text})
    task["updated"] = ctx.now
    ctx.log(actor(op), "task.comment", task["id"], text[:120])


def _task_waive(ctx, op):
    check = Check()
    check.unknown(op, ("id", "reason"), "task.waive")
    task = find_item(ctx.data["tasks"], op.get("id"), "task")
    reason = check.text(op.get("reason"), "reason", required=True, limit=600)
    check.done()
    require_user(op, "waive verification")
    task["waiver"] = {"by": "user", "at": ctx.now, "reason": reason}
    task["updated"] = ctx.now
    ctx.log("user", "task.waive", task["id"], reason)


def _task_archive(ctx, op):
    check = Check()
    check.unknown(op, ("id", "reason", "restore"), "task.archive")
    task = find_item(ctx.data["tasks"], op.get("id"), "task")
    reason = check.text(op.get("reason"), "reason", limit=600)
    restore = check.flag(op.get("restore"), "restore")
    check.done()
    if restore:
        task.pop("archived", None)
        ctx.log(actor(op), "task.archive", task["id"], "restored")
        return
    if task["status"] not in ("done", "cancelled", "backlog"):
        raise ValidationError("Only done, cancelled or backlog tasks can be archived; task {} is {}.".format(
            task["id"], task["status"]))
    dependents = [t["id"] for t in ctx.data["tasks"] if task["id"] in (t.get("depends_on") or [])
                  and t["status"] in OPEN_STATES and not t.get("archived")]
    if dependents and task["status"] != "done":
        raise ValidationError("Open tasks depend on {}: {}.".format(task["id"], ", ".join(dependents)))
    task["archived"] = {"at": ctx.now, "by": actor(op), "reason": reason}
    ctx.log(actor(op), "task.archive", task["id"], reason or "archived")


MILESTONE_FIELDS = ("title", "description", "target", "criteria", "deliverables")


def _milestone_fields(op, check, base):
    out = dict(base)
    if "title" in op or not base:
        out["title"] = check.text(op.get("title"), "title", required=True, limit=200)
    if "description" in op:
        out["description"] = check.text(op.get("description"), "description", limit=4000, multiline=True)
    if "target" in op:
        out["target"] = check.day(op.get("target"), "target")
    if "criteria" in op:
        previous = {c["text"]: c for c in base.get("criteria") or []}
        out["criteria"] = [previous.get(t) or {"text": t, "met": False}
                           for t in check.texts(op.get("criteria"), "criteria", 30, 600)]
        for n, c in enumerate(out["criteria"], 1):
            c["id"] = "c{}".format(n)
    if "deliverables" in op:
        previous = {d["text"]: d for d in base.get("deliverables") or []}
        out["deliverables"] = [previous.get(t) or {"text": t, "done": False}
                               for t in check.texts(op.get("deliverables"), "deliverables", 30, 600)]
        for n, d in enumerate(out["deliverables"], 1):
            d["id"] = "d{}".format(n)
    return out


def _milestone_tasks(ctx, op, check, ms):
    """``"tasks"`` is the whole list of tasks of a delivery: the ones it names come in, the others go out."""
    wanted = check.texts(op.get("tasks"), "tasks", 500, 80)
    check.done()
    if ms["status"] == "closed":
        raise ValidationError("Milestone {} is closed: reopen it before you change its tasks.".format(ms["id"]))
    for tid in wanted:
        task = find_item(ctx.data["tasks"], tid, "task")
        if task.get("archived"):
            raise ValidationError("Task {} is archived.".format(tid))
        before = task.get("milestone")
        if before and before != ms["id"]:
            ctx.warn("Task {} was in {}: it is in {} now.".format(tid, before, ms["id"]))
        if before != ms["id"]:
            task.update(milestone=ms["id"], updated=ctx.now)
    freed = [t for t in ctx.data["tasks"] if t.get("milestone") == ms["id"] and not t.get("archived") and t["id"] not in wanted]
    for task in freed:
        task.update(milestone=None, updated=ctx.now)
    if freed:
        ctx.result["freed"] = [t["id"] for t in freed]


def _milestone_add(ctx, op):
    check = Check()
    check.unknown(op, MILESTONE_FIELDS + ("tasks",), "milestone.add")
    fields = _milestone_fields(op, check, {})
    check.done()
    mid = next_id(ctx.data, "M")
    ctx.data["milestones"].append(dict({"id": mid, "status": "open", "created": ctx.now}, **fields))
    if "tasks" in op:
        _milestone_tasks(ctx, op, check, ctx.data["milestones"][-1])
    ctx.result.setdefault("created", []).append(mid)
    ctx.log(actor(op), "milestone.add", mid, fields["title"])


def _milestone_update(ctx, op):
    check = Check()
    check.unknown(op, MILESTONE_FIELDS + ("id", "tasks", "criterion", "deliverable", "met", "done", "artifact", "close",
                                          "reopen", "reason"), "milestone.update")
    ms = find_item(ctx.data["milestones"], op.get("id"), "milestone")
    fields = _milestone_fields(op, check, copy.deepcopy(ms))
    check.done()
    ms.update(fields)
    if "tasks" in op:
        _milestone_tasks(ctx, op, check, ms)
    if op.get("criterion") is not None:
        crit = next((c for c in ms.get("criteria") or [] if op["criterion"] in (c["id"], c["text"])), None)
        if crit is None:
            raise ValidationError("Milestone {} has no criterion {!r}.".format(ms["id"], op["criterion"]))
        crit.update(met=op.get("met", True) is True, by=actor(op), at=ctx.now)
    if op.get("deliverable") is not None:
        item = next((d for d in ms.get("deliverables") or [] if op["deliverable"] in (d["id"], d["text"])), None)
        if item is None:
            raise ValidationError("Milestone {} has no deliverable {!r}.".format(ms["id"], op["deliverable"]))
        item.update(done=op.get("done", True) is True, by=actor(op), at=ctx.now)
        if op.get("artifact"):
            find_item(ctx.data["artifacts"], op["artifact"], "artifact")
            item["artifact"] = op["artifact"]
    if op.get("close"):
        require_user(op, "close a milestone")
        progress = milestone_progress(ctx.data, ms)
        if progress["blocking"]:
            raise ValidationError("Milestone {} cannot close: {}.".format(ms["id"], "; ".join(progress["blocking"])))
        ms.update(status="closed", closed=ctx.now)
    if op.get("reopen"):
        if not op.get("reason"):
            raise ValidationError("Say why the milestone is reopened (\"reason\").")
        ms.update(status="open", reopened={"at": ctx.now, "reason": op["reason"]})
    ctx.log(actor(op), "milestone.update", ms["id"], "updated" + (" and closed" if op.get("close") else ""))


def _milestone_delete(ctx, op):
    """Take a delivery out of the plan. Its tasks stay, without a delivery."""
    check = Check()
    check.unknown(op, ("id",), "milestone.delete")
    check.done()
    ms = find_item(ctx.data["milestones"], op.get("id"), "milestone")
    require_user(op, "delete a milestone")
    runs = [r["id"] for r in ctx.runs["runs"] if r.get("milestone") == ms["id"]]
    reqs = [a["id"] for a in ctx.data["artifacts"] if (a.get("meta") or {}).get("milestone") == ms["id"]]
    if runs or reqs:
        raise ValidationError("Milestone {} is used by {}: change it instead of deleting it.".format(ms["id"], ", ".join(runs + reqs)))
    freed = [t for t in ctx.data["tasks"] if t.get("milestone") == ms["id"]]
    for task in freed:
        task.update(milestone=None, updated=ctx.now)
    ctx.data["milestones"].remove(ms)
    ctx.result["freed"] = [t["id"] for t in freed]
    ctx.log(actor(op), "milestone.delete", ms["id"], ms["title"])


def milestone_progress(data, ms):
    tasks = [t for t in data["tasks"] if t.get("milestone") == ms["id"] and t["status"] != "cancelled"
             and not (t.get("archived") and t["status"] != "done")]
    done = [t for t in tasks if t["status"] == "done"]
    blocking = []
    if len(done) < len(tasks):
        blocking.append("{} of {} tasks are not done".format(len(tasks) - len(done), len(tasks)))
    unmet = [c["id"] for c in ms.get("criteria") or [] if not c.get("met")]
    if unmet:
        blocking.append("criteria not met: " + ", ".join(unmet))
    missing = [d["id"] for d in ms.get("deliverables") or [] if not d.get("done")]
    if missing:
        blocking.append("deliverables missing: " + ", ".join(missing))
    if not tasks and not ms.get("criteria"):
        blocking.append("it has no tasks and no criteria to check")
    return {"tasks": len(tasks), "done": len(done), "task_ids": [t["id"] for t in tasks], "blocking": blocking,
            "state": "closed" if ms["status"] == "closed" else ("ready_to_close" if not blocking else "open")}


HANDLERS = {
    "project.create": _project_create, "project.update": _project_update, "project.delete": _project_delete,
    "task.add": _task_add, "task.update": _task_update, "task.move": _task_move, "task.criteria": _task_criteria,
    "task.comment": _task_comment, "task.waive": _task_waive, "task.archive": _task_archive,
    "milestone.add": _milestone_add, "milestone.update": _milestone_update,
    "milestone.delete": _milestone_delete,
}
