# Programming a module radio

## How the XIAO is programmed today

The XIAO nRF54L15 has no separate header because it carries its own probe:

- A **SAMD11** behind the USB-C port runs CMSIS-DAP firmware (an open standard for debug probes) and drives the
  nRF54L15's SWD lines on the board. `west flash` reaches it through OpenOCD (see
  [`scanner_fw/README.md`](../../scanner_fw/README.md), including the fix for the board's own OpenOCD load).
- The same USB is the **serial console**: the SAMD11 also shows up as a USB serial port.
- There are **SWD pads on the bottom**: a J-Link on them also works (`west flash --runner jlink`).

## A bare module

The nRF54L15 has no USB of its own, and a module has no SAMD11. So:

- **First flash over SWD** from an external probe: MCUboot plus the app, with `west flash` or
  `nrfutil device program`.
- **After that**, the signed updates over BLE work as now; SWD is only for the first flash and recovery.
- **Console**: a UART header and a USB-serial adapter (or the probe's serial port) on a test board.
- Check before locking a board down: some debug settings block SWD access until the chip is fully erased.

## Probe

| Option | Price (USD, 2026-12-03) | Notes |
| --- | --- | --- |
| **nRF54L15-DK** | about 37-39 | Preferred. Built-in J-Link that programs other boards through its Debug out header; also a reference nRF54L15 to test firmware on |
| J-Link EDU Mini | 76 (SEGGER US store) | Non-commercial licence; a probe only |
| J-Link BASE | about 400 (unconfirmed) | Commercial licence; not needed |

The DK's probe switches to the external board only when that board is powered: it senses the target's voltage on
the VTref pin of the 10-pin header. Power the target before connecting, or the DK programs its own chip.

## Cable and header

- **Cable**: 10-pin, 2 x 5, 1.27 mm pitch IDC ribbon, socket to socket (the Arm Cortex Debug / SWD cable), for
  example Adafruit 1675, about USD 3. Prefer a keyed one; pin 1 is marked on both ends. It may not come with the DK.
- **On the board**, one of:
  - **10-pin 1.27 mm Cortex Debug header** (shrouded, so the cable can't go in backwards): simplest, plugs straight
    into the DK. Use it on the test board.
  - **Tag-Connect TC2030** pads: no part to place and no height; needs the TC2030-CTX cable (10-pin Cortex end), a
    one-time cost. Suits production boards.
  - Bare 0.1 in pads: cheapest, fiddly.
- With the gateway as the flasher ([`GATEWAY_SWD.md`](GATEWAY_SWD.md)) the SWD lines also go to the gateway
  connector; a bench header or pads are still useful for the first flash and for debugging.

## Sources

- nRF54L15-DK: https://www.arrow.com/en/products/nrf54l15-dk/nordic-semiconductor.html
- J-Link EDU Mini: https://shop-us.segger.com/product/j-link-edu-mini-8-08-91/
