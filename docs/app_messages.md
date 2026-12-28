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
 "bad_messages":0,"dropped":0,"recording":false}
```

`rate` is messages a second over the last 10 s. `dropped` counts readings left out because there were too many
devices (more than 2000) or radios. After the app has gone, the message is only `v`, `online` and `version`.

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

## How good the bearing is

It uses a simulated antenna pattern, not a measured one. On simulated data the median error is about 18
degrees and 90 % are within about 50. The stated spread held the truth about 86 % of the time, so it is a
little too sure. The simulator uses the same pattern and noise the solver assumes: **a real mast will do
worse**, until calibration exists.
