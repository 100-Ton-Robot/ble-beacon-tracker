"""The live table: a small web server for one page (ble_tracker/page/) and its data.

With the live table off the page still shows the radios: their data holds nothing about any device.

It runs on its own thread and only ever sees a finished snapshot (bytes), so the app needs no locks. Every
path is relative, so the page works under Home Assistant's ingress, which puts it below a path of its own.
"""
import json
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
# All that is sent with the live table off. A list of what may go, so that anything added later stays in
RADIO_KEYS = ("v", "online", "version", "ts", "radios", "accounts", "max_clock_skew_s", "rejected", "clock_off",
              "bad_messages", "dropped", "broker", "recording")
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
# A page from somewhere else can't set this header on a request here, so it can't start a recording
POST_HEADER = "X-BLE-Tracker"
log = logging.getLogger(__name__)


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):   # a browser that left is not news
            log.exception("request from %s failed", client_address[0])


class LiveTable:
    def __init__(self, host, port, enabled=True, allow=None):
        """`allow`: the only client addresses answered, or None for any. `enabled` False: radios only."""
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
        if not self.enabled:
            view = json.loads(snapshot)
            view = {k: view[k] for k in RADIO_KEYS if k in view}
            snapshot = json.dumps(dict(view, devices_off=True), separators=(",", ":")).encode("utf-8")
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
        if path == "/api/state":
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
