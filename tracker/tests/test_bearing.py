import pytest

from ble_tracker.antenna import Pattern
from ble_tracker.bearing import BearingSolver

SOLVER = BearingSolver()


def readings(az, el, strength=-70, n=20):
    p = Pattern()
    return {s: (strength + p.gain(az - 120 * s, el), n) for s in range(3)}


def off(a, b):
    return abs((a - b + 180) % 360 - 180)


@pytest.mark.parametrize("az", [0, 45, 100, 180, 265, 330])
@pytest.mark.parametrize("el", [-50, -20, 20])
def test_exact_readings_give_the_bearing(az, el):
    b = SOLVER.solve(readings(az, el), (0, 1, 2))
    # Not knowing the elevation can pull the peak a few steps, more close under the mast
    assert off(b.degrees, az) <= 15 and b.sectors == 3
    assert off(b.degrees, az) <= b.spread


def test_strength_does_not_matter():
    assert SOLVER.solve(readings(70, -20, -50)).degrees == SOLVER.solve(readings(70, -20, -75)).degrees


def test_more_adverts_are_surer():
    assert SOLVER.solve(readings(30, -30, n=50)).spread <= SOLVER.solve(readings(30, -30, n=1)).spread


def test_one_sector():
    weak = SOLVER.solve({1: (-92.0, 2)}, (0, 1, 2))
    assert off(weak.degrees, 120) <= 40 and weak.sectors == 1
    # A silent sector says something only when it is working
    assert weak.spread < SOLVER.solve({1: (-92.0, 2)}).spread
    assert SOLVER.solve({}, (0, 1, 2)) is None
