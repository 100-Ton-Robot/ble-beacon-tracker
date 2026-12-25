import time

from ble_tracker.app import App
from ble_tracker.mqtt import serve


def test_stops_cleanly_with_no_broker():
    started = time.monotonic()
    serve(App(), "127.0.0.1:1", stop=lambda: time.monotonic() - started > 1.5)
