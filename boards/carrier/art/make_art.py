"""Turn the carrier board's artwork into plain bitmaps that make_carrier.py draws as silkscreen.

    python3 make_art.py        # needs segno (QR codes) and svgelements (SVG paths and transforms); Pillow not needed

Writes, next to this file:
    repo_qr.txt   the repo URL as a QR code (error correction M), one character per module, '1' = dark, no border
    logo.txt      logo.svg rendered to a monochrome bitmap at its size on the board (CARRIER_LOGO, PIXEL mm per pixel),
    logo_top.txt  the same at CARRIER_LOGO_TOP's size, for the top side
                  '1' = ink (black in the SVG), white shapes cut out, strokes at least CARRIER_LOGO_LINE wide,
                  black fills grown by CARRIER_LOGO_GROW

The board generator runs inside the KiCad image, which has neither library; it only reads these text files, so
re-run this script (and commit its outputs) whenever the URL or the logo changes.

Logo rendering: every shape is painted in document order (fill, then stroke), black = ink and white = no ink, so
white shapes drawn over black ones leave gaps as they do in the SVG. Fills use the shape's fill rule (nonzero by
default), strokes are round-capped and round-joined. Anything that is neither black nor white counts as ink.
"""
import math
import os

import sys

import segno
from svgelements import SVG, Close, Color, Move, Path, Shape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "common"))   # params.py
import params  # noqa: E402

P = params.load(boards=["carrier"])
FAB = params.load_fab()
URL = "https://github.com/100-Ton-Robot/ble-beacon-tracker"
LOGO_SVG = os.path.join(HERE, "logo.svg")
LOGOS = {"logo.txt": P["CARRIER_LOGO"][0], "logo_top.txt": P["CARRIER_LOGO_TOP"][0]}   # bitmap: height in mm
LOGO_LINE = max(P["CARRIER_LOGO_LINE"], FAB["FAB_SILK_LINE_MIN"])
LOGO_GROW = P["CARRIER_LOGO_GROW"]     # mm added to the width of black-filled shapes (lettering)
PIXEL = 0.025          # mm per bitmap pixel on the board
CURVE_STEPS = 24       # line segments per curve when flattening


def write_bitmap(path, rows, header):
    with open(path, "w") as f:
        for line in header:
            f.write(f"# {line}\n")
        for r in rows:
            f.write("".join("1" if v else "0" for v in r) + "\n")


def qr():
    q = segno.make(URL, error="m", micro=False, boost_error=False)
    rows = [list(r) for r in q.matrix]
    write_bitmap(os.path.join(HERE, "repo_qr.txt"), rows,
                 [f"QR code for {URL}", f"version {q.version}, error correction {q.error}, "
                  f"{len(rows)} x {len(rows)} modules, no quiet zone (the board adds it)", "made by make_art.py"])
    return q.version, len(rows)


def subpaths(path):
    """Flatten a reified svgelements Path into closed or open polylines [(x, y), ...]."""
    out, cur = [], []
    for seg in path:
        if isinstance(seg, Move):
            if len(cur) > 1:
                out.append(cur)
            cur = [(seg.end.x, seg.end.y)]
        elif isinstance(seg, Close):
            if cur:
                cur.append(cur[0])
                out.append(cur)
            cur = []
        else:
            n = 1 if type(seg).__name__ == "Line" else CURVE_STEPS
            for k in range(1, n + 1):
                p = seg.point(k / n)
                cur.append((p.x, p.y))
    if len(cur) > 1:
        out.append(cur)
    return out


def ink(color):
    """True = ink, False = no ink, None = not painted."""
    if color is None or color.value is None or Color(color).alpha == 0:
        return None
    c = Color(color)
    return not (c.red > 200 and c.green > 200 and c.blue > 200)


