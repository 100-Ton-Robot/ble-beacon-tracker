"""Run a scenario: the messages every radio would send, and where each device really was."""
import math
import random

from ..recording import Message
from . import messages
from .radio import World

BUCKET_S = 0.2       # the gateway publishes each sector's RSSI at 5 Hz
REFRESH_S = 10.0     # unchanged adverts are sent again this often
TRUTH_S = 0.5
WINDOW_S = 1.0       # a proxy sends one message per address for each window this long
CHECK_S = 0.1        # how often the proxy looks for a window that is old enough
WINDOW_SAMPLES = 32  # a window keeps no more adverts than this
TRUTH_FIELDS = ("t", "device", "address", "x", "y", "area", "z", "moving")


class Walk:
    """Where a device is at any time: along its path and back to the start, again and again."""

    def __init__(self, site, device):
        self.legs = []  # (seconds, from, to), from and to = (x, y, area, z metres)
        stops = [(p.x, p.y, p.area, site.position(p.x, p.y, p.area, device.height)[2], p.wait)
                 for p in device.path]
        for a, b in zip(stops, stops[1:] + stops[:1]):
            if a[4] > 0:
                self.legs.append((a[4], a[:4], a[:4]))
            metres = math.dist((*site.ground(a[0], a[1]), a[3]), (*site.ground(b[0], b[1]), b[3]))
            if metres > 0:
                self.legs.append((metres / device.speed, a[:4], b[:4]))
        self.total = sum(leg[0] for leg in self.legs)
        self.still = stops[0][:4]

    def at(self, t):
        """(x, y, area, z, moving): x and y in user units, z in metres. Between floors the area is the
        nearer one."""
        if not self.total:
            return (*self.still, False)
        t %= self.total
        for seconds, a, b in self.legs:
            if t < seconds:
                break
            t -= seconds
        f = min(t / seconds, 1.0)
        return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), a[2] if f < 0.5 else b[2],
                a[3] + f * (b[3] - a[3]), a != b)


def address_of(number, device, t):
    """Made-up addresses that can't be mistaken for real ones."""
    if device.address == "static":
        return f"C0:FF:EE:00:00:{number:02X}"
    if device.address == "public":
        return f"02:00:00:00:00:{number:02X}"
    turn = int(t // device.rotate_s)
    return f"40:FF:EE:{number:02X}:{turn >> 8 & 0xFF:02X}:{turn & 0xFF:02X}"


def chip_of(mast_number, sector):
    return f"a1b2c3d4e5f6{mast_number:02x}{sector:02x}"


def run(scenario, seed=0, start=1770000000.0, duration=None):
    """Yield (t, messages, truth rows) per 200 ms step, in time order. The same seed gives the same run."""
    site, world = scenario.site, World(scenario.site, scenario.model, scenario.slabs, seed)
    rng = random.Random(f"{seed}:air")
    duration = scenario.duration if duration is None else duration
    masts = [n for n, r in site.radios.items() if r.type == "mast"]
    proxies = [n for n, r in site.radios.items() if r.type == "proxy"]
    walks = [Walk(site, d) for d in scenario.devices]
    due = [rng.uniform(0, d.interval) for d in scenario.devices]
    sent = {}  # (mast, sector, address) -> when its payload went out
    windows = {}  # (proxy, address) -> (when to send, [rssi], name)

    def send(key):
        proxy, address = key
        due_s, samples, name = windows.pop(key)
        return Message(start + due_s, f"esphome/{proxy}/sensor/ble/state",
                       messages.proxy_state(start + due_s, address, messages.median(samples), name, len(samples)))

    first = []
    for m, mast in enumerate(masts):
        prefix = f"bletracker/{mast}"
        first += [Message(start, f"{prefix}/online", b"online", True),
                  Message(start, f"{prefix}/info", messages.mast_info(), True)]
        for s in range(3):
            first += [Message(start, f"{prefix}/{s}/online", b"online", True),
                      Message(start, f"{prefix}/{s}/chip", chip_of(m, s).encode(), True),
                      Message(start, f"{prefix}/{s}/version", b"0.8.0", True)]

    for step in range(math.ceil(duration / BUCKET_S - 1e-9)):
        begin, end = step * BUCKET_S, (step + 1) * BUCKET_S
        out, rows, buckets = first, [], {(n, s): [] for n in masts for s in range(3)}
        first = []

        adverts = []
        for i, device in enumerate(scenario.devices):
            while due[i] < end:
                adverts.append((due[i], i))
                due[i] += device.interval + rng.uniform(0, 0.01)  # BLE's random delay
        for t, i in sorted(adverts):
            device = scenario.devices[i]
            x, y, _, z, _ = walks[i].at(t)
            p = (*site.ground(x, y), z)
            address = address_of(i + 1, device, t)
            is_random = device.address != "public"
            beacon = device.kind in ("ibeacon", "eddystone")
            adv_type = 3 if beacon else 0
            name = device.name if device.kind == "named" else ""  # beacon frames have no room for one
            for mast in masts:
                for s in range(3):
                    rssi = world.hear(mast, s, world.mean_rssi(mast, s, device.tx_1m, p), rng)
                    if rssi is None:
                        continue
                    buckets[mast, s].append((address, is_random, adv_type, rssi, device.tx_1m if beacon else None))
                    key = (mast, s, address)
                    if key not in sent or t - sent[key] >= REFRESH_S:
                        data = messages.ad_data(name, device.tx_1m if device.kind == "ibeacon" else None,
                                                device.tx_1m if device.kind == "eddystone" else None)
                        out.append(Message(start + t, f"bletracker/{mast}/{s}/adv/{address.replace(':', '')}",
                                           messages.mast_adv(address, mast, s, chip_of(masts.index(mast), s),
                                                             int((start + t) * 1000), rssi, is_random, adv_type,
                                                             key in sent, data)))
                        sent[key] = t
            for proxy in proxies:
                rssi = world.hear(proxy, None, world.mean_rssi(proxy, None, device.tx_1m, p), rng)
                if rssi is None:
                    continue
                key = (proxy, address)
                if key in windows and windows[key][0] <= t:
                    out.append(send(key))
                if key not in windows:
                    windows[key] = (math.ceil((t + WINDOW_S) / CHECK_S - 1e-9) * CHECK_S, [], name)
                if len(windows[key][1]) < WINDOW_SAMPLES:
                    windows[key][1].append(rssi)
        out += [send(key) for key, w in list(windows.items()) if w[0] <= end + 1e-9]

        for (mast, s), heard in buckets.items():
            out.append(Message(start + end, f"bletracker/{mast}/{s}/rssi",
                               messages.mast_rssi(int((start + end) * 1000 + 0.5), step, (step + 1) * 200,
                                                  chip_of(masts.index(mast), s), heard)))

        # Truth every half second, whichever 200 ms step that falls in
        k = math.ceil(begin / TRUTH_S - 1e-9)
        while k * TRUTH_S < end - 1e-9:
            t = k * TRUTH_S
            for i, device in enumerate(scenario.devices):
                x, y, area, z, moving = walks[i].at(t)
                rows.append((round(start + t, 3), device.name, address_of(i + 1, device, t),
                             round(x, 3), round(y, 3), area, round(z, 3), int(moving)))
            k += 1
        yield start + end, sorted(out, key=lambda m: m.t), rows
