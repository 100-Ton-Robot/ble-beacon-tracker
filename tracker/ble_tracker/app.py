"""The app without its MQTT connection: messages in, messages to publish out (docs/app_messages.md).

Nothing here reads a clock: the caller says when each message arrived and when to report, so a recording
replays exactly.
"""
import json
from dataclasses import dataclass

from .bearing import SENSITIVITY_DBM, BearingSolver
from .inputs import TIME_SKEW_S, BadMessage, Parser
from .kind import Kinds
from .recording import Message
from .recorder import Recorder
from .state import RATE_S, State
from .watch import Watch

VERSION = "0.12.0"
SAME_DB = 1.0       # a bearing is kept until a sector's mean moves more than this, or the sectors change


@dataclass
class Settings:
    prefix: str = "ble-tracker"
    mast_prefix: str = "bletracker/{name}"
    proxy_topic: str = "esphome/{name}/sensor/ble/state"
    max_clock_skew_s: float = TIME_SKEW_S     # a proxy's message with a timestamp further off is refused
    window_s: float = 5.0
    expire_seconds: float = 60.0
    sensitivity_dbm: float = SENSITIVITY_DBM
    mast_headings: dict = None          # mast name -> compass bearing of its sector 0
    record_dir: str = None              # None: recording is off altogether
    record_keep_days: float = 14.0      # 0: for ever
    record_min_rssi: float = -85.0      # devices never heard this strongly are not recorded
    record_always: bool = False
    site_file: str = None               # None: no heat maps
    grid_window: tuple = None           # (x, y, width, height), site units; None: round the radios
    grid_step_m: float = None           # heat map cell size; None: from the size of the grid
    filter_weight: float = None         # how much one second's signals count in the filter; None: its default
    noise_db: float = None              # how far a signal strays from the radio model, dB; None: the default


