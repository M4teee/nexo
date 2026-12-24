"""Read-only answers about a project: board, plan, lanes, impact, trace, prompts, and their text form."""

import difflib
from datetime import date
from pathlib import Path

from . import kickoff as ko
from . import lanes as lanes_
from . import prompts
from . import workflows as wf
from .errors import ConflictError, ValidationError
from .records import generated_note
from .work_library import all_roles, all_templates, resolve_template
from .work_model import (
    ARTIFACT_KINDS, OPEN_STATES, PRIORITIES, TASK_PHASE, TASK_STATES, TASK_TRANSITIONS, Workspace, accepted,
    RUNS, by_ident, criteria_of, current, dependency_status, empty_library, find_item, integrity, verification)
from .work_plan import kickoff_state, milestone_progress
from .work_runs import version_of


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
        waits = pending_approvals(data, one.runs) or overdue(data) or counts.get("in_review") or counts.get("verification") \
            or ko.checklist(data, {"repository": "ok"})["missing"]
        active_runs = [r["id"] for r in one.runs["runs"] if r["state"] not in wf.TERMINAL_RUN]
        p = data["project"]
        projects.append({"id": pid, "name": p["name"], "type": p.get("type"), "stage": p.get("stage"),
                         "status": p.get("status"), "waits": bool(waits) and p.get("status", "active") == "active", "priority": p.get("priority"), "target": p.get("target"),
                         "tasks": counts, **by_delivery(data), "open": sum(counts.get(s, 0) for s in OPEN_STATES),
                         "active_runs": active_runs, "notebook": p.get("notebook"), "next_due": next_due(data, 3), "updated": p.get("updated")})
    return {"ok": True, "set_up": True, "vault": str(ws.root), "folder": ws.folder, "projects": projects,
            "templates": len(ws.load().library["templates"]), "roles": len(ws.library["roles"])}


def by_delivery(data):
    """The states of the tasks of each delivery, in the order of the building of the page: what is closed first, then by date."""
    known = {m["id"] for m in data["milestones"]}
    states = lambda belongs: [t["status"] for t in data["tasks"]  # noqa: E731
                              if not t.get("archived") and t["status"] != "cancelled" and belongs(t.get("milestone"))]
    order = sorted(data["milestones"], key=lambda m: (m.get("status") != "closed", m.get("target") or "9999"))
    return {"deliveries": [{"id": m["id"], "title": m["title"], "closed": m.get("status") == "closed",
                            "tasks": states(lambda own, i=m["id"]: own == i)} for m in order],
            "loose": states(lambda own: own not in known)}


def next_due(data, limit=5):
    """What has a date and is not finished, soonest first: tasks, milestones and the project itself."""
    out = [(t["due"], t["id"], t["title"]) for t in data["tasks"]
           if t.get("due") and t["status"] in OPEN_STATES and not t.get("archived")]
    out += [(m["target"], m["id"], m["title"]) for m in data["milestones"] if m.get("target") and m.get("status") != "closed"]
    if data["project"].get("target"):
        out.append((data["project"]["target"], data["project"]["id"], "(project target)"))
    return [{"due": due, "id": ident, "title": title} for due, ident, title in sorted(out)[:limit]]


def overdue(data, today=None):
    """What is past its date and not finished: tasks, milestones and, while it is active, the project itself."""
    today = (today or date.today()).isoformat()
    late = [t["id"] for t in data["tasks"] if t["status"] in OPEN_STATES and not t.get("archived") and t.get("due") and t["due"] < today]
    late += [m["id"] for m in data["milestones"] if m.get("status") != "closed" and m.get("target") and m["target"] < today]
    p = data["project"]
    return late + ([p["id"]] if p.get("status", "active") == "active" and p.get("target") and p["target"] < today else [])


def pending_approvals(data, runs):
    """What only the user can approve: stages of a run, documents and prompts."""
    out = [{"run": r["id"], "stage": wf.current(r)["id"]} for r in runs["runs"] if r["state"] == "waiting_approval" and wf.current(r)]
    out += [{"artifact": a["id"], "kind": a["kind"]} for a in data["artifacts"] if a["status"] == "proposed"]
    return out + [{"prompt": p["id"], "version": p["versions"][-1]["n"]} for p in data["prompts"]
                  if p["versions"] and p["versions"][-1]["state"] in ("generated", "edited")]


