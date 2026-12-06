# Wireless feasibility (2.4 GHz dongle + Bluetooth)

Status: **no per-key RGB or music sync over either wireless mode**. Both
transports expose a vendor channel far too small for a per-key frame, and
neither reports or accepts onboard lighting state.

## Bluetooth

Probed on 2026-12-06 by pairing the keyboard (`Hydra 10 5.3`,
`EC:1F:F4:02:D3:70`, random address) and reading its HID report descriptor and
vendor reports. Pairing was required to open the HID node; no writes were sent.

The Bluetooth HID descriptor exposes report `0x13` (usage page `0xFF02`,
19 data bytes) as **input and output**. The dongle exposes the same report as
output only.

A 20-second passive capture produced 29 identical reports, roughly every
0.7 s:

```
13 0a 01 00 04 07 00 00 00 00 00 00 00 00 00 00 00 00 00 29
```

- `0x29` is the checksum (sum of the preceding bytes), consistent with the
  dongle's `0x13` echo behavior.
- Pressing the onboard lighting shortcut (`Fn + Shift`) produced **no change**
  in the payload, so the channel does not report the active mode.

Bluetooth therefore offers no readable lighting state and no documented
command. Even if it did, 19 bytes cannot carry a 519-byte per-key frame.

## 2.4 GHz dongle

Probed on 2026-12-06 with the dongle (`3554:fa09`, "Compx Hydra 10")
connected and the keyboard in 2.4 GHz mode.

> Probe honesty note: the first pass was not fully read-only. Writes of a
> zeroed `0x06` output report, a wired-style `0x82` query, and 19-byte `0x13`
> commands were sent. The keyboard switched to a static WASD/arrow/Esc
> lighting state, which `Fn + Shift` reverted. Treat `0x06` as a live output
> report, not a safe read channel.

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
  `06 00 02 64 64 64 99 10` while idle. It accepted a zeroed write and the
  keyboard's lighting state changed, so `0x06` is a live output report and
  must be treated as write-only/stateful.
- Report `0x13` echoes the write payload and appends a checksum (sum of the
  preceding bytes). Sending `13 01 AA BB CC ...` returns the same bytes plus
  `0x45`. All tested opcodes (`0x01`–`0x04`, `0x82`) echo back; `0x00`, `0x08`,
  `0x88`, and `0x99` get no reply.
- A wired-style `0x82` info query returns only `06 82 02 64 64 64 99 10`,
  not the 520-byte identity payload. Interface 0 returns no feature response
  at all.
- Input reports on interface 1 stayed silent during the probe.

The `0x13` echo and checksum show a command parser exists. The `0x06` write
demonstrates that the dongle can change onboard lighting state, even though it
cannot carry a per-key frame. Which `0x06` values select which onboard mode is
not yet known.

## Safety for any future probe

- `0x06` is a live output report on interface 1, not a read-only channel.
- Keep `Fn + Shift` ready; it restored the lighting after the accidental write.
- Do not batch writes. Change one byte, observe, revert.
- Do not probe while the keyboard is the only input device.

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
- On this unit, **Fn + Shift** cycles the onboard patterns (community reviews
  list Fn + \\ and Fn + Enter; trust the keyboard over the reviews).
- Battery and connection status through the standard HID reports.

## Options considered

1. **Keep wired for effects.** Recommended. All existing effects, the bundled
   companion, and the OpenRGB Effects Plugin already work this way.
2. **Onboard-mode control over the dongle.** The `0x06` write did change the
   lighting, so this is a real, if narrow, possibility. Reverse-engineering it
   needs a deliberate write-probe that captures each `0x06` value's visible
   result. Each probe must be reversible with `Fn + Shift`, and the keyboard
   should be watched the whole time. Not worth doing casually.
3. **Onboard-mode control over Bluetooth.** The channel is bidirectional but
   carried a constant heartbeat and never reported the mode. No command set is
   documented. Possible in principle, unproven in practice.
4. **Wireless keyboard config.** The keyboard has no vendor utility and no
   firmware updater, so there is no ground truth to capture.
4. **Onboard-mode control over the dongle.** The `0x06` write did change the
   lighting, so this is the more promising wireless path. It needs a deliberate
   write-probe that captures each `0x06` value's visible result. Each probe must
   be reversible with `Fn + Shift`, and the keyboard should be watched the whole
   time.

## Recommendation

Treat 2.4 GHz and Bluetooth as typing-only modes for per-key effects and music
sync. Per-key effects stay wired.

If onboard-mode control is worth pursuing, run a separate, explicitly approved
write-probe: one `0x06` byte pattern per step, record the resulting mode, and
revert with `Fn + Shift` after each. Never batch writes, and never probe while
the keyboard is the only input device.
