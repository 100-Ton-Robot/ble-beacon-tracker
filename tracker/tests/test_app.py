import json
import os

from ble_tracker import evaluate, recording
from ble_tracker.inputs import Alive, Heard
from ble_tracker.state import State
from ble_tracker.__main__ import main, replay
from ble_tracker.app import App, Settings
from ble_tracker.site import load_site
from conftest import TRACKER

SAMPLE = TRACKER / "sample"
PROXY = "esphome/proxy_a/sensor/ble/state"
HEARD = b'{"timestamp":100,"address":"C0:FF:EE:00:00:01","rssi":-70,"name":"tag"}'


def reports(**settings):
    return list(replay(App(Settings(**settings)), SAMPLE / "run.jsonl.gz"))


def test_sample_run():
    out = reports()
    assert len(out) in (90, 91)
    last = {d["address"]: d for d in out[40]["devices"]}
    kitchen = last["C0:FF:EE:00:00:01"]
    assert kitchen["masts"]["mast1"]["from"] == "sector0"
    assert {"mast1/0", "proxy_a"} <= set(kitchen["radios"])


def test_bearing_error_on_the_sample():
    """A guard against the bearing getting worse. The sim uses the solver's own antenna pattern, so this
    is better than a real mast will do."""
    site = load_site(SAMPLE / "site.yaml")
    errors = evaluate.bearing_errors(site, evaluate.load_truth(SAMPLE / "truth.csv"),
                                     reports(mast_headings={"mast1": site.radios["mast1"].heading}))
    values = sorted(e for e, _ in errors)
    assert len(values) > 400
    assert values[len(values) // 2] < 25
    assert sum(c for _, c in errors) / len(errors) > 0.8


def test_status_and_bad_messages():
    app = App()
    app.handle(PROXY, HEARD, False, 100.0)
    app.handle(PROXY, b"junk", False, 100.5)
    status, devices = app.tick(101.0)
    assert status[0] == "ble-tracker/status" and status[2] and not devices[2]
    s = json.loads(status[1])
    assert s["radios"] == {"proxy_a": {"type": "proxy", "online": True, "rate": 0.1}}
    assert s["bad_messages"] == 1 and s["recording"] is False
    assert json.loads(devices[1])["devices"][0]["masts"] == {}
    assert json.loads(app.offline()[1])["online"] is False


def test_record_start_stop_and_replay(tmp_path):
    app = App(Settings(record_dir=str(tmp_path)))
    app.handle("ble-tracker/record", b"start", True, 99.0)        # retained: ignored
    app.handle(PROXY, HEARD, False, 99.5)
    app.handle("ble-tracker/record", b"start", False, 100.0)
    app.handle(PROXY, HEARD, False, 101.0)
    app.handle("other/topic", b"x", False, 101.5)
    app.handle(PROXY, b"junk", False, 102.0)
    assert app.status(102.0)["recording"]
    app.handle("ble-tracker/record", b"stop", False, 103.0)
    app.handle(PROXY, HEARD, False, 104.0)
    [path] = tmp_path.iterdir()
    assert [(m.t, m.payload) for m in recording.read(path)] == [(101.0, HEARD), (102.0, b"junk")]
    assert list(replay(App(), path))[-1]["devices"][0]["name"] == "tag"


def test_old_recordings_are_deleted(tmp_path):
    old, other = tmp_path / "run-19700101-000000.jsonl.gz", tmp_path / "mine.jsonl.gz"
    for path in (old, other):
        path.write_bytes(b"x")
        os.utime(path, (0, 0))
    app = App(Settings(record_dir=str(tmp_path), record_keep_days=1))
    app.handle("ble-tracker/record", b"start", False, 10 * 86400)
    app.close()
    assert not old.exists() and other.exists()


def test_command_line(capsys):
    main(["replay", str(SAMPLE / "run.jsonl.gz"), "--site", str(SAMPLE / "site.yaml"),
          "--truth", str(SAMPLE / "truth.csv")])
    assert "median error" in capsys.readouterr().out


def test_bearing_is_only_worked_out_again_when_the_signal_moves():
    app, calls = App(), []
    solve = app.solver.solve
    app.solver.solve = lambda *a: calls.append(a) or solve(*a)

    def at(now, rssi):
        app.state = State()
        app.state.add([Alive("mast1", s) for s in range(3)] + [Heard("mast1", 0, "AA:00:00:00:00:01", rssi, 1)], now)
        return app.devices(now)["devices"][0]["masts"]["mast1"]

    first = at(100.0, -60.0)
    assert at(101.0, -60.8) == first and len(calls) == 1
    at(102.0, -61.6)                    # 1.6 dB from what was solved, though 0.8 from the last
    assert len(calls) == 2