def dumps(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class App:
    def __init__(self, settings=None):
        self.settings = settings or Settings()
        s = self.settings
        self.parser = Parser(s.mast_prefix, s.proxy_topic, s.max_clock_skew_s)
        self.state = State(s.window_s, s.expire_seconds)
        self.solver = BearingSolver(sensitivity_dbm=s.sensitivity_dbm)
        self.bad = 0
        self.watch = Watch()
        self.kinds = Kinds()
        self.names = None       # ha_names.Names, when the add-on is told to use Home Assistant's
        self.adverts = None     # ha_adverts.Adverts, when the add-on is told to read them
        self.view = None        # what the live table shows, made by tick()
        self.heatmaps = None
        self._grid_due = 0.0
        fixed = ()              # addresses the site file places: recorded however weak
        if s.site_file:
            # imported here: only heat maps need numpy
            from .heatmap import HeatMaps
            from .site import load_site
            site = load_site(s.site_file)
            fixed = site.devices
            self.heatmaps = HeatMaps(site, s.grid_step_m, floor_dbm=s.sensitivity_dbm, window=s.grid_window,
                                     **({"noise_db": s.noise_db} if s.noise_db else {}))
            if s.filter_weight and self.heatmaps.grid.motion:
                self.heatmaps.grid.motion.weight = s.filter_weight
        self.recorder = Recorder(s.record_dir, s.record_keep_days, s.record_min_rssi, s.record_always,
                                 fixed) if s.record_dir else None
        self._solved = {}       # (address, mast) -> (heard, listening, Bearing) as last worked out

    def subscriptions(self):
        return self.parser.subscriptions() + [f"{self.settings.prefix}/record"]

    def handle(self, topic, payload, retain, now):
        """One MQTT message. Never raises for anything that arrives."""
        if topic == f"{self.settings.prefix}/record":
            if not retain:
                self.record(payload.strip().lower(), now)
            return
        try:
            events = self.parser.parse(topic, payload, retain, now)
        except BadMessage as e:
            self.bad += 1
            self.watch.reject(self.parser.radio(topic), str(e), now, getattr(e, "offset", None))
            events = []
        else:
            if not events:
                return
            self.watch.accept(events, now)
            for e in events:
                if getattr(e, "flags", 0):
                    self.watch.flagged(e.radio, e.address, e.flags, e.name, now)
        if self.recorder:
            self.recorder.add(Message(now, topic, payload, retain), events)     # bad ones too
        self.state.add(events, now)

    def record(self, command, now):
        if not self.recorder or command not in (b"start", b"stop"):
            self.bad += 1
        elif command == b"start":
            self.recorder.start(now)
        else:
            self.recorder.stop()

    # --- what goes out

    def devices(self, now):
        """The `devices` message's content."""
        self.state.expire(now)
        headings = self.settings.mast_headings or {}
        masts = [(n, self.state.listening(n, now)) for n, r in self.state.radios.items() if r.type == "mast"]
        out, solved = [], {}
        self.kinds.forget(now)
        for address, device in sorted(self.state.devices.items()):
            signals = self.state.signals(device, now)
            d = {"address": address, "name": device.name, "random": device.random,
                 "last_heard": round(device.last_heard, 3),
                 "radios": {radio if sector is None else f"{radio}/{sector}": round(rssi, 1)
                            for (radio, sector), (rssi, _) in sorted(signals.items(), key=lambda kv: str(kv[0]))},
                 "masts": {}}
            d["kind"] = self.kinds.of(address, device.random, device.last_heard)
            if device.flags:
                d["flags"] = device.flags
            if self.names and self.names.get(address):
                d["ha"] = self.names.get(address)
            for mast, listening in masts:
                heard = {s: v for (radio, s), v in signals.items() if radio == mast and s is not None}
                b = None
                if heard:
                    kept = solved[address, mast] = self._bearing(self._solved.get((address, mast)), heard, listening)
                    b = kept[2]
                if b:
                    north = mast in headings
                    degrees = (b.degrees + headings[mast]) % 360 if north else b.degrees
                    d["masts"][mast] = {"bearing": round(degrees), "spread": round(b.spread),
                                        "from": "north" if north else "sector0", "sectors": b.sectors}
            out.append(d)
        self._solved = solved   # devices and masts no longer heard drop out
        return {"v": 1, "ts": round(now, 3), "devices": out}

    def _bearing(self, last, heard, listening):
        """`last` if what was heard is near enough to what it was worked out from, else a new one.

        Compared with the values last solved, not last seen, so a slow drift still gets through.
        """
        if (last and last[1] == listening and last[0].keys() == heard.keys()
                and all(abs(rssi - last[0][s][0]) <= SAME_DB for s, (rssi, _) in heard.items())):
            return last
        return heard, listening, self.solver.solve(heard, listening)

    def status(self, now):
        radios = {}
        for name, r in sorted(self.state.radios.items()):
            rate = sum(t > now - RATE_S for t in r.messages) / RATE_S
            radios[name] = {"type": r.type, "online": r.is_online(now, self.settings.expire_seconds),
                            "rate": round(rate, 1)}
        return {"v": 1, "online": True, "version": VERSION, "ts": round(now, 3), "radios": radios,
                "rejected": self.watch.rejected, "clock_off": self.watch.clock,
                "bad_messages": self.bad, "dropped": self.state.dropped,
                "recording": bool(self.recorder and self.recorder.recording)}

    def tick(self, now):
        """Once a second: [(topic, payload, retain)] to publish."""
        if self.recorder:
            self.recorder.tick(now)
        self.watch.tick(now)
        devices = self.devices(now)
        status = self.status(now)
        self.view = dict(status, devices=[self._shown(d) for d in devices["devices"]], can_record=self.recorder is not None,
                         north=sorted(self.settings.mast_headings or {}),
                         max_clock_skew_s=self.settings.max_clock_skew_s,
                         accounts={name: a.report(now) for name, a in self.watch.accounts.items()})
        if self.adverts:
            self.adverts.listed = frozenset(self.state.devices)
        out = [(f"{self.settings.prefix}/status", dumps(status), True),
               (f"{self.settings.prefix}/devices", dumps(devices), False)]
        return out + self._heatmaps(now) if self.heatmaps else out

    def _shown(self, device):
        """A device for the web page: with what Home Assistant has on it, which the messages don't carry."""
        address, more = device["address"], {}
        if self.adverts and self.adverts.get(address):
            more["adv"] = self.adverts.get(address)
        if self.names and self.names.details(address):
            more["ha_device"] = self.names.details(address)
        return dict(device, **more) if more else device

    def _heatmaps(self, now):
        prefix, out = self.settings.prefix, []
        if now >= self._grid_due:
            # Retained, but sent again now and then: one sent before the broker was reached is lost
            out.append((f"{prefix}/grid", dumps(self.heatmaps.grid.message()), True))
            self._grid_due = now + 30
        for address, content in self.heatmaps.update(self.state, now):
            ha = self.names and self.names.get(address)
            out.append((f"{prefix}/heatmap/{address.replace(':', '')}",
                        dumps(dict(content, ha=ha) if ha else content), False))
        return out

    def offline(self):
        return (f"{self.settings.prefix}/status", dumps({"v": 1, "online": False, "version": VERSION}), True)

    def close(self):
        if self.recorder:
            self.recorder.stop()
