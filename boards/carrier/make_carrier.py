"""Generate the carrier board (one XIAO nRF54L15, an Up port and two branch ports) with KiCad 7's pcbnew API.

    python3 make_carrier.py                 # writes out/carrier.kicad_pcb, fills zones, runs DRC, exports a Gerber +
                                            # drill zip and top / bottom SVG renders into out/
    python3 make_carrier.py --fab jlcpcb    # the same board held to a fab's rules, into out_jlcpcb/

Sizes come from parameters.csv here, ../../common/parameters.csv (XIAO, tie mount) and ../../builds/pcb/parameters.csv
(track, via and clearance rules, shared with the mast boards); fab rules from ../../fab/. The routing lanes below are
a layout, not measurements, so they live here. Needs KiCad 7 or later (pcbnew Python module, kicad-cli).

Board frame: mm from the top-left corner, top view, x right, y down. USB-C end of the XIAO on the top edge, Branch
ports on the left, Up on the right, antenna edge at the bottom.

Wiring (relay protocol 4, see ../README.md): every port is 1 5V, 2 GND, 3 DATA, 4 CMD.
  Up       DATA = D10 (uplink TX out)    CMD = D7 (command RX)
  Branch 1 DATA = D0 (RX in)             Branch 2 DATA = D1 (RX in)
  5V and CMD pass through to both branch ports. The XIAO's 5V pin is fed through D1, a Schottky diode (anode on the
  cable's +5V, cathode on +5V_RADIO), so a radio on USB can't back-feed the cable.
Artwork: the logo and a QR code of the repo URL on the bottom, a smaller logo on the top, from the bitmaps in art/
(art/make_art.py makes them from art/logo.svg and the URL; re-run it when either changes). CARRIER_FAB_ZONE, empty by
default, can keep an area free of silkscreen for a board house's order number or 2D code (see its note).
Layers: top = signals and the diode; bottom = the +5V bus and the CMD bus under the XIAO; GND pour on both layers,
none under the XIAO on the top and none in the RF keep-out.
"""
import argparse
import math
import os
import subprocess
import sys
import zipfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "common"))   # params.py
sys.path.insert(0, os.path.join(HERE, "..", "lib"))            # kicad_lib.py
import params  # noqa: E402
import kicad_lib as K  # noqa: E402

P = params.load(boards=["carrier"], build="pcb")
globals().update(P)

_ap = argparse.ArgumentParser(description="Generate the carrier board.")
_ap.add_argument("--fab", help="fab/overrides/<FAB>.csv on top of fab/board_rules.csv (e.g. jlcpcb, pcbway)")
_ap.add_argument("--override", action="append", default=[], metavar="CSV",
                 help="further rule override file(s), applied in order after --fab")
ARGS = _ap.parse_args() if __name__ == "__main__" else _ap.parse_args([])
FAB = params.load_fab(ARGS.fab, ARGS.override)
FAB_TAG = params.fab_tag(ARGS.fab, ARGS.override)
OUT = os.path.join(HERE, "out_" + FAB_TAG if FAB_TAG else "out")

F, B = pcbnew.F_Cu, pcbnew.B_Cu
FS, BS = pcbnew.F_SilkS, pcbnew.B_SilkS
W, H = CARRIER_SIZE
XC = CARRIER_XIAO_X
VIA_D, VIA_DRILL = VIA
OX, OY = K.CX - W / 2, K.CY - H / 2


def at(x, y):
    """Board frame (mm from the top-left corner) to KiCad coordinates."""
    return OX + x, OY + y


def path(pts):
    return [at(*p) for p in pts]


# ---------------------------------------------------------------------------------------------- geometry
XIAO_YC = XIAO_L / 2                       # XIAO centre: its USB-C end on the top edge
PIN_U = XIAO_W / 2                         # castellated pad centres (pads straddle the XIAO's edge)
PAD_OUT = PIN_U + XIAO_PAD[0] / 2          # outer pad edge from the XIAO centre line
RIGHT = ["5V", "GND", "3V3", "D10", "D9", "D8", "D7"]   # XIAO pads from the USB-C end, top view
LEFT = [f"D{i}" for i in range(7)]


def pin_y(name):
    i = RIGHT.index(name) if name in RIGHT else LEFT.index(name)
    return XIAO_YC - XIAO_PIN_ROW + 2.54 * i           # XIAO_PIN_ROW = 3 x 2.54 from the centre


def pin_x(name):
    return XC + (PIN_U if name in RIGHT else -PIN_U)


