from click.testing import CliRunner

from hydra10.cli import main


def test_audio_devices_lists_monitors(monkeypatch):
    monkeypatch.setattr("hydra10.cli.audio.list_monitors", lambda: ["sink.monitor"])
    result = CliRunner().invoke(main, ["audio"])
    assert result.exit_code == 0
    assert "sink.monitor" in result.output
