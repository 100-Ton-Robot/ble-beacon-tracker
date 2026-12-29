import json
import logging

from ble_tracker import recording, watch
from ble_tracker.app import App, Settings

T = 1770000000.0        # 02:40 UTC
PROXY = "esphome/proxy_a/sensor/ble/state"


def send(app, t, address="C0:FF:EE:00:00:01", **fields):
    payload = json.dumps(dict({"timestamp": int(t), "address": address, "rssi": -60}, **fields)).encode()
    app.handle(PROXY, payload, False, t)


def lines(caplog, start):
    return [r.getMessage() for r in caplog.records if r.name == watch.__name__ and r.getMessage().startswith(start)]


def test_flagged_once_a_day_and_shown(caplog):
    app = App()
    with caplog.at_level(logging.WARNING):
        send(app, T, name="a\nb", f=1)
        send(app, T + 1, name="a\nb")
        assert len(lines(caplog, "flagged")) == 1
        send(app, T + 86400, name="a\nb")
        assert len(lines(caplog, "flagged")) == 2
    first = lines(caplog, "flagged")[0]
    assert "C0:FF:EE:00:00:01 from proxy_a, flags 5, name 'ab'" in first and "\n" not in first
    [device] = app.devices(T + 86400)["devices"]
    assert device["flags"] == 5


def test_unflagged_device_has_no_flags_field():
    app = App()
    send(app, T)
    assert "flags" not in app.devices(T)["devices"][0]


def test_rejected_counted_by_radio_and_logged_hourly(caplog):
    app = App()
    with caplog.at_level(logging.WARNING):
        for i in range(500):
            app.handle(PROXY, b"secret junk", False, T)
        app.tick(T)
        app.handle(PROXY, b"secret junk", False, T + 1)
        app.tick(T + 2)
        assert lines(caplog, "rejected") == ["rejected 500 messages: 'proxy_a' not JSON: 500"]
        app.tick(T + 3601)
    assert lines(caplog, "rejected")[1] == "rejected 1 messages: 'proxy_a' not JSON: 1"
    assert "secret" not in caplog.text
    status = app.status(T + 3601)
    assert status["rejected"] == {"proxy_a": 501} and status["bad_messages"] == 501
    assert status["radios"] == {}


def test_daily_cap(caplog):
    app = App()
    with caplog.at_level(logging.WARNING):
        for i in range(3000):
            send(app, T, "C0:FF:EE:00:%02X:%02X" % divmod(i, 256), f=1)
    assert len(lines(caplog, "flagged")) == watch.LINES_MAX
    assert len(lines(caplog, "no more")) == 1
    assert len(app.watch.told) == watch.LINES_MAX


def test_flood_of_radio_names_is_bounded():
    app = App()
    for i in range(5000):
        app.handle(f"esphome/r{i}/sensor/ble/state", b"x", False, T)
    assert len(app.watch.rejected) == 200 and len(app.watch.waiting) == watch.REASONS_MAX


def test_few_rejected_messages_are_recorded(tmp_path):
    app = App(Settings(record_dir=str(tmp_path), record_always=True))
    app.tick(T)
    app.handle(PROXY, b"x" * 5000, False, T)
    for i in range(500):
        app.handle(PROXY, b"junk", False, T + 1)
    app.close()
    got = [m.payload for p in sorted(tmp_path.glob("run-*")) for m in recording.read(p)]
    assert got == [b"junk"] * 100
