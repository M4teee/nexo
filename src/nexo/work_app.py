"""Local web app for the project workspace (`nexo work open`, and `nexo work api` for Obsidian).

The page in ``data/work-app/`` is served by the shared local server (``localapp.py``). Every request runs the same
functions as the command line, so the page holds no rules: task transitions, gates, approvals and evidence are decided
by ``work`` and ``workflows``, and every change is previewed or written through the same validated, journaled path.
It needs neither Obsidian nor Nexo City.

Requests
  GET  /api/state      workspace status (projects), templates and roles
  POST /api/project    {"op": {"project"}}: overview, every task row, milestones, artifacts, prompts, sessions, runs
  POST /api/get        {"op": {"project", "id"}}: one item in full (a run includes its current gate)
  POST /api/change     {"op": change or [changes], "project", "yes", "expected"}: ``work.change`` / ``change_batch``
  POST /api/plan       {"op": {"project", "run"?}}: ready, blocked, parallel waves, critical path
  POST /api/lanes      {"op": {"project", "run"?}}: branches and agents the open work splits into
  POST /api/trace      {"op": {"project", "id", "impact"?}}: traceability of a task, or impact of a change
  POST /api/prompt     {"op": {"project", "id", "version"?, "diff"?, "check"?}}: text, diff or freshness
  POST /api/activity   {"op": {"project", "limit"?}}: history, newest first
  POST /api/templates  {"op": {"id"?, "version"?}}: list, or one template with its definition
  POST /api/context    {"op": {"project"}}: the project's context pack (Markdown)
"""

from . import localapp
from . import work, work_model, work_views
from .errors import ValidationError

MAX_BODY = localapp.MAX_BODY


def _op(body):
    if not isinstance(body, dict) or not isinstance(body.get("op"), (dict, list)):
        raise ValidationError("Expected {\"op\": {...}}.")
    return body["op"]


def _project(op, body=None):
    project = (op.get("project") if isinstance(op, dict) else None) or (body or {}).get("project")
    if not isinstance(project, str):
        raise ValidationError("Name the project (\"project\").")
    return project


def state(vault):
    result = work_views.status(vault)
    if result.get("set_up"):
        result["templates"] = work_views.templates(vault)["templates"]
        result["roles"] = [{k: r[k] for k in ("id", "name", "summary", "category", "writes", "builtin")}
                           for r in work_views.roles(vault)["roles"]]
    result["task_states"] = list(work_model.TASK_STATES)
    result["transitions"] = {k: list(v) for k, v in work_model.TASK_TRANSITIONS.items()}
    result["artifact_kinds"] = {k: v[0] for k, v in work_model.ARTIFACT_KINDS.items()}
    result["priorities"] = list(work_model.PRIORITIES)
    from .prompts import PROMPT_TYPES, TYPES
    result["prompt_types"] = [{"id": t, "name": TYPES[t]["name"]} for t in PROMPT_TYPES]
    return result


def project(vault, pid):
    ws = work_views.opened(pid, vault)
    overview = work_views.show(pid, loaded=ws)
    rows = work_views.tasks(pid, include_archived=True, sort="priority", loaded=ws)["tasks"]
    data = ws.now
    artifacts = [{k: a.get(k) for k in ("id", "kind", "title", "status", "version", "links", "tags", "private",
                                        "updated", "run", "task", "meta")} for a in data["artifacts"]]
    prompts = [{"id": p["id"], "title": p["title"], "type": p["type"], "task": p.get("task"), "run": p.get("run"),
                "approved": p.get("approved"),
                "versions": [{k: v.get(k) for k in ("n", "state", "created", "by", "note", "parent", "gaps",
                                                     "assumptions", "warnings", "sections", "context", "sessions")}
                             for v in p["versions"]]} for p in data["prompts"]]
    return dict(overview, tasks=rows, artifacts=artifacts, prompts=prompts, sessions=data["sessions"],
                evidence=[{k: e.get(k) for k in ("id", "kind", "name", "status", "source", "exit_code", "tasks", "run",
                                                 "stage", "at", "by", "summary", "command")} for e in data["evidence"]],
                run_details=[dict(work.wf.summary(r), state=r["state"], params=r["params"],
                                  assignments=r["assignments"]) for r in ws.runs["runs"]])


def dispatch(vault, path, body=None):
    """Answer one API request of the page: the server and `nexo work api` both go through here."""
    if path == "/api/state":
        return state(vault)
    op = _op(body)
    if path == "/api/change":
        yes, expected = body.get("yes") is True, body.get("expected")
        pid = body.get("project")
        if isinstance(op, list):
            return work.change_batch(op, pid, vault, yes, expected)
        return work.change(op, pid, vault, yes, expected)
    if not isinstance(op, dict):
        raise ValidationError("Expected {\"op\": {...}}.")
    if path == "/api/templates":
        if op.get("id"):
            return work_views.templates(vault, op["id"], op.get("version"))
        return work_views.templates(vault)
    pid = _project(op)
    if path == "/api/project":
        return project(vault, pid)
    if path == "/api/get":
        return work_views.get(pid, op.get("id"), vault)
    if path == "/api/plan":
        return work_views.plan(pid, vault, op.get("run"))
    if path == "/api/lanes":
        return work_views.lanes(pid, vault, op.get("run"))
    if path == "/api/trace":
        return work_views.impact(pid, op.get("id"), vault) if op.get("impact") else work_views.trace(pid, op.get("id"), vault)
    if path == "/api/prompt":
        if op.get("check"):
            return work_views.prompt_check(pid, op.get("id"), op.get("version"), vault)
        if op.get("diff") is not None:
            return work_views.prompt_diff(pid, op.get("id"), op.get("diff"), op.get("version"), vault)
        return work_views.prompt_text(pid, op.get("id"), op.get("version"), vault)
    if path == "/api/activity":
        limit = op.get("limit") or 200
        if type(limit) is not int or not 1 <= limit <= 2000:
            raise ValidationError("limit must be from 1 to 2000.")
        return work_views.activity(pid, vault, limit)
    if path == "/api/context":
        return work_views.context(pid, vault)
    raise ValidationError("Unknown request: {}".format(path))


APP = localapp.App("work", "work-app", "Project workspace", dispatch, ("/api/state",),
                   ("/api/project", "/api/get", "/api/change", "/api/plan", "/api/lanes", "/api/trace", "/api/prompt",
                    "/api/activity", "/api/templates", "/api/context"))


def api(request, vault=None):
    """`nexo work api`: one request from the Obsidian plugin."""
    return APP.api(request, work_model.Workspace(vault).root)


def page():
    return APP.page()


def make_server(vault=None, port=0):
    ws = work_model.Workspace(vault)
    return localapp.AppServer(APP, ws.root, port)


def serve(vault=None, port=0, browser=True, as_json=False):
    return localapp.serve(make_server(vault, port), browser, as_json)
