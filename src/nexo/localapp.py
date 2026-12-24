"""The local web server shared by Nexo's pages (the degree graph, the study calendar, the project workspace).

A small standard-library HTTP server bound to 127.0.0.1 serves one page's static files from ``data/<folder>/`` and a
JSON API that the page's module answers (``App.dispatch``). Inside Obsidian there is no server: Nexo Navigator shows
the same page and runs ``nexo <command> api`` for each request (``api`` below), which goes through the same dispatch.

Safety: the server listens on the loopback interface only; every API request must carry a random token that is
handed to the page in the URL fragment (never sent to the server in a request line or a referrer); the Host header
must name the loopback address and port (against DNS rebinding); POST bodies must be JSON and are size-limited;
cross-origin requests are refused. Nothing is fetched from the network: the pages have no external resources.
"""

import hashlib
import json
import os
import secrets
import threading
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

from .errors import NexoError, ValidationError

STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8")}
MAX_BODY = 256 * 1024
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
           "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                                      "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}


class App:
    """One page: where its files are, which requests it answers, and how.

    dispatch(vault, path, body) answers a request (body is None for GET); get_paths may be read with GET, post_paths
    need a JSON body with an "op" object."""

    def __init__(self, name, folder, label, dispatch, get_paths, post_paths):
        self.name, self.folder, self.label = name, folder, label
        self.dispatch, self.get_paths, self.post_paths = dispatch, tuple(get_paths), tuple(post_paths)

    def static(self, name):
        """A file of the page. Its stylesheet and its script come after the base that every page shares; a page may keep
        what it says of the engine's answers in ``engine.js`` and what it draws with ``towers.js``, between them."""
        data = resources.files("nexo").joinpath("data")
        parts = {"app.css": [data.joinpath("page-base.css")], "app.js": [data.joinpath("page-base.js"), data.joinpath(self.folder, "engine.js"),
                 data.joinpath(self.folder, "towers.js")]}.get(name, [])
        return b"\n".join(part.read_bytes() for part in [*parts, data.joinpath(self.folder, name)] if part.is_file())

    def page(self):
        """The page for a host without a server: the HTML with its style inline and without its script, plus the
        script (the host injects it once it has set window.NEXO_HOST)."""
        html, css = self.static("index.html").decode("utf-8"), self.static("app.css").decode("utf-8")
        link, script = '<link rel="stylesheet" href="/app.css">', '<script src="/app.js"></script>'
        if link not in html or script not in html:
            raise NexoError("the {} page's index.html changed: keep its stylesheet link and script tag".format(self.name))
        html = html.replace(link, "<style>\n" + css.replace("</style", "<\\/style") + "</style>").replace(script, "")
        # The host injects the script inline; nothing else may be loaded and nothing may leave the page.
        html = html.replace("<head>", '<head>\n<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                            "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; "
                            "form-action 'none'\">", 1)
        js = self.static("app.js").decode("utf-8")
        return {"html": html, "js": js, "version": hashlib.sha256((html + js).encode("utf-8")).hexdigest()[:16]}

    def api(self, request, root):
        """`nexo <command> api`: one request from the Obsidian plugin, {"path": ..., "op": ..., "yes": ..., ...}.

        "/assets" returns the page itself, so the plugin always shows the page of the installed CLI; "/version" only
        its version, so an open tab can tell that Nexo was updated and load the page again."""
        if not isinstance(request, dict) or not isinstance(request.get("path"), str):
            raise ValidationError("Expected {\"path\": \"/api/state\"} (and \"op\" for changes).")
        if request["path"] == "/assets":
            return dict(self.page(), ok=True)
        if request["path"] == "/version":
            return {"ok": True, "version": self.page()["version"]}
        if request["path"] not in self.get_paths + self.post_paths:
            raise ValidationError("Unknown request: {}".format(request["path"]))
        return self.dispatch(root, request["path"], request if request["path"] in self.post_paths else None)


class _Handler(BaseHTTPRequestHandler):
    server_version = "nexo"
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
            return self._send(HTTPStatus.OK, self.server.app.static(name), content_type)
        if path in self.server.app.get_paths:
            if not self._api_ok():
                return None
            return self._respond(lambda: self.server.app.dispatch(self.server.vault, path, None))
        return self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")

    do_HEAD = do_GET

    def do_POST(self):  # noqa: N802
        if not self._host_ok():
            return self._send(HTTPStatus.MISDIRECTED_REQUEST, b"wrong host", "text/plain")
        if self.path not in self.server.app.post_paths:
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
        except (ValueError, RecursionError):  # also text that is not UTF-8
            return self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON."})
        if not isinstance(body, dict) or not isinstance(body.get("op"), (dict, list)):
            return self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Expected {\"op\": {...}}."})
        with self.server.write_lock:
            return self._respond(lambda: self.server.app.dispatch(self.server.vault, self.path, body))

    def _respond(self, call):
        try:
            result = call()
        except NexoError as exc:
            return self._json(HTTPStatus.OK, {"ok": False, "error": str(exc), "exit_code": exc.exit_code})
        except OSError as exc:
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "Nexo could not read or write a file of the vault ({}{}). "
                              "Nothing was changed.".format(exc.strerror or type(exc).__name__, ": " + Path(exc.filename).name if exc.filename else "")})
        except Exception as exc:  # keep serving; report like the CLI does
            if os.environ.get("NEXO_DEBUG"):
                traceback.print_exc()
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "internal error ({}: {})".format(
                type(exc).__name__, exc)})
        return self._json(HTTPStatus.OK, result)


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, app, vault, port=0):
        if type(port) is not int or not 0 <= port <= 65535:
            raise ValidationError("--port must be from 0 to 65535.")
        super().__init__(("127.0.0.1", port), _Handler)
        self.app = app
        self.vault = vault
        self.pairing = secrets.token_urlsafe(24)  # pairing code: the page gets it in the URL fragment
        self.write_lock = threading.Lock()

    @property
    def url(self):
        return "http://127.0.0.1:{}/#token={}".format(self.server_address[1], self.pairing)


def serve(server, browser=True, as_json=False):
    """Run until Ctrl-C. Prints the address first (one JSON line with --json) so agents can hand it to the user."""
    info = {"ok": True, "url": server.url, "vault": str(server.vault), "status": "serving",
            "stop": "Press Ctrl-C (or stop the process) to close the app; your data is saved after every change."}
    print(json.dumps(info, sort_keys=True) if as_json else "{}: {}\n{}".format(server.app.label, server.url, info["stop"]),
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
