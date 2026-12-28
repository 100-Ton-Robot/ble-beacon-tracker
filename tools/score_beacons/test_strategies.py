import numpy as np
import yaml

import strategies

SITE = {
    "version": 1,
    "units": {"x": 1.0, "y": -1.0, "z": 1.0},
    "origin": {"rotation": 0},
    "areas": [{"name": "ground", "floor": 0.0}],
    "radios": [{"name": name, "type": "proxy", "area": "ground", "x": x, "y": y, "z": 1.0}
               for name, x, y in (("proxy_a", 0, 0), ("proxy_b", 8, 0), ("proxy_c", 0, -8), ("proxy_d", 8, -8))],
}


def make_world(tmp_path):
    path = tmp_path / "site.yaml"
    path.write_text(yaml.safe_dump(SITE))
    return strategies.World(path)


def test_sectors_are_compass_quadrants():
    east = np.array([0, 1, 0, -1, 0.1])
    north = np.array([1, 0, -1, 0, 1])
    assert list(strategies.sector(east, north)) == [0, 1, 2, 3, 0]


def test_one_allowance_matches_the_tracker(tmp_path):
    world = make_world(tmp_path)
    expected, noise = strategies.predict(world, None, None)
    heard, silent = {0: -60.0, 1: -70.0, 2: -72.0}, {3}
    ours = strategies.solve(world, expected, noise, heard, silent, 20)
    theirs = world.grid.solve(heard, silent, 20, strategies.NOISE_DB, strategies.FLOOR_DBM)
    assert np.allclose(ours, theirs, atol=1e-6)


def test_fit_finds_a_listener_that_reads_high(tmp_path):
    world = make_world(tmp_path)
    samples = []
    for x in (1, 3, 5, 7):
        for y in (-1, -4, -7):
            point, _ = world.place(x, y, "ground")
            for name in world.radios:
                path = world.path(name, point)
                signal = -65 - 22 * np.log10(path[0]) + (8 if name == "proxy_b" else 0)
                samples.append((strategies.BEACON, name, signal, path))
    model = strategies.fit(world, samples, {"offsets"})
    offsets = dict(zip(world.radios, model["offset"]))
    assert offsets["proxy_b"] - offsets["proxy_a"] > 6
