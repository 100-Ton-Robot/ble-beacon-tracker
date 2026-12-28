# Comparing ways to model the radios

`strategies.py` replays walks to known spots with the tracker's own filter, once for each way of predicting the
signal, so they can be compared on the same data. `score.py` ([README](README.md)) hides one radio at a time
instead; this one carries a beacon to places where no radio is.

```sh
pip install numpy pyyaml
python3 strategies.py STUDY.yaml
python3 -m pytest test_strategies.py
```

Results from one house: [RESULTS.md](RESULTS.md).

## Study file

Paths are relative to the study file.

```yaml
site: site.yaml              # docs/site_file.md, with every radio's position
drawing: drawing.svg         # optional, with materials: the walls (README.md, "Drawing")
materials: materials.yaml
links: [runs/one]            # optional radio-to-radio runs (README.md, "Run folder")
walks: [{folder: walk1}, {folder: walk2}, {folder: walk3}]     # two or more
holdouts: [{folder: still, carry_m: 1.2, limit_s: 3600}]       # optional, never fitted
```

A walk folder holds `readings.csv` (`second,radio,rssi`) and `spots.csv` (`name,start_s,end_s,x,y,area,score_area`):
where the beacon stood, between which seconds, in the site file's units. `score_area` is `no` for a spot whose area
can't be judged, such as a stair landing.

## Strategies

| Name | The expected signal |
| --- | --- |
| `strongest_radio` | none: the position of the radio that hears the beacon best |
| `tracker_today` | the tracker's fixed level and fall-off with distance, 6 dB allowance |
| `fitted_distance` | level and fall-off fitted |
| `walls` | plus wall and floor losses from the drawing, each scaled by one fitted number |
| `offsets` | fitted distance plus one offset for each radio (no walls) |
| `walls_offsets` | walls and offsets |
| `…_sectors` | plus a correction for each radio in each compass quadrant, held near zero where there is no data |
| `…_allowance` | the allowance for signal error differs by radio and quadrant, from how far the fit misses there |

## How they are scored

- Each walk is scored by a model fitted without it (radio-to-radio runs are always used). Held-out captures are
  scored by a model fitted on all the walks, and never fitted themselves.
- **Median and mean error:** over spots; each spot's error is its median second.
- **Right area:** share of seconds with the peak in the right area (floor), averaged over spots.
- **Spots better / worse:** spots whose error differs from `tracker_today`'s by more than 0.25 m.
- **Region:** median size of the 90 % region. Coverage means little without it: a region the size of the house
  always holds the true spot.
- **In 90 % region:** share of seconds where the true cell is inside the smallest set of cells holding 90 % of the
  probability. An honest map scores near 90 %.

The command also writes `results.md` and `fitted.yaml` (the model fitted on everything, radio by radio) beside the
study file. `fitted.yaml` and the walk files describe a building: keep them private if the building is.
