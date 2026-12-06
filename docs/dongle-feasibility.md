# 2.4 GHz dongle feasibility

Status: **not viable for per-key RGB or music sync**. The dongle exposes no
full LED channel; only the keyboard's onboard modes are available in wireless
mode.

Probed on 2026-12-06 with the dongle (`3554:fa09`, "Compx Hydra 10")
connected and the keyboard in 2.4 GHz mode.

## What the dongle exposes

| Interface | Report | Size | Direction | Purpose |
| --- | --- | --- | --- | --- |
| 0 | 0x05 | 1 | Input | Consumer control |
| 0 | 0x03 | 1 | Input | System control |
| 0 | 0x04 | 20 | Input | Keyboard bitmap (0xA0 bits) |
| 0 | 0x07 | 6 | Input | Mouse buttons, X/Y, wheel |
| 0 | 0x06 | 7 | Input | Vendor consumer report |
| 1 | 0x13 | 19 | Input | Vendor channel (echo/status) |
| 1 | 0x05 | 1 | Input | Consumer control |
| 1 | 0x03 | 1 | Input | System control |
| 1 | 0x04 | 20 | Input | Keyboard bitmap |
| 1 | 0x07 | 6 | Input | Mouse report |
| 1 | 0x06 | 7 | Output | Vendor feature report (7 bytes) |

The largest vendor channel is 19 bytes. A wired direct-LED frame is 520 bytes
(126 RGB slots, 68 used). Even before protocol work, there is not enough
bandwidth in any dongle report to carry a per-key frame.

## Vendor channel behavior

- Feature report `0x06` on interface 1 is stable at
  `06 00 02 64 64 64 99 10` while idle.
- Report `0x13` echoes the write payload and appends a checksum (sum of the
  preceding bytes). Sending `13 01 AA BB CC ...` returns the same bytes plus
  `0x45`. All tested opcodes (`0x01`–`0x04`, `0x82`) echo back; `0x00`, `0x08`,
  `0x88`, and `0x99` get no reply.
- A wired-style `0x82` info query returns only `06 82 02 64 64 64 99 10`,
  not the 520-byte identity payload. Interface 0 returns no feature response
  at all.
- Input reports on interface 1 stayed silent during the probe.

The echo and checksum suggest a firmware command parser exists, but no
readable state and no LED payload channel were found.

## Prior art

- The community SignalRGB plugin for the Hydra 10 targets wired
  `258A:010C` only and states the device "can't detect it over Bluetooth or
  the 2.4GHz dongle"; its README asks for a PR if anyone gets the dongle
  working.
- OpenRGB's SinoWealth 10C driver registers `258A:010C`, interface 1, usage
  page `0xFF00`, and a 520-byte feature report. The dongle is a different
  vendor (`3554`) with different report sizes, so that driver cannot bind to
  it.
- The Compx dongle family (`25a7:fa07` and similar) is documented by other
  reverse-engineering projects as HID-only for input, with no RGB channel.

## What still works over 2.4 GHz

- Typing and all key functions.
- The keyboard's 20 onboard lighting modes, brightness, and speed through the
  Fn shortcuts.
- Battery and connection status through the standard HID reports.

## Options considered

1. **Keep wired for effects.** Recommended. All existing effects, the bundled
   companion, and the OpenRGB Effects Plugin already work this way.
2. **Onboard-mode sync over the dongle.** Would require reverse-engineering a
   firmware command set with no public documentation. Each candidate command
   risks leaving the keyboard in an unknown state, and the 7-byte channel has
   no room for a mode-plus-color payload. Not worth the risk without a
   captured vendor tool.
3. **Bluetooth.** Even less promising: no vendor interface, no feature
   reports, no command channel.

## Recommendation

Treat 2.4 GHz and Bluetooth as typing-only modes. Per-key effects and music
sync stay wired. If a Windows vendor utility for the dongle ever surfaces,
capture its USB traffic first; that would be the only responsible basis for a
wireless lighting implementation.
