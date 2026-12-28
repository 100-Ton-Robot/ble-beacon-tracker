"""A grid filter: where a device is now, from where it could have been a moment ago and what the radios say.

Probability moves only between neighbouring cells, and across a zone's edge only where the site file links the
two. A small share can turn up anywhere, so a wrong start is got over.
"""
import logging
import math

import numpy as np

HOPS_PER_S = 1.0        # moves of one cell tried each second
STAY = 0.5              # share that stays in its cell at each move, with cells of CELL_M
CELL_M = 0.5            # bigger cells are left less often, so a device spreads as fast in metres
WEIGHT = 0.5            # how much one second's signals count: seconds a few apart say much the same thing
LEAK = 1e-3             # share a second that can turn up anywhere
MAX_HOPS = 40           # after a long silence; the leak does the rest
WALL_M = 1.0            # a cell this near a zone, and in none, belongs to it
log = logging.getLogger(__name__)


def _distance(x, y, outline):
    """Distance from each point to the outline's edges."""
    best = np.full(x.shape, np.inf)
    for (x1, y1), (x2, y2) in zip(outline, outline[1:] + outline[:1]):
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        t = np.clip(((x - x1) * dx + (y - y1) * dy) / length, 0, 1) if length else 0.0
        best = np.minimum(best, np.hypot(x - x1 - t * dx, y - y1 - t * dy))
    return best


class Motion:
    """Which cell can be reached from which, for one site's grid."""

    weight = WEIGHT

    def __init__(self, site, grid, x, y, inside):
        areas = list(site.areas)
        zones = list(site.zones.values())
        ux, uy = abs(site.units[0]), abs(site.units[1])
        # the places each cell is in: zones (stairs can lie over one another), else its area's open ground
        names = [z.name for z in zones] + areas
        number = {name: i for i, name in enumerate(names)}
        member = np.zeros((len(areas), len(names)) + x.shape, bool)
        for a, name in enumerate(areas):
            nearest = np.full(x.shape, WALL_M)
            closest = np.full(x.shape, -1)
            for i, zone in enumerate(zones):
                if zone.area != name:
                    continue
                outline = [(px * ux, py * uy) for px, py in zone.outline]
                member[a, i] = inside(x, y, zone.outline) & grid.allowed[a]
                distance = _distance(x * ux, y * uy, outline)
                closer = distance < nearest
                closest[closer], nearest[closer] = i, distance[closer]
                if not member[a, i].any():                  # narrower than a cell
                    member[a, i].flat[np.where(grid.allowed[a], distance, np.inf).argmin()] = True
            none = ~member[a].any(0)
            for i in range(len(zones)):
                member[a, i] |= none & (closest == i) & grid.allowed[a]
            member[a, len(zones) + a] = ~member[a].any(0)

        linked = np.zeros((len(names), len(names)), bool)
        for i, zone in enumerate(zones):
            for other in zone.links:
                linked[i, number[other]] = linked[number[other], i] = True
        # the places that can be stepped to from each cell: its own (within an area) and those linked to them
        onward = [np.tensordot(linked.astype(int), member[a].astype(int), 1) > 0 for a in range(len(areas))]

        index = np.arange(np.prod(grid.shape)).reshape(grid.shape)
        sources, targets, used = [], [], np.zeros_like(linked)
        rows, columns = x.shape
        for a in range(len(areas)):
            for b in range(len(areas)):
                # within an area the eight cells round one; between areas the same cell and the four beside it
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1),
                               *(((-1, -1), (-1, 1), (1, -1), (1, 1)) if a == b else ((0, 0),))):
                    here = (slice(max(-dr, 0), rows - max(dr, 0)), slice(max(-dc, 0), columns - max(dc, 0)))
                    there = (slice(max(dr, 0), rows - max(-dr, 0)), slice(max(dc, 0), columns - max(-dc, 0)))
                    one = member[a][(slice(None),) + here]
                    open_ = (one & onward[b][(slice(None),) + there]).any(0)
                    if a == b:
                        open_ |= (one & member[b][(slice(None),) + there]).any(0)
                    open_ &= grid.allowed[a][here] & grid.allowed[b][there]
                    sources.append(index[a][here][open_])
                    targets.append(index[b][there][open_])
                    two = member[b][(slice(None),) + there]
                    used |= np.tensordot(one[:, open_].astype(int), two[:, open_].astype(int), (1, 1)) > 0
        for i, j in zip(*np.nonzero(np.triu(linked & ~(used | used.T)))):
            log.warning("zones %s and %s are linked but don't meet", names[i], names[j])
        self.source = np.concatenate(sources)
        self.target = np.concatenate(targets)
        self.ways = np.bincount(self.source, minlength=index.size)
        self.shape = grid.shape
        self.stay = 1 - (1 - STAY) * min(1.0, (CELL_M / grid.step_m) ** 2)
        self.anywhere = grid.allowed.ravel() / grid.allowed.sum()
        self.member = member

    def move(self, p, seconds):
        """The probability `seconds` later, with nothing new heard."""
        flat = p.ravel().astype(np.float64)
        stuck = self.ways == 0
        for _ in range(min(math.ceil(seconds * HOPS_PER_S), MAX_HOPS)):
            out = flat * np.where(stuck, 0, 1 - self.stay)
            flat = flat - out + np.bincount(self.target, out[self.source] / self.ways[self.source], flat.size)
        leak = 1 - (1 - LEAK) ** seconds
        return ((1 - leak) * flat + leak * self.anywhere).reshape(self.shape)

    def step(self, p, likelihood, seconds):
        """The probability after `seconds` and one look at the signals. p None: nothing known before."""
        if p is None:
            return likelihood
        out = self.move(p, seconds) * np.power(likelihood, min(self.weight * seconds, 1.0), dtype=np.float64)
        total = out.sum()
        return (out / total).astype(np.float32) if total > 0 else likelihood