def _problems(ws):
    """What is wrong in the files of a project that can still be read: nobody should take it for an empty project."""
    lost = ["{} is missing: restore it from a backup before you change the project.".format(ws.rel(name)) for name in ws.lost]
    return lost + integrity(ws.project, None if RUNS in ws.lost else ws.runs)


def opened(project, vault=None):
    """A project's workspace, read once, with ``now``: its data with the evidence of older code marked as stale."""
    ws = Workspace(vault).load(project)
    ws.now = current(ws.project)
    return ws


def _task_row(data, task, by_id):
    ver = verification(data, task)
    blockers = dependency_status(by_id, task)
    row = {k: task.get(k) for k in ("id", "title", "status", "priority", "kind", "role", "assignee", "labels",
                                    "milestone", "parent", "depends_on", "due", "estimate", "actual", "run",
                                    "updated", "paths", "requirements")}
    row.update(phase=TASK_PHASE[task["status"]], verification=ver["state"], checked_by=ver.get("by"), waiting_for=blockers,
               criteria=[sum(1 for c in criteria_of(task) if c.get("met")), len(criteria_of(task))],
               archived=bool(task.get("archived")),
               ready=task["status"] in ("backlog", "ready") and not blockers)
    return row


PRIORITY_ORDER = {p: n for n, p in enumerate(PRIORITIES)}
SORTS = ("priority", "due", "updated", "status", "id", "title")
GROUPS = ("status", "priority", "milestone", "role", "assignee", "phase", "verification", "label")


def tasks(project, vault=None, status=None, priority=None, role=None, assignee=None, milestone=None, label=None,
          verification_state=None, run=None, search=None, due_before=None, ready=False, include_archived=False,
          sort="priority", group=None, limit=None, offset=0, loaded=None):
    """Filtered, sorted and optionally grouped task rows. ``loaded`` is a workspace already read (see ``opened``)."""
    ws = loaded or opened(project, vault)
    data = ws.now
    by_id = by_ident(data["tasks"])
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
    keys = {"priority": lambda r: (PRIORITY_ORDER[r["priority"]], r["due"] or "9999", id_number(r["id"])),
            "due": lambda r: (r["due"] or "9999", PRIORITY_ORDER[r["priority"]]),
            "updated": lambda r: r["updated"] or "", "status": lambda r: (TASK_STATES.index(r["status"]), id_number(r["id"])),
            "id": lambda r: id_number(r["id"]), "title": lambda r: r["title"].casefold()}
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


def id_number(ident):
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
        waves.append(sorted(wave, key=id_number))
    return waves


def plan(project, vault=None, run=None):
    """What can start now, what is blocked and by what, and which tasks can run in parallel safely."""
    ws = Workspace(vault).load(project)
    data = ws.project
    by_id = by_ident(data["tasks"])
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
    return {"ok": True, "project": project, "ready": sorted(ready, key=id_number), "blocked": blocked, "waves": waves,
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
        find_item(ws.project["milestones"], milestone, "milestone")
    return dict(ko.coverage(ws.project, milestone), ok=True, project=project, milestone=milestone)


def lane_layout(ws, run, probe, route):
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
    found = find_item(ws.runs["runs"], run, "run") if run else None
    return dict(lane_layout(ws, found, probe, route), ok=True, project=project, run=run,
                honesty="Nothing was started: `start.command` is what the agent runs once the lane's brief is written.")


def _critical_path(pool, by_id):
    ids = {t["id"] for t in pool}
    length, before, stack = {}, {}, sorted(ids, reverse=True)
    while stack:  # the project has no dependency cycles: integrity() rejects them
        tid = stack[-1]
        deps = [d for d in by_id[tid].get("depends_on") or [] if d in ids]
        waiting = [d for d in deps if d not in length]
        if waiting:
            stack += waiting
            continue
        stack.pop()
        before[tid] = max(deps, key=length.get, default=None)
        length[tid] = 1 + length.get(before[tid], 0)
    path, tid = [], max(sorted(length), key=length.get, default=None)
    while tid is not None:
        path.append(tid)
        tid = before[tid]
    return path[::-1]


def impact(project, target, vault=None):
    """What a change to a task or an artifact could affect."""
    ws = Workspace(vault).load(project)
    data = ws.project
    by_id = by_ident(data["tasks"])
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
        art = find_item(data["artifacts"], target, "task or artifact")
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
    result["downstream"] = sorted(downstream, key=id_number)
    result["reverify"] = sorted((t for t in set(seeds) | downstream if by_id[t]["status"] == "done"), key=id_number)
    return result


def trace(project, target, vault=None):
    """Why a task exists and what proves it: requirements, decisions, prompts, sessions, evidence, files."""
    ws = Workspace(vault).load(project)
    data = current(ws.project)
    task = find_item(data["tasks"], target, "task")
    arts = by_ident(data["artifacts"])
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
    unmet = [c for c in criteria_of(task) if not c.get("met")]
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
                         for e in wf.task_evidence(data, task["id"])],
            "unverified": {"criteria": [c["id"] + " " + c["text"] for c in unmet],
                           "verification": not accepted(data, ver["state"])}}


