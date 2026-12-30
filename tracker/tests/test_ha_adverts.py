import json

import pytest

from ble_tracker import ha_adverts, ha_names
from ble_tracker.app import App

ADDRESS = "AA:BB:CC:DD:EE:01"
BATTERY = "0000180f-0000-1000-8000-00805f9b34fb"
ADVERT = {"address": ADDRESS, "name": "AA-BB-CC-DD-EE-01", "manufacturer_data": {"76": "0215", "65000": "00"},
          "service_uuids": [BATTERY], "service_data": {BATTERY: "64"}, "tx_power": -127, "raw": "02010"}


def test_only_maker_and_type_are_kept():
    assert ha_adverts.entry(ADVERT) == {"maker": "Apple, Inc.", "type": "Battery Service"}
    assert ha_adverts.entry({"address": ADDRESS}) == {"maker": "", "type": ""}


def test_collect_until_the_time_is_up():
    messages = [{"type": "result", "success": True}, {"type": "event", "event": {"add": [ADVERT]}}, None]
    assert list(ha_adverts.collect(lambda timeout: messages.pop(0))) == [ADDRESS]
    with pytest.raises(ha_adverts.Refused, match="Unauthorized"):
        ha_adverts.collect(lambda timeout: {"type": "result", "success": False, "error": {"message": "Unauthorized"}})


def test_listed_addresses_keep_earlier_finds():
    answers = [{ADDRESS: {"maker": "a"}, "B": {}}, {}, OSError("down"), {}]

    def read(token):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    adverts = ha_adverts.Adverts("t", read=read)
    assert adverts.refresh()
    adverts.listed = frozenset([ADDRESS])
    assert adverts.refresh() and adverts.get(ADDRESS) and not adverts.get("B")
    assert not adverts.refresh() and adverts.get(ADDRESS)
    adverts.listed = frozenset()
    assert adverts.refresh() and not adverts.get(ADDRESS)


def test_on_the_page_only():
    app = App()
    app.adverts = ha_adverts.Adverts("t", read=lambda token: {ADDRESS: ha_adverts.entry(ADVERT)})
    app.names = ha_names.Names("t", lambda token: ha_names.parse(json.dumps(
        [[ADDRESS, "1", "Sensor", "Hall", "Acme", "D1"]])))
    app.adverts.refresh(), app.names.refresh()
    app.handle("esphome/proxy_a/sensor/ble/state",
               json.dumps({"timestamp": 100, "address": ADDRESS, "rssi": -60}).encode(), False, 100.0)
    out = app.tick(100.5)
    shown = app.view["devices"][0]
    assert shown["adv"]["type"] == "Battery Service" and shown["ha_device"] == {"manufacturer": "Acme", "model": "D1"}
    sent = b"".join(payload for _, payload, _ in out)
    assert b"Battery Service" not in sent and b"Acme" not in sent
    assert app.adverts.listed == {ADDRESS}
