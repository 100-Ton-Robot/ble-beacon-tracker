"""MQTT messages -> events. Everything here comes off the network: anything unexpected raises BadMessage."""
import json
import re
from dataclasses import dataclass

ADDRESS = re.compile(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}\Z")
NAME_MAX = 64
PAYLOAD_MAX = 64 * 1024     # about a thousand devices in one mast bucket


class BadMessage(ValueError):
    pass


@dataclass(frozen=True)
class Heard:
    """One device as one radio (sector None) or mast sector heard it."""
    radio: str
    sector: int
    address: str
    rssi: float
    count: int
    random: bool = None       # None: the source doesn't say
    name: str = ""
    tx_1m: int = None


@dataclass(frozen=True)
class Alive:
    """A mast sector sent a bucket, whatever was in it."""
    radio: str
    sector: int


@dataclass(frozen=True)
class Named:
    radio: str
    sector: int
    address: str
    name: str


@dataclass(frozen=True)
class Online:
    radio: str
    sector: int               # None: the whole mast
    online: bool


def _pattern(template):
    """'esphome/{name}/sensor/ble/state' -> a regex with a group for {name}."""
    if template.count("{name}") != 1:
        raise ValueError(f"topic pattern needs one {{name}}: {template!r}")
    before, after = template.split("{name}")
    return re.compile(re.escape(before) + r"(?P<name>[^/]+)" + re.escape(after))


class Parser:
    def __init__(self, mast_prefix="bletracker/{name}", proxy_topic="esphome/{name}/sensor/ble/state"):
        self.mast_prefix, self.proxy_topic = mast_prefix, proxy_topic
        mast = _pattern(mast_prefix).pattern
        self.mast = re.compile(mast + r"/(?:(?P<sector>[0-2])/)?(?P<what>rssi|online|adv/[0-9A-F]{12})\Z")
        self.proxy = re.compile(_pattern(proxy_topic).pattern + r"\Z")

    def subscriptions(self):
        mast = self.mast_prefix.replace("{name}", "+")
        return [f"{mast}/online", f"{mast}/+/online", f"{mast}/+/rssi", f"{mast}/+/adv/+",
                self.proxy_topic.replace("{name}", "+")]

    def parse(self, topic, payload, retain=False):
        """-> a list of events; empty for a topic that isn't wanted and for retained readings."""
        m = self.mast.match(topic)
        if m:
            radio, what = m["name"], m["what"]
            sector = None if m["sector"] is None else int(m["sector"])
            if what == "online":
                if payload not in (b"online", b"offline", b""):
                    raise BadMessage("online: neither online nor offline")
                return [Online(radio, sector, payload == b"online")]
            if retain:
                return []
            if sector is None:
                return []
            if what == "rssi":
                return [Alive(radio, sector)] + self._bucket(radio, sector, _json(payload))
            d = _json(payload)
            address = "%s:%s:%s:%s:%s:%s" % tuple(what[4 + i:6 + i] for i in range(0, 12, 2))
            return [Named(radio, sector, address, _name(d.get("name", "")))]
        m = self.proxy.match(topic)
        if m and not retain:
            d = _json(payload)
            # n: how many adverts `rssi` stands for (the ESPHome package sends their median once a second)
            random_ = d.get("random")       # absent from proxies that don't say
            if random_ is not None and not isinstance(random_, bool):
                raise BadMessage("bad address type")
            return [Heard(m["name"], None, _address(d.get("address")), _rssi(d.get("rssi")), _count(d.get("n", 1)),
                          random_, name=_name(d.get("name", "")))]
        return []

    def _bucket(self, radio, sector, d):
        devs = d.get("devs")
        if not isinstance(devs, list):
            raise BadMessage("rssi: no devs list")
        out = []
        for row in devs:
            if not isinstance(row, list) or len(row) < 7:
                raise BadMessage("rssi: a devs entry is too short")
            address, random_, _, mean, _, count, tx_1m = row[:7]
            if not isinstance(random_, bool):
                raise BadMessage("rssi: bad address type")
            out.append(Heard(radio, sector, _address(address), _rssi(mean), _count(count), random_,
                             tx_1m=None if tx_1m is None else int(_rssi(tx_1m))))
        return out


def _json(payload):
    if len(payload) > PAYLOAD_MAX:
        raise BadMessage("too long")
    try:
        # A radio may cut a device's name in the middle of a character: keep the reading
        d = json.loads(payload.decode("utf-8", "replace"))
    except (ValueError, RecursionError):
        raise BadMessage("not JSON") from None
    if not isinstance(d, dict):
        raise BadMessage("not a JSON object")
    return d


def _address(v):
    if not isinstance(v, str) or not ADDRESS.match(v.upper()):
        raise BadMessage("not an address")
    return v.upper()


def _rssi(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not -130 <= v <= 30:     # NaN fails this too
        raise BadMessage("not a signal strength")
    return float(v)


def _count(v):
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 100000:
        raise BadMessage("not a number of adverts")
    return v


def _name(v):
    if not isinstance(v, str):
        raise BadMessage("name is not text")
    return "".join(c for c in v if c.isprintable())[:NAME_MAX]
