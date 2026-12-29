"""MQTT messages -> events. Everything here comes off the network: anything unexpected raises BadMessage."""
import base64
import json
import re
from dataclasses import dataclass

ADDRESS = re.compile(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}\Z")
ADDRESS64 = re.compile(r"[A-Za-z0-9+/]{8}\Z")      # 6 bytes in base64: case matters
NAME_MAX = 64
PAYLOAD_MAX = 64 * 1024     # about a thousand devices in one mast bucket
PROXY_MAX = 512             # one device from a proxy is about 200 bytes
PROXY_COUNT_MAX = 32        # adverts a proxy puts into one message
TIME_SKEW_S = 5.0           # how far a proxy's timestamp may be from our clock, unless set otherwise
# What was wrong with a device's name: the message's `f`. A radio sets the first two, only this app the third.
NAME_CUT, NAME_REPLACED, NAME_SANITIZED = 1, 2, 4
FLAGS_MAX = 0xFFFF          # bits not known here are kept
JOINER = "\u200d"          # not printable to Python, but part of many emoji


class BadMessage(ValueError):
    pass


class ClockOff(BadMessage):
    REASON = "timestamp too far from our clock"

    def __init__(self, offset):
        super().__init__(self.REASON)
        self.offset = offset        # seconds, positive: the radio's clock is ahead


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
    flags: int = 0
    offset: float = None        # a proxy's timestamp less our clock, s; None: it sent none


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
    flags: int = 0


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
    def __init__(self, mast_prefix="bletracker/{name}", proxy_topic="esphome/{name}/sensor/ble/state",
                 time_skew_s=TIME_SKEW_S):
        self.mast_prefix, self.proxy_topic, self.time_skew_s = mast_prefix, proxy_topic, time_skew_s
        mast = _pattern(mast_prefix).pattern
        self.mast = re.compile(mast + r"/(?:(?P<sector>[0-2])/)?(?P<what>rssi|online|adv/[0-9A-F]{12})\Z")
        self.proxy = re.compile(_pattern(proxy_topic).pattern + r"\Z")

    def subscriptions(self):
        mast = self.mast_prefix.replace("{name}", "+")
        return [f"{mast}/online", f"{mast}/+/online", f"{mast}/+/rssi", f"{mast}/+/adv/+",
                self.proxy_topic.replace("{name}", "+")]

    def radio(self, topic):
        """The radio a wanted topic is from."""
        m = self.mast.match(topic) or self.proxy.match(topic)
        return m["name"] if m else "?"

    def parse(self, topic, payload, retain=False, now=None):
        """-> a list of events; empty for a topic that isn't wanted and for retained readings.

        `now`: when the message arrived, to check a proxy's timestamp against; None: not checked.
        """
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
            return [Named(radio, sector, address, *_name(d.get("name", "")))]
        m = self.proxy.match(topic)
        if m and not retain:
            return [_proxy(m["name"], payload, now, self.time_skew_s)]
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


def _proxy(radio, payload, now, skew_s):
    """One device from a proxy. Anyone on the broker can publish this: every field is checked."""
    if len(payload) > PROXY_MAX:
        raise BadMessage("too long")
    d = _json(payload)
    address = _proxy_address(d.get("address"))
    rssi = _rssi(d.get("rssi"))
    count = _count(d.get("n", 1), PROXY_COUNT_MAX)     # adverts `rssi` is the median of
    offset = None
    if "timestamp" in d:        # without one, the message counts as of when it arrived
        offset = _timestamp(d["timestamp"], now, skew_s)
    random_ = d.get("random")       # absent from proxies that don't say
    if random_ is not None and not isinstance(random_, bool):
        raise BadMessage("bad address type")
    flags = d.get("f", 0)
    if isinstance(flags, bool) or not isinstance(flags, int) or not 0 <= flags <= FLAGS_MAX:
        raise BadMessage("bad flags")
    name, sanitized = _name(d.get("name", ""))
    return Heard(radio, None, address, rssi, count, random_, name=name,
                 flags=flags & ~NAME_SANITIZED | sanitized, offset=offset)


def _proxy_address(v):
    """Colon hex, or the 6 bytes in base64 -> upper-case colon hex."""
    if isinstance(v, str) and ADDRESS64.match(v):
        return base64.b64decode(v).hex(":").upper()
    return _address(v)


def _timestamp(v, now, skew_s):
    # NaN, infinity and huge integers fail the first test
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v < 1e12:
        raise BadMessage("bad timestamp")
    if now is None:
        return None
    if not now - skew_s <= v <= now + skew_s:
        raise ClockOff(v - now)
    return v - now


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


def _count(v, most=100000):
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= most:
        raise BadMessage("not a number of adverts")
    return v


def _name(v):
    """-> (the name as it is safe to show, NAME_SANITIZED if something had to go, else 0)."""
    if not isinstance(v, str):
        raise BadMessage("name is not text")
    clean = "".join(c for c in v if c.isprintable() or c == JOINER)
    # U+FFFD: bytes that were not UTF-8 (see _json)
    changed = clean != v or len(clean) > NAME_MAX or "\ufffd" in clean
    return clean[:NAME_MAX], NAME_SANITIZED if changed else 0
