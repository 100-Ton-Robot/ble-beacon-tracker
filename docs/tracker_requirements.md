# BLE tracker app: requirements

Status: **draft for review**. No code yet.

A Home Assistant add-on that reads signal strength (RSSI) from radios over MQTT, shows what they hear,
and estimates where each device is. It works with this repo's direction-finding mast, with ordinary
ESPHome scanners, or with both.

It is for anyone who wants to run it, and it must run with no hardware at all, on the sample data.

## Terms

- **Radio**: one thing at a fixed place that hears adverts. A *mast* has three sectors facing 120
  degrees apart; a *proxy* is a single ESPHome scanner with no direction.
- **Device**: one advertised BLE address.
- **Site**: where the radios are.
- **Track**: the app's estimate of where one device is, while it is being heard.

## Build order

| Stage | What you get |
| --- | --- |
| 1 | Both inputs, live table, recording, simulator and sample data |
| 2 | Site file and calibration |
| 3 | Positions and tracks over MQTT |

Each stage is usable on its own.

## Inputs

Both come from the MQTT broker. Neither needs a change to what is published today.

| Source | Topic | What the app takes |
| --- | --- | --- |
| Mast | `bletracker/<mast>/<sector>/rssi` | address, address type, mean and max RSSI, advert count, power at 1 m |
| Mast | `bletracker/<mast>/<sector>/adv/<ADDR>` | device name |
| Mast | `bletracker/<mast>/online`, `<sector>/online` | whether it is alive |
| Proxy | `esphome/<name>/sensor/ble/state` | `address`, `rssi`, `name` |

- The mast format is layout v3 in [`gateway/README.md`](../gateway/README.md).
- A proxy publishes one message per advert, using ESPHome's `ble_scanner` text sensor and
  `mqtt.publish`. The docs will include the example. Both topic patterns are configurable.
- Proxies send no power at 1 m and no address type, so their range estimates lean on calibration.
- **Time** is when the message reaches the app. Retained messages are ignored.
- A badly formed message is counted and dropped, never fatal.

## Live table (stage 1)

A web page inside Home Assistant (ingress).

- One row per device: address, name, RSSI from each radio and sector, strongest radio, last heard.
- Sort by any column; filter by address or name.
- A header shows each radio as online or offline, with its message rate.
- A device leaves the table after `expire_seconds` without being heard (default 60).
- **Turned off with `live_table: false`.** The rest of the app carries on.

## Recording (stage 1)

- Off by default. Started and stopped from the page or over MQTT.
- Saves every input message with its arrival time, to a folder under `/share`.
- A recording can be replayed into the app, to test or to repeat a fit after the code improves.
- Recordings hold the addresses of every device in range, so the docs say so. Old ones are deleted after
  a configurable number of days.

## Simulator and sample data (stage 1)

- A made-up site: one mast, several proxies, a simple drawing.
- A simulator that walks made-up beacons around it and publishes the same messages real radios would,
  with noise, missed adverts, weak sectors behind the mast and changing addresses.
- It also writes down where each beacon really was, so the app's error can be measured in metres.
- A short recorded run ships with the repo, so the app can be tried without running the simulator.
- Tests use the same simulator and run on any machine with no radios.

Simulated accuracy shows that the code works, not what a real site will get. The docs say so.

## Site (stage 2)

One YAML file, with everything in metres:

- each radio: its MQTT name, type (mast or proxy), x, y, height, and for a mast its heading
- optional: a latitude, longitude and rotation for the site's origin
- optional: an SVG map, with its map units per metre

With a map, radio positions can be read from markers on its `Radios` layer, named to match the MQTT
names, and the map is the calibration background. Without one, the positions are typed into the file and
calibration shows a plain grid. The file says which of the two holds the positions, so there is only one.

A radio that is heard but not in the site file still shows in the table, and is left out of positions.

## Calibration (stage 2)

A page in the app, separate from the live table's on/off setting.

1. Enter the address of a reference beacon that keeps a fixed address.
2. Stand somewhere, click that spot on the map, and record for about 30 seconds.
3. Repeat around the site. For a mast, cover all directions and both near and far.
4. **Fit**: for each radio, how RSSI falls with distance; for a mast, also its heading and the differences
   between sectors.
5. The app reports the error in metres, predicting each point from the others, and flags radios with too
   few points.
6. Save. The result goes in a calibration file, separate from the site file.

The points are kept, so a fit can be rerun. Without calibration the app uses stated defaults and marks
its positions as uncalibrated.

## Positions and tracks (stage 3)

- A mast gives a bearing and a rough range. Proxies give ranges. The two are combined and smoothed at
  walking speed.
- A mast alone is enough for a position. With proxies only, it takes three radios; with fewer, the app
  reports the nearest radio and no position.
- A track is one address. Devices that change their address start a new track. No attempt is made to
  link them, and no identity keys are used.
- Every position carries an estimated error radius.

## Output

MQTT only, under a configurable prefix (default `ble-tracker`).

| Topic | Retained | Stage | Content |
| --- | --- | --- | --- |
| `status` | yes | 1 | online, version, radios heard |
| `devices` | no | 1 | once a second: each device and its RSSI per radio |
| `tracks` | no | 3 | once a second: address, name, x and y in metres, error radius, radios used, time; plus map and latitude / longitude when the site has them |

No Home Assistant entity is made for any device.

## Not in scope

- A map or radar view of live tracks. Anything that reads `tracks` can draw them.
- Feeding a camera tracker or other system. That can be a later translator from `tracks`.
- Linking changing addresses, connecting to devices, or active scanning.
- A CSV log. Recordings cover it.

## To settle during design

- The add-on's layout in this repo (Home Assistant needs `repository.yaml` at the top level).
- How the app copes with a busy site: proxies send a message for every advert.
- Whether a mast's sector angles need their own lookup table or a fitted antenna pattern is enough.
