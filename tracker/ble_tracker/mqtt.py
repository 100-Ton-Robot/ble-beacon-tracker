"""The broker connection. Needs paho-mqtt."""
import logging
import queue
import signal
import time

import paho.mqtt.client as paho

from .app import dumps

log = logging.getLogger(__name__)
QUEUE_MAX = 10000


def serve(app, target, user=None, password=None, stop=None, table=None, tls=False):
    """Run the app against a broker until SIGINT or SIGTERM (or `stop()` says so).

    `table`: a web.LiveTable to feed and take record commands from.
    """
    host, _, port = target.partition(":")
    version = getattr(paho, "CallbackAPIVersion", None)   # paho 2.x wants to be told
    client = paho.Client(version.VERSION2) if version else paho.Client()
    if user:
        client.username_pw_set(user, password)
    if tls:
        client.tls_set()
    client.will_set(*app.offline()[:2], retain=True)
    # Messages are handed to this thread, so the app needs no locks
    inbox = queue.Queue(QUEUE_MAX)
    lost = [0]

    def on_connect(client, userdata, flags, code, *properties):
        # paho 2 gives a reason object, paho 1 a number
        if getattr(code, "is_failure", code != 0):
            log.error("the broker refused the connection: %s", code)
            return
        log.info("connected to the broker")
        client.subscribe([(topic, 0) for topic in app.subscriptions()])

    def on_message(client, userdata, m):
        try:
            inbox.put_nowait((m.topic, m.payload, m.retain, time.time()))
        except queue.Full:
            lost[0] += 1

    client.on_connect, client.on_message = on_connect, on_message
    stopping = []
    if stop is None:
        for number in (signal.SIGINT, signal.SIGTERM):
            signal.signal(number, lambda *_: stopping.append(True))
        stop = lambda: bool(stopping)

    if table:
        def command(payload):
            # Goes the same way as the MQTT command, on this thread
            try:
                inbox.put_nowait((f"{app.settings.prefix}/record", payload, False, time.time()))
            except queue.Full:
                return False
            return True

        table.command = command
        table.start()

    client.connect_async(host, int(port or 1883))
    client.loop_start()
    due = time.monotonic() + 1
    try:
        while not stop():
            try:
                app.handle(*inbox.get(timeout=max(0.0, min(due - time.monotonic(), 0.2))))
            except queue.Empty:
                pass
            if time.monotonic() >= due:
                for topic, payload, retain in app.tick(time.time()):
                    client.publish(topic, payload, qos=0, retain=retain)
                if table:
                    table.publish(dumps(dict(app.view, broker=client.is_connected())))
                if lost[0]:
                    log.warning("fell behind: %d messages lost", lost[0])
                    lost[0] = 0
                due = max(due + 1, time.monotonic())
    finally:
        if table:
            table.stop()
        app.close()
        try:
            client.publish(*app.offline()[:2], qos=1, retain=True).wait_for_publish(5)
        except (RuntimeError, ValueError):
            pass    # not connected: the broker has sent the last will already, or was never reached
        client.disconnect()
        client.loop_stop()
