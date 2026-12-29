# Changelog

Scanner firmware versions come from `scanner_fw/VERSION`; the gateway and the shield deck have no
version numbers yet. All versions below were made between 2026-10-29 and 2026-10-31; dates are
when the image was built, where known.

## Unreleased

### Proxy package: scan time set by board type (2026-12-29)

- Changed: Wi-Fi boards listen 160 ms of every 320 ms (ESPHome's default was all 320), Ethernet boards all 320 ms
  (was 30). A node's own `scan_parameters` win.
- Changed: the docs say how to add an ESPHome radio, what can be changed, and that a `time:` component is required.

### Tracker 0.11.2: notes on the settings (2026-12-29)

- Changed: the add-on's options say what values are suggested and what changing them does.

### Tracker 0.11.1: recent clock offsets, radio noise option (2026-12-29)

- Added: add-on option `noise_db` for heat maps: how far a signal is expected to stray from the model. Default 6.
- Changed: the Radios tab's average, smallest and largest clock offset are over the last minute, not since the start.

### Tracker 0.11.0: checked input, name flags (2026-12-29)

- Added: proxy addresses may also be 6 bytes in base64.
- Added: a **Radios** tab: for each radio, messages accepted and refused by reason, and clock offsets.
- Changed: with `live_table: false` the page shows the Radios tab, where it used to show only a notice.
- Added: the page and the log say which radios have their clock off, and by how much.
- Added: name flags (`f`), shown in the table and CSV, and a count of refused messages.
- Added: the log tells of flagged devices and refused messages, with daily limits.
- **Changed:** a proxy message is refused if its `timestamp` is more than 5 s from the app's clock (option `max_clock_skew_seconds`), if it is
  over 512 bytes, or with more than 32 adverts. `timestamp` may be left out.
- Changed: a recording keeps at most 100 refused messages an hour.

### Tracker 0.10.0: Help page (2026-12-28)

- Added: a **Help** page in the web UI with the site file, MQTT message, heat map and recording format docs.
- Changed: the app's Home Assistant info page no longer has links that lead nowhere there.

### Tracker 0.9.0: filter weighting (2026-12-28)

- Added: add-on option `filter_weight`, how much each second of signals counts in the grid filter. Default 0.5.

### Tracker 0.8.2: CSV export and pause (2026-12-28)

- Added: **Export to CSV** saves the table as shown (filter and sort order), with every matching device.
- Added: **Pause** stops the page refreshing; the app carries on listening and recording.

### Tracker 0.8.1: Home Assistant column headings (2026-12-28)

- Changed: the area and device ID columns say "Home Assistant" above the heading.

### Tracker 0.8.0: address kind (2026-12-27)

- Added: an address kind for each device (public, static, private ...), from the address type the proxy package
  now sends (update your proxies) and how long the address has been heard.

### Tracker 0.7.0: heat map window and cell size (2026-12-27)

- Added: add-on options `grid_window` (the part of the plan heat maps cover, "x y width height") and `grid_step_m`.
- Changed: without a cell size it is chosen from the size of the grid, 0.5 m or more. With cells over 0.5 m the
  filter leaves a cell less often, so a device spreads as fast in metres as before.

### Tools: scoring a beacon run (2026-12-27)

- Added: `tools/score_beacons/`, an offline scorer: hides each beaconing radio in turn and locates it from the others,
  with walls, solid blocks and floors read from CSS classes in an SVG floor plan.

### ESPHome proxy package (2026-12-25)

- Added: `proxy/`, a one-entry ESPHome package (Wi-Fi and Ethernet variants) that reports what a board hears to the
  tracker app, once a second per address, and keeps it a Bluetooth proxy. The Wi-Fi variant has the fixes for
  single-core reboots.

### Tracker: Home Assistant add-on (2026-12-25)

- Added: the repository is an add-on repository (`repository.yaml`) and `tracker/` the add-on: ingress page, options
  for what the command line takes, the broker from Home Assistant when it has one, recordings under `/share`. Base
  image pinned by digest, Python packages by hash.
- Changed: a broker that refuses the connection is now logged as an error.

### Tracker: live table (2026-12-25)

- Added: a web page (`--web`) with one row per device (bearing, RSSI per radio and sector, strongest, last heard),
  each radio's state and message rate, sorting, filtering and recording start and stop. No outside scripts or fonts;
  device names are only ever shown as text; every path is relative, so it works under Home Assistant's ingress.

### Tracker: proxies send once a second (2026-12-25)

- Changed: a proxy message now stands for a second of adverts from one address: `rssi` is their median and `n` how
  many there were. The app weights by `n`; the requirements, the simulator and the sample run match. A proxy name
  cut in the middle of a character no longer loses the reading.

### Tracker: input, bearing, output and recording (2026-12-25)

- Added: the tracker app's core (`tracker/`): reads mast and proxy messages, gives each device's signal strength
  and each mast's bearing with its uncertainty, publishes `status` and `devices` (`docs/app_messages.md`), records
  and replays. Not yet an add-on, and no web page.

### Tracker: simulator and sample site (2026-12-25)

- Added: `tracker/` with the site file (`docs/site_file.md`), the recording format (`docs/recording_format.md`),
  a simulator of the mast and ESPHome proxies, and a made-up sample site with a 90 s run and its ground truth.
- Changed, before any code used them: the tracker requirements and the heat map draft solve named areas (the
  ground, each floor) 1 m above their floor, in place of height layers; `layers` and a table's `z` became
  `areas` and `area`.

### Mast PCB logo and QR code (2026-12-04)

- Added: the carrier board's logo and repo QR code on the mast PCBs: face outside (logo + QR code), end plate outside
  (logo + QR code), deck bottom (15 mm logo outside the core, and the QR code at 0.40 mm modules, 16.4 mm, right of
  S0's antenna holes) and deck top (9 mm logo). For the deck QR code, S0's two bottom labels became one, "ANTENNA
  SIDE", above the P2 hole. `make_pcbs.py` places each piece at the clear spot nearest its target
  (`ART_TARGETS`; `ART_*` in `parameters.csv`) and can turn it to match its sector's labels. DRC unchanged (0 errors,
  no new warnings). Gusset unchanged (too small); copper JSON and DRC reports unchanged apart from ordering.

### Deck C1 (2026-12-04)

- Added: C1 on both decks (`deck_d15`, `deck_d31`), an optional 1206 ceramic (10-22 uF, ships unpopulated) on the top
  beside J2: GND pad tied to J2 pin 2, +5V pad to U4's +5 V lane, clear of the 39 mm centre clearance. DRC 0 errors,
  0 unconnected (one more "library not in configuration" warning, as for the other generated footprints). BOM row and
  the 1:1 print check updated; `C1_CAN` removed (no can fits outside the centre clearance). Face, end plate and gusset
  outputs are unchanged (not re-committed); `pcb_preview.png` not regenerated (no `rsvg-convert` on the build host).

### Fab zone optional (2026-12-04)

- Changed: `CARRIER_FAB_ZONE` and `RADIO3_FAB_ZONE` are empty by default, so no area is reserved for an order
  number: JLCPCB no longer prints order numbers on new orders (since May 2026) and needs no space or
  `JLCJLCJLCJLC` marker. The generators keep the zone and its checks for a board house that does; the parameter
  notes and board READMEs say how to set it. `common/params.py` reads an empty value as unset (None) instead of
  refusing it. Generated outputs no longer carry the `FAB MARK` drawing.

### Module radio notes (2026-12-03)

- Docs: `docs/module_radio/`, design notes for a later radio board (not built): why a bare nRF54L15 module with a
  U.FL connector instead of the XIAO, module candidates (Raytac AN54LV-U15 preferred) and its dev kit, how a module
  is programmed (nRF54L15-DK as the probe, 10-pin 1.27 mm SWD cable and header), the options for one USB on a
  three-radio board, and the ESP32-S3 gateway as an SWD flasher for every radio. Decided: no security gate on
  remote reflashing (to be recorded in `SECURITY.md` when the flasher exists). Linked from the top README.

### Three-radio board (2026-12-03)

- Added: `boards/radio3/make_radio3.py`, the three-radio board generator (KiCad 7), its numbers in
  `boards/radio3/parameters.csv` (`RADIO3_*`) and the outputs in `boards/radio3/out/` (board, DRC report with 0
  errors and 0 unconnected, Gerber + drill zip, top / bottom SVGs). Three XIAO nRF54L15 in a row (radio 2, head,
  radio 3) wired as a fixed star for relay protocol 4: head D10 to the Up port, radio 2 / radio 3 D10 to head D0 /
  D1, CMD to every D7. Only the Up port (JST PH 2.0 mm + 2.54 mm Dupont, 1 5V 2 GND 3 DATA 4 CMD), no branch
  ports. One shared Schottky (D1, B5819W) from the cable's 5V to all three radios. Every part on the top. Per
  radio, a tie square with strain-relief slits and an RF keep-out, as on the carrier; four corner M3 holes; a
  zip-tie band across the USB-C ends. Board 90.7 x 37 mm, the least the corner M3 keep-outs allow.
- Added: artwork from the carrier's bitmaps: bottom logo and repo QR code (decodes from a render of the bottom
  silkscreen), five bottom lines (star wiring, diode, pinout), 9 mm top logo, blank fab zone under the head.

