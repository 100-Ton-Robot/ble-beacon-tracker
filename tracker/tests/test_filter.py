import numpy as np
import pytest

from ble_tracker.heatmap import HeatMaps
from ble_tracker.site import SiteError, parse_site

# two floors of two rooms side by side, the ground floor joined to the upper one in its east room
SITE = {
    "version": 1,
    "areas": [{"name": "ground", "floor": 0, "outline": [[0, 0], [12, 0], [12, 6], [0, 6]]},
              {"name": "upper", "floor": 3, "outline": [[0, 0], [12, 0], [12, 6], [0, 6]]}],
    "radios": [{"name": "a", "type": "proxy", "area": "ground", "x": 0, "y": 0, "z": 1},
               {"name": "b", "type": "proxy", "area": "ground", "x": 12, "y": 6, "z": 1}],
    "zones": [{"name": "west", "area": "ground", "outline": [[0, 0], [5.8, 0], [5.8, 6], [0, 6]]},
              {"name": "east", "area": "ground", "outline": [[6.2, 0], [12, 0], [12, 6], [6.2, 6]], "links": ["up_east"]},
              {"name": "up_west", "area": "upper", "outline": [[0, 0], [5.8, 0], [5.8, 6], [0, 6]]},
              {"name": "up_east", "area": "upper", "outline": [[6.2, 0], [12, 0], [12, 6], [6.2, 6]]}],
}


def reached(links):
    site = dict(SITE, zones=[dict(z, links=links.get(z["name"], [])) for z in SITE["zones"]])
    grid = HeatMaps(parse_site(site)).grid
    m = grid.motion
    cells = np.zeros(grid.shape, bool)
    cells[0][m.member[0, 0]] = True           # start in the west room
    cells = cells.ravel()
    for _ in range(100):
        cells[m.target[cells[m.source]]] = True
    cells = cells.reshape(grid.shape)
    return {z["name"] for i, z in enumerate(site["zones"])
            if cells[0 if z["area"] == "ground" else 1][m.member[0 if z["area"] == "ground" else 1, i]].any()}


def test_only_linked_zones_are_reached():
    assert reached({}) == {"west"}
    assert reached({"west": ["east"]}) == {"west", "east"}
    assert reached({"west": ["east"], "east": ["up_east"]}) == {"west", "east", "up_east"}


def test_a_jump_through_a_wall_is_held_back():
    grid = HeatMaps(parse_site(SITE)).grid
    west = np.where(grid.motion.member[0, 0], 1.0, 1e-3)
    west = np.stack([west, np.full(west.shape, 1e-3)])
    east = np.stack([west[0][:, ::-1], west[1]])
    p = grid.motion.step(None, (west / west.sum()).astype(np.float32), 1)
    p = grid.motion.step(p, (east / east.sum()).astype(np.float32), 1)
    assert p[0][grid.motion.member[0, 0]].sum() > 0.5      # one second of signals doesn't move it
    for _ in range(60):
        p = grid.motion.step(p, (east / east.sum()).astype(np.float32), 1)
    assert p[0][grid.motion.member[0, 1]].sum() > 0.5      # but a minute gets through
    assert p.sum() == pytest.approx(1, abs=1e-5)


@pytest.mark.parametrize("zone, message", [
    ({"name": "ground", "area": "ground", "outline": [[0, 0], [1, 0], [1, 1]]}, "already the name"),
    ({"name": "x", "area": "attic", "outline": [[0, 0], [1, 0], [1, 1]]}, "no area"),
    ({"name": "x", "area": "ground", "outline": [[0, 0], [1, 0]]}, "3 points"),
    ({"name": "x", "area": "ground", "outline": [[0, 0], [1, 0], [1, 1]], "links": ["y"]}, "no zone or area"),
])
def test_bad_zones(zone, message):
    with pytest.raises(SiteError, match=message):
        parse_site(dict(SITE, zones=[zone]))


def test_a_device_that_stays_put(tmp_path):
    site = dict(SITE, devices=[{"address": "aa:bb:cc:dd:ee:ff", "area": "upper", "x": 11, "y": 5, "z": 2}])
    maps = HeatMaps(parse_site(site))
    p = maps.fixed["AA:BB:CC:DD:EE:FF"]
    a, row, column = np.unravel_index(p.argmax(), p.shape)
    assert maps.grid.areas[a] == "upper" and p.sum() == 1
    assert abs(maps.grid.start[0] + column * maps.grid.step[0] - 11) <= maps.grid.step[0]


def test_bad_device():
    for device in ({"address": "x", "area": "ground"}, {"address": "AA:BB:CC:DD:EE:FF", "area": "attic"}):
        with pytest.raises(SiteError):
            parse_site(dict(SITE, devices=[dict(device, x=0, y=0, z=0)]))


def test_a_lower_weight_holds_on_longer():
    from ble_tracker.app import App, Settings
    grid = HeatMaps(parse_site(SITE)).grid
    west = np.where(grid.motion.member[0, 0], 1.0, 1e-3)
    west = np.stack([west, np.full(west.shape, 1e-3)])
    east = np.stack([west[0][:, ::-1], west[1]])
    moved = []
    for weight in (0.05, 1.0):
        grid.motion.weight = weight
        p = (west / west.sum()).astype(np.float32)
        for _ in range(5):
            p = grid.motion.step(p, (east / east.sum()).astype(np.float32), 1)
        moved.append(p[0][grid.motion.member[0, 1]].sum())
    assert moved[0] < moved[1]
