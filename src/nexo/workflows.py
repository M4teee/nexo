"""Workflow templates, role profiles and the workflow run state machine of the project workspace (`nexo work`).

Pure logic: nothing here reads the vault, runs a command or calls a model. The ``work_*`` modules load and save the data and
pass the project's tasks, artifacts and evidence in, so every gate is decided on recorded facts.

Concepts
- A **template** is a versioned list of stage contracts (built-in in ``data/work/templates.toml``; users save their own
  versions in the vault's ``Library.json``). A run copies the template's stages when it starts.
- A **stage** names its responsible role and its contract: what it needs, what it produces, which evidence must have
  passed, whether the user approves it, which actions it may and may not take, where it returns on failure
  (``on_fail``, an earlier stage, bounded by ``max_iterations``) and when it applies (``when``).
- A **run** is one execution of a template for a project (and usually a task). Runs and stages move only through the
  transitions below; a stage completes when its gate is satisfied, never because an agent says it finished.
- A **role** is a reusable responsibility profile mapped to an orchestration category. It is not an agent: workers are
  chosen by ``nexo orchestrate route`` and started by a runtime (Orca, an agent's subagents, or the user).

Loops are bounded twice: ``on_fail`` may only point backwards and is limited per stage, and a run refuses to start more
than ``MAX_ATTEMPTS`` stage attempts in total.
"""

import copy
import difflib
import json
import re
import tomllib
from importlib import resources

from .errors import ValidationError
from .kickoff import coverage_missing

SCHEMA = 1
RIGOR = ("light", "standard", "rigorous")
RISK = ("low", "medium", "high")
SIZE = ("small", "medium", "large")
PROJECT_TYPES = ("software", "research", "academic", "infrastructure", "automation", "personal", "other")
CATEGORIES = ("explore", "docs", "implement", "test", "fix", "review", "security", "architecture", "integration",
              "verification")
CAPABILITY = ("low", "standard", "strong")
EVIDENCE_KINDS = ("test", "build", "lint", "typecheck", "scope", "review", "security", "performance", "manual", "other")
# Evidence a person or a reviewing agent produces by judgement; every other kind must be run by Nexo to count.
JUDGEMENT_KINDS = ("review", "manual")
COMMAND_KINDS = tuple(k for k in EVIDENCE_KINDS if k not in JUDGEMENT_KINDS and k != "scope")
TASK_GATES = ("planned", "implemented", "done")
COVERAGE_GATES = ("planned", "accepted")
# Actions that need the user's approval by default (a project can change the list).
DEFAULT_APPROVALS = ("destructive", "migration", "publish", "push", "merge", "release", "deploy", "paid", "sensitive",
                     "out-of-scope")
MAX_STAGES = 30
MAX_ITERATIONS = 10
DEFAULT_ITERATIONS = 3
DEFAULT_RETRIES = 2
MAX_ATTEMPTS = 60

TERMINAL_RUN = ("cancelled", "completed")
# Which run operation is allowed in which run state.
RUN_OPS = {
    "complete": ("running",),
    "fail": ("running", "waiting_approval"),
    "approve": ("waiting_approval",),
    "reject": ("waiting_approval",),
    "request_input": ("running",),
    "resume": ("paused", "waiting_input"),
    "pause": ("running", "waiting_approval", "waiting_input"),
    "cancel": ("running", "waiting_approval", "waiting_input", "paused", "failed"),
    "retry": ("failed", "waiting_input"),
    "rerun": ("running", "waiting_input", "paused", "failed", "completed"),
    "skip": ("running",),
}

_ID = re.compile(r"^[a-z][a-z0-9-]{0,47}$")
_STAGE_FIELDS = {"id", "name", "purpose", "role", "needs", "produces", "evidence", "approval", "actions", "forbidden",
                 "on_fail", "max_iterations", "when", "optional", "parallel", "tasks", "coverage"}
_TEMPLATE_FIELDS = {"id", "name", "version", "summary", "project_types", "rigor", "stage", "base", "kickoff"}
_ROLE_FIELDS = {"id", "name", "summary", "category", "writes", "capability", "responsibilities", "outputs", "allowed",
                "forbidden", "verification"}
_WHEN_KEYS = {"rigor": RIGOR, "risk": RISK, "size": SIZE, "flags": None}


# ---------------------------------------------------------------- packaged data

