# ESPHome proxy package

Makes an ESPHome board report what it hears over Bluetooth LE to the [tracker app](../tracker/README.md), and
keeps it a Bluetooth proxy for Home Assistant. For any ESP32 that ESPHome supports; validated and compiled for
the ESP32-C3 and the classic ESP32. Needs ESPHome 2026.9.0 or newer.

## Use

Add one `packages:` entry to the board's configuration and install it.

Wi-Fi board:

```yaml
packages:
  ble_tracker: github://100-Ton-Robot/ble-beacon-tracker/proxy/ble-proxy-wifi.yaml@dev
```

Ethernet board:

```yaml
packages:
  ble_tracker: github://100-Ton-Robot/ble-beacon-tracker/proxy/ble-proxy-ethernet.yaml@dev
```

The board also needs an `mqtt:` block naming your broker (the one the app uses), a `time:` component, and `api:`
for Home Assistant. What can be changed: [the app's docs](../tracker/DOCS.md#adding-an-esphome-radio).
If you don't already use MQTT on it, these settings keep it to this one job:

```yaml
mqtt:
  broker: !secret mqtt_broker
  username: !secret mqtt_username
  password: !secret mqtt_password
  discovery: false      # no second set of entities beside the ones from api:
  log_topic: null       # no log lines over MQTT
  reboot_timeout: 0s    # don't reboot when the broker is down
```

It then appears in the app's table, under the board's `name`. Nothing is set in the app.

## What it sends

`esphome/<name>/sensor/ble/state`, at most one message a second for each address heard: the median RSSI of
that second's adverts, and how many there were (`n`).

```json
{"timestamp":1770000000,"address":"C0:FF:EE:00:00:01","rssi":-71,"name":"","n":3}
```

No more than 128 addresses are held at once, to protect the board's memory; in a very busy place some are left
out of a given second. The board needs a `time:` component (for example `platform: sntp`): the app refuses a
message whose `timestamp` is further from its own clock than *Allowed clock difference*.

**This is the address of every Bluetooth device in range, sent to your broker.**

## Notes

- **Scan time.** Wi-Fi boards listen 160 ms of every 320 ms, as Wi-Fi shares the radio; Ethernet boards listen all
  the time. A board's own `scan_parameters` win.
- **Passive scanning.** Names that devices only give on request are not seen. A sensor integration that needs
  active scanning can set `esp32_ble_tracker: scan_parameters: {active: true}`; your settings win.
- **Wi-Fi boards** get the fixes for single-core boards rebooting (see `ble-proxy-wifi.yaml`): no roaming
  scans, BLE scanning only while Wi-Fi is connected, Wi-Fi power saving off. Don't set
  `post_connect_roaming: true` or a `power_save_mode` of your own.
- **Your own `on_ble_advertise:`, `interval:` or `globals:` must be written as lists** (with `-`). Written as a
  single mapping, ESPHome replaces the package's list with yours. For `interval:` and `globals:` validation
  then fails; for `on_ble_advertise:` it passes and **nothing is sent**.
- **Names of your own:** the package uses the ids `ble_tracker_windows`, `ble_tracker_windows_type` and
  `ble_tracker_scanning`.
