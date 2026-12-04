"""One-page printable for the carrier board: 1:1 sizing template and build instructions.

    python3 make_printable.py       # writes out/carrier_printable.svg, and out/carrier_printable.pdf if svglib and
                                    # reportlab are installed (pip install svglib reportlab; no KiCad needed)

The page is 210 x 279 mm, the area A4 and US Letter share, so it prints on either at 100 % ("Actual size"). The board
drawings are the KiCad renders in out/ (run make_carrier.py first when the board changes), placed at true scale. The
sizes and positions in the text come from the generator's own geometry: make_carrier.py is imported with a stand-in
for KiCad's pcbnew module (only its module-level numbers are used, nothing is built), so the sheet can't disagree with
the board.
"""
import os
import re
import subprocess
import sys
import types
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")


# ------------------------------------------------------------------------------------- generator geometry, no KiCad
class _Stub(types.ModuleType):
    """Stand-in for pcbnew (and anything hanging off it): every attribute is another stub, every call returns one."""
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Stub(name)

    def __call__(self, *a, **k):
        return _Stub("call")


if "pcbnew" not in sys.modules:
    sys.modules["pcbnew"] = _Stub("pcbnew")
sys.path.insert(0, HERE)
import make_carrier as G  # noqa: E402

W, H = G.W, G.H
PAGE_W, PAGE_H = 210.0, 279.0      # A4 width x Letter height: fits both
MARGIN = 10.0
INK, GREY, ACCENT = "#000", "#666", "#b00"
FONT = "Helvetica, Arial, sans-serif"


def source_commit():
    """Last commit that changed the board or its numbers, so a printed sheet can be matched to a board."""
    try:
        return subprocess.run(["git", "log", "-1", "--format=%h %cs", "--", "parameters.csv", "make_carrier.py",
                               "out/carrier.kicad_pcb"], cwd=HERE, capture_output=True, text=True,
                              check=True).stdout.strip() or "uncommitted"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


# ------------------------------------------------------------------------------------------------ KiCad renders
def render(side):
    """(inner SVG markup, viewBox origin) of out/carrier_<side>.svg. kicad-cli crops the page to the plotted items, so
    the board's corner is found from the Edge.Cuts outline (the only 0.05 mm, unfilled, #D0D2CD strokes)."""
    with open(os.path.join(OUT, f"carrier_{side}.svg")) as f:
        s = f.read()
    xs, ys = [], []
    for g in re.finditer(r'<g style="fill:#D0D2CD; fill-opacity:0\.0;\s*stroke:#D0D2CD; stroke-width:0\.0500;.*?</g>',
                         s, re.S):
        for x, y in re.findall(r"([-\d.]+)[ ,]([-\d.]+)", " ".join(re.findall(r'd="([^"]*)"', g.group(0)))):
            xs.append(float(x))
            ys.append(float(y))
    if not xs:
        sys.exit(f"carrier_{side}.svg: no Edge.Cuts outline found")
    x0, y0 = min(xs), min(ys)
    if abs(max(xs) - x0 - W) > 0.05 or abs(max(ys) - y0 - H) > 0.05:
        sys.exit(f"carrier_{side}.svg: outline {max(xs) - x0:.2f} x {max(ys) - y0:.2f}, expected {W} x {H}: "
                 "re-run make_carrier.py")
    body = s[s.index(">", s.index("<svg")) + 1:s.rindex("</svg>")]
    # KiCad adds an invisible <text> copy of every label (for search); some PDF converters draw it anyway
    body = re.sub(r"<title>.*?</title>|<desc>.*?</desc>|<text\b.*?</text>", "", body, flags=re.S)
    return body + "".join(silk_groups(body)), (x0, y0)


SILK = ("#F2EDA1", "#E8B2A7")      # kicad-cli's F.Silkscreen / B.Silkscreen colours


def silk_groups(body):
    """The silkscreen groups of a render, to draw again on top: kicad-cli plots the bottom silkscreen before the
    bottom copper pour, which hides the QR code and the logo."""
    out, depth, start = [], 0, None
    for m in re.finditer(r"<g\b[^>]*>|</g>", body):
        if m.group(0) == "</g>":
            depth -= 1
            if start is not None and depth == start[1]:
                out.append(body[start[0]:m.end()])
                start = None
        else:
            if start is None and any(f"fill:{c}; fill-opacity:1" in m.group(0) for c in SILK):
                start = (m.start(), depth)
            depth += 1
    return out


