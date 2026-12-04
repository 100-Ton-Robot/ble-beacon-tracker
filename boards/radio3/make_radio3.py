"""Generate the three-radio board (three XIAO nRF54L15 in a row, one Up port) with KiCad 7's pcbnew API.

    python3 make_radio3.py                  # writes out/radio3.kicad_pcb, fills zones, runs DRC, exports a Gerber +
                                            # drill zip and top / bottom SVG renders into out/
    python3 make_radio3.py --fab jlcpcb     # the same board held to a fab's rules, into out_jlcpcb/

Sizes come from parameters.csv here, ../../common/parameters.csv (XIAO, tie mount) and ../../builds/pcb/parameters.csv
(track, via and clearance rules, shared with the mast boards); fab rules from ../../fab/. The artwork (logos, repo QR
code) is the carrier's: ../carrier/art/*.txt, at the carrier's sizes. Needs KiCad 7 or later (pcbnew, kicad-cli).

Board frame: mm from the top-left corner, top view, x right, y down. Every XIAO's USB-C end on the top edge, antenna
edge at the bottom. Left to right: radio 2 (U2), radio 1 = head (U1), radio 3 (U3); the Up port on the left.

Wiring (relay protocol 4, fixed star in board traces, see README.md): the Up port is 1 5V, 2 GND, 3 DATA, 4 CMD.
  Up DATA  = head D10 (uplink TX out)
  radio 2 D10 -> head D0 (Branch 1)       radio 3 D10 -> head D1 (Branch 2)
  Up CMD   -> every radio's D7 (command RX)
  Up 5V    -> D1 (Schottky, anode) -> +5V_RADIO -> every radio's 5V pad, so a radio on USB can't back-feed the cable.
Layers: every part on the top. Top: pad stubs to the via columns beside each XIAO, radio 2's D10 link, the port and
the diode. Bottom: four buses across the row (+5V_RADIO, DATA_3, DATA_UP, CMD). GND pour on both layers, none under
any XIAO on the top and none in the RF keep-outs; GND vias in every gap stitch the two.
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

P = params.load(boards=["radio3"], build="pcb")
globals().update(P)
CP = params.load(boards=["carrier"])        # the artwork is the carrier's: its sizes and the QR quiet zone

_ap = argparse.ArgumentParser(description="Generate the three-radio board.")
_ap.add_argument("--fab", help="fab/overrides/<FAB>.csv on top of fab/board_rules.csv (e.g. jlcpcb, pcbway)")
_ap.add_argument("--override", action="append", default=[], metavar="CSV",
                 help="further rule override file(s), applied in order after --fab")
ARGS = _ap.parse_args() if __name__ == "__main__" else _ap.parse_args([])
FAB = params.load_fab(ARGS.fab, ARGS.override)
FAB_TAG = params.fab_tag(ARGS.fab, ARGS.override)
OUT = os.path.join(HERE, "out_" + FAB_TAG if FAB_TAG else "out")
ART = os.path.join(HERE, "..", "carrier", "art")

F, B = pcbnew.F_Cu, pcbnew.B_Cu
FS, BS = pcbnew.F_SilkS, pcbnew.B_SilkS
W, H = RADIO3_SIZE
VIA_D, VIA_DRILL = VIA
OX, OY = K.CX - W / 2, K.CY - H / 2


def at(x, y):
    """Board frame (mm from the top-left corner) to KiCad coordinates."""
    return OX + x, OY + y


def path(pts):
    return [at(*p) for p in pts]


# ---------------------------------------------------------------------------------------------- geometry
XC2, XC1, XC3 = RADIO3_XIAO_X              # radio 2 (left), head, radio 3 (right)
RADIOS = {"U1": XC1, "U2": XC2, "U3": XC3}
XIAO_YC = XIAO_L / 2                       # XIAO centres: USB-C ends on the top edge
PIN_U = XIAO_W / 2                         # castellated pad centres (pads straddle the XIAO's edge)
PAD_OUT = PIN_U + XIAO_PAD[0] / 2          # outer pad edge from the XIAO centre line
RIGHT = ["5V", "GND", "3V3", "D10", "D9", "D8", "D7"]   # XIAO pads from the USB-C end, top view
LEFT = [f"D{i}" for i in range(7)]


def pin_y(name):
    i = RIGHT.index(name) if name in RIGHT else LEFT.index(name)
    return XIAO_YC - XIAO_PIN_ROW + 2.54 * i           # XIAO_PIN_ROW = 3 x 2.54 from the centre


def pin_x(xc, name):
    return xc + (PIN_U if name in RIGHT else -PIN_U)


# Up port: JST PH vertical (B4B-PH-K-S) at the left edge, deep side toward it, and a 2.54 mm Dupont header beside it,
# as on the carrier's Branch side (same footprint turn, same spacing)
PH_PITCH, PH_PAD_ACROSS, PH_END = 2.0, 1.75, 1.95
PH_DEEP, PH_SHALLOW = 2.85, 2.16            # housing behind / in front of the pin row
DP_PITCH, DP_PAD, DP_CRTYD = 2.54, 1.7, 1.8
X_JST = RADIO3_PORT_EDGE + PH_DEEP
X_DUP = X_JST + PH_SHALLOW + 0.5 + DP_CRTYD
X_BUS = (X_JST + PH_PAD_ACROSS / 2 + X_DUP - DP_PAD / 2) / 2   # +5V lane (bottom) between the two columns
LABEL_GAP = 0.65
YP = RADIO3_PORT_Y
PORT = {k: ((X_JST, YP + (k - 2.5) * PH_PITCH), (X_DUP, YP + (k - 2.5) * DP_PITCH)) for k in range(1, 5)}
PORT_NETS = {1: "+5V", 2: "GND", 3: "DATA_UP", 4: "CMD"}
PIN_LABELS = {1: "5V", 2: "G", 3: "D", 4: "C"}
PORT_TOP = PORT[1][0][1] - PH_END           # JST housing ends
PORT_BOT = PORT[4][0][1] + PH_END

# via columns: XA beside each XIAO's right pad row (5V, GND, D10, D7 and a GND stitch); in the head gap (radio 2 to
# head) also radio 2's D10 lane (X_MID, top) and the head's D1 via (XL1)
XA = {u: xc + PAD_OUT + 0.95 for u, xc in RADIOS.items()}       # 5V_RADIO via 0.55 clear of its own pad row
X_MID = XA["U2"] + VIA_D / 2 + CLEARANCE_5V + TRACK / 2 + 0.05
XL1 = X_MID + TRACK / 2 + CLEARANCE + VIA_D / 2 + 0.05
Y_5V, Y_GND, Y_D10, Y_D7 = pin_y("5V"), pin_y("GND"), pin_y("D10"), pin_y("D7")
Y_D3 = pin_y("3V3")                         # DATA_3 bus (bottom), between the 5V and DATA_UP buses
Y_STITCH = (Y_D10 + Y_D7) / 2               # second GND via in each column
# left margin: diode, the +5V run down to the port, DATA_UP (bottom) and CMD (top) lanes beside the port
XD, YD = RADIO3_DIODE
DIODE_PITCH = 3.3
Y_CATHODE, Y_ANODE = YD - DIODE_PITCH / 2, YD + DIODE_PITCH / 2
CATH_VIA = (XD - 1.5, 1.3)
X_UP_LANE = 10.0                            # DATA_UP, bottom, down to port pin 3
X_CMD_LANE = 11.0                           # CMD, top, from port pin 4 up to its via at D7 height

# antenna end: per radio a tie square and two slits; M3 holes in the four corners
IPEX = {u: xc - XIAO_IPEX[1] for u, xc in RADIOS.items()}
XIAO_END = XIAO_L
TIE_Y = XIAO_END + RADIO3_TIE_GAP + MOUNT_SQ / 2
SLIT_W, SEAT, FLARE = RADIO3_SLIT
SEAT_TOP, SEAT_BOT = TIE_Y - SEAT / 2, TIE_Y + SEAT / 2
M3_HOLE, M3_KEEP = RADIO3_M3
MI_X, MI_Y = RADIO3_M3_INSET
M3_XY = [(MI_X, MI_Y), (W - MI_X, MI_Y), (MI_X, H - MI_Y), (W - MI_X, H - MI_Y)]
# zip tie across the row: below the upper M3 keep-outs, above the Up port's courtyards (JST 0.5 past its housing)
Y_TIE_BAND = (MI_Y + M3_KEEP / 2 + 0.1, min(PORT_TOP - 0.5, PORT[1][1][1] - DP_CRTYD) - 0.1)


def slit_x(u):
    """(left slit outer, left peg edge, right peg edge, right slit outer) at the seat, for radio u."""
    c = IPEX[u]
    return c - RADIO3_PEG / 2 - SLIT_W, c - RADIO3_PEG / 2, c + RADIO3_PEG / 2, c + RADIO3_PEG / 2 + SLIT_W


def outline():
    """Board outline with each radio's two strain-relief slits cut in from the antenna edge (clockwise)."""
    pts = [(0, 0), (W, 0), (W, H)]
    for u in ("U3", "U1", "U2"):                 # right to left along the bottom edge
        lo, pl, pr, ro = slit_x(u)
        pts += [(ro + FLARE, H), (ro, SEAT_BOT), (ro, SEAT_TOP), (pr, SEAT_TOP), (pr, SEAT_BOT), (pr + FLARE, H),
                (pl - FLARE, H), (pl, SEAT_BOT), (pl, SEAT_TOP), (lo, SEAT_TOP), (lo, SEAT_BOT), (lo - FLARE, H)]
    return pts + [(0, H)]


