#!/usr/bin/env python3
"""Score a beacon run: hide each radio that beaconed in turn and locate it from the others.

Usage: score.py RUN_FOLDER [--drawing plan.svg] [--materials materials.yaml] [--settings settings.yaml] [--out FOLDER]
See README.md beside this file for the run folder, the drawing's classes and the materials file.

Methods compared:
  strongest_radio   position of the radio that heard the beacon best
  distance_only     signal falls with distance, no walls
  walls             plus the walls, blocks and floors of the drawing
  walls_silent      plus the evidence of radios that did not hear the beacon
"""
import argparse
import collections
import gzip
import json
import math
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import yaml

SAME_WALL_METRES = 0.35     # crossings of one group closer than this along a path are one wall
MODELS = ("distance_only", "walls", "walls_silent")
METHODS = ("strongest_radio",) + MODELS
SVG = "http://www.w3.org/2000/svg"
INKSCAPE_LABEL = "{http://www.inkscape.org/namespaces/inkscape}label"


# ---------- inputs ----------

def load_run(folder, minimum_samples):
    """The site, the median signal for each (beacon, listener) pair, and every pair heard at all."""
    site = yaml.safe_load((folder / "site.yaml").read_text())
    steps = [step for step in json.loads((folder / "steps.json").read_text())["steps"] if step["kind"] == "beacon"]
    radios = {radio["name"] for radio in site["radios"]}
    samples = collections.defaultdict(list)
    with gzip.open(folder / "recording.jsonl.gz", "rt") as recording:
        for line in recording:
            message = json.loads(line)
            if "topic" not in message or not message["topic"].startswith("esphome/"):
                continue
            listener = message["topic"].split("/")[1]
            payload = json.loads(message["payload"])
            for step in steps:
                if step["start"] <= message["t"] <= step["end"] and payload["address"] == step["address"]:
                    samples[(step["radio"], listener)].append(payload["rssi"])
    medians = {pair: float(np.median(values)) for pair, values in samples.items()
               if pair[0] != pair[1] and pair[0] in radios and pair[1] in radios and len(values) >= minimum_samples}
    return site, medians, set(samples)


class Geometry:
    """Site coordinates to metres."""

    def __init__(self, site):
        units = site.get("units", {})
        self.scale = np.array([units.get("x", 1.0), units.get("y", 1.0), units.get("z", 1.0)])
        floors = {area["name"]: area["floor"] for area in site["areas"]}
        only = site["areas"][0]["name"]
        self.area_of = {radio["name"]: radio.get("area", only) for radio in site["radios"]}
        self.positions = {radio["name"]: np.array([radio["x"], radio["y"], floors[self.area_of[radio["name"]]]
                                                   + radio["z"]]) * self.scale for radio in site["radios"]}

    def points(self, points):
        return np.array(points, dtype=float) * self.scale[:2]


# ---------- the drawing ----------

def transform_matrix(text):
    """The 3x3 matrix of an SVG transform attribute."""
    result = np.eye(3)
    for name, numbers in re.findall(r"([a-zA-Z]+)\s*\(([^)]*)\)", text or ""):
        v = [float(n) for n in re.split(r"[\s,]+", numbers.strip())]
        step = np.eye(3)
        if name == "matrix":
            step[:2] = np.array(v).reshape(3, 2).T
        elif name == "translate":
            step[:2, 2] = v[0], v[1] if len(v) > 1 else 0
        elif name == "scale":
            step[0, 0], step[1, 1] = v[0], v[-1]
        elif name == "rotate":
            angle = math.radians(v[0])
            step[:2, :2] = [[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]]
            if len(v) == 3:
                centre = np.array(v[1:])
                step[:2, 2] = centre - step[:2, :2] @ centre
        else:
            raise SystemExit(f"score: transform '{name}' is not supported")
        result = result @ step
    return result


def path_runs(data, shape_id):
    """(points, closed) for each run of a path made of straight lines."""
    runs, points, command = [], [], None
    current = np.zeros(2)
    tokens = re.findall(r"[A-Za-z]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", data)
    i = 0
    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command in "Zz":
                runs.append((points, True))
                current, points = points[0], []
                continue
        if command is None or command not in "MmLlHhVv":
            raise SystemExit(f"score: shape '{shape_id}' has a '{command}' path command; straight lines only")
        relative = command.islower()
        if command in "HhVv":
            axis = 0 if command in "Hh" else 1
            target = current.copy()
            target[axis] = float(tokens[i]) + (current[axis] if relative else 0)
            i += 1
        else:
            target = np.array([float(tokens[i]), float(tokens[i + 1])]) + (current if relative else 0)
            i += 2
        if command in "Mm":
            if points:
                runs.append((points, False))
            points = [target]
            command = "l" if relative else "L"
        else:
            if not points:
                points = [current]
            points.append(target)
        current = target
    if points:
        runs.append((points, False))
    return runs