def _data(name):
    raw = resources.files("nexo").joinpath("data", "work", name).read_text(encoding="utf-8")
    return tomllib.loads(raw)


def builtin_roles():
    data = _data("roles.toml")
    out = {}
    for rid, role in data.get("role", {}).items():
        out[rid] = normalize_role(dict(role, id=rid), builtin=True)
    return out


def builtin_templates(artifact_kinds=None, roles=None):
    roles = roles if roles is not None else builtin_roles()
    out = {}
    for raw in _data("templates.toml").get("template", []):
        template = normalize_template(raw, roles, artifact_kinds, builtin=True)
        out[template["id"]] = template
    return out


# ---------------------------------------------------------------- validation

def _texts(value, label, errors, limit=60, length=400):
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        errors.append("{} must be a list of texts".format(label))
        return []
    if len(value) > limit:
        errors.append("{} has more than {} entries".format(label, limit))
    return [" ".join(v.split())[:length] for v in value]


def _text(value, label, errors, required=False, limit=400):
    if value is None or value == "":
        if required:
            errors.append("{} is required".format(label))
        return ""
    if not isinstance(value, str):
        errors.append("{} must be text".format(label))
        return ""
    value = " ".join(value.split())
    if len(value) > limit:
        errors.append("{} is longer than {} characters".format(label, limit))
    return value


def normalize_role(raw, builtin=False):
    errors = []
    if not isinstance(raw, dict):
        raise ValidationError("A role is an object.")
    extra = set(raw) - _ROLE_FIELDS
    if extra:
        errors.append("unknown role field(s): " + ", ".join(sorted(extra)))
    rid = raw.get("id")
    if not isinstance(rid, str) or not _ID.match(rid):
        errors.append("role id must be lowercase letters, digits and '-'")
    role = {"id": rid, "name": _text(raw.get("name"), "name", errors, True, 80),
            "summary": _text(raw.get("summary"), "summary", errors, False, 300),
            "category": raw.get("category"), "writes": raw.get("writes", False),
            "capability": raw.get("capability", "standard"), "builtin": builtin}
    if role["category"] not in CATEGORIES:
        errors.append("category must be one of: " + ", ".join(CATEGORIES))
    if type(role["writes"]) is not bool:
        errors.append("writes must be true or false")
    if role["capability"] not in CAPABILITY:
        errors.append("capability must be one of: " + ", ".join(CAPABILITY))
    for key in ("responsibilities", "outputs", "allowed", "forbidden"):
        role[key] = _texts(raw.get(key), key, errors, 20, 300)
    role["verification"] = _text(raw.get("verification"), "verification", errors, False, 400)
    if errors:
        raise ValidationError("Invalid role {}: {}".format(rid, "; ".join(errors)))
    return role


