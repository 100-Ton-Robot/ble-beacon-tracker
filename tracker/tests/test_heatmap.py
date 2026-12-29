import base64
import json
import math

import numpy as np
import pytest

from ble_tracker.addon import OptionsError, settings_from
from ble_tracker.app import App, Settings
from ble_tracker.heatmap import MAX_TABLE_CELLS, Grid, boxes
from ble_tracker.site import load_site

from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "sample" / "site.yaml"
ADDRESS = "C0:FF:EE:00:00:01"
TOPIC = "ble-tracker/heatmap/C0FFEE000001"


def hear(app, now, signals, address=ADDRESS):
    for radio, rssi in signals.items():
        payload = json.dumps({"timestamp": now, "address": address, "rssi": rssi, "n": 3}).encode()
        app.handle(f"esphome/{radio}/sensor/ble/state", payload, False, now)


def maps(app, now):
    return [json.loads(payload) for topic, payload, _ in app.tick(now) if topic == TOPIC]


def table_sum(msg):
    return sum(sum(base64.b64decode(t["cells"])) for t in msg["tables"]) / 255 * msg["peak"]


def cell(msg, table, col, row):
    return table["start"][0] + col * msg["step"][0], table["start"][1] + row * msg["step"][1]


@pytest.fixture
def app():
    return App(Settings(site_file=str(SITE)))


def test_no_site_file_no_heat_maps():
    app = App()
    hear(app, 1.0, {"proxy_a": -60})
    assert [topic for topic, _, _ in app.tick(1.0)] == ["ble-tracker/status", "ble-tracker/devices"]


def test_the_likely_place_is_near_the_radio_that_hears_best(app):
    hear(app, 1.0, {"proxy_a": -55, "proxy_b": -90})
    (msg,) = maps(app, 1.0)
    assert msg["address"] == ADDRESS and msg["calibrated"] is False and msg["random"] is None
    assert msg["radios"] == {"proxy_a": -55, "proxy_b": -90}
    best = None
    for table in msg["tables"]:
        data = base64.b64decode(table["cells"])
        width, height = table["size"]
        assert len(data) == width * height
        if 255 in data:
            best = cell(msg, table, data.index(255) % width, data.index(255) // width)
    proxy_a, proxy_b = (0.3, 0.3), (11.7, 8.7)
    assert math.dist(best, proxy_a) < math.dist(best, proxy_b)
    assert sum(t["size"][0] * t["size"][1] for t in msg["tables"]) <= MAX_TABLE_CELLS
    assert 0 < msg["peak"] <= 1 and msg["outside_cell"] > 0
    assert table_sum(msg) == pytest.approx(0.99, abs=0.05)


def test_sent_on_change_as_a_heartbeat_and_once_when_gone(app):
    hear(app, 1.0, {"proxy_a": -55})
    assert len(maps(app, 1.0)) == 1
    hear(app, 2.0, {"proxy_a": -55})
    assert maps(app, 2.0) == []
    for t in range(3, 32):
        hear(app, float(t), {"proxy_a": -55})
        sent = maps(app, float(t))
        assert len(sent) == (1 if t == 31 else 0), t
    assert maps(app, 40.0) == []
    (gone,) = maps(app, 42.0)
    assert gone == {"v": 1, "ts": 42.0, "address": ADDRESS, "gone": True}
    assert maps(app, 43.0) == []


def test_a_moved_device_gets_a_new_map(app):
    hear(app, 1.0, {"proxy_a": -55, "proxy_b": -90})
    first, = maps(app, 1.0)
    hear(app, 10.0, {"proxy_a": -90, "proxy_b": -55})
    second, = maps(app, 10.0)
    assert second["tables"] != first["tables"]


def test_a_radio_that_is_not_in_the_site_gives_no_map(app):
    hear(app, 1.0, {"somewhere_else": -55})
    assert maps(app, 1.0) == []


def test_the_grid_message_is_retained_and_repeated(app):
    grids = lambda now: [(json.loads(p), retain) for t, p, retain in app.tick(now) if t == "ble-tracker/grid"]
    (grid, retain), = grids(1.0)
    assert retain and grid["areas"] == ["ground", "floor1", "floor2"] and grid["size"][0] > 10
    assert grids(2.0) == []
    assert len(grids(31.0)) == 1


def test_a_wide_spread_is_sent_in_coarser_cells():
    grid = Grid(load_site(SITE), 0.1, -65, 2.2)
    fields = grid.tables(grid.allowed.astype(np.float32) / grid.allowed.sum())
    assert fields["step"][0] > grid.step[0]
    assert sum(t["size"][0] * t["size"][1] for t in fields["tables"]) <= MAX_TABLE_CELLS


def test_the_window_and_the_cell_size():
    site = load_site(SITE)
    ux, uy = abs(site.units[0]), abs(site.units[1])
    window = (-100 / ux, -50 / uy, 200 / ux, 100 / uy)      # 200 x 100 m round everything
    grid = Grid(site, None, -65, 2.2, window)
    assert grid.start[0] - grid.step[0] / 2 == pytest.approx(window[0])
    assert grid.shape[2] * grid.step_m == pytest.approx(200, abs=grid.step_m)
    assert np.prod(grid.shape) == pytest.approx(5000, rel=0.15)
    assert Grid(site, 2.0, -65, 2.2, window).step_m == 2.0
    tiny = Grid(site, None, -65, 2.2, (1000 / ux, 1000 / uy, 1, 1))     # the radios still fit
    assert tiny.start[0] - tiny.step[0] / 2 == pytest.approx(min(r.x for r in site.radios.values()))


def test_the_add_on_reads_the_window():
    s = settings_from({"grid_window": "430 680 1700 670", "grid_step_m": 1})
    assert s.grid_window == (430, 680, 1700, 670) and s.grid_step_m == 1
    assert settings_from({"grid_window": " "}).grid_window is None
    for bad in ("1 2 3", "0 0 -1 5", "a b c d", "0 0 nan 5"):
        with pytest.raises(OptionsError):
            settings_from({"grid_window": bad})


def test_boxes_round_each_patch_without_overlapping():
    mask = np.zeros((6, 8), bool)
    mask[0, 0] = mask[1, 1] = True      # joined at a corner
    mask[4:6, 5:8] = True
    assert sorted(boxes(mask)) == [[0, 2, 0, 2], [4, 6, 5, 8]]
    ring = np.ones((5, 5), bool)
    ring[1:4, 1:4] = False
    ring[2, 2] = True                   # its own patch, inside the ring's box
    assert boxes(ring) == [[0, 5, 0, 5]]


def test_the_add_on_takes_a_site_file_from_share_only():
    assert settings_from({"site_file": "/share/ble-tracker/site.yaml"}).site_file == "/share/ble-tracker/site.yaml"
    assert settings_from({"site_file": ""}).site_file is None
    with pytest.raises(OptionsError):
        settings_from({"site_file": "/share/../etc/passwd"})


def test_more_noise_spreads_the_map():
    def cells_needed(**kw):
        app = App(Settings(site_file=str(SITE), **kw))
        hear(app, 1.0, {"proxy_a": -55, "proxy_b": -75, "proxy_c": -80})
        app.tick(1.0)
        p = app.heatmaps.sent[ADDRESS]["p"]
        return int(np.searchsorted(np.cumsum(np.sort(p, axis=None)[::-1]), 0.9))

    assert App(Settings(site_file=str(SITE))).heatmaps.noise_db == 6
    assert cells_needed(noise_db=15) > cells_needed()
