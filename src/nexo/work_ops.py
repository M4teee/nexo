"""Every change a project accepts: one handler per action (``HANDLERS``), run on records in memory.

The rules that make progress honest are enforced here:

- a task becomes ``done`` only from review or verification, with its acceptance criteria met and verification that
  passed: a check Nexo ran, or a review or waiver by the user. A review recorded by an agent is shown as such and is
  enough only in projects with ``light`` rigor;
- automated checks (tests, builds, linters, scope checks) count as evidence only when Nexo ran the command
  (``evidence_run``); an agent's report of a passing test is stored as a claim;
- approvals (stages, requirements, decisions, prompts, milestones, waivers) must come from the user (``"by": "user"``,
  which the agent sends only after the user said so; Nexo cannot tell people from agents, so this is a protocol the
  skill enforces and the history records);
- a dependency cycle, a broken reference or an invalid transition leaves the files untouched.
"""

import copy
import hashlib
import json
import os
import shlex
from pathlib import Path

from . import kickoff as ko
from . import prompts
from . import workflows as wf
from .errors import ValidationError
from .paths import checked_target, safe_relative
from .projects import inspect_repository
from .work_model import (
    ACTIVITY, ARTIFACT_KINDS, ARTIFACT_STATES, ARTIFACT_TRANSITIONS, ASSIGNMENT_STATES, Check, EVIDENCE_STATUSES,
    LIBRARY, MAX_BODY, OPEN_STATES, PRIORITIES, PROJECT, PROJECT_ID, PROJECT_STAGES, PROJECT_STATUS, PROJECT_TYPES,
    RUNS, RUNTIMES, SESSION_KINDS, TASK_KINDS, TASK_STATES, TASK_TRANSITIONS, accepted, actor, by_ident, criteria_of,
    current, dependency_cycle, dependency_status, empty_activity, empty_project, empty_runs, find_item, next_id,
    require_user, verification)


# ---------------------------------------------------------------- change handlers

class Ctx:
    """One change being applied in memory."""

    def __init__(self, ws, now, result):
        self.ws, self.now, self.result = ws, now, result
        self.data = ws.data.get(PROJECT)
        self.runs = ws.data.get(RUNS)
        self.activity = ws.data.get(ACTIVITY)
        self.library = ws.data[LIBRARY]
        self.created_project = None

    def log(self, by, action, target, summary, **extra):
        if self.activity is None:
            return
        events = self.activity["events"]
        entry = {"n": (events[-1]["n"] + 1) if events else 1, "at": self.now, "by": by, "action": action,
                 "target": target, "summary": summary[:300]}
        entry.update({k: v for k, v in extra.items() if v is not None})
        events.append(entry)

    def warn(self, message):
        self.result.setdefault("warnings", []).append(message)

PROJECT_FIELDS = ("name", "description", "purpose", "objectives", "type", "stage", "status", "priority", "rigor",
                  "start", "target", "completed", "repository", "docs", "stack", "instructions", "related",
                  "approvals", "check_commands", "labels", "course", "sources", "worker_commits")


def _project_fields(op, check, base):
    out = dict(base)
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


def _command_line(line):
    """The command with one spelling. "cd <folder> && <command>" is a command of a folder of the repository."""
    words = shlex.split(line)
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
    return ko.checklist(data, {"repository": state, "sources_missing": _missing_sources(root, data["project"])})


def _project_create(ctx, op):
    check = Check()
    check.unknown(op, ("id",) + PROJECT_FIELDS, "project.create")
    pid = op.get("id")
    if not isinstance(pid, str) or not PROJECT_ID.match(pid):
        check.fail("id", "must be lowercase letters, digits and '-' (up to 48), for example \"billing-api\"")
    fields = _project_fields(op, check, {})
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
    if fields.get("repository") and not Path(fields["repository"]).is_dir():
        ctx.warn("The repository folder does not exist on this machine: {}".format(fields["repository"]))
    ctx.log(actor(op), "project.create", pid, "created project " + fields["name"])