def rf_keepouts():
    """No copper, both layers: under each XIAO's antenna end and beyond, over its tie square, and round its slits."""
    out = []
    s = MOUNT_SQ / 2 + 0.5
    for u, xc in RADIOS.items():
        x0, x1 = xc - XIAO_W / 2, xc + XIAO_W / 2
        lo, _, _, ro = slit_x(u)
        rects = [(x0, XIAO_END - RADIO3_RF_KEEPOUT, x1, H + 1), (IPEX[u] - s, TIE_Y - s, IPEX[u] + s, H + 1),
                 (lo - FLARE - EDGE_CLEAR, SEAT_TOP - EDGE_CLEAR, ro + FLARE + EDGE_CLEAR, H + 1)]
        out += [[(a, b), (c, b), (c, d), (a, d)] for a, b, c, d in rects]
    return out


# ---------------------------------------------------------------------------------------------- footprints
def xiao_fp(bd, ref, xc, nets):
    """Seeed XIAO (XIAO_L x XIAO_W), castellated pads lengthened for hand soldering, USB-C end up. The carrier's
    footprint (boards/carrier/make_carrier.py xiao_fp)."""
    fp = K.custom_fp(bd, ref, "Seeed XIAO nRF54L15")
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
    bd.add_fp(fp, ref, "XIAO", at(xc, XIAO_YC), 0)
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    return fp


