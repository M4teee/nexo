"""Work lanes: how a plan is split into branches and agents (`nexo work lanes`).

Pure logic: the project's data and a routing function come in, a layout comes out. Nothing is started.

A lane is one agent with one context, in its own worktree when it writes. Lanes follow the *work*, not the phases:
- the **lead** lane is the user's chat with the primary model. Kickoff, planning, prompts, design, security,
  integration and acceptance stay there, because they share one context and (planning and prompts) produce no code;
- each **feature** big enough to delegate gets a lane that writes its code *and its tests*;
- a **checks** lane, a child of its feature, tests it from the acceptance criteria without having written it. It costs a
  second context, so it exists only for high risk or rigorous work;
- one **docs** lane at the end, when there is enough documentation to delegate.

Whether a lane leaves the lead is not decided here but by the user's orchestration policy (``route``).
"""

import fnmatch
import re
import unicodedata

LEAD = "lead"
# Default role of a task that names none.
KIND_ROLE = {"feature": "developer", "bug": "developer", "chore": "developer", "docs": "writer",
             "test": "test-engineer", "research": "researcher", "spike": "researcher", "design": "architect",
             "other": "developer"}
# A stage the lead always keeps, whatever the policy says.
LEAD_CATEGORIES = ("architecture", "security", "integration", "verification")
TODO = ("backlog", "ready", "in_progress", "blocked")


def overlap(a, b):
    """Whether two lists of owned path globs may touch the same file."""
    for pa in a:
        for pb in b:
            if fnmatch.fnmatch(pa, pb) or fnmatch.fnmatch(pb, pa) or pa.rstrip("*/") == pb.rstrip("*/") or \
                    pa.startswith(pb.rstrip("*")) or pb.startswith(pa.rstrip("*")):
                return True
    return False


def slug(text, limit=28):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:limit].strip("-") or "work"


def size_of(tasks, default="medium"):
    hours = [t["estimate"] for t in tasks if t.get("estimate") is not None]
    if not hours:
        return default
    total = sum(hours)
    return "small" if total <= 2 else ("medium" if total <= 8 else "large")


def _num(ident):
    digits = re.sub(r"\D", "", ident)
    return int(digits) if digits else 0


def _root(task, by_id):
    seen = set()
    while task.get("parent") in by_id and task["id"] not in seen:
        seen.add(task["id"])
        task = by_id[task["parent"]]
    return task


def _ancestors(tid, by_id):
    """Every task ``tid`` waits for, directly or through others."""
    found, stack = set(), list(by_id[tid].get("depends_on") or [])
    while stack:
        dep = stack.pop()
        if dep in by_id and dep not in found:
            found.add(dep)
            stack += by_id[dep].get("depends_on") or []
    return found


def _group(tasks, by_id, roles):
    """Split the tasks to do into the lead's own, documentation, and features keyed by their root task."""
    lead, docs, features = [], [], {}
    for task in tasks:
        if any(t.get("parent") == task["id"] for t in tasks):
            continue  # a parent is the sum of its subtasks
        role = roles.get(task.get("role") or KIND_ROLE[task["kind"]])
        if role is None or not role["writes"] or role["category"] in LEAD_CATEGORIES:
            lead.append(task)
        elif role["category"] == "docs":
            docs.append(task)
        else:
            features.setdefault(_root(task, by_id)["id"], []).append(task)
    # A loose test task belongs to the feature it tests: whoever writes a feature writes its tests.
    for key in [k for k, group in features.items() if len(group) == 1 and group[0]["kind"] == "test"]:
        homes = {k for k, group in features.items() if k != key
                 and {t["id"] for t in group} & set(by_id[key].get("depends_on") or [])}
        if len(homes) == 1:
            features[homes.pop()] += features.pop(key)
    return lead, docs, features


