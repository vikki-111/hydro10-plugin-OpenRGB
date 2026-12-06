# OpenRGB Effects Plugin (community audio visualizer)

The community [OpenRGB Effects Plugin](https://openrgb.org/plugin_effects.html)
is the alternate music-sync path. It provides 58 effects, including
`AudioVisualizer`, `AudioSync`, `AudioSine`, `AudioParty`, and `AudioVUMeter`,
plus shaders and Ambilight. It drives the existing Hydra 10 OpenRGB device, so
the keyboard plugin from this repo still provides the per-key transport.

The companion daemon (`hydra10d`) and the Effects Plugin must not run at the
same time. Both write Direct mode to the same keyboard.

## Installed setup

| Item | Value |
| --- | --- |
| Plugin | `~/.config/OpenRGB/plugins/libOpenRGBEffectsPlugin.so` |
| Version | 1.1+ (git5), 58 effects |
| Effect | `AudioVisualizer` |
| OpenRGB profile | `~/.config/OpenRGB/profiles/hydra10-effects.json` |
| Autostart | `~/.config/autostart/openrgb-hydra10.desktop` |
| OpenRGB command | `openrgb --startminimized --server` |
| Audio source | OpenAL capture device 1, `Monitor of GA107 ... HDMI [LG TV]` |
| Effect state | Auto-start enabled, 60 FPS |
| Companion daemon | `hydra10d` disabled |

OpenRGB loads the profile through both `ProfileManager.open_profile` and
`ProfileManager.service_startup_profile`, so the effect also starts when
OpenRGB runs as a headless server.

## Tune the effect

Open the OpenRGB window from the system tray (noctalia): right-click the
OpenRGB tray icon and choose **Show/Hide**, or double-click it. Then use:

- **Effects** tab -> **Audio Visualizer** for brightness, FPS, background and
  foreground modes, animation speed, and reactive/silent background.
- **Audio settings** for the capture device and the audio response.

Current "snappy" defaults:

| Setting | Value | Effect |
| --- | --- | --- |
| Audio Device | 1 (HDMI monitor) | Captures the LG TV output |
| Amplitude | 115 | Input gain; raise for weak bars, lower if they clip white |
| Average size | 4 | Lower is finer and faster; higher is smoother |
| Decay (% per step) | 60 | Lower falls faster; higher leaves longer trails |
| Filter constant | 1.0 | 1.0 is no temporal smoothing; lower is smoother |
| FFT window | Hanning | Reduces spectral leakage |
| Normalization offset/scale | 0.04 / 0.5 | Raise scale for more high-frequency movement |
| EQ | flat | Cut bands that over-trigger |

Suggested presets:

- **Snappy**: amplitude 115, average 4, decay 60, filter 1.0.
- **Balanced**: amplitude 100, average 8, decay 80, filter 1.0.
- **Smooth**: amplitude 100, average 12, decay 90, filter 0.8.

With the visualizer page open, changes apply live. To keep them, save the
profile:

```sh
openrgb --save-profile hydra10-effects
```

Reload it at any time with:

```sh
openrgb --profile hydra10-effects
```

For a clean equalizer, set **Background Mode** to **Black**. **Original**
keeps the animated rainbow background.

## Autostart

The desktop entry is picked up by the systemd XDG autostart generator. The
generated unit keeps a hyphen escaped in its name:

```sh
systemctl --user status 'app-openrgb\x2dhydra10@autostart.service'
systemctl --user stop   'app-openrgb\x2dhydra10@autostart.service'
```

To disable autostart, remove `~/.config/autostart/openrgb-hydra10.desktop`
and run `systemctl --user daemon-reload`.

## Switch back to the bundled companion

Stop the plugin instance first, then enable the daemon:

```sh
systemctl --user stop 'app-openrgb\x2dhydra10@autostart.service'
systemctl --user enable --now hydra10d
```

Remove the autostart desktop entry as well if the daemon should remain the
only engine across logins.

## Caveats

- OpenAL exposes capture devices in a positional list. If the HDMI output is
  disconnected or the default sink changes, the index can move. Reselect the
  monitor in **Audio settings**, then save the profile again.
- OpenRGB reloads the profile at startup. Unsaved slider changes are lost on
  restart; run `openrgb --save-profile hydra10-effects` after tuning.
- The plugin is third-party GPL-2.0-or-later. Updates are published as Linux
  amd64 artifacts on its GitLab CI page; extract the new `.so` into
  `~/.config/OpenRGB/plugins/` and restart OpenRGB.

## Alternatives

- **Keyboard Visualizer**: the standalone upstream project behind the plugin's
  audio visualizer; talks to OpenRGB over the SDK.
- **LedFx**: browser-based effects and beat engine with an OpenRGB output
  device.
- **SignalRGB Hydra 10 community plugin**: Windows-only; not usable here.