def normalize_template(raw, roles, artifact_kinds=None, builtin=False):
    """Validate a template and return it with defaults filled in; raises ValidationError with every problem."""
    errors = []
    if not isinstance(raw, dict):
        raise ValidationError("A workflow template is an object.")
    extra = set(raw) - _TEMPLATE_FIELDS
    if extra:
        errors.append("unknown template field(s): " + ", ".join(sorted(extra)))
    tid = raw.get("id")
    if not isinstance(tid, str) or not _ID.match(tid):
        errors.append("template id must be lowercase letters, digits and '-'")
    version = raw.get("version", 1)
    if type(version) is not int or not 1 <= version <= 10000:
        errors.append("version must be a whole number from 1")
    template = {"id": tid, "name": _text(raw.get("name"), "name", errors, True, 100), "version": version,
                "summary": _text(raw.get("summary"), "summary", errors, False, 400),
                "project_types": raw.get("project_types") or list(PROJECT_TYPES),
                "rigor": raw.get("rigor", "standard"), "builtin": builtin, "kickoff": raw.get("kickoff", False)}
    if type(template["kickoff"]) is not bool:
        errors.append("kickoff must be true or false")
    if raw.get("base") is not None:
        template["base"] = _text(raw.get("base"), "base", errors, False, 100)
    if not isinstance(template["project_types"], list) or not set(template["project_types"]) <= set(PROJECT_TYPES):
        errors.append("project_types must be a list of: " + ", ".join(PROJECT_TYPES))
    if template["rigor"] not in RIGOR:
        errors.append("rigor must be one of: " + ", ".join(RIGOR))
    stages = raw.get("stage")
    if not isinstance(stages, list) or not stages:
        errors.append("a template needs at least one stage")
        stages = []
    if len(stages) > MAX_STAGES:
        errors.append("at most {} stages".format(MAX_STAGES))
    seen, out = [], []
    for n, stage in enumerate(stages):
        label = "stage {}".format(n + 1)
        if not isinstance(stage, dict):
            errors.append(label + " must be an object")
            continue
        extra = set(stage) - _STAGE_FIELDS
        if extra:
            errors.append("{}: unknown field(s) {}".format(label, ", ".join(sorted(extra))))
        sid = stage.get("id")
        if not isinstance(sid, str) or not _ID.match(sid):
            errors.append(label + ": id must be lowercase letters, digits and '-'")
            continue
        label = "stage " + sid
        if sid in seen:
            errors.append(label + " appears twice")
        role = stage.get("role")
        if role not in roles:
            errors.append("{}: unknown role {!r}".format(label, role))
        item = {"id": sid, "name": _text(stage.get("name"), label + " name", errors, True, 100),
                "purpose": _text(stage.get("purpose"), label + " purpose", errors, False, 400), "role": role,
                "needs": _texts(stage.get("needs"), label + " needs", errors, 20),
                "produces": _texts(stage.get("produces"), label + " produces", errors, 20),
                "evidence": _texts(stage.get("evidence"), label + " evidence", errors, 10),
                "approval": stage.get("approval", False),
                "actions": _texts(stage.get("actions"), label + " actions", errors, 20),
                "forbidden": _texts(stage.get("forbidden"), label + " forbidden", errors, 20),
                "on_fail": stage.get("on_fail"), "max_iterations": stage.get("max_iterations", DEFAULT_ITERATIONS),
                "when": stage.get("when") or {}, "optional": stage.get("optional", False),
                "parallel": stage.get("parallel", False), "tasks": stage.get("tasks"),
                "coverage": stage.get("coverage")}
        for key in ("approval", "optional", "parallel"):
            if type(item[key]) is not bool:
                errors.append("{}: {} must be true or false".format(label, key))
        if artifact_kinds is not None:
            for kind in item["needs"] + item["produces"]:
                if kind != "prompt" and kind not in artifact_kinds:
                    errors.append("{}: unknown artifact kind {!r}".format(label, kind))
        for kind in item["evidence"]:
            if kind not in EVIDENCE_KINDS:
                errors.append("{}: unknown evidence kind {!r}".format(label, kind))
        if item["tasks"] is not None and item["tasks"] not in TASK_GATES:
            errors.append("{}: tasks must be one of {}".format(label, ", ".join(TASK_GATES)))
        if item["coverage"] is not None and item["coverage"] not in COVERAGE_GATES:
            errors.append("{}: coverage must be one of {}".format(label, ", ".join(COVERAGE_GATES)))
        if item["on_fail"] is not None and item["on_fail"] not in seen + [sid]:
            errors.append("{}: on_fail must name an earlier stage (loops only go backwards)".format(label))
        if type(item["max_iterations"]) is not int or not 1 <= item["max_iterations"] <= MAX_ITERATIONS:
            errors.append("{}: max_iterations must be from 1 to {}".format(label, MAX_ITERATIONS))
        when = item["when"]
        if not isinstance(when, dict) or set(when) - set(_WHEN_KEYS):
            errors.append("{}: when may only use {}".format(label, ", ".join(_WHEN_KEYS)))
        else:
            for key, values in when.items():
                allowed = _WHEN_KEYS[key]
                if not isinstance(values, list) or not values or not all(isinstance(v, str) for v in values) or (
                        allowed and not set(values) <= set(allowed)):
                    errors.append("{}: when.{} must be a list{}".format(
                        label, key, " of " + ", ".join(allowed) if allowed else " of flags"))
        seen.append(sid)
        out.append(item)
    template["stages"] = out
    if out and all(s["when"] or s["optional"] for s in out):
        errors.append("at least one stage must always apply (no when, not optional)")
    if errors:
        raise ValidationError("Invalid workflow template {}: {}".format(tid, "; ".join(errors)))
    return template


