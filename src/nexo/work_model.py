"""The records of a project workspace: their files, field checks, integrity and the facts derived from them.

The work folder of a vault (``work`` in ``.nexo/config.toml``, ``20-Projects/Workspace`` by default on standard
vaults) holds one folder per project and a shared library:

- ``<project>/Project.json``: the plan and its knowledge. Project metadata, tasks (status, dependencies, acceptance
  criteria, owned paths), milestones, artifacts (requirements, specifications, decisions, project knowledge, risks;
  each with versions), evidence (checks that passed or failed, and who ran them), prompts (with every version) and
  sessions (ideation and implementation conversations, linked to a prompt version).
- ``<project>/Runs.json``: workflow runs. Each run copies its template's stages, so later template changes never alter
  it; stage attempts, approvals, loops and worker assignments are kept.
- ``<project>/Activity.json``: append-only history of every change (who, what, when).
- ``<project>/Project.md``: a generated Markdown overview; Nexo leaves it alone once edited by hand.
- ``Library.json``: workflow templates and role profiles the user saved (versioned), shared by all projects.
"""

import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from . import records
from . import workflows as wf
from .errors import ConflictError, ValidationError
from .extensions import resolve_vault
from .osfiles import is_link
from .paths import checked_target
from .privacy import redact
from .projects import code_state
from .records import find_cycle, read_json
from .transaction import file_state, naming_the_previous_version
from .vault import validate_vault

DEFAULT_FOLDER = "20-Projects/Workspace"
PROJECT = "Project.json"
RUNS = "Runs.json"
ACTIVITY = "Activity.json"
LIBRARY = "Library.json"
README = "README.md"
SCHEMA = 1
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TASKS = 5000
MAX_BATCH = 500
MAX_BODY = 40000
PROJECT_TYPES = wf.PROJECT_TYPES
PROJECT_STAGES = ("idea", "discovery", "requirements", "design", "implementation", "verification", "delivery",
                  "maintenance", "closed")
PROJECT_STATUS = ("active", "paused", "completed", "archived")
PRIORITIES = ("urgent", "high", "medium", "low", "none")
TASK_KINDS = ("feature", "bug", "chore", "research", "docs", "test", "spike", "design", "other")
TASK_STATES = ("backlog", "ready", "in_progress", "blocked", "in_review", "verification", "done", "cancelled")
# What each state means for honest progress reporting.
TASK_PHASE = {"backlog": "planned", "ready": "planned", "in_progress": "executing", "blocked": "blocked",
              "in_review": "implemented", "verification": "implemented", "done": "accepted", "cancelled": "cancelled"}
TASK_TRANSITIONS = {
    "backlog": ("ready", "in_progress", "cancelled"),
    "ready": ("backlog", "in_progress", "blocked", "cancelled"),
    "in_progress": ("ready", "blocked", "in_review", "verification", "cancelled"),
    "blocked": ("ready", "in_progress", "cancelled"),
    "in_review": ("in_progress", "verification", "done", "cancelled"),
    "verification": ("in_progress", "in_review", "done", "cancelled"),
    "done": ("in_progress",),
    "cancelled": ("backlog",),
}
OPEN_STATES = ("backlog", "ready", "in_progress", "blocked", "in_review", "verification")
# artifact kind -> (family, id prefix). Specifications and decisions need the user's approval; knowledge does not.
ARTIFACT_KINDS = {
    "problem": ("spec", "SPEC"), "vision": ("spec", "SPEC"), "story": ("spec", "REQ"), "requirement": ("spec", "REQ"),
    "nfr": ("spec", "REQ"), "use-case": ("spec", "REQ"), "constraint": ("spec", "REQ"), "assumption": ("spec", "REQ"),
    "acceptance": ("spec", "REQ"), "architecture": ("spec", "SPEC"), "api": ("spec", "SPEC"),
    "data-model": ("spec", "SPEC"), "security": ("spec", "SPEC"), "threat-model": ("spec", "SPEC"),
    "brief": ("spec", "SPEC"), "test-strategy": ("spec", "SPEC"), "plan": ("spec", "SPEC"), "dod": ("spec", "SPEC"),
    "decision": ("decision", "ADR"),
    "overview": ("knowledge", "K"), "conventions": ("knowledge", "K"), "environment": ("knowledge", "K"),
    "current-state": ("knowledge", "K"), "limitation": ("knowledge", "K"), "open-question": ("knowledge", "K"),
    "tech-debt": ("knowledge", "K"), "integration": ("knowledge", "K"), "research": ("knowledge", "K"),
    "review": ("knowledge", "K"), "note": ("knowledge", "K"), "changelog": ("knowledge", "K"),
    "risk": ("risk", "RISK"),
}
ARTIFACT_STATES = ("draft", "proposed", "approved", "superseded", "rejected")
ARTIFACT_TRANSITIONS = {
    "draft": ("proposed", "approved", "rejected"),
    "proposed": ("draft", "approved", "rejected"),
    "approved": ("proposed", "superseded"),
    "rejected": ("draft",),
    "superseded": (),
}
EVIDENCE_STATUSES = ("passed", "failed", "skipped", "not_applicable", "needs_infra", "not_run")
SESSION_KINDS = ("ideation", "implementation", "review")
RUNTIMES = ("claude-code", "codex", "gemini", "opencode", "cursor", "orca", "manual", "other")
ASSIGNMENT_STATES = ("planned", "started", "reported", "accepted", "rejected")
ACTORS = ("user", "agent", "nexo")
PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def now_text():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------- field checks

