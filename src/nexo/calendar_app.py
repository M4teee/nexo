"""Local web app for the study calendar (`nexo calendar open`, and `nexo calendar api` for Obsidian).

The page in ``data/calendar-app/`` is served by the shared local server (``localapp.py``). Every request runs the same
functions as the command line, so the page holds no scheduling rules: it shows what ``academic_calendar`` computes
and sends changes that go through the same validation and journaled writes. It needs neither Obsidian nor Nexo City.

Requests
  GET  /api/state     overview (``status``) plus the inputs the page edits (subjects, items, classes, exams,
                      events, availability, exceptions, settings) and the plan versions
  POST /api/view      {"op": {"from", "to", "version"?}}: calendar entries between two dates
  POST /api/change    {"op": change, "yes", "expected"}: ``academic_calendar.change``
  POST /api/plan      {"op": {"from"?, "full"?, "reason"?, "allow_conflicts"?}, "yes", "expected"}: preview or accept
  POST /api/explain   {"op": {"session"}}: why a session is where it is
  GET  /api/focus     the study timer: its settings, what it can be set to and the time studied
"""

from . import academic_calendar as cal
from . import calendar_model, calendar_views
from . import localapp
from .errors import ValidationError

MAX_BODY = localapp.MAX_BODY


def _op(body):
    if not isinstance(body, dict) or not isinstance(body.get("op"), dict):
        raise ValidationError("Expected {\"op\": {...}}.")
    return body["op"]


def state(vault, today=None):
    result = calendar_views.status(vault, today)
    if not result.get("set_up"):
        return result
    ws = calendar_model.Workspace(vault).load()
    inputs = ws.inputs
    summary = {row["id"]: row for row in result["subjects"]}
    # full subject rows (what the page edits) with the progress the overview computed
    result["subjects"] = [dict(row, **{k: summary[row["id"]][k] for k in ("items", "done", "minutes", "remaining")})
                          for row in inputs["subjects"]]
    result.update({key: inputs[key] for key in ("items", "classes", "exams", "events", "exceptions")})
    result["history"] = calendar_views.history(vault)["versions"]
    return result


def dispatch(vault, path, body=None, today=None):
    """Answer one API request of the page: the server and `nexo calendar api` both go through here."""
    if path == "/api/state":
        return state(vault, today)
    if path == "/api/focus":
        return calendar_views.focus(vault, today=today)
    op = _op(body)
    if path == "/api/view":
        version = op.get("version")
        if version is not None and type(version) is not int:
            raise ValidationError("\"version\" must be a number.")
        return calendar_views.agenda(vault, op.get("from"), op.get("to"), today=today, version=version)
    if path == "/api/change":
        return cal.change(op, vault, body.get("yes") is True, body.get("expected"), today)
    if path == "/api/plan":
        unknown = set(op) - {"from", "full", "reason", "allow_conflicts"}
        if unknown:
            raise ValidationError("Unknown plan option(s): " + ", ".join(sorted(unknown)))
        return cal.plan(vault, body.get("yes") is True, op.get("from"), op.get("full") is True, op.get("reason"),
                        op.get("allow_conflicts") is True, body.get("expected"), today)
    if path == "/api/explain":
        return calendar_views.explain(op.get("session"), vault, today)
    raise ValidationError("Unknown request: {}".format(path))


APP = localapp.App("calendar", "calendar-app", "Study calendar", dispatch, ("/api/state", "/api/focus"),
                   ("/api/view", "/api/change", "/api/plan", "/api/explain"))


def api(request, vault=None):
    """`nexo calendar api`: one request from the Obsidian plugin."""
    return APP.api(request, calendar_model.Workspace(vault, required=False).root)


def page():
    return APP.page()


def make_server(vault=None, port=0):
    """A ready server for the vault's calendar (checked first, so a missing setup fails before listening)."""
    ws = calendar_model.Workspace(vault)
    return localapp.AppServer(APP, ws.root, port)


def serve(vault=None, port=0, browser=True, as_json=False):
    return localapp.serve(make_server(vault, port), browser, as_json)
