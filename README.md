# Hydra 10 Control Center

Linux-native control for the Portronics Hydra 10 keyboard.

M0-M1 contains the OpenRGB plugin and hardware bring-up tools. M2-M3 adds the
effects companion: OpenRGB SDK transport, static/animated effects, and a
spectrum + beat music visualizer. Keyd remapping is deferred.

## Quick start

```sh
sudo scripts/install_udev.sh
cd plugin
OPENRGB_SRC=/tmp/opencode/OpenRGB-1.1 ./build.sh
../scripts/install_plugin.sh
```

Switch the keyboard to Wired mode, connect USB-C, restart OpenRGB, and open the
`Hydra 10` tab.

See `docs/openrgb-plugin.md` and `docs/protocol.md` for details.

## Effects companion

```sh
openrgb --startminimized --server
uv sync
uv run hydra10 doctor
uv run hydra10 audio devices
uv run hydra10 effect audio
```

For the systemd unit, install the console script with `uv tool install .`.
See `docs/effects.md` for monitor selection, profiles, and music sync.

## License

The OpenRGB plugin is licensed GPL-2.0-or-later. See `LICENSE`.
