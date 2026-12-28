# Strategy results: one house

What [`strategies.py`](STRATEGIES.md) gave on one wood-frame house with a basement, two floors and a garage, in
December 2026. It says which ideas are worth trying next, not how well the tracker will do elsewhere.

## Data

- ESPHome proxies only: smart plugs, small ESP32-C3 and ESP32 boards, indoors and out. No two installations alike.
- Three walks with one beacon at +9 dBm, about a minute at each spot: 27 spot visits, some places visited twice.
- Radio-to-radio runs: each radio in turn beacons and the others listen (210 links).
- One held-out capture: a beacon left still for hours, of which the first hour is scored. It is **one spot**.

## What it shows

- **Fitted walls, offsets and compass sectors did best:** median error 1.54 m against 2.29 m for the tracker's fixed
  numbers, better at 18 spots and worse at 4.
- **Offsets for each radio did more than walls.** Walls alone made more spots worse than better. Fitted, the wall
  losses came out at about a fifth of the assumed table and the floor losses at zero.
- **No method gives an honest 90 % region at a useful size.** The tracker's numbers hold the true spot 10 % of the time
  in a 9 m² region. A larger allowance and a lower filter weight raise that, but reaching 80 % or more took 63 to
  155 m².
- **The still capture did not improve.** No model placed it closer than the tracker does now (1.66 m).

## Before relying on it

- 27 spot visits in one house is little, and about two dozen variants were scored on them, so the best row is biased
  upwards. Differences of a few tenths of a metre are within that noise.
- The allowance and filter weight were not chosen on separate data.
- The walls come from a drawing, with assumed loss values scaled by one fitted number.

## Strategies

| Strategy | Median error, m | Mean error, m | Spots better / worse | Right area | In 90 % region | Region, m² | Held-out capture error, m | Held-out in 90 % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strongest_radio | 2.97 | 2.93 | 6 / 18 | - | - | - | 1.89 | - |
| tracker_today | 2.29 | 2.30 | 0 / 0 | 63% | 10% | 9 | 1.66 | 1% |
| fitted_distance | 2.10 | 2.31 | 5 / 6 | 55% | 8% | 10 | 1.66 | 1% |
| walls | 1.94 | 2.39 | 5 / 12 | 48% | 26% | 5 | 2.00 | 31% |
| offsets | 2.11 | 2.10 | 10 / 3 | 47% | 17% | 8 | 1.66 | 2% |
| walls_offsets | 1.84 | 1.90 | 17 / 6 | 48% | 20% | 6 | 2.00 | 3% |
| walls_offsets_sectors | 1.54 | 1.72 | 18 / 4 | 61% | 21% | 5 | 1.66 | 3% |
| walls_offsets_allowance | 1.84 | 1.90 | 16 / 5 | 56% | 21% | 5 | 2.00 | 2% |
| walls_offsets_sectors_allowance | 1.72 | 1.72 | 17 / 5 | 60% | 19% | 4 | 2.00 | 1% |

## What the fit learns from

| Strategy | Median error, m | Mean error, m | Spots better / worse | Right area | In 90 % region | Region, m² | Held-out capture error, m | Held-out in 90 % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| walls_offsets, fitted on links | 1.65 | 1.73 | 17 / 6 | 51% | 16% | 4 | 2.00 | 5% |
| walls_offsets, fitted on walks | 1.75 | 2.06 | 12 / 6 | 55% | 29% | 6 | 2.00 | 7% |
| walls_offsets, fitted on both | 1.84 | 1.90 | 17 / 6 | 48% | 20% | 6 | 2.00 | 3% |
| walls_offsets_sectors, fitted on links | 1.60 | 1.70 | 18 / 4 | 55% | 14% | 4 | 1.66 | 3% |
| walls_offsets_sectors, fitted on walks | 1.81 | 1.96 | 16 / 5 | 67% | 31% | 6 | 2.00 | 1% |
| walls_offsets_sectors, fitted on both | 1.54 | 1.72 | 18 / 4 | 61% | 21% | 5 | 1.66 | 3% |

## Allowance and filter weight

