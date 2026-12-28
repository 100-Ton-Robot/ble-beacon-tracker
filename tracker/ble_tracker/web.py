"""The live table: a small web server for one page (ble_tracker/page/) and its data.

It runs on its own thread and only ever sees a finished snapshot (bytes), so the app needs no locks. Every
path is relative, so the page works under Home Assistant's ingress, which puts it below a path of its own.
"""
import logging
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).parent / "page"
# The only files served: nothing is looked up from a request's path
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/table.js": ("table.js", "text/javascript; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/help.html": ("help.html", "text/html; charset=utf-8")}
# Served with the live table off too: they hold nothing about any device
ALWAYS = ("/help.html", "/style.css")
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
# A page from somewhere else can't set this header on a request here, so it can't start a recording
POST_HEADER = "X-BLE-Tracker"
OFF = (b'<!doctype html><html lang="en"><meta charset="utf-8"><title>BLE tracker</title>'
       b"<p>The live table is turned off (<code>live_table: false</code>). The app is still running.</p>"
       b'<p><a href="help.html">Help</a></p></html>')
log = logging.getLogger(__name__)


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):   # a browser that left is not news
            log.exception("request from %s failed", client_address[0])


class LiveTable:
    def __init__(self, host, port, enabled=True, allow=None):
        """`allow`: the only client addresses answered, or None for any. `enabled` False: the off page."""
        self.enabled, self.allow = enabled, None if allow is None else frozenset(allow)
        self.command = None             # callable(b"start" or b"stop") -> taken
        self.snapshot = b"{}"
        table = self

        class Handler(_Handler):
            live = table

        self.server = _Server((host, port), Handler)
        self.port = self.server.server_address[1]
        self._thread = None

    def publish(self, snapshot):
        self.snapshot = snapshot        # one assignment: a reader gets the old one or the new one

    def start(self):
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self):
        if self._thread:
            self.server.shutdown()
            self._thread = None
        self.server.server_close()


class _Handler(BaseHTTPRequestHandler):
    live = None
    timeout = 10                # a client that stops halfway doesn't keep a thread
    server_version = "ble-tracker"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass                    # the page asks every second

    def _send(self, code, body=b"", kind="text/plain; charset=utf-8"):
        self.send_response(code)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _path(self):
        """The path without its query; ingress can send more than one leading slash. None: not allowed."""
        if self.live.allow is not None and self.client_address[0] not in self.live.allow:
            self._send(403, b"not allowed")
            return None
        return "/" + self.path.split("?", 1)[0].lstrip("/")

    def do_GET(self):
        path = self._path()
        if path is None:
            return
        if not self.live.enabled and path not in ALWAYS:
            if path == "/":
                return self._send(200, OFF, FILES["/"][1])
        elif path == "/api/state":
            return self._send(200, self.live.snapshot, "application/json")
        elif path in FILES:
            name, kind = FILES[path]
            return self._send(200, (PAGE / name).read_bytes(), kind)
        self._send(404, b"not found")

    def do_POST(self):
        path = self._path()
        if path is None:
            return
        if not self.live.enabled or path != "/api/record":
            return self._send(404, b"not found")
        if self.headers.get(POST_HEADER) is None:
            return self._send(403, b"not allowed")
        length = self.headers.get("Content-Length", "")
        command = self.rfile.read(int(length)) if length in ("4", "5") else b""
        if command not in (b"start", b"stop"):
            return self._send(400, b"start or stop")
        if not self.live.command or not self.live.command(command):
            return self._send(503, b"busy")
        self._send(202, b"ok")