# ------------------------------------------------------------------------------------------------ drawing helpers
el = []


def add(s):
    el.append(s)


def text(x, y, s, size=2.8, weight="normal", anchor="start", fill=INK, italic=False):
    st = ' font-style="italic"' if italic else ""
    add(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
        f'fill="{fill}"{st}>{escape(s)}</text>')


def line(x1, y1, x2, y2, w=0.2, color=INK, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" stroke="{color}" stroke-width="{w}"{d}/>')


def rect(x, y, w, h, sw=0.2, color=INK, fill="none", dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<rect x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}" fill="{fill}" stroke="{color}" '
        f'stroke-width="{sw}"{d}/>')


def circle(x, y, r, sw=0.2, color=INK, fill="none"):
    add(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r:.3f}" fill="{fill}" stroke="{color}" stroke-width="{sw}"/>')


def arrow_dim(x1, y1, x2, y2, label, off=2.0, size=2.4, ext=True):
    """Dimension line between two points (horizontal or vertical), label in the middle. off shifts it sideways."""
    horiz = abs(y2 - y1) < 1e-6
    if horiz:
        ya = y1 + off
        if ext:
            line(x1, y1, x1, ya + 0.8 * (1 if off > 0 else -1), 0.1, GREY)
            line(x2, y2, x2, ya + 0.8 * (1 if off > 0 else -1), 0.1, GREY)
        line(x1, ya, x2, ya, 0.15)
        for x, d in ((x1, 1), (x2, -1)):
            add(f'<path d="M{x:.3f} {ya:.3f} l{d * 1.2:.3f} -0.45 v0.9 z" fill="{INK}"/>')
        text((x1 + x2) / 2, ya - 0.6, label, size, anchor="middle")
    else:
        xa = x1 + off
        if ext:
            line(x1, y1, xa + 0.8 * (1 if off > 0 else -1), y1, 0.1, GREY)
            line(x2, y2, xa + 0.8 * (1 if off > 0 else -1), y2, 0.1, GREY)
        line(xa, y1, xa, y2, 0.15)
        for y, d in ((y1, 1), (y2, -1)):
            add(f'<path d="M{xa:.3f} {y:.3f} l-0.45 {d * 1.2:.3f} h0.9 z" fill="{INK}"/>')
        tx, ty = xa + (0.8 if off > 0 else -0.8), (y1 + y2) / 2
        add(f'<text x="{tx:.2f}" y="{ty:.2f}" font-size="{size}" text-anchor="middle" fill="{INK}" '
            f'transform="rotate(-90 {tx:.2f} {ty:.2f})" dy="{"-0.3" if off < 0 else "0.9"}">{escape(label)}</text>')


def wrap(s, width_mm, size):
    """Greedy word wrap; Helvetica averages about 0.5 em a character."""
    per = max(10, int(width_mm / (size * 0.5)))
    lines, cur = [], ""
    for w in s.split():
        if cur and len(cur) + 1 + len(w) > per:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur:
        lines.append(cur)
    return lines


def para(x, y, s, width, size=2.85, lead=1.3, bullet=None, weight="normal"):
    """Wrapped paragraph; returns the y below it. bullet: a number or marker hung in the left margin."""
    ind = 4.0 if bullet is not None else 0.0
    if bullet is not None:
        text(x, y, str(bullet), size, "bold")
    for k, ln in enumerate(wrap(s, width - ind, size)):
        text(x + ind, y + k * size * lead, ln, size, weight)
    return y + len(wrap(s, width - ind, size)) * size * lead


def heading(x, y, s, width):
    text(x, y, s, 3.6, "bold")
    line(x, y + 1.2, x + width, y + 1.2, 0.25)
    return y + 5.6


def board(side, x, y):
    """Place a KiCad render with the board's top-left corner at (x, y), 1:1."""
    body, (bx, by) = render(side)
    add(f'<svg x="{x:.3f}" y="{y:.3f}" width="{W}" height="{H}" viewBox="{bx:.4f} {by:.4f} {W} {H}" '
        f'overflow="visible">{body}</svg>')


