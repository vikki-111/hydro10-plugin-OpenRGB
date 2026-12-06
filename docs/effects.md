# Effects and music sync

This is the bundled companion. For the community OpenRGB Effects Plugin
(`AudioVisualizer`, audio shaders, Ambilight), see
[`community-effects-plugin.md`](community-effects-plugin.md). Run one engine
at a time.

## Start OpenRGB

The companion uses the OpenRGB SDK, not HID directly:

```sh
openrgb --startminimized --server
```

Make sure `Server.all_controllers` is `true` in `~/.config/OpenRGB/OpenRGB.json`.

## List monitor sources

```sh
hydra10 audio devices
```

If the default source is silent, pass the active sink's monitor:

```sh
hydra10 effect audio --monitor alsa_output.pci-0000_05_00.6.analog-stereo.monitor
```

## Spectrum + beat

```sh
hydra10 effect audio --palette catppuccin --sensitivity 1.2
```

The effect maps log-spaced frequency bands to the 15 keyboard columns and adds
a decaying pulse on detected beats. Static and rainbow presets are available:

```sh
hydra10 effect static
hydra10 effect rainbow
```

## Profiles

`~/.config/hydra10/config.toml` stores the monitor, sensitivity, smoothing,
palette, and beat gain. Keep audio capture local; the companion never uploads it.

## Service

Install the console script into `~/.local/bin` and enable the user service:

```sh
uv tool install .
mkdir -p ~/.config/systemd/user
cp packaging/systemd/hydra10d.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now hydra10d
```
