import csv
import json

import pytest

from ble_tracker import recording
from ble_tracker.sim.__main__ import START, main
from ble_tracker.sim.engine import TRUTH_FIELDS, Walk, run
from ble_tracker.sim.publish import publish
from ble_tracker.sim.scenario import load_scenario
from conftest import TRACKER

SAMPLE = TRACKER / "sample"
SCENARIO = load_scenario(SAMPLE / "scenario.yaml")


def flat(seed=1, duration=12):
    msgs, rows = [], []
    for _, m, r in run(SCENARIO, seed, START, duration):
        msgs += m
        rows += r
    return msgs, rows


def test_same_seed_same_run():
    assert flat(1) == flat(1)
    assert flat(1)[0] != flat(2)[0]


def test_time_order_and_rates():
    msgs, rows = flat()
    assert [m.t for m in msgs] == sorted(m.t for m in msgs)
    assert sum(m.topic == "bletracker/mast1/0/rssi" for m in msgs) == 60   # 12 s at 5 Hz
    assert len(rows) == 24 * len(SCENARIO.devices)                          # 12 s at 2 Hz
    assert {m.topic for m in msgs if m.retain} >= {"bletracker/mast1/online", "bletracker/mast1/2/online"}
    assert not any(m.retain for m in msgs if m.topic.endswith(("/rssi", "/state")))


def test_adverts_sent_once_then_refreshed():
    msgs, _ = flat()
    adverts = [json.loads(m.payload) for m in msgs
               if m.topic == "bletracker/mast1/0/adv/C0FFEE000001"]
    assert [a["refresh"] for a in adverts] == [False, True]
    assert 10 <= (adverts[1]["t"] - adverts[0]["t"]) / 1000 < 12


def test_proxies_send_once_a_second_per_address():
    msgs, _ = flat()
    sent = {}
    for m in msgs:
        if m.topic.startswith("esphome/"):
            d = json.loads(m.payload)
            sent.setdefault((m.topic, d["address"]), []).append((m.t, d["n"]))
    assert sent
    for times in sent.values():
        assert all(b[0] - a[0] > 0.999 for a, b in zip(times, times[1:]))
    assert max(n for times in sent.values() for _, n in times) > 1     # 0.3 s adverts share a second


def test_walk_up_the_stairs():
    stairs = next(d for d in SCENARIO.devices if d.name == "phone_stairs")
    walk = Walk(SCENARIO.site, stairs)
    seen = [walk.at(t / 2) for t in range(int(walk.total * 2))]
    assert {p[2] for p in seen} == {"floor1", "floor2"}
    heights = [p[3] for p in seen]
    assert min(heights) == pytest.approx(1.6) and max(heights) == pytest.approx(4.4)
    assert max(abs(a - b) for a, b in zip(heights, heights[1:])) < 0.6      # no jumping
    assert walk.at(walk.total + 3) == pytest.approx(walk.at(3))


def test_shipped_run_and_truth():
    """Rerun `python3 -m ble_tracker.sim` (tracker/README.md) if this fails after a change to the simulator."""
    shipped = list(recording.read(SAMPLE / "run.jsonl.gz"))
    with open(SAMPLE / "truth.csv", newline="") as f:
        truth = list(csv.DictReader(f))
    assert tuple(truth[0]) == TRUTH_FIELDS
    assert {m.topic for m in shipped} == {m.topic for m in flat(1, None)[0]}
    heard = {json.loads(m.payload)["address"] for m in shipped if m.topic.startswith("esphome/")}
    assert heard <= {r["address"] for r in truth}
    assert sum(a.startswith("40:") for a in heard) >= 4       # addresses changed during the run


def test_command_line_writes_both(tmp_path):
    out, truth = tmp_path / "r.jsonl", tmp_path / "t.csv"
    main([str(SAMPLE / "scenario.yaml"), "--duration", "2", "--out", str(out), "--truth", str(truth)])
    wrote = [(m.topic, m.payload, m.retain) for m in recording.read(out)]
    assert wrote == [(m.topic, m.payload, m.retain) for m in flat(1, 2)[0]]
    assert len(truth.read_text().splitlines()) == 1 + 4 * len(SCENARIO.devices)


class FakeClient:
    def __init__(self):
        self.sent, self.will = [], None

    def will_set(self, topic, payload, retain):
        self.will = (topic, payload, retain)

    def connect(self, host, port):
        self.where = (host, port)

    def publish(self, topic, payload, qos, retain):
        self.sent.append((topic, payload, retain))

        class Info:
            def wait_for_publish(self, timeout):
                pass
        return Info()

    loop_start = loop_stop = disconnect = lambda self: None


def test_publish_leaves_nothing_retained():
    client, rows, slept = FakeClient(), [], []
    publish("broker:1884", None, None, run(SCENARIO, 1, START, 1), rows.extend, client,
            sleep=slept.append, clock=lambda: START)
    assert client.where == ("broker", 1884)
    assert client.will == ("bletracker/mast1/online", b"offline", True)
    assert slept == pytest.approx([0.2, 0.4, 0.6, 0.8, 1.0])
    left = {}
    for topic, payload, retain in client.sent:
        if retain:
            left[topic] = payload
    assert left and set(left.values()) == {b""}
    assert len(rows) == 2 * len(SCENARIO.devices)
