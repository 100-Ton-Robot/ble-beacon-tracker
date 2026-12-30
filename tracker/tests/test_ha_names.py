import json

from ble_tracker import ha_names
from ble_tracker.app import App

ANSWER = json.dumps([["aa:bb:cc:dd:ee:01", "0123abc", "Door sensor", "Hall", "Acme", "D1"],
                     ["AA:BB:CC:DD:EE:02", "4", None, None, None, None]])


def test_parse():
    assert ha_names.parse(ANSWER)["AA:BB:CC:DD:EE:01"] == {
        "device_id": "0123abc", "name": "Door sensor", "area": "Hall", "manufacturer": "Acme", "model": "D1"}
    assert ha_names.parse(ANSWER)["AA:BB:CC:DD:EE:02"]["name"] == ""


def test_a_failed_read_keeps_the_last():
    answers = [ha_names.parse(ANSWER), OSError("down")]

    def read(token):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    names = ha_names.Names("t", read)
    assert names.refresh() and not names.refresh()
    assert names.get("AA:BB:CC:DD:EE:01")["name"] == "Door sensor"


def test_named_in_the_devices_message():
    app = App()
    app.names = ha_names.Names("t", lambda token: ha_names.parse(ANSWER))
    app.names.refresh()
    for address in ("AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:09"):
        app.handle("esphome/proxy_a/sensor/ble/state", json.dumps({"timestamp": 100, "address": address, "rssi": -60}).encode(),
                   False, 100.0)
    one, other = app.devices(100.5)["devices"]
    assert one["ha"] == {"device_id": "0123abc", "name": "Door sensor", "area": "Hall"} and "ha" not in other
