# Heat map messages

Status: **draft**, version `1`. The tracker app sends it in a first, rough form: proxies only, signal falling off
with distance, no walls, no `zones`, and `calibrated` always false.

For one device, a heat map says how probable it is that the device is in each cell of a grid. It is what the
[tracker app](tracker_requirements.md) sends for something else to use.

## Contents

- [Messages](#messages)
- [Example](#example)
- [Heat map message](#heat-map-message)
- [Gone message](#gone-message)
- [Grid message](#grid-message)
- [Size and scale](#size-and-scale)
- [Areas](#areas)
- [Coordinates](#coordinates)
- [Reading a cell](#reading-a-cell)
- [When messages are sent](#when-messages-are-sent)
- [Using it to match a signal to a track](#using-it-to-match-a-signal-to-a-track)

## Messages

All are UTF-8 JSON objects, QoS 0. The prefix is a setting, `ble-tracker` by default.

| Message | Topic | Retained | Sent |
| --- | --- | --- | --- |
| [Heat map](#heat-map-message) | `<prefix>/heatmap/<ADDR>` | no | when a device's map changes, and as a heartbeat |
| [Gone](#gone-message) | `<prefix>/heatmap/<ADDR>` | no | once, when a device is no longer heard |
| [Grid](#grid-message) | `<prefix>/grid` | yes | when the app starts, and when the site changes |

`<ADDR>` in a topic is 12 upper-case hex digits, no colons. Inside a message it is `AA:BB:CC:DD:EE:FF`.
A reader tells a gone message from a heat map by `gone`, and ignores fields it does not know.

## Example

A real message made from made-up values, on a chart that runs from -1 to 1 with y pointing up. Two proxies
heard the device, which leaves two likely spots. The site has two floors, so there are two areas:

```json
{
 "v": 1,
 "ts": 1770000002.0,
 "span_s": 2.0,
 "address": "C0:FF:EE:00:00:01",
 "random": null,
 "calibrated": false,
 "step": [0.04, -0.05],
 "areas": ["floor1", "floor2"],
 "grid_cells": 4000,
 "peak": 0.075341,
 "outside_cell": 5.8e-07,
 "tables": [
  {"area": "floor1", "start": [-0.34, 0.475], "size": [7, 7], "cells": "AAEDBQMBAAEJHCkcCQEEIGmbaSAEBzWs/6w1BwUme7d7JgUCDCc6JwwCAAIFCAUCAA=="},
  {"area": "floor2", "start": [0.38, -0.125], "size": [7, 7], "cells": "AAECAwIBAAEGFB0UBgEDFkltSRYDBSV4snglBQQaVoBWGgQBCBsoGwgBAAEEBgQBAA=="}
 ],
 "radios": {"proxy_a": -67, "proxy_b": -74},
 "silent": ["proxy_c"],
 "zones": {"zone_a": 0.58, "zone_b": 0.41}
}
```

## Heat map message

"Required" fields are always there. The others may be left out.

### What and when

| Field | Type | Required | Values | Meaning |
| --- | --- | --- | --- | --- |
| `v` | integer | yes | `1` | Format version. Reject a version you don't know. |
| `ts` | number | yes | seconds, UTC | End of the window, since the Unix epoch. Fractions allowed. |
| `span_s` | number | yes | above 0 | Length of the window in seconds. |
| `address` | string | yes | `AA:BB:CC:DD:EE:FF` | The advertised address. |
| `random` | boolean or null | yes | | Random (true) or public (false) address. Null when only proxies hear it, as they don't say. |
| `calibrated` | boolean | yes | | False while default settings are in use. |

### The map

| Field | Type | Required | Values | Meaning |
| --- | --- | --- | --- | --- |
| `step` | `[dx, dy]` | yes | neither is 0 | To the next column and the next row. Shared by all tables; it can differ from one message to the next. |
| `areas` | array of strings | yes | 1 or more | The areas solved, by their names in the site file. |
| `grid_cells` | integer | yes | cells in the tables, or more | Cells in the whole area **at this message's step**, all areas together, inside and outside the tables. |
| `peak` | number | yes | above 0, up to 1 | Probability of the most likely cell in any table. Scales every table. |
| `outside_cell` | number | yes | above 0 | Probability of each cell outside all the tables. |
| `tables` | array of [tables](#table) | yes | 1 or more | The likely areas, most probable first. A list even when there is one. |

### Table

One flat rectangle of cells, in one area, around one likely place. Tables in the same area don't overlap.

| Field | Type | Required | Values | Meaning |
| --- | --- | --- | --- | --- |
| `area` | string | yes | one of `areas` | The area this table is in. |
| `start` | `[x, y]` | yes | your coordinates | Centre of the table's first cell. |
| `size` | `[width, height]` | yes | whole numbers, 1 or more | The table, in cells. |
| `cells` | string | yes | base64 | Exactly `width x height` bytes, each 0 to 255. |

### What it came from

| Field | Type | Required | Values | Meaning |
| --- | --- | --- | --- | --- |
| `radios` | object: name to number | yes | dBm | Signal from each proxy (its name) or mast sector (`mast/sector`) that heard it. |
| `silent` | array of strings | yes | may be empty | Radios that are online and did not hear it. |
| `zones` | object: zone id to number | no | 0 to 1 | Probability of each zone. Only when the map has zones. Zones left out are about 0. |

## Gone message

The device has not been heard for 10 s (a setting). Drop its map.

```json
{"v": 1, "ts": 1770000012.0, "address": "C0:FF:EE:00:00:01", "gone": true}
```

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `v` | integer | yes | `1` |
| `ts` | number | yes | When it was given up on, seconds since the Unix epoch, UTC. |
| `address` | string | yes | The address. |
| `gone` | boolean | yes | Always `true`. |

## Grid message

The whole area the app solves over. Only needed to draw it: a heat map message can be read without it.

```json
{"v": 1, "start": [-0.98, 0.975], "step": [0.04, -0.05], "size": [50, 40], "areas": ["floor1", "floor2"]}
```

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `v` | integer | yes | `1` |
| `start` | `[x, y]` | yes | Centre of the grid's first cell, in your coordinates. |
| `step` | `[dx, dy]` | yes | The finest step. Heat map messages use this or a whole multiple of it. |
| `size` | `[columns, rows]` | yes | The whole grid, the same for every area. |
| `areas` | array of strings | yes | All areas solved. |

## Size and scale

Nothing about the arrays is fixed. A message has as many tables as there are likely areas, each with its own
`size`, and `step` gives the size of a cell for that message.

- A sharp fix is one small table of fine cells.
- Separate likely areas, as from two listeners whose ranges cross twice, get a table each, so the empty space
  between them is not sent. Areas whose rectangles would overlap share one table.
- When the tables would hold too many cells together (1024 by default), the app merges cells (2 x 2, 3 x 3 and
  so on). `step` grows to match, and each `start` is the centre of the first merged cell.
- `peak`, `outside_cell` and `grid_cells` all refer to the merged cells. The lookup and the score below work
  unchanged, and scores from messages at different scales can be added.

## Areas

An area is a place a device can be, such as the ground or one floor. The app solves each 1 m above its floor
(a setting), so a message carries no heights. Areas are named in the [site file](site_file.md).

Each table is in one area. A likely place that could be on either of two floors has a table in each. All tables
share `peak`, so their values compare directly. A cell outside an area's outline has `outside_cell`.

## Coordinates

Positions are in **your** coordinates, whatever they are: metres, map pixels, -1 to 1 or 0 to 1. The site file
says how they relate to the ground, and the grid is laid out along their axes. The two steps differ when x
and y have different scales.

Cell `(col, row)` of a table, counting from 0, is centred on `start + (col * dx, row * dy)`. Its byte is number
`row * width + col` in the decoded `cells`.

```
 whole grid (grid_cells cells)
 +--------------------------------------------+
 |     tables[0].start                        |
 |       v                                    |
 |       *---+---+---+  -> dx                 |
 |       | 0 | 1 | 2 |  row 0                 |
 |       +---+---+---+                        |
 |       | 3 | 4 | 5 |  row 1                 |
 |       +---+---+---+     tables[1].start    |
 |         size [3, 2]       v                |    every cell outside
 |                           *---+---+        |    all the tables has
 |                           | 0 | 1 |        |    outside_cell
 |                           +---+---+        |
 |                           | 2 | 3 |        |
 |                           +---+---+        |
 +--------------------------------------------+
```

The numbers are byte positions in that table's `cells`. Each `*` marks the centre of cell 0, not its corner.

## Reading a cell

- Inside a table: `byte / 255 * peak`.
- A `0` byte means less than half a step, not impossible: use `0.5 / 255 * peak`.
- Outside every table: `outside_cell`.

The tables hold 99 % of the probability. The rest is shared evenly over the other cells, so nothing is ever
zero.

### Worked example

Where does the [example](#example) put the point `(0.5, -0.28)` in `floor2`?

1. The point falls in `floor2`'s table, `tables[1]`, which starts at `(0.38, -0.125)` and is 7 x 7 cells.
2. Column: `(0.5 - 0.38) / 0.04` = 3.00, nearest whole number **3**.
3. Row: `(-0.28 - -0.125) / -0.05` = 3.10, nearest whole number **3**.
4. Take byte `3 * 7 + 3` = 24. It is **178**.
5. Probability: `178 / 255 * 0.075341` = **0.0526**.
6. Score: `log(0.0526 * 4000)` = **+5.35**, far better than chance.

That table's 49 bytes, decoded, row by row:

```
  0   1   2   3   2   1   0
  1   6  20  29  20   6   1
  3  22  73 109  73  22   3
  5  37 120 178 120  37   5
  4  26  86 128  86  26   4
  1   8  27  40  27   8   1
  0   1   4   6   4   1   0
```

### When the area is not known

A tracker with cameras can usually work the area out from where the camera places the subject.

When it can't, add up the probability of that `(x, y)` over every area, then score it as
`log(sum * grid_cells / number of areas)`.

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

(or, without an area, the form under [When the area is not known](#when-the-area-is-not-known))

to the score for that track and address. Above zero is better than chance. A device that moves with a track
keeps gaining; one that sits still gains for anything near it, so movement is what separates them.

Each map stands on its own window, with no smoothing over time, so the same evidence is not counted twice.
Allow for camera delay when lining a track up with `ts`.

[`examples/decode_heatmap.py`](examples/decode_heatmap.py) does the lookup and the score.
