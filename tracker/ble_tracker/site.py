"""The site file (docs/site_file.md): where the radios are and the areas a device can be in."""
import math
import re
from dataclasses import dataclass, field

import yaml

from .inputs import ADDRESS

CARRY_HEIGHT_M = 1.0
NAME = re.compile(r"[A-Za-z0-9_-]+\Z")  # one MQTT topic level


class SiteError(ValueError):
    pass


@dataclass(frozen=True)
class Area:
    name: str
    floor: float                  # user z units
    outline: tuple = ()           # (x, y) pairs; empty = everywhere

    def contains(self, x, y):
        if not self.outline:
            return True
        inside = False
        for (x1, y1), (x2, y2) in zip(self.outline, self.outline[1:] + self.outline[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) / (y2 - y1) * (x2 - x1):
                inside = not inside
        return inside


@dataclass(frozen=True)
class Radio:
    name: str
    type: str                     # "mast" or "proxy"
    area: str
    x: float
    y: float
    z: float                      # above the floor of its area, user z units
    heading: float = 0.0          # mast: compass bearing of sector 0, degrees


@dataclass(frozen=True)
class Zone:
    name: str
    area: str
    outline: tuple                # (x, y) pairs
    links: tuple = ()             # names of zones, or of areas (their ground outside every zone)


@dataclass(frozen=True)
class Fixed:
    """A device that stays put, so where it is doesn't have to be worked out."""
    address: str
    area: str
    x: float
    y: float
    z: float                      # above the floor of its area, user z units
    name: str = ""


@dataclass(frozen=True)
class Site:
    units: tuple                  # metres per user unit (x, y, z); negative flips the axis
    areas: dict                   # name -> Area, in file order
    radios: dict                  # name -> Radio, in file order
    carry_height: float           # metres above an area's floor at which devices are solved
    rotation: float = 0.0         # compass bearing of the +y ground axis, degrees
    origin: tuple = None          # (lat, lon) or None
    map: dict = None
    zones: dict = field(default_factory=dict)     # name -> Zone; none: heat maps are not filtered

    devices: dict = field(default_factory=dict)   # address -> Fixed

    def ground(self, x, y):
        """User (x, y) -> metres on the ground."""
        return x * self.units[0], y * self.units[1]

    def position(self, x, y, area, height_m):
        """(x, y) in user units, height_m above the floor of `area` -> (x, y, z) in metres."""
        return (*self.ground(x, y), self.areas[area].floor * self.units[2] + height_m)

    def radio_position(self, name):
        r = self.radios[name]
        return self.position(r.x, r.y, r.area, r.z * self.units[2])

    def compass(self, dx_m, dy_m):
        """Compass bearing, degrees clockwise from north, of a ground offset in metres."""
        return (math.degrees(math.atan2(dx_m, dy_m)) + self.rotation) % 360.0


def _keys(what, d, required, optional=()):
    if not isinstance(d, dict):
        raise SiteError(f"{what}: expected a mapping")
    missing = [k for k in required if k not in d]
    unknown = [str(k) for k in d if k not in required and k not in optional]
    if missing:
        raise SiteError(f"{what}: missing {', '.join(missing)}")
    if unknown:
        raise SiteError(f"{what}: unknown {', '.join(unknown)}")
    return d


def _number(what, v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise SiteError(f"{what}: expected a number, got {v!r}")
    return float(v)


def _pair(what, v):
    if not isinstance(v, list) or len(v) != 2:
        raise SiteError(f"{what}: expected [x, y], got {v!r}")
    return _number(what, v[0]), _number(what, v[1])


def _name(what, v):
    if not isinstance(v, str) or not NAME.match(v):
        raise SiteError(f"{what}: a name is letters, digits, '_' and '-', got {v!r}")
    return v


def _list(what, v):
    if not isinstance(v, list) or not v:
        raise SiteError(f"{what}: expected a list with at least one entry")
    return v


def parse_site(data):
    """The site file's content (already read from YAML) -> Site. Raises SiteError."""
    _keys("site", data, ("version", "areas", "radios"), ("units", "carry_height", "origin", "map", "zones", "devices"))
    if data["version"] != 1:
        raise SiteError(f"site: unknown version {data['version']!r}")

    u = _keys("units", data.get("units", {}), (), ("x", "y", "z"))
    units = tuple(_number(f"units.{a}", u.get(a, 1.0)) for a in "xyz")
    if 0 in units or units[2] < 0:
        raise SiteError("units: x and y must not be 0, z must be above 0")

    areas = {}
    for i, a in enumerate(_list("areas", data["areas"])):
        what = f"areas[{i}]"
        _keys(what, a, ("name", "floor"), ("outline",))
        name = _name(what, a["name"])
        outline = a.get("outline", [])
        if "outline" in a and (not isinstance(outline, list) or len(outline) < 3):
            raise SiteError(f"{what}.outline: needs at least 3 points")
        if name in areas:
            raise SiteError(f"{what}: {name} is listed twice")
        areas[name] = Area(name, _number(f"{what}.floor", a["floor"]),
                           tuple(_pair(f"{what}.outline", p) for p in outline))

    site_map = data.get("map")
    positions = "file"
    if site_map is not None:
        _keys("map", site_map, ("file", "units_per_metre", "origin"), ("positions",))
        if _number("map.units_per_metre", site_map["units_per_metre"]) <= 0:
            raise SiteError("map.units_per_metre: must be above 0")
        _pair("map.origin", site_map["origin"])
        positions = site_map.get("positions", "file")
        if positions not in ("file", "markers"):
            raise SiteError("map.positions: file or markers")
    if positions == "markers":
        raise SiteError("map.positions: reading markers from the map is not implemented yet")

    radios = {}
    for i, r in enumerate(_list("radios", data["radios"])):
        what = f"radios[{i}]"
        required = ["name", "type", "x", "y", "z"] + (["area"] if len(areas) > 1 else [])
        _keys(what, r, required, ("area", "heading"))
        name = _name(what, r["name"])
        if r["type"] not in ("mast", "proxy"):
            raise SiteError(f"{what}.type: mast or proxy")
        if "heading" in r and r["type"] != "mast":
            raise SiteError(f"{what}.heading: only a mast has one")
        area = r.get("area", next(iter(areas)))
        if area not in areas:
            raise SiteError(f"{what}.area: no area called {area!r}")
        if name in radios:
            raise SiteError(f"{what}: {name} is listed twice")
        radios[name] = Radio(name, r["type"], area, *(_number(f"{what}.{k}", r[k]) for k in "xyz"),
                             _number(f"{what}.heading", r.get("heading", 0.0)))

    zones = {}
    for i, z in enumerate(_list("zones", data["zones"]) if "zones" in data else []):
        what = f"zones[{i}]"
        _keys(what, z, ("name", "area", "outline"), ("links",))
        name = _name(what, z["name"])
        outline, links = z["outline"], z.get("links", [])
        if not isinstance(outline, list) or len(outline) < 3:
            raise SiteError(f"{what}.outline: needs at least 3 points")
        if not isinstance(links, list):
            raise SiteError(f"{what}.links: expected a list")
        if name in zones or name in areas:
            raise SiteError(f"{what}: {name} is already the name of a zone or an area")
        if z["area"] not in areas:
            raise SiteError(f"{what}.area: no area called {z['area']!r}")
        zones[name] = Zone(name, z["area"], tuple(_pair(f"{what}.outline", p) for p in outline),
                           tuple(_name(f"{what}.links", n) for n in links))
    for zone in zones.values():
        for other in zone.links:
            if other not in zones and other not in areas:
                raise SiteError(f"zones: {zone.name} links to {other}, which is no zone or area")

    devices = {}
    for i, d in enumerate(_list("devices", data["devices"]) if "devices" in data else []):
        what = f"devices[{i}]"
        _keys(what, d, ("address", "area", "x", "y", "z"), ("name",))
        address = d["address"].upper() if isinstance(d["address"], str) else ""
        if not ADDRESS.match(address):
            raise SiteError(f"{what}.address: expected AA:BB:CC:DD:EE:FF, got {d['address']!r}")
        if address in devices:
            raise SiteError(f"{what}: {address} is listed twice")
        if d["area"] not in areas:
            raise SiteError(f"{what}.area: no area called {d['area']!r}")
        devices[address] = Fixed(address, d["area"], *(_number(f"{what}.{k}", d[k]) for k in "xyz"),
                                 str(d.get("name", "")))

    o = _keys("origin", data.get("origin", {}), (), ("lat", "lon", "rotation"))
    if ("lat" in o) != ("lon" in o):
        raise SiteError("origin: give both lat and lon, or neither")
    carry = _number("carry_height", data.get("carry_height", CARRY_HEIGHT_M))
    return Site(units, areas, radios, carry, _number("origin.rotation", o.get("rotation", 0.0)),
                (_number("origin.lat", o["lat"]), _number("origin.lon", o["lon"])) if "lat" in o else None,
                site_map, zones, devices)


def load_site(path):
    with open(path, encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise SiteError(f"{path}: not valid YAML: {e}") from None
    return parse_site(data)
