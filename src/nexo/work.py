"""Project workspace (`nexo work`): projects, tasks, milestones, specifications, prompts, workflow runs and evidence.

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

Everything is plain JSON in the user's vault: portable, backed up with it, readable without Nexo. Every write takes
the vault lock and is one journaled transaction whose expected states are the files as read; a batch of changes is
all or nothing. Nothing here calls a model or the network. Agents reach this data only through validated changes
(``change``), always previewed before ``--yes``; the rules that make progress honest are enforced here:

- a task becomes ``done`` only from review or verification, with its acceptance criteria met and verification that
  passed (or a waiver the user gave), never because an agent said so;
- automated checks (tests, builds, linters, scope checks) count as evidence only when Nexo ran the command
  (``evidence_run``); an agent's report of a passing test is stored as a claim;
- approvals (stages, requirements, decisions, prompts, milestones, waivers) must come from the user (``"by": "user"``,
  which the agent sends only after the user said so; Nexo cannot tell people from agents, so this is a protocol the
  skill enforces and the history records);
- a dependency cycle, a broken reference or an invalid transition leaves the files untouched.
"""

import copy
import difflib
import hashlib
import json
import os
import re
import subprocess
import time
from datetime import date, datetime, timezone
from pathlib import Path

from . import kickoff as ko
from . import lanes as lanes_
from . import workflows as wf
from .config import is_custom
from .errors import ConflictError, ValidationError
from .paths import checked_target, safe_relative
from .transaction import _file_state, apply_transaction, recover_unfinished, vault_lock
from .vault import CONFIG_PATH, config_bytes, validate_vault

DEFAULT_FOLDER = "20-Projects/Workspace"
PROJECT = "Project.json"
RUNS = "Runs.json"
ACTIVITY = "Activity.json"
OVERVIEW = "Project.md"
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
PROMPT_STATES = ("draft", "generated", "edited", "approved", "executed", "superseded")
SESSION_KINDS = ("ideation", "implementation", "review")
SESSION_STATES = ("open", "reported", "closed", "abandoned")
RUNTIMES = ("claude-code", "codex", "gemini", "opencode", "cursor", "orca", "manual", "other")
ASSIGNMENT_STATES = ("planned", "started", "reported", "accepted", "rejected")
ACTORS = ("user", "agent", "nexo")

_PID = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MARKER = re.compile(r"^<!-- nexo:generated sha256=([0-9a-f]{64}) -->$", re.M)


def now_text():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------- field checks

class Check:
    """Collects every problem of one change, with the field that caused it."""

    def __init__(self):
        self.errors = []

    def fail(self, label, message):
        self.errors.append("{}: {}".format(label, message))

    def done(self):
        if self.errors:
            raise ValidationError("; ".join(self.errors[:12]))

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

    def flag(self, value, label, default=False):
        if value is None:
            return default
        if type(value) is not bool:
            self.fail(label, "must be true or false")
            return default
        return value

    def unknown(self, op, allowed, label):
        extra = sorted(set(op) - set(allowed) - {"action", "by"})
        if extra:
            self.fail(label, "unknown field(s) " + ", ".join(extra))


def _actor(op):
    by = op.get("by", "agent")
    if by not in ACTORS:
        raise ValidationError("\"by\" must be one of: " + ", ".join(ACTORS))
    return by


def _require_user(op, what):
    if op.get("by") != "user":
        raise ValidationError("Only the user can {}: ask them, and send the change with \"by\": \"user\" once they "
                              "agreed.".format(what))


# ---------------------------------------------------------------- files

def resolve_vault(vault):
    from .discovery import resolve_vault as resolve
    return resolve(vault)


def _read_json(path, relative):
    if path.is_symlink() or not path.is_file():
        raise ValidationError("Not a regular file: {}".format(relative))
    data = path.read_bytes()
    if len(data) > MAX_FILE_BYTES:
        raise ValidationError("File too large ({} bytes): {}".format(len(data), relative))
    try:
        return json.loads(data.decode("utf-8")), data
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValidationError("{} is not valid UTF-8 JSON: {}".format(relative, exc)) from exc


def _dump(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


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
            if entry.is_dir() and not entry.is_symlink() and _PID.match(entry.name) and (entry / PROJECT).is_file():
                found.append(entry.name)
        return found

    def _load_file(self, name, project):
        relative = self.rel(name, project)
        path = checked_target(self.root, relative)
        key = name if project is None else name
        self.states[key] = _file_state(self.root, relative)
        if not path.exists():
            self.data[key], self.raw[key] = _SHAPES[name][0](), b""
            return
        raw, data = _read_json(path, relative)
        if self.states[key]["sha256"] != hashlib.sha256(data).hexdigest():
            raise ConflictError("The workspace changed while it was being read; try again.")
        self.raw[key], self.data[key] = data, _shape(name, raw, relative)

    def load(self, project=None, *, must_exist=True):
        if project is not None:
            if not isinstance(project, str) or not _PID.match(project):
                raise ValidationError("A project id is lowercase letters, digits and '-' (up to 48): {!r}".format(project))
            if must_exist and not checked_target(self.root, self.rel(PROJECT, project)).is_file():
                known = ", ".join(self.projects()) or "none yet"
                raise ValidationError("No project {!r} in the workspace (projects: {}).".format(project, known))
            self.project_id = project
            for name in (PROJECT, RUNS, ACTIVITY):
                self._load_file(name, project)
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


def init(vault=None, folder=None, yes=False):
    """Create the work folder and record it as `work` in the vault configuration."""
    root = resolve_vault(vault)
    with vault_lock(root):
        recover_unfinished(root)
        config = validate_vault(root)["config"]
        current = config.get("work")
        if folder is not None:
            folder = safe_relative(str(folder).strip().strip("/")).as_posix()
        if current and folder and folder != current:
            raise ConflictError("The project workspace is already set up in {}; move it by hand and edit `work` in "
                                ".nexo/config.toml.".format(current))
        chosen = folder or current or (None if is_custom(config) else DEFAULT_FOLDER)
        if chosen is None:
            raise ValidationError("This vault keeps its own layout: choose a folder with --folder.")
        new_config = dict(config, work=chosen)
        from .config import validate_vault_config
        validate_vault_config(new_config)
        target = checked_target(root, chosen)
        if target.exists() and not target.is_dir():
            raise ValidationError("Not a folder: {}".format(chosen))
        changes, expected, kept = {}, {}, []
        for name, data in ((README, README_TEXT.encode("utf-8")), (LIBRARY, _dump(empty_library()))):
            relative = "{}/{}".format(chosen, name)
            if checked_target(root, relative).exists():
                kept.append(relative)
                continue
            changes[relative] = data
            expected[relative] = {"exists": False, "sha256": None, "mode": None}
        if current != chosen:
            changes[CONFIG_PATH] = config_bytes(new_config, version=config["product_version"])
            expected[CONFIG_PATH] = _file_state(root, CONFIG_PATH)
        result = {"ok": True, "vault": str(root), "folder": chosen,
                  "create": sorted(p for p in changes if p != CONFIG_PATH), "keep": kept,
                  "config": CONFIG_PATH in changes, "applied": False, "transaction": None}
        if not changes:
            result["status"] = "already_set_up"
            return result
        if not yes:
            result["status"] = "planned"
            result["next"] = "Review this plan with the user, then run the same command with --yes."
            return result
        result["transaction"] = apply_transaction(root, changes, "work", validator=lambda: validate_vault(root),
                                                  expected=expected)
        result["applied"], result["status"] = True, "set_up"
    return result


# ---------------------------------------------------------------- lookups and integrity

def _index(items):
    return {item["id"]: item for item in items}


def _find(items, ident, what):
    for item in items:
        if item["id"] == ident:
            return item
    raise ValidationError("No {} {!r}.".format(what, ident))


def _next_id(data, prefix):
    counters = data.setdefault("counters", {})
    counters[prefix] = counters.get(prefix, 0) + 1
    return "{}-{}".format(prefix, counters[prefix])


def _dependency_cycle(tasks):
    """A dependency cycle as a list of task ids, or None (iterative depth-first search)."""
    graph = {t["id"]: list(t.get("depends_on") or []) for t in tasks}
    color, parent = {}, {}
    for start in graph:
        if color.get(start):
            continue
        stack = [(start, iter(graph[start]))]
        color[start] = 1
        while stack:
            node, children = stack[-1]
            nxt = next(children, None)
            if nxt is None:
                color[node] = 2
                stack.pop()
                continue
            if nxt not in graph:
                continue
            if color.get(nxt) == 1:
                cycle, cur = [nxt], node
                while cur != nxt:
                    cycle.append(cur)
                    cur = parent[cur]
                cycle.append(nxt)
                return list(reversed(cycle))
            if not color.get(nxt):
                color[nxt], parent[nxt] = 1, node
                stack.append((nxt, iter(graph[nxt])))
    return None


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
    cycle = _dependency_cycle(data["tasks"])
    if cycle:
        errors.append("dependency cycle: " + " -> ".join(cycle))
    by_id = _index(data["tasks"])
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

def task_evidence(data, task_id):
    return [e for e in data["evidence"] if task_id in (e.get("tasks") or [])]


def verification(data, task):
    """The task's verification state from its evidence: none, pending, passed, failed or waived."""
    if task.get("waiver"):
        return {"state": "waived", "by": task["waiver"]["by"], "reason": task["waiver"]["reason"], "evidence": []}
    records = task_evidence(data, task["id"])
    if not records:
        return {"state": "none", "evidence": [], "missing": list(task.get("checks") or [])}
    kinds = sorted({e["kind"] for e in records} | set(task.get("checks") or []))
    verdicts = {k: wf.latest_verdict(records, k) for k in kinds}
    failed = [k for k, (v, _) in verdicts.items() if v == "failed"]
    passed = [k for k, (v, _) in verdicts.items() if v == "passed"]
    missing = [k for k in task.get("checks") or [] if verdicts[k][0] != "passed"]
    claims = [e["id"] for e in records if e["status"] == "passed" and not wf.evidence_counts(e)]
    state = "failed" if failed else ("passed" if passed and not missing else "pending")
    out = {"state": state, "evidence": [e["id"] for e in records], "passed": passed, "failed": failed,
           "missing": missing}
    if claims and state != "passed":
        out["unverified_claims"] = claims
    return out


def dependency_status(by_id, task):
    blockers = [d for d in task.get("depends_on") or [] if by_id.get(d, {}).get("status") != "done"]
    return blockers


def _criteria(task):
    return task.get("acceptance") or []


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
                  "approvals", "accept_reported", "labels", "course", "sources", "worker_commits")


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
    if "accept_reported" in op:
        out["accept_reported"] = check.flag(op.get("accept_reported"), "accept_reported")
    if "worker_commits" in op:
        out["worker_commits"] = check.flag(op.get("worker_commits"), "worker_commits", None)
    if "course" in op:
        out["course"] = _vault_path(check, op.get("course"), "course")
    if "sources" in op:
        out["sources"] = _sources(check, op.get("sources"))
    return out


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
    if not isinstance(pid, str) or not _PID.match(pid):
        check.fail("id", "must be lowercase letters, digits and '-' (up to 48), for example \"billing-api\"")
    fields = _project_fields(op, check, {})
    check.done()
    if pid in ctx.ws.projects() or ctx.created_project:
        raise ValidationError("Project {} already exists.".format(pid))
    _check_course(ctx, fields, op)
    fields.setdefault("approvals", list(wf.DEFAULT_APPROVALS))
    fields.setdefault("accept_reported", False)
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
    ctx.log(_actor(op), "project.create", pid, "created project " + fields["name"])