def template_source(template):
    """The template as a plain definition (what users edit and save)."""
    out = {key: template[key] for key in ("id", "name", "version", "summary", "project_types", "rigor")}
    if template.get("base"):
        out["base"] = template["base"]
    if template.get("kickoff"):
        out["kickoff"] = True
    out["stage"] = []
    defaults = {"purpose": "", "needs": [], "produces": [], "evidence": [], "approval": False, "actions": [],
                "forbidden": [], "on_fail": None, "max_iterations": DEFAULT_ITERATIONS, "when": {}, "optional": False,
                "parallel": False, "tasks": None, "coverage": None}
    for stage in template["stages"]:
        out["stage"].append({k: v for k, v in stage.items() if k not in defaults or defaults[k] != v})
    return out


def template_diff(old, new):
    """A unified diff of two template definitions, stage by stage, for people."""
    a = json.dumps(template_source(old), indent=2, ensure_ascii=False, sort_keys=True).splitlines()
    b = json.dumps(template_source(new), indent=2, ensure_ascii=False, sort_keys=True).splitlines()
    label = "{}@{}".format
    return "\n".join(difflib.unified_diff(a, b, label(old["id"], old["version"]), label(new["id"], new["version"]),
                                          lineterm=""))


def recommend(templates, project_type="software", size="medium", risk="medium", kind=None, flags=()):
    """Templates ordered by fit, with the reason for the first one. Pure heuristic, explained to the user."""
    if project_type not in PROJECT_TYPES:
        raise ValidationError("Unknown project type {!r}. Use one of: {}.".format(project_type, ", ".join(PROJECT_TYPES)))
    if kind and kind not in templates:
        raise ValidationError("Unknown workflow template {!r}. Use one of: {}.".format(kind, ", ".join(sorted(templates))))
    flags = set(flags or ())
    wanted = None
    reasons = []
    if kind in templates:
        wanted, reasons = kind, ["the work is a {}".format(kind)]
    elif "course" in flags and "coursework" in templates:
        wanted, reasons = "coursework", ["a course project is checked against every item of its assignment"]
    elif "security" in flags or (risk == "high" and project_type in ("software", "infrastructure", "automation")):
        wanted, reasons = "secure-feature", ["high risk or security-sensitive work needs a threat model and an independent review"]
    elif project_type in ("academic", "research") and "writing" in templates:
        wanted, reasons = "writing", ["academic and research projects are written deliverables"]
    elif size == "small" and risk == "low":
        wanted, reasons = "quick", ["small, low-risk work does not need requirements or design stages"]
    else:
        wanted, reasons = "feature", ["a {} {}-risk change benefits from requirements and review".format(size, risk)]
    ordered = sorted(templates.values(), key=lambda t: (t["id"] != wanted, project_type not in t["project_types"], t["id"]))
    return {"recommended": wanted if wanted in templates else ordered[0]["id"], "because": reasons,
            "options": [{"id": t["id"], "name": t["name"], "summary": t["summary"], "rigor": t["rigor"],
                         "fits": project_type in t["project_types"]} for t in ordered]}


# ---------------------------------------------------------------- runs

def applies(stage, params):
    """Whether a stage's `when` matches the run's parameters (rigor, risk, size, flags)."""
    for key, values in (stage.get("when") or {}).items():
        if key == "flags":
            if not set(values) & set(params.get("flags") or ()):
                return False
        elif params.get(key) not in values:
            return False
    return True


def new_run(rid, template, params, now, task=None, title=None, profile=None, milestone=None):
    """A run of ``template`` with its stages copied; stages whose `when` does not match are skipped."""
    params = {"rigor": params.get("rigor", template["rigor"]), "risk": params.get("risk", "medium"),
              "size": params.get("size", "medium"), "flags": sorted(set(params.get("flags") or ()))}
    stages = []
    for stage in template["stages"]:
        state = "pending" if applies(stage, params) else "skipped"
        entry = {"id": stage["id"], "state": state, "attempts": [], "iterations": 0, "retries": 0,
                 "approval": None, "outputs": [], "evidence": []}
        if state == "skipped":
            entry["skip_reason"] = "does not apply to this run ({})".format(
                ", ".join("{} {}".format(k, "/".join(v)) for k, v in stage["when"].items()))
        stages.append(entry)
    run = {"id": rid, "title": title or template["name"], "template": template["id"],
           "template_version": template["version"], "definition": copy.deepcopy(template["stages"]),
           "params": params, "task": task, "profile": profile, "state": "running", "created": now, "updated": now,
           "stages": stages, "assignments": [], "attempts_total": 0, "log": []}
    if milestone:
        run["milestone"] = milestone
    _activate_next(run, now, None)
    return run


