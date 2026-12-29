# Messages the tracker app publishes

Stage 1 of the [tracker app](tracker_requirements.md). All are UTF-8 JSON, under a prefix (`ble-tracker` by
default). With a site file the app also publishes `<prefix>/grid` and `<prefix>/heatmap/<ADDR>`:
[`heatmap_format.md`](heatmap_format.md).

| Topic | Retained | When |
| --- | --- | --- |
| `<prefix>/status` | yes | once a second; `online: false` when the app stops or drops off |
| `<prefix>/devices` | no | once a second |
| `<prefix>/record` | no | **to** the app: `start` or `stop`. A retained one is ignored |

## status

```json
{"v":1,"online":true,"version":"0.1.0","ts":1770000002.0,
 "radios":{"mast1":{"type":"mast","online":true,"rate":15.6},"proxy_a":{"type":"proxy","online":true,"rate":6.1}},
 "rejected":{},"clock_off":{},"bad_messages":0,"dropped":0,"recording":false}
```

`rate` is messages a second over the last 10 s. `dropped` counts readings left out because there were too many
devices (more than 2000) or radios. `rejected` counts, for each radio, the messages refused since the app started
(see [What a proxy may send](#what-a-proxy-may-send)). `clock_off` is, for each radio with messages refused for
their timestamp, `[count, seconds]`: the seconds are the furthest off, positive when the radio is ahead. After the app has gone, the message is only `v`, `online` and `version`.

## devices

```json
{"v":1,"ts":1770000002.0,"devices":[
 {"address":"C0:FF:EE:00:00:01","name":"","random":true,"last_heard":1770000001.9,
  "radios":{"mast1/0":-67.2,"mast1/1":-74.0,"proxy_a":-71.5},
  "masts":{"mast1":{"bearing":40,"spread":32,"from":"north","sectors":2}}}]}
```

| Field | Meaning |
| --- | --- |
| `name` | Advertised name, or empty |
| `flags` | Only when something was wrong with the name; see below. Stays until the device goes |
| `kind` | `public`, `static`, `private`, `non-resolvable` or `reserved`, with `likely ` when no radio says the address type; `fixed (seen 2 h)` once heard longer than addresses change |
| `ha` | `{device_id, name, area}` from Home Assistant; absent when it doesn't know the address or isn't asked |
| `random` | Random (true) or public address; null when only proxies hear it |
| `last_heard` | Seconds since the Unix epoch. A device goes 60 s after this (a setting) |
| `radios` | Mean dBm over the last 5 s (a setting), for each proxy or `mast/sector` that heard it then |
| `masts.<name>.bearing` | Degrees clockwise, seen from above |
| `masts.<name>.spread` | The bearing is within ± this many degrees with 90 % probability, by the app's model |
| `masts.<name>.from` | `north` when the mast's heading has been given, else `sector0` |
| `masts.<name>.sectors` | Sectors that heard it, 1 to 3 |

A bearing is worked out again only when a sector's mean moves more than 1 dB from the values it was worked
out from, or the sectors heard or working change.

## What a proxy may send

The app **reads** `esphome/<radio>/sensor/ble/state` (the `proxy_topic` setting), one device a message:

```json
{"timestamp":1770000000,"address":"qrvM3e7/","rssi":-70,"name":"tag","n":3,"random":true,"f":2}
```

Anyone on the broker can publish there, so every field is checked. A message that fails is refused whole.

| Key | Accepted |
| --- | --- |
| whole message | A JSON object of at most 512 bytes |
| `timestamp` | Unix seconds, within 5 s of the app's clock (`max_clock_skew_seconds`); when absent, the time the message arrived |
| `address` | `AA:BB:CC:DD:EE:FF`, or the 6 bytes in standard base64 (8 characters, case matters) |
| `rssi` | A number, -130 to 30 |
| `n` | Adverts behind `rssi`: 1 to 32; 1 when absent |
| `name` | Text; may be absent |
| `random` | True or false; may be absent |
| `f` | Flags, a whole number from 0 to 65535; 0 when absent |

### Name flags

| Value | Set by | Meaning |
| --- | --- | --- |
| 1 | radio | The name was over 29 bytes, or claimed more than the packet held |
| 2 | radio | Invalid UTF-8 or control characters were replaced by `?` |
| 4 | app | The app removed or cut something itself: non-printable characters, or more than 64 characters |

The app ignores 4 from a radio and keeps values it does not know. The page marks a flagged device's row.

### Radios tab

The page's **Radios** tab shows for each radio: messages accepted and refused (by reason),
flagged names, messages without a timestamp, and the clock offset over accepted and refused messages: the last one,
and the average, smallest and largest of the last minute. The counts are since the app started. Masts send no timestamp, so they have no offsets.

### Log

The add-on's log gets a line for each flagged device once a day (UTC), and at most one line an hour counting the
refused messages by radio and reason, never their content. After 100 such lines in a day it stops until the next.
A recording keeps at most 100 refused messages an hour.

## How good the bearing is

It uses a simulated antenna pattern, not a measured one. On simulated data the median error is about 18
degrees and 90 % are within about 50. The stated spread held the truth about 86 % of the time, so it is a
little too sure. The simulator uses the same pattern and noise the solver assumes: **a real mast will do
worse**, until calibration exists.
