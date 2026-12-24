# M2-M3 effects verification

**Date:** 2026-12-06  
**Branch:** feature/hydra10-effects  
**Host:** EndeavourOS, Hyprland, OpenRGB 1.1, PipeWire

| Check | Result |
|---|---|
| `hydra10 status` sees Portronics Hydra 10 with 68 LEDs | **pass** — device, 68 LEDs, Off/Direct |
| `hydra10 doctor` passes the OpenRGB and audio checks | **pass** — after fixing `all_controllers` parsing and client cleanup |
| `hydra10 audio devices` lists monitors | **pass** — HDMI and analog monitors listed |
| Spectrum columns track music | **pass** — generated 30 s beat/sweep track on the analog monitor; columns moved with the sweep |
| Beat pulses align with music | **pass** — user observed the board blinking on the kick pulses; frames sampled at the same time |
| Silence does not strobe | **pass in unit tests** — silence tests and steady-tone beat test pass; the effect settles to its ambient level |
| Ctrl+C returns the keyboard to its onboard effect | **not as planned** — the CLI stops, but the OpenRGB plugin keepalive holds the last Direct frame. The keyboard returns to onboard when OpenRGB stops. |
| Static preset fills the board | **pass** |
| Rainbow preset cycles smoothly | **pass** |

## Notes

- The 5/T/G/B diagonal looked white during the sweep. Those keys share column 5, so the spectrum effect lights the whole column for that frequency band. An all-black frame turned them off, confirming they are not stuck LEDs.
- The Super key issue was OS behavior, not the companion or the keyboard.
- The test track was generated locally and played to the analog monitor via PipeWire; the user's music was not routed to a PipeWire sink at test time.
- OpenRGB must run with `--server`, and `Server.all_controllers` must be `true` for the SDK to expose the plugin controller.
- The CLI is `hydra10`, avoiding the system THC `hydra` password tool. Use `uv run hydra10 ...` or `python -m hydra10 ...`.
- The `--seconds` option stops the effect loop; the plugin's 1-second keepalive continues to hold the last frame until OpenRGB stops.

## Post-review checks

- CLI renamed to `hydra10` to avoid the system THC `hydra` binary. `hydra10 status --json` and `hydra10 waybar` were verified.
- `doctor` now prints the default monitor, a source-selection hint, and checks `parec`.
- `static` and `rainbow` run without opening an audio monitor; audio effects still require one.
- Profiles are read for monitor, sensitivity, smoothing, palette, and beat gain.
- OpenRGB disconnects are wrapped as `TransportError`; the daemon reconnects with a 2-second backoff (covered by unit tests).