| Strategy | Median error, m | Mean error, m | Spots better / worse | Right area | In 90 % region | Region, m² | Held-out capture error, m | Held-out in 90 % |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| tracker_today, allowance 6 dB, filter weight 0.5 | 2.29 | 2.30 | 0 / 0 | 63% | 10% | 9 | 1.66 | 1% |
| tracker_today, allowance 6 dB, filter weight 0.2 | 2.19 | 2.33 | 5 / 5 | 61% | 27% | 16 | 1.66 | 1% |
| tracker_today, allowance 6 dB, filter weight 0.05 | 2.31 | 2.29 | 10 / 8 | 56% | 63% | 47 | 1.66 | 5% |
| tracker_today, allowance 10 dB, filter weight 0.5 | 2.31 | 2.27 | 7 / 4 | 61% | 32% | 17 | 1.66 | 1% |
| tracker_today, allowance 10 dB, filter weight 0.2 | 2.08 | 2.19 | 10 / 7 | 59% | 54% | 34 | 1.66 | 3% |
| tracker_today, allowance 10 dB, filter weight 0.05 | 2.31 | 2.42 | 12 / 10 | 67% | 80% | 94 | 2.33 | 98% |
| tracker_today, allowance 15 dB, filter weight 0.5 | 2.24 | 2.23 | 10 / 7 | 61% | 50% | 29 | 1.66 | 3% |
| tracker_today, allowance 15 dB, filter weight 0.2 | 2.21 | 2.25 | 11 / 10 | 61% | 72% | 60 | 2.33 | 12% |
| tracker_today, allowance 15 dB, filter weight 0.05 | 2.73 | 3.11 | 10 / 12 | 72% | 86% | 155 | 2.33 | 100% |
| walls_offsets, allowance 6 dB, filter weight 0.5 | 1.84 | 1.90 | 17 / 6 | 48% | 20% | 6 | 2.00 | 3% |
| walls_offsets, allowance 6 dB, filter weight 0.2 | 1.84 | 1.83 | 16 / 5 | 53% | 39% | 10 | 2.00 | 12% |
| walls_offsets, allowance 6 dB, filter weight 0.05 | 1.95 | 1.97 | 13 / 8 | 58% | 68% | 29 | 2.00 | 90% |
| walls_offsets, allowance 10 dB, filter weight 0.5 | 1.92 | 1.90 | 15 / 7 | 54% | 41% | 10 | 2.00 | 14% |
| walls_offsets, allowance 10 dB, filter weight 0.2 | 1.72 | 1.83 | 15 / 6 | 58% | 62% | 21 | 2.00 | 55% |
| walls_offsets, allowance 10 dB, filter weight 0.05 | 2.31 | 2.09 | 11 / 8 | 69% | 73% | 63 | 2.58 | 100% |
| walls_offsets, allowance 15 dB, filter weight 0.5 | 1.72 | 1.81 | 15 / 5 | 58% | 60% | 18 | 2.00 | 40% |
| walls_offsets, allowance 15 dB, filter weight 0.2 | 2.01 | 2.10 | 12 / 8 | 62% | 74% | 38 | 2.58 | 84% |
| walls_offsets, allowance 15 dB, filter weight 0.05 | 2.26 | 2.86 | 11 / 12 | 74% | 86% | 117 | 2.58 | 100% |

## Tried earlier, with other scripts

Same house, different scoring, so these numbers don't compare with the tables above.

| Idea | Result |
| --- | --- |
| One wall and floor loss for each material, fitted on radio-to-radio runs | no better on walks |
| A strong side and a weak side for each radio, fitted on radio-to-radio runs | held-out link error 8.17 to 8.18 dB: no gain |
| 20 s signal window instead of 5 s | peak jumps gone, error unchanged (2.3 m) |
| Kalman filter on each radio's signal | settled error 2.0 m against 2.3 m with the 5 s window, one walk |

## Not tried

- An allowance set by hand for a side that is known to be blocked.
- Listeners of each hardware type side by side, turned through four directions, to separate hardware from place.
- Signals from both ends of a link in one walk, or a second beacon type.
