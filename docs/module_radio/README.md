# Module radio and gateway SWD flashing (design notes)

Notes for a later radio board revision: replace the Seeed XIAO nRF54L15 with a bare nRF54L15 module soldered to
our own board, and let the ESP32-S3 gateway flash and recover the radios over SWD. Nothing here is built yet; these
are the findings and decisions so far (2026-12-03).

| File | What it covers |
| --- | --- |
| [`MODULES.md`](MODULES.md) | Why a bare module, the U.FL module candidates, the Raytac AN54LV-U15 and its dev kit |
| [`PROGRAMMING.md`](PROGRAMMING.md) | How the XIAO is programmed today, how a bare module is programmed, the probe, cable and header |
| [`GATEWAY_SWD.md`](GATEWAY_SWD.md) | One USB vs no USB, the RP2040 idea, and the ESP32-S3 gateway as the SWD flasher |

## Status of each point

**Decided**

- Remote reflashing is **not gated** for security: anyone with physical access wins anyway. When the flasher
  exists, `SECURITY.md` gets an accepted-risk entry saying so (the gateway is reachable over the network, so the
  accepted risk is a remote reflash, not only a physical one).

**Proposed, not yet decided**

- Keep the XIAO boards until bearing from RSSI is shown to work; move to a module on the next radio board revision
  (radio3 rev 2).
- Module: Raytac AN54LV-U15 (U.FL). Fanstel BM15E and Raytac AN54LQ-U15 are the alternatives.
- Probe: an nRF54L15-DK, used through its Debug out header; no separate J-Link.
- No RP2040 and no USB debug chip on the radio board: the ESP32-S3 gateway drives SWD from its spare GPIOs.
- radio3 rev 2 carries each radio's SWDIO, one shared SWCLK and GND (optionally a reset per radio) to the gateway
  connector.
- Gateway: a new ESPHome flasher component (see [`GATEWAY_SWD.md`](GATEWAY_SWD.md)).

## Open questions

- Which of the free ESP32-S3 GPIOs the Waveshare ESP32-S3-ETH actually brings out to its header.
- Per-radio reset lines, or reset over SWD only.
- Fit the DC/DC inductor on the module board or run the module in LDO mode.
- Whether the module's lack of an onboard antenna really improves isolation between sectors. Expected, not shown:
  run `rf_model/` with and without leakage from an onboard antenna before committing to the change.
- Whether Raytac publishes the AN54LV-DB-U15 schematic to use as the reference layout.