# JST PH vertical (B4B-PH-K-S): 2.0 mm pitch, pads 1.75 across the row. Its housing (KiCad footprint's F.Fab
# outline) reaches 2.16 mm in front of the pin row and 2.85 behind it, courtyard 0.5 past that. With pin 1 at the top the library footprint
# has one turn only, which puts the deep side toward the edge on the left (Branch) and inward on the right (Up).
PH_PITCH, PH_PAD_ACROSS, PH_END = 2.0, 1.75, 1.95
PH_DEPTH = {"L": (2.85, 2.16), "R": (2.16, 2.85)}   # side: (toward the edge, toward the middle)
DP_PITCH, DP_PAD, DP_CRTYD = 2.54, 1.7, 1.8    # Dupont 2.54 mm header, 1.0 mm drill; courtyard half-width
X_JST = {s: CARRIER_PORT_EDGE + d[0] for s, d in PH_DEPTH.items()}     # JST pin row from its side edge
# Dupont column from the side edge, the same both sides: clear of the JST courtyard on either side
X_DUP = max(X_JST[s] + PH_DEPTH[s][1] + 0.5 + DP_CRTYD for s in PH_DEPTH)
# +5V bus lane between each side's JST pads and the Dupont pads
X_BUS = {s: (X_JST[s] + PH_PAD_ACROSS / 2 + X_DUP - DP_PAD / 2) / 2 for s in PH_DEPTH}
LABEL_GAP = 0.65                           # pin labels start this far past the Dupont pads (clear of its outline)

# Routing lanes (board frame). Left (Branch side): D0 / D1 verticals on the top, CMD bus vertical on the bottom.
X_D0 = X_DUP + DP_PAD / 2 + 0.95
X_D1 = X_D0 + 1.4
X_CMD_L = X_DUP + DP_PAD / 2 + 0.95
# Right (Up side): the diode column, the GND via, the D10 vertical and the CMD via
X_DIODE = XC + PAD_OUT + 1.5                # courtyard clear of the XIAO pad rows
Y_ANODE = 1.3                              # diode vertical, anode (pad 2) toward the top edge
DIODE_PITCH = 3.3                          # SOD-123 pad centres
Y_CATHODE = Y_ANODE + DIODE_PITCH
GND_VIA = (XC + PAD_OUT + 0.8, pin_y("GND") + 1.2)
X_D10 = X_DIODE + 1.5
X_CMD_VIA = XC + PAD_OUT + 1.4


def port_pins(side, yc):
    """{pin: ((x, y) JST pad, (x, y) Dupont pad)} for the port centred at yc on side 'L' or 'R'; pin 1 at the top."""
    out = {}
    for k in range(4):
        yj = yc + (k - 1.5) * PH_PITCH
        yd = yc + (k - 1.5) * DP_PITCH
        xj, xd = (X_JST["L"], X_DUP) if side == "L" else (W - X_JST["R"], W - X_DUP)
        out[k + 1] = ((xj, yj), (xd, yd))
    return out


Y1, Y2 = CARRIER_PORT_Y
PORTS = {"B1": ("L", Y1), "B2": ("L", Y2), "UP": ("R", Y1)}
PINS = {name: port_pins(*v) for name, v in PORTS.items()}
DATA_NET = {"UP": "DATA_UP", "B1": "DATA_B1", "B2": "DATA_B2"}
PIN_NETS = lambda port: {1: "+5V", 2: "GND", 3: DATA_NET[port], 4: "CMD"}  # noqa: E731
PIN_LABELS = {1: "5V", 2: "G", 3: "D", 4: "C"}      # short, so the board stays narrow; full names on the bottom

# antenna end: tie square, slits, M3 holes, RF keep-out
IPEX_X = XC - XIAO_IPEX[1]                 # the pigtail leaves the IPEX4 straight toward the antenna edge
XIAO_END = XIAO_L
TIE_C = (IPEX_X, XIAO_END + CARRIER_TIE_GAP + MOUNT_SQ / 2)
SLIT_W, SEAT, FLARE = CARRIER_SLIT
PEG_L, PEG_R = IPEX_X - CARRIER_PEG / 2, IPEX_X + CARRIER_PEG / 2
SEAT_TOP, SEAT_BOT = TIE_C[1] - SEAT / 2, TIE_C[1] + SEAT / 2
M3_HOLE, M3_KEEP = CARRIER_M3
M3_XY = [(CARRIER_M3_INSET[0], H - CARRIER_M3_INSET[1]), (W - CARRIER_M3_INSET[0], H - CARRIER_M3_INSET[1])]
Y_TIE_BAND = (Y1 + 1.5 * PH_PITCH + PH_END, Y2 - 1.5 * PH_PITCH - PH_END)


