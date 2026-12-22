"""Local web app for the project workspace (`nexo work open`, and `nexo work api` for Obsidian).

The page in ``data/work-app/`` is served by the shared local server (``localapp.py``). Every request runs the same
functions as the command line, so the page holds no rules: task transitions, gates, approvals and evidence are decided
by ``work`` and ``workflows``, and every change is previewed or written through the same validated, journaled path.
It needs neither Obsidian nor Nexo City.

Requests
  GET  /api/state      workspace status (projects) and the family of each kind of document
  POST /api/project    {"op": {"project"}}: overview, every task row, milestones, artifacts, prompts, sessions, runs
  POST /api/get        {"op": {"project", "id"}}: one item in full (a run includes its current gate)
  POST /api/change     {"op": change or [changes], "project", "yes", "expected"}: ``work.change`` / ``change_batch``
  POST /api/prompt     {"op": {"project", "id", "version"?}}: the text of a prompt

The page only shows how projects are going and records the user's own decisions; plans, lanes, traces, templates and
the history are for agents, which read them with ``nexo work``.
"""

from . import localapp
from . import work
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
    result = work.status(vault)
    result["artifact_kinds"] = {k: v[0] for k, v in work.ARTIFACT_KINDS.items()}
    return result


def project(vault, pid):
    ws = work.Workspace(vault).load(pid)
    overview = work.show(pid, vault)
    rows = work.tasks(pid, vault, include_archived=True, sort="priority")["tasks"]
    data = ws.project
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
    pid = _project(op)
    if path == "/api/project":
        return project(vault, pid)
    if path == "/api/get":
        return work.get(pid, op.get("id"), vault)
    if path == "/api/prompt":
        return work.prompt_text(pid, op.get("id"), op.get("version"), vault)
    raise ValidationError("Unknown request: {}".format(path))


APP = localapp.App("work", "work-app", "Project workspace", dispatch, ("/api/state",),
                   ("/api/project", "/api/get", "/api/change", "/api/prompt"))


def api(request, vault=None):
    """`nexo work api`: one request from the Obsidian plugin."""
    return APP.api(request, work.Workspace(vault).root)


def page():
    return APP.page()


def make_server(vault=None, port=0):
    ws = work.Workspace(vault)
    return localapp.AppServer(APP, ws.root, port)


def serve(vault=None, port=0, browser=True, as_json=False):
    return localapp.serve(make_server(vault, port), browser, as_json)