def _stage_def(run, sid):
    for stage in run["definition"]:
        if stage["id"] == sid:
            return stage
    raise ValidationError("Run {} has no stage {!r}.".format(run["id"], sid))


def _stage(run, sid):
    for stage in run["stages"]:
        if stage["id"] == sid:
            return stage
    raise ValidationError("Run {} has no stage {!r}.".format(run["id"], sid))


def current(run):
    """The stage the run is on (active or waiting for approval), or None."""
    for stage in run["stages"]:
        if stage["state"] in ("active", "waiting_approval", "failed"):
            return stage
    return None


def _log(run, now, event, stage=None, note=None, by=None):
    entry = {"at": now, "event": event}
    if stage:
        entry["stage"] = stage
    if note:
        entry["note"] = note
    if by:
        entry["by"] = by
    run["log"].append(entry)
    run["updated"] = now


def _start_attempt(run, stage, now, reason):
    if run["attempts_total"] >= MAX_ATTEMPTS:
        raise ValidationError("Run {} reached {} stage attempts; it stops here so it cannot loop forever. Review it "
                              "with the user and start a new run if needed.".format(run["id"], MAX_ATTEMPTS))
    run["attempts_total"] += 1
    stage["state"] = "active"
    stage["attempts"].append({"n": len(stage["attempts"]) + 1, "started": now, "reason": reason, "ended": None,
                              "outcome": None})


def _close_attempt(stage, now, outcome, note=None):
    if stage["attempts"] and stage["attempts"][-1]["ended"] is None:
        stage["attempts"][-1].update(ended=now, outcome=outcome)
        if note:
            stage["attempts"][-1]["note"] = note


def _activate_next(run, now, after):
    """Start the first pending stage after ``after`` (or from the beginning); complete the run if none is left."""
    ids = [s["id"] for s in run["stages"]]
    start = ids.index(after) + 1 if after else 0
    for stage in run["stages"][start:]:
        if stage["state"] == "pending":
            _start_attempt(run, stage, now, "next stage")
            _log(run, now, "stage_started", stage["id"])
            return stage
    if all(s["state"] in ("passed", "skipped") for s in run["stages"]):
        run["state"] = "completed"
        _log(run, now, "run_completed")
    return None


def gate(run, sid, facts, approvals=DEFAULT_APPROVALS):
    """What a stage still lacks to complete, from recorded facts only.

    facts = {"artifacts": [...], "evidence": [...], "tasks": [...], "prompts": [...]} of the project. Outputs count
    when they are linked to the run (artifact or prompt ``run``) or listed in the stage's outputs; evidence counts
    when it is linked to the run and passed (automated kinds only when Nexo ran the command)."""
    stage, state = _stage_def(run, sid), _stage(run, sid)
    missing, satisfied = [], []
    outputs = set(state["outputs"])
    linked = [a for a in facts.get("artifacts", []) if a.get("status") != "rejected"
              and (a["id"] in outputs or a.get("run") == run["id"])]
    for kind in stage["produces"]:
        if kind == "prompt":
            ok = any(p.get("run") == run["id"] and p.get("approved") for p in facts.get("prompts", []))
            (satisfied if ok else missing).append("an approved prompt linked to the run" if not ok else "approved prompt")
            continue
        found = [a["id"] for a in linked if a["kind"] == kind]
        if found:
            satisfied.append("{}: {}".format(kind, ", ".join(found)))
        else:
            missing.append("an artifact of kind {!r} linked to the run".format(kind))
    for kind in stage["evidence"]:
        verdict, record = latest_verdict([e for e in facts.get("evidence", []) if e.get("run") == run["id"]], kind)
        if verdict == "passed":
            satisfied.append("{} evidence: {}".format(kind, record["id"]))
        elif verdict == "stale":
            missing.append("{} evidence for the current code (it changed after {} passed)".format(kind, record["id"]))
        elif verdict == "failed":
            missing.append("{} evidence that passed after the latest failure ({})".format(kind, record["id"]))
        else:
            missing.append("{} evidence that passed{}".format(
                kind, "" if kind in JUDGEMENT_KINDS else " (run by Nexo: `nexo work evidence run`)"))
    if stage.get("tasks"):
        tasks = [t for t in facts.get("tasks", []) if t.get("run") == run["id"] and t["status"] != "cancelled"
                 and not t.get("archived")]
        if not tasks:
            missing.append("tasks linked to the run")
        elif stage["tasks"] == "implemented":
            late = [t["id"] for t in tasks if t["status"] not in ("in_review", "verification", "done")]
            (missing.append("tasks still before review: " + ", ".join(late)) if late
             else satisfied.append("tasks implemented: {}".format(len(tasks))))
        elif stage["tasks"] == "done":
            late = [t["id"] for t in tasks if t["status"] != "done"]
            (missing.append("tasks not done: " + ", ".join(late)) if late
             else satisfied.append("tasks done: {}".format(len(tasks))))
        else:
            satisfied.append("tasks planned: {}".format(len(tasks)))
    if stage.get("coverage"):
        late = coverage_missing(facts, stage["coverage"], run.get("milestone"))
        missing += late
        if not late:
            satisfied.append("every requirement is " + stage["coverage"])
    needs_approval = stage["approval"] or bool(set(stage["actions"]) & set(approvals))
    return {"stage": sid, "missing": missing, "satisfied": satisfied, "approval": needs_approval,
            "approved": bool(state.get("approval") and state["approval"].get("decision") == "approved")}


