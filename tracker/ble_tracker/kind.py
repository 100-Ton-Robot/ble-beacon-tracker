"""Whether a Bluetooth address is likely to stay the same."""

SEEN_FIXED_S = 1800.0       # private addresses change about every quarter of an hour
GAP_S = 3600.0              # silent this long, the count of how long it has been heard starts again
BY_TOP_BITS = {0: "non-resolvable", 1: "private", 2: "reserved", 3: "static"}


def by_address(address, random):
    """`random`: what a radio says of the address type, None when none does."""
    if random is False:
        return "public"
    kind = BY_TOP_BITS[int(address[0], 16) >> 2]
    if random:
        return kind
    # a public address can start with anything
    return f"likely {kind}" if kind in ("static", "private") else "unknown"


class Kinds:
    def __init__(self):
        self.seen = {}      # address -> [first heard, last heard]

    def of(self, address, random, last_heard):
        seen = self.seen.setdefault(address, [last_heard, last_heard])
        seen[1] = last_heard
        age = seen[1] - seen[0]
        if age < SEEN_FIXED_S:
            return by_address(address, random)
        return f"fixed (seen {age / 3600:.0f} h)" if age >= 3600 else f"fixed (seen {age / 60:.0f} min)"

    def forget(self, now):
        for address, (_, last) in list(self.seen.items()):
            if now - last > GAP_S:
                del self.seen[address]
