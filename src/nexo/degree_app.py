"""Local web app for the degree graph (`nexo degree open`).

A small standard-library HTTP server bound to 127.0.0.1 serves the static app in ``data/degree-app/`` and a JSON
API over the same functions the command line uses (``degree.status``, ``degree.change`` and ``degree.edit_plan``), so
every write is a journaled vault transaction with the same validation. It is independent of Obsidian and of Nexo City.

Inside Obsidian there is no server: the Nexo plugin shows the same page in its own view and answers each request by
running ``nexo degree api`` (``api`` below), which goes through the same ``dispatch``.

Safety: the server listens on the loopback interface only; every API request must carry a random token that is
handed to the page in the URL fragment (never sent to the server in a request line or a referrer); the Host header
must name the loopback address and port (against DNS rebinding); POST bodies must be JSON and are size-limited;
cross-origin requests are refused. Nothing is fetched from the network: the page has no external resources.
"""

import json
import secrets
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources

from . import degree
from .errors import NexoError, ValidationError

STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8")}
MAX_BODY = 256 * 1024
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
           "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                                      "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}


def dispatch(vault, path, body=None):
    """Answer one API request of the page: the server and `nexo degree api` both go through here."""
    if path == "/api/state":
        return degree.status(vault, draft=True)
    if path in ("/api/change", "/api/plan"):
        if not isinstance(body, dict) or not isinstance(body.get("op"), dict):
            raise ValidationError("Expected {\"op\": {...}}.")
        run = degree.change if path == "/api/change" else degree.edit_plan
        return run(body["op"], vault, body.get("yes") is True, body.get("expected"))
    raise ValidationError("Unknown request: {}".format(path))


def api(request, vault=None):
    """`nexo degree api`: one request from the Obsidian plugin, {"path": ..., "op": ..., "yes": ..., "expected": ...}.

    "/assets" returns the page itself (script and style), so the plugin always shows the app of the installed CLI."""
    if not isinstance(request, dict) or not isinstance(request.get("path"), str):
        raise ValidationError("Expected {\"path\": \"/api/state\"} (and \"op\" for changes).")
    if request["path"] == "/assets":
        return dict(page(), ok=True)
    return dispatch(degree.Workspace(vault).root, request["path"], request)


def page():
    """The page for a host without a server: the HTML with its style inline and without its script, plus the script
    (the host injects it once it has set window.NEXO_HOST)."""
    html, css = _static("index.html").decode("utf-8"), _static("app.css").decode("utf-8")
    link, script = '<link rel="stylesheet" href="/app.css">', '<script src="/app.js"></script>'
    if link not in html or script not in html:
        raise NexoError("the degree page's index.html changed: update degree_app.page()")
    html = html.replace(link, "<style>\n" + css.replace("</style", "<\\/style") + "</style>").replace(script, "")
    return {"html": html, "js": _static("app.js").decode("utf-8")}


def _static(name):
    return resources.files("nexo").joinpath("data", "degree-app", name).read_bytes()


class _Handler(BaseHTTPRequestHandler):
    server_version = "nexo-degree"
    sys_version = ""

    def log_message(self, format, *args):  # noqa: A002 - quiet: the terminal belongs to the user
        return

    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        self.send_response(status)
        for key, value in HEADERS.items():
            self.send_header(key, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status, payload):
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def _host_ok(self):
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in ("127.0.0.1:{}".format(port), "localhost:{}".format(port))

    def _api_ok(self):
        sent = self.headers.get("X-Nexo-Token", "").encode("utf-8", "surrogateescape")
        if not secrets.compare_digest(sent, self.server.pairing.encode("ascii")):
            self._json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Missing or wrong token: open the address Nexo printed."})
            return False
        origin = self.headers.get("Origin")
        port = self.server.server_address[1]
        if origin and origin not in ("http://127.0.0.1:{}".format(port), "http://localhost:{}".format(port)):
            self._json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Cross-origin requests are refused."})
            return False
        return True

    def do_GET(self):  # noqa: N802 - http.server naming
        if not self._host_ok():
            return self._send(HTTPStatus.MISDIRECTED_REQUEST, b"wrong host", "text/plain")
        path = self.path.split("?", 1)[0]
        if path in STATIC:
            name, content_type = STATIC[path]
            return self._send(HTTPStatus.OK, _static(name), content_type)
        if path == "/api/state":
            if not self._api_ok():
                return None
            return self._respond(lambda: dispatch(self.server.vault, path))
        return self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")

    do_HEAD = do_GET

    def do_POST(self):  # noqa: N802
        if not self._host_ok():
            return self._send(HTTPStatus.MISDIRECTED_REQUEST, b"wrong host", "text/plain")
        if self.path not in ("/api/change", "/api/plan"):
            return self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")
        if not self._api_ok():
            return None
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"ok": False, "error": "Send JSON."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY:
            return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Request too large or empty."})
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON."})
        if not isinstance(body, dict) or not isinstance(body.get("op"), dict):
            return self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Expected {\"op\": {...}}."})
        with self.server.write_lock:
            return self._respond(lambda: dispatch(self.server.vault, self.path, body))

    def _respond(self, call):
        try:
            result = call()
        except NexoError as exc:
            return self._json(HTTPStatus.OK, {"ok": False, "error": str(exc), "exit_code": exc.exit_code})
        except Exception as exc:  # keep serving; report like the CLI does
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "internal error ({}: {})".format(
                type(exc).__name__, exc)})
        return self._json(HTTPStatus.OK, result)


class DegreeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, vault, port=0):
        super().__init__(("127.0.0.1", port), _Handler)
        self.vault = vault
        self.pairing = secrets.token_urlsafe(24)  # pairing code: the page gets it in the URL fragment
        self.write_lock = threading.Lock()

    @property
    def url(self):
        return "http://127.0.0.1:{}/#token={}".format(self.server_address[1], self.pairing)


def make_server(vault=None, port=0):
    """A ready server for the vault's degree folder (checked first, so a missing setup fails before listening)."""
    ws = degree.Workspace(vault)
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValidationError("--port must be from 0 to 65535.")
    return DegreeServer(ws.root, port)


def serve(vault=None, port=0, browser=True, as_json=False):
    """Run until Ctrl-C. Prints the address first (one JSON line with --json) so agents can hand it to the user."""
    server = make_server(vault, port)
    info = {"ok": True, "url": server.url, "vault": str(server.vault), "status": "serving",
            "stop": "Press Ctrl-C (or stop the process) to close the app; your data is saved after every change."}
    print(json.dumps(info, sort_keys=True) if as_json else "Degree graph: {}\n{}".format(server.url, info["stop"]),
          flush=True)
    if browser:
        threading.Timer(0.3, lambda: webbrowser.open(server.url)).start()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return {"ok": True, "status": "stopped", "vault": str(server.vault)}
