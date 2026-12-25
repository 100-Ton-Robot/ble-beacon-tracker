# Heat map messages

Status: **draft**. Not implemented yet. Version `1`.

For one device, a heat map says how probable it is that the device is in each cell of a grid. It is what the
[tracker app](tracker_requirements.md) sends for something else to use.

## Contents

- [Messages](#messages)
- [Example](#example)
- [Heat map message](#heat-map-message)
- [Gone message](#gone-message)
- [Grid message](#grid-message)
- [Size and scale](#size-and-scale)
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
| `start` | `[x, y]` | yes | your coordinates | Centre of the first cell of the box. |
| `step` | `[dx, dy]` | yes | neither is 0 | To the next column and the next row. It can differ from one message to the next. |
| `size` | `[width, height]` | yes | whole numbers, 1 or more | The box, in cells. |
| `grid_cells` | integer | yes | `width x height` or more | Cells in the whole area **at this message's step**, inside and outside the box. |
| `peak` | number | yes | above 0, up to 1 | Probability of the most likely cell. |
| `cells` | string | yes | base64 | Exactly `width x height` bytes, each 0 to 255. |
| `outside_cell` | number | yes | above 0 | Probability of each cell outside the box. |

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
{"v": 1, "start": [-0.98, 0.975], "step": [0.04, -0.05], "size": [50, 40]}
```

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `v` | integer | yes | `1` |
| `start` | `[x, y]` | yes | Centre of the grid's first cell, in your coordinates. |
| `step` | `[dx, dy]` | yes | The finest step. Heat map messages use this or a whole multiple of it. |
| `size` | `[columns, rows]` | yes | The whole grid. |

## Size and scale

Nothing about the array is fixed. `size` gives its width and height, and `step` gives the size of a cell,
both for that message alone.

- A sharp fix is a small box of fine cells.
- A vague one would be a large box, so the app merges cells (2 x 2, 3 x 3 and so on) until the box is within a
  limit, 1024 cells by default. `step` grows to match, and `start` is the centre of the first merged cell.
- `peak`, `outside_cell` and `grid_cells` all refer to the merged cells. The lookup and the score below work
  unchanged, and scores from messages at different scales can be added.

## Coordinates

Positions are in **your** coordinates, whatever they are: metres, map pixels, -1 to 1 or 0 to 1. The site file
says how they relate to the ground, and the grid is laid out along their axes. The two steps differ when x
and y have different scales.

Cell `(col, row)` of the box, counting from 0, is centred on `start + (col * dx, row * dy)`. Its byte is number
`row * width + col` in the decoded `cells`.

```
 whole grid (grid_cells cells)
 +-------------------------------------+
 |        start                        |
 |          v                          |
 |          *---+---+---+   -> dx      |
 |          | 0 | 1 | 2 |   row 0      |
 |          +---+---+---+              |
 |          | 3 | 4 | 5 |   row 1      |     every cell out here
 |          +---+---+---+              |     has outside_cell
 |            box: size [3, 2]         |
 +-------------------------------------+
```

The numbers are byte positions in `cells`. The `*` marks the centre of cell 0, not its corner.

## Reading a cell

- Inside the box: `byte / 255 * peak`.
- A `0` byte means less than half a step, not impossible: use `0.5 / 255 * peak`.
- Outside the box: `outside_cell`.

The box holds 99 % of the probability. The rest is shared evenly over the other cells, so nothing is ever
zero. A vague reading gives a large box, which is sent with [bigger cells](#size-and-scale).

### Worked example

Where does the [example](#example) put the point `(-0.22, 0.32)`?

1. Column: `(-0.22 - -0.34) / 0.04` = 3.00, nearest whole number **3**.
2. Row: `(0.32 - 0.475) / -0.05` = 3.10, nearest whole number **3**.
3. Both are inside the 8 x 8 box, so take byte `3 * 8 + 3` = 27. It is **255**.
4. Probability: `255 / 255 * 0.089802` = **0.0898**.
5. Score: `log(0.0898 * 2000)` = **+5.19**, far better than chance.

The example's 64 bytes, decoded, row by row:

```
  0   1   2   4   4   2   1   0
  1   5  17  32  32  17   5   1
  3  19  67 127 127  67  19   3
  5  37 134 255 255 134  37   5
  5  37 134 255 255 134  37   5
  3  19  67 127 127  67  19   3
  1   5  17  32  32  17   5   1
  0   1   2   4   4   2   1   0
```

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
