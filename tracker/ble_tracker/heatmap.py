"""Where each device probably is, as the messages of docs/heatmap_format.md.

The first version of the solve (docs/tracker_requirements.md): ESPHome proxies only, signal falling off with
distance, no walls, masts or antenna patterns, and stated defaults in place of calibration.
"""
import base64
import math

import numpy as np

from .filter import Motion

HEARTBEAT_S = 30.0
GONE_S = 10.0
CHANGE = 0.10           # a new map is sent when this share of the probability has moved since the last one sent
SAME_DB = 1.0           # nothing is worked out again until a signal moves more than this
HELD = 0.99             # the share of the probability the tables hold
MAX_TABLE_CELLS = 1024
MAX_GRID_CELLS = 200_000    # a huge site gets coarser cells rather than filling the memory
MARGIN_M = 5.0          # without a window, the grid reaches this far past the outermost radios
MIN_STEP_M = 0.5        # the finest cell chosen from the size of the grid
AUTO_CELLS = 5000       # ...which aims at about this many cells, all areas together
OFFSET_SPREAD_DB = 8.0  # how much stronger or weaker a device may be than the reference
CATCH = 0.35            # chance that a proxy catches an advert that is strong enough


def _erf(x):
    """Abramowitz and Stegun 7.1.26: numpy has no erf, and this is within 2e-7."""
    t = 1 / (1 + 0.3275911 * np.abs(x))
    poly = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))))
    return np.sign(x) * (1 - poly * np.exp(-x * x))


def _inside(x, y, outline):
    result = np.zeros(x.shape, bool)
    for (x1, y1), (x2, y2) in zip(outline, outline[1:] + outline[:1]):
        if y1 != y2:
            result ^= ((y1 > y) != (y2 > y)) & (x < x1 + (y - y1) / (y2 - y1) * (x2 - x1))
    return result


def boxes(mask):
    """[top, bottom, left, right] (ends excluded) round each patch of True cells; no two boxes overlap."""
    parent, found, previous = [], [], []

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def overlap(a, b):
        return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]

    for row, cells in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.concatenate(([False], cells, [False]))))
        current = []
        for left, right in zip(edges[::2].tolist(), edges[1::2].tolist()):
            number = len(parent)
            parent.append(number)
            found.append([row, row + 1, left, right])
            for other, a, b in previous:        # runs that touch, corners included, are one patch
                if left <= b and a <= right:
                    parent[root(other)] = root(number)
            current.append((number, left, right))
        previous = current

    patches = {}
    for number, box in enumerate(found):
        _grow(patches, root(number), box)
    out = []
    for box in patches.values():
        while True:
            clash = next((other for other in out if overlap(box, other)), None)
            if clash is None:
                break
            out.remove(clash)
            box = [min(box[0], clash[0]), max(box[1], clash[1]), min(box[2], clash[2]), max(box[3], clash[3])]
        out.append(box)
    return out


def _grow(patches, key, box):
    old = patches.get(key, box)
    patches[key] = [min(old[0], box[0]), max(old[1], box[1]), min(old[2], box[2]), max(old[3], box[3])]


