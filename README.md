# Hydra 10 Control Center

Linux-native control for the Portronics Hydra 10 keyboard.

This milestone (M0-M1) contains the OpenRGB plugin and the hardware bring-up
tools. The Python companion UI, effects, and keyd integration follow in later
milestones.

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

## License

The OpenRGB plugin is licensed GPL-2.0-or-later. See `LICENSE`.
