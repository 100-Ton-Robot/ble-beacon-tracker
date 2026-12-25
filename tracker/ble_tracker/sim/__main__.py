"""python3 -m ble_tracker.sim SCENARIO [--seed N] (--out FILE | --mqtt HOST[:PORT]) [--truth FILE]"""
import argparse
import csv
import os
import sys
import time

from .. import recording
from ..site import SiteError
from .engine import TRUTH_FIELDS, run
from .scenario import load_scenario

START = 1770000000.0  # the made-up clock of a run written to a file


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m ble_tracker.sim", description="Simulate radios hearing beacons.")
    ap.add_argument("scenario", help="scenario YAML file")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--duration", type=float, help="seconds, instead of the scenario's")
    ap.add_argument("--out", help="write a recording (.jsonl or .jsonl.gz), as fast as it can, no broker")
    ap.add_argument("--mqtt", metavar="HOST[:PORT]", help="publish to a broker in real time")
    ap.add_argument("--user", help="broker user name; the password comes from BLETRACKER_MQTT_PASSWORD")
    ap.add_argument("--truth", help="write where every device really was (CSV)")
    a = ap.parse_args(argv)
    if bool(a.out) == bool(a.mqtt):
        ap.error("give one of --out and --mqtt")
    try:
        scenario = load_scenario(a.scenario)
    except (OSError, SiteError) as e:
        sys.exit(f"error: {e}")

    start = START if a.out else time.time()
    steps = run(scenario, a.seed, start, a.duration)
    truth_file = open(a.truth, "w", newline="", encoding="utf-8") if a.truth else None
    truth = csv.writer(truth_file, lineterminator="\n") if truth_file else None
    if truth:
        truth.writerow(TRUTH_FIELDS)

    def rows_out(rows):
        if truth:
            truth.writerows(rows)

    try:
        if a.out:
            count = 0
            with recording.Writer(a.out, start) as out:
                for _, msgs, rows in steps:
                    for m in msgs:
                        out.write(m)
                    count += len(msgs)
                    rows_out(rows)
            print(f"{count} messages -> {a.out}")
        else:
            from .publish import publish
            publish(a.mqtt, a.user, os.environ.get("BLETRACKER_MQTT_PASSWORD"), steps, rows_out)
    finally:
        if truth_file:
            truth_file.close()


if __name__ == "__main__":
    main()