def _merge_cycles(features, by_id):
    """Two features that wait for each other cannot be separate lanes: join them."""
    notes = []
    while True:
        waits = {k: {o for o in features if o != k and any(
            _ancestors(t["id"], by_id) & {x["id"] for x in features[o]} for t in group)}
            for k, group in features.items()}
        for _ in features:  # a longer cycle (A, B, C, A) shows up once waiting is transitive
            waits = {k: v | {o for w in v for o in waits[w]} for k, v in waits.items()}
        pair = next(((a, b) for a in waits for b in sorted(waits[a]) if a != b and a in waits[b]), None)
        if pair is None:
            return waits, notes
        keep, gone = sorted(pair, key=_num)
        features[keep] += features.pop(gone)
        notes.append("{} and {} depend on each other, so one lane does both.".format(keep, gone))


def layout(data, roles, route, risk="medium", rigor=None, size="medium", run=None):
    """The lanes of a project (or of one run's tasks). ``route(category, risk, size)`` is the orchestration policy."""
    project = data["project"]
    rigor = rigor or project.get("rigor", "standard")
    by_id = {t["id"]: t for t in data["tasks"]}
    tasks = [t for t in data["tasks"] if t["status"] in TODO and not t.get("archived")
             and (run is None or t.get("run") == run)]
    lead_tasks, docs, features = _group(tasks, by_id, roles)
    waits, notes = _merge_cycles(features, by_id)
    kept = [{"task": t["id"], "why": "analysis, design or acceptance stays with the lead"} for t in lead_tasks]
    lanes, max_parallel = [], None

    def add(kind, key, group, category, role, after, title):
        nonlocal max_parallel
        group = sorted(group, key=lambda t: _num(t["id"]))
        amount = size_of(group, size)
        decision = route(category, risk, amount)
        max_parallel = (decision.get("limits") or {}).get("max_parallel") or max_parallel
        if decision["decision"] != "delegate":
            kept.extend({"task": t["id"], "why": decision.get("reason") or decision["decision"],
                         **({"ask": True} if decision["decision"] == "ask" else {})} for t in group)
            return None
        ident = key.lower() if kind == "feature" else kind if kind == "docs" else key.lower() + "-checks"
        paths = sorted({p for t in group for p in t.get("paths") or []})
        lane = {"id": ident, "kind": kind, "title": title, "tasks": [t["id"] for t in group], "role": role,
                "category": category, "size": amount, "paths": paths, "after": after, "parent": LEAD,
                "name": "{}-{}".format(slug(project["id"], 20), ident if kind != "feature" else
                                        "{}-{}".format(ident, slug(title))),
                "decision": {k: decision.get(k) for k in ("decision", "reason", "worker", "automation", "runtime_args",
                                                           "verification", "notes", "profile")}, "warnings": []}
        lanes.append(lane)
        return lane

    order = []
    while len(order) < len(features):
        order += sorted((k for k in features if k not in order and waits[k] <= set(order)), key=_num)
    for key in order:
        group = features[key]
        bugs = all(t["kind"] == "bug" for t in group)
        names = {t.get("role") for t in group if t.get("role")}
        lane = add("feature", key, group, "fix" if bugs else "implement",
                   names.pop() if len(names) == 1 else "developer", [], by_id[key]["title"])
        if lane is None:
            continue
        lane["waits_for"] = sorted({d for t in group for d in _ancestors(t["id"], by_id)
                                    if by_id[d]["status"] not in ("done", "cancelled")
                                    and d not in lane["tasks"]}, key=_num)
        for other in lanes[:-1]:
            if set(other["tasks"]) & set(lane["waits_for"]):
                lane["after"].append(other["id"])
            elif not lane["paths"] or not other["paths"] or overlap(lane["paths"], other["paths"]):
                lane["after"].append(other["id"])
                lane["warnings"].append("Runs after {}: their owned paths overlap or are not declared.".format(other["id"]))
        if not lane["paths"]:
            lane["warnings"].append("No owned paths: declare them on its tasks before starting a worker.")
    for lane in [x for x in lanes if x["kind"] == "feature"]:
        if risk == "high" or rigor == "rigorous":
            decision = route("test", risk, "medium" if lane["size"] == "small" else lane["size"])
            if decision["decision"] == "delegate":
                lanes.append({"id": lane["id"] + "-checks", "kind": "checks", "title": "Check " + lane["title"],
                              "tasks": lane["tasks"], "role": "test-engineer", "category": "test", "size": lane["size"],
                              "paths": [], "after": [lane["id"]], "parent": lane["id"], "waits_for": [],
                              "name": lane["name"] + "-checks", "warnings": [],
                              "decision": {k: decision.get(k) for k in (
                                  "decision", "reason", "worker", "automation", "runtime_args", "verification", "notes",
                                  "profile")}})
    if docs:
        before = [x["id"] for x in lanes]
        lane = add("docs", "docs", docs, "docs", "writer", before, "Documentation")
        if lane:
            lane["waits_for"] = sorted({d for t in docs for d in _ancestors(t["id"], by_id)
                                        if by_id[d]["status"] not in ("done", "cancelled")} - set(lane["tasks"]), key=_num)
    commits = project.get("worker_commits") is True
    for lane in lanes:
        lane["start"] = _start(lane, commits)
    review = route("review", risk, size)
    extra = bool((review.get("verification") or {}).get("independent_review")) or risk == "high" or rigor == "rigorous"
    if not max_parallel:
        max_parallel = (review.get("limits") or {}).get("max_parallel") or 1
    if project.get("worker_commits") is None and lanes:
        notes.append("Ask the user whether workers may commit in their own branch, and record it (project.update "
                     "worker_commits).")
    if len(lanes) > 1:
        notes.append("Every lane starts from zero and pays for its own context: start one only when its brief is complete.")
    return {"lead": {"stages": "kickoff, plan, prompts, design, security, integration and acceptance", "tasks": kept,
                     "why": "They share one context and produce decisions, not code: no branch of their own."},
            "lanes": lanes, "rounds": _rounds(lanes, max_parallel), "max_parallel": max_parallel,
            "review": {"when": "after integration, before acceptance", "independent": extra, "branch": None,
                       "decision": review["decision"] if extra else "primary", "worker": review.get("worker") if extra else None,
                       "runtime_args": review.get("runtime_args") if extra else None,
                       "why": "A review reads the integrated result and edits nothing."},
            "integration": [x["id"] for r in _rounds(lanes, max_parallel) for x in lanes if x["id"] in r],
            "worker_commits": project.get("worker_commits"), "risk": risk, "rigor": rigor, "notes": notes}


