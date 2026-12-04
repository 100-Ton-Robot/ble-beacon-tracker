# Flashing the radios from the gateway

## Options considered for a three-radio board

| Option | What it is | Verdict |
| --- | --- | --- |
| USB for power only | SWD pads per radio, first flash with the DK, updates over BLE | Least hardware; recovery from a broken MCUboot needs the box open |
| One USB debug chip + SWD switch | An RP2040 running Raspberry Pi's `debugprobe` (CMSIS-DAP) and an analog switch routing SWD to radio 1, 2 or 3 | Works for bench use, but extra parts (RP2040, flash, 12 MHz crystal, regulator, switch, USB-C) |
| USB hub + three probe chips | Like three XIAOs on one board | Overkill: radios are never flashed all at once |
| MCUboot serial recovery over UART | The gateway sends images over the existing UART | No new hardware, but with relay protocol 4 only the head radio has a UART to the gateway, and it can't recover a broken MCUboot |
| RP2040 as the gateway | PIO for three UARTs and three SWD ports | Rejected: no network; ESPHome on the RP2040 lacks Ethernet as far as we know, so the gateway (HA API, encrypted OTA, MQTT over TLS, `sector_scanner`) would be rewritten |
| **ESP32-S3 gateway as the flasher** | The gateway drives SWD from spare GPIOs | Proposed |

## ESP32-S3 as the flasher

**UART**: the gateway uses all three hardware UARTs today; with relay protocol 4 it needs one (the head radio), which
frees GPIO16 and GPIO18.

**SWD**: driven in software from ordinary GPIOs (bit-banged). SWD is a simple two-wire protocol; an image of a few
hundred KB flashes in seconds to tens of seconds, fine for occasional recovery.

**Pins**: at least one shared SWCLK plus one SWDIO per radio (4 pins); a reset line per radio makes 7, but reset can
also go over SWD. Candidates from the gateway's free list
([`gateway/README.md`](../../gateway/README.md)): GPIO2, 8, 15, 38-42, 47, 48, plus 16 and 18 once protocol 4 is in.
GPIO1 is kept for the LED ring. Still to check: which of these the Waveshare ESP32-S3-ETH brings out to its header.

**Cable**: the radio board's gateway cable grows from 4 wires (5V, GND, DATA, CMD) to about 8 (plus 3 with resets).
This needs a radio board revision either way.

## Flasher component (ESPHome)

A flasher, not a full debugger:

1. Drive SWD from the GPIOs (one radio at a time).
2. Halt the core and write the nRF54L15's RRAM: `0x5004b500` is the RRAM controller's CONFIG register, `0x1` enables
   writes (as in [`scanner_fw/support/scanner-load.tcl`](../../scanner_fw/support/scanner-load.tcl)).
3. Fetch the image over HTTP and write it as it streams in, then verify it.
4. A full erase (through the chip's control access port) to recover a locked radio or one with a broken MCUboot.
5. Triggered by a gateway command; results reported like the other gateway events.

Estimated size: similar to `sector_scanner`. Open-source CMSIS-DAP firmware for the ESP32 exists, but merging it
into ESPHome is more work than a flasher needs.

Why SWD over MCUboot serial recovery: SWD reaches every radio, not only the head, and works when MCUboot itself is
broken.

## Security

Decided: **no gate** (no physical enable jumper, no image hash pinned in YAML). Physical access always wins. The
gateway is reachable over the network, so the accepted risk is that whoever controls the gateway can rewrite any
radio, MCUboot and its signing key check included. This goes into `SECURITY.md` as an accepted risk when the
component exists.
