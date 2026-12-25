# Tracker app

The Home Assistant app in [`../docs/tracker_requirements.md`](../docs/tracker_requirements.md). **The app
itself is not written yet.** What's here: the site file, the recording format, and a simulator with a sample
site, so the app can be built and tried with no radios.

Needs Python 3.10 or newer and PyYAML; publishing to a broker also needs paho-mqtt.

## Sample data

[`sample/`](sample/) is a made-up house with a shed and a yard, one mast, five proxies and seven devices:

| File | What |
| --- | --- |
| `site.yaml`, `drawing.svg` | The [site file](../docs/site_file.md) and its drawing: what the app is told |
| `scenario.yaml` | The truth: losses, devices and where they walk. The app is not given this |
| `run.jsonl.gz` | 90 s of messages from that scenario, seed 1, in the [recording format](../docs/recording_format.md) |
| `truth.csv` | Where every device really was, twice a second |

`truth.csv` columns: `t` (seconds), `device` (its name in the scenario), `address` (at that moment), `x`, `y`
(site units), `area`, `z` (metres above the site's zero), `moving` (0 or 1). Error in metres is the distance
from an estimate to the truth for the same address and time, with `x` and `y` turned into metres by the
site's `units`.

## Simulator

From this folder. To a file, faster than real time:

```bash
python3 -m ble_tracker.sim sample/scenario.yaml --seed 1 --out sample/run.jsonl.gz --truth sample/truth.csv
```

To a broker, in real time:

```bash
BLETRACKER_MQTT_PASSWORD=... python3 -m ble_tracker.sim sample/scenario.yaml --mqtt broker:1883 --user name
```

**Use a test broker.** The messages look exactly like real ones, so anything listening for ESPHome scanners
on your own broker would take the made-up beacons for real. Retained topics are deleted when the run ends.

`--duration` changes the length. The same scenario and seed give the same run on the same machine.

## What it sends

- **Mast** (layout v3, [`../gateway/README.md`](../gateway/README.md)): `rssi` from each sector at 5 Hz,
  `adv` when a device is first heard and every 10 s after, and the retained `online`, `info`, `chip` and
  `version`. No status, counters or events.
- **Proxies:** one `esphome/<name>/sensor/ble/state` message for each advert heard, as ESPHome's
  `ble_scanner` sends it.
- **Devices:** iBeacon and Eddystone (with 1 m power, no name), named and silent ones (no 1 m power); fixed,
  public and changing addresses. All addresses are made up.

## How it models the radios

Path loss with distance, the mast's antenna pattern (simulated, [`../rf_model/`](../rf_model/README.md)),
floors between storeys, a fixed offset for each place (a still beacon can't average it away), fading on every
advert, missed adverts and a weakest signal heard. The numbers are in `sample/scenario.yaml`.

It has no walls, bodies or interference. **Accuracy on simulated data shows that the code works, not what a
real site will get.**

## Tests

```bash
python3 -m pytest tests
```