def outline():
    """Board outline with the two strain-relief slits cut in from the antenna edge (clockwise from top-left)."""
    lo, ro = PEG_L - SLIT_W, PEG_R + SLIT_W
    return [(0, 0), (W, 0), (W, H),
            (ro + FLARE, H), (ro, SEAT_BOT), (ro, SEAT_TOP), (PEG_R, SEAT_TOP), (PEG_R, SEAT_BOT), (PEG_R + FLARE, H),
            (PEG_L - FLARE, H), (PEG_L, SEAT_BOT), (PEG_L, SEAT_TOP), (lo, SEAT_TOP), (lo, SEAT_BOT), (lo - FLARE, H),
            (0, H)]


def rf_keepouts():
    """No copper, both layers: under the XIAO's antenna end and beyond, over the tie square, and round the slits."""
    x0, x1 = XC - XIAO_W / 2, XC + XIAO_W / 2
    yk = XIAO_END - CARRIER_RF_KEEPOUT
    s = MOUNT_SQ / 2 + 0.5
    sx0 = PEG_L - SLIT_W - FLARE - EDGE_CLEAR
    sx1 = PEG_R + SLIT_W + FLARE + EDGE_CLEAR
    sy = SEAT_TOP - EDGE_CLEAR
    rects = [(x0, yk, x1, H + 1), (TIE_C[0] - s, TIE_C[1] - s, TIE_C[0] + s, H + 1), (sx0, sy, sx1, H + 1)]
    return [[(a, b), (c, b), (c, d), (a, d)] for a, b, c, d in rects]


# ---------------------------------------------------------------------------------------------- footprints
def xiao_fp(bd, nets):
    """Seeed XIAO (XIAO_L x XIAO_W), castellated pads lengthened for hand soldering, USB-C end up. Same footprint as
    the rev 3 deck's (builds/pcb/make_pcbs.py xiao_fp), placed in the board frame instead of a corner frame."""
    fp = K.custom_fp(bd, "U1", "Seeed XIAO nRF54L15")
    pl, pw = XIAO_PAD
    for i in range(7):
        y = -3 * 2.54 + 2.54 * i
        K.smd_pad(fp, RIGHT[i], PIN_U, y, pl, pw, nets.get(RIGHT[i]), bd)
        K.smd_pad(fp, LEFT[i], -PIN_U, y, pl, pw, nets.get(LEFT[i]), bd)
    hl, hw = XIAO_L / 2, XIAO_W / 2
    K.fp_rect(fp, FS, (-hw - 0.1, -hl - 0.1), (hw + 0.1, hl + 0.1))
    pr = PAD_OUT + 0.25
    py = 3 * 2.54 + pw / 2 + 0.25
    cy = [(-hw - 0.25, -hl - 0.25), (hw + 0.25, -hl - 0.25), (hw + 0.25, -py), (pr, -py), (pr, py), (hw + 0.25, py),
          (hw + 0.25, hl + 0.25), (-hw - 0.25, hl + 0.25), (-hw - 0.25, py), (-pr, py), (-pr, -py), (-hw - 0.25, -py)]
    for a, b in zip(cy, cy[1:] + cy[:1]):
        K.fp_line(fp, pcbnew.F_CrtYd, a, b, 0.05)
    ix, iy = XIAO_IPEX
    K.fp_circle(fp, FS, (-iy, ix), 1.3)                                       # IPEX4, toward the antenna end
    bd.add_fp(fp, "U1", "XIAO", at(XC, XIAO_YC), 0)
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    return fp


