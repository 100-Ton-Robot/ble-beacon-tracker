import gzip
import json

from ble_tracker import recording
from ble_tracker.app import App, Settings

T = 1770000000.0        # 02:40 UTC


def heard(app, t, address, rssi, radio="proxy_a"):
    payload = json.dumps({"address": address, "rssi": rssi, "n": 3}).encode()
    app.handle(f"esphome/{radio}/sensor/ble/state", payload, False, t)


def recorded(folder):
    out = []
    for path in sorted(folder.glob("run-*")):
        out += [(path.name, m) for m in recording.read(path)]
    return out


def make(tmp_path, **kw):
    return App(Settings(record_dir=str(tmp_path), record_always=True, **kw))


def test_only_devices_that_came_close(tmp_path):
    app = make(tmp_path)
    app.tick(T)
    heard(app, T + 1, "AA:BB:CC:DD:EE:01", -95)     # weak, then close within the minute: kept
    heard(app, T + 1, "AA:BB:CC:DD:EE:02", -86)     # never close
    heard(app, T + 30, "AA:BB:CC:DD:EE:01", -85)
    heard(app, T + 100, "AA:BB:CC:DD:EE:01", -99)   # already known
    app.tick(T + 200)
    app.close()
    got = [(m.t - T, json.loads(m.payload)["rssi"]) for _, m in recorded(tmp_path)]
    assert got == [(1, -95), (30, -85), (100, -99)]


def test_close_after_the_minute_loses_what_came_before(tmp_path):
    app = make(tmp_path)
    app.tick(T)
    heard(app, T + 1, "AA:BB:CC:DD:EE:01", -95)
    app.tick(T + 62)
    heard(app, T + 63, "AA:BB:CC:DD:EE:01", -50)
    app.close()
    assert [m.t - T for _, m in recorded(tmp_path)] == [63]


def test_one_reading_a_second(tmp_path):
    app = make(tmp_path)
    app.tick(T)
    for i in range(50):                             # 5 a second for 10 s, from two radios
        heard(app, T + i / 5, "AA:BB:CC:DD:EE:01", -60)
        heard(app, T + i / 5, "AA:BB:CC:DD:EE:01", -60, "proxy_b")
    app.close()
    assert 20 <= len(recorded(tmp_path)) <= 22


def test_jitter_loses_nothing(tmp_path):
    app = make(tmp_path)
    app.tick(T)
    times = [T + i * 1.05 + (0.3 if i % 2 else 0) for i in range(20)]
    for t in times:
        heard(app, t, "AA:BB:CC:DD:EE:01", -60)
    app.close()
    assert len(recorded(tmp_path)) == 20


def test_mast_buckets_become_one(tmp_path):
    app = make(tmp_path)
    app.tick(T)
    for i, mean in enumerate([-70, -60, -62, -61, -63]):
        rows = [["AA:BB:CC:DD:EE:01", False, 0, mean, mean + 2, 2, None],
                ["AA:BB:CC:DD:EE:02", False, 0, -99, -98, 1, None]]
        app.handle("bletracker/mast1/0/rssi", json.dumps({"devs": rows}).encode(), False, T + i / 5)
    app.tick(T + 2)
    app.close()
    (_, m), = recorded(tmp_path)
    assert json.loads(m.payload)["devs"] == [["AA:BB:CC:DD:EE:01", False, 0, -62, -58, 10, None]]


def test_a_file_per_day(tmp_path):
    app = make(tmp_path, record_keep_days=0)
    midnight = (T // 86400 + 1) * 86400
    app.handle("bletracker/mast1/online", b"online", True, midnight - 100)
    app.tick(midnight - 100)
    heard(app, midnight - 1, "AA:BB:CC:DD:EE:01", -60)
    heard(app, midnight + 1, "AA:BB:CC:DD:EE:01", -60)
    app.tick(midnight + 100)
    app.close()
    files = sorted(tmp_path.glob("run-*"))
    assert len(files) == 2
    for path in files:          # each replays on its own
        assert [m.topic for m in recording.read(path)][0] == "bletracker/mast1/online"
        assert len([m for m in recording.read(path) if "proxy_a" in m.topic]) == 1


def test_a_file_never_closed_is_read_to_the_flush(tmp_path):
    app = make(tmp_path)
    app.tick(T)
    heard(app, T + 1, "AA:BB:CC:DD:EE:01", -60)
    app.tick(T + 100)
    app.recorder.writer.flush()
    path = app.recorder.path
    copy = tmp_path / "cut.jsonl.gz"
    copy.write_bytes(path.read_bytes())             # as a crash would leave it
    assert [m.t for m in recording.read(copy)] == [T + 1]
    app.close()
    with gzip.open(path) as f:
        assert f.read()