def _project_update(ctx, op):
    check = Check()
    check.unknown(op, PROJECT_FIELDS, "project.update")
    before = ctx.data["project"]
    fields = _project_fields(op, check, before)
    check.done()
    _check_course(ctx, fields, op)
    if fields.get("status") == "completed" and before.get("status") != "completed":
        open_tasks = [t["id"] for t in ctx.data["tasks"] if t["status"] in OPEN_STATES and not t.get("archived")]
        if open_tasks:
            raise ValidationError("The project still has open tasks ({}); finish, cancel or archive them before "
                                  "completing it.".format(", ".join(open_tasks[:10])))
        _require_user(op, "complete a project")
        fields.setdefault("completed", ctx.now[:10])
    changed = sorted(k for k in fields if fields.get(k) != before.get(k))
    fields["updated"] = ctx.now
    ctx.data["project"] = fields
    ctx.result["changed"] = changed
    ctx.log(_actor(op), "project.update", fields["id"], "changed " + (", ".join(changed) or "nothing"))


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
    tid = _next_id(ctx.data, "T")
    task = dict({"id": tid, "status": status, "created": ctx.now, "updated": ctx.now, "comments": [],
                 "history": [{"at": ctx.now, "to": status, "by": _actor(op)}]}, **fields)
    ctx.data["tasks"].append(task)
    _check_task_refs(ctx, task)
    ctx.result.setdefault("created", []).append(tid)
    ctx.log(_actor(op), "task.add", tid, task["title"])


def _check_task_refs(ctx, task):
    by_id = _index(ctx.data["tasks"])
    for dep in task.get("depends_on") or []:
        if dep not in by_id:
            raise ValidationError("Task {} depends on unknown task {}.".format(task["id"], dep))
    if task.get("parent") and task["parent"] not in by_id:
        raise ValidationError("Task {} has an unknown parent {}.".format(task["id"], task["parent"]))
    if task.get("milestone"):
        _find(ctx.data["milestones"], task["milestone"], "milestone")
    for art in task.get("requirements") or []:
        _find(ctx.data["artifacts"], art, "artifact")
    if task.get("run"):
        _find(ctx.runs["runs"], task["run"], "run")
    cycle = _dependency_cycle(ctx.data["tasks"])
    if cycle:
        raise ValidationError("That would create a dependency cycle: " + " -> ".join(cycle))


def _task_update(ctx, op):
    check = Check()
    check.unknown(op, TASK_FIELDS + ("id",), "task.update")
    task = _find(ctx.data["tasks"], op.get("id"), "task")
    if task.get("archived"):
        raise ValidationError("Task {} is archived.".format(task["id"]))
    fields = _task_fields(ctx, op, check, copy.deepcopy(task))
    check.done()
    changed = sorted(k for k in fields if fields.get(k) != task.get(k))
    task.update(fields, updated=ctx.now)
    _check_task_refs(ctx, task)
    if task["status"] == "done" and set(changed) & {"acceptance", "requirements", "depends_on"}:
        ctx.warn("Task {} is done; its acceptance criteria or references changed, so reopen it if it must be "
                 "verified again.".format(task["id"]))
    ctx.log(_actor(op), "task.update", task["id"], "changed " + (", ".join(changed) or "nothing"))


def _task_move(ctx, op):
    check = Check()
    check.unknown(op, ("id", "to", "reason", "force"), "task.move")
    task = _find(ctx.data["tasks"], op.get("id"), "task")
    to = check.choice(op.get("to"), "to", TASK_STATES)
    reason = check.text(op.get("reason"), "reason", limit=600)
    check.done()
    by = _actor(op)
    frm = task["status"]
    if task.get("archived"):
        raise ValidationError("Task {} is archived.".format(task["id"]))
    if to == frm:
        raise ValidationError("Task {} is already {}.".format(task["id"], to))
    if to not in TASK_TRANSITIONS[frm]:
        raise ValidationError("Task {} cannot go from {} to {}; from {} it can go to: {}.".format(
            task["id"], frm, to, frm, ", ".join(TASK_TRANSITIONS[frm])))
    by_id = _index(ctx.data["tasks"])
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
    criteria = _criteria(task)
    unmet = [c["id"] + " " + c["text"][:60] for c in criteria if not c.get("met")]
    if unmet:
        problems.append("acceptance criteria not met: " + "; ".join(unmet[:5]))
    if not criteria and rigor != "light" and not task.get("waiver"):   # the user accepted it as it is
        problems.append("it has no acceptance criteria (the project's rigor is {}); add them".format(rigor))
    state = verification(ctx.data, task)
    if state["state"] not in ("passed", "waived"):
        detail = {"none": "no evidence recorded", "pending": "evidence missing for {}".format(
            ", ".join(state.get("missing") or []) or "a passing check"), "failed": "checks failed: {}".format(
            ", ".join(state.get("failed") or []))}[state["state"]]
        if state.get("unverified_claims") and not ctx.data["project"].get("accept_reported"):
            detail += " (reported passes {} are claims: run the checks with `nexo work evidence run`)".format(
                ", ".join(state["unverified_claims"]))
        problems.append("verification has not passed: " + detail)
    children = [t["id"] for t in ctx.data["tasks"] if t.get("parent") == task["id"] and t["status"] not in
                ("done", "cancelled") and not t.get("archived")]
    if children:
        problems.append("subtasks still open: " + ", ".join(children))
    if dependency_status(by_id, task):
        problems.append("dependencies not done: " + ", ".join(dependency_status(by_id, task)))
    if problems:
        raise ValidationError("Task {} cannot be done yet: {}.".format(task["id"], "; ".join(problems)))


def _task_criteria(ctx, op):
    check = Check()
    check.unknown(op, ("id", "criterion", "met", "note"), "task.criteria")
    task = _find(ctx.data["tasks"], op.get("id"), "task")
    met = check.flag(op.get("met"), "met", True)
    note = check.text(op.get("note"), "note", limit=600)
    check.done()
    wanted = op.get("criterion")
    crit = None
    for c in _criteria(task):
        if wanted in (c["id"], c["text"]) or (type(wanted) is int and c["id"] == "c{}".format(wanted)):
            crit = c
    if crit is None:
        raise ValidationError("Task {} has no criterion {!r} (ids: {}).".format(
            task["id"], wanted, ", ".join(c["id"] for c in _criteria(task)) or "none"))
    crit.update(met=met, by=_actor(op), at=ctx.now)
    if note:
        crit["note"] = note
    task["updated"] = ctx.now
    ctx.log(_actor(op), "task.criteria", task["id"], "{} {}".format(crit["id"], "met" if met else "not met"))


def _task_comment(ctx, op):
    check = Check()
    check.unknown(op, ("id", "text"), "task.comment")
    task = _find(ctx.data["tasks"], op.get("id"), "task")
    text = check.text(op.get("text"), "text", required=True, limit=8000, multiline=True)
    check.done()
    task.setdefault("comments", []).append({"at": ctx.now, "by": _actor(op), "text": text})
    task["updated"] = ctx.now
    ctx.log(_actor(op), "task.comment", task["id"], text[:120])


def _task_waive(ctx, op):
    check = Check()
    check.unknown(op, ("id", "reason"), "task.waive")
    task = _find(ctx.data["tasks"], op.get("id"), "task")
    reason = check.text(op.get("reason"), "reason", required=True, limit=600)
    check.done()
    _require_user(op, "waive verification")
    task["waiver"] = {"by": "user", "at": ctx.now, "reason": reason}
    task["updated"] = ctx.now
    ctx.log("user", "task.waive", task["id"], reason)


def _task_archive(ctx, op):
    check = Check()
    check.unknown(op, ("id", "reason", "restore"), "task.archive")
    task = _find(ctx.data["tasks"], op.get("id"), "task")
    reason = check.text(op.get("reason"), "reason", limit=600)
    restore = check.flag(op.get("restore"), "restore")
    check.done()
    if restore:
        task.pop("archived", None)
        ctx.log(_actor(op), "task.archive", task["id"], "restored")
        return
    if task["status"] not in ("done", "cancelled", "backlog"):
        raise ValidationError("Only done, cancelled or backlog tasks can be archived; task {} is {}.".format(
            task["id"], task["status"]))
    dependents = [t["id"] for t in ctx.data["tasks"] if task["id"] in (t.get("depends_on") or [])
                  and t["status"] in OPEN_STATES and not t.get("archived")]
    if dependents and task["status"] != "done":
        raise ValidationError("Open tasks depend on {}: {}.".format(task["id"], ", ".join(dependents)))
    task["archived"] = {"at": ctx.now, "by": _actor(op), "reason": reason}
    ctx.log(_actor(op), "task.archive", task["id"], reason or "archived")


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
    mid = _next_id(ctx.data, "M")
    ctx.data["milestones"].append(dict({"id": mid, "status": "open", "created": ctx.now}, **fields))
    ctx.result.setdefault("created", []).append(mid)
    ctx.log(_actor(op), "milestone.add", mid, fields["title"])


