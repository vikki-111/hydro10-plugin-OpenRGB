# Hydra 10 Control Center — Design

**Date:** 2026-12-04  
**Status:** Draft for review  
**Target:** Portronics Hydra 10 (POR-1607 / POR-1880 / POR-1881), wired and wireless

> **Scope update (2026-12-04):** The current milestone is **effects-first**. Keyd remapping, layer editing, layer indicators, and keyd diagnostics are **deferred indefinitely**. The first deliverable is the effects engine with a **spectrum + beat music visualizer**, plus static/animated/reactive effects, profiles, and a CLI/daemon. The keyd section is retained as future reference only.

## 1. Summary

Build a Linux-native control center for the Portronics Hydra 10, a 68-key tri-mode mechanical keyboard with no official configuration software.

The product has two parts:

1. **OpenRGB plugin** — a dynamic OpenRGB 1.1 plugin that controls the keyboard's per-key RGB over wired USB.
2. **Companion application** — a Python daemon and CLI (TUI later) that provides per-key effects, music sync, profiles, audio/screen integrations, diagnostics, and optional Waybar integration.

Per-key RGB requires wired USB-C. Keyd remapping is deferred; the current focus is effects and music sync.

## 2. Background

### 2.1 Hardware

| Item | Detail |
|---|---|
| Model | Portronics Hydra 10 (POR-1607, POR-1880, POR-1881) |
| Layout | 68 keys, 65%, ANSI, arrows and nav column |
| Switches | Jixian mechanical, red/brown/blue; not advertised as hot-swap |
| Connectivity | Bluetooth 5.0 (3 devices), 2.4 GHz dongle, USB-C wired |
| Battery | 1000 mAh |
| Lighting | 20 onboard RGB modes, 16.8 million colors, individually addressable LEDs |
| Official software | None: no macros, per-key configuration, firmware updater, or SDK |

### 2.2 USB identity

| Mode | USB ID | Behavior |
|---|---|---|
| 2.4 GHz dongle | `3554:fa09` ("Compx Hydra 10") | Standard HID keyboard, consumer/system controls, 7-byte vendor feature report |
| Wired | `258a:010c` ("BY Tech Hydra 10") | Standard HID keyboard plus vendor interface |
| Bluetooth | Discovered at runtime | Standard HID keyboard; no vendor interface |

The wired vendor interface exposes Usage Page `0xFF00`, Report ID 6, with a 7-byte input report and a 519-byte feature report (520 bytes including the report ID). This matches the SinoWealth 10C protocol used by other budget mechanical keyboards.

### 2.3 Protocol prior art

Two community projects document the protocol:

- **SignalRGB plugin** by MRtojisan for the Portronics Hydra 10 (`258a:010c`). It defines the 68-key layout, the sparse vendor LED indices (up to 95), and the direct-LED feature packet.
- **OpenRGB Sinowealth 10C driver** (`Controllers/SinowealthController/SinowealthKeyboard10cController/`). It implements the same direct-LED command and a 1-second keepalive for keyboards that leave direct mode without a steady packet stream.

Direct-LED packet format:

```
06 08 00 00 01 00 7A 01  <RGB data>  <zero padding to 520 bytes>
```

- Report ID: `0x06`
- Command: `0x08` (direct LED update)
- Address bytes: `00 00 01 00` (main config region)
- Length: `0x017A` (378 bytes = 126 RGB slots)
- RGB data starts at byte 8; each key writes to `8 + vendor_led_index * 3`
- The packet is sent as a 520-byte HID feature report

The keyboard uses sparse vendor LED indices. The 68 keys map to indices up to 95. The direct-LED buffer reserves 126 RGB slots; the 68 keys occupy 68 of the first 96 slots, and the rest stay zero. A keepalive frame every second keeps the keyboard in direct mode.

### 2.4 Host environment

| Item | Detail |
|---|---|
| OS | EndeavourOS (Arch-based), Hyprland 0.56 with Lua config, Waybar |
| Python | 3.14.10 with `uv` |
| Qt | Qt 6.12 with qmake6, g++ 16, ninja |
| HID | `hidapi` 0.15 installed |
| Status | OpenRGB 1.1 installed; keyd not used; Python `hidapi`, `textual`, and `evdev` added on demand |
| Display | Wayland; companion effects run over the OpenRGB SDK |