# ------------------------------------------------------------------------------------------------ page
def page():
    top_y = MARGIN
    text(MARGIN, top_y + 5, "BLE Tracker carrier board: sizing and build sheet", 6.0, "bold")
    text(MARGIN, top_y + 10.5, f"One XIAO nRF54L15, an Up port and two Branch ports. Board {W:g} x {H:g} mm, "
         f"2-layer. Board source {source_commit()}.", 2.9, fill=GREY)

    # ---- scale check
    sy = top_y + 18
    add(f'<rect x="{MARGIN}" y="{sy - 4.5}" width="{PAGE_W - 2 * MARGIN}" height="13" fill="#f3f3f3" stroke="none"/>')
    text(MARGIN + 2, sy, "PRINT AT 100 % / ACTUAL SIZE.", 3.0, "bold", fill=ACCENT)
    text(MARGIN + 2, sy + 4, "Check: the bars must measure 50 mm and 2 in.", 2.6)
    text(MARGIN + 2, sy + 7.3, "If not, everything below is off by the same ratio.", 2.6)
    rx = 92.0
    for k in range(51):
        h = 2.6 if k % 10 == 0 else 1.8 if k % 5 == 0 else 1.0
        line(rx + k, sy - 2.6, rx + k, sy - 2.6 + h, 0.12)
    line(rx, sy - 2.6, rx + 50, sy - 2.6, 0.25)
    text(rx + 51.5, sy - 0.8, "50 mm", 2.4)
    for k in range(17):
        x = rx + k * 25.4 / 8
        h = 2.6 if k % 8 == 0 else 1.8 if k % 4 == 0 else 1.0
        line(x, sy + 7.6, x, sy + 7.6 - h, 0.12)
    line(rx, sy + 7.6, rx + 50.8, sy + 7.6, 0.25)
    text(rx + 51.5, sy + 7.0, "2 in", 2.4)

    # ---- 1:1 drawings
    dy = sy + 16
    cols = [MARGIN + 4, MARGIN + 4 + 63, MARGIN + 4 + 126]
    titles = ["TOP, 1:1 (parts side)", "BOTTOM, 1:1 (seen from below)", "MOUNTING TEMPLATE, 1:1 (top view)"]
    for cx, t in zip(cols, titles):
        text(cx, dy, t, 2.8, "bold")
    by = dy + 8
    board("top", cols[0], by)
    board("bottom", cols[1], by)
    # labels round the top render
    text(cols[0] + G.XC, by - 0.8, "USB-C edge", 2.0, anchor="middle", fill=GREY)
    text(cols[0] + W / 2, by + H + 3.2, "antenna edge", 2.0, anchor="middle", fill=GREY)
    text(cols[1] + W / 2, by + H + 3.2, "antenna edge", 2.0, anchor="middle", fill=GREY)
    template(cols[2], by)

    # ---- instructions, two columns
    iy = by + H + 16
    cw = (PAGE_W - 2 * MARGIN - 8) / 2
    lx, rx2 = MARGIN, MARGIN + cw + 8
    y = left_column(lx, iy, cw)
    y2 = right_column(rx2, iy, cw)
    foot = PAGE_H - MARGIN + 2
    if max(y, y2) > foot - 4:
        sys.exit(f"page overflows: text ends at {max(y, y2):.1f} mm, footer at {foot:.1f} mm")
    line(MARGIN, foot - 4, PAGE_W - MARGIN, foot - 4, 0.15, GREY)
    text(MARGIN, foot - 0.8, "github.com/100-Ton-Robot/ble-beacon-tracker, boards/carrier. Generated by "
         "make_printable.py from parameters.csv and the KiCad renders in out/.", 2.2, fill=GREY)
    text(MARGIN, foot + 2.2, "The relay firmware (protocol 4) these ports are for is not written yet: see "
         "boards/carrier/README.md.", 2.2, fill=GREY)


