"""Serve the live table from the sample run, frozen 40 s in, for the browser test.

    python3 tests/web/serve_sample.py [--off]      prints the port; stops when stdin closes
"""
import sys
import tempfile
import threading
from pathlib import Path

TRACKER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TRACKER))

from ble_tracker import recording                       # noqa: E402
from ble_tracker.app import App, Settings, dumps        # noqa: E402
from ble_tracker.ha_adverts import Adverts, entry   # noqa: E402
from ble_tracker.ha_names import Names              # noqa: E402
from ble_tracker.web import LiveTable                   # noqa: E402

# A name straight off the air that would run if the page ever treated it as markup
HOSTILE = '<img src=x onerror="alert(1)">'


def main():
    with tempfile.TemporaryDirectory() as folder:
        app = App(Settings(record_dir=folder, mast_headings={"mast1": 30}))
        app.names = Names(None)     # never started: one made-up answer from Home Assistant
        app.names.found = {"02:00:00:00:00:FF": {"device_id": "0123456789abcdef", "name": "", "area": "Shed",
                                                  "manufacturer": "", "model": "Door sensor"}}
        app.adverts = Adverts(None)
        app.adverts.found = {"02:00:00:00:00:FF": entry({"manufacturer_data": {"76": "0215"}})}
        now = None
        for m in recording.read(TRACKER / "sample" / "run.jsonl.gz"):
            now = now or m.t + 40
            if m.t > now:
                break
            app.handle(m.topic, m.payload, m.retain, m.t)
        heard = dumps({"timestamp": int(now), "address": "02:00:00:00:00:FF", "rssi": -60, "name": HOSTILE, "f": 1})
        app.handle("esphome/proxy_a/sensor/ble/state", b"junk", False, now)
        app.handle("esphome/proxy_a/sensor/ble/state", heard, False, now)

        table = LiveTable("127.0.0.1", 0, enabled="--off" not in sys.argv)
        lock = threading.Lock()

        def publish():
            app.tick(now)
            table.publish(dumps(dict(app.view, broker=True)))

        def command(payload):
            with lock:
                app.record(payload, now)
                publish()
            return True

        publish()
        table.command = command
        table.start()
        print(table.port, flush=True)
        sys.stdin.read()
        table.stop()
        app.close()


if __name__ == "__main__":
    main()
