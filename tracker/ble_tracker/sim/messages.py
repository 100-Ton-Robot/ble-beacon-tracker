"""The MQTT messages real radios send, byte for byte in layout.

Mast: layout v3 in gateway/README.md (the gateway's component). Proxy: the ESPHome package in proxy/.
"""
import json
import math


def dumps(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def mean1(total, count):
    """Mean with one decimal, half away from zero, as the gateway writes it."""
    q = (2 * abs(total * 10) + count) // (2 * count)
    return (-q if total < 0 else q) / 10


def mast_rssi(t_ms_epoch, seq, t_ms, chip, adverts):
    """One sector's bucket. `adverts`: [(address, random, adv_type, rssi, tx_1m or None)], any order."""
    devs = {}
    for address, random_, adv_type, rssi, tx_1m in adverts:
        d = devs.setdefault(address, [random_, adv_type, [], tx_1m])
        d[2].append(rssi)
    rows = [[a, r, k, mean1(sum(v), len(v)), max(v), len(v), tx] for a, (r, k, v, tx) in devs.items()]
    rows.sort(key=lambda row: -row[3])
    return dumps({"t": t_ms_epoch, "seq": seq, "t_ms": t_ms, "tick_ms": 200, "chan": 0, "load": 0,
                  "chip": chip, "suspect": False, "devs": rows})


def ad_data(name=None, ibeacon=None, eddystone=None):
    """Raw advertising data. `ibeacon` = 1 m power; `eddystone` = 1 m power (advertised as at 0 m)."""
    data = bytes([2, 0x01, 0x06])
    if ibeacon is not None:  # company 0x004C, type 2, made-up UUID, major 1, minor 1, power at 1 m
        data += bytes([26, 0xFF, 0x4C, 0x00, 0x02, 0x15]) + bytes(range(16)) + bytes([0, 1, 0, 1, ibeacon & 0xFF])
    if eddystone is not None:  # UID frame: power at 0 m is the 1 m power + 41
        data += bytes([3, 0x03, 0xAA, 0xFE, 23, 0x16, 0xAA, 0xFE, 0x00, (eddystone + 41) & 0xFF]) + bytes(18)
    if name:
        encoded = name.encode("utf-8")
        data += bytes([len(encoded) + 1, 0x09]) + encoded
    if len(data) > 31:
        raise ValueError(f"advert of {len(data)} bytes: the name {name!r} is too long for this kind of beacon")
    return data


def mast_adv(address, mast, sector, chip, t_ms_epoch, rssi, random_, adv_type, refresh, data):
    """A payload record, with the fields the gateway splits out of `data`."""
    msg = {"id": address, "mast": mast, "sector": sector, "chip": chip, "t": t_ms_epoch, "suspect": False,
           "kind": "adv", "rssi": rssi, "random": random_, "adv_type": adv_type, "refresh": refresh,
           "age_ms": 0, "data": data.hex()}
    name = manufacturer = service = None
    uuids, i = [], 0
    while i < len(data):
        n, kind = data[i], data[i + 1]
        value = data[i + 2:i + 1 + n]
        if kind == 0x09:
            name = value.decode("utf-8")
        elif kind == 0xFF:
            manufacturer = value.hex()
        elif kind == 0x16:
            service = (value[2:].hex(), f"0x{int.from_bytes(value[:2], 'little'):04x}")
        elif kind == 0x03:
            uuids.append(f"0x{int.from_bytes(value, 'little'):04x}")
        i += 1 + n
    if name is not None:
        msg["name"] = name
    if manufacturer is not None:
        msg["manufacturerdata"] = manufacturer
    if service is not None:
        msg["servicedata"], msg["servicedatauuid"] = service
    if uuids:
        msg["uuids"] = uuids
    return dumps(msg)


def mast_info():
    return dumps({"format": 3, "esphome": "2026.10.1", "build": 1770000000})


def median(rssi):
    """Median of whole dBm values as a whole number, half away from zero (the proxy package's lroundf)."""
    s = sorted(rssi)
    total = s[(len(s) - 1) // 2] + s[len(s) // 2]
    q = math.floor(abs(total) / 2 + 0.5)
    return -q if total < 0 else q


def proxy_state(t_s, address, rssi, name, n):
    """One address's last second as a proxy sends it: the median of the `n` adverts heard."""
    return dumps({"timestamp": int(t_s), "address": address, "rssi": rssi, "name": name, "n": n})