def _milestone_update(ctx, op):
    check = Check()
    check.unknown(op, MILESTONE_FIELDS + ("id", "criterion", "deliverable", "met", "done", "artifact", "close",
                                          "reopen", "reason"), "milestone.update")
    ms = _find(ctx.data["milestones"], op.get("id"), "milestone")
    fields = _milestone_fields(op, check, copy.deepcopy(ms))
    check.done()
    ms.update(fields)
    if op.get("criterion") is not None:
        crit = next((c for c in ms.get("criteria") or [] if op["criterion"] in (c["id"], c["text"])), None)
        if crit is None:
            raise ValidationError("Milestone {} has no criterion {!r}.".format(ms["id"], op["criterion"]))
        crit.update(met=op.get("met", True) is True, by=_actor(op), at=ctx.now)
    if op.get("deliverable") is not None:
        item = next((d for d in ms.get("deliverables") or [] if op["deliverable"] in (d["id"], d["text"])), None)
        if item is None:
            raise ValidationError("Milestone {} has no deliverable {!r}.".format(ms["id"], op["deliverable"]))
        item.update(done=op.get("done", True) is True, by=_actor(op), at=ctx.now)
        if op.get("artifact"):
            _find(ctx.data["artifacts"], op["artifact"], "artifact")
            item["artifact"] = op["artifact"]
    if op.get("close"):
        _require_user(op, "close a milestone")
        progress = milestone_progress(ctx.data, ms)
        if progress["blocking"]:
            raise ValidationError("Milestone {} cannot close: {}.".format(ms["id"], "; ".join(progress["blocking"])))
        ms.update(status="closed", closed=ctx.now)
    if op.get("reopen"):
        if not op.get("reason"):
            raise ValidationError("Say why the milestone is reopened (\"reason\").")
        ms.update(status="open", reopened={"at": ctx.now, "reason": op["reason"]})
    ctx.log(_actor(op), "milestone.update", ms["id"], "updated" + (" and closed" if op.get("close") else ""))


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
        _require_user(op, "approve a {}".format(kind))
    for link in links:
        _find(ctx.data["artifacts"], link, "artifact")
    aid = _next_id(ctx.data, ARTIFACT_KINDS[kind][1])
    art = {"id": aid, "kind": kind, "title": title, "body": body, "status": status, "version": 1, "links": links,
           "tags": tags, "private": private, "meta": meta, "created": ctx.now, "updated": ctx.now, "revisions": [],
           "by": _actor(op)}
    for key in ("run", "task", "source"):
        if op.get(key):
            art[key] = str(op[key])[:40]
    if art.get("run"):
        _find(ctx.runs["runs"], art["run"], "run")
    if art.get("task"):
        _find(ctx.data["tasks"], art["task"], "task")
    ctx.data["artifacts"].append(art)
    ctx.result.setdefault("created", []).append(aid)
    ctx.log(_actor(op), "artifact.add", aid, "{} {}".format(kind, title))


def _artifact_update(ctx, op):
    check = Check()
    check.unknown(op, ("id", "title", "body", "links", "tags", "private", "meta", "run", "task", "note"),
                  "artifact.update")
    art = _find(ctx.data["artifacts"], op.get("id"), "artifact")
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
        _find(ctx.data["artifacts"], link, "artifact")
        if link == art["id"]:
            raise ValidationError("An artifact cannot link to itself.")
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
            done = [t for t in affected if _index(ctx.data["tasks"])[t]["status"] == "done"]
            if done:
                ctx.warn("Done tasks {} were verified against the previous version.".format(", ".join(done)))
    art.update(new, updated=ctx.now)
    ctx.log(_actor(op), "artifact.update", art["id"], "version {}".format(art["version"]) if content_changed
            else "metadata")


def _artifact_status(ctx, op):
    check = Check()
    check.unknown(op, ("id", "to", "reason", "superseded_by"), "artifact.status")
    art = _find(ctx.data["artifacts"], op.get("id"), "artifact")
    to = check.choice(op.get("to"), "to", ARTIFACT_STATES)
    reason = check.text(op.get("reason"), "reason", limit=600)
    check.done()
    if to not in ARTIFACT_TRANSITIONS[art["status"]]:
        raise ValidationError("Artifact {} cannot go from {} to {}.".format(art["id"], art["status"], to))
    family = ARTIFACT_KINDS[art["kind"]][0]
    if to in ("approved", "rejected") and family in ("spec", "decision"):
        _require_user(op, "approve or reject a {}".format(art["kind"]))
    if to == "superseded":
        successor = _find(ctx.data["artifacts"], op.get("superseded_by"), "artifact")
        if successor["id"] == art["id"]:
            raise ValidationError("An artifact cannot supersede itself.")
        art["superseded_by"] = successor["id"]
    art["status"] = to
    art["updated"] = ctx.now
    art.setdefault("status_history", []).append({"at": ctx.now, "to": to, "by": _actor(op), "reason": reason})
    ctx.log(_actor(op), "artifact.status", art["id"], "-> {}".format(to) + (": " + reason if reason else ""))


EVIDENCE_FIELDS = ("kind", "name", "status", "summary", "tasks", "artifacts", "run", "stage", "command", "exit_code")


def _evidence_add(ctx, op, captured=None):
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
        _find(ctx.data["tasks"], t, "task")
    for a in artifacts:
        _find(ctx.data["artifacts"], a, "artifact")
    if op.get("run"):
        run = _find(ctx.runs["runs"], op["run"], "run")
        if op.get("stage"):
            wf._stage(run, op["stage"])
    by = _actor(op)
    if kind == "manual" and status == "passed" and by != "user":
        raise ValidationError("A manual check passes only when the user did it (\"by\": \"user\").")
    eid = _next_id(ctx.data, "E")
    record = {"id": eid, "kind": kind, "name": name, "status": status, "summary": summary, "tasks": tasks,
              "artifacts": artifacts, "run": op.get("run"), "stage": op.get("stage"), "at": ctx.now, "by": by,
              "source": "reported"}
    if op.get("command"):
        record["command"] = str(op["command"])[:500]
    if captured:
        record.update(captured, source="captured", by="nexo")
    elif kind not in wf.JUDGEMENT_KINDS and status == "passed":
        ctx.warn("{} is a reported {} result: it is stored as a claim and does not verify anything until the "
                 "check is run through `nexo work evidence run`.".format(eid, kind))
    ctx.data["evidence"].append(record)
    ctx.result.setdefault("created", []).append(eid)
    ctx.log(record["by"], "evidence.add", eid, "{} {} {}{}".format(kind, name, status,
                                                                  " (captured)" if captured else ""))


# ---------------------------------------------------------------- prompts and sessions

def _prompt_generate(ctx, op):
    from . import prompts
    check = Check()
    check.unknown(op, ("id", "title", "type", "task", "run", "stage", "role", "include_repo", "files",
                       "include_private", "max_chars", "intent", "note"), "prompt.generate")
    ptype = check.choice(op.get("type"), "type", prompts.PROMPT_TYPES, None)
    title = check.text(op.get("title"), "title", limit=200)
    intent = check.text(op.get("intent"), "intent", limit=8000, multiline=True)
    files = check.texts(op.get("files"), "files", 12, 300)
    check.done()
    existing = _find(ctx.data["prompts"], op["id"], "prompt") if op.get("id") else None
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
        pid = _next_id(ctx.data, "P")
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
    ctx.log(_actor(op), "prompt.generate", existing["id"], "version {} ({} chars, {} gaps)".format(
        version["n"], len(built["text"]), len(built["gaps"])))


def _add_version(prompt, text, state, ctx, op, built=None, parent=None):
    n = len(prompt["versions"]) + 1
    version = {"n": n, "state": state, "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
               "created": ctx.now, "by": _actor(op), "note": op.get("note"), "parent": parent}
    if built:
        version.update(sections=built["sections"], context=built["context"], gaps=built["gaps"],
                       assumptions=built["assumptions"], warnings=built["warnings"])
    prompt["versions"].append(version)
    prompt["updated"] = ctx.now
    return version


def _version(prompt, n):
    if n is None:
        return prompt["versions"][-1]
    for v in prompt["versions"]:
        if v["n"] == n:
            return v
    raise ValidationError("Prompt {} has no version {}.".format(prompt["id"], n))


def _prompt_edit(ctx, op):
    from . import prompts
    check = Check()
    check.unknown(op, ("id", "text", "from", "note", "title", "type", "task", "run"), "prompt.edit")
    text = check.text(op.get("text"), "text", required=True, limit=prompts.HARD_MAX_CHARS, multiline=True)
    check.done()
    if op.get("id"):
        prompt = _find(ctx.data["prompts"], op["id"], "prompt")
        base = _version(prompt, op.get("from"))
        if text == base["text"]:
            raise ValidationError("The text is the same as version {}.".format(base["n"]))
        parent = base["n"]
    else:
        ptype = op.get("type") or "feature"
        if ptype not in prompts.PROMPT_TYPES:
            raise ValidationError("type must be one of: " + ", ".join(prompts.PROMPT_TYPES))
        prompt = {"id": _next_id(ctx.data, "P"), "title": op.get("title") or "Prompt", "type": ptype,
                  "task": op.get("task"), "run": op.get("run"), "approved": None, "versions": [], "created": ctx.now}
        ctx.data["prompts"].append(prompt)
        parent = None
    findings = prompts.secret_findings(text)
    if findings:
        raise ValidationError("The text looks like it contains a secret ({}); remove it.".format(", ".join(findings)))
    version = _add_version(prompt, text, "edited" if parent else "draft", ctx, op, parent=parent)
    if parent:
        base = _version(prompt, parent)
        for key in ("context", "sections", "gaps", "assumptions"):
            if key in base:
                version[key] = base[key]
    ctx.result.setdefault("created", []).append("{}@{}".format(prompt["id"], version["n"]))
    ctx.log(_actor(op), "prompt.edit", prompt["id"], "version {} from {}".format(version["n"], parent or "scratch"))


def _prompt_approve(ctx, op):
    check = Check()
    check.unknown(op, ("id", "version", "accept_gaps", "note"), "prompt.approve")
    prompt = _find(ctx.data["prompts"], op.get("id"), "prompt")
    check.done()
    _require_user(op, "approve a prompt")
    version = _version(prompt, op.get("version"))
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
    prompt = _find(ctx.data["prompts"], op.get("id"), "prompt")
    reason = check.text(op.get("reason"), "reason", required=True, limit=600)
    check.done()
    version = _version(prompt, op.get("version"))
    if version["state"] in ("executed", "superseded"):
        raise ValidationError("Version {} is already {}.".format(version["n"], version["state"]))
    version.update(state="superseded", superseded_reason=reason)
    if prompt["approved"] == version["n"]:
        prompt["approved"] = None
    ctx.log(_actor(op), "prompt.supersede", prompt["id"], "version {}: {}".format(version["n"], reason))


SESSION_FIELDS = ("kind", "title", "prompt", "version", "task", "run", "stage", "runtime", "external", "parent", "summary")


