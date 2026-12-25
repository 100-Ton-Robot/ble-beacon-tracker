# Heat map messages

Status: **draft**. Not implemented yet. Version `1`.

For one device, a heat map says how probable it is that the device is in each cell of a grid. It is what the
[tracker app](tracker_requirements.md) sends for something else to use.

## Topic

`<prefix>/heatmap/<ADDR>`, default prefix `ble-tracker`, QoS 0, not retained. `<ADDR>` is 12 upper-case hex
digits, no colons.

## Example

A real message made from made-up values, on a chart that runs from -1 to 1 with y pointing up:

```json
{
 "v": 1,
 "ts": 1770000002.0,
 "span_s": 2.0,
 "address": "C0:FF:EE:00:00:01",
 "random": true,
 "calibrated": false,
 "start": [-0.34, 0.475],
 "step": [0.04, -0.05],
 "size": [8, 8],
 "grid_cells": 2000,
 "peak": 0.089802,
 "cells": "AAECBAQCAQABBREgIBEFAQMTQ39/QxMDBSWG//+GJQUFJYb//4YlBQMTQ39/QxMDAQURICARBQEAAQIEBAIBAA==",
 "outside_cell": 8.4e-07,
 "radios": {"mast1/0": -67, "proxy_a": -74},
 "silent": ["proxy_b"],
 "zones": {"zone_a": 0.7, "zone_b": 0.2}
}
```

## Fields

| Field | Type | Meaning |
| --- | --- | --- |
| `v` | integer | Format version, `1`. Reject a version you don't know. |
| `ts` | number | End of the window, seconds since the Unix epoch, UTC. |
| `span_s` | number | Length of the window. |
| `address` | string | `AA:BB:CC:DD:EE:FF`. |
| `random` | boolean or null | Random address (true) or public (false). Null when only proxies hear it, as they don't say. |
| `calibrated` | boolean | False while defaults are in use. |
| `start` | `[x, y]` | Centre of the first cell of the box, in your coordinates. |
| `step` | `[dx, dy]` | To the next column and the next row. A negative `dy` means y points up; positive means down, as in SVG. |
| `size` | `[width, height]` | The box, in cells. |
| `grid_cells` | integer | Cells in the whole grid, inside and outside the box. |
| `peak` | number | Probability of the most likely cell. |
| `cells` | string | Base64 of `width x height` bytes, row by row from `start`. |
| `outside_cell` | number | Probability of each cell outside the box. |
| `radios` | object | Signal in dBm from each radio or mast sector that heard it. |
| `silent` | array | Radios that are online and did not hear it. |
| `zones` | object | Probability of each zone, when the map has zones. Absent otherwise. |

## Coordinates

Positions are in **your** coordinates, whatever they are: metres, map pixels, -1 to 1 or 0 to 1. The site file
says how they relate to the ground, and the grid is laid out along their axes. The two steps differ when x
and y have different scales.

Cell `(col, row)` of the box is centred on `start + (col * dx, row * dy)`.

## Reading a cell

- Inside the box: `byte / 255 * peak`.
- A `0` byte means less than half a step, not impossible: use `0.5 / 255 * peak`.
- Outside the box: `outside_cell`.

The box holds 99 % of the probability. The rest is shared evenly over the other cells, so nothing is ever
zero. A vague reading gives a large box, up to the whole grid.

## When messages are sent

A new map is sent when it differs enough from the **last one sent**, so that slow drift still gets through.
The difference is the share of probability that has moved (half the sum of the absolute differences over
the whole grid). The default threshold is 10 %.

| You receive | It means |
| --- | --- |
| Nothing new | The last map still holds, for each window that passes. |
| The same format again, at least every 30 s | Still heard. A reader that has just started catches up. |
| `{"v": 1, "ts": 1770000012.0, "address": "C0:FF:EE:00:00:01", "gone": true}` | Not heard for 10 s. Drop the map. |

A reader should also drop a map it has not had refreshed for twice the heartbeat, and all of them when the
app's `status` goes offline.

Window length (2 s), threshold, heartbeat and the `gone` time are settings.

## Using it to match a signal to a track

For each window, look up the cell where the track is and add

    log(probability of that cell * grid_cells)

to the score for that track and address. Above zero is better than chance. A device that moves with a track
keeps gaining; one that sits still gains for anything near it, so movement is what separates them.

Each map stands on its own window, with no smoothing over time, so the same evidence is not counted twice.
Allow for camera delay when lining a track up with `ts`.

[`examples/decode_heatmap.py`](examples/decode_heatmap.py) does the lookup and the score.
