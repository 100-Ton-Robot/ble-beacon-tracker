# nRF54L15 modules

## Why a bare module

Each sector compares RSSI from its own directional antenna. The XIAO nRF54L15 has an onboard ceramic antenna and
an RF switch next to its U.FL path. A module with only a U.FL connector and no onboard antenna gives:

1. **Possibly better isolation between sectors**: no onboard antenna to pick up signal that bypasses the
   directional antenna. Not measured or modelled yet (see the open questions in [`README.md`](README.md)).
2. **Free choice of pins**: the XIAO only brings out some of the chip's pins, which is how the 0.8.0 wiring hit
   "D8 has no UART". The UARTs only work on certain pins of the nRF54L15 itself, so pick UART pins from the chip's
   pin rules, but with a bare module all ~31 GPIO are available.
3. **No RF switch and no pigtail**: module connector straight to the antenna cable, one fewer connector pair, no
   switch loss, and the scanner's `ant int` / `ant ext` setting goes away.
4. **Smaller and cheaper, soldered flat**: nothing plugged into a carrier that can be knocked off in assembly.

What it costs: no USB (see [`PROGRAMMING.md`](PROGRAMMING.md)), our own 3.3 V regulator and support parts, a Zephyr
board definition for the new board, and a board redesign.

## Candidates with a U.FL connector

From Nordic's nRF54L15 module list and the makers' pages (2026-12-03):

| Module | Size (mm) | GPIO | Notes |
| --- | --- | --- | --- |
| **Raytac AN54LV-U15** | 6.4 x 8.4 x 1.5 | 32 | Preferred. Very small LGA. Rated -40 to +85 degC (the other AN54LV variants go to 105 degC) |
| Raytac AN54LQ-U15 | 9.5 x 14 x 2.05 | 31 | Larger Raytac part |
| Fanstel BM15E | 10 x 14 x 2.0 | 32 | From about USD 4.26 in small quantities |
| MinewSemi ME54BS03 | | | U.FL version of the ME54BS12 |
| MinewSemi ME54BS0A | | | Built-in PA/LNA; the LNA could help with weak, distant beacons (not checked) |
| Ezurio BL54L15 (453-00044) | 10 x 14 x 1.6 | 31 | Sources disagree on MHF4 connector vs RF pad: check before choosing |

Not considered: one radio switching between three antennas with an RF switch. Beacons advertise at random times,
so the three sectors would never measure the same packet, and the bearing needs that.

## Raytac AN54LV-U15

From Raytac's AN54LV datasheet (v1.1, 2026-07-08):

- **LGA**: pads under the module, so not hand-solderable with an iron. Have the fab assemble it (JLCPCB, PCBWay),
  or use paste, a stencil and a hot plate / hot air, then check every pin electrically.
- **32 MHz crystal and DECD capacitor are inside** the module.
- **32.768 kHz crystal is not**: add it and its two capacitors on XL1 / XL2. The nRF Connect SDK expects it by
  default. Without it, switch the firmware to the internal RC oscillator (Raytac's reference marks X2 / C12 / C13
  as removable then).
- **DC/DC inductor is not inside**: without the inductor on DCC the chip stays in LDO mode. Fine on mains power;
  the value is in the datasheet's reference schematic.
- **U.FL**: leave room for the pigtail to bend and anchor the cable. U.FL is rated for very few mating cycles.

Our board adds: a 3.3 V regulator from the 5 V cable, decoupling, the SWD connection (see
[`PROGRAMMING.md`](PROGRAMMING.md) and [`GATEWAY_SWD.md`](GATEWAY_SWD.md)) and the UART pins.

## Dev kit

Raytac sells demo boards (they call them DB) for the AN54LV:

| Board | Module |
| --- | --- |
| AN54LV-DB-15 | AN54LV-15, chip antenna |
| **AN54LV-DB-U15** | **AN54LV-U15, U.FL**: the one to buy |
| AN54LV-DB-K15 | AN54LV-K15, antenna pin |

- **Zephyr supports it upstream**: board `raytac_an54lv_db_15`, target `raytac_an54lv_db_15/nrf54l15/cpuapp`. Copy
  this board definition for our own board, not `nrf54l15dk`: it already matches the module, so mainly the pins
  change.
- **No probe on the board**: Raytac's manual programs it from an nRF54L15-DK's Debug out with an IDC ribbon cable to
  the board's SWD connector (J1 or J9).
- It can run the scanner firmware before our own board exists, and its schematic (if published) is the reference
  layout.

## Sources

- Nordic, nRF54L15 modules: https://www.nordicsemi.com/Products/nRF54L15/Modules
- Raytac AN54LV series datasheet: https://www.raytac.com/download/index.php?index_id=83
- Raytac nRF54L15 dev kit (U.FL): https://www.raytac.com/product/ins.php?index_id=184
- Raytac AN54LV-DB-15 user manual: https://www.raytac.com/news/ins.php?index_id=217
- Zephyr, AN54LV-DB-15: https://docs.zephyrproject.org/latest/boards/raytac/an54lv_db_15/doc/index.html
- Fanstel BM15E: https://www.fanstel.com/buy1/bm832a-p-nrf52810-ble-53-module-supports-apprptect-ljt8a-mmym9
- MinewSemi nRF54L15 modules: https://store.minewsemi.com/product-category/bluetooth-modules/chip-type/nordic-nrf54l15/
- Ezurio BL54L15 datasheet: https://connectivity-staging.s3.us-east-2.amazonaws.com/2024-12/EZ-DS-BL54L15_v1_1.pdf