def column_fp(bd, ref, lib, name, value, pads_xy, nets):
    """A 4-pin library connector with its row vertical, pin 1 at the top: tries the four turns and keeps the one
    that lands every pad on pads_xy."""
    fp = bd.lib_fp(lib, name, ref, value, at(*pads_xy[1]), 0, {str(k): v for k, v in nets.items()})
    fp.Reference().SetVisible(False)
    for turn in (90, 270, 0, 180):
        fp.SetOrientation(pcbnew.EDA_ANGLE(turn, pcbnew.DEGREES_T))
        p1 = bd.pad_xy(ref, "1")
        q = fp.GetPosition()
        tx, ty = at(*pads_xy[1])
        fp.SetPosition(pcbnew.VECTOR2I(q.x + K.mm(tx - p1[0]), q.y + K.mm(ty - p1[1])))
        if not all(math.dist(bd.pad_xy(ref, str(k)), at(*pads_xy[k])) < 0.01 for k in range(1, 5)):
            continue
        if lib.startswith("Connector_JST"):   # housing body (F.Fab outline) inside the board, deep side to the edge
            xs = []
            for g in fp.GraphicalItems():
                if g.GetLayer() == pcbnew.F_Fab and not hasattr(g, "GetText"):
                    gb = g.GetBoundingBox()
                    xs += [pcbnew.ToMM(gb.GetLeft()) - OX, pcbnew.ToMM(gb.GetRight()) - OX]
            assert min(xs) >= RADIO3_PORT_EDGE - 0.1, f"{ref} housing starts at x {min(xs):.2f}, outside the board"
        return fp
    raise AssertionError(f"{ref}: no orientation puts the pads on the column inside the board")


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
XIAO_NETS = {
    "U1": {"5V": "+5V_RADIO", "GND": "GND", "D10": "DATA_UP", "D7": "CMD", "D0": "DATA_2", "D1": "DATA_3"},
    "U2": {"5V": "+5V_RADIO", "GND": "GND", "D10": "DATA_2", "D7": "CMD"},
    "U3": {"5V": "+5V_RADIO", "GND": "GND", "D10": "DATA_3", "D7": "CMD"},
}