def shape_runs(element, matrix):
    tag, get = element.tag.split("}")[-1], lambda name: float(element.get(name, 0))
    if tag == "path":
        runs = path_runs(element.get("d", ""), element.get("id"))
    elif tag == "rect":
        x, y, w, h = get("x"), get("y"), get("width"), get("height")
        runs = [([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)]
    elif tag in ("polygon", "polyline"):
        numbers = [float(n) for n in re.split(r"[\s,]+", element.get("points", "").strip())]
        runs = [(list(zip(numbers[0::2], numbers[1::2])), tag == "polygon")]
    elif tag == "line":
        runs = [([(get("x1"), get("y1")), (get("x2"), get("y2"))], False)]
    else:
        return []
    return [(np.array([(matrix @ [p[0], p[1], 1])[:2] for p in points]), closed) for points, closed in runs]


def rf_shapes(drawing):
    """(classes, points in drawing units, closed) for every classed shape in the layer named RF."""
    found = []

    def walk(element, matrix, in_layer):
        matrix = matrix @ transform_matrix(element.get("transform"))
        in_layer = in_layer or element.get(INKSCAPE_LABEL) == "RF"
        classes = set(element.get("class", "").split())
        if in_layer and classes & {"Wall", "Floor", "Block"}:
            found.extend((classes, points, closed) for points, closed in shape_runs(element, matrix))
        for child in element:
            walk(child, matrix, in_layer)

    walk(ET.parse(drawing).getroot(), np.eye(3), False)
    if not found:
        raise SystemExit(f"score: no Wall, Floor or Block shapes in a layer named RF in {drawing}")
    return found


# ---------- walls ----------

def inside(x, y, polygon):
    result = np.zeros(x.shape, bool)
    for (x1, y1), (x2, y2) in zip(polygon, np.roll(polygon, -1, 0)):
        if y1 != y2:
            result ^= ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
    return result


def crossings(starts, end, wall_panels):
    """For each panel and path start -> end, how far along (0..1) the path passes through; nan = it does not."""
    result = np.full((len(wall_panels), len(starts)), np.nan)
    direction = end[:2] - starts[:, :2]
    for number, (a, b, bottom, top) in enumerate(wall_panels):
        edge = b - a
        denominator = direction[:, 0] * edge[1] - direction[:, 1] * edge[0]
        denominator = np.where(np.abs(denominator) < 1e-9, np.nan, denominator)
        offset = a - starts[:, :2]
        along_path = (offset[:, 0] * edge[1] - offset[:, 1] * edge[0]) / denominator
        along_edge = (offset[:, 0] * direction[:, 1] - offset[:, 1] * direction[:, 0]) / denominator
        height = starts[:, 2] + along_path * (end[2] - starts[:, 2])
        hit = ((along_path > 0.01) & (along_path < 0.99) & (along_edge >= 0) & (along_edge <= 1)
               & (height >= bottom) & (height < top))
        result[number] = np.where(hit, along_path, np.nan)
    return result


class Building:
    """Walls, blocks and floors: what each shape is from its classes, the numbers from the materials file."""

    def __init__(self, shapes, materials, site, geometry):
        self.default_wall_loss = materials.get("default_wall_loss", 6)
        outside_extra = materials.get("outside_extra", 4)
        mapping = site.get("map")
        if shapes and not mapping:
            raise SystemExit("score: the site file needs a map section to use a drawing")

        def metres(points):
            return np.column_stack([points[:, 0] - mapping["origin"][0],
                                    mapping["origin"][1] - points[:, 1]]) / mapping["units_per_metre"]

        wall_panels, losses, extras = [], [], []
        self.blocks, self.floors = [], []
        for classes, points, closed in shapes:
            points = metres(points)
            levels = sorted(c for c in classes if c.startswith("Level_"))
            material = [materials["materials"][c] for c in classes if c.startswith("Material_")]
            heights = [np.array(materials["levels"][level]) * geometry.scale[2] for level in levels]
            if not levels:
                raise SystemExit(f"score: a shape with classes {sorted(classes)} has no Level_ class")
            if "Floor" in classes:
                for bottom, _ in heights:
                    self.floors.append((bottom, material[0], points))
                continue
            count = len(points) if closed else len(points) - 1
            for bottom, top in heights:
                new = [(points[i], points[(i + 1) % len(points)], bottom, top) for i in range(count)]
                if "Block" in classes:
                    self.blocks.append((new, material[0]))
                else:
                    wall_panels += new
                    losses += [material[0] if material else -1] * count     # -1: only marks an outside face
                    extras += [outside_extra if "Outside" in classes else 0] * count
        self.walls = (wall_panels, np.array(losses, float), np.array(extras, float))

    def wall_loss(self, starts, end):
        """Walls lying on top of each other are one wall: mean material loss, plus the outside extra."""
        wall_panels, losses, extras = self.walls
        along = crossings(starts, end, wall_panels)
        ordered = np.where(np.isnan(along), np.inf, along)
        order = np.argsort(ordered, 0)
        ordered = np.take_along_axis(ordered, order, 0)
        finite = np.isfinite(ordered)
        length = np.linalg.norm(starts - end, axis=1)
        with np.errstate(invalid="ignore"):
            new_wall = np.r_[finite[:1], finite[1:] & ((ordered[1:] - ordered[:-1]) * length > SAME_WALL_METRES)]
        wall_number = np.cumsum(new_wall, 0) - 1
        losses, extras = losses[order], extras[order]
        total = np.zeros(len(starts))
        for number in range(len(wall_panels)):
            members = finite & (wall_number == number)
            if not members.any():
                break
            own = members & (losses >= 0)
            count = own.sum(0)
            material = np.where(count > 0, (np.maximum(losses, 0) * own).sum(0) / np.maximum(count, 1),
                                self.default_wall_loss)
            total += np.where(members.any(0), material + np.where(members, extras, 0).max(0), 0)
        return total

    def losses_on_paths(self, starts, end, chunk=4000):
        """Array [wall loss, floor loss] in dB for the straight path from every start to end."""
        if len(starts) > chunk:
            return np.concatenate([self.losses_on_paths(starts[i:i + chunk], end)
                                   for i in range(0, len(starts), chunk)], 1)
        walls = self.wall_loss(starts, end) if self.walls[0] else np.zeros(len(starts))
        for block_panels, loss in self.blocks:
            walls += loss * (~np.isnan(crossings(starts, end, block_panels))).any(0)
        floors = np.zeros(len(starts))
        for height, loss, outline in self.floors:
            with np.errstate(divide="ignore", invalid="ignore"):
                along = (height - starts[:, 2]) / (end[2] - starts[:, 2])
            crosses = (along > 0) & (along < 1)
            along = np.where(crosses, along, 0)
            crosses = crosses & inside(starts[:, 0] + along * (end[0] - starts[:, 0]),
                                       starts[:, 1] + along * (end[1] - starts[:, 1]), outline)
            floors += loss * crosses
        return np.stack([walls, floors])


# ---------- fit and solve ----------

def fit(medians, positions, pair_losses, settings, use_walls):
    """Least squares with priors: signal = constant - 10 n log10(distance) + transmit + receive - losses."""
    names = sorted(positions)
    index = {name: number for number, name in enumerate(names)}
    radios = len(names)
    size = 4 + 2 * radios           # constant, exponent, offsets, wall scale, floor scale
    noise = settings["noise_db"]
    rows, targets = [], []
    for (beacon, listener), signal in medians.items():
        row = np.zeros(size)
        row[0] = 1
        row[1] = -10 * np.log10(max(np.linalg.norm(positions[beacon] - positions[listener]), 0.5))
        row[2 + index[beacon]] = 1
        row[2 + radios + index[listener]] = 1
        if use_walls:
            row[2 + 2 * radios:] = -pair_losses[(beacon, listener)]
        rows.append(row / noise)
        targets.append(signal / noise)

    def prior(column, mean, spread):
        row = np.zeros(size)
        row[column] = 1 / spread
        rows.append(row)
        targets.append(mean / spread)

    for column in range(2, 2 + 2 * radios):
        prior(column, 0, settings["radio_offset_spread_db"])
    prior(1, settings["path_loss_exponent"]["prior"], settings["path_loss_exponent"]["spread"])
    prior(2 + 2 * radios, 1, settings["loss_scale_spread"])
    prior(3 + 2 * radios, 1, settings["loss_scale_spread"])
    matrix, targets = np.array(rows), np.array(targets)
    solution = np.linalg.lstsq(matrix, targets, rcond=None)[0]
    residual = (targets[:len(medians)] - matrix[:len(medians)] @ solution) * noise
    return {"constant": solution[0], "exponent": solution[1],
            "receive": {name: solution[2 + radios + number] for name, number in index.items()},
            "scales": np.maximum(solution[2 + 2 * radios:], 0),
            "noise": float(np.sqrt(np.mean(residual ** 2)))}


def score(settings, site, medians, heard_at_all, geometry, building):
    solve = settings["solve"]
    positions = geometry.positions
    every = np.array(list(positions.values()))
    low, high = every.min(0) - solve["margin_m"], every.max(0) + solve["margin_m"]
    x, y = np.meshgrid(np.arange(low[0], high[0], solve["grid_step_m"]), np.arange(low[1], high[1], solve["grid_step_m"]))
    areas = site["areas"]
    carry = site.get("carry_height", 1.0)       # metres above each floor
    grids = [np.stack([x.ravel(), y.ravel(), np.full(x.size, area["floor"] * geometry.scale[2] + carry)], 1)
             for area in areas]
    cache = {}

    def losses_from_grid(area_number, radio):
        if (area_number, radio) not in cache:
            cache[(area_number, radio)] = building.losses_on_paths(grids[area_number], positions[radio])
        return cache[(area_number, radio)]

    pair_losses = {(beacon, listener): building.losses_on_paths(positions[beacon][None], positions[listener])[:, 0]
                   for beacon, listener in medians}
    detection_floor = math.floor(min(medians.values())) - 1
    erf = np.vectorize(math.erf, otypes=[float])
    results = collections.defaultdict(dict)

    for hidden in sorted({beacon for beacon, _ in medians}):
        training = {pair: signal for pair, signal in medians.items() if hidden not in pair}
        heard = {listener: signal for (beacon, listener), signal in medians.items() if beacon == hidden}
        silent = [radio for radio in positions
                  if radio != hidden and radio not in heard and (hidden, radio) not in heard_at_all]

        def record(method, point, area_name):
            results[method][hidden] = {
                "x": float(point[0] / geometry.scale[0]), "y": float(point[1] / geometry.scale[1]), "area": area_name,
                "error_m": float(np.linalg.norm(point[:2] - positions[hidden][:2])),
                "real_area": geometry.area_of[hidden]}

        best = max(heard, key=heard.get)
        record("strongest_radio", positions[best], geometry.area_of[best])
        for method in MODELS:
            model = fit(training, positions, pair_losses, settings["fit"], use_walls=method != "distance_only")
            noise = max(model["noise"], solve["minimum_noise_db"])
            strength_spread = solve["unknown_strength_spread_db"]
            layers = []
            for area_number, area in enumerate(areas):
                def predicted(radio):
                    value = (model["constant"] - 10 * model["exponent"] * np.log10(np.maximum(
                        np.linalg.norm(grids[area_number] - positions[radio], axis=1), 0.5)) + model["receive"][radio])
                    if method == "distance_only":
                        return value
                    return value - model["scales"] @ losses_from_grid(area_number, radio)

                error = np.array([signal - predicted(radio) for radio, signal in heard.items()])
                weight = 1 / noise ** 2
                # how much stronger or weaker this beacon is than average, solved for in every cell
                strength = weight * error.sum(0) / (weight * len(heard) + 1 / strength_spread ** 2)
                log_probability = -0.5 * (weight * ((error - strength) ** 2).sum(0) + (strength / strength_spread) ** 2)
                if method == "walls_silent":
                    for radio in silent:
                        below = 0.5 * (1 + erf((detection_floor - (predicted(radio) + strength)) / (noise * 2 ** 0.5)))
                        log_probability = log_probability + np.log(np.clip(below, 1e-3, 1))
                if "outline" in area:
                    outline = geometry.points(area["outline"])
                    log_probability = np.where(inside(grids[area_number][:, 0], grids[area_number][:, 1], outline),
                                               log_probability, -np.inf)
                layers.append(log_probability)
            layers = np.array(layers)
            area_number, cell = np.unravel_index(layers.argmax(), layers.shape)
            record(method, grids[area_number][cell], areas[area_number]["name"])
    return dict(results)


# ---------- report ----------

def summarize(results, excluded):
    lines = [f"{'hidden radio':28s} {'area':10s}" + "".join(f"{method:>26s}" for method in METHODS)]
    for radio, first in results["strongest_radio"].items():
        line = f"{radio:28s} {first['real_area']:10s}"
        for method in METHODS:
            entry = results[method][radio]
            line += f"{entry['error_m']:12.1f} m {entry['area']:>11s}"
        lines.append(line)
    lines.append("")
    for method in METHODS:
        entries = [entry for radio, entry in results[method].items() if radio not in excluded]
        errors = [entry["error_m"] for entry in entries]
        right = sum(entry["area"] == entry["real_area"] for entry in entries)
        lines.append(f"{method:16s} median {np.median(errors):4.1f} m   mean {np.mean(errors):4.1f} m   "
                     f"area right {right}/{len(entries)}")
    return "\n".join(lines)


def plot(site, results, skip, drawing, output):
    """A layer on a copy of the site's drawing: real position, walls guess (cross), distance-only guess (ring)."""
    mapping = site["map"]
    geometry = Geometry(site)

    def to_drawing(x, y):
        return (mapping["origin"][0] + x * geometry.scale[0] * mapping["units_per_metre"],
                mapping["origin"][1] - y * geometry.scale[1] * mapping["units_per_metre"])

    ET.register_namespace("", SVG)
    tree = ET.parse(drawing)
    layer = ET.SubElement(tree.getroot(), f"{{{SVG}}}g", {"id": "beacon_score"})
    size = mapping["units_per_metre"] / 5        # markers about 0.2 m in the drawing

    def add(tag, text=None, **attributes):
        element = ET.SubElement(layer, f"{{{SVG}}}{tag}", {k.replace("_", "-"): str(v) for k, v in attributes.items()})
        element.text = text

    def style(color, fill="none", width=0.0, dash=""):
        return f"fill:{fill};stroke:{color};stroke-width:{width};opacity:1{dash}"

    colors = ["#d50000", "#2962ff", "#00a152", "#aa00ff", "#ff6d00", "#00838f", "#c51162", "#5d4037", "#000000"]
    real = {radio["name"]: (radio["x"], radio["y"]) for radio in site["radios"]}
    for number, radio in enumerate((r for r in results["walls"] if r not in skip), 1):
        color = colors[(number - 1) % len(colors)]
        x, y = to_drawing(*real[radio])
        ring = to_drawing(results["distance_only"][radio]["x"], results["distance_only"][radio]["y"])
        cross = to_drawing(results["walls"][radio]["x"], results["walls"][radio]["y"])
        add("line", x1=x, y1=y, x2=ring[0], y2=ring[1],
            style=style(color, width=size / 4, dash=f";stroke-dasharray:{size},{size / 2}"))
        add("line", x1=x, y1=y, x2=cross[0], y2=cross[1], style=style(color, width=size / 2))
        add("circle", cx=ring[0], cy=ring[1], r=size, style=style(color, width=size / 3))
        add("path", d=f"M {cross[0] - size} {cross[1] - size} l {2 * size} {2 * size} m {-2 * size} 0 "
                      f"l {2 * size} {-2 * size}", style=style(color, width=size / 2))
        add("circle", cx=x, cy=y, r=size * 1.4, style=style("#ffffff", color, size / 4))
        add("text", str(number), x=x, y=y + size * 0.7,
            style=f"fill:#ffffff;font:bold {size * 2}px DejaVu Sans, sans-serif;text-anchor:middle")
        add("title", f"{number} {radio}: {results['walls'][radio]['error_m']:.1f} m")
    tree.write(output / "map.svg")


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("--drawing", type=Path, help="SVG with an RF layer; the result is drawn on a copy")
    parser.add_argument("--materials", type=Path, default=here / "materials.yaml")
    parser.add_argument("--settings", type=Path, default=here / "settings.yaml")
    parser.add_argument("--out", type=Path, help="default: RUN_FOLDER/score")
    arguments = parser.parse_args()

    settings = yaml.safe_load(arguments.settings.read_text())
    output = arguments.out or arguments.run / "score"
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy(arguments.settings, output / "settings_used.yaml")
    site, medians, heard_at_all = load_run(arguments.run, settings["minimum_samples"])
    geometry = Geometry(site)
    excluded = set(settings.get("exclude_from_summary") or [])
    shapes, materials = [], {}
    if arguments.drawing:
        shapes = rf_shapes(arguments.drawing)
        materials = yaml.safe_load(arguments.materials.read_text())
        shutil.copy(arguments.materials, output / "materials_used.yaml")
    results = score(settings, site, medians, heard_at_all, geometry, Building(shapes, materials, site, geometry))
    report = summarize(results, excluded)
    print(f"{len(medians)} pairs\n{report}")
    (output / "report.txt").write_text(report + "\n")
    (output / "results.json").write_text(json.dumps(results, indent=1))
    if arguments.drawing:
        plot(site, results, excluded, arguments.drawing, output)
    print(f"saved in {output}")


if __name__ == "__main__":
    main()