def _num(record):
    try:
        return int(str(record["id"]).rsplit("-", 1)[-1])
    except ValueError:
        return 0


def task_evidence(data, task_id):
    """The evidence recorded for a task."""
    return [e for e in data["evidence"] if task_id in (e.get("tasks") or [])]


def latest_verdict(evidence, kind):
    """("passed" | "stale" | "failed" | None, record) of one kind, from its decisive records (skipped and not-run ones do not
    decide). A pass that only an agent reported for an automated kind does not count; one whose code changed afterwards is
    stale.

    Each command that the project agreed (``firm``) decides with its newest record, and all of them have to pass: the
    integration tests do not make up for the unit tests that failed. Any other record decides only while it is the newest."""
    same = [e for e in evidence if e["kind"] == kind]
    # a command that nobody agreed: its pass proves nothing, but it does say that its failure is over
    passes = [_num(e) for e in same if e["status"] == "passed" and e.get("source") == "captured" and e.get("exit_code") == 0]
    over = lambda e: e.get("agreed") is False and any(n > _num(e) for n in passes)  # noqa: E731
    decisive = sorted((e for e in same if evidence_counts(e) or e["status"] == "failed" and not over(e)), key=_num)
    if not decisive:
        return None, None
    newest = {e["command"]: e for e in decisive if e.get("firm")}
    if not decisive[-1].get("firm"):
        newest[None] = decisive[-1]
    word = lambda e: "failed" if e["status"] == "failed" else "stale" if e.get("stale") else "passed"  # noqa: E731
    return min(((word(e), e) for e in newest.values()), key=lambda found: (("failed", "stale", "passed").index(found[0]), -_num(found[1])))


def evidence_counts(e):
    """Whether one evidence record proves a check passed."""
    if e["status"] != "passed":
        return False
    if e["kind"] in JUDGEMENT_KINDS:
        return True
    if e.get("changed_while_running"):  # nobody knows which code the check saw
        return False
    # ``agreed`` is missing in scope checks and in records older than the agreed commands.
    return e.get("source") == "captured" and e.get("exit_code") == 0 and e.get("agreed") is not False and not e.get("superseded")


def needs_met(run, sid, facts):
    stage = _stage_def(run, sid)
    present = {a["kind"] for a in facts.get("artifacts", []) if a.get("status") != "rejected"}
    return [k for k in stage["needs"] if k not in present]


