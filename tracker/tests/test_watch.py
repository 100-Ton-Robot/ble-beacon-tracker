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


def test_clock_off_is_counted_and_logged(caplog):
    app = App()
    with caplog.at_level(logging.WARNING):
        for off in (30, -400, 8, 3):
            send(app, T, timestamp=int(T) + off)
        app.tick(T)
    assert app.status(T)["clock_off"] == {"proxy_a": [3, -400.0]}
    assert lines(caplog, "rejected") == [
        "rejected 3 messages: 'proxy_a' timestamp too far from our clock: 3 (up to -400 s)"]
    assert len(app.devices(T)["devices"]) == 1      # the one 3 s off


def test_clock_limit_is_a_setting():
    app = App(Settings(max_clock_skew_s=60))
    send(app, T, timestamp=int(T) + 30)
    assert app.status(T)["clock_off"] == {} and app.bad == 0


def test_account_for_each_radio():
    app = App()
    for off in (-1, 3, -40):
        send(app, T, timestamp=int(T) + off, name="a\nb" if off == 3 else "")
    app.handle(PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":-60}', False, T + 2)
    app.handle(PROXY, b"junk", False, T + 5)
    app.handle("bletracker/mast1/0/rssi", b'{"devs":[]}', False, T + 5)
    app.tick(T + 6)
    a = app.view["accounts"]["proxy_a"]
    assert (a["accepted"], a["refused"], a["flagged"], a["clock_refused"], a["untimed"]) == (3, 2, 1, 1, 1)
    assert a["offset"] == {"last": -40.0, "min": -40.0, "mean": -12.7, "max": 3.0}
    assert a["reasons"] == {"timestamp too far from our clock": 1, "not JSON": 1}
    assert a["last_accepted"] == T + 2 and a["last_refused"] == T + 5 and a["last_reason"] == "not JSON"
    mast = app.view["accounts"]["mast1"]
    assert mast["accepted"] == 1 and mast["untimed"] == 0 and mast["offset"]["mean"] is None


def test_offsets_over_the_last_minute():
    app = App()
    send(app, T, timestamp=int(T) - 4)
    send(app, T + 30, timestamp=int(T) + 32)
    send(app, T + 30.5, timestamp=int(T) + 30)

    def offset(t):
        return app.watch.accounts["proxy_a"].report(t)["offset"]

    assert offset(T + 31) == {"last": -0.5, "min": -4.0, "mean": -0.8, "max": 2.0}
    assert offset(T + 61) == {"last": -0.5, "min": -0.5, "mean": 0.8, "max": 2.0}
    assert offset(T + 200) == {"last": -0.5, "min": None, "mean": None, "max": None}
    for i in range(5000):
        send(app, T + 300 + i / 100)
    assert len(app.watch.accounts["proxy_a"].recent) <= 60