def _start(lane, commits):
    """How the runtime starts the lane; ``None`` args mean the user or the agent's own subagents start it."""
    decision = lane["decision"]
    if decision["automation"] != "orca":
        return {"runtime": decision["automation"], "command": None}
    args = list(decision["runtime_args"] or [])
    out = {"runtime": "orca"}
    if "new-child" in args:
        args += ["--name", lane["name"]]
        if lane["kind"] == "checks":
            if commits:
                args += ["--base-branch", "<branch of {}>".format(lane["parent"])]
            out["nest"] = ["orca", "worktree", "set", "--worktree", "name:" + lane["name"], "--parent-worktree",
                           "<worktree of {}>".format(lane["parent"])]
    out["command"] = ["orca", "orchestration", "worker-start", "--environment", "local", "--spec-file",
                      "<brief of {}>".format(lane["id"])] + args
    return out


def _rounds(lanes, max_parallel):
    """Which lanes start together: a lane waits for the ones in ``after``, and the policy limits how many run at once."""
    done, rounds, left = set(), [], list(lanes)
    while left:
        now = [x for x in left if set(x["after"]) <= done][:max(1, max_parallel or 1)]
        if not now:
            break
        rounds.append([x["id"] for x in now])
        done |= {x["id"] for x in now}
        left = [x for x in left if x["id"] not in done]
    return rounds


def find(plan, ident):
    return next((lane for lane in plan["lanes"] if lane["id"] == ident.lower()), None)
