from __future__ import annotations

import json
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
from hydra10.sdk import DEVICE_NAME, OpenRGBTransport, TransportError
from hydra10.spectrum import SpectrumAnalyzer

console = Console()


def all_controllers_enabled(text: str) -> bool:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return False
    return bool(data.get("Server", {}).get("all_controllers", False))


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
        config_path = Path.home() / ".config/OpenRGB/OpenRGB.json"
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

    if not audio.list_monitors():
        issues.append("No monitor sources; check PipeWire/PulseAudio and pactl.")
    if issues:
        for issue in issues:
            console.print(f"[red]FAIL[/red] {issue}")
        raise SystemExit(1)
    console.print("[green]All checks passed[/green]")


def _run_audio_effect(
    name: str,
    monitor: str | None,
    palette: str,
    sensitivity: float,
    seconds: float | None,
) -> None:
    layout = load_layout()
    transport = OpenRGBTransport()
    source = None
    try:
        transport.connect()
        source = audio.ParecSource(monitor)
        source.open()
        analyzer = SpectrumAnalyzer(sensitivity=sensitivity)
        detector = BeatDetector()
        effect_impl = make_effect(name, layout, palette=palette)
        daemon = HydraDaemon(transport, source, analyzer, detector, effect_impl)
        if seconds is None:
            daemon.run()
        else:
            daemon.run(max_frames=int(seconds * daemon.fps))
    except (TransportError, audio.AudioError) as error:
        raise click.ClickException(str(error)) from error
    finally:
        if source is not None:
            source.close()
        transport.close()


@main.command("effect")
@click.argument("name", default="audio")
@click.option("--monitor", default=None)
@click.option("--palette", default="catppuccin")
@click.option("--sensitivity", default=1.0, type=float)
@click.option("--seconds", default=None, type=float)
def effect(name: str, monitor: str | None, palette: str, sensitivity: float, seconds: float | None) -> None:
    """Run an effect until interrupted."""
    _run_audio_effect(name, monitor, palette, sensitivity, seconds)


@main.command("status")
def status() -> None:
    """Show the connected OpenRGB device and modes."""
    transport = OpenRGBTransport()
    try:
        transport.connect()
    except TransportError as error:
        raise click.ClickException(str(error)) from error
    device = transport.device
    table = Table(title="Hydra 10")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Device", device.name)
    table.add_row("LEDs", str(len(device.leds)))
    table.add_row("Modes", ", ".join(mode.name for mode in device.modes))
    console.print(table)
    transport.close()


@main.command("daemon")
def daemon_command() -> None:
    """Run the foreground daemon (systemd uses this)."""
    _run_audio_effect("audio", None, "catppuccin", 1.0, None)


if __name__ == "__main__":
    main()