class Grid:
    """The cells a device can be in, and the signal each proxy of the site expects from each of them."""

    motion = None       # which cell can be reached from which, when the site has zones

    def __init__(self, site, step_m, rssi_1m, exponent, window=None):
        """step_m None: chosen from the size. window (x, y, width, height), your units: what the grid covers,
        stretched to take in any radio outside it; None: the radios and a margin round them."""
        self.areas = list(site.areas)
        self.proxies = [name for name, r in site.radios.items() if r.type == "proxy"]
        if not self.proxies:
            raise ValueError("the site file has no proxy, and heat maps are made from proxies only so far")
        ux, uy = abs(site.units[0]), abs(site.units[1])
        xs = [r.x for r in site.radios.values()]
        ys = [r.y for r in site.radios.values()]
        if window:
            x, y, w, t = window
            left, right = min(x, *xs), max(x + w, *xs)
            top, bottom = min(y, *ys), max(y + t, *ys)
        else:
            left, right = min(xs) - MARGIN_M / ux, max(xs) + MARGIN_M / ux
            top, bottom = min(ys) - MARGIN_M / uy, max(ys) + MARGIN_M / uy
        width, height = right - left, bottom - top
        total = width * ux * height * uy * len(self.areas)      # square metres, all areas
        if step_m is None:
            step_m = max(MIN_STEP_M, round(math.sqrt(total / AUTO_CELLS), 1))
        self.step_m = max(step_m, math.sqrt(total / MAX_GRID_CELLS))
        self.step = (self.step_m / ux, self.step_m / uy)        # your units
        columns = math.ceil(width / self.step[0])
        rows = math.ceil(height / self.step[1])
        self.start = (left + self.step[0] / 2, top + self.step[1] / 2)
        self.shape = (len(self.areas), rows, columns)

        x, y = np.meshgrid(self.start[0] + self.step[0] * np.arange(columns),
                           self.start[1] + self.step[1] * np.arange(rows))
        self.allowed = np.stack([_inside(x, y, a.outline) if a.outline else np.ones(x.shape, bool)
                                 for a in site.areas.values()])
        if not self.allowed.any():
            raise ValueError("no area's outline covers any of the grid")
        if site.zones:
            self.motion = Motion(site, self, x, y, _inside)
        # proxies x areas x rows x columns: the signal expected from each cell
        self.expected = np.empty((len(self.proxies),) + self.shape, np.float32)
        for i, name in enumerate(self.proxies):
            rx, ry, rz = site.radio_position(name)
            flat = (x * site.units[0] - rx) ** 2 + (y * site.units[1] - ry) ** 2
            for a, area in enumerate(site.areas.values()):
                z = area.floor * site.units[2] + site.carry_height
                distance = np.sqrt(flat + (z - rz) ** 2)
                self.expected[i, a] = rssi_1m - 10 * exponent * np.log10(np.maximum(distance, 0.5))

    def at(self, area, x, y):
        """All the probability in the cell of `area` nearest (x, y): for a device whose place is known."""
        a = self.areas.index(area)
        column = (self.start[0] + self.step[0] * np.arange(self.shape[2]) - x) / self.step[0]
        row = (self.start[1] + self.step[1] * np.arange(self.shape[1]) - y) / self.step[1]
        distance = row[:, None] ** 2 + column[None, :] ** 2
        r, c = np.unravel_index(np.where(self.allowed[a], distance, np.inf).argmin(), distance.shape)
        p = np.zeros(self.shape, np.float32)
        p[a, r, c] = 1
        return p

    def solve(self, heard, silent, adverts, noise_db, floor_dbm):
        """Probability of each cell, from {proxy index: dBm} and the indexes of the proxies that did not hear."""
        error = np.stack([rssi - self.expected[i] for i, rssi in heard.items()])
        weight = 1 / noise_db ** 2
        offset = weight * error.sum(0) / (weight * len(heard) + 1 / OFFSET_SPREAD_DB ** 2)
        log_p = -0.5 * (weight * ((error - offset) ** 2).sum(0) + (offset / OFFSET_SPREAD_DB) ** 2)
        # The adverts the device has probably sent, from how many the best radio caught
        missed = (1 - CATCH) ** (adverts / CATCH)
        for i in silent:
            below = 0.5 * (1 + _erf((floor_dbm - self.expected[i] - offset) / (noise_db * math.sqrt(2))))
            log_p += np.log(np.maximum(below + (1 - below) * missed, 1e-12))
        log_p = np.where(self.allowed, log_p, -np.inf)
        p = np.exp(log_p - log_p.max(), dtype=np.float64)
        return (p / p.sum()).astype(np.float32)

    def tables(self, p):
        """The message fields that hold the map: small tables round the likely places (docs/heatmap_format.md)."""
        merge = 1
        while True:
            areas, rows, columns = p.shape
            small = np.zeros((areas, -(-rows // merge) * merge, -(-columns // merge) * merge))
            small[:, :rows, :columns] = p
            small = small.reshape(areas, small.shape[1] // merge, merge, small.shape[2] // merge, merge).sum((2, 4))
            ranked = np.sort(small, axis=None)[::-1]
            total = np.cumsum(ranked)
            least = ranked[min(np.searchsorted(total, HELD * total[-1]), len(ranked) - 1)]
            found = [(a, box) for a in range(areas) for box in boxes(small[a] >= least)]
            cells = sum((b - t) * (r - l) for _, (t, b, l, r) in found)
            if cells <= MAX_TABLE_CELLS:
                break
            merge = max(merge + 1, math.ceil(merge * math.sqrt(cells / MAX_TABLE_CELLS)))

        step = (self.step[0] * merge, self.step[1] * merge)
        start = [self.start[i] + (merge - 1) / 2 * self.step[i] for i in (0, 1)]
        peak = float(small.max())
        held, tables = 0.0, []
        for a, (t, b, l, r) in sorted(found, key=lambda f: -small[f[0], f[1][0]:f[1][1], f[1][2]:f[1][3]].sum()):
            part = small[a, t:b, l:r]
            held += float(part.sum())
            data = np.rint(part / peak * 255).astype(np.uint8).tobytes()
            tables.append({"area": self.areas[a], "size": [r - l, b - t],
                           "start": [round(start[0] + l * step[0], 6), round(start[1] + t * step[1], 6)],
                           "cells": base64.b64encode(data).decode("ascii")})
        rest = small.size - cells
        return {"step": [round(v, 6) for v in step], "areas": self.areas, "grid_cells": int(small.size),
                "peak": float(f"{peak:.6g}"),
                "outside_cell": float(f"{max((1 - held) / rest if rest else 0, 1e-12):.6g}"), "tables": tables}

    def message(self):
        """The retained `grid` message's content."""
        return {"v": 1, "start": [round(v, 6) for v in self.start], "step": [round(v, 6) for v in self.step],
                "size": [self.shape[2], self.shape[1]], "areas": self.areas}


class HeatMaps:
    """Which devices have a map, and when each is due to be sent again."""

    def __init__(self, site, step_m=None, rssi_1m=-65.0, exponent=2.2, noise_db=6.0, floor_dbm=-95.0,
                 window=None):
        self.grid = Grid(site, step_m, rssi_1m, exponent, window)
        self.fixed = {address: self.grid.at(d.area, d.x, d.y) for address, d in site.devices.items()}
        self.noise_db, self.floor_dbm = noise_db, floor_dbm
        self.sent = {}          # address -> {signals, p, body, at}
        self.belief = {}        # address -> {signals, likelihood, p, at}: the filter's, when the site has zones

    def update(self, state, now):
        """[(address, content)]: the maps that changed, the heartbeats and the devices that have gone."""
        out = []
        proxies = self.grid.proxies
        online = {i for i, name in enumerate(proxies)
                  if name in state.radios and state.radios[name].is_online(now, state.expire_s)}
        for address in list(self.belief):
            device = state.devices.get(address)
            if device is None or now - device.last_heard > GONE_S:
                del self.belief[address]
        for address in list(self.sent):
            device = state.devices.get(address)
            if device is None or now - device.last_heard > GONE_S:
                del self.sent[address]
                out.append((address, {"v": 1, "ts": round(now, 3), "address": address, "gone": True}))

        for address, device in state.devices.items():
            if now - device.last_heard > GONE_S:
                continue
            signals = state.signals(device, now)
            heard = {i: signals[name, None] for i, name in enumerate(proxies) if (name, None) in signals}
            last = self.sent.get(address)
            if heard:
                silent = online - set(heard)
                key = ({i: rssi for i, (rssi, _) in heard.items()}, silent)
                adverts = max(n for _, n in heard.values())
                if address in self.fixed:
                    p = self.fixed[address]
                elif self.grid.motion:
                    p = self._filtered(address, key, adverts, now)
                elif not (last and _same(last["signals"], key)):
                    p = self._solve(key, adverts)
                else:
                    p = None        # nothing heard has changed
                if p is not None:
                    if not last or 0.5 * np.abs(p - last["p"]).sum() > CHANGE:
                        body = dict(self.grid.tables(p),
                                    radios={proxies[i]: round(rssi, 1) for i, rssi in key[0].items()},
                                    silent=sorted(proxies[i] for i in silent))
                        self.sent[address] = {"signals": key, "p": p, "body": body, "at": now}
                        out.append((address, self._content(address, device, body, state.window_s, now)))
                        continue
                    last["signals"] = key
            if last and now - last["at"] >= HEARTBEAT_S:
                last["at"] = now
                out.append((address, self._content(address, device, last["body"], state.window_s, now)))
        return out

    def _solve(self, key, adverts):
        return self.grid.solve(key[0], key[1], adverts, self.noise_db, self.floor_dbm)

    def _filtered(self, address, key, adverts, now):
        """Where the device is now, given also where it was: what is heard is only worked out again when it moves."""
        b = self.belief.get(address)
        if b and _same(b["signals"], key):
            likelihood = b["likelihood"]
        else:
            likelihood, b = self._solve(key, adverts), dict(b or {"p": None, "at": now - 1}, signals=key)
        p = self.grid.motion.step(b["p"], likelihood, now - b["at"])
        self.belief[address] = dict(b, likelihood=likelihood, p=p, at=now)
        return p

    @staticmethod
    def _content(address, device, body, span, now):
        return dict({"v": 1, "ts": round(now, 3), "span_s": span, "address": address, "random": device.random,
                     "calibrated": False}, **body)


def _same(a, b):
    """Whether (signals, silent) `b` is near enough to what the last map was worked out from."""
    return a[1] == b[1] and a[0].keys() == b[0].keys() and all(abs(v - a[0][i]) <= SAME_DB for i, v in b[0].items())