def build():
    bd = K.Board()
    bd.rules(CLEARANCE, TRACK, VIA_D, VIA_DRILL, edge=EDGE_CLEAR)
    bd.fab_rules(FAB, EDGE_CLEAR)
    bd.poly(pcbnew.Edge_Cuts, path(outline()), 0.05)

    for u, xc in RADIOS.items():
        xiao_fp(bd, u, xc, XIAO_NETS[u])

    column_fp(bd, "J1", "Connector_JST", "JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical", "B4B-PH-K-S",
              {k: v[0] for k, v in PORT.items()}, PORT_NETS)
    column_fp(bd, "J2", "Connector_PinHeader_2.54mm", "PinHeader_1x04_P2.54mm_Vertical", "1x04 2.54 mm",
              {k: v[1] for k, v in PORT.items()}, PORT_NETS)

    # D1: Schottky, vertical, cathode (pad 1, +5V_RADIO) up, anode (pad 2, the cable's +5V) toward the port
    d1 = bd.lib_fp("Diode_SMD", "D_SOD-123", "D1", "B5819W", at(XD, YD), 270, {"1": "+5V_RADIO", "2": "+5V"})
    d1.Reference().SetVisible(False)
    if math.dist(bd.pad_xy("D1", "2"), at(XD, Y_ANODE)) > 0.01:
        d1.SetOrientation(pcbnew.EDA_ANGLE(90, pcbnew.DEGREES_T))
    assert math.dist(bd.pad_xy("D1", "2"), at(XD, Y_ANODE)) < 0.01, "D1 anode not toward the port"

    for k, pos in enumerate(M3_XY):
        m3_fp(bd, f"H{k + 1}", pos)

    route(bd)
    pours(bd)
    silk(bd)
    return bd


