"""python3 -m ble_tracker run --mqtt HOST[:PORT]
python3 -m ble_tracker replay RECORDING [--site site.yaml --truth truth.csv]
python3 -m ble_tracker addon            (inside the Home Assistant add-on: everything from its options)"""
import argparse
import logging
import os
import sys

from . import evaluate, recording
from .app import App, Settings, dumps
from .site import SiteError, load_site


def replay(app, path, every=1.0):
    """Run a recording through the app on its own clock. Yields a `devices` content each `every` seconds."""
    due = None
    for m in recording.read(path):
        if due is None:
            due = m.t + every
        while m.t >= due:
            yield app.devices(due)
            due += every
        app.handle(m.topic, m.payload, m.retain, m.t)
    if due is not None:
        yield app.devices(due)


def parse(argv):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--heading", action="append", default=[], metavar="MAST=DEGREES",
                        help="compass bearing of a mast's sector 0, to give bearings from north")
    common.add_argument("--window", type=float, default=Settings.window_s, help="seconds averaged")
    common.add_argument("--expire", type=float, default=Settings.expire_seconds, help="seconds until a device goes")
    common.add_argument("--prefix", default=Settings.prefix, help="topic prefix of what the app publishes")
    ap = argparse.ArgumentParser(prog="python3 -m ble_tracker")
    sub = ap.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", parents=[common], help="connect to a broker")
    run.add_argument("--mqtt", required=True, metavar="HOST[:PORT]")
    run.add_argument("--user", help="broker user name; the password comes from BLETRACKER_MQTT_PASSWORD")
    run.add_argument("--mast-prefix", default=Settings.mast_prefix)
    run.add_argument("--proxy-topic", default=Settings.proxy_topic)
    run.add_argument("--site", help="site file: publish heat maps of where each device is")
    run.add_argument("--record-dir", help="allow recording (started over MQTT), into this folder")
    run.add_argument("--keep-days", type=float, default=Settings.record_keep_days)
    run.add_argument("--record-min-rssi", type=float, default=Settings.record_min_rssi,
                     help="record only devices some radio has heard this strongly")
    run.add_argument("--record-always", action="store_true", help="record from the start")
    run.add_argument("--web", metavar="[HOST:]PORT",
                     help="serve the live table, on 127.0.0.1 unless a host is given. It has no login")
    sub.add_parser("addon", help="run as the Home Assistant add-on")
    rep = sub.add_parser("replay", parents=[common], help="run a recording through the app")
    rep.add_argument("recording")
    rep.add_argument("--site", help="site file: mast headings, and positions for --truth")
    rep.add_argument("--truth", help="the simulator's truth file: report the bearing error (needs --site)")
    a = ap.parse_args(argv)
    headings = {}
    for h in getattr(a, "heading", []):
        mast, eq, degrees = h.partition("=")
        try:
            headings[mast] = float(degrees)
        except ValueError:
            ap.error(f"--heading wants MAST=DEGREES, got {h!r}")
    if a.command == "replay" and a.truth and not a.site:
        ap.error("--truth needs --site")
    return a, headings


def main(argv=None):
    a, headings = parse(argv)
    if a.command == "addon":
        from .addon import main as addon
        return addon()
    settings = Settings(prefix=a.prefix, window_s=a.window, expire_seconds=a.expire, mast_headings=headings)
    if a.command == "run":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        settings.mast_prefix, settings.proxy_topic = a.mast_prefix, a.proxy_topic
        settings.record_dir, settings.record_keep_days = a.record_dir, a.keep_days
        settings.record_min_rssi, settings.record_always = a.record_min_rssi, a.record_always
        settings.site_file = a.site
        from .mqtt import serve
        table = None
        if a.web:
            from .web import LiveTable
            host, _, port = a.web.rpartition(":")
            try:
                table = LiveTable(host or "127.0.0.1", int(port))
            except (OSError, ValueError, OverflowError) as e:
                sys.exit(f"error: --web {a.web}: {e}")
        try:
            app = App(settings)
        except (OSError, ValueError) as e:      # SiteError is a ValueError
            sys.exit(f"error: {e}")
        serve(app, a.mqtt, a.user, os.environ.get("BLETRACKER_MQTT_PASSWORD"), table=table)
        return
    try:
        site = load_site(a.site) if a.site else None
        if site:
            for radio in site.radios.values():
                if radio.type == "mast":
                    headings.setdefault(radio.name, radio.heading)
        reports = list(replay(App(settings), a.recording))
        if a.truth:
            print(evaluate.summary(evaluate.bearing_errors(site, evaluate.load_truth(a.truth), reports)))
        else:
            for report in reports:
                print(dumps(report).decode())
    except (OSError, SiteError, recording.RecordingError) as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