## 3. Goals and non-goals

### Goals

- Per-key RGB effects on wired USB: static canvas, reactive typing, animated presets, **spectrum + beat music sync**, screen/wallpaper sync, and app/game profiles.
- A daemon and CLI first, with a TUI follow-up, profiles, and actionable diagnostics.
- Optional Waybar status, matching the existing Catppuccin Mocha desktop.
- No keyboard config or firmware writes. Control is volatile and recoverable.
- Local-only audio and screen capture, with documented privacy and optional extras.

### Non-goals

- Flashing QMK, SonixQMK, or any custom firmware.
- Writing persistent keyboard configuration (`0x04`, `0x0A`) in v1.
- Per-key RGB over Bluetooth or the 2.4 GHz dongle.
- Windows or macOS support.
- Hardware mods (hot-swap sockets, switch replacement, case foam).
- keyd remapping, layer editing, layer indicators, and keyd diagnostics (deferred indefinitely).
- Per-app key mappings; app rules switch RGB profiles only.

## 4. Architecture

```
┌──────────────────────────────────┐
│ OpenRGB 1.1 (Qt6)                │
│  └─ hydra10 plugin (.so)         │
│      ├─ HID discovery            │
│      ├─ 68-key layout            │
│      └─ direct LED frames        │
└───────────────┬──────────────────┘
                │ USB HID 258a:010c (wired)
         ┌──────▼──────┐
         │  Hydra 10   │
         └──────▲──────┘
                │ OpenRGB SDK :6742
┌───────────────┴──────────────────┐
│ hydra10d (Python user daemon)    │
│  ├─ effect engine (20–30 FPS)    │
│  ├─ profiles / app rules         │
│  ├─ evdev / Hyprland / audio     │
│  └─ status socket                │
└───────────────┬──────────────────┘
      ┌─────────┴─────────┐
┌─────▼──────┐    ┌───────▼───────┐
│ hydra10 CLI  │    │ hydra10 TUI     │
│ + Waybar   │    │ (Textual)     │
└────────────┘    └───────────────┘
```

### 4.1 Responsibility boundaries

- **OpenRGB plugin:** owns the HID device, layout, and direct-LED frames. It is the only component that writes to the keyboard.
- **`hydra10d`:** owns effects, profiles, audio/screen integrations, and diagnostics. It talks to OpenRGB over the SDK and never opens the keyboard's vendor interface for writes.
- **CLI/TUI/Waybar:** presentation clients. They talk to the daemon over a Unix socket. Keyd remapping is out of scope for this milestone.
- **Audio/screen sources:** local-only optional extras. The daemon reads the PipeWire monitor and samples the wallpaper or screen; nothing leaves the machine.

### 4.2 Connection modes

| Mode | Per-key RGB | Onboard RGB | Diagnostics |
|---|---|---|---|
| Wired | Yes, through plugin | Yes | Full |
| 2.4 GHz dongle | No | 20 onboard modes | Limited |
| Bluetooth | No | 20 onboard modes | Limited |

The UI states the limitation instead of failing silently. Per-key RGB commands in wireless modes produce an actionable message: connect the USB-C cable and switch to Wired mode.

## 5. OpenRGB plugin

### 5.1 Delivery

A dynamic OpenRGB plugin built against OpenRGB 1.1, plugin API version 5. It installs into `$XDG_CONFIG_HOME/OpenRGB/plugins/` (normally `~/.config/OpenRGB/plugins/`). OpenRGB does not need to be rebuilt or forked.

### 5.2 Detection

- Enumerate HID devices for VID `0x258A`, PID `0x010C`.
- Match the product string `Hydra 10`.
- Select the vendor interface: interface 1, Usage Page `0xFF00`, Report ID 6, 520-byte feature report.
- If the product string is unavailable, fall back to VID/PID plus the vendor interface signature.
- Query model information with the read-only command `0x82` and show the raw response in the plugin tab; display a firmware field only if one is identifiable. Detection does not require a specific model ID; this keeps other manufacturing batches working.
- A 2-second timer retries detection when the keyboard is absent at startup.

### 5.3 Controller

