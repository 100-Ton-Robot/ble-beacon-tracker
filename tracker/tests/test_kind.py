import json

from ble_tracker.app import App
from ble_tracker.kind import Kinds, by_address


def test_by_address():
    assert by_address("B0:00:00:00:00:01", False) == "public"
    assert by_address("C2:00:00:00:00:01", True) == "static"
    assert by_address("4A:00:00:00:00:01", True) == "private"
    assert by_address("12:00:00:00:00:01", True) == "non-resolvable"
    assert by_address("4A:00:00:00:00:01", None) == "likely private"
    assert by_address("B0:00:00:00:00:01", None) == "unknown"


def test_heard_long_enough_is_fixed():
    kinds = Kinds()
    assert kinds.of("4A:00:00:00:00:01", True, 0.0) == "private"
    assert kinds.of("4A:00:00:00:00:01", True, 2400.0) == "fixed (seen 40 min)"
    kinds.forget(2400.0 + 3601)
    assert kinds.of("4A:00:00:00:00:01", True, 7000.0) == "private"


def test_the_proxy_says():
    app = App()
    app.handle("esphome/proxy_a/sensor/ble/state",
               json.dumps({"timestamp": 100, "address": "AA:BB:CC:DD:EE:01", "rssi": -60, "random": False}).encode(), False, 100.0)
    assert app.devices(100.5)["devices"][0]["kind"] == "public"
