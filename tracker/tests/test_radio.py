import dataclasses
import math
import random

import pytest

from ble_tracker.antenna import PATTERN, Pattern
from ble_tracker.sim.radio import Model, Slab, World
from ble_tracker.site import load_site
from conftest import TRACKER

SITE = load_site(TRACKER / "sample" / "site.yaml")
QUIET = Model(fading_db=0, room_db=0, shadow_db=0, miss_mast=0, miss_proxy=0)


def test_pattern_is_the_rf_model_one():
    source = TRACKER.parent / "rf_model" / "out" / "rev3_d15_copper_gusset" / "pattern.csv"
    assert PATTERN.read_text() == source.read_text()


def test_pattern_front_and_back():
    p = Pattern()
    assert p.gain(0, -30) - p.gain(180, -30) > 10
    assert p.gain(362.5, -30) == pytest.approx(p.gain(2.5, -30))
    assert p.gain(357.5, 0) == pytest.approx((p.gain(355, 0) + p.gain(0, 0)) / 2)


def test_facing_sector_is_strongest():
    world = World(SITE, QUIET)
    x, y, z = SITE.radio_position("mast1")
    for sector in range(3):
        bearing = math.radians(SITE.radios["mast1"].heading + 120 * sector)
        p = (x + 3 * math.sin(bearing), y + 3 * math.cos(bearing), z - 1.4)
        heard = [world.mean_rssi("mast1", s, -59, p) for s in range(3)]
        assert heard.index(max(heard)) == sector


def test_distance_and_floor():
    quiet = World(SITE, QUIET)
    x, y, z = SITE.radio_position("proxy_a")
    near, far = (quiet.mean_rssi("proxy_a", None, -59, (x + d, y, z)) for d in (1, 10))
    assert (near, far) == pytest.approx((-59, -81))
    slab = Slab(z + 1, 12, ((-50, -50), (50, -50), (50, 50), (-50, 50)))
    floored = World(SITE, QUIET, [slab])
    assert quiet.mean_rssi("proxy_a", None, -59, (x, y, z + 2)) - \
        floored.mean_rssi("proxy_a", None, -59, (x, y, z + 2)) == pytest.approx(12)


def test_places_are_fixed_and_seeded():
    a, b, c = (World(SITE, Model(), seed=s) for s in (1, 1, 2))
    p = (3.0, 2.0, 1.6)
    assert a.mean_rssi("proxy_a", None, -59, p) == b.mean_rssi("proxy_a", None, -59, p)
    assert a.mean_rssi("proxy_a", None, -59, p) != c.mean_rssi("proxy_a", None, -59, p)


def test_weak_and_missed():
    world = World(SITE, QUIET)
    rng = random.Random(1)
    assert world.hear("proxy_a", None, -120, rng) is None
    assert world.hear("proxy_a", None, -60.4, rng) == -60
    deaf = World(SITE, dataclasses.replace(QUIET, miss_proxy=1.0))
    assert deaf.hear("proxy_a", None, -40, rng) is None
