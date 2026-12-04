# Three-radio board: three radios, one Up cable

All three XIAO nRF54L15 radios on one board with one Up port to the gateway, on the same 4-pin pinout as the
[carrier](../carrier/README.md) (1 5V, 2 GND, 3 DATA, 4 CMD). The radios form a fixed star in board traces, as on
the rev 3 deck: the head radio's D10 goes to Up; the other two radios' D10 go to the head's D0 and D1; CMD reaches
every radio's D7. That needs relay protocol 4 firmware, which is not written yet; see
[Firmware and pins](../../builds/pcb/README.md#firmware-and-pins-both-builds).

It is the alternative to three carriers: no branch ports and no chaining, only the hardware for the uplink. Every
part sits on the top, the radio side.

**Status:** generated (KiCad 7, DRC 0 errors, 0 unconnected), not yet ordered or built.

| Top | Bottom (mirrored) |
| --- | --- |
| ![top](out/radio3_top.svg) | ![bottom](out/radio3_bottom.svg) |

## Files

- [`make_radio3.py`](make_radio3.py): the generator. `python3 make_radio3.py` writes `out/` (add `--fab NAME` for a
  fab's rules, into `out_NAME/`). Needs KiCad 7's `pcbnew` and `kicad-cli`.
- [`parameters.csv`](parameters.csv): the board's own numbers (`RADIO3_*`). It also reads the XIAO and tie-mount
  sizes from [`common/parameters.csv`](../../common/parameters.csv), the track, via and clearance rules from
  [`builds/pcb/parameters.csv`](../../builds/pcb/parameters.csv), and the artwork sizes from the carrier's
  [`parameters.csv`](../carrier/parameters.csv).
- Artwork: the carrier's bitmaps ([`../carrier/art/`](../carrier/art/): `logo.txt`, `logo_top.txt`,
  `repo_qr.txt`), at the carrier's sizes. The generator refuses to build if `RADIO3_LOGO` / `RADIO3_LOGO_TOP` heights
  differ from the carrier's, because the bitmaps are rendered at those heights.
- `out/radio3.kicad_pcb` (open it in KiCad 7 or later), `radio3.kicad_dru` (custom DRC rules, read next to the
  board), `radio3_drc.rpt`, `radio3_gerbers.zip` (Gerbers + drill files to order from), `radio3_top.svg`,
  `radio3_bottom.svg`, `fab_rules_used.csv`.

## Layout

Top view, every XIAO's USB-C end on the top edge (nothing in a plug path), antenna ends at the bottom. Board size
`RADIO3_SIZE` (90.7 x 37 mm).

- **Radios:** in a row, left to right radio 2 (U2), radio 1 the head (U1), radio 3 (U3), at `RADIO3_XIAO_X`. With
  the head in the middle, radio 2's D10 meets the head's D0 across the gap between them on the top. The head gap
  (3.4 mm between pad rows) holds radio 2's via column, that D10 link and the head's D1 via; the gap to radio 3
  (1.85 mm) holds only the head's via column.
- **Up port**, in the left margin between the two left M3 holes: a JST PH 2.0 mm 4-pin vertical header
  (B4B-PH-K-S) and a 2.54 mm Dupont header (1x04) on the same nets, as on the carrier. Fit either, or both, or solder
  wires straight in. Pin 1 (5V) is at the top.
- **D1** (the one diode) above the port, between the upper-left M3 keep-out and radio 2's pads.
- **Size:** the four corner M3 holes set the width. The lower-left washer keep-out has to clear radio 2's slits
  (radio 2 can't move further left), and the upper-right one has to clear radio 3's via column. `make_radio3.py`
  checks both, and the gaps between the radios are the least the clearance rules allow (the +5V rule, 0.5 mm, sets
  the gap to radio 3).
- **Zip-tie band:** a strip with no parts but the XIAOs, below the upper M3 holes and above the Up port (9.1 to
  13.3 mm from the top edge, checked against every courtyard). A tie round the whole board there holds the USB-C
  ends down.
- **Antenna end,** per radio as on the carrier: a 12.5 mm tie-mount square (`MOUNT_SQ`, silkscreen only)
  `RADIO3_TIE_GAP` below the XIAO on its IPEX4 line, two slits (`RADIO3_SLIT`, a 3 mm flat seat then a 5 deg flare)
  and the peg between them (`RADIO3_PEG`). No copper on either layer from `RADIO3_RF_KEEPOUT` inside each XIAO's
  antenna end to the board edge, widened over the tie square and the slits.
- **M3 holes:** four, one per corner (`RADIO3_M3`, `RADIO3_M3_INSET`), non-plated, each with a washer keep-out
  that has no copper on either layer.
- **Silkscreen, top:** `5V G D C` beside the Dupont pins, `UP` and `<- GATEWAY` under the port, each radio's name
  (`RADIO 2`, `RADIO 1 HEAD`, `RADIO 3`) and `ANT TIE` in its tie square, a 9 mm logo in the right margin
  (`RADIO3_LOGO_TOP`).
- **Silkscreen, bottom** (mirrored, so it reads from below): the 100 Ton Robot logo (`RADIO3_LOGO`), a QR code of
  the repo URL (`RADIO3_QR`, 0.45 mm modules; placed between the head's D1 via and its via column so no via
  lands in it; it decodes from a render of the bottom silkscreen) and five lines: what the board is, the star
  wiring, the diode and the Up pinout. The lines sit below the CMD bus, above the slit seats.
- **Fab zone (optional, off by default):** `RADIO3_FAB_ZONE` is empty, so no area is reserved. JLCPCB no longer
  prints order numbers on new orders (since May 2026) and needs neither a space nor a `JLCJLCJLCJLC` marker. For a
  board house that still prints an order number or 2D code where you mark it, set the zone (width, height, left and
  top edge, mm; for example `10.0 8.0 42.2 5.0`, under the head XIAO and hidden once it is fitted) and put that
  house's marker text there in your own copy. When set, the generator draws it on User.Drawings and refuses to build
  if anything prints there, or if the zone leaves the head's outline or touches its IPEX4 marker.

## Wiring

| Net | From | To |
| --- | --- | --- |
| DATA_UP | head D10 (uplink TX) | Up pin 3 |
| DATA_2 | radio 2 D10 | head D0 (Branch 1 RX) |
| DATA_3 | radio 3 D10 | head D1 (Branch 2 RX) |
| CMD | Up pin 4 | D7 (command RX) of all three radios |
| +5V | Up pin 1 | D1 anode |
| +5V_RADIO | D1 cathode | 5V pad of all three radios |
| GND | Up pin 2 | every XIAO's GND pad, both pours |

- **Top:** every radio's right pad row (5V, GND, D10, D7) has a short stub to a via column beside it. Radio 2's
  D10 runs to the head's D0 in the head gap. From the port, +5V goes up the left margin to D1's anode, and CMD goes
  from pin 4 to a via beside radio 2. The JST to Dupont links for GND, DATA and CMD are on the top too.
- **Bottom:** four buses run across the row at the XIAO pin heights: +5V_RADIO (5V row, from D1's cathode via),
  DATA_3 (radio 3 to the head's D1 via), DATA_UP (head to Up pin 3, down the left margin) and CMD (D7 row). The +5V
  lane between the JST and Dupont pin 1 is on the bottom, as on the carrier.
- **GND:** pours on both layers, none on the top under a XIAO's body (it has pads on its underside) or in an RF
  keep-out. Every via column has two GND vias (at the GND pad and between D10 and D7) that join the top strips
  between the radios to the bottom pour.
- **+5V clearance:** `CLEARANCE_5V` (0.5 mm) from +5V and +5V_RADIO copper to every other net, a custom DRC rule in
  `out/radio3.kicad_dru`. +5V tracks are `TRACK_5V`, +5V_RADIO `RADIO3_TRACK_5V_RADIO`, signals `TRACK`.
- **Unconnected inputs** (D0 and D1 of radios 2 and 3) are held by the nRF's internal pull-ups,
  set in firmware. There are no pull-up or series resistors on the board.

## Power and D1

One Schottky diode (B5819W, SOD-123, 40 V 1 A) from the cable's +5V to all three radios' 5V pins (owner's choice,
2026-12-03: one shared diode, not one per radio). A radio plugged into USB on the bench can't push 5V up the cable
into the gateway. It does power the other two radios on the board through +5V_RADIO, so expect them to start too.
The radios get about 0.3-0.4 V less than the cable's 5V, which is fine for the XIAO's regulator. D1 must be fitted:
there is no bridge.

## Parts (one board)

| Ref | Part | Qty | Note |
| --- | --- | --- | --- |
| U1-U3 | Seeed XIAO nRF54L15 | 3 | castellated pads, soldered flat; U1 (middle) is the head |
| D1 | B5819W Schottky, SOD-123 (or any 1 A, 20 V+ Schottky in SOD-123) | 1 | must be fitted |
| J1 | JST B4B-PH-K-S, PH 2.0 mm 4-pin vertical | 0-1 | optional |
| J2 | 1x04 2.54 mm pin header | 0-1 | optional |
| H1-H4 | M3 screw + washer | 4 | into the mount |
| - | 1/2 in adhesive tie mount (HS-100) + zip tie | 3 | antenna pigtail strain relief, one per radio |
| - | zip tie | 1 | across the board in the tie band |
