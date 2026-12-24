import io
import subprocess
import types

import pytest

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


def test_open_requires_parec(monkeypatch):
    monkeypatch.setattr("hydra10.audio.shutil.which", lambda name: None)
    source = audio.ParecSource(monitor="test.monitor")
    with pytest.raises(audio.AudioError, match="parec"):
        source.open()


def test_eof_names_the_monitor():
    source = audio.ParecSource(monitor="test.monitor")
    source.process = types.SimpleNamespace(stdout=io.BytesIO(b""))
    with pytest.raises(audio.AudioError, match="test.monitor"):
        source.read(1024)


def test_silent_source_returns_zeros():
    source = audio.SilentSource()
    samples = source.read(128)
    assert samples.shape == (128,)
    assert float(abs(samples).max()) == 0
