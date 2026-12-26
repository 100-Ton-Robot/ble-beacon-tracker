import pytest

from ble_tracker import recording
from ble_tracker.inputs import Alive, BadMessage, Heard, Named, Online, Parser
from ble_tracker.state import MAX_DEVICES, State
from conftest import TRACKER

P = Parser()
PROXY = "esphome/proxy_a/sensor/ble/state"
GOOD = b'{"timestamp":1,"address":"c0:ff:ee:00:00:01","rssi":-70,"name":"tag"}'


def test_every_sample_message_is_understood():
    state = State()
    for m in recording.read(TRACKER / "sample" / "run.jsonl.gz"):
        events = P.parse(m.topic, m.payload, m.retain)
        state.add(events, m.t)
    assert {r.type for r in state.radios.values()} == {"mast", "proxy"}
    assert len(state.radios) == 6 and len(state.devices) >= 7
    assert state.devices["C0:FF:EE:00:00:01"].tx_1m == -59
    assert state.devices["C0:FF:EE:00:00:03"].name == "sensor_shed"


def test_events():
    assert P.parse(PROXY, GOOD) == [Heard("proxy_a", None, "C0:FF:EE:00:00:01", -70.0, 1, name="tag")]
    assert P.parse("bletracker/mast1/online", b"online", True) == [Online("mast1", None, True)]
    assert P.parse("bletracker/mast1/2/online", b"offline", True) == [Online("mast1", 2, False)]
    assert P.parse("bletracker/mast1/1/rssi", b'{"devs":[]}') == [Alive("mast1", 1)]
    assert P.parse("bletracker/mast1/1/adv/C0FFEE000001", b'{"name":"a\\u0007b"}') == [
        Named("mast1", 1, "C0:FF:EE:00:00:01", "ab")]


def test_proxy_count():
    assert P.parse(PROXY, GOOD[:-1] + b',"n":7}')[0].count == 7
    state = State()
    state.add(P.parse(PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":-60,"n":3}'), 0)
    state.add(P.parse(PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":-80}'), 1)
    [device] = state.devices.values()
    assert state.signals(device, 1) == {("proxy_a", None): (-65.0, 4)}      # weighted by n


def test_name_cut_inside_a_character_keeps_the_reading():
    [heard] = P.parse(PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":-70,"name":"caf\xc3"}')
    assert heard.rssi == -70 and heard.name.startswith("caf")


def test_retained_readings_and_other_topics_are_ignored():
    assert P.parse(PROXY, GOOD, True) == []
    assert P.parse("bletracker/mast1/0/rssi", b"junk", True) == []
    assert P.parse("bletracker/mast1/0/status", b"junk") == []
    assert P.parse("bletracker/mast1/7/rssi", b"junk") == []


@pytest.mark.parametrize("topic, payload", [
    (PROXY, b"{"),
    (PROXY, b"[1]"),
    (PROXY, b"\xff"),
    (PROXY, b"[" * 100000),
    (PROXY, b'{"address":"x","rssi":-70}'),
    (PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":-70,"n":0}'),
    (PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":-70,"n":2.5}'),
    (PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":-70,"n":true}'),
    (PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":NaN}'),
    (PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":"-70"}'),
    ("bletracker/mast1/0/rssi", b'{"devs":[["C0:FF:EE:00:00:01",true]]}'),
    ("bletracker/mast1/0/rssi", b'{"devs":[["C0:FF:EE:00:00:01",true,0,-70,-70,0,null]]}'),
    ("bletracker/mast1/online", b"maybe"),
    (PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":1' + b"0" * 400 + b"}"),
    (PROXY, b'{"address":"C0:FF:EE:00:00:01","rssi":-70,"name":"' + b"x" * 70000 + b'"}'),
])
def test_bad(topic, payload):
    with pytest.raises(BadMessage):
        P.parse(topic, payload)


def test_own_topic_patterns():
    p = Parser("x/{name}", "scan/{name}")
    assert p.parse("scan/hall", GOOD)[0].radio == "hall"
    assert "x/+/+/rssi" in p.subscriptions() and "scan/+" in p.subscriptions()


def test_window_and_expiry():
    state = State(window_s=5, expire_s=60)
    for t, rssi in ((0, -80), (8, -60), (9, -70)):
        state.add([Heard("proxy_a", None, "A", rssi, 1)], t)
    assert state.signals(state.devices["A"], 10) == {("proxy_a", None): (-65.0, 2)}
    state.expire(30)
    assert state.devices["A"].readings == {}
    state.expire(70)
    assert state.devices == {}


def test_flood_is_capped():
    state = State()
    state.add([Heard("p", None, str(i), -70, 1) for i in range(MAX_DEVICES + 5)], 0)
    assert len(state.devices) == MAX_DEVICES and state.dropped == 5
