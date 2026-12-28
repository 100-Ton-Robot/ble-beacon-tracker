# BLE Beacon Tracker

Shows what Bluetooth LE devices your radios hear: ESPHome Bluetooth proxies, this project's direction-finding
mast, or both. For each device you get its signal strength at every radio and, from a mast, the direction it is in.
It goes to a live table, out over MQTT and, if you want, into recordings. With a site file it also publishes a
rough heat map of where each device probably is (proxies only).

You need an MQTT broker and at least one radio publishing to it.

## Install as a Home Assistant add-on

*Settings → Add-ons (Apps) → store → ⋮ → Repositories*, add
`https://github.com/100-Ton-Robot/ble-beacon-tracker`, then install **BLE Beacon Tracker**. Home Assistant builds
it on your machine.

## Documentation

- **Setup and use:** the *Documentation* tab (also [on GitHub](https://github.com/100-Ton-Robot/ble-beacon-tracker/blob/dev/tracker/DOCS.md)).
- **Site file, MQTT messages, heat maps, recordings:** *Open web UI → Help*, a copy installed with the app.
- **Command line, simulator, tests:** [on GitHub](https://github.com/100-Ton-Robot/ble-beacon-tracker/blob/dev/docs/tracker_development.md).