class Check(records.Check):
    """Collects every problem of one change, with the field that caused it."""

    def text(self, value, label, required=False, limit=300, multiline=False):
        if value is None or value == "":
            if required:
                self.fail(label, "is required")
            return None if value is None else ""
        if not isinstance(value, str):
            self.fail(label, "must be text")
            return None
        value = value.strip() if multiline else " ".join(value.split())
        if len(value) > limit:
            self.fail(label, "is longer than {} characters".format(limit))
        return value

    def texts(self, value, label, limit=50, length=400):
        if value is None:
            return []
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            self.fail(label, "must be a list of texts")
            return []
        out = [" ".join(v.split()) for v in value if v.strip()]
        if len(out) > limit:
            self.fail(label, "has more than {} entries".format(limit))
        if any(len(v) > length for v in out):
            self.fail(label, "has an entry longer than {} characters".format(length))
        return out

    def choice(self, value, label, options, default=None):
        if value is None:
            return default
        if value not in options:
            self.fail(label, "must be one of: " + ", ".join(options))
            return default
        return value

    def day(self, value, label):
        if value in (None, ""):
            return None
        if not isinstance(value, str) or not _DATE.match(value):
            self.fail(label, "must be a date YYYY-MM-DD")
            return None
        try:
            date.fromisoformat(value)
        except ValueError:
            self.fail(label, "is not a real date")
            return None
        return value

    def number(self, value, label, low=0, high=100000):
        if value is None:
            return None
        if type(value) not in (int, float) or not low <= value <= high:
            self.fail(label, "must be a number from {} to {}".format(low, high))
            return None
        return value

    def unknown(self, op, allowed, label):
        extra = sorted(set(op) - set(allowed) - {"action", "by"})
        if extra:
            self.fail(label, "unknown field(s) {}; it accepts {}".format(", ".join(extra), ", ".join(allowed)))


def actor(op):
    by = op.get("by", "agent")
    if by not in ACTORS:
        raise ValidationError("\"by\" must be one of: " + ", ".join(ACTORS))
    return by


def require_user(op, what):
    if op.get("by") != "user":
        raise ValidationError("Only the user can {}: ask them, and send the change with \"by\": \"user\" once they "
                              "agreed.".format(what))


# ---------------------------------------------------------------- files

def _read_json(path, relative):
    return read_json(path, relative, MAX_FILE_BYTES)


def empty_project():
    return {"schema": SCHEMA, "project": None, "tasks": [], "milestones": [], "artifacts": [], "evidence": [],
            "prompts": [], "sessions": [], "counters": {}}


def empty_runs():
    return {"schema": SCHEMA, "runs": []}


def empty_activity():
    return {"schema": SCHEMA, "events": []}


def empty_library():
    return {"schema": SCHEMA, "templates": [], "roles": []}


_SHAPES = {PROJECT: (empty_project, ("tasks", "milestones", "artifacts", "evidence", "prompts", "sessions")),
           RUNS: (empty_runs, ("runs",)), ACTIVITY: (empty_activity, ("events",)),
           LIBRARY: (empty_library, ("templates", "roles"))}


