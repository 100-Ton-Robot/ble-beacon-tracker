"""What Home Assistant calls the devices with a Bluetooth address: its name, area and device ID, and for the
web page its manufacturer and model.

Read from Home Assistant in its own thread, so a slow answer doesn't hold up anything. Nothing is changed there.
"""
import json
import logging
import threading
import urllib.request

URL = "http://supervisor/core/api/template"
REFRESH_S = 600.0
RETRY_S = 60.0
# one [address, device id, name, area, manufacturer, model] for each device that has a Bluetooth connection and an
# entity
TEMPLATE = """{% set ns = namespace(out=[], seen=[]) %}{% for s in states %}{% set d = device_id(s.entity_id) %}
{% if d and d not in ns.seen %}{% set ns.seen = ns.seen + [d] %}{% for c in device_attr(d, 'connections') or [] %}
{% if c[0] == 'bluetooth' %}{% set ns.out = ns.out + [[c[1], d, device_attr(d, 'name_by_user') or device_attr(d, 'name'),
area_name(d), device_attr(d, 'manufacturer'), device_attr(d, 'model')]] %}{% endif %}{% endfor %}{% endif %}
{% endfor %}{{ ns.out | tojson }}"""
log = logging.getLogger(__name__)


def parse(text):
    """The template's answer -> {address: {device_id, name, area, manufacturer, model}}."""
    return {address.upper(): {"device_id": device, "name": name or "", "area": area or "",
                              "manufacturer": manufacturer or "", "model": model or ""}
            for address, device, name, area, manufacturer, model in json.loads(text)}


def fetch(token, url=URL):
    request = urllib.request.Request(url, json.dumps({"template": TEMPLATE}).encode(),
                                     {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return parse(response.read().decode())


class Names:
    """The names, refreshed now and then. get() answers from the last good read."""

    def __init__(self, token, read=fetch):
        self.token, self.read, self.found = token, read, {}
        self._stop = threading.Event()

    def get(self, address):
        """What goes into the messages: name, area and device ID."""
        found = self.found.get(address)
        return found and {k: found[k] for k in ("device_id", "name", "area")}

    def details(self, address):
        """Manufacturer and model, for the web page only."""
        found = self.found.get(address)
        return found and {k: found.get(k) for k in ("manufacturer", "model")}

    def refresh(self):
        """True when it was read."""
        try:
            found = self.read(self.token)
        except (OSError, ValueError, TypeError, AttributeError) as e:
            log.warning("can't read names from Home Assistant: %s", e)
            return False
        if len(found) != len(self.found):
            log.info("Home Assistant names %d Bluetooth addresses", len(found))
        self.found = found
        return True

    def start(self):
        def run():
            while not self._stop.wait(REFRESH_S if self.refresh() else RETRY_S):
                pass
        threading.Thread(target=run, daemon=True, name="ha-names").start()

    def stop(self):
        self._stop.set()
