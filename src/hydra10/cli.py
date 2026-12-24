from __future__ import annotations

import json
import os
import shutil
import socket
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from hydra10 import audio
from hydra10.beat import BeatDetector
from hydra10.daemon import HydraDaemon
from hydra10.effects import make_effect
from hydra10.layout import load_layout
from hydra10.profiles import load_config
from hydra10.sdk import DEVICE_NAME, OpenRGBTransport, TransportError
from hydra10.spectrum import SpectrumAnalyzer

console = Console()
AUDIO_EFFECTS = {"audio", "spectrum", "spectrum_beat"}


def all_controllers_enabled(text: str) -> bool:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return False
    return bool(data.get("Server", {}).get("all_controllers", False))


def needs_audio(name: str) -> bool:
    return name in AUDIO_EFFECTS


def resolve_effect_settings(config: dict, monitor, palette, sensitivity):
    audio_config = config["audio"]
    spectrum_config = config["effects"]["spectrum"]
    if monitor is None and audio_config.get("monitor", "auto") != "auto":
        monitor = audio_config["monitor"]
    if palette is None:
        palette = spectrum_config.get("palette", "catppuccin")
    if sensitivity is None:
        sensitivity = float(audio_config.get("sensitivity", 1.0))
    return (
        monitor,
        palette,
        sensitivity,
        float(audio_config.get("smoothing", 0.75)),
        float(spectrum_config.get("beat_gain", 0.65)),
    )


@click.group()
def main() -> None:
    """Hydra 10 effects companion."""


@main.command("audio")
def audio_devices() -> None:
    """List available monitor sources."""
    monitors = audio.list_monitors()
    if not monitors:
        console.print("No monitor sources found. Is PipeWire/PulseAudio running?")
        return
    for monitor in monitors:
        console.print(monitor)


@main.command("doctor")
def doctor() -> None:
    """Check OpenRGB, plugin, and audio prerequisites."""
    issues = []
    try:
        with socket.create_connection(("127.0.0.1", 6742), timeout=1):
            pass
    except OSError:
        issues.append("OpenRGB SDK is not listening on 127.0.0.1:6742. Start `openrgb --server`.")

    try:
        config_root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        config_path = config_root / "OpenRGB/OpenRGB.json"
        text = config_path.read_text()
        if not all_controllers_enabled(text):
            issues.append("Set Server.all_controllers=true so the SDK exposes plugin controllers.")
    except OSError:
        issues.append("OpenRGB config not found; start OpenRGB once.")

    try:
        transport = OpenRGBTransport()
        transport.connect()
        console.print(f"OpenRGB device: {DEVICE_NAME} connected")
        transport.close()
    except Exception as error:  # noqa: BLE001 - diagnostic boundary
        issues.append(str(error))

    if shutil.which("parec") is None:
        issues.append("`parec` not found; install PipeWire/PulseAudio tools.")

    monitors = audio.list_monitors()
    if not monitors:
        issues.append("No monitor sources; check PipeWire/PulseAudio and pactl.")
    else:
        default = audio.default_monitor()
        console.print(f"Default monitor: {default or 'unknown'}")
        console.print(
            "If the default is silent, run `hydra10 audio devices` and pass "
            "`--monitor <name>` to the effect."
        )

    if issues:
        for issue in issues:
            console.print(f"[red]FAIL[/red] {issue}")
        raise SystemExit(1)
    console.print("[green]All checks passed[/green]")


def _run_audio_effect(
    name: str,
    monitor: str | None,
    palette: str | None,
    sensitivity: float | None,
    seconds: float | None,
) -> None:
    config = load_config()
    monitor, palette, sensitivity, smoothing, beat_gain = resolve_effect_settings(
        config, monitor, palette, sensitivity
    )
    layout = load_layout()
    transport = OpenRGBTransport()
    source = None
    try:
        transport.connect()
        if needs_audio(name):
            source = audio.ParecSource(monitor)
            source.open()
        else:
            source = audio.SilentSource()
        analyzer = SpectrumAnalyzer(sensitivity=sensitivity, smoothing=smoothing)
        detector = BeatDetector()
        effect_impl = make_effect(name, layout, palette=palette, beat_gain=beat_gain)
        daemon = HydraDaemon(transport, source, analyzer, detector, effect_impl)
        if seconds is None:
            daemon.run()
        else:
            daemon.run(max_frames=int(seconds * daemon.fps))
    except (TransportError, audio.AudioError, ValueError) as error:
        raise click.ClickException(str(error)) from error
    finally:
        if source is not None:
            source.close()
        transport.close()


@main.command("effect")
@click.argument("name", default="audio")
@click.option("--monitor", default=None)
@click.option("--palette", default=None)
@click.option("--sensitivity", default=None, type=float)
@click.option("--seconds", default=None, type=float)
def effect(
    name: str,
    monitor: str | None,
    palette: str | None,
    sensitivity: float | None,
    seconds: float | None,
) -> None:
    """Run an effect until interrupted."""
    _run_audio_effect(name, monitor, palette, sensitivity, seconds)


@main.command("status")
@click.option("--json", "as_json", is_flag=True, help="print machine-readable JSON")
def status(as_json: bool) -> None:
    """Show the connected OpenRGB device and modes."""
    transport = OpenRGBTransport()
    try:
        transport.connect()
    except TransportError as error:
        raise click.ClickException(str(error)) from error
    device = transport.device
    modes = [mode.name for mode in device.modes]
    if as_json:
        click.echo(
            json.dumps(
                {"device": device.name, "leds": len(device.leds), "modes": modes}
            )
        )
    else:
        table = Table(title="Hydra 10")
        table.add_column("Field")
        table.add_column("Value")
        table.add_row("Device", device.name)
        table.add_row("LEDs", str(len(device.leds)))
        table.add_row("Modes", ", ".join(modes))
        console.print(table)
    transport.close()


@main.command("waybar")
def waybar_command() -> None:
    """Print Waybar JSON status."""
    transport = OpenRGBTransport()
    try:
        transport.connect()
    except TransportError as error:
        click.echo(json.dumps({"text": "Hydra off", "tooltip": str(error), "class": "off"}))
        return
    device = transport.device
    modes = ", ".join(mode.name for mode in device.modes)
    click.echo(
        json.dumps(
            {
                "text": "Hydra 10",
                "tooltip": f"{len(device.leds)} LEDs · {modes}",
                "class": "connected",
            }
        )
    )
    transport.close()


@main.command("daemon")
def daemon_command() -> None:
    """Run the foreground daemon (systemd uses this)."""
    _run_audio_effect("audio", None, None, None, None)


if __name__ == "__main__":
    main()