### Carrier board (2026-12-03)

- Docs: a "Printables" section in the top README links all three PDFs (carrier sheet, PCB 1:1 print, hand build
  templates) with what each is for, how to print and scale-check them, and which script makes each. The folder
  READMEs (carrier, boards, builds/pcb, builds/hand, gateway) now link their PDFs, and the carrier README has a
  "Print the build sheet" section.
- Added: `boards/carrier/make_printable.py` and its output `boards/carrier/out/carrier_printable.pdf` / `.svg`, a
  one-page sizing and build sheet: 50 mm / 2 in scale bars, the top and bottom renders and a dimensioned mounting
  template at 1:1, parts, soldering order, pinout, mounting and checks before power. The page is 210 x 279 mm, so
  it prints on A4 or US Letter at 100 %. Its numbers come from `make_carrier.py`'s own geometry (imported without
  KiCad); the PDF needs `svglib` and `reportlab`.
- Added: `boards/carrier/make_carrier.py`, the carrier board generator (KiCad 7), its numbers in
  `boards/carrier/parameters.csv` (`CARRIER_*`, `TRACK_5V_RADIO`) and the outputs in `boards/carrier/out/`
  (board, DRC report with 0 errors, Gerber + drill zip, top / bottom SVGs). It has one XIAO nRF54L15 and three
  4-pin ports (1 5V, 2 GND, 3 DATA, 4 CMD): Up (D10 out, D7 CMD) on the right, Branch 1 / Branch 2 (D0 / D1 in)
  on the left. Each port has a JST PH 2.0 mm vertical header (as the rev 3 deck's J1) and a 2.54 mm Dupont header
  on the same nets. 5V reaches the radio through a Schottky (D1, B5819W SOD-123, always fitted), so a radio on
  USB can't back-feed the cable. Antenna end: a tie square on the IPEX4 line, strain-relief slits with a 5 deg
  flare, two M3 holes and an RF keep-out on both layers. Board 47.5 x 37 mm: one-letter pin labels on the top
  (`5V G D C`, full pinout on the bottom) keep it near the sketch's 47 mm with both connector columns.
- Added: bottom artwork. A QR code of the repo URL (0.45 mm modules, decodes from a render of the silkscreen) and
  the 100 Ton Robot logo, made into bitmaps by `boards/carrier/art/make_art.py` from `art/logo.svg` and drawn as
  silkscreen; a 9 mm logo on the top below `TO GATEWAY`; a blank fab zone (`CARRIER_FAB_ZONE`) on the top under the
  XIAO for the board house's order number or 2D code. Logo lettering thickened (`CARRIER_LOGO_GROW`) to the
  silkscreen minimum.
- Changed: the sketch had the bottom-layer CMD stub to Branch 1 crossing the 5V run to Branch 2. Now 5V joins the
  branch ports in a lane between their JST and Dupont columns, and the JST-to-Dupont DATA / CMD links are on the
  top.

### Build guides (2026-11-25)

- Added: `builds/pcb/BUILD.md` and `builds/hand/BUILD.md`, one build guide per mast type, generated by
  `docs/make_build_docs.py` from CSVs beside each (`build_doc.csv` text, `build_options.csv` decisions and their
  labels, `bom.csv`, `boards.csv`, `drills.csv`, `zip_ties.csv`) and the parameter files. Each starts with the
  decisions before building (duck spacing, which board is the top, pipe or not, the mount, end plate, where the
  ESP32 and power go, options); every row and step carries the labels of the options it belongs to. Numbers are
  written with `<!--p:NAME-->` markers (issue #18's format). PCB board order counts are computed from
  `FAB_MIN_QTY`, board sizes from the generated outlines.
- Changed: the BOM, order settings, build order and print checklist moved out of `builds/pcb/README.md`, and the
  quick start, drill sizes, zip ties and BOM out of `builds/hand/README.md`, into the BUILD.md files.
- Changed: `PIPE_OD` / `PIPE_ID` moved to `common/parameters.csv` (both builds use them). Added `BOX_HOLE` (hand).

### Fab rules (2026-11-24)

- Added: `fab/board_rules.csv`, the master fab rules (`FAB_*`: minimum track, clearance, via, annular ring, holes,
  slots, edge and hole clearance, mask web, silkscreen line and text, breakaway tab, tolerances, minimum order),
  set to the stricter of JLCPCB's and PCBWay's published 2-layer limits, and `fab/overrides/` (`jlcpcb.csv`,
  `pcbway.csv`) to change some of them per fab or per builder. Loaded by `params.load_fab()`; an override may
  only change a rule the master has.
- Changed: `builds/pcb/make_pcbs.py` checks the design against the rules before drawing, sizes the knockout
  bridges (now 5 mm, `FAB_BREAKAWAY_TAB_MIN`; six mouse bites each) and every silkscreen line and text (at least
  0.153 mm / 1.0 mm) up to them, and writes them into each board's DRC settings and `.kicad_dru`.
  `--fab NAME` / `--override CSV` build to `out_<name>/` (not committed). Two silkscreen texts moved to fit the
  larger text (deck assembly list, end plate solder note). DRC 0 errors on all five boards.
- J1 / J2 in the BOM carry the JLCPCB / LCSC parts (C131334, C131337).

### Wiring docs (2026-11-24)

- Changed: docs that still showed per-radio D8 TX wiring now say D8 has no UART on the nRF54L15 and point to the
  relay protocol 4 star wiring in `builds/hand/README.md` (Firmware and pins): `README.md` status,
  `gateway/README.md` (Wiring, Sectors), `scanner_fw/README.md`, `scanner_fw/PROTOCOL.md`, `decode_frames.py`
  help and the gateway package's RX pin comments. Protocol 3 and fw 0.8.0 are still described as the code is.
- Changed: build README pin tables: masts wired so far are D6; issue #1's move to D8 is cancelled. The PCB README
  table gains the hand build's protocol 4 row.
- Removed: `make_templates.py`'s unused `plate_page()` (the old strip plate page, D8 caption); plate layout
  comments now describe star wiring. The PDF is unchanged.

### Template PDFs (2026-11-24)

- Changed: the hand build's PDF is now `builds/hand/hand_build_shield_deck_templates.pdf` (was
  `shield_deck_templates.pdf`). Its design formulas page no longer shows the PCB deck's radio placement (the RADIOS
  rows, the XIAOs and tie squares in the top view); the same page with the radios is the last page of
  `builds/pcb/out/pcb_print_1to1.pdf`. The page is drawn by `common/formulas_page.py` for both; `FORMULA_SCALE`
  moved to `common/parameters.csv`.