def transition(run, op, facts, now, sid=None, note=None, by="agent", outputs=(), approvals=DEFAULT_APPROVALS):
    """Apply one run operation; returns a result dict. Raises ValidationError for invalid transitions.

    Operations: complete, fail, approve, reject, request_input, resume, pause, cancel, retry, rerun, skip."""
    if op not in RUN_OPS:
        raise ValidationError("Unknown run operation {!r}; one of: {}".format(op, ", ".join(RUN_OPS)))
    if run["state"] not in RUN_OPS[op]:
        raise ValidationError("Run {} is {}: {} is only possible when it is {}.".format(
            run["id"], run["state"], op, " or ".join(RUN_OPS[op])))
    cur = current(run)
    result = {"run": run["id"], "op": op}
    if op in ("complete", "fail", "approve", "reject", "request_input", "skip"):
        if sid is None:
            sid = cur["id"] if cur else None
        if sid is None:
            raise ValidationError("Run {} has no current stage.".format(run["id"]))
        if cur is None or cur["id"] != sid:
            raise ValidationError("Stage {} is not the current stage of run {} (current: {}).".format(
                sid, run["id"], cur["id"] if cur else "none"))
    if op == "complete":
        stage = cur
        stage["outputs"] = sorted(set(stage["outputs"]) | set(outputs or ()))
        missing_needs = needs_met(run, sid, facts)
        check = gate(run, sid, facts, approvals)
        if missing_needs:
            check["missing"] = ["needs an artifact of kind {!r} first".format(k) for k in missing_needs] + check["missing"]
        result["gate"] = check
        if check["missing"]:
            result.update(status="gate_unmet", next="The stage stays active. Produce what is missing, link it to the run, "
                                                    "and complete the stage again.")
            return result
        if check["approval"] and not check["approved"]:
            stage["state"] = "waiting_approval"
            run["state"] = "waiting_approval"
            _log(run, now, "approval_requested", sid, note, by)
            result.update(status="waiting_approval", next="Ask the user to approve stage {} (`run.approve`).".format(sid))
            return result
        return _pass(run, stage, now, note, by, result)
    if op == "approve":
        if by != "user":
            raise ValidationError("Only the user approves a stage: ask them, then send the approval with \"by\": \"user\".")
        cur["approval"] = {"decision": "approved", "by": by, "at": now, "note": note}
        run["state"] = "running"
        _log(run, now, "approved", sid, note, by)
        return _pass(run, cur, now, note, by, result)
    if op == "reject":
        if by != "user":
            raise ValidationError("Only the user rejects a stage approval.")
        cur["approval"] = {"decision": "rejected", "by": by, "at": now, "note": note}
        run["state"] = "running"
        _log(run, now, "approval_rejected", sid, note, by)
        return _fail(run, cur, now, note or "the user rejected the stage", by, result)
    if op == "fail":
        if not note:
            raise ValidationError("Say why the stage failed (\"note\").")
        run["state"] = "running"
        return _fail(run, cur, now, note, by, result)
    if op == "request_input":
        if not note:
            raise ValidationError("Say what input is needed (\"note\").")
        run["state"] = "waiting_input"
        _log(run, now, "input_requested", sid, note, by)
        return dict(result, status="waiting_input")
    if op == "skip":
        stage_def = _stage_def(run, sid)
        if not stage_def["optional"]:
            raise ValidationError("Stage {} is not optional; it cannot be skipped.".format(sid))
        if not note:
            raise ValidationError("Say why the stage is skipped (\"note\").")
        _close_attempt(cur, now, "skipped", note)
        cur["state"], cur["skip_reason"] = "skipped", note
        _log(run, now, "stage_skipped", sid, note, by)
        _activate_next(run, now, sid)
        return dict(result, status=run["state"])
    if op == "pause":
        run["paused_from"] = run["state"]
        run["state"] = "paused"
        _log(run, now, "paused", None, note, by)
        return dict(result, status="paused")
    if op == "resume":
        if run["state"] == "paused":
            run["state"] = run.pop("paused_from", "running")
        else:
            run["state"] = "running"
            if cur and cur["state"] == "failed":
                run["state"] = "failed"
        _log(run, now, "resumed", None, note, by)
        return dict(result, status=run["state"])
    if op == "cancel":
        if not note:
            raise ValidationError("Say why the run is cancelled (\"note\").")
        if cur:
            _close_attempt(cur, now, "cancelled", note)
        run["state"] = "cancelled"
        _log(run, now, "cancelled", None, note, by)
        return dict(result, status="cancelled")
    if op == "retry":
        if cur is None:
            raise ValidationError("Run {} has no stage to retry.".format(run["id"]))
        if cur["retries"] >= DEFAULT_RETRIES and by != "user":
            raise ValidationError("Stage {} was retried {} times; the user decides whether to try again (\"by\": "
                                  "\"user\").".format(cur["id"], cur["retries"]))
        cur["retries"] += 1
        if run["state"] == "waiting_input" and by == "user":
            cur["iterations"] = 0
        _close_attempt(cur, now, "superseded", note)
        _start_attempt(run, cur, now, "retry: " + (note or "retry"))
        run["state"] = "running"
        _log(run, now, "retried", cur["id"], note, by)
        return dict(result, status="running", stage=cur["id"])
    # rerun: reopen a stage and everything after it; earlier results and all attempt history are kept
    if sid is None:
        raise ValidationError("Name the stage to run again.")
    target = _stage(run, sid)
    if target["state"] == "skipped" and not applies(_stage_def(run, sid), run["params"]):
        raise ValidationError("Stage {} does not apply to this run.".format(sid))
    if not note:
        raise ValidationError("Say why the stage runs again (\"note\").")
    ids = [s["id"] for s in run["stages"]]
    if cur is not None and ids.index(sid) > ids.index(cur["id"]):
        raise ValidationError("Stage {} comes after the current stage {}: complete {} first.".format(
            sid, cur["id"], cur["id"]))
    reopened = _reopen_from(run, sid, now, note)
    _start_attempt(run, target, now, "rerun: " + note)
    run["state"] = "running"
    _log(run, now, "rerun", sid, note, by)
    return dict(result, status="running", stage=sid, reopened=reopened)