def column_fp(bd, ref, lib, name, value, pads_xy, nets):
    """A 4-pin library connector (JST PH or Dupont header) with its row vertical, pin 1 at the top. Tries the four
    turns and keeps the one that lands every pad on pads_xy (one does)."""
    fp = bd.lib_fp(lib, name, ref, value, at(*pads_xy[1]), 0, {str(k): v for k, v in nets.items()})
    fp.Reference().SetVisible(False)
    for turn in (90, 270, 0, 180):
        fp.SetOrientation(pcbnew.EDA_ANGLE(turn, pcbnew.DEGREES_T))
        p1 = bd.pad_xy(ref, "1")
        q = fp.GetPosition()
        tx, ty = at(*pads_xy[1])
        fp.SetPosition(pcbnew.VECTOR2I(q.x + K.mm(tx - p1[0]), q.y + K.mm(ty - p1[1])))
        ok = all(math.dist(bd.pad_xy(ref, str(k)), at(*pads_xy[k])) < 0.01 for k in range(1, 5))
        if not ok:
            continue
        if lib.startswith("Connector_JST"):   # housing body (F.Fab outline) inside the board
            xs = []
            for g in fp.GraphicalItems():
                if g.GetLayer() == pcbnew.F_Fab and not hasattr(g, "GetText"):
                    gb = g.GetBoundingBox()
                    xs += [pcbnew.ToMM(gb.GetLeft()) - OX, pcbnew.ToMM(gb.GetRight()) - OX]
            x0, x1 = min(xs), max(xs)
            assert x0 >= CARRIER_PORT_EDGE - 0.1 and x1 <= W - CARRIER_PORT_EDGE + 0.1, \
                f"{ref} housing {x0:.2f}..{x1:.2f} outside the board"
        return fp
    raise AssertionError(f"{ref}: no orientation puts the pads on the column")


def m3_fp(bd, ref, pos):
    """Non-plated M3 mounting hole, washer keep-out (no copper either layer) marked on both sides."""
    fp = K.custom_fp(bd, ref, "M3")
    K.th_pad(fp, "", 0, 0, M3_HOLE, M3_HOLE, None, None, plated=False)
    K.fp_circle(fp, FS, (0, 0), M3_KEEP / 2, 0.15)
    K.fp_circle(fp, BS, (0, 0), M3_KEEP / 2, 0.15)
    K.fp_circle(fp, pcbnew.F_CrtYd, (0, 0), M3_KEEP / 2, 0.05)
    bd.add_fp(fp, ref, "M3", at(*pos), 0)
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    circ = [at(pos[0] + M3_KEEP / 2 * math.cos(2 * math.pi * i / 48), pos[1] + M3_KEEP / 2 * math.sin(2 * math.pi * i / 48))
            for i in range(48)]
    bd.keepout(both_layers(), circ, tracks=True, vias=True, pads=False, pours=True)
    return fp


def both_layers():
    ls = pcbnew.LSET()
    ls.AddLayer(F)
    ls.AddLayer(B)
    return ls


# ---------------------------------------------------------------------------------------------- board
def build():
    bd = K.Board()
    bd.rules(CLEARANCE, TRACK, VIA_D, VIA_DRILL, edge=EDGE_CLEAR)
    bd.fab_rules(FAB, EDGE_CLEAR)
    bd.poly(pcbnew.Edge_Cuts, path(outline()), 0.05)

    # XIAO: D10 Up DATA out, D7 CMD in, D0 / D1 branch DATA in, 5V from the diode's cathode
    xiao_fp(bd, {"5V": "+5V_RADIO", "GND": "GND", "D10": "DATA_UP", "D7": "CMD", "D0": "DATA_B1", "D1": "DATA_B2"})

    # ports: JST PH (J1-J3) and Dupont header (J4-J6) on the same nets
    refs = {"UP": ("J1", "J4"), "B1": ("J2", "J5"), "B2": ("J3", "J6")}
    for port, (rj, rd) in refs.items():
        pins = PINS[port]
        jst = column_fp(bd, rj, "Connector_JST", "JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical", "B4B-PH-K-S",
                        {k: v[0] for k, v in pins.items()}, PIN_NETS(port))
        if PORTS[port][0] == "L":   # GND pin boxed in by pins 1 / 3, the +5V lane and the edge: one spoke only fits
            for p in jst.Pads():
                if p.GetNumber() == "2":
                    p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        column_fp(bd, rd, "Connector_PinHeader_2.54mm", "PinHeader_1x04_P2.54mm_Vertical", "1x04 2.54 mm",
                  {k: v[1] for k, v in pins.items()}, PIN_NETS(port))

    # D1: Schottky, vertical beside the XIAO's 5V pad. Pad 1 = cathode (+5V_RADIO), pad 2 = anode (+5V, the cable)
    d1 = bd.lib_fp("Diode_SMD", "D_SOD-123", "D1", "B5819W", at(X_DIODE, (Y_ANODE + Y_CATHODE) / 2), 90,
                   {"1": "+5V_RADIO", "2": "+5V"})
    d1.Reference().SetVisible(False)
    assert math.dist(bd.pad_xy("D1", "2"), at(X_DIODE, Y_ANODE)) < 0.01, "D1 anode not at the top"

    for k, pos in enumerate(M3_XY):
        m3_fp(bd, f"H{k + 1}", pos)

    route(bd)
    pours(bd)
    silk(bd)
    return bd


