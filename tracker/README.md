# Tracker app

The app in [`../docs/tracker_requirements.md`](../docs/tracker_requirements.md). This folder is also its Home
Assistant add-on ([Install](#install-as-a-home-assistant-add-on)). So far it reads mast and proxy messages, gives each device's signal strength and bearing, shows them
in a live table, publishes them over MQTT and records, and with a site file publishes rough heat maps
(`--site site.yaml`, proxies only). There is also a simulator with a sample site, so it can be
tried with no radios.

## Install as a Home Assistant add-on

*Settings → Add-ons (Apps) → store → ⋮ → Repositories*, add
`https://github.com/100-Ton-Robot/ble-beacon-tracker`, then install **BLE Beacon Tracker**. Home Assistant builds
it on your machine. Its options and use: [`DOCS.md`](DOCS.md).

Home Assistant builds from this folder alone, so everything the app needs is in it. The image copies only
`ble_tracker/`; the base image is pinned by digest and the Python packages by hash (`requirements.txt`).

## From the command line

Needs Python 3.10 or newer and PyYAML; publishing to a broker also needs paho-mqtt, and heat maps need numpy.

## The app

From this folder:

```bash
BLETRACKER_MQTT_PASSWORD=... python3 -m ble_tracker run --mqtt broker:1883 --user name \
    --heading mast1=30 --record-dir /share/ble-tracker
```

Every option after `--mqtt` can be left out. `--heading` gives bearings from north rather than from sector 0.
With `--record-dir`, publishing `start` or `stop` to `ble-tracker/record` records what comes in; recordings
older than `--keep-days` (14) are deleted when one starts. **A recording holds the address of every device in
range.** What it publishes: [`../docs/app_messages.md`](../docs/app_messages.md).

`--web 8099` serves the live table on `http://127.0.0.1:8099/`: every device with its bearing from each mast, its
RSSI at each radio and sector, the strongest one and when it was last heard; each radio's state and message rate;
sorting, filtering and recording start and stop. **The page has no login.** It listens on this machine only, unless
you give `HOST:PORT`, and then anyone who reaches the port sees every address and can start a recording.

Replay a recording, printing what the app would have published each second, or its bearing error when the
truth is known:

```bash
python3 -m ble_tracker replay sample/run.jsonl.gz
python3 -m ble_tracker replay sample/run.jsonl.gz --site sample/site.yaml --truth sample/truth.csv
```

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
- **Proxies:** `esphome/<name>/sensor/ble/state`, at most once a second for each address: the median RSSI of
  that second's adverts and their number `n`, as the ESPHome package sends it.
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

The page's table logic and the page itself in a browser (needs Node, and [Playwright](https://playwright.dev/) with
Chromium for the second):

```bash
node --test tests/web/table.test.js
node tests/web/browser.js
```
