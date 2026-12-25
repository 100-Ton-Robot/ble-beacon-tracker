"""The scenario file: the truth of a simulated run, which the app is not given."""
from dataclasses import dataclass, fields
from pathlib import Path

import yaml

from ..site import SiteError, _keys, _list, _number, _pair, load_site
from .radio import Model, Slab

KINDS = ("ibeacon", "eddystone", "named", "silent")
ADDRESSES = ("static", "public", "rotating")


@dataclass(frozen=True)
class Point:
    x: float
    y: float
    area: str
    wait: float = 0.0


@dataclass(frozen=True)
class Device:
    name: str
    kind: str                  # ibeacon / eddystone send their 1 m power; named and silent don't
    tx_1m: int                 # what a 0 dBi radio hears at 1 m
    interval: float            # seconds between adverts
    address: str               # static, public or rotating
    path: tuple                # Points, walked round and round; one point = still
    speed: float = 1.2         # m/s
    height: float = 1.0        # metres above the floor
    rotate_s: float = 0.0


@dataclass(frozen=True)
class Scenario:
    site: object
    duration: float
    model: Model
    slabs: tuple
    devices: tuple


def load_scenario(path):
    path = Path(path)
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    _keys("scenario", data, ("version", "site", "devices"), ("duration", "radio", "slabs"))
    if data["version"] != 1:
        raise SiteError(f"scenario: unknown version {data['version']!r}")
    site = load_site(path.parent / data["site"])
    radio = _keys("radio", data.get("radio", {}), (), tuple(f.name for f in fields(Model)))
    model = Model(**{k: _number(f"radio.{k}", v) for k, v in radio.items()})

    slabs = []
    for i, s in enumerate(data.get("slabs", [])):
        _keys(f"slabs[{i}]", s, ("height", "loss_db", "outline"))
        slabs.append(Slab(_number("height", s["height"]) * site.units[2], _number("loss_db", s["loss_db"]),
                          tuple(site.ground(*_pair("outline", p)) for p in s["outline"])))

    devices = []
    for i, d in enumerate(_list("devices", data["devices"])):
        what = f"devices[{i}]"
        _keys(what, d, ("name", "kind", "path"),
              ("tx_1m", "interval", "address", "speed", "height", "rotate_s"))
        points = []
        for p in _list(f"{what}.path", d["path"]):
            _keys(f"{what}.path", p, ("x", "y", "area"), ("wait",))
            if p["area"] not in site.areas:
                raise SiteError(f"{what}.path: no area called {p['area']!r}")
            points.append(Point(_number("x", p["x"]), _number("y", p["y"]), p["area"],
                                _number("wait", p.get("wait", 0))))
        address = d.get("address", "static")
        if d["kind"] not in KINDS or address not in ADDRESSES:
            raise SiteError(f"{what}: kind is one of {KINDS}, address one of {ADDRESSES}")
        dev = Device(str(d["name"]), d["kind"], int(_number("tx_1m", d.get("tx_1m", -59))),
                     _number("interval", d.get("interval", 0.5)), address, tuple(points),
                     _number("speed", d.get("speed", 1.2)), _number("height", d.get("height", 1.0)),
                     _number("rotate_s", d.get("rotate_s", 0)))
        if dev.interval < 0.02 or dev.speed <= 0 or (address == "rotating") != (dev.rotate_s > 0):
            raise SiteError(f"{what}: interval from 0.02, speed above 0, rotate_s only (and always) with rotating")
        devices.append(dev)
    return Scenario(site, _number("duration", data.get("duration", 90)), model, tuple(slabs), tuple(devices))