### Antenna selection doc (2026-11-24)

- Added (2026-11-24): `docs/ANTENNA_SELECTION.md`, the antenna and spacing choice with formulas and RF results,
  generated by `docs/make_antenna_doc.py` from `parameters.csv`, `common/layout.py`, `docs/antenna_runs.csv` and
  `rf_model/out`. Antenna specs as parameters (`ANT_DUCK_*`, `ANT_STUBBY_*`, group `antenna`). CLAUDE.md: docs take
  their numbers from the parameter CSVs.

### Hand build templates (2026-11-24)

- `builds/hand/shield_deck_templates.pdf` is 9 pages. Page 1 is one deck drill template for both duck spacings
  (D15 and D31 holes, 146.3 mm cut line, 144 mm dashed), with no part positions, drawn in the plates' frame so its
  holes sit under the plates' dotted reference holes. The two per-spacing deck pages are gone.
- Plates (pages 2-3): dotted D15 and D31 reference holes; the no-pipe plate shows the deck's 22.2 mm centre hole and
  M3 bolts instead of the old C holes. `ALT_CORE_HOLE` / `ALT_DECK_JACK` retired. `read_plate_svg.py` no longer
  checks the gap between two antenna reference holes (only one per sector is drilled).
- Wiring (page 6): star wiring (relay protocol 4, as PCB rev 3). Head S0 D10 to ESP32 GPIO17 (gateway pin 0); S1 /
  S2 D10 soldered to the head's D0 / D1; 5V, GND and CMD (D7) on the bus. Needs protocol 4 firmware.
- Hand build README: status, pins, page list, deck drill rows and a BOM.

### Repo layout