def _project_update(ctx, op):
    check = Check()
    check.unknown(op, PROJECT_FIELDS, "project.update")
    before = ctx.data["project"]
    fields = _project_fields(op, check, before)
    check.done()
    _keep_the_rules(ctx, op, fields, before)
    _check_course(ctx, fields, op)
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
    check.unknown(op, ("id", "to", "reason", "force"), "task.move")
    task = find_item(ctx.data["tasks"], op.get("id"), "task")
    to = check.choice(op.get("to"), "to", TASK_STATES)
    reason = check.text(op.get("reason"), "reason", limit=600)
    check.done()
    by = actor(op)
    frm = task["status"]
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
        detail = {"none": "no evidence recorded", "reviewed": "only an agent's review is on record; run an agreed check with "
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


def _milestone_add(ctx, op):
    check = Check()
    check.unknown(op, MILESTONE_FIELDS, "milestone.add")
    fields = _milestone_fields(op, check, {})
    check.done()
    mid = next_id(ctx.data, "M")
    ctx.data["milestones"].append(dict({"id": mid, "status": "open", "created": ctx.now}, **fields))
    ctx.result.setdefault("created", []).append(mid)
    ctx.log(actor(op), "milestone.add", mid, fields["title"])


def _milestone_update(ctx, op):
    check = Check()
    check.unknown(op, MILESTONE_FIELDS + ("id", "criterion", "deliverable", "met", "done", "artifact", "close",
                                          "reopen", "reason"), "milestone.update")
    ms = find_item(ctx.data["milestones"], op.get("id"), "milestone")
    fields = _milestone_fields(op, check, copy.deepcopy(ms))
    check.done()
    ms.update(fields)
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
    return {"tasks": len(tasks), "done": len(done), "blocking": blocking,
            "state": "closed" if ms["status"] == "closed" else ("ready_to_close" if not blocking else "open")}


ARTIFACT_FIELDS = ("kind", "title", "body", "status", "links", "tags", "private", "meta", "run", "task", "source")


def _artifact_add(ctx, op):
    check = Check()
    check.unknown(op, ARTIFACT_FIELDS, "artifact.add")
    kind = check.choice(op.get("kind"), "kind", tuple(ARTIFACT_KINDS))
    if op.get("kind") is None:
        check.fail("kind", "is required: one of " + ", ".join(ARTIFACT_KINDS))
    title = check.text(op.get("title"), "title", required=True, limit=200)
    body = check.text(op.get("body"), "body", limit=MAX_BODY, multiline=True) or ""
    links = sorted(set(check.texts(op.get("links"), "links", 50, 40)))
    tags = check.texts(op.get("tags"), "tags", 20, 40)
    private = check.flag(op.get("private"), "private")
    meta = op.get("meta") or {}
    if not isinstance(meta, dict) or len(json.dumps(meta)) > 4000:
        check.fail("meta", "must be a small object (likelihood, impact, mitigation, owner...)")
    check.done()
    family = ARTIFACT_KINDS[kind][0]
    status = op.get("status") or ("approved" if family == "knowledge" else "draft")
    if status not in ("draft", "proposed", "approved"):
        raise ValidationError("A new artifact starts as draft, proposed or approved.")
    if status == "approved" and family in ("spec", "decision"):
        require_user(op, "approve a {}".format(kind))
    for link in links:
        find_item(ctx.data["artifacts"], link, "artifact")
    aid = next_id(ctx.data, ARTIFACT_KINDS[kind][1])
    art = {"id": aid, "kind": kind, "title": title, "body": body, "status": status, "version": 1, "links": links,
           "tags": tags, "private": private, "meta": meta, "created": ctx.now, "updated": ctx.now, "revisions": [],
           "by": actor(op)}
    for key in ("run", "task", "source"):
        if op.get(key):
            art[key] = str(op[key])[:40]
    if art.get("run"):
        find_item(ctx.runs["runs"], art["run"], "run")
    if art.get("task"):
        find_item(ctx.data["tasks"], art["task"], "task")
    ctx.data["artifacts"].append(art)
    ctx.result.setdefault("created", []).append(aid)
    ctx.log(actor(op), "artifact.add", aid, "{} {}".format(kind, title))


def _artifact_update(ctx, op):
    check = Check()
    check.unknown(op, ("id", "title", "body", "links", "tags", "private", "meta", "run", "task", "note"),
                  "artifact.update")
    art = find_item(ctx.data["artifacts"], op.get("id"), "artifact")
    if art["status"] == "superseded":
        raise ValidationError("Artifact {} is superseded; change its successor {}.".format(
            art["id"], art.get("superseded_by")))
    new = {}
    if "title" in op:
        new["title"] = check.text(op.get("title"), "title", required=True, limit=200)
    if "body" in op:
        new["body"] = check.text(op.get("body"), "body", limit=MAX_BODY, multiline=True) or ""
    if "links" in op:
        new["links"] = sorted(set(check.texts(op.get("links"), "links", 50, 40)))
    if "tags" in op:
        new["tags"] = check.texts(op.get("tags"), "tags", 20, 40)
    if "private" in op:
        new["private"] = check.flag(op.get("private"), "private")
    if "meta" in op:
        if not isinstance(op["meta"], dict):
            check.fail("meta", "must be an object")
        new["meta"] = op["meta"]
    note = check.text(op.get("note"), "note", limit=600)
    check.done()
    for link in new.get("links", []):
        find_item(ctx.data["artifacts"], link, "artifact")
        if link == art["id"]:
            raise ValidationError("An artifact cannot link to itself.")
    if op.get("run"):
        find_item(ctx.runs["runs"], op["run"], "run")
    if op.get("task"):
        find_item(ctx.data["tasks"], op["task"], "task")
    for key in ("run", "task"):
        if key in op:
            art[key] = op[key] or None
    content_changed = any(new.get(k, art[k]) != art[k] for k in ("title", "body"))
    if content_changed:
        art["revisions"].append({"version": art["version"], "title": art["title"], "body": art["body"],
                                 "status": art["status"], "at": art["updated"], "note": note})
        art["version"] += 1
        family = ARTIFACT_KINDS[art["kind"]][0]
        if art["status"] == "approved" and family in ("spec", "decision"):
            art["status"] = "proposed"
            affected = [t["id"] for t in ctx.data["tasks"] if art["id"] in (t.get("requirements") or [])]
            ctx.warn("{} changed after approval: it is proposed again (version {}) and needs the user's approval. "
                     "Tasks that reference it: {}.".format(art["id"], art["version"], ", ".join(affected) or "none"))
            done = [t for t in affected if by_ident(ctx.data["tasks"])[t]["status"] == "done"]
            if done:
                ctx.warn("Done tasks {} were verified against the previous version.".format(", ".join(done)))
    art.update(new, updated=ctx.now)
    ctx.log(actor(op), "artifact.update", art["id"], "version {}".format(art["version"]) if content_changed
            else "metadata")


def _artifact_status(ctx, op):
    check = Check()
    check.unknown(op, ("id", "to", "reason", "superseded_by"), "artifact.status")
    art = find_item(ctx.data["artifacts"], op.get("id"), "artifact")
    to = check.choice(op.get("to"), "to", ARTIFACT_STATES)
    reason = check.text(op.get("reason"), "reason", limit=600)
    check.done()
    if to not in ARTIFACT_TRANSITIONS[art["status"]]:
        raise ValidationError("Artifact {} cannot go from {} to {}.".format(art["id"], art["status"], to))
    family = ARTIFACT_KINDS[art["kind"]][0]
    if to in ("approved", "rejected") and family in ("spec", "decision"):
        require_user(op, "approve or reject a {}".format(art["kind"]))
    if to == "superseded":
        successor = find_item(ctx.data["artifacts"], op.get("superseded_by"), "artifact")
        if successor["id"] == art["id"]:
            raise ValidationError("An artifact cannot supersede itself.")
        art["superseded_by"] = successor["id"]
    art["status"] = to
    art["updated"] = ctx.now
    art.setdefault("status_history", []).append({"at": ctx.now, "to": to, "by": actor(op), "reason": reason})
    ctx.log(actor(op), "artifact.status", art["id"], "-> {}".format(to) + (": " + reason if reason else ""))


EVIDENCE_FIELDS = ("kind", "name", "status", "summary", "tasks", "artifacts", "run", "stage", "command", "exit_code")
AGREE = ("show the user the command and, once they agree, record it with project.update "
          "{\"check_commands\": {\"<kind>\": [\"<command>\"]}, \"by\": \"user\"}")


def evidence_add(ctx, op, captured=None):
    check = Check()
    check.unknown(op, EVIDENCE_FIELDS, "evidence.add")
    kind = check.choice(op.get("kind"), "kind", wf.EVIDENCE_KINDS)
    status = check.choice(op.get("status"), "status", EVIDENCE_STATUSES)
    name = check.text(op.get("name"), "name", limit=120) or kind
    summary = check.text(op.get("summary"), "summary", limit=4000, multiline=True)
    tasks = check.texts(op.get("tasks"), "tasks", 50, 40)
    artifacts = check.texts(op.get("artifacts"), "artifacts", 50, 40)
    if kind is None or status is None:
        check.fail("evidence", "kind and status are required")
    check.done()
    for t in tasks:
        find_item(ctx.data["tasks"], t, "task")
    for a in artifacts:
        find_item(ctx.data["artifacts"], a, "artifact")
    if op.get("run"):
        run = find_item(ctx.runs["runs"], op["run"], "run")
        if op.get("stage"):
            wf._stage(run, op["stage"])
    by = actor(op)
    if kind == "manual" and status == "passed" and by != "user":
        raise ValidationError("A manual check passes only when the user did it (\"by\": \"user\").")
    eid = next_id(ctx.data, "E")
    record = {"id": eid, "kind": kind, "name": name, "status": status, "summary": summary, "tasks": tasks,
              "artifacts": artifacts, "run": op.get("run"), "stage": op.get("stage"), "at": ctx.now, "by": by,
              "source": "reported"}
    if op.get("command"):
        record["command"] = str(op["command"])[:500]
    if captured:
        record.update(captured, source="captured", by="nexo")
        if status == "passed" and captured.get("changed_while_running"):
            ctx.warn("{} passed, but it verifies nothing: {} changed while it ran. Run it again without editing the project; if "
                     "the check itself writes a file, ignore that file in Git.".format(
                         eid, ", ".join(captured["changed_while_running"][:5])))
        elif status == "passed" and "code" not in captured and kind in wf.COMMAND_KINDS:
            ctx.warn("{} passed. The project is not in a Git repository, so Nexo cannot tell whether its files change after "
                     "this: run the check again after the last edit.".format(eid))
        if status == "passed" and captured.get("agreed") is False and not captured.get("changed_while_running"):
            ctx.warn("{} passed, but it verifies nothing yet: `{}` is not one of the project's agreed {} commands; "
                     "{}.".format(eid, record.get("command"), kind, AGREE))
    elif kind not in wf.JUDGEMENT_KINDS and status == "passed":
        ctx.warn("{} is a reported {} result: it is stored as a claim and does not verify anything until the "
                 "check is run through `nexo work evidence run`.".format(eid, kind))
    ctx.data["evidence"].append(record)
    ctx.result.setdefault("created", []).append(eid)
    ctx.log(record["by"], "evidence.add", eid, "{} {} {}{}".format(kind, name, status,
                                                                  " (captured)" if captured else ""))


# ---------------------------------------------------------------- prompts and sessions

def _prompt_generate(ctx, op):
    check = Check()
    check.unknown(op, ("id", "title", "type", "task", "run", "stage", "role", "include_repo", "files",
                       "include_private", "max_chars", "intent", "note"), "prompt.generate")
    ptype = check.choice(op.get("type"), "type", prompts.PROMPT_TYPES, None)
    title = check.text(op.get("title"), "title", limit=200)
    intent = check.text(op.get("intent"), "intent", limit=8000, multiline=True)
    files = check.texts(op.get("files"), "files", 12, 300)
    check.done()
    existing = find_item(ctx.data["prompts"], op["id"], "prompt") if op.get("id") else None
    task_id = op.get("task") or (existing or {}).get("task")
    run_id = op.get("run") or (existing or {}).get("run")
    ptype = ptype or (existing or {}).get("type")
    if ptype is None:
        raise ValidationError("Say which kind of prompt (\"type\"): " + ", ".join(prompts.PROMPT_TYPES))
    built = prompts.compose(ctx.data, ctx.runs, all_roles(ctx.library), ptype, task_id=task_id, run_id=run_id,
                            stage_id=op.get("stage"), role_id=op.get("role"), intent=intent,
                            include_repo=op.get("include_repo") is not False, files=files,
                            include_private=op.get("include_private") is True,
                            max_chars=op.get("max_chars") or prompts.DEFAULT_MAX_CHARS)
    if existing is None:
        pid = next_id(ctx.data, "P")
        existing = {"id": pid, "title": title or built["title"], "type": ptype, "task": task_id, "run": run_id,
                    "stage": op.get("stage"), "role": op.get("role"), "approved": None, "versions": [],
                    "created": ctx.now}
        ctx.data["prompts"].append(existing)
    elif title:
        existing["title"] = title
    version = _add_version(existing, built["text"], "generated", ctx, op, built)
    ctx.result.setdefault("created", []).append("{}@{}".format(existing["id"], version["n"]))
    ctx.result["prompt"] = {"id": existing["id"], "version": version["n"], "gaps": built["gaps"],
                            "assumptions": built["assumptions"], "warnings": built["warnings"],
                            "context": built["context"], "chars": len(built["text"])}
    ctx.log(actor(op), "prompt.generate", existing["id"], "version {} ({} chars, {} gaps)".format(
        version["n"], len(built["text"]), len(built["gaps"])))


def _add_version(prompt, text, state, ctx, op, built=None, parent=None):
    n = len(prompt["versions"]) + 1
    version = {"n": n, "state": state, "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
               "created": ctx.now, "by": actor(op), "note": op.get("note"), "parent": parent}
    if built:
        version.update(sections=built["sections"], context=built["context"], gaps=built["gaps"],
                       assumptions=built["assumptions"], warnings=built["warnings"])
    prompt["versions"].append(version)
    prompt["updated"] = ctx.now
    return version


def version_of(prompt, n):
    if n is None:
        return prompt["versions"][-1]
    for v in prompt["versions"]:
        if v["n"] == n:
            return v
    raise ValidationError("Prompt {} has no version {}.".format(prompt["id"], n))


def _prompt_edit(ctx, op):
    check = Check()
    check.unknown(op, ("id", "text", "from", "note", "title", "type", "task", "run"), "prompt.edit")
    text = check.text(op.get("text"), "text", required=True, limit=prompts.HARD_MAX_CHARS, multiline=True)
    title = check.text(op.get("title"), "title", limit=200)
    check.done()
    if op.get("task"):
        find_item(ctx.data["tasks"], op["task"], "task")
    if op.get("run"):
        find_item(ctx.runs["runs"], op["run"], "run")
    if op.get("id"):
        prompt = find_item(ctx.data["prompts"], op["id"], "prompt")
        base = version_of(prompt, op.get("from"))
        if text == base["text"]:
            raise ValidationError("The text is the same as version {}.".format(base["n"]))
        parent = base["n"]
    else:
        ptype = op.get("type") or "feature"
        if ptype not in prompts.PROMPT_TYPES:
            raise ValidationError("type must be one of: " + ", ".join(prompts.PROMPT_TYPES))
        prompt = {"id": next_id(ctx.data, "P"), "title": title or "Prompt", "type": ptype,
                  "task": op.get("task"), "run": op.get("run"), "approved": None, "versions": [], "created": ctx.now}
        ctx.data["prompts"].append(prompt)
        parent = None
    findings = prompts.secret_findings(text)
    if findings:
        raise ValidationError("The text looks like it contains a secret ({}); remove it.".format(", ".join(findings)))
    version = _add_version(prompt, text, "edited" if parent else "draft", ctx, op, parent=parent)
    if parent:
        base = version_of(prompt, parent)
        for key in ("context", "sections", "gaps", "assumptions"):
            if key in base:
                version[key] = base[key]
    ctx.result.setdefault("created", []).append("{}@{}".format(prompt["id"], version["n"]))
    ctx.log(actor(op), "prompt.edit", prompt["id"], "version {} from {}".format(version["n"], parent or "scratch"))


def _prompt_approve(ctx, op):
    check = Check()
    check.unknown(op, ("id", "version", "accept_gaps", "note"), "prompt.approve")
    prompt = find_item(ctx.data["prompts"], op.get("id"), "prompt")
    check.done()
    require_user(op, "approve a prompt")
    version = version_of(prompt, op.get("version"))
    if version["state"] not in ("draft", "generated", "edited"):
        raise ValidationError("Version {} of {} is {}; only a draft, generated or edited version can be "
                              "approved.".format(version["n"], prompt["id"], version["state"]))
    blocking = [g for g in version.get("gaps") or [] if g.get("blocking")]
    if blocking and op.get("accept_gaps") is not True:
        raise ValidationError("Version {} has unresolved gaps: {}. Resolve them and generate a new version, or "
                              "approve with \"accept_gaps\": true if the user accepts them.".format(
                                  version["n"], "; ".join(g["text"] for g in blocking)))
    for v in prompt["versions"]:
        if v["state"] == "approved":
            v["state"] = "superseded"
            v["superseded_by"] = version["n"]
    version.update(state="approved", approved={"at": ctx.now, "by": "user", "note": op.get("note"),
                                               "accepted_gaps": bool(blocking)})
    prompt["approved"] = version["n"]
    ctx.log("user", "prompt.approve", prompt["id"], "version {}".format(version["n"]))


def _prompt_supersede(ctx, op):
    check = Check()
    check.unknown(op, ("id", "version", "reason"), "prompt.supersede")
    prompt = find_item(ctx.data["prompts"], op.get("id"), "prompt")
    reason = check.text(op.get("reason"), "reason", required=True, limit=600)
    check.done()
    version = version_of(prompt, op.get("version"))
    if version["state"] in ("executed", "superseded"):
        raise ValidationError("Version {} is already {}.".format(version["n"], version["state"]))
    version.update(state="superseded", superseded_reason=reason)
    if prompt["approved"] == version["n"]:
        prompt["approved"] = None
    ctx.log(actor(op), "prompt.supersede", prompt["id"], "version {}: {}".format(version["n"], reason))


SESSION_FIELDS = ("kind", "title", "prompt", "version", "task", "run", "stage", "runtime", "external", "parent", "summary")


def _session_start(ctx, op):
    check = Check()
    check.unknown(op, SESSION_FIELDS, "session.start")
    kind = check.choice(op.get("kind"), "kind", SESSION_KINDS, "ideation")
    runtime = check.choice(op.get("runtime"), "runtime", RUNTIMES, "manual")
    title = check.text(op.get("title"), "title", limit=200)
    external = check.text(op.get("external"), "external", limit=200)
    check.done()
    sess = {"id": next_id(ctx.data, "S"), "kind": kind, "title": title or kind.title() + " session",
            "runtime": runtime, "external": external, "state": "open", "started": ctx.now, "by": actor(op)}
    for key in ("task", "run", "stage", "parent"):
        if op.get(key):
            sess[key] = op[key]
    if sess.get("task"):
        find_item(ctx.data["tasks"], sess["task"], "task")
    if sess.get("run"):
        find_item(ctx.runs["runs"], sess["run"], "run")
    if sess.get("parent"):
        find_item(ctx.data["sessions"], sess["parent"], "session")
    if kind == "implementation":
        if not op.get("prompt"):
            raise ValidationError("An implementation session starts from an approved prompt (\"prompt\").")
        prompt = find_item(ctx.data["prompts"], op["prompt"], "prompt")
        n = op.get("version") or prompt["approved"]
        if n is None:
            raise ValidationError("Prompt {} has no approved version; the user approves one first.".format(prompt["id"]))
        version = version_of(prompt, n)
        if version["state"] not in ("approved", "executed"):
            raise ValidationError("Prompt {} version {} is {}, not approved.".format(prompt["id"], n, version["state"]))
        version["state"] = "executed"
        version.setdefault("sessions", []).append(sess["id"])
        sess.update(prompt=prompt["id"], version=n)
        sess.setdefault("task", prompt.get("task"))
        sess.setdefault("run", prompt.get("run"))
        if not sess.get("task"):
            sess.pop("task")
        if not sess.get("run"):
            sess.pop("run")
    elif op.get("prompt"):
        sess["prompt"] = find_item(ctx.data["prompts"], op["prompt"], "prompt")["id"]
    ctx.data["sessions"].append(sess)
    ctx.result.setdefault("created", []).append(sess["id"])
    ctx.result["session"] = sess["id"]
    ctx.log(actor(op), "session.start", sess["id"], "{} session ({})".format(kind, runtime))


REPORT_FIELDS = ("implemented", "files", "decisions", "tests", "limitations", "blockers", "followups")


def _session_report(ctx, op):
    check = Check()
    check.unknown(op, ("id", "summary", "artifacts", "state", "note") + REPORT_FIELDS, "session.report")
    sess = find_item(ctx.data["sessions"], op.get("id"), "session")
    summary = check.text(op.get("summary"), "summary", limit=8000, multiline=True)
    report = {k: check.texts(op.get(k), k, 100, 600) for k in REPORT_FIELDS if k in op}
    state = check.choice(op.get("state"), "state", ("reported", "closed", "abandoned"), "reported")
    artifacts = check.texts(op.get("artifacts"), "artifacts", 50, 40)
    check.done()
    if sess["state"] in ("closed", "abandoned"):
        raise ValidationError("Session {} is {}.".format(sess["id"], sess["state"]))
    for a in artifacts:
        find_item(ctx.data["artifacts"], a, "artifact")
    if summary:
        sess["summary"] = summary
    if report:
        sess.setdefault("report", {}).update(report)
    if artifacts:
        sess["artifacts"] = sorted(set(sess.get("artifacts", [])) | set(artifacts))
    sess["state"] = state
    sess["updated"] = ctx.now
    if state in ("closed", "abandoned"):
        sess["ended"] = ctx.now
    if report.get("tests"):
        ctx.warn("Tests listed in a session report are claims; record real results with `nexo work evidence run`.")
    ctx.log(actor(op), "session.report", sess["id"], state + (": " + summary[:100] if summary else ""))


# ---------------------------------------------------------------- runs

def _facts(ctx):
    return {"artifacts": ctx.data["artifacts"], "evidence": current(ctx.data)["evidence"], "tasks": ctx.data["tasks"],
            "prompts": [{"id": p["id"], "run": p.get("run"), "approved": p.get("approved")} for p in ctx.data["prompts"]]}


def _run_start(ctx, op):
    check = Check()
    check.unknown(op, ("template", "version", "task", "title", "rigor", "risk", "size", "flags", "milestone",
                       "skip_kickoff"), "run.start")
    usual = ctx.data["project"].get("rigor") or "standard"
    rigor = check.choice(op.get("rigor"), "rigor", wf.RIGOR, usual)
    if rigor in wf.RIGOR and wf.RIGOR.index(rigor) < wf.RIGOR.index(usual):
        require_user(op, "start a workflow with less rigor than its project ({})".format(usual))
    risk = check.choice(op.get("risk"), "risk", wf.RISK, "medium")
    size = check.choice(op.get("size"), "size", wf.SIZE, "medium")
    flags = check.texts(op.get("flags"), "flags", 10, 30)
    title = check.text(op.get("title"), "title", limit=200)
    skip = check.text(op.get("skip_kickoff"), "skip_kickoff", limit=600)
    check.done()
    template = resolve_template(ctx.library, op.get("template"), op.get("version"))
    if op.get("milestone"):
        find_item(ctx.data["milestones"], op["milestone"], "milestone")
    if template["kickoff"] and (rigor != "light" or ctx.data["project"].get("course")):
        state = kickoff_state(ctx.ws.root, ctx.data)
        if skip:
            require_user(op, "start without a complete kickoff")
            if not state["ready"]:
                ctx.warn("Started without a complete kickoff ({}): {}".format(", ".join(state["missing"]), skip))
        elif not state["ready"]:
            raise ValidationError("The project's kickoff is not complete, so {} cannot start: {}. See `nexo work "
                                  "kickoff --project {}`. Only the user can start anyway (\"skip_kickoff\": \"<reason>\", "
                                  "\"by\": \"user\").".format(template["id"], ", ".join(
                                      i["title"].lower() for i in state["items"] if i["state"] == "missing"),
                                      ctx.data["project"]["id"]))
    if op.get("task"):
        find_item(ctx.data["tasks"], op["task"], "task")
    rid = next_id(ctx.data, "W")
    profile = None
    repo = ctx.data["project"].get("repository")
    try:
        from . import orchestration
        profile = orchestration.effective(repo if repo and Path(repo).is_dir() else None)["profile"]
    except Exception:  # noqa: BLE001 - the profile is informational; a broken config must not block planning
        profile = None
    run = wf.new_run(rid, template, {"rigor": rigor, "risk": risk, "size": size, "flags": flags}, ctx.now,
                     task=op.get("task"), title=title, profile=profile, milestone=op.get("milestone"))
    if skip and template["kickoff"]:
        run["skip_kickoff"] = skip
    ctx.runs["runs"].append(run)
    if op.get("task"):
        task = find_item(ctx.data["tasks"], op["task"], "task")
        if not task.get("run"):
            task["run"] = rid
    ctx.result.setdefault("created", []).append(rid)
    ctx.result["run"] = wf.summary(run)
    skipped = [s["id"] for s in run["stages"] if s["state"] == "skipped"]
    if skipped:
        ctx.warn("Stages skipped for this run: {}.".format(", ".join(skipped)))
    ctx.log(actor(op), "run.start", rid, "{} v{} ({} risk, {}, {})".format(template["id"], template["version"], risk,
                                                                              size, rigor))


RUN_ACTIONS = {"run.complete": "complete", "run.fail": "fail", "run.approve": "approve", "run.reject": "reject",
               "run.input": "request_input", "run.resume": "resume", "run.pause": "pause", "run.cancel": "cancel",
               "run.retry": "retry", "run.rerun": "rerun", "run.skip": "skip"}


def _run_op(ctx, op):
    check = Check()
    check.unknown(op, ("run", "stage", "note", "outputs"), op["action"])
    note = check.text(op.get("note"), "note", limit=2000, multiline=True)
    outputs = check.texts(op.get("outputs"), "outputs", 50, 40)
    check.done()
    run = find_item(ctx.runs["runs"], op.get("run"), "run")
    for out in outputs:
        find_item(ctx.data["artifacts"], out, "artifact")
    approvals = ctx.data["project"].get("approvals", wf.DEFAULT_APPROVALS)
    result = wf.transition(run, RUN_ACTIONS[op["action"]], _facts(ctx), ctx.now, op.get("stage"), note, actor(op),
                           outputs, approvals)
    ctx.result.setdefault("runs", []).append(result)
    if result.get("status") == "gate_unmet":
        ctx.result["gate_unmet"] = True
    ctx.log(actor(op), op["action"], run["id"], "{} -> {}".format(result.get("passed") or op.get("stage") or "",
                                                                   result.get("status")))


def _assignment(ctx, op):
    check = Check()
    check.unknown(op, ("run", "id", "stage", "task", "role", "status", "worker", "runtime", "decision", "brief",
                       "report", "note", "external", "lane", "tasks"), "assignment")
    run = find_item(ctx.runs["runs"], op.get("run"), "run")
    status = check.choice(op.get("status"), "status", ASSIGNMENT_STATES, "planned")
    note = check.text(op.get("note"), "note", limit=2000, multiline=True)
    check.done()
    by = actor(op)
    if op.get("id"):
        item = find_item(run["assignments"], op["id"], "assignment")
        order = ASSIGNMENT_STATES.index
        if item["status"] in ("accepted", "rejected"):
            raise ValidationError("Assignment {} is already {}.".format(item["id"], item["status"]))
        if status not in ("accepted", "rejected") and order(status) < order(item["status"]):
            raise ValidationError("Assignment {} is {}; it cannot go back to {}.".format(item["id"], item["status"],
                                                                                         status))
        if status == "accepted":
            _accept_guard(ctx, run, item)
        if status == "rejected" and not note:
            raise ValidationError("Say why the result is rejected (\"note\").")
        if op.get("report") is not None:
            if not isinstance(op["report"], dict):
                raise ValidationError("report must be an object (implemented, files, tests, limitations...).")
            check.unknown(op["report"], REPORT_FIELDS + ("summary",), "report")
            item["report"] = {k: check.texts(v, "report." + k, 100, 600) for k, v in op["report"].items()
                              if k in REPORT_FIELDS + ("summary",)}
            check.done()
        for key in ("worker", "runtime", "external"):
            if op.get(key):
                item[key] = str(op[key])[:120]
        item["status"] = status
        item.setdefault("history", []).append({"at": ctx.now, "to": status, "by": by, "note": note})
        ctx.log(by, "assignment", item["id"], "{} {}".format(run["id"], status))
        return
    stage = wf._stage_def(run, op.get("stage") or (wf.current(run) or {}).get("id"))
    task = find_item(ctx.data["tasks"], op["task"], "task") if op.get("task") else None
    role_id = op.get("role") or (task or {}).get("role") or stage["role"]
    role = all_roles(ctx.library).get(role_id)
    if role is None:
        raise ValidationError("Unknown role {!r}.".format(role_id))
    aid = "{}-A{}".format(run["id"], len(run["assignments"]) + 1)
    item = {"id": aid, "stage": stage["id"], "task": task["id"] if task else None, "role": role_id,
            "category": role["category"], "writes": role["writes"], "status": "planned", "created": ctx.now,
            "decision": op.get("decision") if isinstance(op.get("decision"), dict) else None,
            "worker": op.get("worker"), "runtime": op.get("runtime"), "brief": (op.get("brief") or "")[:MAX_BODY],
            "history": [{"at": ctx.now, "to": "planned", "by": by, "note": note}]}
    if op.get("lane"):
        item.update(lane=str(op["lane"])[:60], tasks=[find_item(ctx.data["tasks"], t, "task")["id"]
                                                      for t in op.get("tasks") or []])
    run["assignments"].append(item)
    ctx.result.setdefault("created", []).append(aid)
    ctx.log(by, "assignment", aid, "{} {} -> {}".format(stage["id"], role_id, item.get("worker") or "unassigned"))


def _accept_guard(ctx, run, item):
    """A worker's result is accepted on evidence: a writing worker needs a passed scope check for its task."""
    if not item.get("writes"):
        return
    if not item.get("task"):
        raise ValidationError("Assignment {} writes files but has no task; scope checks are recorded per "
                              "task.".format(item["id"]))
    evidence = current(ctx.data)["evidence"]
    verdicts = {t: wf.latest_verdict([e for e in evidence if t in (e.get("tasks") or [])], "scope")[0]
                for t in dict.fromkeys([item["task"]] + (item.get("tasks") or []))}
    late = [t for t, verdict in verdicts.items() if verdict == "failed" or (t == item["task"] and verdict != "passed")]
    if late:
        raise ValidationError("Assignment {} wrote files: record a passing scope check of its current changes for task "
                              "{} first (`nexo work evidence scope`).".format(item["id"], ", ".join(late)))


# ---------------------------------------------------------------- library: templates and roles

def all_roles(library):
    roles = wf.builtin_roles()
    for entry in library.get("roles", []):
        roles[entry["id"]] = dict(entry["versions"][-1]["definition"], builtin=False,
                                  version=entry["versions"][-1]["version"])
    return roles


def all_templates(library):
    roles = all_roles(library)
    templates = wf.builtin_templates(tuple(ARTIFACT_KINDS), roles)
    for entry in library.get("templates", []):
        latest = entry["versions"][-1]
        templates[entry["id"]] = wf.normalize_template(latest["definition"], roles, tuple(ARTIFACT_KINDS))
    return templates


def resolve_template(library, tid, version=None):
    if not tid:
        raise ValidationError("Name a workflow template (\"template\"); see `nexo work templates`.")
    roles = all_roles(library)
    for entry in library.get("templates", []):
        if entry["id"] == tid:
            versions = entry["versions"]
            chosen = versions[-1] if version is None else next((v for v in versions if v["version"] == version), None)
            if chosen is None:
                raise ValidationError("Template {} has no version {}.".format(tid, version))
            return wf.normalize_template(chosen["definition"], roles, tuple(ARTIFACT_KINDS))
    builtin = wf.builtin_templates(tuple(ARTIFACT_KINDS), roles)
    if tid not in builtin:
        raise ValidationError("Unknown template {!r}; known: {}.".format(tid, ", ".join(sorted(all_templates(library)))))
    if version is not None and version != builtin[tid]["version"]:
        raise ValidationError("Built-in template {} is at version {}.".format(tid, builtin[tid]["version"]))
    return builtin[tid]


def _template_save(ctx, op):
    check = Check()
    check.unknown(op, ("definition", "note"), "template.save")
    note = check.text(op.get("note"), "note", limit=600)
    check.done()
    definition = op.get("definition")
    if not isinstance(definition, dict):
        raise ValidationError("\"definition\" is the template: id, name, stage list (see `nexo work templates "
                              "--show <id>`).")
    roles = all_roles(ctx.library)
    builtin = wf.builtin_templates(tuple(ARTIFACT_KINDS), roles)
    if definition.get("id") in builtin:
        raise ValidationError("{} is a built-in template; save your version under a new id (keep \"base\": \"{}\" "
                              "to remember where it came from).".format(definition["id"], definition["id"]))
    entry = next((e for e in ctx.library["templates"] if e["id"] == definition.get("id")), None)
    version = entry["versions"][-1]["version"] + 1 if entry else 1
    template = wf.normalize_template(dict(definition, version=version), roles, tuple(ARTIFACT_KINDS))
    source = wf.template_source(template)
    if entry and wf.template_source(wf.normalize_template(entry["versions"][-1]["definition"], roles,
                                                          tuple(ARTIFACT_KINDS))) == dict(source, version=version - 1):
        raise ValidationError("Nothing changed since version {}.".format(version - 1))
    if entry is None:
        entry = {"id": template["id"], "versions": []}
        ctx.library["templates"].append(entry)
    entry["versions"].append({"version": version, "definition": source, "saved": ctx.now, "by": actor(op),
                              "note": note})
    ctx.result["template"] = {"id": template["id"], "version": version}
    ctx.log(actor(op), "template.save", template["id"], "version {}".format(version))


def _role_save(ctx, op):
    check = Check()
    check.unknown(op, ("definition", "note"), "role.save")
    note = check.text(op.get("note"), "note", limit=600)
    check.done()
    definition = op.get("definition")
    if not isinstance(definition, dict):
        raise ValidationError("\"definition\" is the role: id, name, category, writes, responsibilities...")
    if definition.get("id") in wf.builtin_roles():
        raise ValidationError("{} is a built-in role; save yours under a new id.".format(definition["id"]))
    role = wf.normalize_role(definition)
    role.pop("builtin")
    entry = next((e for e in ctx.library["roles"] if e["id"] == role["id"]), None)
    if entry and entry["versions"][-1]["definition"] == role:
        raise ValidationError("Nothing changed since version {}.".format(entry["versions"][-1]["version"]))
    if entry is None:
        entry = {"id": role["id"], "versions": []}
        ctx.library["roles"].append(entry)
    version = len(entry["versions"]) + 1
    entry["versions"].append({"version": version, "definition": role, "saved": ctx.now, "by": actor(op), "note": note})
    ctx.result["role"] = {"id": role["id"], "version": version}
    ctx.log(actor(op), "role.save", role["id"], "version {}".format(version))


HANDLERS = {
    "project.create": _project_create, "project.update": _project_update,
    "task.add": _task_add, "task.update": _task_update, "task.move": _task_move, "task.criteria": _task_criteria,
    "task.comment": _task_comment, "task.waive": _task_waive, "task.archive": _task_archive,
    "milestone.add": _milestone_add, "milestone.update": _milestone_update,
    "artifact.add": _artifact_add, "artifact.update": _artifact_update, "artifact.status": _artifact_status,
    "evidence.add": evidence_add,
    "prompt.generate": _prompt_generate, "prompt.edit": _prompt_edit, "prompt.approve": _prompt_approve,
    "prompt.supersede": _prompt_supersede,
    "session.start": _session_start, "session.report": _session_report,
    "run.start": _run_start, "assignment": _assignment,
    "template.save": _template_save, "role.save": _role_save,
}
HANDLERS.update({name: _run_op for name in RUN_ACTIONS})
# Fields that name something and are looked up as they come.
REFERENCES = ("id", "task", "run", "stage", "session", "kind", "template", "prompt", "milestone", "parent", "role", "to",
              "status", "type", "criterion", "deliverable", "lane", "artifact")
LIBRARY_ACTIONS = ("template.save", "role.save")
ACTIONS = tuple(HANDLERS)