def show(project, vault=None, today=None, loaded=None):
    """Project overview: metadata, progress, milestones, active runs, blockers, verification gaps, risks."""
    ws = loaded or opened(project, vault)
    data = ws.now
    by_id = by_ident(data["tasks"])
    live = [t for t in data["tasks"] if not t.get("archived")]
    counts = {s: 0 for s in TASK_STATES}
    for t in live:
        counts[t["status"]] += 1
    states = {t["id"]: verification(data, t) for t in live}
    unverified = [t["id"] for t in live if t["status"] in ("in_review", "verification")
                  and not accepted(data, states[t["id"]]["state"])]
    claims = [t["id"] for t in live if states[t["id"]].get("unverified_claims")]
    count = lambda state: sum(1 for t in live if states[t["id"]]["state"] == state)  # noqa: E731
    risks = [a for a in data["artifacts"] if a["kind"] == "risk" and a["status"] not in ("superseded", "rejected")]
    runs = [wf.summary(r) for r in ws.runs["runs"]]
    total = len([t for t in live if t["status"] != "cancelled"])
    return {"ok": True, "project": data["project"], "revision": ws.revision(), "problems": _problems(ws),
            "progress": {"tasks": total, "done": counts["done"], "verified": count("passed"),
                         "reviewed": count("reviewed"), "waived": count("waived"), "by_status": counts},
            "milestones": [dict(m, progress=milestone_progress(data, m)) for m in data["milestones"]],
            "kickoff": kickoff_state(ws.root, data), "coverage": ko.coverage(data),
            "ready": [t["id"] for t in live if t["status"] in ("backlog", "ready") and not dependency_status(by_id, t)],
            "blocked": [t["id"] for t in live if t["status"] == "blocked"],
            "waiting": [t["id"] for t in live if t["status"] in ("backlog", "ready") and dependency_status(by_id, t)],
            "overdue": overdue(data, today), "next_due": next_due(data), "awaiting_verification": unverified, "unverified_claims": claims,
            "risks": [{"id": a["id"], "title": a["title"], "status": a["status"], "meta": a.get("meta")} for a in risks],
            "runs": runs, "approvals": pending_approvals(data, ws.runs),
            "artifacts": {k: sum(1 for a in data["artifacts"] if a["kind"] == k) for k in ARTIFACT_KINDS
                          if any(a["kind"] == k for a in data["artifacts"])},
            "recent": ws.activity["events"][-15:][::-1]}


def get(project, ident, vault=None):
    """One task, milestone, artifact, evidence record, prompt, session or run, in full. A task or a milestone also answers
    to its title, which is how the user names it."""
    ws = Workspace(vault).load(project)
    data = current(ws.project)
    named = [x["id"] for key in ("tasks", "milestones") for x in data[key]
             if not x.get("archived") and x["title"].casefold() == str(ident).strip().casefold()]
    if len(named) == 1:
        ident = named[0]
    elif named:
        raise ValidationError("{!r} is the title of {}: use the id.".format(ident, ", ".join(named)))
    for key in ("tasks", "milestones", "artifacts", "evidence", "prompts", "sessions"):
        for item in data[key]:
            if item["id"] == ident:
                out = {"ok": True, "type": key[:-1], "item": item}
                if key == "tasks":
                    out["verification"] = verification(data, item)
                    out["waiting_for"] = dependency_status(by_ident(data["tasks"]), item)
                    out["transitions"] = list(TASK_TRANSITIONS[item["status"]])
                if key == "milestones":
                    out["progress"] = milestone_progress(data, item)
                    by_id = by_ident(data["tasks"])
                    out["tasks"] = [_task_row(data, by_id[tid], by_id) for tid in out["progress"]["task_ids"]]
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
    prompt = find_item(ws.project["prompts"], prompt_id, "prompt")
    v = version_of(prompt, version)
    return {"ok": True, "project": project, "prompt": prompt_id, "version": v["n"], "state": v["state"],
            "text": v["text"], "context": v.get("context", []), "gaps": v.get("gaps", []),
            "assumptions": v.get("assumptions", [])}