- Name: `Portronics Hydra 10`
- Type: keyboard
- 68 LEDs in a 15×5 matrix.
- Layout source: `layout/hydra10.json`, generated into a C++ header at build time.
- OpenRGB exposes the LEDs in physical key order. The controller translates that order to the keyboard's sparse vendor LED indices.
- Modes:
  - `Direct`: per-LED colors.
  - `Off`: send a zero frame.
- `DeviceUpdateLEDs` builds one 520-byte feature report:

```
byte 0      = 0x06   report ID
byte 1      = 0x08   direct LED command
byte 2..3   = 0x0000
byte 4      = 0x01
byte 5      = 0x00
byte 6..7   = 0x017A length (378 bytes)
byte 8..    = RGB data at 8 + vendor_led_index*3
remainder   = 0x00
```

- The controller keeps a 126-slot RGB buffer. It writes the 68 key colors at their vendor indices (maximum 95), leaves the remaining slots zero, and sends the full 520-byte report.
- A keepalive thread re-sends the last frame every second while in Direct mode. The thread sleeps in 500 ms intervals and checks whether the last update is older than one second.
- `DeviceUpdateSingleLED` and `DeviceUpdateZoneLEDs` send a full frame. A full frame is small and avoids partial-update edge cases.

### 5.4 Reconnect

- A failed feature-report write closes and reopens the HID handle.
- The plugin timer registers the controller when the keyboard appears after OpenRGB has started.
- On unplug, the controller remains registered but reports a disconnected state; it reopens on the next successful scan.
- The plugin never registers duplicate controllers.

### 5.5 Plugin tab

A settings tab labeled `Hydra 10` shows:

- Connection status and USB path.
- Model/firmware response (hex; raw when unidentified).
- LED count and active mode.
- A `Rescan` button.
- A note that per-key control requires wired USB-C.

### 5.6 Build and install

- `plugin/` contains a qmake6 project and a `build.sh`.
- `OPENRGB_SRC` points at an OpenRGB 1.1 source tree for headers and `nlohmann/json`.
- Link Qt6 Core, Gui, Widgets, and `hidapi-hidraw`.
- A layout generator turns `layout/hydra10.json` into a C++ header.
- Output: `libhydra10plugin.so`.
- Install: copy to `~/.config/OpenRGB/plugins/`, restart OpenRGB.
- License: GPL-2.0-or-later, required by the OpenRGB plugin API.

### 5.7 Safety

- The plugin only sends the volatile direct-LED command `0x08` and the read-only info command `0x82`.
- It never sends `0x04` (config write) or `0x0A` (color-table write).
- It never flashes firmware.
- If a feature report fails, it stops sending and retries the connection. It does not fall back to config writes.
- The plugin is the sole HID writer. The companion's probe refuses to open the vendor interface while the plugin is actively driving it; read-only probing is allowed after RGB control stops.

### 5.8 Verification

- OpenRGB lists `Portronics Hydra 10` with 68 LEDs.
- A solid color covers the whole board.
- A per-key row pattern matches the physical layout.
- The keyboard stays in direct mode for at least 30 minutes.
- Unplug/replug recovers without restarting OpenRGB.
- Closing OpenRGB eventually returns the keyboard to its onboard effect.

### 5.9 Upstream path

After hardware proof, add the Hydra 10 to OpenRGB's built-in Sinowealth 10C driver as a detector with a 65% layout. The dynamic plugin remains the development vehicle; upstreaming is optional and separate from v1.

## 6. Companion runtime

### 6.1 Package layout

```
src/hydra10/
  sdk.py            OpenRGB SDK transport (device discovery, colors)
  daemon.py         effect loop, status socket, reconnect
  effects/          static, reactive, animated, audio, screen
  profiles/         TOML schema and store
  integrations/     evdev, Hyprland, PipeWire, wallpaper
  layout.py         loads layout/hydra10.json
  config.py         paths, permissions, state
```

### 6.2 Daemon

`hydra10d` runs as a systemd user service. It has no root privileges.

- Connects to OpenRGB's SDK at `127.0.0.1:6742`.
- Selects the device named `Portronics Hydra 10`.
- Reconnects every two seconds if OpenRGB restarts.
- Reports `waiting for OpenRGB` when the SDK is unavailable.
- Runs the effect loop at 20–30 FPS.
- Listens on `$XDG_RUNTIME_DIR/hydra10/sock` for JSON commands:
  - `status`
  - `set_profile`
  - `set_effect`
  - `set_brightness`
  - `set_key_color`
  - `reload`
  - `quit`