def route(bd):
    t5, tr, ts = TRACK_5V, RADIO3_TRACK_5V_RADIO, TRACK
    # ---- top: every radio's right pad row out to its via column
    for u, xc in RADIOS.items():
        xa = XA[u]
        bd.track(path([(pin_x(xc, "5V"), Y_5V), (xa, Y_5V)]), "+5V_RADIO", tr, F)
        bd.via(at(xa, Y_5V), "+5V_RADIO", VIA_D, VIA_DRILL)
        bd.track(path([(pin_x(xc, "GND"), Y_GND), (xa, Y_GND)]), "GND", ts, F)
        bd.via(at(xa, Y_GND), "GND", VIA_D, VIA_DRILL)
        bd.via(at(xa, Y_STITCH), "GND", VIA_D, VIA_DRILL)
        bd.track(path([(pin_x(xc, "D7"), Y_D7), (xa, Y_D7)]), "CMD", ts, F)
        bd.via(at(xa, Y_D7), "CMD", VIA_D, VIA_DRILL)
        if u != "U2":
            net = XIAO_NETS[u]["D10"]
            bd.track(path([(pin_x(xc, "D10"), Y_D10), (xa, Y_D10)]), net, ts, F)
            bd.via(at(xa, Y_D10), net, VIA_D, VIA_DRILL)
    # ---- top: radio 2 D10 -> head D0 through the head gap
    bd.track(path([(pin_x(XC2, "D10"), Y_D10), (X_MID, Y_D10), (X_MID, pin_y("D0")), (pin_x(XC1, "D0"), pin_y("D0"))]),
             "DATA_2", ts, F)
    # ---- radio 3 D10 -> head D1: bottom from radio 3's column under radio 3 and the head, up to the head's D1 via
    bd.track(path([(XA["U3"], Y_D10), (XA["U3"] - (Y_D10 - Y_D3), Y_D3), (XL1, Y_D3), (XL1, pin_y("D1"))]),
             "DATA_3", ts, B)
    bd.via(at(XL1, pin_y("D1")), "DATA_3", VIA_D, VIA_DRILL)
    bd.track(path([(XL1, pin_y("D1")), (pin_x(XC1, "D1"), pin_y("D1"))]), "DATA_3", ts, F)
    # ---- bottom buses: +5V_RADIO from the diode's cathode via, DATA_UP to the port, CMD from the port
    bd.track(path([(XD, Y_CATHODE), (CATH_VIA[0] + 0.6, Y_CATHODE), CATH_VIA]), "+5V_RADIO", tr, F)
    bd.via(at(*CATH_VIA), "+5V_RADIO", VIA_D, VIA_DRILL)
    bd.track(path([CATH_VIA, (CATH_VIA[0] + (Y_5V - CATH_VIA[1]), Y_5V), (XA["U3"], Y_5V)]), "+5V_RADIO", tr, B)
    p3 = PORT[3][1]
    bd.track(path([(XA["U1"], Y_D10), (X_UP_LANE, Y_D10), (X_UP_LANE, p3[1]), p3]), "DATA_UP", ts, B)
    p4 = PORT[4][1]
    y_cmd_turn = p4[1] + DP_PAD / 2 + 0.6           # below the pin labels
    bd.track(path([p4, (p4[0], y_cmd_turn), (X_CMD_LANE, y_cmd_turn), (X_CMD_LANE, Y_D7)]), "CMD", ts, F)
    bd.via(at(X_CMD_LANE, Y_D7), "CMD", VIA_D, VIA_DRILL)
    bd.track(path([(X_CMD_LANE, Y_D7), (XA["U3"], Y_D7)]), "CMD", ts, B)
    # ---- +5V: diode anode down the left margin, into port pin 1 (Dupont) from above; JST pin 1 by the bottom lane
    p1j, p1d = PORT[1]
    y_5v_turn = p1d[1] - DP_PAD / 2 - 1.0
    bd.track(path([(XD, Y_ANODE), (XD, y_5v_turn), (p1d[0], y_5v_turn), p1d]), "+5V", t5, F)
    bd.track(path([p1j, (X_BUS, p1j[1]), (X_BUS, p1d[1]), p1d]), "+5V", t5, B)
    # ---- JST <-> Dupont stubs on the top for GND, DATA and CMD
    for k in (2, 3, 4):
        bd.track(path([PORT[k][0], PORT[k][1]]), PORT_NETS[k], ts, F)


def pours(bd):
    edge = [at(0, 0), at(W, 0), at(W, H), at(0, H)]
    bd.zone(B, edge, "GND", clearance=CLEARANCE, name="GND bottom")
    bd.zone(F, edge, "GND", clearance=CLEARANCE, name="GND top")
    hw = XIAO_W / 2
    ls = pcbnew.LSET()
    ls.AddLayer(F)
    for xc in RADIOS.values():     # top: no copper under a XIAO's body (its underside pads)
        bd.keepout(ls, path([(xc - hw, 0), (xc + hw, 0), (xc + hw, XIAO_L), (xc - hw, XIAO_L)]),
                   tracks=False, vias=True, pads=False, pours=True)
    for k in rf_keepouts():
        bd.keepout(both_layers(), path(k), tracks=True, vias=True, pads=False, pours=True)


RADIO_NAMES = {"U1": "RADIO 1 HEAD", "U2": "RADIO 2", "U3": "RADIO 3"}