def prompt_diff(project, prompt_id, a, b=None, vault=None):
    ws = Workspace(vault).load(project)
    prompt = find_item(ws.project["prompts"], prompt_id, "prompt")
    va, vb = version_of(prompt, a), version_of(prompt, b)
    diff = "\n".join(difflib.unified_diff(va["text"].splitlines(), vb["text"].splitlines(),
                                          "{}@{}".format(prompt_id, va["n"]), "{}@{}".format(prompt_id, vb["n"]),
                                          lineterm=""))
    return {"ok": True, "prompt": prompt_id, "from": va["n"], "to": vb["n"], "diff": diff,
            "changed": va["text"] != vb["text"]}


def prompt_check(project, prompt_id, version=None, vault=None):
    """Is the prompt's context still current? Compares what it was built from with the project now."""
    ws = Workspace(vault).load(project)
    prompt = find_item(ws.project["prompts"], prompt_id, "prompt")
    v = version_of(prompt, version)
    stale = prompts.stale_context(v.get("context") or [], ws.project, ws.runs)
    return {"ok": True, "prompt": prompt_id, "version": v["n"], "state": v["state"], "fresh": not stale,
            "stale": stale, "next": "Generate a new version to include the changes." if stale else None}


def handoff(project, session_id, vault=None):
    """The text an implementation agent receives: the approved prompt plus how to report back to Nexo."""
    ws = Workspace(vault).load(project)
    sess = find_item(ws.project["sessions"], session_id, "session")
    if sess["kind"] != "implementation":
        raise ValidationError("Session {} is an {} session; handoffs are for implementation sessions.".format(
            session_id, sess["kind"]))
    prompt = find_item(ws.project["prompts"], sess["prompt"], "prompt")
    v = version_of(prompt, sess["version"])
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
    if p.get("notebook"):
        lines += ["Goals, roadmap, decisions and research: [[{}/README|private notebook]].".format(p["notebook"]), ""]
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
        for t in sorted(group, key=lambda t: (PRIORITY_ORDER[t["priority"]], id_number(t["id"])))[:60]:
            ver = verification(data, t)["state"]
            lines.append("- {} {}{}{}".format(t["id"], t["title"], " — {}".format(t["priority"]) if t["priority"] in
                                              ("urgent", "high") else "",
                                              {"passed": " · verified", "reviewed": " · reviewed by an agent",
                                               "waived": " · accepted by the user"}.get(ver, "")))
        lines.append("")
    if data["milestones"]:
        lines += ["## Deliveries", ""]
        for m in data["milestones"]:
            prog = milestone_progress(data, m)
            lines.append("- {} {} — {} ({}/{} tasks{}){}".format(
                m["id"], m["title"], prog["state"].replace("_", " "), prog["done"], prog["tasks"],
                ": " + ", ".join(prog["task_ids"]) if prog["tasks"] else "", " · target " + m["target"] if m.get("target") else ""))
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
    return generated_note(body)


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
        lines += ["    {}  {} {}".format(d["due"], d["id"], d["title"]) for d in p["next_due"]]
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
    if result["next_due"]:
        lines.append("Next dates: " + "; ".join("{} {} {}".format(d["due"], d["id"], d["title"]) for d in result["next_due"]))
    for r in result["runs"]:
        if r["state"] not in wf.TERMINAL_RUN:
            lines.append("Run {} {} — {} at {}".format(r["id"], r["title"], r["state"], r["stage"]))
    if result["approvals"]:
        lines.append("Waiting for your approval: " + ", ".join(
            " ".join("{}".format(v) for v in a.values()) for a in result["approvals"]))
    return "\n".join(lines) + "\n"