- Uses separate threads for evdev, Hyprland events, audio capture, and the socket. Shared state is locked.
- On shutdown, stops the loop and leaves the plugin's last frame in place.

### 6.3 OpenRGB SDK transport

- Use `openrgb-python` behind an `OpenRGBTransport` interface.
- If Python 3.14 compatibility fails, replace it with a minimal SDK client that implements controller count, controller data, update LEDs, and profile load/save.
- Device selection is by name, not index.
- Only one component (the daemon) owns the SDK connection. CLI one-shots connect, act, and disconnect when the daemon is not running.

### 6.4 Profiles

Profiles are TOML files under `~/.config/hydra10/`.

```toml
[device]
name = "Portronics Hydra 10"

[profiles.catppuccin]
effect = "static"
brightness = 1.0

[profiles.catppuccin.keys]
Esc = "#f5e0dc"
A   = "#cba6f7"

[profiles.rainbow]
effect = "rainbow"
speed = 1.0

[[app_rules]]
match_class = "cs2"
profile = "catppuccin"
```

- The schema is versioned.
- Invalid profiles produce a path and field error, not a stack trace.
- The active profile and effect live in `~/.local/state/hydra10/state.json`.
- Effect profiles live beside RGB profiles. App rules switch RGB profiles; key remapping is out of scope.

### 6.5 Effects

All effects render a 68-color frame, then apply global brightness.

- **Static canvas:** per-key colors, edited in the TUI on a 15×5 grid.
- **Reactive typing:** read evdev events for the keyboard, light the pressed key, fade or ripple to neighbors. Disabled with a warning when `/dev/input` access is missing.
- **Animated presets:** rainbow, wave, breathing, color cycle. Parameters: speed, brightness, direction.
- **Audio visualizer:** capture the PipeWire monitor with `parec` or `pw-record`, compute an FFT with NumPy, map frequency bands to rows/columns, and detect beats with spectral flux/energy. `cava` is a fallback source. Configurable sensitivity, smoothing, attack/decay, and palette. The first music mode is spectrum + beat.
- **Screen/wallpaper sync:** sample `grim` output or the Hyprpaper image with Pillow and map regions onto the keyboard. Local only; documented privacy note.
- **App/game profiles:** consume Hyprland `socket2` events, with `hyprctl activewindow` polling as a fallback. Match window class/title, debounce, switch profile.

The effect loop composes a base effect plus a reactive overlay. Frames are dropped under load. Static frames rely on the plugin keepalive; animated effects send every frame.

### 6.6 OpenRGB startup

- The SDK server defaults to port 6742. Start OpenRGB with `--server` and enable `Server.all_controllers=true` so plugin/virtual controllers are exposed to SDK clients.
- `hydra10 doctor` checks the port and the setting, and explains how to fix them.
- Add `openrgb --startminimized --server` to the Hyprland autostart (the Lua equivalent of `exec-once`).
- The daemon keeps retrying while OpenRGB is unavailable.

## 7. keyd integration

> **Deferred (2026-12-04):** keyd remapping, layer editing, layer indicators, keyd diagnostics, and keyd IPC are out of scope for the effects-first milestone. This section is retained as future reference. The companion makes no keyd changes.

### 7.1 Generated config

The companion writes `~/.config/hydra10/keyd/hydra10.conf`. It never edits `default.conf` and never uses a wildcard device match.

```ini
[ids]
# wired
k:258a:010c
# 2.4 GHz dongle
k:3554:fa09

[main]
capslock = overload(control, esc)
a = lettermod(control, a, 150, 200)

[nav]
h = left
j = down
k = up
l = right
```

- Layers: `main`, `nav`, `media`, `symbols`, plus user layers.
- Home-row mods use keyd 2.6's `lettermod`.
- Tap/hold uses `overload`, `overloadt`, and `overloadi`.
- One-shot modifiers use `oneshot`.
- Macros support text and key sequences.
- `command()` is disabled by default because keyd executes it as root.
- Key names are validated against `keyd list-keys` and the layout JSON.
- `hydra10 remap discover` runs `keyd monitor` to confirm emitted key names.
- The keyboard's Fn key is handled internally and never reaches keyd. The app does not offer to remap it; layer keys come from Caps, Space, right Alt, or another visible key.