def template(x, y):
    """Outline, M3 holes, tie square, tie band and XIAO footprint, with the mounting dimensions."""
    pts = " ".join(f"{x + px:.3f},{y + py:.3f}" for px, py in G.outline())
    add(f'<polygon points="{pts}" fill="none" stroke="{INK}" stroke-width="0.25"/>')
    # XIAO and its USB-C plug path
    xw = G.XIAO_W
    rect(x + G.XC - xw / 2, y, xw, G.XIAO_L, 0.15, GREY, dash="0.8 0.5")
    text(x + G.XC, y + G.XIAO_L / 2 - 1.5, "XIAO", 2.2, anchor="middle", fill=GREY)
    # zip-tie band
    t0, t1 = G.Y_TIE_BAND
    add(f'<rect x="{x:.3f}" y="{y + t0:.3f}" width="{W}" height="{t1 - t0:.3f}" fill="#bbb" fill-opacity="0.35"/>')
    text(x + W - 1, y + (t0 + t1) / 2 + 0.8, "TIE BAND", 1.9, anchor="end")
    # tie square
    s = G.MOUNT_SQ
    rect(x + G.TIE_C[0] - s / 2, y + G.TIE_C[1] - s / 2, s, s, 0.15, INK, dash="0.6 0.4")
    text(x + G.TIE_C[0], y + G.TIE_C[1] + 0.7, "ANT TIE", 1.9, anchor="middle")
    # M3 holes: drill circle + washer keep-out + cross
    for mx, my in G.M3_XY:
        circle(x + mx, y + my, G.M3_HOLE / 2, 0.25)
        circle(x + mx, y + my, G.M3_KEEP / 2, 0.1, GREY)
        line(x + mx - 2.5, y + my, x + mx + 2.5, y + my, 0.1)
        line(x + mx, y + my - 2.5, x + mx, y + my + 2.5, 0.1)
    (m1x, m1y), (m2x, _) = G.M3_XY
    arrow_dim(x, y, x + W, y, f"{W:g}", off=-2.6)
    arrow_dim(x + W, y, x + W, y + H, f"{H:g}", off=2.6)
    arrow_dim(x + m1x, y + m1y, x + m2x, y + m1y, f"M3 holes {m2x - m1x:g} centre to centre", off=H - m1y + 3.5)
    arrow_dim(x + m1x, y + m1y, x + m1x, y + H, f"{H - m1y:g}", off=-5.3)
    text(x, y + H + 8.0, f"M3 hole {G.M3_HOLE:g} mm, {G.CARRIER_M3_INSET[0]:g} from the sides; "
         f"washer {G.M3_KEEP:g} mm max", 2.0)


def left_column(x, y, w):
    y = heading(x, y, "Parts (one board)", w)
    for s in ["XIAO nRF54L15 (U1) and its antenna on an IPEX4 / MHF4 pigtail",
              "B5819W Schottky diode, SOD-123 (D1). Must be fitted: there is no bridge.",
              "Per port, as wanted: JST PH 2.0 mm 4-pin vertical (B4B-PH-K-S) and / or a 1x4 2.54 mm pin header, "
              "or solder the wires in",
              "2 x M3 screw + washer; 1/2 in adhesive tie mount (HS-100); 2 zip ties"]:
        y = para(x, y, s, w, bullet="-") + 0.6
    y += 2
    y = heading(x, y, "Soldering order (everything on the top)", w)
    steps = [
        "D1 first, while there is room. Cathode band toward the antenna end (away from the USB-C edge); "
        "the anode pad is nearer the top edge.",
        "XIAO: flat on its castellated pads, components up, USB-C end flush with the top edge (nothing may "
        "overhang into the plug path). Tack one corner pad, check it sits square on both rows, then solder "
        "all 14 pads. Its underside pads are not used: the board has no copper under it.",
        "Headers, per port: JST PH and / or the Dupont header from the top. Pin 1 (5V) is at the top of every "
        "port; match the JST to its silkscreen outline. Unused ports can stay empty.",
        "Clean off flux, then do the checks (right) before plugging anything in.",
        "Snap the antenna pigtail onto the IPEX4 last, straight down toward the antenna edge."]
    for k, s in enumerate(steps, 1):
        y = para(x, y, s, w, bullet=k) + 1.0
    y += 1.5
    y = heading(x, y, "Mounting", w)
    for k, s in enumerate([
            "Two M3 screws with washers through the corner holes (the circles are copper-free; keep washers inside "
            "them). Drill through the template above, or mark through the board itself.",
            "One zip tie right round the board in the TIE BAND (between Branch 1 / Up and Branch 2) holds the "
            "USB-C end of the XIAO down.",
            "Stick the HS-100 tie mount on the ANT TIE square, lay the pigtail over it and zip-tie it through the "
            "mount and the two slit seats, round the peg, so a tug on the cable can't reach the IPEX4."], 1):
        y = para(x, y, s, w, bullet=k) + 1.0
    return y