def route(bd):
    t5, tr, ts = TRACK_5V, TRACK_5V_RADIO, TRACK
    # ---- top: data
    y = pin_y
    bd.track(path([(pin_x("D0"), y("D0")), (X_D0, y("D0")), (X_D0, PINS["B1"][3][1][1]), PINS["B1"][3][1]]),
             "DATA_B1", ts, F)
    bd.track(path([(pin_x("D1"), y("D1")), (X_D1, y("D1")), (X_D1, PINS["B2"][3][1][1]), PINS["B2"][3][1]]),
             "DATA_B2", ts, F)
    bd.track(path([(pin_x("D10"), y("D10")), (X_D10, y("D10")), (X_D10, PINS["UP"][3][1][1]), PINS["UP"][3][1]]),
             "DATA_UP", ts, F)
    # ---- top: CMD from D7 straight out, via at pin height, up the right side into Up pin 4 from below
    cmd_up = PINS["UP"][4][1]
    bd.track(path([(pin_x("D7"), y("D7")), (cmd_up[0], y("D7")), cmd_up]), "CMD", ts, F)
    bd.via(at(X_CMD_VIA, y("D7")), "CMD", VIA_D, VIA_DRILL)
    # ---- bottom: CMD under the XIAO (below the 5V run) to the branch side, then pin 4 of both branch ports
    b1c, b2c = PINS["B1"][4][1], PINS["B2"][4][1]
    bd.track(path([(X_CMD_VIA, y("D7")), (X_CMD_L, y("D7"))]), "CMD", ts, B)
    bd.track(path([b1c, (X_CMD_L, b1c[1]), (X_CMD_L, b2c[1]), b2c]), "CMD", ts, B)
    # ---- JST <-> Dupont stubs: DATA and CMD on the top, GND on the top (both pads also sit in the pours)
    for port in PINS:
        for k in (2, 3, 4):
            j, d = PINS[port][k]
            bd.track(path([j, d]), PIN_NETS(port)[k], ts, F)
    # ---- +5V: diode anode -> Up pin 1 on the top; bus on the bottom from Up pin 1 under the XIAO's USB half to
    # Branch 1 pin 1, down the lane between the branch JST and Dupont columns to Branch 2 pin 1
    up1j, up1d = PINS["UP"][1]
    bd.track(path([(X_DIODE, Y_ANODE), (up1d[0] - 1.0, Y_ANODE), up1d]), "+5V", t5, F)
    xb_r = W - X_BUS["R"]
    bd.track(path([up1j, (xb_r, up1j[1]), (xb_r, up1d[1]), up1d]), "+5V", t5, B)
    b11j, b11d = PINS["B1"][1]
    b21j, b21d = PINS["B2"][1]
    bd.track(path([up1d, b11d]), "+5V", t5, B)
    xb = X_BUS["L"]
    bd.track(path([b11d, (xb, b11d[1]), (xb, b21j[1]), b21j]), "+5V", t5, B)
    bd.track(path([b11j, (xb, b11j[1])]), "+5V", t5, B)
    bd.track(path([b21d, (xb, b21d[1])]), "+5V", t5, B)
    # ---- +5V_RADIO: XIAO 5V pad -> diode cathode
    bd.track(path([(pin_x("5V"), y("5V")), (X_DIODE - 0.9, y("5V")), (X_DIODE, y("5V") + 0.9), (X_DIODE, Y_CATHODE)]),
             "+5V_RADIO", tr, F)
    # ---- GND: XIAO GND pad -> via to the bottom pour
    bd.track(path([(pin_x("GND"), y("GND")), (XC + PAD_OUT, y("GND")), GND_VIA]), "GND", ts, F)
    bd.via(at(*GND_VIA), "GND", VIA_D, VIA_DRILL)


def pours(bd):
    edge = [at(0, 0), at(W, 0), at(W, H), at(0, H)]
    bd.zone(B, edge, "GND", clearance=CLEARANCE, name="GND bottom")
    bd.zone(F, edge, "GND", clearance=CLEARANCE, name="GND top")
    # top: no copper under the XIAO's body (its underside pads), tracks and vias stay out too
    hw = XIAO_W / 2
    ls = pcbnew.LSET()
    ls.AddLayer(F)
    bd.keepout(ls, path([(XC - hw, 0), (XC + hw, 0), (XC + hw, XIAO_L), (XC - hw, XIAO_L)]),
               tracks=False, vias=True, pads=False, pours=True)
    for k in rf_keepouts():
        bd.keepout(both_layers(), path(k), tracks=True, vias=True, pads=False, pours=True)