### 7.2 Validation and guided apply

1. Render the config.
2. Run `keyd check <file>` and show errors inline.
3. Scan `/etc/keyd/*.conf` for ID and wildcard conflicts. A device ID may appear in only one keyd config file.
4. Show a diff and the exact install command:

```sh
sudo install -Dm644 ~/.config/hydra10/keyd/hydra10.conf /etc/keyd/hydra10.conf
sudo systemctl enable --now keyd
sudo keyd reload
```

5. After the user runs it, verify `systemctl is-active keyd` and parse `journalctl -u keyd -n 30`.
6. Document the panic sequence: **Backspace + Esc + Enter**.

The companion never invokes `sudo` on its own.

### 7.3 Layer awareness

`keyd listen` streams layer state changes. The daemon subscribes and exposes the active layer to the TUI and Waybar. If the output format changes, the indicator degrades gracefully instead of breaking the daemon.

### 7.4 Bluetooth

`hydra10 remap discover` captures the Bluetooth device ID with `keyd monitor`. The app can add that ID to `[ids]` so remaps work in all three connection modes.

### 7.5 App-specific keymaps

keyd's `keyd-application-mapper` supports X, Sway, and GNOME, not Hyprland. The daemon could emit `keyd bind` commands on Hyprland focus changes, but access to the keyd socket is effectively root-equivalent. App rules therefore switch RGB profiles only in v1. Per-app keymaps are a clearly warned, opt-in stretch goal.

## 8. CLI, TUI, Waybar, diagnostics

### 8.1 CLI

```sh
hydra10 info
hydra10 status [--json]
hydra10 rgb set '#cba6f7'
hydra10 rgb set '#f38ba8' --key A
hydra10 rgb effect rainbow --speed 1.2
hydra10 rgb off
hydra10 brightness 0.6
hydra10 profile list|use|save|show
hydra10 effect audio [--palette catppuccin] [--sensitivity 1.0]
hydra10 effect preset rainbow
hydra10 audio devices
hydra10 tui
hydra10 doctor
hydra10 probe
hydra10 waybar
hydra10 setup
```

- `hydra10 setup` is a guided installer for the udev rule, plugin build/install, Python package, and user service. It prints privileged commands instead of running them silently.
- `hydra10 probe` is read-only and saves JSON under `~/.local/share/hydra10/probes/`.
- `hydra10 status --json` is stable for scripts.

### 8.2 TUI

The TUI uses Textual and the Catppuccin Mocha palette from the existing dotfiles.

- **Dashboard:** connection mode, OpenRGB/SDK status, active profile/effect, audio source, battery (or `unknown`), quick actions.
- **Lighting:** 15×5 keyboard grid, arrow/HJKL navigation, paint colors, palette/hex input, effect presets, speed/brightness, live apply, save profile.
- **Effects:** effect picker, palette, sensitivity, beat reaction, audio-device selector, preview.
- **Profiles:** list, create, duplicate, switch, edit app rules.
- **Diagnostics:** device info, model/firmware, udev/OpenRGB/systemd status, audio dependencies, permissions, logs, probe output.

The TUI is keyboard-first. Mouse input is optional. If the daemon is not running, the TUI offers to start the user service.

### 8.3 Waybar

`hydra10 waybar` prints:

```json
{"text":"  Hydra","tooltip":"Wired · catppuccin · spectrum+beat\nOpenRGB: connected","class":"wired"}
```

- When unavailable: `text: "Hydra off"`, `class: "off"`.
- Suggested actions: left-click opens `hydra10 tui` in kitty; right-click cycles profile; scroll adjusts brightness.
- The repository includes a Catppuccin CSS snippet. The tooltip shows the active effect and audio source.

### 8.4 Diagnostics

- `hydra10 info` uses the OpenRGB SDK device description (name, 68 LEDs, plugin version, model/firmware info; raw hex when unidentified). It avoids direct HID access while OpenRGB is driving.
- `hydra10 doctor` checks:
  - udev rule and hidraw permissions
  - OpenRGB installed, running, SDK port 6742, `Server.all_controllers=true`, device visible
  - daemon service and socket
  - `input` group membership for evdev reactive effects
  - optional audio dependencies (`parec` or `pw-record`, NumPy) and screen dependencies (`grim`, Pillow)
  - selected PipeWire monitor source is available