def silk(bd):
    def txt(s, x, y, size=1.0, just="L", layer=FS, mirror=False):
        t = bd.text(layer, s, at(x, y), size, mirror=mirror)
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT if just == "L" else
                          pcbnew.GR_TEXT_H_ALIGN_RIGHT if just == "R" else pcbnew.GR_TEXT_H_ALIGN_CENTER)
        return t

    # Up port: pin labels right of the Dupont column, name and direction below it (the arrow points at the edge)
    for k in range(1, 5):
        xd, yd = PORT[k][1]
        txt(PIN_LABELS[k], xd + DP_PAD / 2 + LABEL_GAP, yd)
    txt("UP", 0.8, PORT_BOT + 1.0)
    txt("<- GATEWAY", 0.8, PORT_BOT + 2.6)
    # tie squares: silkscreen outline (mask only, the RF keep-out covers it), the radio's name inside
    s = MOUNT_SQ / 2
    for u in RADIOS:
        c = IPEX[u]
        bd.rect(FS, at(c - s, TIE_Y - s), at(c + s, TIE_Y + s), 0.15)
        txt(RADIO_NAMES[u], c, TIE_Y - s + 1.3, just="C")
        txt("ANT TIE", c, TIE_Y - s + 3.1, just="C")
    # bottom (read from below, so mirrored): logo, repo QR code and a few lines
    assert RADIO3_LOGO[0] == CP["CARRIER_LOGO"][0] and RADIO3_LOGO_TOP[0] == CP["CARRIER_LOGO_TOP"][0], \
        "logo heights differ from the carrier's art (re-render ../carrier/art at the new size first)"
    _, lx, ly = RADIO3_LOGO
    px, rows = read_bitmap(os.path.join(ART, "logo.txt"))
    bitmap_silk(bd, rows, lx, ly, px, BS, mirror=True)
    mod, qx, qy = RADIO3_QR
    assert qx > XL1 + VIA_D / 2 and qx + (len(read_bitmap(os.path.join(ART, "repo_qr.txt"))[1]) + 2 * CP["CARRIER_QR_QUIET"]) \
        * mod < XA["U1"] - VIA_D / 2, "a via lands in the QR code"
    _, qr = read_bitmap(os.path.join(ART, "repo_qr.txt"))
    q = CP["CARRIER_QR_QUIET"]
    n = len(qr) + 2 * q
    light = [[not (q <= j < n - q and q <= i < n - q and qr[j - q][i - q]) for i in range(n)] for j in range(n)]
    bitmap_silk(bd, light, qx, qy, mod, BS, mirror=True)
    # the lines go in the band under the antenna ends, below the CMD bus and above the slit seats
    lines = ("BLE TRACKER 3-RADIO BOARD", "HEAD D10 -> UP DATA", "R2 / R3 D10 -> HEAD D0 / D1",
             "D1: NO USB BACK-FEED", "UP: 1 5V 2 GND 3 DATA 4 CMD")
    y0 = SEAT_TOP - 0.9 - 1.8 * (len(lines) - 1)
    assert y0 - 0.6 > max(Y_D7 + TRACK / 2, qy + n * mod), "bottom text lines run into the CMD bus or the QR code"
    for k, line in enumerate(lines):
        txt(line, W / 2, y0 + 1.8 * k, layer=BS, mirror=True, just="C")
    # top logo, read from above, in the right margin
    _, tlx, tly = RADIO3_LOGO_TOP
    px, rows = read_bitmap(os.path.join(ART, "logo_top.txt"))
    bitmap_silk(bd, rows, tlx, tly, px, FS, mirror=False)
    # optional fab zone (top): marked on the drawing layer only
    if RADIO3_FAB_ZONE:
        zw, zh, zx, zy = RADIO3_FAB_ZONE
        bd.rect(pcbnew.Dwgs_User, at(zx, zy), at(zx + zw, zy + zh), 0.1)
        bd.text(pcbnew.Dwgs_User, "FAB MARK", at(zx + zw / 2, zy + zh / 2), 1.0)


def read_bitmap(path):
    """(pixel size in mm or None, rows of bools) from an art/*.txt bitmap written by ../carrier/art/make_art.py."""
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
    open_runs = {}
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


def bbox_mm(it):
    bb = it.GetBoundingBox()
    return (pcbnew.ToMM(bb.GetLeft()) - OX, pcbnew.ToMM(bb.GetTop()) - OY,
            pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY)


