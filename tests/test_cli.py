from copy import deepcopy

from click.testing import CliRunner

from hydra10.cli import (
    all_controllers_enabled,
    main,
    needs_audio,
    resolve_effect_settings,
)
from hydra10.profiles import DEFAULT_CONFIG
from hydra10.sdk import TransportError


def test_audio_devices_lists_monitors(monkeypatch):
    monkeypatch.setattr("hydra10.cli.audio.list_monitors", lambda: ["sink.monitor"])
    result = CliRunner().invoke(main, ["audio"])
    assert result.exit_code == 0
    assert "sink.monitor" in result.output


def test_all_controllers_enabled_parses_json():
    assert all_controllers_enabled('{"Server": {"all_controllers": true}}')
    assert not all_controllers_enabled('{"Server": {"all_controllers": false}}')
    assert not all_controllers_enabled("not json")


class FailingTransport:
    def connect(self):
        raise TransportError("OpenRGB is not running")


def test_status_reports_transport_error(monkeypatch):
    monkeypatch.setattr("hydra10.cli.OpenRGBTransport", FailingTransport)
    result = CliRunner().invoke(main, ["status"])
    assert result.exit_code != 0
    assert "OpenRGB is not running" in result.output


def test_only_audio_effects_need_a_source():
    assert needs_audio("audio")
    assert needs_audio("spectrum")
    assert not needs_audio("static")
    assert not needs_audio("rainbow")


def test_resolve_effect_settings_uses_config_defaults():
    config = deepcopy(DEFAULT_CONFIG)
    monitor, palette, sensitivity, smoothing, beat_gain = resolve_effect_settings(
        config, None, None, None
    )
    assert monitor is None
    assert palette == "catppuccin"
    assert sensitivity == 1.0
    assert smoothing == 0.75
    assert beat_gain == 0.65