def silk(bd):
    def txt(s, x, y, size=1.0, just="L", layer=FS, mirror=False, angle=0.0):
        t = bd.text(layer, s, at(x, y), size, angle=angle, mirror=mirror)
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT if just == "L" else
                          pcbnew.GR_TEXT_H_ALIGN_RIGHT if just == "R" else pcbnew.GR_TEXT_H_ALIGN_CENTER)
        return t

    # per-pin labels beside each Dupont column, pin 1 = 5V at the top
    for port, (side, _) in PORTS.items():
        for k in range(1, 5):
            xd, yd = PINS[port][k][1]
            if side == "L":
                txt(PIN_LABELS[k], xd + DP_PAD / 2 + LABEL_GAP, yd)
            else:
                txt(PIN_LABELS[k], xd - DP_PAD / 2 - LABEL_GAP, yd, just="R")
    # port names and directions: arrows point at the edge the cable leaves from
    b1 = Y_TIE_BAND[0]
    l1, l2 = b1 + 1.1, b1 + 2.9
    txt("BRANCH 1", 0.8, l1)
    txt("<- RADIOS", 0.8, l2)
    txt("BRANCH 2", 0.8, Y2 + 1.5 * DP_PITCH + DP_PAD / 2 + 1.2)
    txt("UP", W - 0.8, l1, just="R")
    txt("TO GATEWAY ->", W - 0.8, l2, just="R")
    # tie square: silkscreen outline, mask only (no copper: the RF keep-out covers it)
    s = MOUNT_SQ / 2
    tl, br = (TIE_C[0] - s, TIE_C[1] - s), (TIE_C[0] + s, TIE_C[1] + s)
    bd.rect(FS, at(*tl), at(*br), 0.15)
    txt("ANT TIE", TIE_C[0], TIE_C[1] - s + 1.3, just="C")
    # bottom (read from below, so mirrored): logo, repo QR code and a few lines, clear of the fab zone
    logo_h, lx, ly = CARRIER_LOGO
    px, rows = read_bitmap(os.path.join(ART, "logo.txt"))
    bitmap_silk(bd, rows, lx, ly, px, BS, mirror=True)
    mod, qx, qy = CARRIER_QR
    _, qr = read_bitmap(os.path.join(ART, "repo_qr.txt"))
    q = CARRIER_QR_QUIET
    n = len(qr) + 2 * q
    light = [[not (q <= j < n - q and q <= i < n - q and qr[j - q][i - q]) for i in range(n)] for j in range(n)]
    bitmap_silk(bd, light, qx, qy, mod, BS, mirror=True)   # silkscreen = light modules + quiet zone
    tx = W / 2
    ty = qy + n * mod + 1.4
    for k, line in enumerate(("BLE TRACKER CARRIER", "UP + 2 BRANCH PORTS", "D1: NO USB BACK-FEED",
                              "1 5V 2 GND 3 DATA 4 CMD")):
        txt(line, tx, ty + 1.8 * k, layer=BS, mirror=True, just="C")
    # top logo, read from above
    _, tlx, tly = CARRIER_LOGO_TOP
    px, rows = read_bitmap(os.path.join(ART, "logo_top.txt"))
    bitmap_silk(bd, rows, tlx, tly, px, FS, mirror=False)
    # optional fab zone (top): marked on the drawing layer only (not fabricated)
    if CARRIER_FAB_ZONE:
        zw, zh, zx, zy = CARRIER_FAB_ZONE
        bd.rect(pcbnew.Dwgs_User, at(zx, zy), at(zx + zw, zy + zh), 0.1)
        bd.text(pcbnew.Dwgs_User, "FAB MARK", at(zx + zw / 2, zy + zh / 2), 1.0)


ART = os.path.join(HERE, "art")


def read_bitmap(path):
    """(pixel size in mm or None, rows of bools) from an art/*.txt bitmap written by art/make_art.py."""
    px, rows = None, []
    for line in open(path):
        line = line.strip()
        if line.startswith("# pixel_mm"):
            px = float(line.split()[2])
        elif line and not line.startswith("#"):
            rows.append([c == "1" for c in line])
    return px, rows


