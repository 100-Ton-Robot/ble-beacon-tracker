import json
import time
import urllib.error
import urllib.request

import pytest

from ble_tracker import mqtt
from ble_tracker.app import App, Settings, dumps
from ble_tracker.web import FILES, PAGE, POST_HEADER, LiveTable

HEARD = b'{"timestamp":100,"address":"C0:FF:EE:00:00:01","rssi":-70,"name":"<img src=x onerror=alert(1)>"}'


@pytest.fixture
def table(request):
    t = LiveTable("127.0.0.1", 0, **getattr(request, "param", {}))
    t.start()
    yield t
    t.stop()


def fetch(table, path, data=None, headers=None):
    request = urllib.request.Request(f"http://127.0.0.1:{table.port}{path}", data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_page_and_data(table):
    for path, (name, kind) in FILES.items():
        status, headers, body = fetch(table, path)
        assert (status, headers["Content-Type"], body) == (200, kind, (PAGE / name).read_bytes())
        assert "default-src 'none'" in headers["Content-Security-Policy"]
    table.publish(b'{"ts":1}')
    assert fetch(table, "//api/state?x=1")[2] == b'{"ts":1}'      # as ingress may send it


@pytest.mark.parametrize("path", ["/app.py", "/../web.py", "/page/app.js", "/%2e%2e/web.py", "/index.html"])
def test_nothing_else_is_served(table, path):
    assert fetch(table, path)[0] == 404


def test_page_stays_inside_its_own_path():
    """Under ingress the page lives below a path of its own, so nothing may start with / or name a host."""
    html = (PAGE / "index.html").read_text()
    assert 'src="/' not in html and 'href="/' not in html and "http" not in html
    script = (PAGE / "app.js").read_text()
    assert 'fetch("api/' in script and 'fetch("/' not in script
    for path in PAGE.iterdir():
        assert "://" not in path.read_text() and "innerHTML" not in path.read_text(), path.name


def test_record_needs_the_header(table):
    taken = []
    table.command = lambda c: taken.append(c) or True
    assert fetch(table, "/api/record", b"start")[0] == 403
    assert fetch(table, "/api/record", b"start", {POST_HEADER: "1"})[0] == 202
    assert fetch(table, "/api/record", b"wipe!", {POST_HEADER: "1"})[0] == 400
    assert fetch(table, "/api/record", b"x" * 1000, {POST_HEADER: "1"})[0] == 400
    assert fetch(table, "/api/state", b"start", {POST_HEADER: "1"})[0] == 404
    assert taken == [b"start"]
    table.command = lambda c: False
    assert fetch(table, "/api/record", b"stop", {POST_HEADER: "1"})[0] == 503


@pytest.mark.parametrize("table", [{"enabled": False}], indirect=True)
def test_turned_off_leaves_the_radios(table):
    app = App()
    app.handle("esphome/proxy_a/sensor/ble/state", HEARD, False, 100.0)
    app.tick(101.0)
    table.publish(dumps(dict(app.view, broker=True, something_new="C0:FF:EE:00:00:01")))
    table.command = lambda c: pytest.fail("a command got through")
    for path in ("/", "/app.js", "/table.js", "/style.css", "/help.html"):
        assert fetch(table, path)[0] == 200
    status, _, body = fetch(table, "/api/state")
    view = json.loads(body)
    assert status == 200 and view["devices_off"] and view["accounts"]["proxy_a"]["accepted"] == 1
    assert view["radios"]["proxy_a"]["online"]
    assert b"C0:FF:EE" not in body and b"onerror" not in body and "devices" not in view
    assert fetch(table, "/api/record", b"start", {POST_HEADER: "1"})[0] == 404


@pytest.mark.parametrize("table", [{"allow": ["192.0.2.1"]}], indirect=True)
def test_only_allowed_clients(table):
    assert fetch(table, "/")[0] == 403
    assert fetch(table, "/api/state")[0] == 403
    assert fetch(table, "/help.html")[0] == 403          # reached through Home Assistant's login only
    assert fetch(table, "/api/record", b"start", {POST_HEADER: "1"})[0] == 403


def test_view():
    app = App(Settings(mast_headings={"mast1": 30}))
    app.handle("esphome/proxy_a/sensor/ble/state", HEARD, False, 100.0)
    app.tick(101.0)
    view = app.view
    assert view["radios"]["proxy_a"]["online"] and view["north"] == ["mast1"]
    assert view["can_record"] is False and view["recording"] is False
    assert view["devices"][0]["radios"] == {"proxy_a": -70.0}


def test_served_while_running_and_recording_from_the_page(tmp_path):
    """serve() feeds the table and takes its record command, with no broker."""
    table = LiveTable("127.0.0.1", 0)
    app = App(Settings(record_dir=str(tmp_path)))
    seen = []
    started = time.monotonic()

    def stop():
        if time.monotonic() - started > 1.2:
            view = json.loads(fetch(table, "/api/state")[2])
            if not seen:
                seen.append(view)
                assert fetch(table, "/api/record", b"start", {POST_HEADER: "1"})[0] == 202
            elif view["recording"]:
                seen.append(view)
                return True
        return time.monotonic() - started > 6

    mqtt.serve(app, "127.0.0.1:1", stop=stop, table=table)
    assert seen[0]["broker"] is False and seen[0]["can_record"] and not seen[0]["recording"]
    assert seen[-1]["recording"]
    assert len(list(tmp_path.glob("run-*.jsonl.gz"))) == 1