def board_checks(bd):
    """Checks on the built board: nothing printed in the fab zone (when RADIO3_FAB_ZONE is set; empty by default), and
    no part but the XIAOs in the zip-tie band."""
    bad = []
    if RADIO3_FAB_ZONE:
        zw, zh, zx, zy = RADIO3_FAB_ZONE
        hw = XIAO_W / 2
        if zx < XC1 - hw + 0.3 or zx + zw > XC1 + hw - 0.3 or zy < 0.3 or zy + zh > XIAO_L - 0.3:
            bad.append("fab zone not inside the head XIAO's outline")
        ix, iy = IPEX["U1"], XIAO_YC + XIAO_IPEX[0]
        if zx - 1.5 < ix < zx + zw + 1.5 and zy - 1.5 < iy < zy + zh + 1.5:
            bad.append("fab zone touches the IPEX4 marker")
        items = list(bd.b.GetDrawings())
        for fp in bd.b.GetFootprints():
            items += list(fp.GraphicalItems()) + [fp.Reference(), fp.Value()]
        for it in items:
            if it.GetLayer() != FS or (hasattr(it, "IsVisible") and not it.IsVisible()):
                continue
            x0, y0, x1, y1 = bbox_mm(it)
            if x1 > zx and x0 < zx + zw and y1 > zy and y0 < zy + zh:
                bad.append(f"silkscreen in the fab zone: {it.GetClass()} at ({x0:.1f}, {y0:.1f})..({x1:.1f}, {y1:.1f})")
    b0, b1 = Y_TIE_BAND
    for fp in bd.b.GetFootprints():
        if fp.GetReference().startswith("U"):
            continue
        cy = [g for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.F_CrtYd]
        ys = [bbox_mm(g)[1] for g in cy] + [bbox_mm(g)[3] for g in cy]
        if ys and max(ys) > b0 and min(ys) < b1:
            bad.append(f"{fp.GetReference()} courtyard {min(ys):.2f}..{max(ys):.2f} in the zip-tie band")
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
    """Layout checks from the numbers alone (KiCad's DRC can't see silkscreen-only items or the minimum width)."""
    bad = []
    if Y_TIE_BAND[1] - Y_TIE_BAND[0] < 3.0:
        bad.append(f"zip-tie band {Y_TIE_BAND[0]:.2f}..{Y_TIE_BAND[1]:.2f} under 3 mm")
    if SEAT_TOP < XIAO_END + 0.5:
        bad.append("slits reach the XIAOs")
    for (mx, my) in M3_XY[2:]:                          # lower M3s against every slit
        for u in RADIOS:
            lo, _, _, ro = slit_x(u)
            gap = min(abs(mx - (lo - FLARE)), abs(mx - (ro + FLARE))) - M3_KEEP / 2
            if gap < 0.5:
                bad.append(f"M3 keep-out at x {mx:.1f} is {gap:.2f} mm from {u}'s slit")
    for u, v in (("U2", "U1"), ("U1", "U3")):            # slits of neighbouring radios must not meet
        if slit_x(u)[3] + FLARE + 2.0 > slit_x(v)[0] - FLARE:
            bad.append(f"slits of {u} and {v} closer than 2 mm at the edge")
    if MOUNT_SQ > RADIO3_PEG:
        bad.append("tie square wider than the peg")
    if XC1 - PAD_OUT < XL1 + VIA_D / 2 + CLEARANCE - 1e-6:
        bad.append(f"head D1 via (x {XL1:.2f}) runs into the head's left pads (x {XC1 - PAD_OUT:.2f})")
    if XC3 - PAD_OUT < XA["U1"] + VIA_D / 2 + CLEARANCE_5V - 1e-6:
        bad.append("head via column runs into radio 3's left pads (5V clearance)")
    if XC2 - PAD_OUT < X_CMD_LANE + TRACK / 2 + CLEARANCE + VIA_D / 2:
        bad.append("CMD lane / via runs into radio 2's left pads")
    # upper-right M3 keep-out against radio 3's via column
    mx, my = M3_XY[1]
    for y in (Y_5V, Y_GND):
        d = math.hypot(mx - XA["U3"], my - y) - M3_KEEP / 2 - VIA_D / 2
        if d < 0.2:
            bad.append(f"upper-right M3 keep-out {d:.2f} mm from radio 3's via at y {y:.2f}")
    return bad


if __name__ == "__main__":
    bad = checks()
    if bad:
        sys.exit("layout checks failed:\n  " + "\n  ".join(bad))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "fab_rules_used.csv"), "w") as f:
        f.write("name,value\n" + "".join(f"{k},{params.fmt(v)}\n" for k, v in FAB.items()))
    print(f"fab rules: {FAB_TAG or 'master'}; board {W:g} x {H:g} mm, zip-tie band "
          f"{Y_TIE_BAND[0]:.2f}..{Y_TIE_BAND[1]:.2f} mm, head gap {XC1 - XC2 - 2 * PAD_OUT:.2f} mm, "
          f"radio 3 gap {XC3 - XC1 - 2 * PAD_OUT:.2f} mm")
    bd = build()
    bad = board_checks(bd)
    if bad:
        sys.exit("board checks failed:\n  " + "\n  ".join(bad))
    txt = finish(bd, "radio3")
    print("radio3", summary(txt))
