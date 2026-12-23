"""Local web app for the degree graph (`nexo degree open`, and `nexo degree api` for Obsidian).

The page in ``data/degree-app/`` is served by the shared local server (``localapp.py``: loopback only, a pairing
token, Host and Origin checks, size-limited JSON bodies, a strict Content Security Policy). Its API runs the same
functions the command line uses (``degree.status``, ``degree.change`` and ``degree_editor.edit_plan``), so every write is a
journaled vault transaction with the same validation. It is independent of Obsidian and of Nexo City.
"""

from . import degree, degree_editor, localapp
from .errors import ValidationError

MAX_BODY = localapp.MAX_BODY


def dispatch(vault, path, body=None):
    """Answer one API request of the page: the server and `nexo degree api` both go through here."""
    if path == "/api/state":
        return degree.status(vault, draft=True)
    if path in ("/api/change", "/api/plan"):
        if not isinstance(body, dict) or not isinstance(body.get("op"), dict):
            raise ValidationError("Expected {\"op\": {...}}.")
        run = degree.change if path == "/api/change" else degree_editor.edit_plan
        return run(body["op"], vault, body.get("yes") is True, body.get("expected"))
    raise ValidationError("Unknown request: {}".format(path))


APP = localapp.App("degree", "degree-app", "Degree graph", dispatch, ("/api/state",), ("/api/change", "/api/plan"))


def api(request, vault=None):
    """`nexo degree api`: one request from the Obsidian plugin."""
    return APP.api(request, degree.Workspace(vault).root)


def page():
    return APP.page()


def make_server(vault=None, port=0):
    """A ready server for the vault's degree folder (checked first, so a missing setup fails before listening)."""
    ws = degree.Workspace(vault)
    return localapp.AppServer(APP, ws.root, port)


def serve(vault=None, port=0, browser=True, as_json=False):
    return localapp.serve(make_server(vault, port), browser, as_json)
