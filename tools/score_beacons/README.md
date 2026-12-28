# Scoring a beacon run

How well can radios at known places locate a beacon? `score.py` takes a recording in which radios beaconed one at
a time, hides each in turn, locates it from the others and reports the error. Use it to compare drawings, materials
and settings before trusting positions.

To compare models on walks to known spots, use [`strategies.py`](STRATEGIES.md).

It is an offline experiment, not part of the tracker app, and its formula is a simplified form of the one in
[`docs/tracker_requirements.md`](../../docs/tracker_requirements.md) (proxies only, no antenna patterns).

## Run

```sh
pip install numpy pyyaml
python3 score.py RUN_FOLDER --drawing plan.svg --materials materials.yaml
python3 -m pytest test_score.py
```

## Run folder

| File | Content |
| --- | --- |
| `site.yaml` | a [site file](../../docs/site_file.md) with every radio's position |
| `recording.jsonl.gz` | a tracker app [recording](../../docs/recording_format.md) |
| `steps.json` | `{"steps": [{"kind": "beacon", "radio": "proxy_a", "address": "AA:BB:..", "start": t, "end": t}]}` |

Each step says when one radio was beaconing and from which address; `t` is Unix time, as in the recording.

## Drawing

Optional. Without one, the `walls` methods are the same as distance only. It is an SVG floor plan; the scorer reads
only the shapes in the layer named `RF`, and knows each one by its CSS classes, so the style sheet that colours the
drawing also says what is in it. See [`example_drawing.svg`](example_drawing.svg).

| Class | Meaning |
| --- | --- |
| `Wall` | a wall along the shape's edges. Walls lying on top of each other count once, with their mean loss |
| `Outside` | with `Wall`: an outside face, which adds `outside_extra` |
| `Floor` | a floor or ceiling filling the shape, at the bottom of its level |
| `Block` | something solid, such as a chimney, counted once however many faces a path crosses |
| `Level_…` | which heights the shape covers; several are allowed. Named in the materials file |
| `Material_…` | its loss, named in the materials file. An `Outside` wall may leave it out |

Shapes are `path` (straight lines only), `rect`, `polygon`, `polyline` or `line`. Positions are converted with the
site file's `map` section, so that is required.

[`materials.yaml`](materials.yaml) gives the height range of each level, in the site file's `z` units, and the loss
of each material in dB. The values are rough starting points, not measurements: copy the file and edit it.

## Output

In `RUN_FOLDER/score/`: `report.txt`, `results.json`, copies of the settings and materials used, and with `--drawing`
`map.svg` (dot: real position, cross: guess with walls, ring: guess from distance only).

## Reading the result

- A radio's own mounting spot is not where people carry things. A walk to known spots is a better test.
- With few radios, many fitted values rest on a few paths. Compare methods on more than one run.
- Trying many drawings or materials against the same run will bias the result towards the one you keep.

A recording holds the address of every device in range, neighbours' included. Don't publish it.