def bitmap_silk(bd, rows, x0, y0, px, layer, mirror):
    """Draw the set pixels of `rows` as filled rectangles (horizontal runs, merged down the rows) with the bitmap's
    top-left at (x0, y0) in the board frame. mirror=True flips it left-right, for the bottom side read from below."""
    ncol = len(rows[0])
    open_runs = {}        # (i0, i1) -> top row
    rects = []
    for j, r in enumerate(rows + [[False] * ncol]):
        runs, i = set(), 0
        while i < ncol:
            if r[i]:
                k = i
                while k < ncol and r[k]:
                    k += 1
                runs.add((i, k))
                i = k
            else:
                i += 1
        for run in list(open_runs):
            if run not in runs:
                rects.append((run, open_runs.pop(run), j))
        for run in runs:
            open_runs.setdefault(run, j)
    for (i0, i1), j0, j1 in rects:
        if mirror:
            i0, i1 = ncol - i1, ncol - i0
        sh = bd.shape(layer, pcbnew.SHAPE_T_RECT, 0.0, fill=True)
        sh.SetStart(K.V(*at(x0 + i0 * px, y0 + j0 * px)))
        sh.SetEnd(K.V(*at(x0 + i1 * px, y0 + j1 * px)))
    return len(rects)


def fab_zone_check(bd):
    """Top silkscreen items that reach into CARRIER_FAB_ZONE, and the zone itself leaving the XIAO outline or touching
    the IPEX4 marker. Nothing to check when CARRIER_FAB_ZONE is empty (the default)."""
    if not CARRIER_FAB_ZONE:
        return []
    zw, zh, zx, zy = CARRIER_FAB_ZONE
    bad = []
    hw = XIAO_W / 2
    if zx < XC - hw + 0.3 or zx + zw > XC + hw - 0.3 or zy < 0.3 or zy + zh > XIAO_L - 0.3:
        bad.append("zone not inside the XIAO outline")
    ix, iy = IPEX_X, XIAO_YC + XIAO_IPEX[0]
    if zx - 1.5 < ix < zx + zw + 1.5 and zy - 1.5 < iy < zy + zh + 1.5:
        bad.append("zone touches the IPEX4 marker")
    items = list(bd.b.GetDrawings())
    for fp in bd.b.GetFootprints():
        items += list(fp.GraphicalItems()) + [fp.Reference(), fp.Value()]
    for it in items:
        if it.GetLayer() != FS or (hasattr(it, "IsVisible") and not it.IsVisible()):
            continue
        bb = it.GetBoundingBox()
        x0, y0 = pcbnew.ToMM(bb.GetLeft()) - OX, pcbnew.ToMM(bb.GetTop()) - OY
        x1, y1 = pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY
        if x1 > zx and x0 < zx + zw and y1 > zy and y0 < zy + zh:
            bad.append(f"{it.GetClass()} at ({x0:.1f}, {y0:.1f})..({x1:.1f}, {y1:.1f})")
    return bad


# ---------------------------------------------------------------------------------------------- outputs
DRU = """(version 1)
(rule "+5V clearance"
  (constraint clearance (min {c}mm))
  (condition "(A.NetName == '+5V' || A.NetName == '+5V_RADIO') && A.NetName != B.NetName"))
(rule "fab: via drill"
  (constraint hole_size (min {via_drill}mm))
  (condition "A.Type == 'Via'"))
(rule "fab: annular ring"
  (constraint annular_width (min {annular}mm)))
(rule "fab: hole to hole, different nets"
  (constraint hole_to_hole (min {h2h}mm))
  (condition "A.NetName != B.NetName"))
"""


