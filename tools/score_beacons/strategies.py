#!/usr/bin/env python3
"""Compare ways of modelling the radios on walks to known spots, with the tracker's own filter.

Usage: strategies.py STUDY.yaml [--out FOLDER]
See STRATEGIES.md beside this file for the study file and what each strategy does.
"""
import argparse
import collections
import csv
import math
import statistics
import sys
from pathlib import Path

import numpy as np
import yaml

import score

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tracker"))
from ble_tracker import filter as grid_filter  # noqa: E402
from ble_tracker.heatmap import CATCH, OFFSET_SPREAD_DB, Grid, _erf  # noqa: E402
from ble_tracker.site import load_site  # noqa: E402

FOOT = 0.3048
SECTORS = 4                 # compass quadrants round a listener: N, E, S, W
NOISE_DB = 6.0              # the tracker's default allowance
FLOOR_DBM = -95.0
MINIMUM_NOISE_DB = 4.0
SHRINK = 4.0                # residuals a listener or sector needs before its own allowance outweighs the average
BEACON = "walked beacon"

# name, what the model has. None: the tracker's fixed numbers.
STRATEGIES = {
    "tracker_today": None,
    "fitted_distance": set(),
    "walls": {"walls"},
    "offsets": {"offsets"},
    "walls_offsets": {"walls", "offsets"},
    "walls_offsets_sectors": {"walls", "offsets", "sectors"},
    "walls_offsets_allowance": {"walls", "offsets", "allowance"},
    "walls_offsets_sectors_allowance": {"walls", "offsets", "sectors", "allowance"},
}