def _session_start(ctx, op):
    check = Check()
    check.unknown(op, SESSION_FIELDS, "session.start")
    kind = check.choice(op.get("kind"), "kind", SESSION_KINDS, "ideation")
    runtime = check.choice(op.get("runtime"), "runtime", RUNTIMES, "manual")
    title = check.text(op.get("title"), "title", limit=200)
    external = check.text(op.get("external"), "external", limit=200)
    check.done()
    sess = {"id": _next_id(ctx.data, "S"), "kind": kind, "title": title or kind.title() + " session",
            "runtime": runtime, "external": external, "state": "open", "started": ctx.now, "by": _actor(op)}
    for key in ("task", "run", "stage", "parent"):
        if op.get(key):
            sess[key] = op[key]
    if sess.get("task"):
        _find(ctx.data["tasks"], sess["task"], "task")
    if sess.get("run"):
        _find(ctx.runs["runs"], sess["run"], "run")
    if sess.get("parent"):
        _find(ctx.data["sessions"], sess["parent"], "session")
    if kind == "implementation":
        if not op.get("prompt"):
            raise ValidationError("An implementation session starts from an approved prompt (\"prompt\").")
        prompt = _find(ctx.data["prompts"], op["prompt"], "prompt")
        n = op.get("version") or prompt["approved"]
        if n is None:
            raise ValidationError("Prompt {} has no approved version; the user approves one first.".format(prompt["id"]))
        version = _version(prompt, n)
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
        sess["prompt"] = _find(ctx.data["prompts"], op["prompt"], "prompt")["id"]
    ctx.data["sessions"].append(sess)
    ctx.result.setdefault("created", []).append(sess["id"])
    ctx.result["session"] = sess["id"]
    ctx.log(_actor(op), "session.start", sess["id"], "{} session ({})".format(kind, runtime))


REPORT_FIELDS = ("implemented", "files", "decisions", "tests", "limitations", "blockers", "followups")


def _session_report(ctx, op):
    check = Check()
    check.unknown(op, ("id", "summary", "artifacts", "state", "note") + REPORT_FIELDS, "session.report")
    sess = _find(ctx.data["sessions"], op.get("id"), "session")
    summary = check.text(op.get("summary"), "summary", limit=8000, multiline=True)
    report = {k: check.texts(op.get(k), k, 100, 600) for k in REPORT_FIELDS if k in op}
    state = check.choice(op.get("state"), "state", ("reported", "closed", "abandoned"), "reported")
    artifacts = check.texts(op.get("artifacts"), "artifacts", 50, 40)
    check.done()
    if sess["state"] in ("closed", "abandoned"):
        raise ValidationError("Session {} is {}.".format(sess["id"], sess["state"]))
    for a in artifacts:
        _find(ctx.data["artifacts"], a, "artifact")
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
    ctx.log(_actor(op), "session.report", sess["id"], state + (": " + summary[:100] if summary else ""))


# ---------------------------------------------------------------- runs

def _facts(ctx):
    return {"artifacts": ctx.data["artifacts"], "evidence": ctx.data["evidence"], "tasks": ctx.data["tasks"],
            "prompts": [{"id": p["id"], "run": p.get("run"), "approved": p.get("approved")} for p in ctx.data["prompts"]]}


