"""How strong an advert arrives at a radio.

    rssi = tx_1m + antenna gain - 10 n log10(distance) - floors crossed + place offsets + fading

The place offsets are smooth fields over the site, fixed for a run: a beacon that stands still keeps the
same offset, so averaging doesn't remove it, as with real walls and reflections. `shadow` is common to a
mast's three sectors; `room` differs between them. Fading is drawn for every advert.
"""
import math
import random
from dataclasses import dataclass

from ..antenna import Pattern

WAVES = 32


@dataclass(frozen=True)
class Slab:
    """A floor between storeys: a horizontal sheet at `height` metres over `outline` (ground metres)."""
    height: float
    loss_db: float
    outline: tuple

    def crossed(self, a, b):
        if (a[2] - self.height) * (b[2] - self.height) >= 0:
            return False
        t = (self.height - a[2]) / (b[2] - a[2])
        x, y = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
        inside = False
        for (x1, y1), (x2, y2) in zip(self.outline, self.outline[1:] + self.outline[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) / (y2 - y1) * (x2 - x1):
                inside = not inside
        return inside


class Field:
    """A smooth random field in 3-D, about `sigma` dB rms, changing over about `length` metres."""

    def __init__(self, key, sigma, length):
        rng = random.Random(key)
        self.scale = sigma * math.sqrt(2.0 / WAVES)
        self.waves = [(rng.gauss(0, 1 / length), rng.gauss(0, 1 / length), rng.gauss(0, 1 / length),
                       rng.uniform(0, 2 * math.pi)) for _ in range(WAVES)]

    def at(self, p):
        return self.scale * sum(math.cos(kx * p[0] + ky * p[1] + kz * p[2] + phi)
                                for kx, ky, kz, phi in self.waves)


@dataclass(frozen=True)
class Model:
    path_loss_n: float = 2.2
    fading_db: float = 5.0           # per advert (defaults as in rf_model/bearing_sim.py)
    room_db: float = 3.0             # per radio or sector, fixed for a place
    shadow_db: float = 4.0           # per radio, fixed for a place
    place_length_m: float = 1.0
    sensitivity_dbm: float = -95.0   # nothing weaker is heard
    miss_mast: float = 0.1           # share of adverts a mast sector misses anyway
    miss_proxy: float = 0.5          # proxies share their radio with Wi-Fi


class World:
    """The radios of a site with the truth the app isn't told: losses and offsets."""

    def __init__(self, site, model, slabs=(), seed=0):
        self.site, self.model, self.slabs = site, model, tuple(slabs)
        self.pattern = Pattern()
        self.shadow = {n: Field(f"{seed}:shadow:{n}", model.shadow_db, model.place_length_m) for n in site.radios}
        self.room = {(n, s): Field(f"{seed}:room:{n}:{s}", model.room_db, model.place_length_m)
                     for n, r in site.radios.items() for s in (range(3) if r.type == "mast" else (None,))}

    def mean_rssi(self, name, sector, tx_1m, p):
        """Without fading: the RSSI at radio `name` (sector 0-2, or None) from a device at p (metres)."""
        radio = self.site.radios[name]
        r = self.site.radio_position(name)
        dx, dy, dz = p[0] - r[0], p[1] - r[1], p[2] - r[2]
        d = max(math.sqrt(dx * dx + dy * dy + dz * dz), 0.1)
        rssi = tx_1m - 10 * self.model.path_loss_n * math.log10(d)
        if radio.type == "mast":
            az = self.site.compass(dx, dy) - radio.heading - 120 * sector
            rssi += self.pattern.gain(az, math.degrees(math.atan2(dz, math.hypot(dx, dy))))
        rssi -= sum(s.loss_db for s in self.slabs if s.crossed(r, p))
        return rssi + self.shadow[name].at(p) + self.room[name, sector].at(p)

    def hear(self, name, sector, mean, rng):
        """One advert with mean strength `mean`: the RSSI as a whole number, or None if not heard."""
        miss = self.model.miss_mast if self.site.radios[name].type == "mast" else self.model.miss_proxy
        fading = rng.gauss(0, self.model.fading_db)
        if rng.random() < miss:
            return None
        rssi = math.floor(mean + fading + 0.5)
        return max(-127, min(rssi, 20)) if rssi >= self.model.sensitivity_dbm else None
