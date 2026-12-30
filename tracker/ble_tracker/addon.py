"""Running as a Home Assistant add-on: the add-on's options in place of the command line."""
import http.client
import json
import logging
import math
import os
import posixpath
import socket
import sys

from .app import App, Settings
from .ha_adverts import Adverts
from .ha_names import Names
from .web import LiveTable

OPTIONS = "/data/options.json"
MQTT_SERVICE = "/services/mqtt"
INGRESS_PORT = 8099             # config.yaml's ingress_port
INGRESS_CLIENT = "172.30.32.2"  # the only address Home Assistant's ingress calls from
log = logging.getLogger(__name__)


class OptionsError(ValueError):
    pass


def _window(text):
    """'x y width height', as an SVG viewBox is written, -> a tuple, or None when empty."""
    if not (text or "").strip():
        return None
    try:
        x, y, width, height = (float(v) for v in text.replace(",", " ").split())
    except ValueError:
        x = y = width = height = math.nan
    if not (all(map(math.isfinite, (x, y, width, height))) and width > 0 and height > 0):
        raise OptionsError(f"grid_window must be 'x y width height' with width and height above 0, not {text!r}")
    return x, y, width, height


def settings_from(options):
    record_dir = posixpath.normpath(options.get("record_dir") or "/share/ble-tracker")
    if not record_dir.startswith("/share/"):
        raise OptionsError(f"record_dir must be a folder under /share, not {record_dir!r}")
    headings = {h["mast"]: float(h["degrees"]) for h in options.get("mast_headings") or []}
    site_file = options.get("site_file") or None
    if site_file:
        site_file = posixpath.normpath(site_file)
        if not site_file.startswith("/share/"):
            raise OptionsError(f"site_file must be a file under /share, not {site_file!r}")
    s = Settings(mast_headings=headings, record_dir=record_dir, site_file=site_file,
                 grid_window=_window(options.get("grid_window")), grid_step_m=options.get("grid_step_m") or None)
    for option, field in (("window_seconds", "window_s"), ("expire_seconds", "expire_seconds"),
                          ("keep_days", "record_keep_days"), ("record_min_rssi", "record_min_rssi"),
                          ("record_always", "record_always"), ("prefix", "prefix"), ("filter_weight", "filter_weight"),
                          ("noise_db", "noise_db"),
                          ("mast_prefix", "mast_prefix"), ("proxy_topic", "proxy_topic"),
                          ("max_clock_skew_seconds", "max_clock_skew_s")):
        if options.get(option) not in (None, ""):
            setattr(s, field, options[option])
    return s


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.socket_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def supervisor_mqtt(socket_path, token):
    """The broker Home Assistant provides, or None when there is none.

    Over the Supervisor's socket when there is one (it needs no token); else over the network with the token, for
    a Supervisor from before 2026.11.
    """
    if socket_path:
        connection, headers = _UnixConnection(socket_path), {}
    else:
        connection, headers = http.client.HTTPConnection("supervisor", timeout=10), {"Authorization": f"Bearer {token}"}
    try:
        connection.request("GET", MQTT_SERVICE, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            log.info("no broker from Home Assistant: HTTP %d", response.status)
            return None
        return json.loads(response.read())["data"]
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
        log.info("no broker from Home Assistant: %s", e)
        return None
    finally:
        connection.close()


def broker(options, service):
    """-> (host:port, user, password, tls). The options win; `service` is called only without them."""
    if options.get("mqtt_host"):
        return (f"{options['mqtt_host']}:{options.get('mqtt_port') or 1883}", options.get("mqtt_user"),
                options.get("mqtt_password"), False)
    found = service()
    if not found or not found.get("host"):
        raise OptionsError("no MQTT broker: install the Mosquitto add-on, or set mqtt_host in the configuration")
    return (f"{found['host']}:{found.get('port') or 1883}", found.get("username"), found.get("password"),
            bool(found.get("ssl")))


def main(path=OPTIONS):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        with open(path, encoding="utf-8") as f:
            options = json.load(f)
        app = App(settings_from(options))
        if options.get("ha_names"):
            app.names = Names(os.environ.get("SUPERVISOR_TOKEN", ""))
            app.names.start()
        if options.get("ha_adverts"):
            app.adverts = Adverts(os.environ.get("SUPERVISOR_TOKEN", ""), options.get("ha_adverts_minutes") or 10)
            app.adverts.start()
        target, user, password, tls = broker(options, lambda: supervisor_mqtt(
            os.environ.get("SUPERVISOR_SOCKET"), os.environ.get("SUPERVISOR_TOKEN", "")))
    except (OSError, ValueError) as e:      # OptionsError and a bad topic pattern are ValueErrors
        sys.exit(f"error: {e}")
    table = LiveTable("0.0.0.0", INGRESS_PORT, enabled=options.get("live_table", True), allow=[INGRESS_CLIENT])
    log.info("broker %s, live table %s, recordings in %s", target, "on" if table.enabled else "off",
             app.settings.record_dir)
    from .mqtt import serve
    serve(app, target, user, password, table=table, tls=tls)
