# M0-M1 verification

**Date:** 2026-12-04  
**Branch:** feature/hydra10-m0-m1  
**Host:** EndeavourOS, Hyprland, OpenRGB 1.1

| Check | Result |
|---|---|
| `lsusb` shows 258a:010c in Wired mode | **pass** — `Bus 001 Device 006: ID 258a:010c BY Tech Hydra 10` |
| OpenRGB lists Portronics Hydra 10 with 68 LEDs | **pass** — SDK: `devices: ['Portronics Hydra 10']`, `leds: 68`, modes `Off`/`Direct` |
| Solid red covers the board | **pass** |
| Top-row green pattern matches the physical top row | **pass** — top row green, rest off; the blue space-bar LED is the charging indicator, not a mapping error |
| Off mode turns the LEDs off | **pass** |
| Direct blue survives 30 minutes | **skipped (optional)** — user chose to skip the soak; the 60-second Direct blue keepalive passed |
| Unplug/replug accepts a new color without restarting OpenRGB | **pass** — magenta before replug, cyan after |
| Closing OpenRGB returns the keyboard to its onboard effect | **pass** |
| Plugin tab shows connection and model info | **pass** — user confirmed the `Hydra 10` tab |
| No `0x04`/`0x0A` in `plugin/src/Hydra10Protocol.cpp` | **pass** — `tests/test_safety.py` and source review |

## Notes

- OpenRGB 1.1 dynamic plugins cannot subclass `RGBController` directly because the executable does not export its typeinfo. The plugin uses the supported virtual-controller API: `CreateVirtualRGBController` plus `RGBController_Setup` callbacks.
- The plugin requires `plugin/src/hydra10_plugin.json` metadata (`Id`, `OpenRGBPluginAPIVersion`). OpenRGB skips plugins without a `MetaData` field.
- OpenRGB's `RGBControllerKeyNames.cpp` is compiled into the plugin because the `KEY_EN_*` extern strings are not exported by the executable.
- SDK verification used `openrgb --startminimized --server` and set `Server.all_controllers=true` in `~/.config/OpenRGB/OpenRGB.json`; the default SDK server exposes hardware controllers only.
- The 30-minute soak was skipped by user choice. The 60-second keepalive test exercised the 1-second resend loop 60 times. Run the soak manually later if long-idle USB behavior matters.
- No persistent keyboard configuration or firmware writes were used.