- `hydra10 probe` collects read-only data:
  - USB descriptors, product/manufacturer strings, interfaces, usage pages, feature report sizes
  - model query `0x82`
  - report IDs 3, 5, and 6 (input and feature)
  - dongle vendor reports `0xFF04` and `0xFF02`
  - any plausible battery or status field
- The official guide documents no battery shortcut, and the keyboard exposes no standard HID battery field. v1 shows `unknown` with an explanation. If the probe finds a stable field, it becomes supported.
- Every failure produces an actionable message, such as "flip the switch to Wired", "start OpenRGB with --server", "enable Server.all_controllers", "install the udev rule", or "select a PipeWire monitor source". `--debug` adds detail.

## 9. Safety and security

- The plugin sends only volatile direct-LED frames and the read-only info query. No config or firmware writes.
- No root daemon. The udev rule grants the desktop user access through `TAG+="uaccess"` and the `input` group.
- Audio capture reads the local PipeWire monitor only; screen/wallpaper sampling is local and optional. No capture is uploaded.
- keyd is out of scope for this milestone: no config generation, no privileged helper, no IPC.
- `hydra10 probe` is read-only. It refuses to open the vendor interface while the plugin is actively driving it, and it recommends stopping RGB control first.
- Audio capture, screen capture, and wallpaper sampling run locally. They are optional extras and off by default.
- No credentials or secrets are stored. Profiles contain colors and effect parameters only.

## 10. Testing

### Unit tests

- Layout integrity: 68 keys, unique matrix positions, unique vendor LED indices, no missing names, max vendor index below 126.
- Packet golden vectors: report ID, command, address, length, RGB placement, zero padding, 520-byte size.
- Profile schema validation, including invalid TOML and bad effect parameters.
- Effect determinism with a fake clock; brightness math; reactive fade/ripple; synthetic FFT band mapping; synthetic click-track beat detection; screen sampling with a test image.
- Audio source selection and monitor-device discovery when the environment is available.
- SDK transport against a fake OpenRGB SDK server: device discovery, color updates, reconnect, error paths.
- Daemon socket commands and status JSON.
- Textual `run_test` flows for navigation, editing, and the apply modal.

### Hardware checklist

- Plugin loads and OpenRGB lists the device with 68 LEDs.
- Solid color, per-key pattern, animated presets, and reactive typing.
- Spectrum + beat effect with real music; beat pulses visibly align with the audio.
- 30-minute stability with keepalive.
- Unplug/replug and OpenRGB restart recovery.
- 2.4 GHz and Bluetooth messaging: per-key effects are unavailable.
- Waybar status and click actions.
- `hydra10 doctor` on a healthy and a broken audio/OpenRGB setup.

### Safety tests

- Assert the plugin never emits `0x04` or `0x0A`.
- Assert `hydra10 probe` never sends write commands.
- Assert the companion never writes keyd configuration or invokes privileged commands.

### Performance

- Target 20–30 FPS for animated and music effects.
- Target under 10% CPU on the test laptop during a rainbow effect; measure the audio path separately.
- Measure audio buffer latency and USB feature-report latency; drop frames rather than block the UI.

## 11. Packaging and installation

- Python package with `pyproject.toml` and `uv.lock`; console scripts `hydra10` and `hydra10d`.
- Extras: `[reactive]` (evdev), `[audio]` (NumPy and PipeWire tools), `[screen]` (Pillow and grim), `[dev]` (pytest, ruff).
- Plugin: qmake6 project, `build.sh`, layout generator, install/uninstall scripts for `~/.config/OpenRGB/plugins/`.
- System assets:
  - `99-hydra10.rules` udev rule for `258a:010c` and `3554:fa09`
  - `hydra10d.service` user unit
  - Waybar module snippet and Catppuccin CSS
  - Hyprland autostart snippet for `openrgb --startminimized --server`
- Documentation:
  - `README.md` quickstart
  - `docs/protocol.md` packet details and prior-art credits
  - `docs/openrgb-plugin.md` build and install
  - `docs/effects.md` effect parameters and music sync
  - `docs/troubleshooting.md`
- Licenses: companion MIT; plugin GPL-2.0-or-later.

## 12. Milestones

