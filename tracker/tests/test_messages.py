"""The simulator's messages against the gateway's own expected output (its self-test data)."""
import json
import re

import pytest

from ble_tracker.sim import messages
from conftest import TRACKER

SELFTEST = TRACKER.parent / "gateway" / "components" / "sector_scanner" / "selftest_data.h"


def unescape(c):
    raw = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), c.encode("ascii"))
    return raw.decode("utf-8")


def gateway_messages():
    block = SELFTEST.read_text().split("MESSAGES[] = {")[1]
    return [(unescape(t), unescape(p)) for t, p in re.findall(r'\{"((?:[^"\\]|\\.)*)", "((?:[^"\\]|\\.)*)"\}', block)]


def first(topic_end):
    return next(json.loads(p) for t, p in gateway_messages() if re.search(topic_end, t))


def test_rssi_layout():
    real = first(r"/0/rssi$")
    ours = json.loads(messages.mast_rssi(1, 2, 3, "a1b2c3d4e5f60718",
                                         [("C0:FF:EE:00:00:01", True, 3, -67, -59),
                                          ("C0:FF:EE:00:00:01", True, 3, -60, -59),
                                          ("11:22:33:44:55:66", False, 0, -80, None)]))
    assert list(ours) == list(real)
    assert ours["devs"] == [["C0:FF:EE:00:00:01", True, 3, -63.5, -60, 2, -59],
                            ["11:22:33:44:55:66", False, 0, -80.0, -80, 1, None]]


def test_rssi_bytes():
    assert messages.mast_rssi(1, 2, 3, "c", [("A", True, 3, -67, None)]) == (
        b'{"t":1,"seq":2,"t_ms":3,"tick_ms":200,"chan":0,"load":0,"chip":"c","suspect":false,'
        b'"devs":[["A",true,3,-67.0,-67,1,null]]}')


@pytest.mark.parametrize("total, count, mean", [(-201, 3, -67.0), (-135, 2, -67.5), (-5, 4, -1.3)])
def test_mean_as_gateway(total, count, mean):
    assert messages.mean1(total, count) == mean


def test_adv_fields_in_the_gateway_order():
    real = list(first(r"/0/adv/C0FFEE000001$"))
    # The gateway writes the split-out fields in this order, each only when present
    order = real[:real.index("data") + 1] + ["name", "manufacturerdata", "servicedata", "servicedatauuid",
                                             "txpower", "uuids"]

    def fields(data):
        ours = json.loads(messages.mast_adv("C0:FF:EE:00:00:01", "mast1", 0, "c", 1, -60, True, 3, False, data))
        assert list(ours) == [k for k in order if k in ours]
        return ours

    assert fields(messages.ad_data("tag"))["name"] == "tag"
    assert fields(messages.ad_data(ibeacon=-59))["manufacturerdata"].startswith("4c000215")
    eddystone = fields(messages.ad_data(eddystone=-59))
    assert eddystone["uuids"] == ["0xfeaa"] and eddystone["servicedata"].startswith("00ee")


def test_advert_data_fits():
    assert len(messages.ad_data(ibeacon=-59)) == 30
    assert len(messages.ad_data(eddystone=-59)) == 31
    with pytest.raises(ValueError, match="too long"):
        messages.ad_data("a long name", ibeacon=-59)


def test_proxy_as_esphome():
    assert messages.proxy_state(1770000000.9, "C0:FF:EE:00:00:01", -71, "", 3) == (
        b'{"timestamp":1770000000,"address":"C0:FF:EE:00:00:01","rssi":-71,"name":"","n":3}')


@pytest.mark.parametrize("rssi, median", [([-70], -70), ([-60, -90, -71], -71), ([-70, -71], -71),
                                          ([-72, -70], -71), ([1, 2], 2)])
def test_proxy_median_as_lroundf(rssi, median):
    assert messages.median(rssi) == median