def finish(bd, name):
    os.makedirs(OUT, exist_ok=True)
    pcb = os.path.join(OUT, name + ".kicad_pcb")
    nl, nt = bd.fab_silk(FAB)
    if nl or nt:
        print(f"  silkscreen raised to the fab rules: {nl} lines widened, {nt} texts enlarged")
    bd.save(pcb)
    with open(pcb[:-len(".kicad_pcb")] + ".kicad_dru", "w") as f:
        f.write(DRU.format(c=CLEARANCE_5V, via_drill=FAB["FAB_VIA_DRILL_MIN"], annular=FAB["FAB_ANNULAR_MIN"],
                           h2h=FAB["FAB_HOLE_TO_HOLE_MIN"]))
    b = pcbnew.LoadBoard(pcb)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(pcb)
    rpt = os.path.join(OUT, name + "_drc.rpt")
    pcbnew.WriteDRCReport(b, rpt, pcbnew.EDA_UNITS_MILLIMETRES, True)
    gdir = os.path.join(OUT, name + "_gerbers")
    os.makedirs(gdir, exist_ok=True)
    pc = pcbnew.PLOT_CONTROLLER(b)
    po = pc.GetPlotOptions()
    po.SetOutputDirectory(gdir)
    po.SetUseGerberProtelExtensions(True)
    po.SetUseAuxOrigin(False)
    po.SetSubtractMaskFromSilk(True)
    po.SetPlotFrameRef(False)
    for lay, suf in ((F, "F_Cu"), (B, "B_Cu"), (pcbnew.F_Mask, "F_Mask"), (pcbnew.B_Mask, "B_Mask"),
                     (FS, "F_Silkscreen"), (BS, "B_Silkscreen"), (pcbnew.Edge_Cuts, "Edge_Cuts")):
        pc.SetLayer(lay)
        pc.OpenPlotfile(suf, pcbnew.PLOT_FORMAT_GERBER, suf)
        pc.PlotLayer()
    pc.ClosePlot()
    dw = pcbnew.EXCELLON_WRITER(b)
    dw.SetOptions(False, False, b.GetDesignSettings().GetAuxOrigin(), False)
    dw.SetFormat(True)
    dw.CreateDrillandMapFilesSet(gdir, True, False)
    with zipfile.ZipFile(os.path.join(OUT, name + "_gerbers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gdir)):
            z.write(os.path.join(gdir, f), f)
    for f in os.listdir(gdir):
        os.remove(os.path.join(gdir, f))
    os.rmdir(gdir)
    for side, layers in (("top", "F.Cu,F.Mask,F.Silkscreen,Edge.Cuts"), ("bottom", "B.Cu,B.Mask,B.Silkscreen,Edge.Cuts")):
        cmd = ["kicad-cli", "pcb", "export", "svg", "--layers", layers, "--page-size-mode", "2",
               "--exclude-drawing-sheet", "-o", os.path.join(OUT, f"{name}_{side}.svg"), pcb]
        if side == "bottom":
            cmd.insert(4, "--mirror")
        subprocess.run(cmd, check=False, capture_output=True)
    with open(rpt) as f:
        return f.read()


def summary(txt):
    import re
    out = [f"{txt.count('Severity: error')} errors"]
    for key in ("Found {} DRC violations", "Found {} unconnected pads", "Found {} Footprint errors"):
        m = re.search(key.replace("{}", r"(\d+)"), txt)
        out.append(key.format(m.group(1) if m else "?"))
    return "; ".join(out)


def checks():
    """Layout checks KiCad's DRC can't see (silkscreen-only items, the tie band, the slits against the holes)."""
    bad = []
    if not Y_TIE_BAND[1] - Y_TIE_BAND[0] >= 3.0:
        bad.append(f"zip-tie band {Y_TIE_BAND[0]:.2f}..{Y_TIE_BAND[1]:.2f} under 3 mm")
    if SEAT_TOP < XIAO_END + 0.5:
        bad.append("slits reach the XIAO")
    for (mx, my) in M3_XY:
        gap = min(abs(mx - (PEG_L - SLIT_W - FLARE)), abs(mx - (PEG_R + SLIT_W + FLARE))) - M3_KEEP / 2
        if gap < 0.5:
            bad.append(f"M3 washer keep-out at x {mx:.1f} is {gap:.2f} mm from a slit")
    if XC - PAD_OUT < X_D1 + TRACK / 2 + CLEARANCE:
        bad.append("D1 lane runs into the XIAO's left pads")
    if TIE_C[0] - MOUNT_SQ / 2 < PEG_L or TIE_C[0] + MOUNT_SQ / 2 > PEG_R:
        bad.append("tie square wider than the peg")
    return bad


if __name__ == "__main__":
    bad = checks()
    if bad:
        sys.exit("layout checks failed:\n  " + "\n  ".join(bad))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "fab_rules_used.csv"), "w") as f:
        f.write("name,value\n" + "".join(f"{k},{params.fmt(v)}\n" for k, v in FAB.items()))
    print(f"fab rules: {FAB_TAG or 'master'}; board {W:g} x {H:g} mm, zip-tie band "
          f"{Y_TIE_BAND[0]:.2f}..{Y_TIE_BAND[1]:.2f} mm, tie square centre ({TIE_C[0]:.2f}, {TIE_C[1]:.2f})")
    bd = build()
    bad = fab_zone_check(bd)
    if bad:
        sys.exit("silkscreen in the fab zone (CARRIER_FAB_ZONE):\n  " + "\n  ".join(bad))
    txt = finish(bd, "carrier")
    print("carrier", summary(txt))
