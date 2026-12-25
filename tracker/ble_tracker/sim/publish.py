"""Publish a run to an MQTT broker in real time. Needs paho-mqtt."""
import time


def publish(target, user, password, steps, rows_out, client=None, sleep=time.sleep, clock=time.time):
    """Send each step's messages when it is due. Retained topics are deleted again at the end.

    `steps` as engine.run() gives them; `rows_out` takes each step's truth rows.
    """
    host, _, port = target.partition(":")
    if client is None:
        import paho.mqtt.client as mqtt
        version = getattr(mqtt, "CallbackAPIVersion", None)  # paho 2.x wants to be told
        client = mqtt.Client(version.VERSION2) if version else mqtt.Client()
    if user:
        client.username_pw_set(user, password)
    retained = []
    first = next(steps, None)
    if first is None:
        return
    # If the run dies, the broker marks the first mast offline
    wills = [m.topic for m in first[1] if m.retain and m.topic.endswith("/online")]
    if wills:
        client.will_set(wills[0], b"offline", retain=True)
    client.connect(host, int(port or 1883))
    client.loop_start()
    try:
        step = first
        while step is not None:
            t, msgs, rows = step
            sleep(max(0.0, t - clock()))
            for m in msgs:
                client.publish(m.topic, m.payload, qos=0, retain=m.retain)
                if m.retain:
                    retained.append(m.topic)
            rows_out(rows)
            step = next(steps, None)
    except KeyboardInterrupt:
        pass
    finally:
        last = [client.publish(topic, b"", qos=1, retain=True) for topic in retained]
        for info in last:
            info.wait_for_publish(5)
        client.disconnect()
        client.loop_stop()
