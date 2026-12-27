import gzip
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score  # noqa: E402

SITE = {"version": 1, "areas": [{"name": "ground", "floor": 0.0}],
        "radios": [{"name": f"proxy_{letter}", "type": "proxy", "x": x, "y": y, "z": 1.0}
                   for letter, x, y in (("a", 1, 1), ("b", 11, 1), ("c", 11, 8), ("d", 1, 8), ("e", 4, 4),
                                        ("f", 8, 5))]}


MATERIALS = yaml.safe_load((HERE / "materials.yaml").read_text())
MAP = {"map": {"file": "example_drawing.svg", "units_per_metre": 30, "origin": [0, 270]}}


def building(classes_to_keep=None):
    site = SITE | MAP
    shapes = score.rf_shapes(HERE / "example_drawing.svg")
    if classes_to_keep:
        shapes = [shape for shape in shapes if classes_to_keep in shape[0]]
    return score.Building(shapes, MATERIALS, site, score.Geometry(site))


def loss(built, start, end):
    return built.losses_on_paths(np.array([start], float), np.array(end, float))[:, 0]


def test_shared_wall_counts_once_and_outside_adds():
    walls = building("Wall")
    assert loss(walls, [3, 2, 1], [9, 2, 1])[0] == 4.5          # one shared wall, mean of plaster and drywall
    assert loss(walls, [3, 2, 1], [-2, 2, 1])[0] == 10          # outside wall: 6 + 4


def test_floor_and_block():
    assert loss(building("Floor"), [3, 2, 1], [3, 2, 4])[1] == 6
    assert loss(building("Block"), [4, 4.7, 1], [8, 4.7, 1])[0] == 10     # once, not once a face


def test_path_commands():
    runs = score.path_runs("m 1,1 h 2 v 3 H 1 z M 5 5 L 6 6", "example")
    assert [closed for _, closed in runs] == [True, False]
    assert np.allclose(runs[0][0], [(1, 1), (3, 1), (3, 4), (1, 4)])


def test_locates_hidden_radios_in_open_space(tmp_path):
    positions = score.Geometry(SITE).positions
    steps, lines = [], []
    for number, beacon in enumerate(positions):
        address, start = f"AA:BB:CC:DD:EE:{number:02X}", 1000 + 100 * number
        steps.append({"kind": "beacon", "radio": beacon, "address": address, "start": start, "end": start + 60})
        for listener in positions:
            if listener == beacon:
                continue
            signal = round(-60 - 22 * np.log10(np.linalg.norm(positions[beacon] - positions[listener])))
            for second in range(5):
                lines.append({"t": start + second, "topic": f"esphome/{listener}/sensor/ble/state",
                              "payload": json.dumps({"address": address, "rssi": int(signal)})})
    (tmp_path / "site.yaml").write_text(yaml.safe_dump(SITE))
    (tmp_path / "steps.json").write_text(json.dumps({"steps": steps}))
    with gzip.open(tmp_path / "recording.jsonl.gz", "wt") as recording:
        recording.writelines(json.dumps(line) + "\n" for line in lines)
    subprocess.run([sys.executable, str(HERE / "score.py"), str(tmp_path)], check=True, capture_output=True)
    results = json.loads((tmp_path / "score" / "results.json").read_text())
    assert np.median([entry["error_m"] for entry in results["distance_only"].values()]) < 2.0