def _shape(name, raw, relative):
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ValidationError("{} is not a Nexo work file of schema {} (Nexo will not rewrite it).".format(relative, SCHEMA))
    for key in _SHAPES[name][1]:
        if not isinstance(raw.get(key), list):
            raise ValidationError("{}: \"{}\" must be a list (Nexo will not rewrite it).".format(relative, key))
        for item in raw[key]:
            known = {"tasks": TASK_STATES, "evidence": EVIDENCE_STATUSES}.get(key)
            if not isinstance(item, dict) or (known and item.get("status") not in known) or (
                    name == PROJECT and not isinstance(item.get("id"), str)):
                raise ValidationError("{}: \"{}\" has a damaged entry ({:.120}). Correct it by hand or restore a backup; Nexo will "
                                      "not rewrite it.".format(relative, key, json.dumps(item, ensure_ascii=False)))
    return raw


class Workspace:
    """The vault's work folder and, once loaded, one project's files as read with their transaction states."""

    def __init__(self, vault, *, required=True):
        self.root = resolve_vault(vault)
        self.config = validate_vault(self.root)["config"]
        self.folder = self.config.get("work")
        if self.folder is None and required:
            raise ValidationError("The project workspace is not set up in this vault; run `nexo work init` first.")
        self.project_id = None
        self.data, self.states, self.raw = {}, {}, {}
        self.lost = []  # files that a project always has and are not there

    def rel(self, name, project=None):
        if name == LIBRARY or name == README:
            return "{}/{}".format(self.folder, name)
        return "{}/{}/{}".format(self.folder, project or self.project_id, name)

    def projects(self):
        base = checked_target(self.root, self.folder)
        if not base.is_dir():
            return []
        found = []
        for entry in sorted(base.iterdir(), key=lambda p: p.name):
            if entry.is_dir() and not is_link(entry) and PROJECT_ID.match(entry.name) and (entry / PROJECT).is_file():
                found.append(entry.name)
        return found

    def _load_file(self, name, project):
        relative = self.rel(name, project)
        path = checked_target(self.root, relative)
        key = name if project is None else name
        self.states[key] = file_state(self.root, relative)
        if not path.exists():
            self.data[key], self.raw[key] = _SHAPES[name][0](), b""
            return
        with naming_the_previous_version(self.root, relative):
            raw, data = _read_json(path, relative)
            if self.states[key]["sha256"] != hashlib.sha256(data).hexdigest():
                raise ConflictError("The workspace changed while it was being read; try again.")
            self.raw[key], self.data[key] = data, _shape(name, raw, relative)

    def load(self, project=None, *, must_exist=True):
        if project is not None:
            if not isinstance(project, str) or not PROJECT_ID.match(project):
                raise ValidationError("A project id is lowercase letters, digits and '-' (up to 48): {!r}".format(project))
            if must_exist and not checked_target(self.root, self.rel(PROJECT, project)).is_file():
                known = ", ".join(self.projects()) or "none yet"
                raise ValidationError("No project {!r} in the workspace (projects: {}).".format(project, known))
            self.project_id = project
            for name in (PROJECT, RUNS, ACTIVITY):
                self._load_file(name, project)
            self.lost = [name for name in (RUNS, ACTIVITY) if self.raw[PROJECT] and not self.raw[name]]
        self._load_file(LIBRARY, None)
        return self

    @property
    def project(self):
        return self.data[PROJECT]

    @property
    def runs(self):
        return self.data[RUNS]

    @property
    def activity(self):
        return self.data[ACTIVITY]

    @property
    def library(self):
        return self.data[LIBRARY]

    def revision(self):
        digest = hashlib.sha256()
        for name in (PROJECT, RUNS, ACTIVITY, LIBRARY):
            digest.update(hashlib.sha256(self.raw.get(name) or b"").digest())
        return digest.hexdigest()[:16]


# ---------------------------------------------------------------- init

README_TEXT = """# Project workspace

This folder holds your projects as Nexo keeps them (`nexo work`): one folder per project, plus `Library.json` with
the workflow templates and agent role profiles you saved.

In each project folder:

- `Project.json` — the plan and what is known: tasks, milestones, requirements and specifications, decisions,
  project knowledge, risks, evidence of checks, prompts with all their versions, and ideation and implementation
  sessions.
- `Runs.json` — workflow runs: each stage, its attempts, approvals and the work assigned to agents.
- `Activity.json` — the history of every change. Nothing in it is ever rewritten.
- `Project.md` — a readable overview, regenerated after each change. If you edit it by hand, Nexo stops updating it.

Ask your agent ("set up a project for this repository", "plan this feature", "generate the implementation prompt",
"what is blocked?", "is this verified?") or open the workspace with `nexo work open` (or *Nexo: Projects* in
Obsidian). Back up this folder with the rest of your vault. It may contain private details of your projects: do not
publish it.
"""


