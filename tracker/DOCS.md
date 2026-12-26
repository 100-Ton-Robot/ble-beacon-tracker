# BLE Beacon Tracker

Shows what Bluetooth LE devices your radios hear: this repository's direction-finding mast, ESPHome Bluetooth
proxies, or both. For each device you get its signal strength at every radio and, from a mast, the direction it
is in. It goes to a live table and out over MQTT. Heat maps of where each device is are not built yet.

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

## Recording

Off until you start it, from the table or by publishing `start` (and later `stop`) to `ble-tracker/record`.
Recordings go to `/share/ble-tracker` and old ones are deleted when a new one starts.

**A recording holds the address and name of every Bluetooth device in range, your neighbours' included.** Don't
publish or send one without thinking about that.

## MQTT output

See [`docs/app_messages.md`](https://github.com/100-Ton-Robot/ble-beacon-tracker/blob/dev/docs/app_messages.md).
No Home Assistant entity is made for any device.
