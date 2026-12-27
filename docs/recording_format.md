# Recording format

A recording holds input messages with their arrival times, so it can be replayed. The
[tracker app](tracker_requirements.md) records in this format and the simulator writes it.

**A recording holds the address of every device that was in range.** Treat a real one as private data.

UTF-8 text, one JSON object per line, gzipped when the name ends in `.gz`. The first line is the header:

```json
{"format":"bletracker-recording","version":1,"started":1770000000.0}
```

Every other line is one MQTT message, in the order it arrived:

```json
{"t":1770000000.412,"topic":"esphome/proxy_a/sensor/ble/state","payload":"{\"timestamp\":1770000000,\"address\":\"C0:FF:EE:00:00:01\",\"rssi\":-71,\"name\":\"tag\"}"}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `t` | yes | Arrival, seconds since the Unix epoch, UTC |
| `topic` | yes | MQTT topic |
| `payload` | one of | The payload, as text |
| `payload_b64` | these two | The payload in base64, when it isn't UTF-8 |
| `retain` | no | `true` for a retained message |

A last line with no newline was cut short and is skipped, and a gzip file that was never closed is read up to
where it stops.

The tracker app thins what it records: see [its docs](../tracker/DOCS.md#recording). A mast's buckets within a
second become one, at the time it was made. Each file starts with the radios' retained `online` messages.