def _reopen_from(run, sid, now, note):
    """Set ``sid`` and every later stage back to pending (attempt history is kept); returns the reopened ids."""
    ids = [s["id"] for s in run["stages"]]
    reopened = []
    for stage in run["stages"][ids.index(sid):]:
        if stage["state"] == "skipped" and not applies(_stage_def(run, stage["id"]), run["params"]):
            continue
        if stage["state"] in ("active", "waiting_approval", "failed"):
            _close_attempt(stage, now, "superseded", note)
        if stage["state"] != "pending":
            reopened.append(stage["id"])
        stage["state"], stage["approval"] = "pending", None
        stage.pop("skip_reason", None)
    return reopened


def _pass(run, stage, now, note, by, result):
    _close_attempt(stage, now, "passed", note)
    stage["state"] = "passed"
    if run["state"] != "paused":
        run["state"] = "running"
    _log(run, now, "stage_passed", stage["id"], note, by)
    nxt = _activate_next(run, now, stage["id"])
    return dict(result, status=run["state"], passed=stage["id"], next_stage=nxt["id"] if nxt else None)


def _fail(run, stage, now, note, by, result):
    _close_attempt(stage, now, "failed", note)
    stage_def = _stage_def(run, stage["id"])
    target = stage_def.get("on_fail")
    _log(run, now, "stage_failed", stage["id"], note, by)
    if target and target != stage["id"]:
        if stage["iterations"] >= stage_def["max_iterations"]:
            stage["state"] = "failed"
            run["state"] = "waiting_input"
            _log(run, now, "loop_limit", stage["id"], "returned to {} {} times".format(target, stage["iterations"]))
            return dict(result, status="waiting_input", loop_limit=True,
                        next="Stage {} sent work back to {} {} times (its limit). Decide with the user: retry once "
                             "more, change the plan, or cancel the run.".format(stage["id"], target, stage["iterations"]))
        stage["iterations"] += 1
        reopened = _reopen_from(run, target, now, "returned from {}: {}".format(stage["id"], note))
        _start_attempt(run, _stage(run, target), now, "returned from {}: {}".format(stage["id"], note))
        run["state"] = "running"
        _log(run, now, "returned", target, "from {} (iteration {} of {})".format(
            stage["id"], stage["iterations"], stage_def["max_iterations"]))
        return dict(result, status="running", returned_to=target, iteration=stage["iterations"],
                    max_iterations=stage_def["max_iterations"], reopened=reopened)
    stage["state"] = "failed"
    run["state"] = "failed"
    return dict(result, status="failed", next="Fix the cause and retry the stage (`run.retry`), or cancel the run.")


def summary(run):
    """A compact view of a run for lists and the page."""
    cur = current(run)
    done = sum(1 for s in run["stages"] if s["state"] in ("passed", "skipped"))
    return {"id": run["id"], "title": run["title"], "template": run["template"], "version": run["template_version"],
            "state": run["state"], "task": run.get("task"), "stage": cur["id"] if cur else None,
            "progress": [done, len(run["stages"])], "updated": run["updated"],
            "stages": [{"id": s["id"], "name": _stage_def(run, s["id"])["name"], "state": s["state"],
                        "attempts": len(s["attempts"]), "iterations": s["iterations"]} for s in run["stages"]]}
