"""Local web app for the project workspace (`nexo work open`, and `nexo work api` for Obsidian).

The page in ``data/work-app/`` is served by the shared local server (``localapp.py``). Every request runs the same
functions as the command line, so the page holds no rules: task transitions, gates, approvals and evidence are decided
by ``work`` and ``workflows``, and every change is previewed or written through the same validated, journaled path.
It needs neither Obsidian nor Nexo City.

Requests
  GET  /api/state      workspace status (projects), task states and their transitions, families of documents
  POST /api/project    {"op": {"project"}}: overview, tasks, milestones, artifacts, prompts, sessions, runs, list of notes
  POST /api/get        {"op": {"project", "id"}}: one item in full (a run includes its current gate)
  POST /api/change     {"op": change or [changes], "project", "yes", "expected"}: ``work.change`` / ``change_batch``;
                       with "show" the answer to an applied change brings the project as it is now ("now") and the item
                       "show" names ("item"), so the page needs no other request
  POST /api/plan       {"op": {"project"}}: ready, blocked, parallel waves, critical path
  POST /api/lanes      {"op": {"project"}}: branches and agents the open work splits into
  POST /api/prompt     {"op": {"project", "id", "version"?}}: the text of a prompt
  POST /api/activity   {"op": {"project", "limit"?}}: history, newest first
  POST /api/context    {"op": {"project"}}: the project's context pack (Markdown)
  POST /api/note       {"op": {"project", "note"}}: a note of the project's private notebook
  POST /api/idea       {"op": {"project", "text"}}: add an idea to the notebook
  POST /api/notebook   {"op": {"project"}}: create the notebook of a project that has none

What only agents use (templates, traces, prompt differences) is in ``nexo work``, not here.
"""

from . import localapp
from . import notebook, work, work_model, work_views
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
    result["task_states"] = list(work_model.TASK_STATES)
    result["transitions"] = {k: list(v) for k, v in work_model.TASK_TRANSITIONS.items()}
    result["artifact_kinds"] = {k: v[0] for k, v in work_model.ARTIFACT_KINDS.items()}
    return result


def project(vault, pid):
    ws = work_views.opened(pid, vault)
    overview = work_views.show(pid, loaded=ws)
    data = ws.now
    text = {t["id"]: t.get("description") for t in data["tasks"]}
    rows = [dict(row, description=text[row["id"]]) for row in work_views.tasks(pid, include_archived=True, sort="priority", loaded=ws)["tasks"]]
    artifacts = [{k: a.get(k) for k in ("id", "kind", "title", "status", "version", "links", "tags", "private",
                                        "updated", "run", "task", "meta")} for a in data["artifacts"]]
    prompts = [{"id": p["id"], "title": p["title"], "type": p["type"], "task": p.get("task"), "run": p.get("run"),
                "approved": p.get("approved"),
                "versions": [{k: v.get(k) for k in ("n", "state", "created", "by", "note", "parent", "gaps",
                                                     "assumptions", "warnings", "sections", "context", "sessions")}
                             for v in p["versions"]]} for p in data["prompts"]]
    return dict(overview, tasks=rows, artifacts=artifacts, prompts=prompts, sessions=data["sessions"],
                notebook=notebook.listing(ws, data["project"]),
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
        pid, show = body.get("project"), body.get("show")
        done = (work.change_batch if isinstance(op, list) else work.change)(op, pid, vault, yes, expected)
        if show and done.get("applied") and "deleted" not in done:
            pid = done["project"]
            done["now"] = project(vault, pid)
            if isinstance(show, str) and any(t["id"] == show for t in done["now"]["tasks"]):
                done["item"] = work_views.get(pid, show, vault)
        return done
    if not isinstance(op, dict):
        raise ValidationError("Expected {\"op\": {...}}.")
    pid = _project(op)
    if path == "/api/project":
        return project(vault, pid)
    if path == "/api/get":
        return work_views.get(pid, op.get("id"), vault)
    if path == "/api/plan":
        return work_views.plan(pid, vault, op.get("run"))
    if path == "/api/lanes":
        return work_views.lanes(pid, vault, op.get("run"))
    if path == "/api/prompt":
        return work_views.prompt_text(pid, op.get("id"), op.get("version"), vault)
    if path == "/api/activity":
        limit = op.get("limit") or 200
        if type(limit) is not int or not 1 <= limit <= 2000:
            raise ValidationError("limit must be from 1 to 2000.")
        return work_views.activity(pid, vault, limit)
    if path == "/api/context":
        return work_views.context(pid, vault)
    if path == "/api/note":
        ws = work_model.Workspace(vault).load(pid)
        return dict(notebook.read_note(ws, ws.project["project"], op.get("note")), ok=True)
    if path == "/api/idea":
        if not isinstance(op.get("text"), str):
            raise ValidationError("Write the idea (\"text\").")
        return work.add_idea(pid, op["text"], vault)
    if path == "/api/notebook":
        return work.create_notebook(pid, vault=vault, yes=True)
    raise ValidationError("Unknown request: {}".format(path))


APP = localapp.App("work", "work-app", "Project workspace", dispatch, ("/api/state",),
                   ("/api/project", "/api/get", "/api/change", "/api/plan", "/api/lanes", "/api/prompt", "/api/activity",
                    "/api/context", "/api/note", "/api/idea", "/api/notebook"))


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
