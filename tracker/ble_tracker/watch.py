"""What the log says of input that was rejected or had to be flagged, kept short however much of it arrives."""
import logging
from collections import deque

from .inputs import ClockOff, Heard
from .state import MAX_RADIOS

DAY_S = 86400
OFFSET_S = 60.0             # the clock offsets' average, smallest and largest are over this long
LINES_MAX = 100             # a day, over both kinds
REPORT_S = 3600.0           # rejected messages: one line for this long
LISTED = 5                  # radios and reasons named in that line
REASONS_MAX = 1000          # (radio, reason) pairs counted between two lines
log = logging.getLogger(__name__)


def radio_name(name):
    """A radio's name comes from the topic: fit to be shown."""
    return "".join(c for c in name if c.isprintable())[:64]


class Account:
    """One radio's counts since the app started, and its clock offsets over the last OFFSET_S."""

    def __init__(self):
        self.accepted = self.flagged = 0
        self.refused = {}               # reason (one of the parser's fixed texts) -> messages
        self.clock_refused, self.clock_worst = 0, 0.0      # those refused for their timestamp
        self.untimed = 0
        self.offset_last = None
        # [second, offsets, their sum, smallest, largest]: one for each second, so a flood can't grow it
        self.recent = deque()
        self.last_accepted = self.last_refused = None      # when
        self.last_reason = None

    def offset(self, v, now):
        self.offset_last = v
        second = int(now)
        if self.recent and self.recent[-1][0] == second:
            entry = self.recent[-1]
            entry[1:] = entry[1] + 1, entry[2] + v, min(entry[3], v), max(entry[4], v)
        else:
            self.recent.append([second, 1, v, v, v])
            self._forget(now)

    def _forget(self, now):
        while self.recent and self.recent[0][0] <= now - OFFSET_S:
            self.recent.popleft()

    def report(self, now):
        def seconds(v):
            return None if v is None else round(v, 1)

        self._forget(now)
        count = sum(e[1] for e in self.recent)
        return {"accepted": self.accepted, "refused": sum(self.refused.values()), "reasons": dict(self.refused),
                "flagged": self.flagged, "clock_refused": self.clock_refused, "untimed": self.untimed,
                "offset": {"last": seconds(self.offset_last),
                           "min": seconds(min((e[3] for e in self.recent), default=None)),
                           "mean": seconds(sum(e[2] for e in self.recent) / count if count else None),
                           "max": seconds(max((e[4] for e in self.recent), default=None))},
                "last_accepted": self.last_accepted, "last_refused": self.last_refused,
                "last_reason": self.last_reason}


class Watch:
    def __init__(self):
        self.accounts = {}          # radio -> Account
        self.waiting = {}           # (radio, reason) -> rejected since the last line about them
        self.worst = {}             # radio -> the furthest off since the last line
        self.told = set()           # addresses whose flags are in today's log
        self.day, self.lines, self.due = None, 0, 0.0

    def _account(self, radio):
        """None once there are too many radios to keep count of."""
        account = self.accounts.get(radio)
        if account is None and len(self.accounts) < MAX_RADIOS:
            account = self.accounts[radio] = Account()
        return account

    @property
    def rejected(self):
        return {r: sum(a.refused.values()) for r, a in self.accounts.items() if a.refused}

    @property
    def clock(self):
        return {r: [a.clock_refused, round(a.clock_worst, 1)] for r, a in self.accounts.items() if a.clock_refused}

    def accept(self, events, now):
        """The events of one message that passed."""
        e = events[0]
        account = self._account(radio_name(e.radio))
        if account is None:
            return
        account.accepted += 1
        account.last_accepted = round(now, 3)
        account.flagged += any(getattr(x, "flags", 0) for x in events)
        if isinstance(e, Heard) and e.sector is None:     # only a proxy sends a timestamp
            if e.offset is None:
                account.untimed += 1
            else:
                account.offset(e.offset, now)

    def reject(self, radio, reason, now, offset=None):
        """`offset`: for a message refused for its timestamp, how far off that was, in seconds."""
        radio = radio_name(radio)
        account = self._account(radio)
        if account:
            account.refused[reason] = account.refused.get(reason, 0) + 1
            account.last_refused, account.last_reason = round(now, 3), reason
            if offset is not None:
                account.clock_refused += 1
                account.clock_worst = max(account.clock_worst, offset, key=abs)
                account.offset(offset, now)
                self.worst[radio] = max(self.worst.get(radio, 0.0), offset, key=abs)
        key = radio, reason
        if key in self.waiting or len(self.waiting) < REASONS_MAX:
            self.waiting[key] = self.waiting.get(key, 0) + 1

    def flagged(self, radio, address, flags, name, now):
        """Once a day for each device."""
        self._roll(now)
        if address not in self.told and self._line("flagged name: %s from %s, flags %d, name %r",
                                                    address, radio_name(radio), flags, name):
            self.told.add(address)

    def tick(self, now):
        self._roll(now)
        if not self.waiting or now < self.due:
            return
        worst = sorted(self.waiting.items(), key=lambda kv: -kv[1])
        listed = ", ".join(f"{radio!r} {reason}: {n}" + self._off(radio, reason) for (radio, reason), n in worst[:LISTED])
        if self._line("rejected %d messages: %s%s", sum(self.waiting.values()), listed,
                      ", ..." if len(worst) > LISTED else ""):
            self.waiting, self.worst, self.due = {}, {}, now + REPORT_S

    def _off(self, radio, reason):
        if reason != ClockOff.REASON or radio not in self.worst:
            return ""
        return f" (up to {self.worst[radio]:+.0f} s)"

    def _roll(self, now):
        day = int(now // DAY_S)     # UTC
        if day != self.day:
            self.day, self.lines, self.told = day, 0, set()

    def _line(self, message, *args):
        if self.lines >= LINES_MAX:
            return False
        self.lines += 1
        log.warning(message, *args)
        if self.lines == LINES_MAX:
            log.warning("no more about rejected or flagged messages today")
        return True
