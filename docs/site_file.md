# Site file

One YAML file saying where the radios are and which places a device can be in. The
[tracker app](tracker_requirements.md) reads it for calibration and heat maps, and the simulator reads it from
the start. A complete example, for a made-up site, is [`tracker/sample/site.yaml`](../tracker/sample/site.yaml),
with its drawing beside it.

```yaml
version: 1
areas:
  - {name: ground, floor: 0.0}
  - {name: floor1, floor: 0.6, outline: [[0, 0], [12, 0], [12, 9], [0, 9]]}
radios:
  - {name: mast1,   type: mast,  area: floor1, x: 6.0,  y: 4.5, z: 2.4, heading: 30}
  - {name: proxy_a, type: proxy, area: ground, x: 16.0, y: 4.5, z: 1.8}
```

## Measuring

- `x` and `y` are positions on a flat plan, from any point you choose.
- A radio's `z` is its height above the floor or ground **right under it**: a tape measurement. No terrain
  data is needed, even on a slope.
- An area's `floor` is its rough height compared with the others. It tells upstairs from downstairs; half a
  metre either way makes no difference.

## Fields

"Required" fields must be there. Anything not listed here is an error, so a typing mistake is not ignored.
Names are letters, digits, `_` and `-`.

### Top level

| Field | Required | Meaning |
| --- | --- | --- |
| `version` | yes | `1` |
| `areas` | yes | 1 or more [areas](#area) |
| `radios` | yes | 1 or more [radios](#radio) |
| `units` | no | [Units](#units) of your `x`, `y` and `z` |
| `carry_height` | no | Metres above an area's floor at which devices are solved. Default 1 |
| `origin` | no | [Where the site is](#origin) |
| `map` | no | [A drawing of the site](#map) |
| `zones` | no | [Zones](#zones) and which lead to which |
| `devices` | no | [Devices that stay put](#devices) |

### Area

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Used in heat map messages |
| `floor` | yes | Height of its floor, `z` units, up positive |
| `outline` | no | 3 or more `[x, y]` points. Without one the area is everywhere |

### Zones

Rooms, stairs and other places, and the ways between them. With zones, the app filters its heat maps: a device's
probability moves only between neighbouring cells of a zone, and from one zone to another only where they are
linked. It is not held absolutely: a small share can turn up anywhere.

```yaml
zones:
  - {name: hall,   area: floor1, outline: [[0, 0], [2, 0], [2, 9], [0, 9]], links: [room, stairs]}
  - {name: room,   area: floor1, outline: [[2, 0], [8, 0], [8, 9], [2, 9]]}
  - {name: stairs, area: floor1, outline: [[0, 9], [2, 9], [2, 12], [0, 12]], links: [floor2]}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Not the name of an area |
| `area` | yes | The area it is in |
| `outline` | yes | 3 or more `[x, y]` points |
| `links` | no | Zones it leads to, and areas, meaning their ground outside every zone. A link works both ways |

Zones in different areas are linked where their outlines lie beside or over each other. A cell within 1 m of a
zone and in none belongs to it, so walls can be left between outlines. Stairs that lie over one another on the
plan can overlap.

### Devices

Devices that stay put, such as sensors. Their heat map is where you say they are, and they are always recorded,
so their readings can be used for calibration.

```yaml
devices:
  - {address: "AA:BB:CC:DD:EE:FF", name: door_sensor, area: floor1, x: 2.0, y: 0.0, z: 2.1}
```

`address` and `area` are required, as are `x`, `y` and `z` (height above the area's floor); `name` is optional.

### Radio

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Its MQTT name: `<mast>` in `bletracker/<mast>/...`, `<name>` in `esphome/<name>/...` |
| `type` | yes | `mast` or `proxy` |
| `x`, `y` | yes | Position, your units |
| `z` | yes | Height above the floor of its area, or the ground under it |
| `area` | with 2 or more areas | The area it is in, which `z` is measured from |
| `heading` | no, mast only | Compass bearing of sector 0's face, degrees. Sectors 1 and 2 are 120 and 240 degrees further clockwise, seen from above. Default 0 |

### Units

Each is metres per unit of yours, default 1. A negative `x` or `y` flips that axis, for coordinates such as
drawing units where y points down. `z` is above 0.

```yaml
units: {x: 0.025, y: -0.025, z: 1.0}   # 40 units to the metre, y down
```

Radio positions, outlines, floors and heat map messages all use your units.

### Origin

| Field | Required | Meaning |
| --- | --- | --- |
| `rotation` | no | Compass bearing of the +y direction on the ground (after `units`). Default 0: +y is north |
| `lat`, `lon` | no, together | Latitude and longitude of the point `(0, 0)` |

### Map

| Field | Required | Meaning |
| --- | --- | --- |
| `file` | yes | An SVG file, beside the site file |
| `units_per_metre` | yes | Drawing units in one metre |
| `origin` | yes | `[u, v]`: the drawing point of the site's `(0, 0)` |
| `positions` | no | `file` (default): radios are typed here. `markers`: read from the drawing's `Radios` layer (not implemented yet) |

A point `(X, Y)` in metres on the ground is at drawing point `(u + X * units_per_metre, v - Y * units_per_metre)`.
