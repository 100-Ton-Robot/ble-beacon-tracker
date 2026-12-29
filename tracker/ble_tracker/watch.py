"""What the log says of input that was rejected or had to be flagged, kept short however much of it arrives."""
import logging

from .state import MAX_RADIOS

DAY_S = 86400
LINES_MAX = 100             # a day, over both kinds
REPORT_S = 3600.0           # rejected messages: one line for this long
LISTED = 5                  # radios and reasons named in that line
REASONS_MAX = 1000          # (radio, reason) pairs counted between two lines
log = logging.getLogger(__name__)


def radio_name(name):
    """A radio's name comes from the topic: fit to be shown."""
    return "".join(c for c in name if c.isprintable())[:64]


class Watch:
    def __init__(self):
        self.rejected = {}          # radio -> messages rejected since the start
        self.waiting = {}           # (radio, reason) -> rejected since the last line about them
        self.told = set()           # addresses whose flags are in today's log
        self.day, self.lines, self.due = None, 0, 0.0

    def reject(self, radio, reason):
        radio = radio_name(radio)
        if radio in self.rejected or len(self.rejected) < MAX_RADIOS:
            self.rejected[radio] = self.rejected.get(radio, 0) + 1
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
        listed = ", ".join(f"{radio!r} {reason}: {n}" for (radio, reason), n in worst[:LISTED])
        if self._line("rejected %d messages: %s%s", sum(self.waiting.values()), listed,
                      ", ..." if len(worst) > LISTED else ""):
            self.waiting, self.due = {}, now + REPORT_S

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