def logo(name, LOGO_H):
    svg = SVG.parse(LOGO_SVG, reify=True)
    items = []
    for e in svg.elements():
        if not isinstance(e, Shape):
            continue
        polys = subpaths(Path(e))
        if not polys:
            continue
        sw = e.implicit_stroke_width if e.stroke is not None and e.stroke.value is not None else 0.0
        items.append((polys, ink(e.fill), e.values.get("fill-rule", "nonzero"), ink(e.stroke) if sw else None, sw))
    xs = [x for polys, *_, sw in items for p in polys for x, _ in p]
    ys = [y for polys, *_, sw in items for p in polys for _, y in p]
    mm = LOGO_H / (max(ys) - min(ys))                 # mm on the board per SVG unit (height from the outlines)
    min_sw = LOGO_LINE / mm
    items = [(polys, f, rule, s, max(sw, min_sw) if s is not None else sw) for polys, f, rule, s, sw in items]
    pad = max(sw for *_, sw in items) / 2
    x0, y0, x1, y1 = min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad
    px = PIXEL / mm
    nx, ny = math.ceil((x1 - x0) / px), math.ceil((y1 - y0) / px)
    img = [[False] * nx for _ in range(ny)]

    def fill(polys, rule, val):
        for j in range(ny):
            yc = y0 + (j + 0.5) * px
            hits = []
            for p in polys:
                for (ax, ay), (bx, by) in zip(p, p[1:] + p[:1]):
                    if ay == by or not (min(ay, by) <= yc < max(ay, by)):
                        continue
                    hits.append((ax + (yc - ay) * (bx - ax) / (by - ay), 1 if by > ay else -1))
            hits.sort()
            wind = 0
            for k in range(len(hits) - 1):
                wind += hits[k][1]
                inside = (wind != 0) if rule == "nonzero" else (sum(1 for _ in hits[:k + 1]) % 2 == 1)
                if inside:
                    i0 = max(0, math.ceil((hits[k][0] - x0) / px - 0.5))
                    i1 = min(nx - 1, math.floor((hits[k + 1][0] - x0) / px - 0.5))
                    for i in range(i0, i1 + 1):
                        img[j][i] = val

    def stroke(polys, w, val):
        r = w / 2
        for p in polys:
            for (ax, ay), (bx, by) in zip(p, p[1:]):
                i0, i1 = max(0, int((min(ax, bx) - r - x0) / px)), min(nx - 1, int((max(ax, bx) + r - x0) / px) + 1)
                j0, j1 = max(0, int((min(ay, by) - r - y0) / px)), min(ny - 1, int((max(ay, by) + r - y0) / px) + 1)
                dx, dy = bx - ax, by - ay
                ll = dx * dx + dy * dy
                for j in range(j0, j1 + 1):
                    yc = y0 + (j + 0.5) * px
                    for i in range(i0, i1 + 1):
                        xc = x0 + (i + 0.5) * px
                        t = 0.0 if ll == 0 else max(0.0, min(1.0, ((xc - ax) * dx + (yc - ay) * dy) / ll))
                        if (xc - ax - t * dx) ** 2 + (yc - ay - t * dy) ** 2 <= r * r:
                            img[j][i] = val

    for polys, f, rule, s, sw in items:
        if f is not None:
            fill(polys, rule, f)
            if f and LOGO_GROW > 0:      # thicken ink fills (thin letter strokes) by outlining them in ink
                stroke(polys, LOGO_GROW / mm, True)
        if s is not None:
            stroke(polys, sw, s)
    # trim empty margins
    rows = [r for r in img]
    while rows and not any(rows[0]):
        rows.pop(0)
    while rows and not any(rows[-1]):
        rows.pop()
    cols = [i for i in range(nx) if any(r[i] for r in rows)]
    rows = [r[cols[0]:cols[-1] + 1] for r in rows]
    write_bitmap(os.path.join(HERE, name), rows,
                 [f"pixel_mm {PIXEL}", f"logo.svg at {LOGO_H:g} mm tall (outlines), strokes at least {LOGO_LINE:g} mm, "
                  f"{len(rows[0])} x {len(rows)} pixels", "1 = ink; made by make_art.py"])
    return len(rows[0]), len(rows)


if __name__ == "__main__":
    v, n = qr()
    print(f"repo_qr.txt: version {v}, {n} x {n} modules")
    for name, height in LOGOS.items():
        w, h = logo(name, height)
        print(f"{name}: {w} x {h} pixels, {height:g} mm tall")
