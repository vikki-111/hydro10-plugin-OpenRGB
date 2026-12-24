# OpenRGB Hydra 10 plugin

The plugin is a dynamic OpenRGB 1.1 plugin (API 5) that controls the Portronics
Hydra 10 over wired USB. It is licensed GPL-2.0-or-later.

## Requirements

- OpenRGB 1.1 with the SDK server enabled
- Qt6, qmake6, g++, hidapi-hidraw
- OpenRGB 1.1 source tree for headers

## Build

```sh
git clone --depth 1 --branch release_1.1 \
  https://github.com/CalcProgrammer1/OpenRGB.git /tmp/opencode/OpenRGB-1.1
cd plugin
OPENRGB_SRC=/tmp/opencode/OpenRGB-1.1 ./build.sh
```

## Install

```sh
cd ..
scripts/install_plugin.sh
```

The `.so` is copied to `~/.config/OpenRGB/plugins/`. Restart OpenRGB.

## Use

1. Switch the keyboard to Wired mode and connect USB-C.
2. Install the udev rule: `sudo scripts/install_udev.sh`.
3. Open OpenRGB. The `Hydra 10` tab shows connection and model info.
4. The device appears as `Portronics Hydra 10` with 68 LEDs.
5. Set a solid color or a per-key pattern. The top row test should light only
   the first 15 keys.

## Safety

- Only `0x08` direct-LED frames and the read-only `0x82` query are sent.
- `0x04` and `0x0A` config writes are never used.
- No firmware flashing.
- Per-key RGB requires wired USB-C; the 2.4 GHz dongle and Bluetooth expose no
  full LED channel. See `docs/dongle-feasibility.md` for the measured report
  sizes and why a wireless version is not viable.

## Troubleshooting

- No device: check `lsusb | grep 258a:010c`, the Wired switch, and the cable.
- Permission denied: run `sudo scripts/install_udev.sh`, then replug.
- Plugin missing: restart OpenRGB and check Settings -> Plugins.
- Wrong keys: adjust `layout/hydra10.json`, rerun
  `uv run python tools/gen_layout_header.py`, rebuild, reinstall.
