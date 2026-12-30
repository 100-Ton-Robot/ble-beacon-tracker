# BLE Beacon Tracker

Shows what Bluetooth LE devices your radios hear: this repository's direction-finding mast, ESPHome Bluetooth
proxies, or both. For each device you get its signal strength at every radio and, from a mast, the direction it
is in. It goes to a live table and out over MQTT. With a site file it also publishes a heat map of where each
device probably is.

The site file, MQTT messages, heat map and recording formats come installed with the app: *Open web UI →
Help*. The GitHub links below are the newest versions, for reading before you install.

## What you need

- An MQTT broker. With the **Mosquitto** add-on there is nothing to set: the app takes the broker from Home
  Assistant. For another broker, set *MQTT broker host* (and user and password) in the configuration.
- At least one radio publishing to that broker:
  - **ESPHome proxy:** add this project's package to its configuration, see *Adding an ESPHome radio* below.
  - **Mast:** see [`gateway/`](https://github.com/100-Ton-Robot/ble-beacon-tracker/tree/dev/gateway).

Radios are found from their topics. Nothing needs to be listed here.

## Adding an ESPHome radio

A package from this project makes an ESPHome board report what it hears to the app, and keeps it a Bluetooth
proxy for Home Assistant. It works on any ESP32 that ESPHome supports and needs ESPHome 2026.9.0 or newer.

Add this to the board's YAML, then install it. For a Wi-Fi board:

```yaml
packages:
  ble_tracker: github://100-Ton-Robot/ble-beacon-tracker/proxy/ble-proxy-wifi.yaml@dev
```

For an Ethernet board, use `ble-proxy-ethernet.yaml` in place of `ble-proxy-wifi.yaml`. If the board already has
`packages:`, add the `ble_tracker:` line under it.

The board's own YAML also needs:

```yaml
api:                     # for Home Assistant

mqtt:                    # the same broker the app uses
  broker: !secret mqtt_broker
  username: !secret mqtt_username
  password: !secret mqtt_password
  discovery: false       # these three are for a board that had no MQTT before:
  log_topic: null        #   no duplicate entities, no logs over MQTT,
  reboot_timeout: 0s     #   no reboot while the broker is down

time:                    # required: the app refuses messages from a board whose clock is off
  - platform: sntp
    servers:             # optional, up to 3; without this, 0, 1 and 2.pool.ntp.org
      - 192.168.1.1      # for example your router, if it serves NTP
```

Set `servers:` to use a time server of your own, for example where the boards have no internet access. It is best
if the boards and the machine running the app take their time from the same place.

For a time server on your own network, Home Assistant has a community app,
[chrony](https://github.com/hassio-addons/app-chrony). Install and start it, then put your Home Assistant
machine's IP address under `servers:`.

The radio then appears in the app under the board's ESPHome `name`. Nothing is set in the app.

### What you can change

The package has no substitutions. Put these in the board's own YAML, where they win over the package:

| Setting | Package value | What it does |
| --- | --- | --- |
| `esp32_ble_tracker: scan_parameters: active:` | `false` | `true` also asks devices for more data, such as names some only give on request. Some sensor integrations need it. |
| `esp32_ble_tracker: scan_parameters: interval:` and `window:` | see below | How much of the time the board listens: `window` out of every `interval`. More hears more. |
| `bluetooth_proxy: active:` | ESPHome's own | Whether Home Assistant may open connections to devices through the board. |

All the scan settings are in ESPHome's
[esp32_ble_tracker documentation](https://esphome.io/components/esp32_ble_tracker/).

The package sets these:

| Board | `window` of every `interval` |
| --- | --- |
| Wi-Fi | 160 ms of 320 ms |
| Ethernet | 320 ms of 320 ms (all the time) |

> **Warning, boards on Wi-Fi:** Wi-Fi and Bluetooth share one radio. A `window` close to `interval` leaves Wi-Fi
> little time, and the board may drop off the network, miss updates or respond slowly. Ethernet boards don't use
> Wi-Fi, so they can listen all the time.

For example:

```yaml
esp32_ble_tracker:
  scan_parameters:
    active: true
    interval: 320ms
    window: 100ms      # less than the package's, for a board with Wi-Fi trouble

bluetooth_proxy:
  active: false
```

Leave these as the package has them:

- On Wi-Fi boards, `power_save_mode: none`, `post_connect_roaming: false` and `continuous: false`. They stop
  single-core boards such as the ESP32-C3 rebooting. The package starts scanning itself once Wi-Fi is up.
- Write any `on_ble_advertise:`, `interval:` or `globals:` of your own as lists (with `-`). Written as a single
  mapping, yours replaces the package's: for `on_ble_advertise:` it still validates, and **nothing is sent**.
- The package uses the ids `ble_tracker_windows`, `ble_tracker_windows_type` and `ble_tracker_scanning`.

Fixed in the package: one message a second for each address, with the median signal of that second, and at most
128 addresses at once.

The topic is `esphome/<name>/sensor/ble/state`, whatever the board's `topic_prefix`. *Proxy topic pattern* in the
app must match it, so change that only for radios that publish somewhere else.

ESPHome keeps a downloaded copy of a package for a day, so a change to it can take that long to reach your next
install.

## The live table

*Open web UI*, or *Show in sidebar*. One row per device: address, name, bearing from each mast, RSSI at each radio
and sector, strongest, last heard. Click a column to sort; type to filter by address or name. The header shows
each radio as online or offline with its message rate. A device leaves the table after being silent for
*Forget a device after*.

The **Radios** tab counts each radio's messages and clock offsets. With *Live table* off, the page shows only that
tab: no device data is sent to it, and recording can't be started from it.

A bearing is in degrees from the mast's sector 0 until you give the mast's compass heading under *Mast headings*:

```yaml
- mast: mast1
  degrees: 30
```

It comes from a simulated antenna pattern, not a measured one: treat it as rough.

With *Names from Home Assistant* on, a device Home Assistant knows by its Bluetooth address is shown with its
name there, its area and its device ID, and the `devices` and heat map messages carry them as `ha`. The app
reads them every 10 minutes and changes nothing. Home Assistant gives an add-on no narrower access than its
whole API, which this app asks for only for this.

With *Advertisement data from Home Assistant* on, the app listens for 20 seconds, every 10 minutes (a setting), to
what Home Assistant's Bluetooth radios hear, and the table gains **Maker** and **Type**. Only those two are kept, in
memory: not in recordings or the MQTT messages. For a device Home Assistant knows (with *Names from Home Assistant*
on) they are its manufacturer and model. Otherwise the maker is the advertised company ID and the type the advertised
service, which many devices don't send. Company and service names come from Nordic's Bluetooth numbers database
(`ble_tracker/data/bluetooth_ids.LICENSE`).

**Pause** stops the page refreshing until **Play**; the app carries on listening and recording. **Export to CSV**
saves the devices that pass the filter, in the order shown, with times in UTC. The file holds device addresses.

**Address kind** says whether a device's address is likely to stay the same: `public` and `static` do, `private`
changes every so often (phones, watches), and `non-resolvable` changes too. It comes from whether the radio says
the address is random, and from its first digit; `likely ...` when no radio says (older proxy packages, so update
them). An address heard for more than half an hour is called `fixed (seen ...)` whatever it looks like.

## Heat maps

Write a [site file](https://github.com/100-Ton-Robot/ble-beacon-tracker/blob/dev/docs/site_file.md) saying where
your proxies are, put it under `/share` (for example `/share/ble-tracker/site.yaml`) and give its path as *Site
file* in the configuration. The app then publishes, for every device, a
[heat map message](https://github.com/100-Ton-Robot/ble-beacon-tracker/blob/dev/docs/heatmap_format.md) under
`ble-tracker/heatmap/`. The [svg-data-card](https://github.com/AaronPortCarlson/svg-data-card) has an overlay
that draws them.

A device can only be shown inside the grid the maps are worked out on. By default that is the radios and 5 m
round them. To cover something else, such as what your map card shows, give *Heat map window* as
`x y width height` in the site file's units, the same form as an SVG `viewBox`. It is stretched to take in any radio
outside it. *Heat map cell size* is chosen from the size unless you set it.

**Zones** in the site file (rooms, stairs, and which lead to which) turn on a filter that follows each device: its
map can only move the way a person could, so it jumps far less and changes floor by the stairs.

**This first version is rough.** It uses ESPHome proxies only (a mast is ignored), assumes signal falls off
evenly with distance through walls and floors, and is not calibrated. Expect errors of several metres.

## Tuning how quickly the map follows

Two settings decide how quickly the heat map follows a device and how steady it is. Both take effect when the app
restarts, which saving the configuration asks you to do.

**Averaging window** (default 5 s): each radio's signal is averaged over this long. It does not wait to fill: a
new device is shown from its first readings, and the average steadies as more arrive. After a device moves, readings
from the old place stay in the average until they are that old. The window also applies to the live table's
signals. It does not change what is recorded.

**Filter weighting** (0.05 to 1, default 0.5, only with zones in the site file): how much each second of signals
counts against where the device could have walked to. Nearer 1 follows the radios sooner; nearer 0.05 is steadier
and slower.

A new map is only sent when it has changed noticeably, or every 30 s, so a slow drift can look still and then step.

**Radio noise** (3 to 30 dB, default 6, heat maps only): how far a signal is expected to stray from the distance
model. At 6 the map is usually far too sure of itself; raise it to widen the map.

### What to expect

These come from replaying three short walks with one beacon in one house, standing about a minute at each spot.
Treat differences of a few tenths of a metre as noise, and expect other numbers in another building. They say
little about following something that keeps moving.

With filter weighting 0.5:

| Averaging window | Median error | Jumps a minute | Median error in the first 10 s at a new spot |
| --- | --- | --- | --- |
| 5 s | 2.2 m | 0.5 | 1.8 m |
| 10 s | 2.2 m | 0.5 | 2.2 m |
| 20 s | 2.3 m | 0.5 | 2.5 m |

With a 10 s window:

| Filter weighting | Median error | Jumps a minute | Median error in the first 10 s at a new spot |
| --- | --- | --- | --- |
| 0.1 | 2.2 m | 0.4 | 2.6 m |
| 0.25 | 2.3 m | 0.3 | 2.3 m |
| 0.5 | 2.2 m | 0.5 | 2.2 m |
| 1.0 | 2.1 m | 0.3 | 1.9 m |

A "jump" is the most likely place moving more than 3 m, or changing floor, within one second.

Radio noise, with a 10 s window and filter weighting 0.5. A region meant to hold the device 90 % of the time should
hold it in about 90 % of seconds:

| Radio noise | Median error | True spot inside the 90 % region | Size of that region |
| --- | --- | --- | --- |
| 6 dB | 2.2 m | 13 % | 7 m2 |
| 10 dB | 2.1 m | 40 % | 14 m2 |
| 15 dB | 2.0 m | 61 % | 24 m2 |
| 20 dB | 2.2 m | 70 % | 28 m2 |

**Suggested:** leave the defaults. If the map lags behind a device, first shorten the window to 5 s, then raise the
weighting towards 1. If it jumps about, lower the weighting. Lengthening the window mostly adds lag once the filter
is on; without zones, it is the only one of the two that steadies the map.

A window that shortened when the signals changed sharply was tried on the same walks and was no better than a fixed
5 s window, so there is no such setting.

## Broker setup with EMQX

Optional. The app works with any MQTT broker without this. These rules give each client only the topics it needs,
on EMQX 5 or newer (for example the Home Assistant EMQX add-on). They follow the topics in this version's code and
EMQX's documentation, but have **not been run against a live broker**: try them where a mistake won't hurt.

**Before you start:** the last rule denies everything not allowed above it. On a broker that other things use, add
rules for them first, or they stop working.

### 1. Users

In the EMQX dashboard, under *Access Control → Authentication*, create *Password-Based*, *Built-in Database*, and
add one user for each client:

| User name | Used by |
| --- | --- |
| `ble_tracker` | this app: set it as *MQTT user name*, with *MQTT broker host* and password |
| the board's ESPHome `name`, one for each | each proxy, in its `mqtt:` block |
| `mast1`, one for each mast | that mast's `mqtt:` block; the same as its mast name |
| `homeassistant` | Home Assistant's MQTT integration, which the map card reads through |

Adding authentication turns away every client that has no user here.

### 2. Access rules

Under *Access Control → Authorization*, open the *File* source and put these at the top of the rules, keeping the
lines EMQX already has for its dashboard and `$SYS` topics. Remove the final `{allow, all}.`

```erlang
%% The tracker app: reads what the radios send and the record command, writes its own messages
{allow, {username, "ble_tracker"}, subscribe, [
    "bletracker/+/online", "bletracker/+/+/online", "bletracker/+/+/rssi", "bletracker/+/+/adv/+",
    "esphome/+/sensor/ble/state", "ble-tracker/record"]}.
{allow, {username, "ble_tracker"}, publish, ["ble-tracker/#"]}.

%% Home Assistant: everything, as it usually needs
{allow, {username, "homeassistant"}, all, ["#"]}.

%% Each mast: its own topics. One pair of lines for each mast
{allow, {username, "mast1"}, all, ["bletracker/mast1/#", "mast1/#"]}.

%% Each ESPHome board, its user name being its ESPHome name: only its own topics
{allow, all, publish, ["esphome/${username}/#", "${username}/#", "esphome/discover/${username}"]}.
{allow, all, subscribe, ["${username}/#", "esphome/discover", "esphome/ping/${username}"]}.

%% WARNING: cuts off every client with no rule above. Add this line ONLY if you have rules for ALL your
%% users and roles (see step 3).
{deny, all}.
```

Rules are read from the top and the first match wins. If a mast's ESPHome `name` differs from its mast name, put
that name in place of `mast1/#`. If you changed *Topic prefix*, *Mast topic pattern* or *Proxy topic pattern*,
or the `topic_prefix` of a board, change the topics to match.

### 3. Deny what no rule covers

> **Only do this if you have access rules for ALL your users and roles.** Anything without a rule is cut off,
> including clients that have nothing to do with this app. This applies to the `{deny, all}.` line in step 2 as
> well: leave it out until then.

Set *No Match* to `deny` in the authorization settings. In the Home Assistant EMQX add-on this can also go in its
configuration:

```yaml
env_vars:
  - name: EMQX_AUTHORIZATION__NO_MATCH
    value: deny
```

### 4. Check

- The app's table shows every radio online, and its log has no refused connection.
- With a site file, heat maps still arrive on your map.
- A board's user can't read others: subscribing to `ble-tracker/devices` with it gets nothing.

The `devices` and heat map messages hold the addresses of everyone nearby, so give out read access to
`ble-tracker/#` sparingly.

## Recording

Off until you start it, from the table or by publishing `start` (and later `stop`) to `ble-tracker/record`, or
always on with *Record all the time*. Recordings go to `/share/ble-tracker`, one file per hour (UTC) and a new one
after each restart. Files older than *Keep recordings for* are deleted when a new one starts; 0 keeps them all.

A recording is thinned:

- at most one reading a second for each radio (or mast sector) and address; a mast's readings within a second
  are combined, taking the median signal and the total advert count;
- only devices that some radio has heard at *Record devices heard at* or stronger. Messages are held for a
  minute before they are written, so the file is a minute behind and a power cut loses that minute.

**A recording holds the address and name of every device that came close enough, your neighbours' included.** Don't
publish or send one without thinking about that.

## MQTT output

See [`docs/app_messages.md`](https://github.com/100-Ton-Robot/ble-beacon-tracker/blob/dev/docs/app_messages.md).
No Home Assistant entity is made for any device.