def _run_start(ctx, op):
    check = Check()
    check.unknown(op, ("template", "version", "task", "title", "rigor", "risk", "size", "flags", "milestone",
                       "skip_kickoff"), "run.start")
    rigor = check.choice(op.get("rigor"), "rigor", wf.RIGOR, ctx.data["project"].get("rigor"))
    risk = check.choice(op.get("risk"), "risk", wf.RISK, "medium")
    size = check.choice(op.get("size"), "size", wf.SIZE, "medium")
    flags = check.texts(op.get("flags"), "flags", 10, 30)
    title = check.text(op.get("title"), "title", limit=200)
    skip = check.text(op.get("skip_kickoff"), "skip_kickoff", limit=600)
    check.done()
    template = resolve_template(ctx.library, op.get("template"), op.get("version"))
    if op.get("milestone"):
        _find(ctx.data["milestones"], op["milestone"], "milestone")
    if template["kickoff"] and (rigor != "light" or ctx.data["project"].get("course")):
        state = kickoff_state(ctx.ws.root, ctx.data)
        if skip:
            _require_user(op, "start without a complete kickoff")
            if not state["ready"]:
                ctx.warn("Started without a complete kickoff ({}): {}".format(", ".join(state["missing"]), skip))
        elif not state["ready"]:
            raise ValidationError("The project's kickoff is not complete, so {} cannot start: {}. See `nexo work "
                                  "kickoff --project {}`. Only the user can start anyway (\"skip_kickoff\": \"<reason>\", "
                                  "\"by\": \"user\").".format(template["id"], ", ".join(
                                      i["title"].lower() for i in state["items"] if i["state"] == "missing"),
                                      ctx.data["project"]["id"]))
    if op.get("task"):
        _find(ctx.data["tasks"], op["task"], "task")
    rid = _next_id(ctx.data, "W")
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
        task = _find(ctx.data["tasks"], op["task"], "task")
        if not task.get("run"):
            task["run"] = rid
    ctx.result.setdefault("created", []).append(rid)
    ctx.result["run"] = wf.summary(run)
    skipped = [s["id"] for s in run["stages"] if s["state"] == "skipped"]
    if skipped:
        ctx.warn("Stages skipped for this run: {}.".format(", ".join(skipped)))
    ctx.log(_actor(op), "run.start", rid, "{} v{} ({} risk, {}, {})".format(template["id"], template["version"], risk,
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
    run = _find(ctx.runs["runs"], op.get("run"), "run")
    for out in outputs:
        _find(ctx.data["artifacts"], out, "artifact")
    approvals = ctx.data["project"].get("approvals", wf.DEFAULT_APPROVALS)
    result = wf.transition(run, RUN_ACTIONS[op["action"]], _facts(ctx), ctx.now, op.get("stage"), note, _actor(op),
                           outputs, approvals)
    ctx.result.setdefault("runs", []).append(result)
    if result.get("status") == "gate_unmet":
        ctx.result["gate_unmet"] = True
    ctx.log(_actor(op), op["action"], run["id"], "{} -> {}".format(result.get("passed") or op.get("stage") or "",
                                                                   result.get("status")))


def _assignment(ctx, op):
    check = Check()
    check.unknown(op, ("run", "id", "stage", "task", "role", "status", "worker", "runtime", "decision", "brief",
                       "report", "note", "external", "lane", "tasks"), "assignment")
    run = _find(ctx.runs["runs"], op.get("run"), "run")
    status = check.choice(op.get("status"), "status", ASSIGNMENT_STATES, "planned")
    note = check.text(op.get("note"), "note", limit=2000, multiline=True)
    check.done()
    by = _actor(op)
    if op.get("id"):
        item = _find(run["assignments"], op["id"], "assignment")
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
            item["report"] = {k: Check().texts(v, k, 100, 600) for k, v in op["report"].items()
                              if k in REPORT_FIELDS + ("summary",)}
        for key in ("worker", "runtime", "external"):
            if op.get(key):
                item[key] = str(op[key])[:120]
        item["status"] = status
        item.setdefault("history", []).append({"at": ctx.now, "to": status, "by": by, "note": note})
        ctx.log(by, "assignment", item["id"], "{} {}".format(run["id"], status))
        return
    stage = wf._stage_def(run, op.get("stage") or (wf.current(run) or {}).get("id"))
    task = _find(ctx.data["tasks"], op["task"], "task") if op.get("task") else None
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
        item.update(lane=str(op["lane"])[:60], tasks=[_find(ctx.data["tasks"], t, "task")["id"]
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
    verdict, record = wf.latest_verdict(task_evidence(ctx.data, item["task"]), "scope")
    if verdict != "passed":
        raise ValidationError("Assignment {} wrote files: record a passing scope check for task {} first (`nexo work "
                              "evidence scope`).".format(item["id"], item["task"]))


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
    entry["versions"].append({"version": version, "definition": source, "saved": ctx.now, "by": _actor(op),
                              "note": note})
    ctx.result["template"] = {"id": template["id"], "version": version}
    ctx.log(_actor(op), "template.save", template["id"], "version {}".format(version))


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
    entry["versions"].append({"version": version, "definition": role, "saved": ctx.now, "by": _actor(op), "note": note})
    ctx.result["role"] = {"id": role["id"], "version": version}
    ctx.log(_actor(op), "role.save", role["id"], "version {}".format(version))


HANDLERS = {
    "project.create": _project_create, "project.update": _project_update,
    "task.add": _task_add, "task.update": _task_update, "task.move": _task_move, "task.criteria": _task_criteria,
    "task.comment": _task_comment, "task.waive": _task_waive, "task.archive": _task_archive,
    "milestone.add": _milestone_add, "milestone.update": _milestone_update,
    "artifact.add": _artifact_add, "artifact.update": _artifact_update, "artifact.status": _artifact_status,
    "evidence.add": _evidence_add,
    "prompt.generate": _prompt_generate, "prompt.edit": _prompt_edit, "prompt.approve": _prompt_approve,
    "prompt.supersede": _prompt_supersede,
    "session.start": _session_start, "session.report": _session_report,
    "run.start": _run_start, "assignment": _assignment,
    "template.save": _template_save, "role.save": _role_save,
}
HANDLERS.update({name: _run_op for name in RUN_ACTIONS})
LIBRARY_ACTIONS = ("template.save", "role.save")
ACTIONS = tuple(HANDLERS)


# ---------------------------------------------------------------- writes

def _write(ws, operation="work"):
    changes, expected = {}, {}
    names = [LIBRARY] + ([PROJECT, RUNS, ACTIVITY] if ws.project_id else [])
    for name in names:
        payload = _dump(ws.data[name])
        if payload != ws.raw.get(name):
            changes[ws.rel(name)] = payload
            expected[ws.rel(name)] = ws.states[name]
    note = None
    if ws.project_id and changes:
        rel = ws.rel(OVERVIEW)
        state = _file_state(ws.root, rel)
        if state["exists"] and not _untouched(checked_target(ws.root, rel)):
            note = "{} was edited by hand, so Nexo left it alone; delete or rename it to get the overview back".format(rel)
        else:
            changes[rel] = render_overview(ws.project, ws.runs).encode("utf-8")
            expected[rel] = state
    if not changes:
        return None, note
    txn = apply_transaction(ws.root, changes, operation, validator=lambda: validate_vault(ws.root), expected=expected)
    return txn, note


def _written_revision(ws):
    digest = hashlib.sha256()
    for name in (PROJECT, RUNS, ACTIVITY, LIBRARY):
        payload = _dump(ws.data[name]) if ws.data.get(name) is not None and (ws.project_id or name == LIBRARY) else b""
        digest.update(hashlib.sha256(payload).digest())
    return digest.hexdigest()[:16]


def _untouched(path):
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    match = _MARKER.search(text)
    if not match:
        return False
    return hashlib.sha256(text[match.end() + 1:].encode("utf-8")).hexdigest() == match.group(1)


def change(op, project=None, vault=None, yes=False, expected=None, now=None):
    """One change (preview without yes). See ``ACTIONS`` and docs/work.md for the change format."""
    return change_batch([op], project, vault, yes, expected, now, single=True)


def change_batch(ops, project=None, vault=None, yes=False, expected=None, now=None, single=False):
    """Many changes to one project (or the library), in order, all or nothing."""
    if not isinstance(ops, list) or not ops:
        raise ValidationError("Give a non-empty JSON list of changes.")
    if len(ops) > MAX_BATCH:
        raise ValidationError("At most {} changes at once; split the list.".format(MAX_BATCH))
    for op in ops:
        if not isinstance(op, dict) or op.get("action") not in HANDLERS:
            raise ValidationError("A change is a JSON object whose \"action\" is one of: " + ", ".join(ACTIONS))
    now = now or now_text()
    creating = ops[0]["action"] == "project.create"
    library_only = all(op["action"] in LIBRARY_ACTIONS for op in ops)
    if not creating and not library_only and project is None:
        raise ValidationError("Name the project (--project <id>); see `nexo work status`.")
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        if creating:
            ws.load(None)
            project = None
        else:
            ws.load(project if not library_only or project else None)
        if expected is not None and expected != ws.revision():
            raise ConflictError("The project changed since it was read (another window, the agent or an editor); "
                                "reload and try again.")
        items, refused = [], 0
        ctx = Ctx(ws, now, {})
        for index, op in enumerate(ops):
            item = {"index": index, "action": op["action"]}
            ctx.result = item
            try:
                if index and op["action"] == "project.create":
                    raise ValidationError("project.create must be the first change of a batch.")
                if ctx.data is None and op["action"] not in LIBRARY_ACTIONS + ("project.create",):
                    raise ValidationError("Name the project (--project <id>).")
                HANDLERS[op["action"]](ctx, op)
                item["ok"] = True
            except ValidationError as exc:
                item.update(ok=False, error=str(exc))
                refused += 1
                if index == 0 and op["action"] == "project.create":
                    items.append(item)
                    break
            items.append(item)
        if ctx.data is not None and not refused:
            problems = integrity(ctx.data, ctx.runs)
            if problems:
                items[-1].update(ok=False, error="the project would be inconsistent: " + "; ".join(problems[:6]))
                refused += 1
        result = {"vault": str(ws.root), "project": ws.project_id, "applied": False}
        if single:
            item = items[0]
            if not item["ok"]:
                raise ValidationError(item["error"])
            result.update({k: v for k, v in item.items() if k != "index"})
        else:
            result.update(ok=not refused, action="batch", changes=items, count=len(items), refused=refused,
                          errors=["change {}: {}".format(i["index"] + 1, i["error"]) for i in items if not i["ok"]],
                          warnings=["change {}: {}".format(i["index"] + 1, w) for i in items
                                    for w in i.get("warnings", [])])
            if refused:
                result.update(status="refused", next="Nothing was written. Fix the changes with errors and run the "
                                                     "whole list again.")
                return result
        if result.get("gate_unmet") or any(i.get("gate_unmet") for i in items):
            result["status"] = "gate_unmet"
            result["next"] = "The stage did not complete: see gate.missing. Nothing else in the change failed."
        if not yes:
            result.setdefault("status", "planned")
            result["next"] = result.get("next") or "Review this with the user, then repeat with --yes."
            return result
        result["transaction"], result["overview"] = _write(ws)
        result["applied"] = True
        result.setdefault("status", "applied")
        result["revision"] = _written_revision(ws)
    return result


# ---------------------------------------------------------------- evidence that Nexo captures

def _tail(text, limit=4000):
    from . import prompts
    text = text[-limit:]
    return prompts.redact(text)[0]


def evidence_run(project, argv, kind="test", name=None, tasks=(), artifacts=(), run=None, stage=None, vault=None,
                 yes=False, timeout=900, cwd=None, now=None, runner=None):
    """Run a check command in the project's repository and record its result as captured evidence.

    The command runs without a shell, in the repository (or a folder inside it), with a timeout; its exit code decides
    passed or failed. Preview without yes shows what would run."""
    if not argv or not all(isinstance(a, str) for a in argv):
        raise ValidationError("Give the command after `--`, for example: -- python -m unittest")
    if kind not in wf.EVIDENCE_KINDS or kind in wf.JUDGEMENT_KINDS:
        raise ValidationError("Captured evidence is for automated checks: " + ", ".join(
            k for k in wf.EVIDENCE_KINDS if k not in wf.JUDGEMENT_KINDS))
    ws = Workspace(vault).load(project)
    repo = ws.project["project"].get("repository")
    if not repo or not Path(repo).is_dir():
        raise ValidationError("Project {} has no repository folder on this machine; set it with project.update "
                              "(\"repository\").".format(project))
    workdir = Path(repo)
    if cwd:
        workdir = (Path(repo) / cwd).resolve()
        if Path(repo).resolve() not in (workdir, *workdir.parents):
            raise ValidationError("--cwd must be inside the repository.")
    plan = {"ok": True, "project": project, "command": list(argv), "cwd": str(workdir), "kind": kind,
            "tasks": list(tasks), "run": run, "stage": stage, "timeout": timeout, "applied": False}
    if not yes:
        plan.update(status="planned", next="Show the user the command; with --yes Nexo runs it and records the result.")
        return plan
    started = time.monotonic()
    runner = runner or subprocess.run
    try:
        proc = runner(list(argv), cwd=str(workdir), capture_output=True, text=True, timeout=timeout,
                      env={**os.environ, "NEXO_EVIDENCE": "1"})
        code, out = proc.returncode, (proc.stdout or "") + (proc.stderr or "")
        status = "passed" if code == 0 else "failed"
    except subprocess.TimeoutExpired as exc:
        code, out, status = None, str(exc.output or "")[-2000:] + "\n[timed out]", "failed"
    except OSError as exc:
        code, out, status = None, "could not start: {}".format(exc), "not_run"
    captured = {"exit_code": code, "duration": round(time.monotonic() - started, 2), "output_tail": _tail(out),
                "cwd": os.path.relpath(workdir, repo) if workdir != Path(repo) else "."}
    op = {"action": "evidence.add", "kind": kind, "name": name or " ".join(argv)[:120], "status": status,
          "tasks": list(tasks), "artifacts": list(artifacts), "run": run, "stage": stage,
          "command": " ".join(argv)[:500], "by": "nexo"}
    op = {k: v for k, v in op.items() if v not in (None, [], ())}
    return _record_captured(op, captured, project, vault, now, plan)


def _record_captured(op, captured, project, vault, now, plan):
    now = now or now_text()
    ws = Workspace(vault)
    with vault_lock(ws.root):
        recover_unfinished(ws.root)
        ws.load(project)
        result = {}
        ctx = Ctx(ws, now, result)
        _evidence_add(ctx, op, captured)
        problems = integrity(ctx.data, ctx.runs)
        if problems:
            raise ValidationError("; ".join(problems))
        txn, note = _write(ws)
    record = ws.project["evidence"][-1]
    plan.update(status=record["status"], applied=True, transaction=txn, evidence=record, overview=note,
                ok=record["status"] == "passed")
    return plan


def evidence_scope(project, task_id, contract_path, checkout=None, vault=None, yes=False, now=None):
    """Run Nexo's task-contract scope check for a task's worker checkout and record the result as evidence."""
    from .contracts import check_scope, load_contract
    ws = Workspace(vault).load(project)
    _find(ws.project["tasks"], task_id, "task")
    path = checkout or ws.project["project"].get("repository")
    if not path:
        raise ValidationError("Give the worker's checkout (--path) or set the project's repository.")
    plan = {"ok": True, "project": project, "task": task_id, "contract": str(contract_path), "checkout": str(path),
            "applied": False}
    if not yes:
        plan.update(status="planned", next="With --yes Nexo runs the scope check and records it for the task.")
        return plan
    report = check_scope(path, load_contract(contract_path))
    status = "passed" if report.get("ok") else "failed"
    summary = "{} changed path(s); violations: {}".format(len(report.get("changed", [])),
                                                         len(report.get("violations", [])))
    captured = {"exit_code": 0 if report.get("ok") else 1, "duration": 0,
                "output_tail": json.dumps(report.get("violations", [])[:40])[:4000], "cwd": "."}
    op = {"action": "evidence.add", "kind": "scope", "name": "scope check", "status": status, "tasks": [task_id],
          "summary": summary, "by": "nexo"}
    return _record_captured(op, captured, project, vault, now, plan)


# ---------------------------------------------------------------- reads

def status(vault=None):
    ws = Workspace(vault, required=False)
    if ws.folder is None:
        return {"ok": True, "set_up": False, "vault": str(ws.root),
                "next": "Run `nexo work init` (preview), then with --yes, to create the project workspace."}
    projects = []
    for pid in ws.projects():
        try:
            one = Workspace(vault).load(pid)
        except (ValidationError, ConflictError) as exc:
            projects.append({"id": pid, "error": str(exc)})
            continue
        data = one.project
        counts = {}
        for t in data["tasks"]:
            if not t.get("archived"):
                counts[t["status"]] = counts.get(t["status"], 0) + 1
        active_runs = [r["id"] for r in one.runs["runs"] if r["state"] not in wf.TERMINAL_RUN]
        p = data["project"]
        projects.append({"id": pid, "name": p["name"], "type": p.get("type"), "stage": p.get("stage"),
                         "status": p.get("status"), "priority": p.get("priority"), "target": p.get("target"),
                         "tasks": counts, "open": sum(counts.get(s, 0) for s in OPEN_STATES),
                         "active_runs": active_runs, "updated": p.get("updated")})
    return {"ok": True, "set_up": True, "vault": str(ws.root), "folder": ws.folder, "projects": projects,
            "templates": len(ws.load().library["templates"]), "roles": len(ws.library["roles"])}


def _task_row(data, task, by_id):
    ver = verification(data, task)
    blockers = dependency_status(by_id, task)
    row = {k: task.get(k) for k in ("id", "title", "status", "priority", "kind", "role", "assignee", "labels",
                                    "milestone", "parent", "depends_on", "due", "estimate", "actual", "run",
                                    "updated", "paths", "requirements")}
    row.update(phase=TASK_PHASE[task["status"]], verification=ver["state"], waiting_for=blockers,
               criteria=[sum(1 for c in _criteria(task) if c.get("met")), len(_criteria(task))],
               archived=bool(task.get("archived")),
               ready=task["status"] in ("backlog", "ready") and not blockers)
    return row


PRIORITY_ORDER = {p: n for n, p in enumerate(PRIORITIES)}
SORTS = ("priority", "due", "updated", "status", "id", "title")
GROUPS = ("status", "priority", "milestone", "role", "assignee", "phase", "verification", "label")


def tasks(project, vault=None, status=None, priority=None, role=None, assignee=None, milestone=None, label=None,
          verification_state=None, run=None, search=None, due_before=None, ready=False, include_archived=False,
          sort="priority", group=None, limit=None, offset=0):
    """Filtered, sorted and optionally grouped task rows."""
    ws = Workspace(vault).load(project)
    data = ws.project
    by_id = _index(data["tasks"])
    rows = [_task_row(data, t, by_id) for t in data["tasks"] if include_archived or not t.get("archived")]

    def wanted(values, value):
        return not values or value in values

    def split(value):
        if value is None:
            return None
        return [v for v in (value if isinstance(value, (list, tuple)) else str(value).split(",")) if v]

    status, priority, role, assignee = split(status), split(priority), split(role), split(assignee)
    milestone, verification_state = split(milestone), split(verification_state)
    needle = (search or "").casefold()
    out = []
    for row in rows:
        task = by_id[row["id"]]
        if not (wanted(status, row["status"]) and wanted(priority, row["priority"]) and wanted(role, row["role"])
                and wanted(assignee, row["assignee"]) and wanted(milestone, row["milestone"])
                and wanted(verification_state, row["verification"])):
            continue
        if label and label not in (row["labels"] or []):
            continue
        if run and row["run"] != run:
            continue
        if due_before and not (row["due"] and row["due"] <= due_before):
            continue
        if ready and not row["ready"]:
            continue
        if needle and needle not in (task["title"] + " " + (task.get("description") or "") + " " +
                                     task["id"]).casefold():
            continue
        out.append(row)
    if sort not in SORTS:
        raise ValidationError("sort must be one of: " + ", ".join(SORTS))
    keys = {"priority": lambda r: (PRIORITY_ORDER[r["priority"]], r["due"] or "9999", _num(r["id"])),
            "due": lambda r: (r["due"] or "9999", PRIORITY_ORDER[r["priority"]]),
            "updated": lambda r: r["updated"] or "", "status": lambda r: (TASK_STATES.index(r["status"]), _num(r["id"])),
            "id": lambda r: _num(r["id"]), "title": lambda r: r["title"].casefold()}
    out.sort(key=keys[sort], reverse=sort == "updated")
    total = len(out)
    if limit:
        out = out[offset:offset + limit]
    result = {"ok": True, "project": project, "total": total, "tasks": out}
    if group:
        if group not in GROUPS:
            raise ValidationError("group must be one of: " + ", ".join(GROUPS))
        groups = {}
        for row in out:
            keys_ = row["labels"] or [None] if group == "label" else [row.get(group)]
            for key in keys_:
                groups.setdefault(key or "(none)", []).append(row["id"])
        result["groups"] = groups
    return result


def _num(ident):
    try:
        return int(str(ident).rsplit("-", 1)[-1])
    except ValueError:
        return 0


def board(project, vault=None, **filters):
    rows = tasks(project, vault, **filters)["tasks"]
    columns = [{"status": s, "phase": TASK_PHASE[s], "tasks": [r for r in rows if r["status"] == s]} for s in TASK_STATES]
    return {"ok": True, "project": project, "columns": columns, "transitions": {k: list(v) for k, v in TASK_TRANSITIONS.items()}}


def _waves(open_tasks, by_id):
    """Topological levels of open tasks: each wave only waits for earlier waves or finished tasks."""
    remaining = {t["id"]: t for t in open_tasks}
    level, waves = {}, []
    while remaining:
        wave = [tid for tid, t in remaining.items()
                if all(by_id.get(d, {}).get("status") == "done" or d in level or
                       (d not in remaining and by_id.get(d, {}).get("status") == "cancelled")
                       for d in t.get("depends_on") or [])
                and all(d not in remaining for d in t.get("depends_on") or [])]
        if not wave:
            break
        for tid in wave:
            level[tid] = len(waves)
            remaining.pop(tid)
        waves.append(sorted(wave, key=_num))
    return waves


def plan(project, vault=None, run=None):
    """What can start now, what is blocked and by what, and which tasks can run in parallel safely."""
    ws = Workspace(vault).load(project)
    data = ws.project
    by_id = _index(data["tasks"])
    pool = [t for t in data["tasks"] if not t.get("archived") and t["status"] in OPEN_STATES
            and (run is None or t.get("run") == run)]
    ready = [t["id"] for t in pool if t["status"] in ("backlog", "ready") and not dependency_status(by_id, t)]
    blocked = [{"task": t["id"], "waiting_for": dependency_status(by_id, t), "status": t["status"],
                "reason": next((h.get("reason") for h in reversed(t.get("history") or []) if h.get("to") == "blocked"),
                               None) if t["status"] == "blocked" else None}
               for t in pool if dependency_status(by_id, t) or t["status"] == "blocked"]
    waves = []
    for n, wave in enumerate(_waves(pool, by_id)):
        groups, notes = [], []
        for tid in wave:
            task = by_id[tid]
            if not task.get("paths"):
                notes.append("{} declares no owned paths: run it alone or give it paths".format(tid))
                groups.append([tid])
                continue
            for group in groups:
                if all(by_id[o].get("paths") and not lanes_.overlap(task["paths"], by_id[o]["paths"]) for o in group):
                    group.append(tid)
                    break
            else:
                groups.append([tid])
        parallel = [g for g in groups if len(g) > 1]
        waves.append({"wave": n + 1, "tasks": wave, "parallel_groups": parallel, "notes": notes})
    critical = _critical_path(pool, by_id)
    return {"ok": True, "project": project, "ready": sorted(ready, key=_num), "blocked": blocked, "waves": waves,
            "critical_path": critical,
            "advice": "Run tasks of one parallel group in separate worktrees with their own task contracts; tasks "
                      "without owned paths, or whose paths overlap, run one after another."}


def kickoff(project, vault=None):
    """What must be settled before work starts, with the question for the user and the change that settles each item."""
    ws = Workspace(vault).load(project)
    return dict(kickoff_state(ws.root, ws.project), ok=True, project=project)


def coverage(project, vault=None, milestone=None):
    """Each requirement with the tasks that fulfil it and how far they are."""
    ws = Workspace(vault).load(project)
    if milestone:
        _find(ws.project["milestones"], milestone, "milestone")
    return dict(ko.coverage(ws.project, milestone), ok=True, project=project, milestone=milestone)


def _layout(ws, run, probe, route):
    from . import orchestration
    data = ws.project
    repo = data["project"].get("repository")
    start = repo if repo and Path(repo).is_dir() else None

    def decide(category, risk, size):
        try:
            return (route or orchestration.route)(category, risk, size, start=start, probe=probe)
        except ValidationError as exc:
            return {"decision": "primary", "reason": "routing unavailable: {}".format(exc)}

    params = run["params"] if run else {}
    return lanes_.layout(data, all_roles(ws.library), decide, params.get("risk", "medium"), params.get("rigor"),
                         params.get("size", "medium"), run["id"] if run else None)


def lanes(project, vault=None, run=None, probe=False, route=None):
    """How the open work splits into branches and agents under the orchestration policy. Starts nothing."""
    ws = Workspace(vault).load(project)
    found = _find(ws.runs["runs"], run, "run") if run else None
    return dict(_layout(ws, found, probe, route), ok=True, project=project, run=run,
                honesty="Nothing was started: `start.command` is what the agent runs once the lane's brief is written.")


def _critical_path(pool, by_id):
    ids = {t["id"] for t in pool}
    memo = {}

    def longest(tid, depth=0):
        if tid in memo:
            return memo[tid]
        if depth > len(ids) + 1:
            return [tid]
        deps = [d for d in by_id[tid].get("depends_on") or [] if d in ids]
        best = max((longest(d, depth + 1) for d in deps), key=len, default=[])
        memo[tid] = best + [tid]
        return memo[tid]

    return max((longest(t) for t in ids), key=len, default=[])


def impact(project, target, vault=None):
    """What a change to a task or an artifact could affect."""
    ws = Workspace(vault).load(project)
    data = ws.project
    by_id = _index(data["tasks"])
    dependents = {}
    for t in data["tasks"]:
        for d in t.get("depends_on") or []:
            dependents.setdefault(d, []).append(t["id"])
    result = {"ok": True, "project": project, "target": target}
    seeds = []
    if target in by_id:
        seeds = [target]
        result["kind"] = "task"
        result["children"] = [t["id"] for t in data["tasks"] if t.get("parent") == target]
    else:
        art = _find(data["artifacts"], target, "task or artifact")
        result["kind"] = "artifact"
        related = {art["id"]}
        changed = True
        while changed:
            changed = False
            for a in data["artifacts"]:
                if a["id"] not in related and set(a.get("links") or []) & related:
                    related.add(a["id"])
                    changed = True
        result["artifacts"] = sorted(related - {art["id"]})
        seeds = [t["id"] for t in data["tasks"] if set(t.get("requirements") or []) & related]
        result["tasks"] = seeds
        result["evidence"] = [e["id"] for e in data["evidence"] if set(e.get("artifacts") or []) & related]
        result["prompts"] = [p["id"] for p in data["prompts"] if any(
            c.get("ref") in related for v in p["versions"] for c in v.get("context") or [])]
    downstream, queue = set(), list(seeds)
    while queue:
        for nxt in dependents.get(queue.pop(), []):
            if nxt not in downstream:
                downstream.add(nxt)
                queue.append(nxt)
    result["downstream"] = sorted(downstream, key=_num)
    result["reverify"] = sorted((t for t in set(seeds) | downstream if by_id[t]["status"] == "done"), key=_num)
    return result


def trace(project, target, vault=None):
    """Why a task exists and what proves it: requirements, decisions, prompts, sessions, evidence, files."""
    ws = Workspace(vault).load(project)
    data = ws.project
    task = _find(data["tasks"], target, "task")
    arts = _index(data["artifacts"])
    reqs = [arts[a] for a in task.get("requirements") or [] if a in arts]
    linked = {a["id"] for a in reqs}
    for a in reqs:
        linked |= set(a.get("links") or [])
    decisions = [a for a in data["artifacts"] if a["kind"] == "decision" and (
        a["id"] in linked or set(a.get("links") or []) & {r["id"] for r in reqs} or a.get("task") == task["id"])]
    sessions = [s for s in data["sessions"] if s.get("task") == task["id"]]
    files = sorted({f for s in sessions for f in (s.get("report") or {}).get("files", [])})
    prompts_ = [{"id": p["id"], "approved": p.get("approved"), "versions": len(p["versions"])}
                for p in data["prompts"] if p.get("task") == task["id"]]
    run = next((r for r in ws.runs["runs"] if r["id"] == task.get("run")), None)
    ver = verification(data, task)
    unmet = [c for c in _criteria(task) if not c.get("met")]
    return {"ok": True, "project": project, "task": {"id": task["id"], "title": task["title"], "status": task["status"],
                                                     "phase": TASK_PHASE[task["status"]]},
            "why": {"requirements": [{"id": a["id"], "kind": a["kind"], "title": a["title"], "status": a["status"],
                                      "version": a["version"]} for a in reqs],
                    "parent": task.get("parent"), "milestone": task.get("milestone")},
            "decisions": [{"id": a["id"], "title": a["title"], "status": a["status"]} for a in decisions],
            "workflow": wf.summary(run) if run else None, "prompts": prompts_,
            "sessions": [{"id": s["id"], "kind": s["kind"], "state": s["state"], "prompt": s.get("prompt"),
                          "version": s.get("version")} for s in sessions],
            "files": files, "verification": ver,
            "evidence": [{k: e.get(k) for k in ("id", "kind", "name", "status", "source", "exit_code", "at")}
                         for e in task_evidence(data, task["id"])],
            "unverified": {"criteria": [c["id"] + " " + c["text"] for c in unmet],
                           "verification": ver["state"] not in ("passed", "waived")}}


def show(project, vault=None, today=None):
    """Project overview: metadata, progress, milestones, active runs, blockers, verification gaps, risks."""
    ws = Workspace(vault).load(project)
    data = ws.project
    by_id = _index(data["tasks"])
    live = [t for t in data["tasks"] if not t.get("archived")]
    counts = {s: 0 for s in TASK_STATES}
    for t in live:
        counts[t["status"]] += 1
    today = (today or date.today()).isoformat()
    overdue = [t["id"] for t in live if t["status"] in OPEN_STATES and t.get("due") and t["due"] < today]
    unverified = [t["id"] for t in live if t["status"] in ("in_review", "verification")
                  and verification(data, t)["state"] not in ("passed", "waived")]
    claims = [t["id"] for t in live if verification(data, t).get("unverified_claims")]
    risks = [a for a in data["artifacts"] if a["kind"] == "risk" and a["status"] not in ("superseded", "rejected")]
    runs = [wf.summary(r) for r in ws.runs["runs"]]
    pending_approvals = [{"run": r["id"], "stage": wf.current(r)["id"]} for r in ws.runs["runs"]
                         if r["state"] == "waiting_approval" and wf.current(r)]
    pending_approvals += [{"artifact": a["id"], "kind": a["kind"]} for a in data["artifacts"]
                          if a["status"] == "proposed"]
    pending_approvals += [{"prompt": p["id"], "version": p["versions"][-1]["n"]} for p in data["prompts"]
                          if p["versions"] and p["versions"][-1]["state"] in ("generated", "edited")]
    total = len([t for t in live if t["status"] != "cancelled"])
    return {"ok": True, "project": data["project"], "revision": ws.revision(),
            "progress": {"tasks": total, "done": counts["done"], "verified": len(
                [t for t in live if verification(data, t)["state"] in ("passed", "waived")]),
                         "by_status": counts},
            "milestones": [dict(m, progress=milestone_progress(data, m)) for m in data["milestones"]],
            "kickoff": kickoff_state(ws.root, data), "coverage": ko.coverage(data),
            "ready": [t["id"] for t in live if t["status"] in ("backlog", "ready") and not dependency_status(by_id, t)],
            "blocked": [t["id"] for t in live if t["status"] == "blocked"],
            "waiting": [t["id"] for t in live if t["status"] in ("backlog", "ready") and dependency_status(by_id, t)],
            "overdue": overdue, "awaiting_verification": unverified, "unverified_claims": claims,
            "risks": [{"id": a["id"], "title": a["title"], "status": a["status"], "meta": a.get("meta")} for a in risks],
            "runs": runs, "approvals": pending_approvals,
            "artifacts": {k: sum(1 for a in data["artifacts"] if a["kind"] == k) for k in ARTIFACT_KINDS
                          if any(a["kind"] == k for a in data["artifacts"])},
            "recent": ws.activity["events"][-15:][::-1]}


def get(project, ident, vault=None):
    """One task, milestone, artifact, evidence record, prompt, session or run, in full."""
    ws = Workspace(vault).load(project)
    data = ws.project
    for key in ("tasks", "milestones", "artifacts", "evidence", "prompts", "sessions"):
        for item in data[key]:
            if item["id"] == ident:
                out = {"ok": True, "type": key[:-1], "item": item}
                if key == "tasks":
                    out["verification"] = verification(data, item)
                    out["waiting_for"] = dependency_status(_index(data["tasks"]), item)
                    out["transitions"] = list(TASK_TRANSITIONS[item["status"]])
                if key == "milestones":
                    out["progress"] = milestone_progress(data, item)
                return out
    for run in ws.runs["runs"]:
        if run["id"] == ident:
            cur = wf.current(run)
            facts = {"artifacts": data["artifacts"], "evidence": data["evidence"], "tasks": data["tasks"],
                     "prompts": [{"id": p["id"], "run": p.get("run"), "approved": p.get("approved")}
                                 for p in data["prompts"]]}
            out = {"ok": True, "type": "run", "item": run, "summary": wf.summary(run)}
            if cur:
                out["gate"] = wf.gate(run, cur["id"], facts, data["project"].get("approvals", wf.DEFAULT_APPROVALS))
                out["stage"] = wf._stage_def(run, cur["id"])
                out["needs_missing"] = wf.needs_met(run, cur["id"], facts)
            return out
    raise ValidationError("Nothing with id {!r} in project {}.".format(ident, project))


def activity(project, vault=None, limit=100, target=None):
    ws = Workspace(vault).load(project)
    events = [e for e in ws.activity["events"] if target is None or e.get("target") == target]
    return {"ok": True, "project": project, "total": len(events), "events": events[-limit:][::-1]}


def prompt_text(project, prompt_id, version=None, vault=None):
    ws = Workspace(vault).load(project)
    prompt = _find(ws.project["prompts"], prompt_id, "prompt")
    v = _version(prompt, version)
    return {"ok": True, "project": project, "prompt": prompt_id, "version": v["n"], "state": v["state"],
            "text": v["text"], "context": v.get("context", []), "gaps": v.get("gaps", []),
            "assumptions": v.get("assumptions", [])}


def prompt_diff(project, prompt_id, a, b=None, vault=None):
    ws = Workspace(vault).load(project)
    prompt = _find(ws.project["prompts"], prompt_id, "prompt")
    va, vb = _version(prompt, a), _version(prompt, b)
    diff = "\n".join(difflib.unified_diff(va["text"].splitlines(), vb["text"].splitlines(),
                                          "{}@{}".format(prompt_id, va["n"]), "{}@{}".format(prompt_id, vb["n"]),
                                          lineterm=""))
    return {"ok": True, "prompt": prompt_id, "from": va["n"], "to": vb["n"], "diff": diff,
            "changed": va["text"] != vb["text"]}


def prompt_check(project, prompt_id, version=None, vault=None):
    """Is the prompt's context still current? Compares what it was built from with the project now."""
    from . import prompts
    ws = Workspace(vault).load(project)
    prompt = _find(ws.project["prompts"], prompt_id, "prompt")
    v = _version(prompt, version)
    stale = prompts.stale_context(v.get("context") or [], ws.project, ws.runs)
    return {"ok": True, "prompt": prompt_id, "version": v["n"], "state": v["state"], "fresh": not stale,
            "stale": stale, "next": "Generate a new version to include the changes." if stale else None}


def handoff(project, session_id, vault=None):
    """The text an implementation agent receives: the approved prompt plus how to report back to Nexo."""
    ws = Workspace(vault).load(project)
    sess = _find(ws.project["sessions"], session_id, "session")
    if sess["kind"] != "implementation":
        raise ValidationError("Session {} is an {} session; handoffs are for implementation sessions.".format(
            session_id, sess["kind"]))
    prompt = _find(ws.project["prompts"], sess["prompt"], "prompt")
    v = _version(prompt, sess["version"])
    footer = ("\n\n---\n\n## Reporting back to Nexo\n\nThis is implementation session {sess} of project `{project}` "
              "(prompt {prompt} version {version}{task}). Report through the project workspace, not only in chat:\n\n"
              "- Progress or results: `nexo work change --project {project} '{{\"action\": \"session.report\", \"id\": "
              "\"{sess}\", \"summary\": \"...\", \"implemented\": [...], \"files\": [...], \"tests\": [...], "
              "\"limitations\": [...], \"blockers\": [...]}}'` (preview, then `--yes`).\n"
              "- Test results count only when Nexo runs them: `nexo work evidence run --project {project}{task_flag} "
              "--yes -- <command>`.\n- Move the task to review when the implementation is complete; never to done. "
              "The user accepts it after verification.\n").format(
        sess=session_id, project=project, prompt=prompt["id"], version=v["n"],
        task=", task {}".format(sess["task"]) if sess.get("task") else "",
        task_flag=" --task {}".format(sess["task"]) if sess.get("task") else "")
    return {"ok": True, "session": session_id, "prompt": prompt["id"], "version": v["n"], "text": v["text"] + footer}


def context(project, vault=None, include_private=False, limit=24000):
    """A bounded Markdown context pack of the project for any agent and provider (no conversation needed)."""
    from . import prompts
    ws = Workspace(vault).load(project)
    return {"ok": True, "project": project,
            "text": prompts.project_pack(ws.project, ws.runs, include_private=include_private, limit=limit)}


def templates(vault=None, show_id=None, version=None, diff=None):
    ws = Workspace(vault, required=False)
    library = ws.load().library if ws.folder else empty_library()
    found = all_templates(library)
    if show_id:
        template = resolve_template(library, show_id, version)
        out = {"ok": True, "template": template, "definition": wf.template_source(template)}
        if diff is not None:
            other = resolve_template(library, *diff) if isinstance(diff, tuple) else resolve_template(library, diff)
            out["diff"] = wf.template_diff(other, template)
        entry = next((e for e in library["templates"] if e["id"] == show_id), None)
        out["versions"] = [v["version"] for v in entry["versions"]] if entry else [template["version"]]
        return out
    return {"ok": True, "templates": [{"id": t["id"], "name": t["name"], "version": t["version"], "summary": t["summary"],
                                       "rigor": t["rigor"], "builtin": t["builtin"], "project_types": t["project_types"],
                                       "stages": [s["id"] for s in t["stages"]]} for t in found.values()]}


def roles(vault=None):
    ws = Workspace(vault, required=False)
    library = ws.load().library if ws.folder else empty_library()
    return {"ok": True, "roles": list(all_roles(library).values()),
            "note": "Roles are responsibility profiles, not agents. Which worker (if any) takes a role's work is "
                    "decided by `nexo orchestrate route` from the role's category; a runtime starts it."}


def recommend(vault=None, project_type="software", size="medium", risk="medium", kind=None, flags=()):
    ws = Workspace(vault, required=False)
    library = ws.load().library if ws.folder else empty_library()
    return dict(wf.recommend(all_templates(library), project_type, size, risk, kind, flags), ok=True)


def assign(project, run_id, stage=None, task_id=None, role_id=None, vault=None, yes=False, probe=False, now=None,
           route=None, lane=None):
    """Route a stage's work under the orchestration policy and write the worker brief; --yes records the assignment.

    Nexo launches nothing: the decision names who should do it and how the runtime starts it."""
    from . import orchestration, prompts
    ws = Workspace(vault).load(project)
    data = ws.project
    run = _find(ws.runs["runs"], run_id, "run")
    stage_id = stage or (wf.current(run) or {}).get("id")
    if stage_id is None:
        raise ValidationError("Run {} has no current stage; name one with --stage.".format(run_id))
    stage_def = wf._stage_def(run, stage_id)
    chosen, others = None, []
    if lane:
        if task_id or role_id:
            raise ValidationError("A lane already names its tasks and its role; leave --task and --role out.")
        layout = _layout(ws, run, probe, route)
        chosen = lanes_.find(layout, lane)
        if chosen is None:
            raise ValidationError("Run {} has no lane {!r}; its lanes: {}.".format(
                run_id, lane, ", ".join(x["id"] for x in layout["lanes"]) or "none, the lead does the work"))
        task_id, role_id = chosen["tasks"][0], chosen["role"]
        others = [_find(data["tasks"], t, "task") for t in chosen["tasks"][1:]]
    task = _find(data["tasks"], task_id, "task") if task_id else None
    roles_ = all_roles(ws.library)
    rid = role_id or (task or {}).get("role") or stage_def["role"]
    if rid not in roles_:
        raise ValidationError("Unknown role {!r}.".format(rid))
    role = roles_[rid]
    risk, size = run["params"]["risk"], run["params"]["size"]
    if task and task.get("estimate") is not None:
        size = "small" if task["estimate"] <= 2 else ("medium" if task["estimate"] <= 8 else "large")
    repo = data["project"].get("repository")
    try:
        decision = chosen["decision"] if chosen else (route or orchestration.route)(
            role["category"], risk, size, start=repo if repo and Path(repo).is_dir() else None, probe=probe)
    except ValidationError as exc:
        decision = {"decision": "primary", "reason": "routing unavailable: {}".format(exc)}
    brief = prompts.worker_brief(data, run, stage_def, role, task, others, chosen)
    result = {"ok": True, "project": project, "run": run_id, "stage": stage_id, "role": rid, "task": task_id,
              "decision": {k: decision.get(k) for k in ("decision", "reason", "worker", "automation", "runtime_args",
                                                         "verification", "notes", "profile")},
              "brief": brief, "applied": False,
              "honesty": "Nothing was started. `delegate` names the worker and the runtime arguments; the agent starts "
                         "it (Orca: `orca orchestration worker-start ... --spec-file <brief>`), then records progress "
                         "with the assignment change."}
    if chosen:
        result["lane"] = chosen
    if role["writes"] and task and not task.get("paths"):
        result.setdefault("warnings", []).append("Task {} declares no owned paths; give it paths before a writing "
                                                 "worker starts, and create a task contract.".format(task["id"]))
    if not yes:
        result["status"] = "planned"
        return result
    worker = (decision.get("worker") or {}).get("name") if isinstance(decision.get("worker"), dict) else None
    op = {"action": "assignment", "run": run_id, "stage": stage_id, "task": task_id, "role": rid,
          "decision": result["decision"], "brief": brief, "worker": worker or decision.get("decision"),
          "runtime": decision.get("automation"), "lane": chosen["id"] if chosen else None,
          "tasks": chosen["tasks"] if chosen else None}
    applied = change({k: v for k, v in op.items() if v is not None}, project, vault, True, None, now)
    result.update(applied=True, status="recorded", assignment=applied.get("created", [None])[0],
                  transaction=applied.get("transaction"))
    return result


def inspect_repository(path):
    """What Nexo can tell about a checkout without reading its code: Git state, instruction files, stack markers."""
    from .projects import discover_project, git
    root = Path(path).expanduser()
    if not root.is_dir():
        raise ValidationError("Not a folder: {}".format(path))
    out = {"ok": True, "path": str(root.absolute()), "git": False}
    try:
        info = discover_project(root)
        out.update(git=True, root=str(info["active_root"]), worktree=info["is_worktree"])
        head = git(info["active_root"], "rev-parse", "--short", "HEAD", check=False).stdout.strip()
        branch = git(info["active_root"], "branch", "--show-current", check=False).stdout.strip()
        dirty = git(info["active_root"], "status", "--porcelain", check=False).stdout.splitlines()
        out.update(head=head or None, branch=branch or None, uncommitted=len(dirty))
        root = info["active_root"]
    except ValidationError:
        pass
    markers = {"pyproject.toml": "python", "setup.py": "python", "requirements.txt": "python",
               "package.json": "javascript", "tsconfig.json": "typescript", "Cargo.toml": "rust", "go.mod": "go",
               "pom.xml": "java", "build.gradle": "java", "Gemfile": "ruby", "composer.json": "php",
               "Dockerfile": "docker", "Makefile": "make", "CMakeLists.txt": "c/c++", "mix.exs": "elixir",
               "pubspec.yaml": "dart", "Package.swift": "swift", "*.csproj": "dotnet", "main.tex": "latex"}
    stack = set()
    names = {p.name for p in root.iterdir()} if root.is_dir() else set()
    for marker, tech in markers.items():
        if (marker.startswith("*") and any(n.endswith(marker[1:]) for n in names)) or marker in names:
            stack.add(tech)
    out["stack"] = sorted(stack)
    out["instructions"] = sorted(n for n in names if n in ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules"))
    out["docs"] = sorted(n for n in names if n.lower() in ("readme.md", "contributing.md", "architecture.md",
                                                          "changelog.md", "docs"))
    out["tests"] = sorted(n for n in names if n in ("tests", "test", "spec", "__tests__"))
    out["nexo_profile"] = ".nexo-project.toml" in names
    out["note"] = "Facts from file names and Git only; read the instruction files and docs before planning."
    return out


# ---------------------------------------------------------------- rendering

def render_overview(data, runs):
    p = data["project"]
    lines = ["# {}".format(p["name"]), ""]
    meta = ["**Type** {}".format(p.get("type")), "**Stage** {}".format(p.get("stage")),
            "**Status** {}".format(p.get("status")), "**Priority** {}".format(p.get("priority")),
            "**Rigor** {}".format(p.get("rigor"))]
    if p.get("target"):
        meta.append("**Target** {}".format(p["target"]))
    lines += [" · ".join(meta), ""]
    if p.get("description"):
        lines += [p["description"], ""]
    if p.get("course"):
        lines += ["## Course", "", "- [[{}/Home|{}]]".format(p["course"], p["course"].rsplit("/", 1)[-1])]
        lines += ["- {}: [[{}]]".format(s["role"], s["path"]) for s in p.get("sources") or []] + [""]
    if p.get("objectives"):
        lines += ["## Objectives", ""] + ["- " + o for o in p["objectives"]] + [""]
    live = [t for t in data["tasks"] if not t.get("archived")]
    lines += ["## Tasks", ""]
    for state in TASK_STATES:
        group = [t for t in live if t["status"] == state]
        if not group or state == "cancelled":
            continue
        lines.append("### {} ({})".format(state.replace("_", " ").title(), len(group)))
        lines.append("")
        for t in sorted(group, key=lambda t: (PRIORITY_ORDER[t["priority"]], _num(t["id"])))[:60]:
            ver = verification(data, t)["state"]
            lines.append("- {} {}{}{}".format(t["id"], t["title"], " — {}".format(t["priority"]) if t["priority"] in
                                              ("urgent", "high") else "",
                                              " · verified" if ver == "passed" else (" · waived" if ver == "waived" else "")))
        lines.append("")
    if data["milestones"]:
        lines += ["## Milestones", ""]
        for m in data["milestones"]:
            prog = milestone_progress(data, m)
            lines.append("- {} {} — {} ({}/{} tasks){}".format(m["id"], m["title"], prog["state"].replace("_", " "),
                                                               prog["done"], prog["tasks"],
                                                               " · target " + m["target"] if m.get("target") else ""))
        lines.append("")
    approved = [a for a in data["artifacts"] if a["status"] == "approved" and not a.get("private")
                and ARTIFACT_KINDS[a["kind"]][0] in ("spec", "decision")]
    if approved:
        lines += ["## Approved specification and decisions", ""]
        lines += ["- {} ({}) {} — v{}".format(a["id"], a["kind"], a["title"], a["version"]) for a in approved]
        lines.append("")
    active = [r for r in runs["runs"] if r["state"] not in wf.TERMINAL_RUN]
    if active:
        lines += ["## Workflow runs", ""]
        for r in active:
            s = wf.summary(r)
            lines.append("- {} {} — {} at {} ({}/{} stages)".format(r["id"], r["title"], r["state"].replace("_", " "),
                                                                    s["stage"] or "-", *s["progress"]))
        lines.append("")
    lines += ["Generated by Nexo from `Project.json` and `Runs.json`; edit the project with your agent or "
              "`nexo work open`.", ""]
    body = "\n".join(lines)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return "<!-- nexo:generated sha256={} -->\n{}".format(digest, body)


def render_status(result):
    if not result.get("set_up"):
        return "The project workspace is not set up. " + result.get("next", "")
    lines = ["Project workspace: {}".format(result["folder"])]
    if not result["projects"]:
        lines.append("No projects yet.")
    for p in result["projects"]:
        if "error" in p:
            lines.append("- {}: {}".format(p["id"], p["error"]))
            continue
        lines.append("- {} — {} ({}, {}): {} open tasks{}".format(
            p["id"], p["name"], p["stage"], p["status"], p["open"],
            ", runs " + ", ".join(p["active_runs"]) if p["active_runs"] else ""))
    return "\n".join(lines) + "\n"


def render_show(result):
    p = result["project"]
    prog = result["progress"]
    lines = ["{} ({}) — {} · {} · rigor {}".format(p["name"], p["id"], p.get("stage"), p.get("status"), p.get("rigor")),
             "Tasks: {} done of {}, {} verified · {}".format(prog["done"], prog["tasks"], prog["verified"], ", ".join(
                 "{} {}".format(v, k) for k, v in prog["by_status"].items() if v))]
    if not result["kickoff"]["ready"]:
        lines.append("Kickoff not complete: " + ", ".join(
            i["title"].lower() for i in result["kickoff"]["items"] if i["state"] == "missing"))
    if result["coverage"]["counts"]["uncovered"]:
        lines.append("Requirements without a task: " + ", ".join(
            r["id"] for r in result["coverage"]["requirements"] if r["state"] == "uncovered"))
    for key, label in (("ready", "Ready to start"), ("blocked", "Blocked"), ("overdue", "Overdue"),
                       ("awaiting_verification", "Awaiting verification"), ("unverified_claims", "Unverified claims")):
        if result[key]:
            lines.append("{}: {}".format(label, ", ".join(result[key])))
    for r in result["runs"]:
        if r["state"] not in wf.TERMINAL_RUN:
            lines.append("Run {} {} — {} at {}".format(r["id"], r["title"], r["state"], r["stage"]))
    if result["approvals"]:
        lines.append("Waiting for your approval: " + ", ".join(
            " ".join("{}".format(v) for v in a.values()) for a in result["approvals"]))
    return "\n".join(lines) + "\n"
