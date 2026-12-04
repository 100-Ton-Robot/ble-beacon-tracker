# Carrier board: one radio, Up + two branch ports

One XIAO nRF54L15 per board, with three ports on the same 4-pin pinout (1 5V, 2 GND, 3 DATA, 4 CMD):

- **Up**, toward the gateway (or the radio nearer to it): DATA is this radio's D10 TX out; CMD is its D7 RX.
- **Branch 1** and **Branch 2**, from the next radios out: DATA in on D0 and D1; 5V and CMD pass through.

So radios can chain or branch toward one gateway cable (relay protocol 4). That firmware is not written yet; see
[Firmware and pins](../../builds/pcb/README.md#firmware-and-pins-both-builds).

**Status:** generated (KiCad 7, DRC 0 errors), not yet ordered or built.

| Top | Bottom (mirrored) |
| --- | --- |
| ![top](out/carrier_top.svg) | ![bottom](out/carrier_bottom.svg) |

## Print the build sheet

[**`out/carrier_printable.pdf`**](out/carrier_printable.pdf) is one page, made to sit on the bench while you build a
carrier:

- **Before ordering or mounting:** the board's top, bottom and a dimensioned mounting template at 1:1. Lay a XIAO,
  the connectors and the mast part it mounts on against it, or drill the two M3 holes through the template.
- **While building:** parts, soldering order (D1 first, band toward the antenna end), pinout of all three ports,
  mounting, and the multimeter checks to do before the board first gets power.

Print at 100 % ("Actual size", not "Fit to page"); A4 or US Letter. Then measure the 50 mm and 2 in bars: if they
are off, so is everything on the page. After changing `parameters.csv`, run `make_carrier.py` and then
`make_printable.py` (`pip install svglib reportlab`) and commit the new PDF with the change.

## Files

- [`make_carrier.py`](make_carrier.py): the generator. `python3 make_carrier.py` writes `out/` (add `--fab NAME` for a
  fab's rules, into `out_NAME/`). Needs KiCad 7's `pcbnew` and `kicad-cli`.
- [`parameters.csv`](parameters.csv): the board's own numbers (`CARRIER_*`). It also reads the XIAO and tie-mount
  sizes from [`common/parameters.csv`](../../common/parameters.csv) and the track, via and clearance rules from
  [`builds/pcb/parameters.csv`](../../builds/pcb/parameters.csv), the same ones the mast boards use.
- [`make_printable.py`](make_printable.py): writes [`out/carrier_printable.pdf`](out/carrier_printable.pdf) (and
  `.svg`), a one-page sizing and build sheet: scale bars, top / bottom / mounting template at 1:1, soldering order,
  pinout, mounting and checks before power. 210 x 279 mm, so it prints on A4 or Letter at 100 %. Re-run it after
  `make_carrier.py`; needs `svglib` and `reportlab` for the PDF (no KiCad).
- [`art/`](art/): the bottom artwork. `logo.svg` (100 Ton Robot logo, text as paths) and the repo URL go through
  `art/make_art.py` (needs `segno` and `svgelements`) into `logo.txt`, `logo_top.txt` and `repo_qr.txt`, plain bitmaps the generator
  draws as silkscreen. Re-run it and commit its outputs when the logo or the URL changes.
- `out/carrier.kicad_pcb` (open it in KiCad 7 or later), `carrier.kicad_dru` (custom DRC rules, read next to the
  board), `carrier_drc.rpt`, `carrier_gerbers.zip` (Gerbers + drill files to order from), `carrier_top.svg`,
  `carrier_bottom.svg`, `fab_rules_used.csv`.

## Layout

Top view, USB-C end of the XIAO on the top edge (nothing in the plug path), Branch ports on the left, Up on the
right, antenna end at the bottom. Board size `CARRIER_SIZE`.

- **Ports:** each one has a JST PH 2.0 mm 4-pin vertical header (B4B-PH-K-S, the same connector and pinout as the
  rev 3 deck's J1) and a 2.54 mm Dupont header (1x04, 1.0 mm drill) on the same nets, side by side. Fit either,
  or both (the Dupont pins make test points), or solder wires straight in. Pin 1 (5V) is at the top of every
  port. Up and Branch 1 are level (`CARRIER_PORT_Y`), and Branch 2 is below them.
- **Zip-tie band:** the gap between Branch 1 / Up and Branch 2 has no parts except the XIAO. A tie round the whole
  board there holds the USB-C end of the XIAO down.
- **Silkscreen, top:** `5V G D C` (5V, GND, DATA, CMD) beside every port's pins, one letter each so the board
  stays narrow; `BRANCH 1`, `BRANCH 2`, `<- RADIOS` on the left, `UP`, `TO GATEWAY ->` on the right. The arrows
  point at the edge the cable leaves from. A 9 mm logo (`CARRIER_LOGO_TOP`) below `TO GATEWAY`, above the Up-side
  M3.
- **Silkscreen, bottom** (mirrored, so it reads from below): a QR code of the repo URL (`CARRIER_QR`: 0.45 mm
  modules, version 4, error correction M, about 18.5 mm with its quiet zone; silkscreen prints the light modules,
  so dark modules are bare mask), the logo (`CARRIER_LOGO`), and four lines: what the board is, the diode and the
  full pinout. In both logos, outlines are at least `CARRIER_LOGO_LINE` wide and the lettering is thickened by
  `CARRIER_LOGO_GROW`, so letter strokes reach the silkscreen minimum.
- **Fab zone (optional, off by default):** `CARRIER_FAB_ZONE` is empty, so no area is reserved. JLCPCB no longer
  prints order numbers on new orders (since May 2026) and needs neither a space nor a `JLCJLCJLCJLC` marker. For a
  board house that still prints an order number or 2D code where you mark it, set the zone (width, height, left and
  top edge, mm; for example `10.0 8.0 17.8 5.0`, under the XIAO and hidden once the radio is fitted) and put that
  house's marker text there in your own copy. When set, the generator draws it on User.Drawings and refuses to build
  if anything prints there, or if the zone leaves the XIAO outline or touches the IPEX4 marker.
- **Antenna end:** the pigtail leaves the IPEX4 straight toward the antenna edge. A 12.5 mm tie-mount square
  (`MOUNT_SQ`, silkscreen only) sits `CARRIER_TIE_GAP` below the XIAO, centred on the IPEX4 line. Two slits
  (`CARRIER_SLIT`) cut in from the edge on either side of it: a 3 mm flat tie seat centred on the square, then a
  5 deg flare out to the edge. The peg between them is `CARRIER_PEG` wide at the seat. There are two non-plated
  M3 holes in the antenna-end corners (`CARRIER_M3`, `CARRIER_M3_INSET`), each with a washer keep-out with no
  copper on either layer.
- **RF keep-out:** no copper on either layer from `CARRIER_RF_KEEPOUT` inside the XIAO's antenna end to the
  board edge, widened over the tie square, peg and slits.

## Wiring

| Net | From | To |
| --- | --- | --- |
| DATA_UP | XIAO D10 (uplink TX) | Up pin 3 |
| DATA_B1 / DATA_B2 | Branch 1 / Branch 2 pin 3 | XIAO D0 / D1 (RX) |
| CMD | Up pin 4 | XIAO D7 (command RX), Branch 1 and Branch 2 pin 4 |
| +5V | Up pin 1 | Branch 1 and Branch 2 pin 1, D1 anode |
| +5V_RADIO | D1 cathode | XIAO 5V |
| GND | every pin 2 | XIAO GND, both pours |

- **Top:** D0, D1 and D10 to their ports. CMD goes from D7 straight out, then up the right side into Up pin 4, with
  a via at D7's height. D1 sits between the XIAO's 5V pad and Up pin 1. The DATA, CMD and GND links between each
  JST and its Dupont header are also on the top.
- **Bottom:** the +5V bus runs from Up pin 1 under the USB-C half of the XIAO to Branch 1 pin 1, then down a lane
  between the branch JST and Dupont columns to Branch 2. CMD runs from the via under the XIAO (below the 5V run)
  to pin 4 of both branch ports.
- **GND:** pours on both layers. The top has none under the XIAO's body (it has pads on its underside), and nothing
  else runs there. The XIAO's GND pad has a via to the bottom pour.
- **+5V clearance:** `CLEARANCE_5V` (0.5 mm) from +5V and +5V_RADIO copper to every other net, a custom DRC rule in
  `out/carrier.kicad_dru`. +5V tracks are `TRACK_5V`, +5V_RADIO `TRACK_5V_RADIO`, signals `TRACK`.
- **Unplugged inputs** (D0, D1, D7) are held by the nRF's internal pull-ups, set in firmware. There are no pull-up
  or series resistors on the board.

## Power and D1

D1 is a Schottky diode (B5819W, SOD-123, 40 V 1 A) from the cable's +5V to the XIAO's 5V pin. A radio plugged into
USB on the bench can't push its USB 5V back up the cable into the other radios or the gateway. The radio gets
about 0.3-0.4 V less than the cable's 5V, which is fine for the XIAO's regulator. D1 must be fitted: there is no
bridge, so without it the radio gets no power from the cable.

## Parts (one board)

| Ref | Part | Qty | Note |
| --- | --- | --- | --- |
| U1 | Seeed XIAO nRF54L15 | 1 | castellated pads, soldered flat |
| D1 | B5819W Schottky, SOD-123 (or any 1 A, 20 V+ Schottky in SOD-123) | 1 | must be fitted |
| J1-J3 | JST B4B-PH-K-S, PH 2.0 mm 4-pin vertical | 0-3 | optional, per port |
| J4-J6 | 1x04 2.54 mm pin header | 0-3 | optional, per port |
| H1, H2 | M3 screw + washer | 2 | into the mount |
| - | 1/2 in adhesive tie mount (HS-100) + zip tie | 1 | antenna pigtail strain relief |
| - | zip tie | 1 | across the board in the tie band |