# ---------------------------------------------------------------- lookups and integrity

def by_ident(items):
    return {item["id"]: item for item in items}


def find_item(items, ident, what):
    for item in items:
        if item["id"] == ident:
            return item
    raise ValidationError("No {} {!r}.".format(what, ident))


def next_id(data, prefix):
    counters = data.setdefault("counters", {})
    counters[prefix] = counters.get(prefix, 0) + 1
    return "{}-{}".format(prefix, counters[prefix])


def dependency_cycle(tasks):
    return find_cycle({t["id"]: t.get("depends_on") or [] for t in tasks})


def integrity(data, runs=None):
    """Every structural problem of a project: duplicate ids, broken references, cycles. Empty list when sound."""
    errors = []
    ids = {}
    for key in ("tasks", "milestones", "artifacts", "evidence", "prompts", "sessions"):
        for item in data[key]:
            if not isinstance(item, dict) or "id" not in item:
                errors.append("{} has an entry without an id".format(key))
                continue
            if item["id"] in ids:
                errors.append("id {} is used twice".format(item["id"]))
            ids[item["id"]] = key
    run_ids = {r["id"] for r in (runs or {}).get("runs", [])}
    if len(data["tasks"]) > MAX_TASKS:
        errors.append("more than {} tasks in one project; split it".format(MAX_TASKS))

    def ref(value, kind, label):
        if value is not None and ids.get(value) != kind:
            errors.append("{} refers to unknown {} {}".format(label, kind[:-1], value))

    for task in data["tasks"]:
        label = "task " + task["id"]
        ref(task.get("parent"), "tasks", label)
        ref(task.get("milestone"), "milestones", label)
        ref(task.get("prompt"), "prompts", label)
        for dep in task.get("depends_on") or []:
            ref(dep, "tasks", label)
            if dep == task["id"]:
                errors.append("{} depends on itself".format(label))
        for rel in task.get("related") or []:
            ref(rel, "tasks", label)
        for art in task.get("requirements") or []:
            ref(art, "artifacts", label)
        if task.get("run") and runs is not None and task["run"] not in run_ids:
            errors.append("{} refers to unknown run {}".format(label, task["run"]))
    cycle = dependency_cycle(data["tasks"])
    if cycle:
        errors.append("dependency cycle: " + " -> ".join(cycle))
    by_id = by_ident(data["tasks"])
    for task in data["tasks"]:
        seen, cur = set(), task
        while cur.get("parent"):
            if cur["id"] in seen:
                errors.append("parent cycle through task {}".format(task["id"]))
                break
            seen.add(cur["id"])
            cur = by_id.get(cur["parent"], {})
    for art in data["artifacts"]:
        for link in art.get("links") or []:
            ref(link, "artifacts", "artifact " + art["id"])
        ref(art.get("superseded_by"), "artifacts", "artifact " + art["id"])
    for ev in data["evidence"]:
        for t in ev.get("tasks") or []:
            ref(t, "tasks", "evidence " + ev["id"])
        for a in ev.get("artifacts") or []:
            ref(a, "artifacts", "evidence " + ev["id"])
    for prompt in data["prompts"]:
        ref(prompt.get("task"), "tasks", "prompt " + prompt["id"])
    for sess in data["sessions"]:
        ref(sess.get("prompt"), "prompts", "session " + sess["id"])
        ref(sess.get("task"), "tasks", "session " + sess["id"])
        ref(sess.get("parent"), "sessions", "session " + sess["id"])
    return errors


# ---------------------------------------------------------------- derived task facts

