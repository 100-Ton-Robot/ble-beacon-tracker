"""Recording what comes in, thinned, when asked or all the time, and deleting old recordings.

Thinning: at most one reading a second for each radio (or mast sector) and address, and only addresses that some
radio has heard at min_rssi or stronger. Messages wait HOLD_S before they are written, so that a device that
comes close keeps what was heard on its way in, and the file stays in arrival order.
"""
import json
import logging
import time
from collections import deque
from pathlib import Path
from statistics import median

from . import recording
from .inputs import Alive, Heard, Named, Online
from .recording import Message

PREFIX, SUFFIX = "run-", ".jsonl.gz"
MAX_BYTES = 200 * 1024 * 1024     # one hour's recording stops here, so a flood can't fill the disk
BAD_MAX = 100           # rejected messages kept in an hour: enough to see a fault, not to fill a disk
BAD_BYTES = 4096
HOLD_S = 60.0           # how long a message waits for its device to be heard strongly enough
HOLD_MAX = 100_000      # messages waiting; past this the oldest are decided early
FORGET_S = 3600.0       # a device silent this long has to be heard strongly again
JITTER_S = 0.5          # a reading this much early still counts as the next second's
FLUSH_S = 5.0           # what a crash can lose of what was written
RETRY_S = 60.0          # after a failure to write
log = logging.getLogger(__name__)