def sector(bearing_x, bearing_y):
    """Which quadrant a direction is in, from metres east and north: 0 north, 1 east, 2 south, 3 west."""
    return ((np.degrees(np.arctan2(bearing_x, bearing_y)) + 45) % 360 // 90).astype(int)


class World:
    """The site, the grid and the walls; one path loss per (listener, grid cell) worked out once."""

    def __init__(self, site_file, drawing=None, materials=None, carry_m=None):
        self.site = load_site(str(site_file))
        if carry_m is not None:
            import dataclasses
            self.site = dataclasses.replace(self.site, carry_height=carry_m)
        self.grid = Grid(self.site, None, -65.0, 2.2)
        self.today = self.grid.expected.copy()
        self.radios = self.grid.proxies
        self.ux, self.uy = self.site.units[0], self.site.units[1]
        g = self.grid
        self.xs = g.start[0] + g.step[0] * np.arange(g.shape[2])
        self.ys = g.start[1] + g.step[1] * np.arange(g.shape[1])
        x, y = np.meshgrid(self.xs * self.ux, self.ys * self.uy)
        self.cells = np.stack([np.stack([x, y, np.full(x.shape, a.floor * self.site.units[2] + self.site.carry_height)], -1)
                               for a in self.site.areas.values()])          # areas x rows x columns x 3
        self.position = {name: np.array(self.site.radio_position(name), float) for name in self.radios}

        raw = yaml.safe_load(Path(site_file).read_text())
        geometry = score.Geometry(raw)
        shapes, table = [], {}
        if drawing:
            shapes, table = score.rf_shapes(drawing), yaml.safe_load(Path(materials).read_text())
        self.building = score.Building(shapes, table, raw, geometry)

        self.distance = np.empty((len(self.radios),) + g.shape, np.float32)
        self.sector = np.empty((len(self.radios),) + g.shape, np.int8)
        self.losses = np.zeros((len(self.radios), 2) + g.shape, np.float32)  # walls, floors
        flat = self.cells.reshape(-1, 3)
        for i, name in enumerate(self.radios):
            offset = self.cells - self.position[name]
            self.distance[i] = np.maximum(np.linalg.norm(offset, axis=-1), 0.5)
            self.sector[i] = sector(offset[..., 0], offset[..., 1])
            if drawing:
                self.losses[i] = self.building.losses_on_paths(flat, self.position[name]).reshape((2,) + g.shape)

    def place(self, x, y, area):
        """Metres, and the grid cell, of a spot given in the site file's units."""
        a = self.grid.areas.index(area)
        z = self.site.areas[area].floor * self.site.units[2] + self.site.carry_height
        cell = (a, int(np.abs(self.ys - y).argmin()), int(np.abs(self.xs - x).argmin()))
        return np.array([x * self.ux, y * self.uy, z]), cell

    def path(self, listener, point):
        """What the fit needs to know about one path: distance, wall and floor loss, sector."""
        offset = point - self.position[listener]
        walls, floors = self.building.losses_on_paths(point[None], self.position[listener])[:, 0]
        return (max(float(np.linalg.norm(offset)), 0.5), float(walls), float(floors),
                int(sector(offset[0], offset[1])))


# ---------- data ----------

def load_walk(folder):
    """readings.csv (second,radio,rssi) and spots.csv (name,start_s,end_s,x,y,area,score_area)."""
    rows = collections.defaultdict(dict)
    with open(folder / "readings.csv") as f:
        for r in csv.DictReader(f):
            rows[int(r["second"])][r["radio"]] = float(r["rssi"])
    with open(folder / "spots.csv") as f:
        spots = [{"name": r["name"], "start": int(r["start_s"]), "end": int(r["end_s"]), "x": float(r["x"]),
                  "y": float(r["y"]), "area": r["area"], "score_area": r["score_area"] == "yes"}
                 for r in csv.DictReader(f)]
    return rows, spots


def walk_samples(world, walks):
    """One (source, listener, median, path) for each radio at each spot."""
    out = []
    for rows, spots in walks:
        for spot in spots:
            point, _ = world.place(spot["x"], spot["y"], spot["area"])
            per = collections.defaultdict(list)
            for second in range(spot["start"], spot["end"]):
                for radio, value in rows.get(second, {}).items():
                    if radio in world.position:
                        per[radio].append(value)
            out += [(BEACON, radio, statistics.median(v), world.path(radio, point)) for radio, v in per.items()]
    return out


def link_samples(world, folders, minimum_samples=3):
    """The same from radio-to-radio runs (score.py's run folder), with the positions of the study's site file."""
    out = []
    for folder in folders:
        _, medians, _ = score.load_run(folder, minimum_samples)
        out += [(source, listener, value, world.path(listener, world.position[source]))
                for (source, listener), value in medians.items()
                if source in world.position and listener in world.position]
    return out


# ---------- fit ----------

def fit(world, samples, features):
    """Ridge least squares: signal = level - 10 n log10(d) + source + listener - walls - floors + sector."""
    radios = world.radios
    index = {name: i for i, name in enumerate(radios)}
    sources = sorted({s for s, _, _, _ in samples})
    n = len(radios)
    size = 4 + len(sources) + n + n * SECTORS
    mean = np.zeros(size)
    spread = np.full(size, 1e-4)        # a column not in the model is held at its mean
    mean[:4] = -65, 2.2, 1, 1
    spread[0], spread[1] = 20, 0.4
    if "walls" in features:
        spread[2:4] = 0.5
    else:
        mean[2:4] = 0
    start = 4 + len(sources)
    if "offsets" in features:
        spread[4:start + n] = 5
    if "sectors" in features:
        spread[start + n:] = 3
    matrix = np.zeros((len(samples), size))
    target = np.array([value for _, _, value, _ in samples])
    for row, (source, listener, _, (distance, walls, floors, quadrant)) in enumerate(samples):
        matrix[row, :4] = 1, -10 * math.log10(distance), -walls, -floors
        matrix[row, 4 + sources.index(source)] = 1
        matrix[row, start + index[listener]] = 1
        matrix[row, start + n + index[listener] * SECTORS + quadrant] = 1
    weight = 1 / spread ** 2
    while True:         # a loss can't be negative: hold it at zero and fit the rest again
        solution = np.linalg.solve(matrix.T @ matrix / NOISE_DB ** 2 + np.diag(weight),
                                   matrix.T @ target / NOISE_DB ** 2 + weight * mean)
        negative = [column for column in (2, 3) if solution[column] < -1e-6]
        if not negative:
            break
        for column in negative:
            mean[column], weight[column] = 0, 1e8
    residual = target - matrix @ solution
    model = {"level": solution[0], "exponent": solution[1], "walls": max(solution[2], 0.0), "floors": max(solution[3], 0.0),
             "beacon": solution[4 + sources.index(BEACON)] if BEACON in sources else 0.0,
             "offset": solution[start:start + n], "sector": solution[start + n:].reshape(n, SECTORS),
             "rms": float(np.sqrt(np.mean(residual ** 2)))}

    # allowance: this listener's own misses, in this direction, pulled towards its average and everyone's
    everyone = float(np.mean(residual ** 2))
    groups = collections.defaultdict(list)
    for r, (_, listener, _, path) in zip(residual, samples):
        groups[index[listener]].append(r ** 2)
        groups[index[listener], path[3]].append(r ** 2)
    allowance = np.empty((n, SECTORS))
    for i in range(n):
        own = (sum(groups[i]) + SHRINK * everyone) / (len(groups[i]) + SHRINK)
        for q in range(SECTORS):
            allowance[i, q] = math.sqrt((sum(groups[i, q]) + SHRINK * own) / (len(groups[i, q]) + SHRINK))
    model["allowance"] = np.maximum(allowance, MINIMUM_NOISE_DB)
    return model


def predict(world, model, features):
    """The signal expected from every cell, and the allowance there: radios x areas x rows x columns."""
    if model is None:
        return world.today, np.full_like(world.today, NOISE_DB)
    i = np.arange(len(world.radios))[:, None, None, None]
    expected = (model["level"] + model["beacon"] - 10 * model["exponent"] * np.log10(world.distance)
                + model["offset"][i] - model["walls"] * world.losses[:, 0] - model["floors"] * world.losses[:, 1]
                + model["sector"][i, world.sector])
    noise = model["allowance"][i, world.sector] if "allowance" in features else np.full_like(expected, NOISE_DB)
    return expected.astype(np.float32), noise.astype(np.float32)


# ---------- solve and score ----------

def solve(world, expected, noise, heard, silent, adverts):
    """The tracker's Grid.solve, with an allowance for each radio and cell instead of one number."""
    heard_index = list(heard)
    values = np.array([heard[i] for i in heard_index], np.float32)[:, None, None, None]
    error = values - expected[heard_index]
    sigma = noise[heard_index]
    weight = 1 / sigma ** 2
    offset = (weight * error).sum(0) / (weight.sum(0) + 1 / OFFSET_SPREAD_DB ** 2)
    log_p = -0.5 * ((weight * (error - offset) ** 2).sum(0) + (offset / OFFSET_SPREAD_DB) ** 2)
    log_p -= np.log(sigma).sum(0)           # matters only where the allowance differs between cells
    missed = (1 - CATCH) ** (adverts / CATCH)
    for i in silent:
        below = 0.5 * (1 + _erf((FLOOR_DBM - expected[i] - offset) / (noise[i] * math.sqrt(2))))
        log_p += np.log(np.maximum(below + (1 - below) * missed, 1e-12))
    log_p = np.where(world.grid.allowed, log_p, -np.inf)
    p = np.exp(log_p - log_p.max(), dtype=np.float64)
    return (p / p.sum()).astype(np.float32)


def evaluate(world, expected, noise, walk, filter_weight=None, window=5, limit=None):
    """Replay a walk second by second; per spot: median error, share of seconds in the 90 % region and right area."""
    rows, spots = walk
    grid_filter.WEIGHT = 0.5 if filter_weight is None else filter_weight
    online = {i for i, name in enumerate(world.radios) if any(name in v for v in rows.values())}
    first, last = min(rows), max(rows)
    if limit:
        last = min(last, first + limit)
    p, previous = None, None
    found = collections.defaultdict(lambda: collections.defaultdict(list))
    for now in range(first, last + 1):
        per = collections.defaultdict(list)
        for second in range(now - window + 1, now + 1):
            for radio, value in rows.get(second, {}).items():
                if radio in world.position:
                    per[world.radios.index(radio)].append(value)
        if not per:
            continue
        heard = {i: sum(v) / len(v) for i, v in per.items()}
        likelihood = solve(world, expected, noise, heard, online - set(heard), 10 * window)
        p = world.grid.motion.step(p, likelihood, now - previous if previous else 1) if world.grid.motion else likelihood
        previous = now
        for number, spot in enumerate(spots):
            if not spot["start"] + 2 <= now < spot["end"] + 1:
                continue
            a, r, c = np.unravel_index(p.argmax(), p.shape)
            _, true = world.place(spot["x"], spot["y"], spot["area"])
            entry = found[number]
            entry["error"].append(math.hypot((world.xs[c] - spot["x"]) * world.ux, (world.ys[r] - spot["y"]) * world.uy))
            entry["held"].append(float(p[p > p[true]].sum()) < 0.9)
            if now % 10 == 0:
                ranked = np.sort(p, axis=None)[::-1]
                cells = int(np.searchsorted(np.cumsum(ranked), 0.9)) + 1
                entry["region"].append(cells * world.grid.step_m ** 2)
            if spot["score_area"]:
                entry["area"].append(world.grid.areas[a] == spot["area"])
    return [{"error": statistics.median(e["error"]), "held": statistics.mean(e["held"]),
             "area": statistics.mean(e["area"]) if e["area"] else None,
             "region": statistics.median(e["region"]) if e["region"] else None} for e in found.values()]


def strongest(world, walk):
    rows, spots = walk
    out = []
    for spot in spots:
        errors = []
        for now in range(spot["start"] + 2, spot["end"] + 1):
            heard = collections.defaultdict(list)
            for second in range(now - 4, now + 1):
                for radio, value in rows.get(second, {}).items():
                    if radio in world.position:
                        heard[radio].append(value)
            if heard:
                best = max(heard, key=lambda r: sum(heard[r]) / len(heard[r]))
                offset = world.position[best][:2] - [spot["x"] * world.ux, spot["y"] * world.uy]
                errors.append(float(np.linalg.norm(offset)))
        if errors:
            out.append({"error": statistics.median(errors), "held": None, "area": None, "region": None})
    return out


def summary(spots):
    errors = [s["error"] for s in spots]
    out = {"spots": len(spots), "median": statistics.median(errors), "mean": statistics.mean(errors)}
    for key in ("held", "area", "region"):
        values = [s[key] for s in spots if s[key] is not None]
        out[key] = statistics.mean(values) if values else None
    return out


def compared(spots, reference, margin=0.25):
    """How many spots are better and worse than the reference's by more than the margin."""
    pairs = [(a["error"], b["error"]) for a, b in zip(spots, reference)]
    return sum(a < b - margin for a, b in pairs), sum(a > b + margin for a, b in pairs)


def row(name, walks, held_out, reference):
    def percent(value):
        return "-" if value is None else f"{value:.0%}"
    a, b = summary(walks), summary(held_out) if held_out else None
    size = "-" if a["region"] is None else f"{a['region']:.0f}"
    better, worse = compared(walks, reference)
    line = (f"| {name} | {a['median']:.2f} | {a['mean']:.2f} | {better} / {worse} | {percent(a['area'])} |"
            f" {percent(a['held'])} | {size} |")
    if b:
        line += f" {b['median']:.2f} | {percent(b['held'])} |"
    return line


def table(title, rows, has_holdout):
    head = ("| Strategy | Median error, m | Mean error, m | Spots better / worse | Right area | In 90 % region |"
            " Region, m² |")
    rule = "| --- | --- | --- | --- | --- | --- | --- |"
    if has_holdout:
        head += " Held-out capture error, m | Held-out in 90 % |"
        rule += " --- | --- |"
    return "\n".join([f"## {title}", "", head, rule] + rows) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("study", type=Path)
    parser.add_argument("--out", type=Path, help="default: beside the study file")
    arguments = parser.parse_args()
    study = yaml.safe_load(arguments.study.read_text())
    base = arguments.study.parent
    out = arguments.out or base
    out.mkdir(parents=True, exist_ok=True)

    def world(entry):
        return World(base / study["site"], base / study["drawing"] if study.get("drawing") else None,
                     base / study["materials"] if study.get("materials") else None, entry.get("carry_m"))

    default = world({})
    walks = [load_walk(base / w["folder"]) for w in study["walks"]]
    links = [base / folder for folder in study.get("links", [])]
    holdouts = [(world(h), load_walk(base / h["folder"]), h.get("limit_s")) for h in study.get("holdouts", [])]
    link_data = link_samples(default, links)
    every_walk = walk_samples(default, walks)

    def run(features, data="both", filter_weight=None, allowance=None):
        """Leave one walk out; the held-out captures are scored by a model fitted on every walk and link run."""
        def model_from(chosen):
            samples = (link_data if data != "walks" else []) + (walk_samples(default, chosen) if data != "links" else [])
            return fit(default, samples, features)

        def predicted(where, model):
            expected, noise = predict(where, model, features or set())
            return expected, noise if allowance is None else np.full_like(noise, allowance)

        scored, extra = [], []
        for held in range(len(walks)):
            model = None if features is None else model_from(walks[:held] + walks[held + 1:])
            scored += evaluate(default, *predicted(default, model), walks[held], filter_weight)
        model = None if features is None else model_from(walks)
        for where, walk, limit in holdouts:
            extra += evaluate(where, *predicted(where, model), walk, filter_weight, limit=limit)
        return scored, extra

    report = []
    today = run(None)[0]
    rows = [row("strongest_radio", [s for w in walks for s in strongest(default, w)],
                [s for where, w, _ in holdouts for s in strongest(where, w)], today)]
    for name, features in STRATEGIES.items():
        rows.append(row(name, *run(features), today))
        print(rows[-1], flush=True)
    report.append(table("Strategies", rows, bool(holdouts)))

    rows = []
    for name in ("walls_offsets", "walls_offsets_sectors"):
        for data in ("links", "walks", "both"):
            if data == "links" and not link_data:
                continue
            rows.append(row(f"{name}, fitted on {data}", *run(STRATEGIES[name], data), today))
            print(rows[-1], flush=True)
    report.append(table("What the fit learns from", rows, bool(holdouts)))

    rows = []
    for name in ("tracker_today", "walls_offsets"):
        for allowance in (6, 10, 15):
            for weight in (0.5, 0.2, 0.05):
                rows.append(row(f"{name}, allowance {allowance} dB, filter weight {weight}",
                                *run(STRATEGIES[name], filter_weight=weight, allowance=allowance), today))
                print(rows[-1], flush=True)
    report.append(table("Allowance and filter weight", rows, bool(holdouts)))

    model = fit(default, link_data + every_walk, STRATEGIES["walls_offsets_sectors_allowance"])
    fitted = {"level_dbm": float(model["level"]), "exponent": float(model["exponent"]),
              "wall_scale": float(model["walls"]), "floor_scale": float(model["floors"]),
              "walked_beacon_offset_db": float(model["beacon"]), "residual_rms_db": model["rms"],
              "samples": {"links": len(link_data), "walks": len(every_walk)},
              "radios": {name: {"offset_db": round(float(model["offset"][i]), 1),
                                "sector_db_NESW": [round(float(v), 1) for v in model["sector"][i]],
                                "allowance_db_NESW": [round(float(v), 1) for v in model["allowance"][i]]}
                         for i, name in enumerate(default.radios)}}
    (out / "fitted.yaml").write_text(yaml.safe_dump(fitted, sort_keys=False))
    (out / "results.md").write_text("\n".join(report))
    print(f"saved in {out}")


if __name__ == "__main__":
    main()
