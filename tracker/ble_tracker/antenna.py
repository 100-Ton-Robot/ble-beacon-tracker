"""The mast's built-in antenna pattern: one sector of this repo's mast, simulated (rf_model/), not measured.

data/mast_pattern.csv is a copy of rf_model/out/rev3_d15_copper_gusset/pattern.csv (the add-on's build
can't reach outside this folder). `az_deg` is clockwise from the sector's face seen from above, `el_deg`
from the horizon, negative below the deck.
"""
import bisect
import csv
from pathlib import Path

PATTERN = Path(__file__).parent / "data" / "mast_pattern.csv"


class Pattern:
    def __init__(self, path=PATTERN):
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
        self.azimuths = sorted({float(r["az_deg"]) for r in rows})
        self.elevations = sorted({float(r["el_deg"]) for r in rows})
        self._g = {(float(r["el_deg"]), float(r["az_deg"])): float(r["dbi"]) for r in rows}

    def gain(self, az, el):
        """Gain in dBi toward (az, el), interpolated between the table's points."""
        az %= 360.0
        el = min(max(el, self.elevations[0]), self.elevations[-1])
        i = bisect.bisect_right(self.azimuths, az) - 1
        a0 = self.azimuths[i]
        a1 = self.azimuths[(i + 1) % len(self.azimuths)]
        ta = (az - a0) / ((a1 - a0) % 360.0)
        k = min(bisect.bisect_right(self.elevations, el) - 1, len(self.elevations) - 2)
        e0, e1 = self.elevations[k], self.elevations[k + 1]
        te = (el - e0) / (e1 - e0)
        low = self._g[e0, a0] * (1 - ta) + self._g[e0, a1] * ta
        high = self._g[e1, a0] * (1 - ta) + self._g[e1, a1] * ta
        return low * (1 - te) + high * te