- Split (2026-11-23): `shield_deck/` is now two builds of the same mast plus their shared geometry.
  `common/` holds `parameters.csv` (rows read by `layout.py`, by both builds, or by the RF model for both),
  `params.py` and `layout.py`; `builds/pcb/` the PCB build (`make_pcbs.py`, `out/`, `REV3_PLAN.md`)
  and `builds/hand/` the hand build (templates, plate SVGs, copper deck Gerbers; `HAND_BUILD.md` became its
  `README.md`). Each build has its own `parameters.csv`; `params.load(build="pcb"|"hand")` reads common plus that
  file and refuses a name in two files. `read_plate_svg.py` writes `builds/hand/parameters.csv`.
  `rf_model/sector_model.py --build pcb|hand` picks the mast (`--deck` implies `pcb`; plain disc is `hand`).
  Files moved with `git mv`; every generator gives the same output as before (only the templates' formulas page
  names the new paths). `shield_deck/README.md` points to the new folders. Pins are unchanged: the hand build's
  wiring, firmware 0.8.0 and the PCB deck still disagree (see either build's README, Firmware and pins).
  `PCBWAY.md` (order notes for the superseded bare 146 mm deck) is retired; the PCB README's order settings
  now stand alone. New `boards/` for module boards either build can use: `carrier/` (one radio, Up + two branch ports),
  `radio3/` (three radios, one Up cable) and `led/` (LED add-on), README stubs with empty `parameters.csv`
  so far, loaded with `params.load(boards=[...])`; `kicad_lib.py` moved to `boards/lib/`.

### Simulation

- Added (2026-11-23): `rf_model/sector_model.py --deck d15|d31 [--end-plate] [--copper]` models the rev 3
  PCBs, as outlines (deck disc + pipe hole, solid core, end plate disc) or as their real copper
  (`shield_deck/pcb/out/*_copper.json`, now written by `make_pcbs.py`; hollow core of face boards).
  Four runs and their bearing comparison in `rf_model/README.md`: outline and copper agree within 0.3 dB and
  1-2 deg; the 15 mm deck gives the narrower beam and 14-15 deg median bearing error vs 14-16 at 31 mm.
- New `sim/` (2026-11-20): ngspice models of the unified power + LED board and a model of the LED
  direction ring, run by `sim/run_sim.sh`. All checks pass; a short on the strip is flagged: the
  splitter current-limits before the 2 A fuse can open, and the 5 V rail collapses.

### Gateway

Needs scanner firmware **0.5.0 or later** (protocol 3 without the sector claim; 0.6.0 for the
scanners' own ignore lists, 0.7.0 to read them back): v2 and v1 frames are dropped as bad.

- Changed (2026-11-19): `scanner_firmware` default is now `0.8.0` (scanner TX on D8; the
  gateway's RX pins are unchanged, only the XIAO end of the harness moves). 0.7.0 scanners now
  raise `FIRMWARE_OUTDATED`. Self-test regenerated (still 26 commands, 23 messages).
- Removed (2026-11-11): the sector claim check (scanner 0.5.0 has no sector): `claim` in
  `rssi` and `status`, the retained `claim` topic (deleted at connect), `SECTOR_MISMATCH`,
  `SECTOR_NOT_CONFIGURED`, `SECTOR_OK` and the `sector` command. The RX pin is the sector.
- Changed (2026-11-11): the per-sector `mismatch` binary sensor is now `wrong_chip` (the
  `expected_chip` check, the only one left); back to the expected chip raises `CHIP_OK`.
- Added (2026-11-11): scanner firmware check. `scanner_firmware` (default `0.7.0`) is the
  latest version; an older scanner raises `FIRMWARE_OUTDATED` (WARN, repeated every 10 min)
  and "Sector N firmware outdated", a newer one `FIRMWARE_NEWER`, a return to the latest
  `FIRMWARE_OK`. "Sector N firmware" text sensor and retained `<sector>/version` topic.
- Added (2026-11-11): `ignore`, the mast's default ignore list (one for all sectors, checked at
  compile time): the gateway drops RSSI and advert records from those addresses itself,
  silently; at DEBUG it logs each ignored address once per 10 s with the drop counts.
- Added (2026-11-11): scanner 0.6.0 fields published: `ignore_rules`, `ignore_saved`, `ignored`
  in `status`, `ignored` in `counters`; "Sector N ignored" sensor (adverts per second).
- Changed (2026-11-11): `ignore` / `unignore` / `ignore clear` are accepted only on `all/cmd`
  (one list for the whole mast). Self-test regenerated: firmware check, ignore list and the
  new command vectors and an ignore list record.
- Changed (2026-11-11): the gateway asks a scanner for its ignore list (`ignore list`) only once
  its status shows 0.7.0 or later; a 0.6.0 scanner would reject the request every minute.
- Fixed (2026-11-11): input from the scanners is checked before it is published. A bucket whose
  chip ID isn't 8 bytes is dropped (a bad frame; a shorter one used to be zero-padded); single
  records with an address that isn't 6 bytes, advert data over 31 bytes, a known kind that isn't
  a sub-message or an unknown kind above 63 are dropped and counted in the new `bad_records`
  (status JSON; logged at most once a minute). Unknown kinds 9-63 still go to `raw/<n>`.
  Scanner `version` and event `text` are cleaned like advert names (control characters as
  `?`, non-ASCII as `?` unless valid UTF-8).
- Fixed (2026-11-11): MQTT commands with control or non-ASCII characters or over 128
  characters are dropped, and warnings no longer repeat the rejected text (log injection).
- Fixed (2026-11-11): `tools/make_selftest.py` runs again; the self-test data is regenerated
  from it and covers the retired claim field, `ignore list`, `debug`, `TxDrops`, a short chip
  ID, malformed records and unclean text (with the firmware check and ignore list: 26 commands,
  23 messages). The firmware check compares a cleaned version the same way in both.
- Changed (2026-11-02): reads protocol 3 (protobuf `Bucket` every 200 ms, CRC + COBS) with a
  small hand-written wire-format reader (`pb_wire.h`); unknown fields are skipped and unknown
  record kinds published as hex on `<sector>/raw/<n>`. UART RX buffers 4096 bytes.
- Changed (2026-11-02): MQTT layout v3 replaces the one JSON message per sector per second:
  `<sector>/rssi` (one batched message per bucket), `<sector>/adv/<ADDR>` (Theengs-style
  advert / scan response fields), `<sector>/status`, `<sector>/counters`, mast-wide `events`
  and `security`, and retained, change-only scanner state (`online`, `chip`, `claim`, `load`,
  `flash`, `listening`, `client`, `test_image`, `active`, `payloads`, `ant`). Nothing per
  address is retained. `t` is epoch milliseconds. Topics and payloads: `gateway/README.md`.
- Added (2026-11-02): `bletracker/<mast>/online` (MQTT birth / last will), retained
  `bletracker/<mast>/info` (`"format":3`), and gateway commands on `bletracker/<mast>/cmd`:
  `reboot`, `clear`. The gateway deletes and republishes its retained topics at every MQTT
  connect.
- Added (2026-11-02): SNTP clock (`ntp_server` substitution, default `pool.ntp.org`).
- Changed (2026-11-02): the gateway no longer sets the scanner's sector. It checks each
  bucket's sector claim against its RX pin (and an optional expected chip ID): mismatches are
  SECURITY errors, mark that sector's data `suspect` and turn on a "Sector N mismatch" binary
  sensor.
- Added (2026-11-02): protobuf commands with a gateway seq and ack tracking (`CMD_OK` /
  `CMD_REJECTED`, warning after 2 s without one); `payloads`, `active`, `budget`, `intervals`
  and a manual addressed `sector` command; JSON `{"cmd": ...}` accepted.
- Added (2026-11-02): settings the scanners forget at boot (payloads, active scanning,
  intervals, budget) are YAML options the gateway keeps applied.
- Added (2026-11-02): gateway-side throttle that lowers the scanners' budget when the gateway
  can't keep up; "Gateway load" and per-sector load / lost buckets / bad frames / devices /
  mismatch / chip sensors.
- Added (2026-11-02): boot self-test against the contract's command vectors and sample buckets
  generated by `gateway/tools/make_selftest.py`; result in a "Self test" text sensor.
- Changed (2026-11-02): YAML is one `sector_scanner:` hub with a `sectors:` list.

Earlier, frame v2 (scanner firmware 0.3.0):

- Changed: reads frame v2 only (16-byte header with `chip_id`).
- Added: learns each RX pin's chip ID (`chip` in the JSON, a chip text sensor per sector) and
  sets the scanner's sector to its pin's (command 4, addressed, at most every 5 s).
- Added: one shared command TX (GPIO21) to every scanner's D7. Addressed v2 commands come from
  MQTT `bletracker/<mast>/<sector>/cmd` and `bletracker/<mast>/all/cmd` (`listen`, `flash`,
  `ant`, `reboot`). Each sector gets Home Assistant buttons for flash mode and reboot.
- Added: JSON fields `scanner_sector`, `listening`, `flash`, `client`, `test_image`.
- Changed: pins are RX GPIO17/16/18 (header 34/32/31) and TX GPIO21 (35). GPIO1 and GPIO2 are
  free now.
- Changed: Home Assistant entities come over the ESPHome API and MQTT discovery is off. MQTT
  carries only beacon data and commands.
- Changed: the `api_key` secret (used for both API and OTA) replaces `ota_key`. The `mast`
  substitution names the device.
- Changed: the config is split into `packages/bletracker-gateway.yaml` (shared by every mast)
  and a per-mast file (`example-mast.yaml`). `bletracker-gateway.yaml` is no longer a device
  config on its own.

### RF model

- Added (2026-11-12): `rf_model/`, an openEMS (FDTD) model of one sector built from
  `shield_deck/parameters.csv` (deck, core, whips at the D holes; monopole or dipole), with a
  Dockerfile that builds openEMS v0.37.0 from source. First monopole result in
  `rf_model/out/monopole/`.
- Added (2026-11-12): rubber duck (sleeve dipole) result in `rf_model/out/dipole/`, and
  `rf_model/bearing_sim.py`: bearing and range error from a pattern under BLE noise
  (results in `rf_model/out/bearing/`).
- Added (2026-11-12): `rf_model/spec_sweep.py` (idealised beams through the bearing simulation) and
  recommended antenna specs in `rf_model/README.md`.
- Added (2026-11-12): HiRO H50327 reference antenna modelled at three element depths
  (`rf_model/out/h50327_c*`, bearing in `out/bearing_h50327`: median 19-22 deg). Every run is
  now kept: `rf_model/run_all.sh` re-runs them all, each `summary.txt` starts with its command
  and date, and `rf_model/out/runs.csv` logs every run. Fixed `--out` with a relative folder.
- Added (2026-11-12): `sector_model.py --spacing` and a D-hole spacing sweep (15-34 mm,
  `rf_model/out/h50327_c65_s*`, `out/bearing_spacing`): 31 mm is within 1 deg of the best;
  keep it.
- Added (2026-11-23): mast size study. `sector_model.py` gains `--sectors N` (any N-sided core; every run
  writes `meta.json`, which `bearing_sim.py` reads), `--set NAME=VALUE` (override any `parameters.csv` value
  for one run) and `--fine`; the dipole feed depth defaults to the new `RF_FEED_DEPTH`. New `size_sweep.py`
  sweeps sectors, face size, spacing, element and end plate with every dimension from `parameters.csv` (new
  rows `RF_SECTORS`, `RF_FEED_DEPTH`, `DUCK_FEED_DEPTH`, `CHIP_STANDIN_LENGTH`; group `rf`). Results in
  `rf_model/out/size*/` and `rf_model/README.md`.

### Shield deck

- Changed (2026-11-23): two build docs for the same mast: the PCB build (`shield_deck/pcb/README.md`) and the
  hand build (`shield_deck/HAND_BUILD.md`, was `shield_deck/README.md`, which is now an index). Shared geometry
  in `shield_deck/layout.py`. Hand-build templates part way through an update to it: deck drill templates per
  duck spacing (with the acrylic plate's M4 corner holes and the on-deck parts' positions), a plain
  butt-jointed face and a formulas page printed from `layout.py`; the plate, stack, wiring, LED and unified
  board pages still show the older layout and D8 wiring (marked in `HAND_BUILD.md`).
- Added (2026-11-23): corner gusset PCB (`gusset_pcb`, 21.3 x 13.3 mm, 6 per mast with both plates bolted) that
  holds the M4 nut for each service bolt; its side tabs pass through four new 2.0 x 14.5 mm slots per face, 6 mm
  below each end edge, and stand 1 mm proud outside. `NUT_GAP` 0 -> 0.5 mm, so the nut drops in: `r_M4` 59.1 ->
  58.1 mm (both builds: the hand build's M4 corner holes move with it). Plate M4 holes 4.8 -> 5.2 mm
  (`M4_PLATE_HOLE`). M4 x 14 cap bolts with washers in the BOM. Gusset outline also as DXF. Print PDF gains a
  gusset page.
- Changed (2026-11-23): deck rev 3 service and centre clearance. M4 service bolts at the three core corners
  (r 59.1 mm, plated, 9 mm pads) on the deck and the end plate, so either plate bolts onto nuts or standoffs in
  the core corners; on the deck each bolt sits in front of a XIAO's USB-C on purpose (USB with the bolt out).
  J1 and J2 moved onto the head's and U4's corner axes, just inside the antenna ends, rows parallel to that edge,
  housings on the bottom; every XIAO's +5 V lane now runs to the ring. Pigtail angle 236 -> 248 deg (tie squares
  still square to the IPEX4 line, now asserted). The centre is clear 39.4 mm across on both sides for a 1/2 in PVC
  pipe or threaded fitting (`DECK_CENTRE_CLEAR`, checked). Corner labels moved out past the bolt pads; the USB
  warning's sign beside its text. `HOLE_M4`, `NUT_AF`, `NUT_GAP`, `NUT_PAD` moved to `common/parameters.csv`.
  The committed rev 3 RF copper runs predate this layout.
- Restored (2026-11-23): the face's centre 6.5 mm RP-SMA hole, on the face PCB (plated, 12 mm nut pad, four
  stitching vias, "OUTSIDE - DIPOLE SIDE") and the hand-build face template, for an antenna on the face (a dipole or
  the printed fin). `DIPOLE_HOLE` moved to `common/parameters.csv`. The face copper is the same as before the
  removal, so the earlier rev 3 copper runs (with the hole) are back in `rf_model/out/rev3_*_copper*` and
  `bearing_rev3`; the solid-face runs are kept in the same folders with `_solidface` added.
- Removed (2026-11-23): the face PCB's centre RP-SMA hole (face-centre dipole option); the face is now solid
  GND both sides. USB warning with a caution sign right in front of each XIAO USB-C plug and beside J2; caution
  signs on every power warning.
- Changed (2026-11-23): deck rev 3 gets the end plate's centre knockout (broken out for the pipe on a deck), so
  a d15 deck turned over can serve as the end plate (RF model: same result as the end plate PCB, which stays as
  the option). Repo URL on every silkscreen. Antenna strain relief ties moved out to 15 mm from the IPEX4 (3.3 mm
  clear of the XIAO), labelled "ANT STRAIN RELIEF TIE", with a dotted pigtail path from the IPEX4 marker.
- Changed (2026-11-23): `shield_deck/pcb/` revision 3, as specified in `REV3_PLAN.md` (KiCad 7, DRC 0 errors
  on all four boards, not yet ordered or built). The three XIAOs sit inside the core on the corner axes
  (antenna end 24 mm, USB-C out to the corners), so every net runs inside the shield, on both layers there.
  Star wiring for relay protocol 4: the 2 o'clock XIAO is the head (D10 -> J1 DATA), the other two D10 ->
  head D0 / D1, J1 CMD -> every D7. J1 is a 4-pin JST PH (5V / GND / DATA / CMD, as the carrier Up port),
  J2 a 2-pin PH footprint for 5V in; both through-hole with the housing outline on both sides. +5V is
  tracks only, with a 0.5 mm clearance DRC rule (`out/*.kicad_dru`) and the bottom pour held 2 mm back
  from +5V pads. One tie square per pigtail, square to the cable, 13 mm from the IPEX4. Round 22.2 mm pipe
  hole and three plated M3 registration holes (r 25.75 mm) replace the 62 mm opening and the bayonet
  lugs. Removed: the LED block and every LED net, the service switch (deck loop, end plate hole, silk),
  R3; warning silk now "UNPLUG POE BEFORE USB". The deck is built once per duck spacing in
  `DECK_VARIANTS`: `out/deck_d15_*` (144 mm) and `out/deck_d31_*` (146.3 mm) replace `out/deck_pcb_*`.
  C1 is left off (no room for the 8 mm footprint inside the core; open). New and retired values in
  `parameters.csv` (retired rows moved to group `retired`); the 1:1 print PDF has seven pages;
  `make_pcbs.py` also writes `pcb_preview.png`. Needs protocol 4 scanner firmware (not written yet).
- Added (2026-11-23): `shield_deck/pcb/REV3_PLAN.md` and `rev3_layout.png`, the settled spec for deck
  PCB revision 3 (not implemented yet): radios inside the core with every net inside the shield, star
  wiring with a 4-pin J1, strain-relief ties square to each pigtail, 22.2 mm round pipe hole with the
  M3s for registration, no LED block, no service switch, deck 144 / ~147 mm built for both duck
  spacings (15 and 31 mm).
- Changed (2026-11-22): `shield_deck/pcb/` revision 2 (KiCad 7, DRC 0 errors on all three boards, not
  yet ordered or built). New optional 144 mm end plate PCB across the far end of the triangle: bare GND
  both sides, the nine face slots and seam copper, a centre RP-SMA hole in a mouse-bite knockout that breaks
  out to pass the 1/2 in PVC adapter thread (clamped by a faucet lock nut), and a hole for a panel-mount
  service switch. Faces: tabs, relief notches and exposed seam copper on both ends, power warning on the
  outside. Deck: D1-D4 / JP1-JP4 removed (every 5V pin straight to the rail); service switch loop SW1 in
  series with 5V IN, shipped bridged, cut when a switch is wired in; warning now "SET SERVICE BEFORE USB";
  assembly steps in silkscreen; 62 mm opening with three bayonet lugs and the collar M3s at r 41 mm; J1 out
  to 48 mm; C1 one footprint for an 8 mm SMD or radial can, leads inside the core; J4 1 x 3 2.54 mm header
  beside the J3 pads (both 5V / DIN / GND); U1 on channel 3; slots 9.4 mm long (was 10.4); F1 Littelfuse
  0466002.NR. New `endplate` group in `parameters.csv`; `out/deck_part_clearance.csv` lists each part's
  distance to the seam strip; the 1:1 print PDF has five pages.
- Added (2026-11-21): `shield_deck/pcb/`, a parts-on-the-deck build generated with KiCad 7
  (`make_pcbs.py`, DRC 0 errors, not yet ordered or built). A 170 mm deck PCB (max 171.5 mm,
  the case interior) with the three XIAOs (castellated, hand-solder pads, USB-C at the rim), the
  power + LED circuit in SMD (74HCT125, 2 A one-time fuse, polymer tantalum), J1 (JST
  B7B-PH-K-S, through-hole, inside the core) to the ESP32 on the pipe, 5V IN and LED strip pads,
  per-module 5 V solder jumpers with optional SMA Schottky footprints, a 57 mm centre opening with
  three M3 collar holes, and nine slots that key the faces. Kept the D, P, P2 holes; dropped the C,
  core and M4 holes. Plus a 120 x 120 mm face PCB: one centre RP-SMA hole, three tabs, exposed
  seam edges. Replaces the acrylic plate, the bus / unified stripboard and the hand-cut faces for
  this build; the older files stay. Groups `pcb` and `face` in `parameters.csv`; 1:1 print check
  `pcb/out/pcb_print_1to1.pdf`. Power from PoE or USB, never both (warning on the board and in
  `pcb/README.md`).
- Added (2026-11-20): option page for a unified power + LED board (templates page 8; the design
  formulas are now page 9): one stripboard on the pipe in place of the bus board and the LED power
  board, which both stay. XIAOs fed from the splitter rail (no VBUS wire), one-time 2 A fuse on the
  strip feed, a 74HCT125 level shifter on the LED data with a 10 kohm pull-down on its input,
  all through-hole, on a BusBoard ST1 stripboard. Group `uni` in
  `parameters.csv`, layout table `UNI_*` in `make_templates.py`.
- Added (2026-11-16): option page for an LED direction ring (templates page 7, after the wiring
  diagram; the design formulas are now page 8): a second 4x4 pad board between the PoE
  splitter and the ESP32 that feeds a WS2812B strip from a fused row, with its parts list.
  The bulk capacitor is a leaded polymer can (KEMET A750EM337M1CAAE015, legs to rows 1 and 3),
  or as an option a 7343 polymer tantalum chip.
  Sizes in `shield_deck/parameters.csv` (group `led`). Wiring only: the gateway does not drive
  the strip yet.

### Docs

- Changed (2026-11-21): docs that still said the scanner's TX is D6 now say D8 (pin 9, JST 3):
  `gateway/README.md` wiring table (now with the XIAO and JST pin numbers) and sectors section,
  the gateway package's pin comments, `scanner_fw/prj.conf`, and the status in `README.md`.
- Changed (2026-11-20): gateway examples and self-test use made-up chip IDs and addresses;
  self-test regenerated (still 26 commands, 23 messages). `CLAUDE.md`: the repo is public, no
  private or home context.
- Changed (2026-11-20): example mast name `garage` replaced with `mast1` (README, example
  mast and secrets files, `bearing_sim.py` comment); examples stay generic.
- Changed (2026-11-20): open work moved to GitHub issues #1-#12 with area, owner, `decision`
  and `blocked` labels; `NEXT_STEPS.md` now only describes those conventions.
- Added (2026-11-20): `NEXT_STEPS.md`, the shared to-do list (0.8.0 rollout order, gateway,
  LED ring decisions, housekeeping); `CLAUDE.md` points to it.

- Added `SECURITY.md` (2026-11-11): how to report a vulnerability, and the gaps from the input-validation review that
  are accepted as they are (MCUboot downgrade, unauthenticated D7 commands, MQTT commands
  authorised by the broker login), why, and what would reopen them.
- READMEs match gateway v2. Notes that only applied to one PC were made general. This changelog
  was added.

## Scanner firmware

### 0.8.0 (unreleased)

- Changed (2026-11-19): gateway TX moved from D6 (pin 7, P2.08) to D8 (pin 9, P2.01) so all
  four harness wires (5V, GND, D7 RX, D8 TX) leave the XIAO from one pin row. Pin config in
  `app.overlay` (uart21 pinctrl; `spi00` disabled, D8 was its SCK). Rewire before flashing:
  a 0.8.0 board sends nothing on D6. Templates page 6 and the JST pinout updated to match.
- Fixed: the advertised 1 m power was not range-checked. Eddystone UID/URL 0 m power below
  -87 dBm wrapped when 41 was subtracted (-100 came out as +115 dBm), and any iBeacon byte was
  passed on as is (0x7F read as "none"). Values outside -100..+20 dBm at 1 m are now dropped
  (`tx_1m_dbm` left out, the advert still counted) and counted in the new
  `Counters.tx_1m_dropped` (field 16).
- Added: debug output the gateway turns on, off at every boot. `Command.debug` (field 16,
  `DebugFlag` bits, one scanner or all; text `debug tx1m on|off`, `debug off`) and
  `Status.debug` (field 20). `DEBUG_TX_1M`: a `TxDrops` record (`Record` field 8) in the
  bucket after each second with dropped 1 m powers: per address (up to 16, the rest counted
  in `omitted`) the format, the byte as advertised, what it works out to at 1 m and how many
  adverts. It uses what RSSI and payloads left of the budget, so it never trims RSSI.
- Gateway: `<sector>/counters` now includes `ignored` (field 15, missing since 0.6.0) and
  `tx_1m_dropped`. `debug` commands on `<sector>/cmd` and `all/cmd`; `TxDrops` published on
  `<sector>/debug/tx_1m`, retained state `<sector>/debug`.
- `decode_frames.py` builds the `debug` commands and shows `TxDrops` and `Status.debug`.
- Fixed: event text is printable ASCII; anything else becomes `?` (the old version in
  `VERSION_CHANGED` comes from flash and could hold any byte).
- Fixed: the console's `budget`, `chan` and `minrssi` read the whole argument as a number
  (`budget 50x` was taken as 50, `chan 38x` as 38).
- Built 2026-11-19 (commit ee0c9f0): `scanner_fw/release/scanner_fw-0.8.0-dfu.zip`. Not flashed or tested on hardware yet.

### 0.7.0 (2026-11-11)

- Added: ignore list readback. The scanner sends its whole list (`IgnoreList` record, `Record`
  field 7: each rule's address, mask, saved flag and hits, plus paused) in the next bucket
  after boot, after any change, and when asked (`Command.ignore_list`, field 15, to one
  scanner or all; text `ignore list`). It goes last in the bucket, outside the byte budget,
  so it never trims RSSI.
- Gateway: publishes each scanner's list on retained `<sector>/ignore`, asks for it when it
  hasn't seen one (e.g. after a gateway restart), and raises `IGNORE_MISMATCH` (SECURITY,
  WARN) when the online scanners' lists differ, `IGNORE_MATCH` when they agree again.
- Fixed: event text (command acks) could hold only 39 characters, so longer acks such as
  `ignore list in next bucket (to all)` were cut short. The limit is now 63; the wire format
  is unchanged.
- Flashed by USB (app only) on all three XIAOs and bench-tested on each. Readback works sent
  to one chip and to all, and the list is correct when empty, with saved and boot-only rules
  and their hits, while paused, and after a clear. The 0.6.0 ignore checks pass again. The
  list sent at boot is checked in code only: it goes out before the USB console is up.
- Image: `scanner_fw/release/scanner_fw-0.7.0-dfu.zip`.

### 0.6.0 (2026-11-11)

- Added: ignore list. Up to 32 rules, each an address plus a mask (prefix `/24`, a full mask,
  or `*` bytes). Adverts that match are dropped in the scan callback, so they never reach
  RSSI, payloads, the console or the load. Each rule is saved in flash or kept until reboot.
  Console: `ignore`, `ignore <addr>[/bits|/mask] [save]`, `ignore clear boot|saved|all`,
  `ignore off|on`, `unignore`. Gateway commands `ignore` / `unignore` / `ignore_clear`,
  accepted only when sent to all scanners (the list is mast-wide)
  (Command fields 12-14, `IgnoreRule`, `IgnoreClear`). Each change is a `SETTING_CHANGED`
  security event (Setting 3 `IGNORE_LIST`). New fields: `Status.ignore_rules` /
  `ignore_saved` / `ignored` and `Counters.ignored`.
- Changed: Zephyr's shell wildcard is off (`CONFIG_SHELL_WILDCARD=n`). It swallowed arguments
  containing `*`, so `ignore C1:7D:2B:*:*:*` never reached the command.
- Gateway: parses and sends the new command words, and (2026-11-11) publishes the new status
  and counters fields (see Gateway above).
- Flashed by USB (app only) on all three XIAOs and bench-tested on each: rules and masks,
  saved rules across reboot, gateway commands via `inject` (accepted to all, rejected to one
  chip). On the bench an unconnected D7 picks up noise that can corrupt an injected frame;
  send it again.
- Image: `scanner_fw/release/scanner_fw-0.6.0-dfu.zip`.

### 0.5.0 (2026-11-10)

- Removed: the sector claim. The scanner doesn't know its sector; the gateway RX pin its D6
  is wired to decides it. Gone: `Bucket.sector`, the `sector` command and console command,
  the `SECTOR_NOT_SET` event and the `SECTOR` setting (field numbers `reserved` in the
  schema). The saved value from 0.4.x is deleted at boot. `list csv` loses its first column.
- Changed: flash mode advertises as `bletracker-<last 6 hex digits of the chip ID>` instead
  of `bletracker-s<sector>`.
- The gateway's sector-claim check went with it (2026-11-11, see Gateway above).

### 0.4.0 (2026-11-02)

Breaking: protocol 3 replaces frame and command v2, so a gateway needs protocol 3 to read this
version or send it commands.

- Stream: one protobuf `Bucket` every 200 ms with RSSI, optional advert and scan response bytes,
  status, counters and events. Spec: `scanner_fw/PROTOCOL.md`.
- A byte budget and a throttle keep the stream inside the line, shedding payloads before RSSI.
- Commands are protobuf and acknowledged with an event. New ones: payloads, active scanning,
  intervals and budget.
- The sector is now set once at assembly (`sector 0|1|2` on the USB console) and checked by the
  gateway. A board with no saved sector now reports "not set" (255); before this version it
  showed 0, so a board that shows 0 on 0.3.x can show "not set" after updating.
- Image: `scanner_fw/release/scanner_fw-0.4.0-dfu.zip`.

### 0.3.1

- Added the `chan` console command and `tools/chan_test.py`, a bench test of primary channel
  scanning.
- No image in `scanner_fw/release/`.

### 0.3.0 (2026-10-31)

Breaking: a gateway from before this version can't read these frames, and its commands are
rejected.

- Frame v2: the header grows from 8 to 16 bytes and adds `chip_id` (the nRF FICR device ID).
- Commands v2: 13 bytes with an 8-byte `target` chip ID (all zeros = every scanner).
  v1 commands (5 bytes) are rejected as the wrong length. A sector command can't go to all
  scanners.
- Wiring: each scanner's D6 has its own gateway RX pin (that pin gives the sector), and one
  gateway TX drives every scanner's D7.
- The gateway assigns the sector (command 4); scanners need no manual sector setup.
- Image: `scanner_fw/release/scanner_fw-0.3.0-dfu.zip`.

### 0.2.4

- Flash mode opens only on a serial command (gateway `flash on` or the USB console). A normal
  boot no longer opens it. A test image after an update still opens it for 2 minutes.
- No image in `scanner_fw/release/`.

### 0.2.3 (2026-10-30)

- Image: `scanner_fw/release/scanner_fw-0.2.3-dfu.zip`.

### 0.2.2 (2026-10-30)

- No image in `scanner_fw/release/`: the zip was removed because its image was signed as
  `0.2.1+0`, not `0.2.2`.

### 0.2.1 (2026-10-30)

- Used to check MCUboot test boot, revert and confirm on hardware, updating from 0.2.0.

### 0.2.0

- Frame header flags bits 2-5: listening off, flash mode, update client connected, test image
  (not yet confirmed). A v0.1 reader ignores them.
