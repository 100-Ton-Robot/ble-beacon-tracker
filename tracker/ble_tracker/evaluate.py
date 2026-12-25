"""Bearing error of the app on a recording whose truth is known (the simulator's)."""
import csv
import math
from bisect import bisect_right


def load_truth(path):
    """address -> ([t], [(x, y, moving)])"""
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            times, rows = out.setdefault(r["address"], ([], []))
            times.append(float(r["t"]))
            rows.append((float(r["x"]), float(r["y"]), int(r["moving"])))
    return out


def bearing_errors(site, truth, reports):
    """`reports`: the app's `devices` contents. -> [(error in degrees, inside the stated spread)].

    The app must have been told the masts' headings (bearings from north).
    """
    out = []
    for report in reports:
        for d in report["devices"]:
            if not d["radios"] or d["address"] not in truth:
                continue
            times, rows = truth[d["address"]]
            i = bisect_right(times, report["ts"]) - 1
            if i < 0 or report["ts"] - times[i] > 1:
                continue
            gx, gy = site.ground(*rows[i][:2])
            for mast, m in d["masts"].items():
                mx, my, _ = site.radio_position(mast)
                true = site.compass(gx - mx, gy - my)
                error = abs((m["bearing"] - true + 180) % 360 - 180)
                out.append((error, error <= m["spread"]))
    return out


def summary(errors):
    if not errors:
        return "no bearings to compare"
    e = sorted(err for err, _ in errors)
    covered = sum(c for _, c in errors) / len(errors)
    return (f"{len(e)} bearings: median error {e[len(e) // 2]:.0f} deg, 90 % within {e[math.floor(len(e) * 0.9)]:.0f} deg, "
            f"inside the stated spread {covered:.0%}")
