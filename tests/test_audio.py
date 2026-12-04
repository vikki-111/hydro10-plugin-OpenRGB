import subprocess

from hydra10 import audio


def test_default_monitor_uses_the_default_sink(monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda *args, **kwargs: "alsa_output.test\n",
    )
    assert audio.default_monitor() == "alsa_output.test.monitor"


def test_default_monitor_returns_none_when_pactl_is_missing(monkeypatch):
    def fail(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "check_output", fail)
    assert audio.default_monitor() is None