class Recorder:
    def __init__(self, folder, keep_days, min_rssi=-85.0, always=False, keep=()):
        self.folder, self.keep_days, self.min_rssi = Path(folder), keep_days, min_rssi
        self.keep = frozenset(keep)     # addresses recorded however weakly they are heard
        self.wanted = always        # recording is asked for, whether or not a file is open
        self.writer = self.path = self.hour = None
        self.full = None            # the hour whose recording reached MAX_BYTES
        self.retry = self.flush_due = 0.0
        self.held = deque()         # (Message, address or None)
        self.bad_hour, self.bad = None, 0
        self.strong = {}            # address -> when last heard, for those heard at min_rssi or stronger
        self.due = {}               # (radio, sector, address, kind) -> when its next reading is wanted
        self.buckets = {}           # mast rssi topic -> (first arrival, [decoded payloads])
        self.online = {}            # topic -> the last retained message, repeated at the start of each file

    @property
    def recording(self):
        return self.writer is not None

    def start(self, now):
        self.wanted, self.full, self.retry = True, None, 0.0
        if not self.writer:
            self._open(now)

    def stop(self):
        """Write what is still waiting and close."""
        self.wanted = False
        for topic in list(self.buckets):
            self._merge(topic, self.buckets[topic][0])
        while self.held:
            self._release()
        self._close()

    def add(self, message, events):
        """One input message and what the parser made of it (no events: it was bad)."""
        now = message.t
        if message.retain and events and isinstance(events[0], Online):
            self.online[message.topic] = message
        if not self.wanted:
            return
        for e in events:
            if isinstance(e, Heard) and (e.rssi >= self.min_rssi or e.address in self.keep):
                self.strong[e.address] = now
        for e in events:
            if isinstance(e, (Heard, Named)) and e.address in self.strong:
                self.strong[e.address] = now
        if events and isinstance(events[0], Alive):
            self._bucket(message)
        elif events and isinstance(events[0], (Heard, Named)):
            e = events[0]
            if self._wanted_now((e.radio, e.sector, e.address, type(e)), now):
                self.held.append((message, e.address))
        elif events or self._keep_bad(message):    # online, and bad messages: they explain faults
            self.held.append((message, None))
        while len(self.held) > HOLD_MAX:
            self._release()

    def tick(self, now):
        if not self.wanted:
            return
        for topic, (first, _) in list(self.buckets.items()):
            if now - first >= 1:
                self._merge(topic, now)
        if not self.writer and now >= self.retry and self.full != _hour(now):
            self._open(now)
        while self.held and self.held[0][0].t <= now - HOLD_S:
            self._release()
        if self.writer and now >= self.flush_due:
            self.flush_due = now + FLUSH_S
            try:
                self.writer.flush()
            except OSError as e:
                self._failed(now, e)
            self.strong = {a: t for a, t in self.strong.items() if now - t < FORGET_S}
            self.due = {k: t for k, t in self.due.items() if t > now}

    def _keep_bad(self, message):
        if _hour(message.t) != self.bad_hour:
            self.bad_hour, self.bad = _hour(message.t), 0
        if self.bad >= BAD_MAX or len(message.payload) > BAD_BYTES:
            return False
        self.bad += 1
        return True

    def _wanted_now(self, key, now):
        due = self.due.get(key, 0.0)
        if now < due - JITTER_S:
            return False
        self.due[key] = max(due, now) + 1
        return True

    def _bucket(self, message):
        """A mast sector sends several buckets a second: keep them, to make one of."""
        entry = self.buckets.get(message.topic)
        if entry and message.t - entry[0] >= 1:
            self._merge(message.topic, message.t)
            entry = None
        if not entry:
            entry = self.buckets[message.topic] = (message.t, [])
        entry[1].append(json.loads(message.payload.decode("utf-8", "replace")))

    def _merge(self, topic, now):
        """One bucket from those waiting: each address's median mean, highest peak and total count."""
        _, payloads = self.buckets.pop(topic)
        rows = {}
        for d in payloads:
            for row in d["devs"]:
                rows.setdefault(row[0].upper(), []).append(row)
        devs = []
        for address, seen in rows.items():
            row = list(seen[-1])
            row[3] = round(median(r[3] for r in seen), 1)
            row[4] = max((r[4] for r in seen if isinstance(r[4], (int, float))), default=None)   # not checked by the parser
            row[5] = sum(r[5] for r in seen)
            devs.append(row)
        self.held.append((Message(now, topic, _dumps(dict(payloads[-1], devs=devs))), devs))

    def _release(self):
        message, what = self.held.popleft()
        if isinstance(what, str):               # one device's message
            if what not in self.strong:
                return
        elif what is not None:                  # a mast's bucket: an empty one still says the sector works
            d = json.loads(message.payload)
            d["devs"] = [row for row in what if row[0].upper() in self.strong]
            message = Message(message.t, message.topic, _dumps(d))
        self._write(message)

    def _write(self, message):
        if self.writer and _hour(message.t) > self.hour:
            self._close()
            self._open(message.t)
        if not self.writer:
            return
        try:
            self.writer.write(message)
            if self.path.stat().st_size > MAX_BYTES:
                log.warning("recording stopped for the hour at %d bytes", MAX_BYTES)
                self.full = self.hour
                self._close()
        except OSError as e:
            self._failed(message.t, e)

    def _open(self, now):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.clean(now)
            stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime(now))
            path, n = self.folder / f"{PREFIX}{stamp}{SUFFIX}", 1
            while path.exists():
                n += 1
                path = self.folder / f"{PREFIX}{stamp}-{n}{SUFFIX}"
            self.writer, self.path, self.hour = recording.Writer(path, now), path, _hour(now)
            for m in self.online.values():      # so that each file replays on its own
                self.writer.write(Message(now, m.topic, m.payload, True))
            log.info("recording to %s", path)
        except OSError as e:
            self._failed(now, e)

    def _failed(self, now, error):
        log.error("can't record: %s", error)
        self.retry = now + RETRY_S
        self._close()

    def _close(self):
        if self.writer:
            writer, self.writer = self.writer, None
            try:
                writer.close()
            except OSError as e:
                log.error("recording not closed cleanly: %s", e)

    def clean(self, now):
        """Delete this app's recordings older than keep_days (0: none). Other files are left alone."""
        if not self.keep_days:
            return
        for path in self.folder.glob(f"{PREFIX}*{SUFFIX}"):
            if now - path.stat().st_mtime > self.keep_days * 86400 and path != self.path:
                path.unlink()
                log.info("deleted old recording %s", path)


def _hour(t):
    return int(t // 3600)


def _dumps(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
