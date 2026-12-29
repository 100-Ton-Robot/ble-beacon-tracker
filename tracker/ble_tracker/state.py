"""What has been heard lately: the radios, and each device's signal at each of them."""
from collections import deque

from .inputs import Alive, Heard, Named, Online

RATE_S = 10.0           # a radio's message rate is over this long
MAX_DEVICES = 2000      # anything past this is left out, so a flood can't use up the memory
MAX_RADIOS = 200


class Radio:
    def __init__(self, name, type_):
        self.name, self.type = name, type_
        self.online = {}            # sector (None = the whole radio) -> bool, from retained topics
        self.alive = {}             # sector -> time of its last bucket
        self.messages = deque()

    def is_online(self, now, expire_s):
        said = self.online.get(None)
        if said is not None:
            return said
        return bool(self.messages) and now - self.messages[-1] <= expire_s


class Device:
    def __init__(self, address):
        self.address, self.name, self.random, self.tx_1m = address, "", None, None
        self.last_heard = 0.0
        self.flags = 0              # every name flag seen since the device appeared
        self.readings = {}          # (radio, sector) -> deque of (time, rssi, count)


class State:
    def __init__(self, window_s=5.0, expire_s=60.0):
        self.window_s, self.expire_s = window_s, expire_s
        self.radios, self.devices = {}, {}
        self.dropped = 0            # events left out by MAX_DEVICES or MAX_RADIOS

    def _radio(self, e):
        radio = self.radios.get(e.radio)
        if radio is None:
            if len(self.radios) >= MAX_RADIOS:
                self.dropped += 1
                return None
            type_ = "proxy" if isinstance(e, Heard) and e.sector is None else "mast"
            radio = self.radios[e.radio] = Radio(e.radio, type_)
        return radio

    def _device(self, address, now):
        device = self.devices.get(address)
        if device is None:
            if len(self.devices) >= MAX_DEVICES:
                self.dropped += 1
                return None
            device = self.devices[address] = Device(address)
        device.last_heard = now
        return device

    def add(self, events, now):
        """The events of one message, which arrived at `now`."""
        counted = set()
        for e in events:
            radio = self._radio(e)
            if radio is None:
                continue
            if isinstance(e, Online):
                radio.online[e.sector] = e.online
                continue
            if radio.name not in counted:
                counted.add(radio.name)
                radio.messages.append(now)
                while radio.messages[0] < now - RATE_S:
                    radio.messages.popleft()
            if isinstance(e, Alive):
                radio.alive[e.sector] = now
                continue
            device = self._device(e.address, now)
            if device is None:
                continue
            device.flags |= e.flags
            if e.name:
                device.name = e.name
            if isinstance(e, Named):
                continue
            if e.random is not None:
                device.random = e.random
            if e.tx_1m is not None:
                device.tx_1m = e.tx_1m
            device.readings.setdefault((e.radio, e.sector), deque()).append((now, e.rssi, e.count))

    def expire(self, now):
        """Forget old readings and devices not heard for expire_s."""
        for address, device in list(self.devices.items()):
            if now - device.last_heard > self.expire_s:
                del self.devices[address]
                continue
            for key, readings in list(device.readings.items()):
                while readings and readings[0][0] <= now - self.window_s:
                    readings.popleft()
                if not readings:
                    del device.readings[key]

    def signals(self, device, now):
        """(radio, sector) -> (mean dBm over the window, adverts in it)."""
        out = {}
        for key, readings in device.readings.items():
            recent = [(rssi, n) for t, rssi, n in readings if t > now - self.window_s]
            total = sum(n for _, n in recent)
            if total:
                out[key] = (sum(rssi * n for rssi, n in recent) / total, total)
        return out

    def listening(self, radio, now):
        """The sectors of a mast that are working, so that not hearing a device says something."""
        r = self.radios[radio]
        return [s for s, t in r.alive.items()
                if now - t <= self.window_s and r.online.get(s) is not False and r.online.get(None) is not False]
