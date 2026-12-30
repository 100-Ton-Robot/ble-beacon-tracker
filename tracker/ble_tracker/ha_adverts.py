"""Each address's maker and device type, from what Home Assistant's Bluetooth radios hear it advertise.

Now and then, in its own thread, the app subscribes to Home Assistant's advertisements (what its Advertisement
monitor uses), listens for a short while and hangs up. Only those two are kept, in memory. Nothing is changed there.
"""
import json
import logging
import re
import threading
import time
from pathlib import Path

URL = "ws://supervisor/core/websocket"
LISTEN_S = 20.0
RETRY_S = 60.0
IDS = Path(__file__).parent / "data" / "bluetooth_ids.json"
BASE_UUID = re.compile(r"^0000([0-9a-f]{4})-0000-1000-8000-00805f9b34fb$")
log = logging.getLogger(__name__)
_ids = None


class Refused(ValueError):
    pass


def ids():
    """{"companies": {"76": name}, "services": {"180f": name}}, read once."""
    global _ids
    if _ids is None:
        _ids = json.loads(IDS.read_text(encoding="utf-8"))
    return _ids


def entry(advert):
    """One of Home Assistant's advertisements -> {"maker", "type"}, "" where it doesn't say. Nothing else is kept."""
    companies, services = ids()["companies"], ids()["services"]
    makers = [companies.get(str(int(code)), "") for code in advert.get("manufacturer_data") or {}]
    types = []
    for uuid in sorted(set(advert.get("service_uuids") or []) | set(advert.get("service_data") or {})):
        short = BASE_UUID.match(uuid.lower())
        types.append(services.get(short.group(1) if short else uuid.lower(), ""))
    return {"maker": ", ".join(filter(None, makers)), "type": ", ".join(filter(None, types))}


def collect(receive, seconds=LISTEN_S, clock=time.monotonic):
    """`receive(timeout)` -> the next message, or None when the time is up. -> {address: entry}."""
    found, end = {}, clock() + seconds
    while (left := end - clock()) > 0:
        message = receive(left)
        if message is None:
            break
        if message.get("type") == "result" and not message.get("success"):
            raise Refused((message.get("error") or {}).get("message", "refused"))
        for advert in (message.get("event") or {}).get("add") or []:
            found[str(advert["address"]).upper()] = entry(advert)
    return found


def fetch(token, url=URL, seconds=LISTEN_S):
    import websocket    # only this option needs it

    ws = websocket.create_connection(url, timeout=30)
    try:
        def receive(timeout):
            ws.settimeout(timeout)
            try:
                text = ws.recv()
            except websocket.WebSocketTimeoutException:
                return None
            if not text:
                raise OSError("Home Assistant closed the connection")
            return json.loads(text)

        receive(30)     # auth_required
        ws.send(json.dumps({"type": "auth", "access_token": token}))
        if (receive(30) or {}).get("type") != "auth_ok":
            raise Refused("not authorised")
        ws.send(json.dumps({"id": 1, "type": "bluetooth/subscribe_advertisements"}))
        return collect(receive, seconds)
    except websocket.WebSocketException as e:
        raise OSError(str(e)) from e
    finally:
        ws.close()


class Adverts:
    """What was heard at the last reads. get() answers from them."""

    def __init__(self, token, minutes=10.0, read=fetch):
        self.token, self.every_s, self.read = token, minutes * 60, read
        self.found = {}
        self.listed = frozenset()   # the app's addresses now: these keep what an earlier read found
        self._stop = threading.Event()

    def get(self, address):
        return self.found.get(address)

    def refresh(self):
        """True when it was read."""
        try:
            new = self.read(self.token)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            log.warning("can't read advertisements from Home Assistant: %s", e)
            return False
        listed, old = self.listed, self.found
        if not old:
            log.info("Home Assistant has advertisements from %d Bluetooth addresses", len(new))
        self.found = {**{a: old[a] for a in listed if a in old}, **new}
        return True

    def start(self):
        def run():
            while not self._stop.wait(self.every_s if self.refresh() else RETRY_S):
                pass
        threading.Thread(target=run, daemon=True, name="ha-adverts").start()

    def stop(self):
        self._stop.set()
