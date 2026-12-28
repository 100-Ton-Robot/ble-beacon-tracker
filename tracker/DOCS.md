# BLE Beacon Tracker

Shows what Bluetooth LE devices your radios hear: this repository's direction-finding mast, ESPHome Bluetooth
proxies, or both. For each device you get its signal strength at every radio and, from a mast, the direction it
is in. It goes to a live table and out over MQTT. With a site file it also publishes a heat map of where each
device probably is.

## What you need

- An MQTT broker. With the **Mosquitto** add-on there is nothing to set: the app takes the broker from Home
  Assistant. For another broker, set *MQTT broker host* (and user and password) in the configuration.
- At least one radio publishing to that broker:
  - **ESPHome proxy:** add the package in
    [`proxy/`](https://github.com/100-Ton-Robot/ble-beacon-tracker/tree/dev/proxy) to its configuration.
  - **Mast:** see [`gateway/`](https://github.com/100-Ton-Robot/ble-beacon-tracker/tree/dev/gateway).

Radios are found from their topics. Nothing needs to be listed here.

## The live table

*Open web UI*, or *Show in sidebar*. One row per device: address, name, bearing from each mast, RSSI at each radio
and sector, strongest, last heard. Click a column to sort; type to filter by address or name. The header shows
each radio as online or offline with its message rate. A device leaves the table after being silent for
*Forget a device after*.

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

*Filter weighting* sets how much each second of signals counts against where the device could have got to: nearer
1 follows the radios sooner and jumps more, nearer 0.05 is steadier and slower. Empty is 0.5.

**This first version is rough.** It uses ESPHome proxies only (a mast is ignored), assumes signal falls off
evenly with distance through walls and floors, and is not calibrated. Expect errors of several metres.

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
