# Proxy batch messages (proposal)

**Status: proposed, not built.** A smaller way for an ESPHome proxy to send what it hears: one MQTT message a
second holding every device, in place of one message for each device.

## Today

```mermaid
flowchart LR
    A((device A)) -.advert.-> P
    B((device B)) -.advert.-> P
    C((device C)) -.advert.-> P
    P[proxy] -- "message: A" --> M[(MQTT broker)]
    P -- "message: B" --> M
    P -- "message: C" --> M
    M --> T[tracker app]
```

Each message repeats the topic and every field name:

```text
topic    esphome/proxy_a/sensor/ble/state                                            32 bytes
payload  {"timestamp":1770000000,"address":"C0:FF:EE:00:00:01","rssi":-71,"name":"","n":3}   81 bytes
```

## Proposed

```mermaid
flowchart LR
    A((device A)) -.advert.-> P
    B((device B)) -.advert.-> P
    C((device C)) -.advert.-> P
    P["proxy<br/>collects for 1 s"] -- "one message: A, B, C" --> M[(MQTT broker)]
    M --> T[tracker app]
```

```text
topic    esphome/proxy_a/sensor/ble/batch
payload  {"v":1,"d":[["C0FFEE000001",-71,3,""],["C0FFEE000002",-64,5,"tag"],["C0FFEE000003",-88,1,""]]}
```

One row of `d`:

```text
["C0FFEE000002", -64, 5, "tag"]
  |               |   |    |
  |               |   |    name: "" when the device gave none
  |               |   n: adverts heard in this second
  |               median RSSI of those adverts, dBm
  address: 12 hex digits, no colons
```

| Field | Required | Meaning |
| --- | --- | --- |
| `v` | yes | `1` |
| `d` | yes | 1 or more rows, one for each address |

- There is no timestamp: the app already uses the time of arrival.
- A second with nothing heard sends nothing.
- A message holds at most 50 rows. More devices than that go in further messages.

## What it saves

Topic plus payload for one second from a proxy to the broker, devices without names. MQTT, TCP and TLS headers are not counted.

```text
5 devices   today  ##                             585 bytes
            batch  #                              179 bytes   69 % less

20 devices  today  ########                      2340 bytes
            batch  ##                             569 bytes   76 % less

50 devices  today  ####################          5850 bytes
            batch  #####                         1349 bytes   77 % less
```

It also turns 50 messages a second into 1, so there are fewer publishes on the node and less work for the
broker. These figures are worked out from the message formats, not measured on a running site.

## Timing

Today each address has its own one second window. A batch has one window for the whole node, so a reading
waits at most one second, as now.

```mermaid
sequenceDiagram
    participant D as devices
    participant P as proxy
    participant M as broker
    D->>P: adverts from A, A, B
    D->>P: adverts from C, A
    Note over P: 1 s is up: median and count for each address
    P->>M: batch [A, B, C]
    Note over P: table emptied, next second starts
```

## Two ways to take a batch apart

The proxy sends the same batch in both. Only the reader differs.

```mermaid
flowchart TB
    subgraph one["Solution 1: the broker unbatches (EMQX)"]
        direction LR
        P1[proxy] -- "batch" --> E["EMQX rule"]
        E -- "state: A, B, C" --> R1["tracker app and<br/>other readers, unchanged"]
    end
    subgraph two["Solution 2: the app reads batches (any broker)"]
        direction LR
        P2[proxy] -- "batch" --> M2[(broker)] -- "batch" --> R2["tracker app,<br/>updated"]
    end
```

| | 1. EMQX rule | 2. App reads batches |
| --- | --- | --- |
| Smaller from proxy to broker | yes | yes |
| Smaller from broker to readers | no, the same as today | yes |
| Code to change besides the proxy | none | tracker app and every other reader |
| Works with | EMQX | any broker, Mosquitto included |

### Solution 1: the EMQX rule

Not tested yet. Try it in the rule editor's test box before any proxy changes.

```sql
FOREACH payload.d AS row
DO
  regex_replace(nth(1, row), '(..)(?!$)', '\1:') AS address,
  nth(2, row) AS rssi,
  nth(3, row) AS n,
  json_encode(nth(4, row)) AS name_json,
  now_timestamp() AS timestamp,
  regex_replace(topic, 'batch$', 'state') AS state_topic
FROM "esphome/+/sensor/ble/batch"
WHERE payload.v = 1
```

Add a **republish** action: topic `${state_topic}`, QoS 0, retain off, payload:

```text
{"timestamp":${timestamp},"address":"${address}","rssi":${rssi},"name":${name_json},"n":${n}}
```

`json_encode` keeps a quote in a device's name from breaking the message.

## What changes for solution 2

Both solutions change `proxy/common.yaml`: one window for the node, published to `.../ble/batch`. Solution 2 also changes:

| Where | Change |
| --- | --- |
| `tracker/ble_tracker/inputs.py` | Also subscribe to the batch topic; each row becomes the same event as today's message |
| Tracker setting `proxy_topic` | A second setting for the batch topic |
| `docs/recording_format.md` | No change: a recording holds topic and payload as they arrive |
| Anything else reading `.../ble/state` | Must learn the batch topic before its proxies are updated |

The new topic means an old reader ignores batches instead of failing on them.

## Rollout

```mermaid
flowchart LR
    S1["1. EMQX rule added,<br/>or app reads batches"] --> S2["2. one proxy sends<br/>batches"] --> S3["3. compare with<br/>its neighbours"] --> S4["4. the other<br/>proxies"]
```

Until a proxy is updated it keeps sending `state` messages, and they are read as before.

## Not chosen

| Option | Why not |
| --- | --- |
| Shorter field names, still one message for each device | The topic is still sent every time |
| Binary rows | About a third of the size of the JSON rows, but not readable in an MQTT client. Possible later as `v: 2` |
| zlib or gzip on the node | Gains little on messages this small and costs memory on a small chip |
