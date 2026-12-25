"""Which way a device is from a mast, from what its three sectors hear.

For every direction (bearing, and elevation, which isn't known) the mast's antenna pattern says how the
sectors should differ. The device's own strength is unknown and solved for, so only differences count:

    e_s = measured_s - gain_s(direction);   o = weighted mean of e;   fit = sum w_s (e_s - o)^2

A sector that is working and did not hear the device counts too: it is unlikely where that sector should
have heard it. The result is a probability for each bearing.

Bearings here are from sector 0, clockwise seen from above.
"""
import math
from dataclasses import dataclass

from .antenna import Pattern

AZ_STEP = 5
ELEVATIONS = range(-80, 50, 10)     # a device below the mast is negative
ROOM_DB = 3.0                       # fixed reflections, per sector: averaging doesn't remove them
FADING_DB = 5.0                     # per advert: averaging does
SENSITIVITY_DBM = -95.0
ARC = 0.9


@dataclass(frozen=True)
class Bearing:
    degrees: float            # 0 to 360
    spread: float             # the arc of +/- this many degrees holds 90 % of the probability
    sectors: int              # sectors that heard it


class BearingSolver:
    def __init__(self, pattern=None, sensitivity_dbm=SENSITIVITY_DBM):
        pattern = pattern or Pattern()
        self.sensitivity = sensitivity_dbm
        self.azimuths = range(0, 360, AZ_STEP)
        # gains[azimuth index][elevation index] = (sector 0, 1, 2)
        self.gains = [[tuple(pattern.gain(az - 120 * s, el) for s in range(3)) for el in ELEVATIONS]
                      for az in self.azimuths]

    def solve(self, heard, listening=()):
        """`heard`: sector -> (mean dBm, adverts). `listening`: the sectors that are working.

        -> Bearing, or None if no sector heard it.
        """
        if not heard:
            return None
        data = [(s, rssi, ROOM_DB ** 2 + FADING_DB ** 2 / n) for s, (rssi, n) in heard.items()]
        total_weight = sum(1 / var for _, _, var in data)
        silent = [s for s in listening if s not in heard]
        sigma = math.sqrt(ROOM_DB ** 2 + FADING_DB ** 2)

        logs = []
        for per_el in self.gains:
            row = []
            for g in per_el:
                offset = sum((rssi - g[s]) / var for s, rssi, var in data) / total_weight
                log_p = -0.5 * sum((rssi - g[s] - offset) ** 2 / var for s, rssi, var in data)
                for s in silent:
                    below = (self.sensitivity - (g[s] + offset)) / (sigma * math.sqrt(2))
                    log_p += math.log(max(0.5 * (1 + math.erf(below)), 1e-9))
                row.append(log_p)
            logs.append(row)
        top = max(max(row) for row in logs)
        p = [sum(math.exp(v - top) for v in row) for row in logs]
        total = sum(p)
        p = [v / total for v in p]

        best = max(range(len(p)), key=p.__getitem__)
        # The narrowest arc centred on the peak that holds ARC of the probability
        held, half = p[best], 0
        while held < ARC and half < len(p) // 2:
            half += 1
            held += p[(best + half) % len(p)]
            if (best - half) % len(p) != (best + half) % len(p):
                held += p[(best - half) % len(p)]
        return Bearing(float(self.azimuths[best]), float(min(half * AZ_STEP + AZ_STEP / 2, 180)), len(data))
