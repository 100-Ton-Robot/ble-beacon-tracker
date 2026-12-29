# BLE tracker app: requirements

Status: **agreed** (2026-12-25). Stage 1 is built: the add-on with its input, bearing, output, recording and live
table, the simulator and sample data ([`tracker/`](../tracker/README.md)), and the proxy package
([`proxy/`](../proxy/README.md)). Stages 2 and 3 are not.

A Home Assistant add-on that reads signal strength (RSSI) from radios over MQTT, shows what they hear,
and produces a **heat map of where each device probably is**. It works with this repo's direction-finding mast, with ordinary
ESPHome scanners, or with both.

It is for anyone who wants to run it, and it must run with no hardware at all, on the sample data.

## What the output is for

A tracker reads the heat maps and uses its other inputs (cameras and the like) to work out which signal
belongs to which person or thing. The first one is
[`svg-data-tracker`](https://github.com/AaronPortCarlson/svg-data-tracker). The picture in this app is for
checking the output.

- This app says where each address probably is. It knows nothing about cameras or people.
- The tracker does the association: for a track and an address, it looks up how probable the heat map says
  the track's position is, and adds that up over time. A device that moves with a person scores higher and
  higher. A still device matches whatever is near it, so movement is what tells them apart.
- How the tracker associates is written in the tracker's own requirements, not here.

## Easy to use: the minimum

Someone else must be able to use this without much work. With one mast, a broker and **no site file, no
map and no calibration**, the app gives for every device:

- a **bearing** from the mast, with how sure it is
- **signal strength**

Both show in the live table and go out over MQTT from stage 1.

- The mast is found from its MQTT topics. The only setting is the broker, taken from Home Assistant when
  it has one.
- Bearing is in degrees from sector 0, or from north once the mast's heading is given.
- It uses a built-in antenna pattern for this repo's mast, taken from the RF model (`rf_model/`). That is
  simulated, not measured, and calibration replaces it.

Each thing added after that improves the result and is optional: the mast's heading, proxies, a site file,
a map, calibration.

## Adding ESPHome proxies

Optional, and free for anyone who already has ESPHome Bluetooth proxies.

- The repo ships a small ESPHome package. A user adds one `packages:` entry to a proxy's config and
  installs it. It publishes what the proxy hears to MQTT, and `bluetooth_proxy` keeps working.
- The app finds each proxy from its topic. No app setting is needed, and it appears in the table at once.
- A proxy adds to a device's heat map once its position is in the site file or on the map.
- **Single-core boards on Wi-Fi** (ESP32-C3) can reboot every few minutes: from ESPHome 2026.8, a
  Wi-Fi scan for a better access point running beside the BLE scan can trip the watchdog. The package
  includes the fix:
  - `post_connect_roaming: false`, so there are no Wi-Fi scans after connecting
  - BLE scanning starts a few seconds after Wi-Fi connects and stops as soon as it has dropped, so it doesn't
    run beside the Wi-Fi scans at boot and reconnect
  - `power_save_mode: none`, so the radio stays awake
- Boards on Ethernet need none of this and get a variant with no `wifi:` settings.

## Terms

- **Radio**: one thing at a fixed place that hears adverts. A *mast* has three sectors facing 120
  degrees apart; a *proxy* is a single ESPHome scanner with no direction.
- **Device**: one advertised BLE address.
- **Site**: where the radios are.
- **Heat map**: for one device, the probability of it being in each cell of a grid over the site.
- **Track**: one device's heat map over time, while it is being heard.

## Build order

| Stage | What you get |
| --- | --- |
| 1 | Both inputs, bearing and signal strength from a mast, live table, recording, simulator and sample data |
| 2 | Site file and calibration |
| 3 | Heat maps, and the positions read from them |

Each stage is usable on its own.

## Inputs

Both come from the MQTT broker. Neither needs a change to what is published today.

| Source | Topic | What the app takes |
| --- | --- | --- |
| Mast | `bletracker/<mast>/<sector>/rssi` | address, address type, mean and max RSSI, advert count, power at 1 m |
| Mast | `bletracker/<mast>/<sector>/adv/<ADDR>` | device name |
| Mast | `bletracker/<mast>/online`, `<sector>/online` | whether it is alive |
| Proxy | `esphome/<name>/sensor/ble/state` | `address`, `rssi`, `name`, `n` |

- The mast format is layout v3 in [`gateway/README.md`](../gateway/README.md).
- A proxy publishes at most one message a second for each address it hears, from the package above: `rssi` is
  the median of the `n` adverts of that second, which ignores a reflection's spike better than a mean. `n` is
  1 when a message has none. Sending every advert would load the proxy, the broker and the app for no gain.
  Both topic patterns are configurable.
- Proxies send no power at 1 m and no address type, so their range estimates lean on calibration.
- **Time** is when the message reaches the app. Retained readings are ignored. The mast's `online` topics are
  retained, and those are used.
- A badly formed message is counted and dropped, never fatal.

## Live table (stage 1)

A web page inside Home Assistant (ingress).

- One row per device: address, name, bearing from each mast, RSSI from each radio and sector, strongest
  radio, last heard.
- Sort by any column; filter by address or name.
- A header shows each radio as online or offline, with its message rate.
- A device leaves the table after `expire_seconds` without being heard (default 60).
- **Turned off with `live_table: false`.** The rest of the app carries on. The page still shows the radios' counts
  and clock offsets, which hold nothing about any device.

## Heard by enough radios (`min_radios`)

A device is shown and published only when it has been heard from at least `min_radios` places in the window.
Default 1; 2 or 3 leaves out what only one radio picks up.

- A mast is one place, however many of its sectors hear the device.
- Radios within 1 m of each other in the site file are one place. Without positions, each radio is its own.
- It applies to the table, `devices`, `heatmap/<ADDR>` and `tracks`. Every reading is still recorded and used.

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

One YAML file, described field by field in [`site_file.md`](site_file.md). The simulator uses it from stage 1.

- each radio: its MQTT name, type (mast or proxy), x, y, its height `z` above the floor or ground under it, the
  area it is in, and for a mast its heading
- the areas: the places a device can be, such as the ground and each floor, each with a rough floor height and
  optionally an outline. A device is solved for 1 m above each (a setting)
- optional: how your x, y and z units relate to metres (default: they are metres)
- optional: a latitude, longitude and rotation for the site's origin
- optional: an SVG map, with its map units per metre and where the origin is on it

No terrain data is needed: heights are measured from whatever is underneath, and BLE ranging is far too coarse
for a slope to matter.

With a map, radio positions can be read from markers on its `Radios` layer, named to match the MQTT
names, and the map is the calibration background. Without one, the positions are typed into the file and
calibration shows a plain grid. The file says which of the two holds the positions, so there is only one.

A radio that is heard but not in the site file still shows in the table, and is left out of positions.

## Calibration (stage 2)

A page in the app, separate from the live table's on/off setting.

1. Enter the address of a reference beacon that keeps a fixed address.
2. Stand somewhere, click that spot on the map, pick the area, and record for about 30 seconds.
3. Repeat around the site. For a mast, cover all directions and both near and far.
4. **Fit**: for each radio, how RSSI falls with distance; for a mast, also its heading and the differences
   between sectors.
5. The app reports the error in metres, predicting each point from the others, and flags radios with too
   few points.
6. Save. The result goes in a calibration file, separate from the site file.

The points are kept, so a fit can be rerun. Without calibration the app uses stated defaults and marks
its positions as uncalibrated.

## The solve (stage 3)

One formula gives the probability of a device being at any point `p`. There is no shortcut that gives the
position directly, so the app evaluates the formula at every cell of the grid.

**Model.** What radio (or mast sector) `i` hears from a device at `p`:

    z_i = A_i - 10 n_i log10(|p - r_i|) + G_i(direction of p from r_i) + o + noise

| Symbol | Meaning | Comes from |
| --- | --- | --- |
| `z_i` | median RSSI over a short window | the radios |
| `r_i` | where the radio is, x, y and height; distance is in all three | site file |
| `A_i`, `n_i` | strength at 1 m, and how fast it falls with distance | calibration |
| `G_i` | the sector's antenna pattern; zero for a proxy | calibration |
| `o` | how much stronger or weaker this device is than the reference beacon; unknown | solved for |
| `s_i` | size of the noise, dB | calibration |

**Solve.** For each cell, with `e_i = z_i - (A_i - 10 n_i log10|p - r_i| + G_i)`, weight `w_i = 1 / s_i^2`,
and a loose prior on `o` with centre `o0` and spread `t`:

    o*(p) = (sum w_i e_i + o0 / t^2) / (sum w_i + 1 / t^2)

    P(p) proportional to exp( -1/2 [ sum w_i (e_i - o*)^2 + (o* - o0)^2 / t^2 ] )

- A device's advertised power at 1 m, when it sends one, sets `o0` and narrows `t`.
- A radio that is online and did **not** hear the device counts too: it makes cells near that radio less
  likely, by as much as the silence is worth (below).
- Between mast sectors `o` cancels, so the mast's direction does not depend on the device's strength.
- **Two heat maps come out.** The *window* map uses one time window's readings alone. A tracker adds these
  up, so the same evidence is never counted twice. The *smoothed* map is for viewing: the previous one is
  spread by how far someone could have walked since, then multiplied by the new window map.
- Each area is solved 1 m above its floor, over its outline if it has one. Radios at about the same height can
  hardly tell floors apart, and a floor between them weakens signals in a way calibration has to learn.

**Weighting the misses.** A radio can miss a device that is well in range: it may scan only part of the time,
and it shares its radio with Wi-Fi. So silence is evidence only when the device sent enough adverts for one to
have been caught. For an online radio `i` that heard nothing in the window:

    P(miss at p) = F_i(p) + (1 - F_i(p)) (1 - c_i)^k

| Symbol | Meaning | Comes from |
| --- | --- | --- |
| `F_i(p)` | chance that the signal from `p` is below what the radio can hear | the model above |
| `c_i` | chance that the radio catches an advert that is strong enough | a default for each radio type, then measured |
| `k` | adverts the device is expected to have sent in the window | `n` from the radio that heard it most, divided by that radio's `c` |

- With few adverts `(1 - c_i)^k` is near 1 and the miss changes little. With many it is near 0 and the miss
  counts as "too weak".
- Starting values: `c` 0.35 for a proxy scanning half the time, 0.9 for a mast sector. These are estimates,
  chosen low for a proxy so that a miss counts for less when unsure.
- `c` can be measured: switch on a beacon with a known advert rate and count what each radio catches.
- The formula treats each advert as a separate chance. Wi-Fi traffic can lose several in a row, another reason
  not to set `c` high.
- A reading without `n` counts as one advert.
- The simulator should model scan time and these misses, so the weighting can be tested.

**Reading it.** The peak is the best guess. The area holding 50 % and 90 % of the probability says how
sure it is. With one or two proxies the map is a ring or two patches, and it is shown as such. Solving needs no
minimum number of radios; what is shown can be limited with `min_radios`.

**Honesty check.** Calibration tests that the 90 % area really holds the reference beacon about 90 % of the
time, and widens `s_i` if not. Walls and bodies affect several radios at once, which makes an unadjusted map
too confident.

## Output

MQTT only, under a configurable prefix (default `ble-tracker`).

| Topic | Retained | Stage | Content |
| --- | --- | --- | --- |
| `status` | yes | 1 | online, version, radios heard |
| `devices` | no | 1 | once a second: each device, its RSSI per radio and sector, and for each mast that hears it the bearing and its uncertainty |
| `grid` | yes | 3 | the whole grid's start, step and size, for drawing it |
| `heatmap/<ADDR>` | no | 3 | **every device**, when its window map changes: see [`heatmap_format.md`](heatmap_format.md) |
| `tracks` | no | 3 | once a second: address, name, peak of the smoothed map, 50 % and 90 % radius, radios used, time |

- **In your coordinates:** each message gives its own starting point and step.
- **Kept small:** only small tables around the likely areas, sent only when the map changes enough.
- The app draws the smoothed map over the SVG map, or a plain grid, when you click a device in the table.
- No Home Assistant entity is made for any device.

## Not in scope

- A radar view or a view of every device at once.
- Deciding who or what a signal belongs to. That is the tracker's job.
- Linking changing addresses, connecting to devices, or active scanning.
- A CSV log. Recordings cover it.

## To settle during design

- How the app copes with a busy site: every proxy sends a message a second for each device it hears, and
  every device gets a map.
- Cell size, and a cap on the number of cells for a large site.
- The change threshold, from the simulator and then real recordings.
- Whether a mast's sector angles need their own lookup table or a fitted antenna pattern is enough.