def right_column(x, y, w):
    y = heading(x, y, "Pinout (all three ports)", w)
    rows = [("Pin", "Silk", "Up port", "Branch 1", "Branch 2"),
            ("1", "5V", "5 V in", "5 V out", "5 V out"),
            ("2", "G", "GND", "GND", "GND"),
            ("3", "D", "DATA out (D10)", "DATA in (D0)", "DATA in (D1)"),
            ("4", "C", "CMD in (D7)", "CMD out", "CMD out")]
    cx = [0, 8, 16, 41, 63]
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            text(x + cx[c], y + r * 4.0, v, 2.6, "bold" if r == 0 else "normal")
        if r == 0:
            line(x, y + 1.2, x + w, y + 1.2, 0.12, GREY)
    y += len(rows) * 4.0 + 1.0
    for s in [
            "Pin 1 is the top pin of every port (toward the USB-C edge). Same pinout as the rev 3 deck's J1, so "
            "cables are straight-through, pin 1 to pin 1.",
            "Up goes to the gateway, or to a Branch port on the radio nearer to it. Branch 1 and 2 take the next "
            "radios out, so radios chain or branch toward one gateway cable.",
            "5V and CMD pass straight through to both Branch ports; D1 feeds the XIAO from the cable's 5V, so a "
            "radio on USB can't back-feed the cable (the radio sees about 0.3 to 0.4 V less)."]:
        y = para(x, y, s, w, bullet="-") + 0.6
    y += 2
    y = heading(x, y, "Checks before power (multimeter)", w)
    for k, s in enumerate([
            "Look: no solder bridges between XIAO pads; D1's band toward the antenna end.",
            "Resistance, each port: pin 1 to pin 2 must not be a short (5V to GND).",
            "Continuity across ports: pins 1, 2 and 4 connect to the same pins on the other two ports; the three "
            "pin 3s do not connect to each other.",
            "Pin 3s: Up to XIAO D10, Branch 1 to D0, Branch 2 to D1. Pin 4 to XIAO D7.",
            "Diode test, red on any port pin 1, black on the XIAO's 5V pad: about 0.2 to 0.4 V. Reversed: open "
            "(OL). Open both ways = D1 not soldered; near 0 both ways = a bridge.",
            "First power: 5 V current-limited (about 100 mA) into the Up port. The XIAO's 5V pad reads about "
            "0.3 V under the supply.",
            "Back-feed: unplug the cable, power the XIAO from USB-C: every port pin 1 must stay near 0 V."], 1):
        y = para(x, y, s, w, bullet=k) + 0.8
    return y


def main():
    page()
    svg = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{PAGE_W}mm" height="{PAGE_H}mm" '
           f'viewBox="0 0 {PAGE_W} {PAGE_H}" font-family="{FONT}">\n'
           f'<title>BLE Tracker carrier board: sizing and build sheet</title>\n'
           f'<rect width="{PAGE_W}" height="{PAGE_H}" fill="#fff"/>\n' + "\n".join(el) + "\n</svg>\n")
    out = os.path.join(OUT, "carrier_printable.svg")
    with open(out, "w") as f:
        f.write(svg)
    print("wrote", os.path.relpath(out, HERE))
    try:
        from svglib.svglib import svg2rlg
        from reportlab.graphics import renderPDF
    except ImportError:
        print("PDF skipped: pip install svglib reportlab to write out/carrier_printable.pdf")
        return
    pdf = out[:-4] + ".pdf"
    renderPDF.drawToFile(svg2rlg(out), pdf)
    print("wrote", os.path.relpath(pdf, HERE))


if __name__ == "__main__":
    main()