def verification(data, task):
    """The task's verification state from its evidence: none, pending, reviewed (only an agent's review), passed, failed
    or waived."""
    if task.get("waiver"):
        return {"state": "waived", "by": task["waiver"]["by"], "reason": task["waiver"]["reason"], "evidence": []}
    records = wf.task_evidence(data, task["id"])
    # what was checked before the task was reopened does not say that it is right now
    earlier = [e for e in records if wf._num(e) <= task.get("reopened_after", 0)]
    records = [e for e in records if e not in earlier]
    if task["status"] == "done":  # it was verified when it was finished; later changes belong to other tasks
        records = [dict(e, stale=False, superseded=False) for e in records]
    if not records:
        return {"state": "none", "evidence": [], "missing": list(task.get("checks") or []),
                **({"earlier": [e["id"] for e in earlier]} if earlier else {})}
    kinds = sorted({e["kind"] for e in records} | set(task.get("checks") or []))
    verdicts = {k: wf.latest_verdict(records, k) for k in kinds}
    failed = [k for k, (v, _) in verdicts.items() if v == "failed"]
    # where a change is says nothing of whether it works
    proof = [k for k, (v, _) in verdicts.items() if v == "passed" and k != "scope"]
    passed = [k for k, (v, _) in verdicts.items() if v == "passed"]
    stale = [k for k, (v, _) in verdicts.items() if v == "stale"]
    missing = [k for k in task.get("checks") or [] if verdicts[k][0] != "passed"]
    claims = [e["id"] for e in records if e["status"] == "passed" and not wf.evidence_counts(e)]
    state = "failed" if failed else ("passed" if proof and not missing and not stale else "pending")
    if state == "passed" and all(verdicts[k][1].get("source") != "captured" and verdicts[k][1].get("by") != "user" for k in proof):
        state = "reviewed"
    out = {"state": state, "evidence": [e["id"] for e in records], "passed": passed, "failed": failed,
           "missing": missing}
    if state == "passed":  # a command that Nexo ran is not the same as the word of the user
        out["by"] = "nexo" if any(verdicts[k][1].get("source") == "captured" for k in proof) else "user"
    if earlier:
        out["earlier"] = [e["id"] for e in earlier]
    if stale:
        out["stale"] = [verdicts[k][1]["id"] for k in stale]
    if claims and state != "passed":
        out["unverified_claims"] = claims
    ran = {e.get("command") for e in records}
    not_run = [redact(c)[0] for agreed in (data["project"].get("check_commands") or {}).values() for c in agreed if redact(c)[0][:500] not in ran]
    if not_run and task["status"] != "done":  # the task may not need them all: said, not required
        out["not_run"] = not_run
    unmet = [c["id"] for c in criteria_of(task) if not c.get("met")] if task["status"] == "done" else []
    if unmet:  # a criterion that was added or changed after the task was finished
        out.update(state="failed" if failed else "pending", unmet=unmet)
    return out


def accepted(data, state):
    """Whether a verification state is enough to finish a task in this project."""
    return state in ("passed", "waived") or (state == "reviewed" and data["project"].get("rigor") == "light")


def current(data):
    """The project's data with every captured pass marked ``stale`` when the code it checked has changed since, and
    ``superseded`` when its command is no longer one the project agreed; the records of an agreed command are ``firm``.

    A check runs in the project's repository, so it is compared with the repository of now, wherever that is. When the
    folder is there but Git cannot read it, nobody knows whether the code changed: the pass is stale and ``unreadable``.
    Only for reading and for deciding: never written back."""
    states, evidence, project = {}, [], data["project"]
    commands = {kind: {redact(c)[0][:500] for c in agreed} for kind, agreed in (project.get("check_commands") or {}).items()}
    for e in data["evidence"]:
        code = e.get("code")
        if e.get("source") == "captured" and e.get("command") in commands.get(e["kind"], ()):
            e = dict(e, firm=True)  # decided command by command: see workflows.latest_verdict
        if e["status"] == "passed" and e.get("agreed") and project.get("rigor") != "light" and "[redacted" not in e.get("command", "") \
                and e.get("command") not in commands.get(e["kind"], ()):
            e = dict(e, superseded=True)
        if code and e["status"] == "passed":
            path = code["path"] if e["kind"] == "scope" else project.get("repository") or code["path"]
            key = (path, tuple(code.get("exclude") or ()))
            if key not in states:
                try:
                    states[key] = code_state(*key) or ("it is no longer a Git repository" if Path(path).is_dir() else None)
                except ValidationError as exc:
                    states[key] = str(exc)
            now = states[key]  # None: that checkout is gone (a merged worktree), so there is nothing to compare
            if isinstance(now, str):
                e = dict(e, stale=True, unreadable=now)
            elif now and now["tree"] != code["tree"]:
                e = dict(e, stale=True)
        evidence.append(e)
    return dict(data, evidence=evidence)


def dependency_status(by_id, task):
    blockers = [d for d in task.get("depends_on") or [] if by_id.get(d, {}).get("status") != "done"]
    return blockers


def criteria_of(task):
    return task.get("acceptance") or []
