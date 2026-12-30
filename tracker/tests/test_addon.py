import json
import re
import socketserver
import threading
from http.server import BaseHTTPRequestHandler

import pytest
import yaml

from ble_tracker import addon
from ble_tracker.app import VERSION, Settings
from conftest import TRACKER

CONFIG = yaml.safe_load((TRACKER / "config.yaml").read_text())


def test_default_options_give_the_default_settings():
    s = addon.settings_from(CONFIG["options"])
    assert s == Settings(mast_headings={}, record_dir="/share/ble-tracker")


def test_options():
    s = addon.settings_from({"mast_headings": [{"mast": "mast1", "degrees": 30}], "window_seconds": 3,
                             "expire_seconds": 90, "keep_days": 0, "record_always": True,
                             "record_min_rssi": -90, "prefix": "p", "mast_prefix": "m/{name}",
                             "proxy_topic": "x/{name}", "record_dir": "/share/a/b/"})
    assert s == Settings(prefix="p", mast_prefix="m/{name}", proxy_topic="x/{name}", window_s=3,
                         expire_seconds=90, mast_headings={"mast1": 30.0}, record_dir="/share/a/b",
                         record_keep_days=0, record_always=True, record_min_rssi=-90)


@pytest.mark.parametrize("folder", ["/data", "/share", "/share/../data", "relative", "/shared/x"])
def test_recordings_stay_under_share(folder):
    with pytest.raises(addon.OptionsError):
        addon.settings_from({"record_dir": folder})


def test_broker():
    ha = {"host": "core-mosquitto", "port": 1883, "username": "addons", "password": "pw", "ssl": False}
    assert addon.broker({}, lambda: ha) == ("core-mosquitto:1883", "addons", "pw", False)
    own = {"mqtt_host": "broker", "mqtt_port": 1884, "mqtt_user": "u", "mqtt_password": "p"}
    assert addon.broker(own, lambda: pytest.fail("not asked")) == ("broker:1884", "u", "p", False)
    assert addon.broker({"mqtt_host": "broker"}, None)[0] == "broker:1883"
    for none in (None, {}):
        with pytest.raises(addon.OptionsError, match="no MQTT broker"):
            addon.broker({}, lambda: none)


@pytest.mark.parametrize("status, found", [(200, {"host": "core-mosquitto", "port": 1883}), (400, None)])
def test_broker_over_the_supervisor_socket(tmp_path, status, found):
    path, asked = str(tmp_path / "s.sock"), []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.path, self.headers.get("Authorization")))
            body = json.dumps({"result": "ok", "data": found}).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def address_string(self):
            return "socket"

        def log_message(self, *args):
            pass

    with socketserver.UnixStreamServer(path, Handler) as server:
        threading.Thread(target=server.handle_request, daemon=True).start()
        assert addon.supervisor_mqtt(path, "token") == found
    assert asked == [("/services/mqtt", None)]


def test_no_broker_from_a_supervisor_that_is_not_there(tmp_path):
    assert addon.supervisor_mqtt(str(tmp_path / "none.sock"), "token") is None


def test_main(monkeypatch, tmp_path):
    served = []
    monkeypatch.setattr("ble_tracker.mqtt.serve", lambda app, *a, **k: served.append((app, a, k)))
    monkeypatch.setattr(addon, "INGRESS_PORT", 0)
    options = tmp_path / "options.json"
    options.write_text('{"mqtt_host": "broker", "live_table": false}')
    addon.main(options)
    [(app, args, kwargs)] = served
    assert args == ("broker:1883", None, None) and app.recorder
    table = kwargs["table"]
    assert not table.enabled and table.allow == {addon.INGRESS_CLIENT}
    table.stop()
    options.write_text('{"mqtt_host": "broker", "proxy_topic": "no-name"}')
    with pytest.raises(SystemExit, match="name"):
        addon.main(options)


def test_config_matches_the_code():
    assert CONFIG["version"] == VERSION
    assert CONFIG["ingress_port"] == addon.INGRESS_PORT
    assert set(CONFIG["options"]) <= set(CONFIG["schema"])
    required = {k for k, v in CONFIG["schema"].items() if not (isinstance(v, str) and v.endswith("?"))}
    assert required == set(CONFIG["options"])
    names = yaml.safe_load((TRACKER / "translations" / "en.yaml").read_text())["configuration"]
    assert set(names) == set(CONFIG["schema"])


def test_image_is_pinned():
    dockerfile = (TRACKER / "Dockerfile").read_text()
    assert re.search(r"^FROM \S+@sha256:[0-9a-f]{64}$", dockerfile, re.M)
    assert "--require-hashes" in dockerfile
    lines = (TRACKER / "requirements.txt").read_text().replace("\\\n", " ").splitlines()
    packages = [line for line in lines if line and not line.startswith("#")]
    assert len(packages) == 4 and all("==" in p and "--hash=sha256:" in p for p in packages)


def test_filter_weight():
    assert addon.settings_from({"filter_weight": 0.2}).filter_weight == 0.2
    assert addon.settings_from({}).filter_weight is None


def test_clock_skew():
    assert addon.settings_from({}).max_clock_skew_s == 5
    assert addon.settings_from({"max_clock_skew_seconds": 30}).max_clock_skew_s == 30


def test_noise_db():
    assert addon.settings_from({"noise_db": 15}).noise_db == 15
    assert addon.settings_from({}).noise_db is None
