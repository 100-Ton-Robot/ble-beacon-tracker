# Hand build (scratch): deck, faces and plate templates

Build the mast by hand from copper-clad board, acrylic and stripboard, with printable 1:1 templates. The PCB build is the other way to build the same mast: [`../pcb/README.md`](../pcb/README.md). Both builds share the same physical layout of antennas and plates (deck size per duck spacing, antenna holes, faces, pipe hole, M3 registration holes), computed once in [`common/layout.py`](../../common/layout.py) from [`common/parameters.csv`](../../common/parameters.csv). This build's own numbers (templates, plates, wiring, the copper deck, the LED ring and unified board options) are in [`parameters.csv`](parameters.csv) here.

> **Status (2026-11-24): the templates follow the shared layout and the star wiring.**
> - **Updated:** the deck page (one deck drill template for both duck spacings: D15 and D31 holes, 2-1/4" centre hole for the pipe build, 146.3 mm cut line with the 144 mm line dashed, no part positions; drawn in the plates' frame so every hole lines up with them), the two plate pages (plates: dotted D15 and D31 reference holes; the no-pipe plate shows the deck's centre hole and M3 bolts), the face page (plain face, one 6.5 mm centre hole, butt joints), the wiring page (star wiring, relay protocol 4) and the formulas page (formulas, printed from `common/layout.py`).
> - **Not updated yet:** the LED ring page and the unified board page (unified board: its wire list still shows each radio's own data wire and 5 V radios).
> - **2026-12-11:** radios on 3V3 from the ESP32 (pin 36, jumper) instead of 5V; an optional SWD harness page (see Firmware and pins).
> - **Page numbers** come from the `PAGE_*` rows of `parameters.csv` (group `pages`): reorder there and rerun `make_templates.py` and `../../docs/make_build_docs.py`; the PDF and `BUILD.md` follow. This README names pages instead of numbering them, except the list under [Print the templates](#print-the-templates).
> - **Decided:** electronics on the acrylic plate above the deck (the on-deck layout is the PCB build's); the plate keeps its three M4 bolts in the deck's core corners, with spacers, so its radios sit near the deck. Faces are plain butt-jointed squares. The LED ring stays as an option.
> - `shield_deck_gerbers.zip` (`make_shield_deck.py`, a bare 146 mm deck for 31 mm ducks) is the older layout and is superseded by the deck template and the PCB decks; it stays in the repo.

## Firmware and pins (both builds)

Both builds run the same scanner firmware ([`scanner_fw/`](../../scanner_fw/README.md)), but today the pins don't agree:

| | Uplink TX (to the gateway or the head radio) | Command RX | Branch RX |
| --- | --- | --- | --- |
| Hand build, templates wiring page (2026-11-24, relay protocol 4) | D10 (head S0 to the ESP32, S1 / S2 to the head) | D7 | head D0 (S1) / D1 (S2) |
| Hand build, masts wired before 2026-11-24 | D6 (issue #1's move to D8 is cancelled) | D7 | - |
| Scanner firmware 0.8.0 (`scanner_fw/app.overlay`) | D8 | D7 | - |
| PCB deck rev 3 (relay protocol 4) | D10 (head to J1 DATA, the other two to the head) | D7 | head D0 / D1 |

D8 has no UART on the nRF54L15, so the D8 wiring of issue #1 and firmware 0.8.0 can't carry the stream. Both builds are now drawn on the protocol 4 pins (D10, D7, D0 / D1), the one firmware for both; it isn't in `scanner_fw/` yet (0.8.0 is still per-radio D8).

Star wiring on the plate: S0 is the head (as U2 on the PCB deck). Its D10 goes through JST pin 3 to the ESP32's GPIO17 (header pin 34, gateway pin 0); S1's D10 goes through its own JST pin 3, then a short yellow wire from that far half's pin 3 to the head's D0; S2 the same to the head's D1 (changed 2026-12-11: was soldered pad to pad, pin 3 empty). Every JST then carries all four wires, so any radio unplugs. 3V3, GND and CMD (every D7, from the ESP32's GPIO21) run through the bus board. GPIO16 and GPIO18 are left free for two more heads.

**Power and SWD (2026-12-11, tested on the bench rig first):**

- **3V3, not 5V:** each radio's red wire goes to its XIAO 3V3 pin (12), not 5V (14). The bus 3V3 row is fed from the ESP32's 3V3 (header pin 36, never 37 = 3V3_EN) through a removable jumper. The ESP32's 3V3 regulator is a JW5060 buck (3 A).
- **USB:** no XIAO USB while the jumper is in (two supplies on one rail): pull it first. ESP32 USB is always fine.
- **SWD harness (optional, its own page):** a second JST per radio on its back SWD pads, in the same colour order. SWCLK (green) and GND (black) join on the bus board (row C, row B). Each radio's SWDIO (yellow, through 330 R) and nRESET (red, through 1 k, as the PCB's R35 / R38 / R41) go to its own ESP32 pin on the right header: SWCLK IO48; S0 IO42 / IO47, S1 IO40 / IO41, S2 IO38 / IO39 (SWDIO / nRESET).
- **Look-alike plugs:** the SWD and data JSTs have the same colours and GND on pin 2, so each plug fits the other's socket. Label each tail SWD or DATA and read the label before plugging in.
- **Without SWD:** flash each radio over its USB-C before it goes in (no in-place updates then); bus row C stays empty, and GND already comes from pin 38 on the wiring page.
- **Pins to check:** IO47 / IO48 are 3.3 V on the ESP32-S3R8; an R8V board runs them at 1.8 V.
- **Firmware:** `swd_flasher` takes one target today; it needs a per-radio target list on the shared SWCLK to flash all three.
- **Older pages:** the LED ring page is unchanged. The unified board page still feeds the XIAOs 5 V from the splitter, the older wiring.

## Build it

**Follow [`BUILD.md`](BUILD.md)**: decisions (duck spacing, pipe or no pipe, EMT, options), pages to print, BOM, drill sizes, zip ties and the steps, generated from the CSVs here by `docs/make_build_docs.py`. Below: the two options in detail, then the scripts.

**Option: LED direction ring** (its own page). A WS2812B strip wrapped into a ring above the deck, facing out, to light toward a detected beacon:

- **Power:** a second 4x4 pad board between the PoE splitter and the ESP32. A USB-C socket pigtail takes the splitter's plug, a USB-C plug pigtail feeds the ESP32, and the strip hangs off a fused row, so its current never passes through the ESP32.
- **Size:** 24 pixels of 60-per-metre strip make a 127 mm ring, inside the 146 mm deck (`LED_PIXELS`, `LED_PER_M`). Keep the strip and its wires above the deck: the copper shades the antennas from them.
- **Parts:** chosen for outdoor cold and heat (polymer capacitor, X7R ceramic, chip fuse); the page lists them.
- **Bulk capacitor:** KEMET A750EM337M1CAAE015, a leaded aluminium polymer can (330 uF 16 V, 6.3 x 9 mm, -55 to +105 C), legs spread to rows 1 and 3. Any leaded polymer can of 330 to 470 uF, 10 to 16 V, does the same job.
- **Bulk capacitor, surface-mount option:** a 330 uF 10 V polymer tantalum chip in the 7343 (2917) case, in place of the leaded can: KEMET T591X337M010ATE025, T545Y337M010ATE035 or T525Y337M010ATE035. Others that match: [Mouser search](https://www.mouser.com/en/c/passive-components/capacitors/tantalum-capacitors/tantalum-capacitors-polymer/?capacitance=330%20uF&case%20code%20-%20in=2917&termination%20style=SMD%2FSMT&voltage%20rating%20dc=10%20VDC~~16%20VDC&instock=y&rp=passive-components%2Fcapacitors%2Ftantalum-capacitors%2Ftantalum-capacitors-polymer%7C~Voltage%20Rating%20DC&sort=pricing&qty=1). Polymer only, not solid (manganese dioxide) tantalum.
- **Status:** wiring only. The gateway firmware does not drive the strip yet, and the ring's effect on reception has not been measured.

**Option: unified power + LED board** (its own page, pipe build, 2026-11-20). One 0.1 in stripboard (10 strips x 23 holes, 25.4 x 58.4 mm) in place of the bus board (wiring page) and the LED power board (LED ring page), which both stay as they are. It hangs on the pipe at the 11 o'clock corner beside the splitter and the ESP32:

- **Power:** the splitter's USB-C plug goes into a socket pigtail on the board; a plug pigtail feeds the ESP32. The three XIAOs take 5 V from the same splitter rail, not from the ESP32's VBUS (pin 40), so that wire goes. The strip is fused (one-time, 2 A); the ESP32 and XIAO feed is not.
- **Data:** a 74HCT125 buffer (U1, gate 1; gates 2-4 tied off) lifts the ESP32's 3.3 V GPIO1 to 5 V for the WS2812B, then the 330 ohm series resistor. A 10 kohm pull-down (R2) on the buffer's input keeps the strip dark while the ESP32 boots and GPIO1 floats. The TX bus (GPIO21 to every D7) is a strip of its own.
- **Board:** BusBoard ST1 StripBoard-1 (Mouser 854-ST1), FR4, 50 x 80 mm with the strips along the 80 mm; one makes one board.
- **Parts, all through-hole:** TI CD74HCT125E, Littelfuse 0251002.MXL, KEMET A750EM337M1CAAE015 (C1), 2 x KEMET C320C104K5R5TA (C2, C3), Yageo CFR-25JB-52-330R, Yageo CFR-25JB-52-10K (R2). Five track cuts, two bare links and two insulated links; the page has the strip map, the wire list and the checks.
- **Accepted risk (user, 2026-11-20): a strip short reboots the mast.** The PoE splitter current-limits (about 2.6 A, estimated) before the 2 A fuse opens: the fuse carries about 115% of its rating, where the 251 series has no maximum opening time, and the shared 5 V rail falls to about 0.35 V, so the ESP32 and XIAOs reset until the short is cleared. See `sim/` (case `strip_short`). If it starts to matter: a 1 A fuse with a 0.8 A firmware cap (a short is then 260%, opening within 1 s, still with a brief reboot) or an eFuse / high-side switch on the strip feed. Measuring the splitter's real limit may also change the picture.
- **Status:** drawn only, not built. The layout is a table in `make_templates.py` (`UNI_*`), sizes in `parameters.csv` (group `uni`).

The design formulas page shows how the parts are sized: the monopole (D hole) spacing from the wavelength, the triangle core and back panels, and every hole radius on the baseplate (shield deck), worked out from the current `parameters.csv` values. It leaves out the PCB deck's radio placement (XIAOs, IPEX4, tie squares, J1 / J2): the same page with the radios is the last page of `../pcb/out/pcb_print_1to1.pdf`. Both come from `common/formulas_page.py`.

## Next

- **Order a PCB deck instead:** [../pcb/README.md](../pcb/README.md), with its fab settings. The older bare 146 mm deck (`shield_deck_gerbers.zip`) is superseded; its order notes (`PCBWAY.md`) were retired on 2026-11-23 and are in git history.
- **Build or change the files:** [Using the scripts](#using-the-scripts): change a measurement, [lay out a plate in Inkscape](#lay-out-a-plate-in-inkscape), regenerate the Gerbers, PDF and SVGs, [when something goes wrong](#when-something-goes-wrong).

## Using the scripts

Everything here is generated from two files of numbers: this build's [`parameters.csv`](parameters.csv) and the shared [`common/parameters.csv`](../../common/parameters.csv) (the geometry the PCB build uses too). Each name is in one of them only. Change numbers there, or move parts in Inkscape and let the scripts write the numbers back. Don't hand-edit the outputs (Gerbers, PDF, SVGs): the next run overwrites them.

### Setup (once)

1. Install Python 3.10 or later.
2. `pip install reportlab`. This is only needed for the PDF templates; the deck Gerbers need nothing extra.
3. Install [Inkscape](https://inkscape.org) 1.x, but only if you want to lay out a plate by dragging parts.
4. Run every command from this `builds/hand/` folder.

### Files

| File | What it is | Made by |
| --- | --- | --- |
| `parameters.csv` | This build's measurements, sizes, placements and clearance rules | You (or `read_plate_svg.py`) |
| `../../common/parameters.csv` | Shared with the PCB build: faces and core, duck spacing, pipe, XIAO and radio positions, enclosure, RF | You |
| `../../common/params.py`, `../../common/layout.py` | Load the CSVs; derive the shared layout (deck size, holes, core limit) | - |
| `shield_deck_gerbers.zip`, `shield_deck_preview.svg`, `hole_table.csv` | Deck PCB Gerbers (any fab), a picture of it, hole coordinates | `make_shield_deck.py` |
| [`hand_build_shield_deck_templates.pdf`](hand_build_shield_deck_templates.pdf) | 1:1 printable drill templates, stack views, wiring, LED ring option, unified board option, design formulas | `make_templates.py` |
| `plate_layout.svg`, `pipe_plate_layout.svg` | No-pipe (alt) and pipe plates for laying out in Inkscape | `make_plate_svg.py` |

### Print the templates

1. `python make_templates.py`
2. Print [`hand_build_shield_deck_templates.pdf`](hand_build_shield_deck_templates.pdf) at 100% ("Actual size", not "Fit to page").
3. Measure both 100 mm scale bars (across the top and down the left side) on each drill template with a ruler before you drill: the printer can scale one direction and not the other.

The pages, in order (pick one build type, pipe or no pipe, and print only its pages: [which pages](BUILD.md#pages-to-print)):

1. Deck drill template (both)
2. Pipe plate (pipe only)
3. Option: SWD harness, the ESP32 flashes all three radios in place (both, only if you want in-place flashing)
4. No-pipe split plate (no pipe only)
5. Face (both)
6. Pipe stack views, not to scale (pipe only)
7. Wiring diagram (both)
8. Option: LED direction ring (both, only if you add the ring)
9. Option: unified power + LED board (pipe, only if you use it instead of the bus and LED boards)
10. Design formulas (reference, not to size; radio placement is in the PCB print PDF)

These numbers are the `PAGE_*` rows of `parameters.csv`.

### Change a measurement or size

1. Find the name in `parameters.csv` here or in `../../common/parameters.csv` (it is in one of them only), open that file in a spreadsheet or text editor and change the `value` cell. Keep the name as it is. A shared value changes the PCB build too: re-run `../pcb/make_pcbs.py` as well.
2. Rebuild whatever uses it:
   - **Deck rows** (`group` = `deck`): run `python make_shield_deck.py` (the superseded bare deck's Gerbers and `hole_table.csv`).
   - **Plate placement rows** (`alt` or `pipe`): run `python make_plate_svg.py` so the Inkscape files match the CSV, then `python read_plate_svg.py --check`.
   - **Anything else**: run `python make_templates.py`.

Some deck examples:

- **Wider enclosure:** if the enclosure is wider where the deck sits, raise `DISC_DIAMETER` (e.g. to 160). It's sized at 146 mm now; tape any gap at the edge.
- **Different patch panel:** `PATCH_OFFSET` is 7 because the measured panel's connector axis is in line with its housing back, so the panel stands 7 mm off the face to clear the plug nut. A different panel needs its own value.

How the cells read:

- **`value`:** one number, or several separated by spaces for a group of values. For example, `ESP32` is `x0 y0 w h` and `ALT_S0` is `x y angle`.
- **Units:** sizes are in mm and angles in degrees, counter-clockwise from +x. Placement coordinates use the plate's top view: 12 o'clock up, y up, origin at the plate centre. A value whose `unit` is `in` is converted to mm on load.
- **`source`:** says how far to trust a number:
  - `measured`
  - `spec` (datasheet or standard)
  - `estimated`
  - `assumed`
  - `design` (a choice)
  - `rule` (a clearance to keep)
  - `drawing` (only moves things on a page)
- **What isn't stored:** values worked out from others (`MOUNT_RADIUS`, `POST_SHIFT`, ...) are computed in the scripts, so they can't drift.
- **If you remeasure a part:** update its `value`, set `source` to `measured`, and add the date to `note`.

### Lay out a plate in Inkscape

1. `python make_plate_svg.py`. This redraws both SVGs from the CSV. Skip it if the SVGs already match (e.g. right after a pull).
2. Open `plate_layout.svg` (no-pipe plate) or `pipe_plate_layout.svg` (pipe plate) in Inkscape. The drawing is 1 unit = 1 mm, top view, plate 12 o'clock up. Dashed parts hang under the plate.
3. Arrange the parts:
   - **Moving parts:** click a part to select it as one group (outline plus its holes). Drag it and rotate it (click it again for the rotate handles). Don't scale, flip or ungroup it.
   - **Sliding a hole:** double-click into a part to move its tie-hole pair or the bus M3 hole along the part. Moves sideways are dropped.
   - **Locked layers:** the plate, the M4 and antenna holes and the deck jacks are locked. The antenna holes are drawn dotted: they are there for reference (deck and plate line up), and can be drilled, but not by design. The dotted red ring round each antenna hole is the 8 mm keep-out.
   - **Pipe plate:** move only S0. S1 and S2 are clones that follow it, turned 120 deg. The bus stays pointing outward, M3 toward the rim.
   - **Keep the page:** don't change the page size (Document Properties). The reader refuses a resized page.
4. Save as **Inkscape SVG**, same file name.
5. `python read_plate_svg.py --dry-run`. This lists what would change in the CSV and writes nothing.
6. `python read_plate_svg.py`. This writes the new positions into this build's `parameters.csv` and checks the rules:
   - Every rule shows `ok` or `FAIL`, with the worst gap and where it is.
   - On a failure, move that part and repeat from step 5.
   - It only reads one plate if you name it: `python read_plate_svg.py alt` or `python read_plate_svg.py pipe`.
7. `python make_templates.py`, then print the pipe and no-pipe plate pages and check them against the real parts before drilling.
8. Commit `parameters.csv` and the SVG together so they stay in step.

### The rules

The `rules` rows of this build's `parameters.csv` set the margins. Change one there and re-run `python read_plate_svg.py --check`.

| Rule | Default | Keeps |
| --- | --- | --- |
| `RULE_ANT_CLEAR` | 8 mm | Parts, tie mounts and holes this far from an antenna hole's edge (the stiff coax rises straight up from its jack) |
| `RULE_COAX_CLEAR` | 2 mm | Each coax run (IPEX4 -> tie mount -> its sector's antenna holes) this far from other parts |
| `RULE_PART_GAP` | 1.5 mm | Parts, and a hole and someone else's part, this far apart (on the pipe plate also clear of the adapter hex) |
| `RULE_HOLE_GAP` | 2 mm | Drilled holes this far apart, edge to edge |
| `RULE_RIM_HOLE`, `RULE_RIM_PART` | 3 mm | Holes and parts this far inside the plate rim |

The current layouts pass with little room to spare. The tightest gaps are 1.51 mm (S0's tie hole to the ESP32) and 8.49 mm (a no-pipe plate tie hole to S0's P2), so check those with the real parts.

### When something goes wrong

- **`no element with id 's0'`:** a part was ungrouped or its ID changed. Undo that, or run `make_plate_svg.py` and redo the move.
- **"is flipped" or "is scaled":** undo the flip or scale (Object > Transform). Flipping would swap which side the IPEX4 is on.
- **"page viewBox is ...":** the page size was changed. Run `make_plate_svg.py` and move the parts again.
- **`No module named reportlab`:** run `pip install reportlab`.
- **The CSV and SVG disagree:** whichever you edited last wins. After editing the CSV, run `make_plate_svg.py`. After moving parts in Inkscape, run `read_plate_svg.py`.