The OpenRGB plugin milestone (M0–M1) is complete. The effects-first plan covers M2–M3.

1. **M0–M1 — OpenRGB plugin.** udev rule, detection, 68-LED direct frames, Direct/Off modes, keepalive, reconnect, plugin tab, build/install docs. Done and hardware-verified.
2. **M2 — Effects core + CLI/daemon.** SDK transport, user daemon, profiles, static and animated effects, core CLI, user service. Acceptance: effects survive CLI exit and OpenRGB restart.
3. **M3 — Music sync.** PipeWire monitor capture, FFT spectrum, beat detection, spectrum + beat effect, palette/sensitivity/smoothing, profiles. Acceptance: 20–30 FPS, beat pulses align with the music, no stuck frames.
4. **M4 — Reactive and app profiles.** evdev fade/ripple, Hyprland rules. Acceptance: low latency and no stuck keys.
5. **M5 — Screen/wallpaper sync.** grim/wallpaper sampling and palette mapping. Acceptance: stable at the CPU budget.
6. **M6 — TUI, Waybar, diagnostics.** Effect browser, palette/sensitivity controls, `doctor`, docs, packaging.
7. **Deferred — keyd remapping.** Not in the effects-first scope.
8. **Optional upstream.** Add the Hydra 10 model and layout to OpenRGB's built-in Sinowealth 10C driver.

## 13. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Layout or model mismatch | Single layout JSON, verified by probe, no config writes, easy adjustment |
| OpenRGB API/ABI drift | Pin OpenRGB 1.1 / plugin API 5, document rebuild, optional upstream patch |
| SDK server disabled | `doctor` detects it, autostart snippet, daemon retries |
| HID permission denied | udev rule, `doctor` check, no root daemon |
| Audio latency or beat misses | Configurable buffer/sensitivity, attack/decay smoothing, fallback to spectrum-only |
| 2.4 GHz/BT limits | Clear mode messaging; per-key effects wired-only |
| Battery unknown | Show `unknown`; probe vendor reports; never fake a percentage |
| Audio/screen cost or privacy | Optional extras, off by default, local-only, documented |
| Python 3.14 dependency issues | `OpenRGBTransport` abstraction with a minimal SDK client fallback |
| Multiple HID writers | Plugin is the sole writer; probe requires stopping RGB control |

## 14. Success criteria

- Wired mode: OpenRGB shows 68 LEDs; static, animated, reactive, and spectrum + beat effects work at 20–30 FPS.
- The CLI/daemon applies effect profiles without a TUI and survives OpenRGB restarts.
- Waybar shows the active effect/profile; `hydra10 doctor` explains every common failure.
- No keyboard config or firmware writes.
- Unplug/replug and OpenRGB restart recover without manual intervention.
- 2.4 GHz and Bluetooth: the UI clearly states that per-key effects need the cable; keyd is out of scope.

## 15. Prior art and credits

- MRtojisan, `portronics-hydra10-10-SignalRGB-Plugin`: layout, LED indices, and direct-LED packet.
- OpenRGB, `SinowealthKeyboard10cController`: HID interface, model query, and keepalive behavior.
- keyd by Raheman Vaiya: future reference for remapping; out of the current effects-first scope.
- openrgb-python by jath03: SDK client reference.
- Textual and Rich: TUI framework.
- Not-ayan, `openaula`, and Xevrion's AULA F75 reverse-engineering notes: protocol context for the SinoWealth 10C family.

## 16. Open decisions with resolution plans

These are explicit unknowns, not placeholders. Each has a resolution path before the feature ships.

- **Model ID and any firmware field:** read during M0 with the read-only `0x82` query. Detection does not depend on the value; the raw response is logged when offsets are unclear.
- **Exact physical LED mapping:** verify during M0 with a per-key row pattern. Adjust `layout/hydra10.json` if a batch differs.
- **Battery field:** probe during M6. Until a stable field is proven, the UI shows `unknown`.
- **Audio monitor source and beat thresholds:** select the default PipeWire monitor during M3, expose source/sensitivity in profiles, and tune against real music.
- **OpenRGB plugin ABI after future releases:** pin OpenRGB 1.1 for v1; document the rebuild steps.
- **Python 3.14 compatibility of `openrgb-python`:** validate in M2; fall back to the minimal SDK client if needed.
