import numpy as np
import pytest

from hydra10.audio import AudioError
from hydra10.beat import BeatDetector
from hydra10.daemon import HydraDaemon
from hydra10.effects import SpectrumBeatEffect
from hydra10.layout import load_layout
from hydra10.sdk import TransportError
from hydra10.spectrum import SpectrumAnalyzer


class FakeSource:
    def __init__(self, frames):
        self.frames = list(frames)

    def read(self, frames):
        if not self.frames:
            raise RuntimeError("done")
        return self.frames.pop(0)


class FakeTransport:
    def __init__(self):
        self.frames = []
        self.connected = True

    def set_colors(self, colors):
        self.frames.append(list(colors))


def test_daemon_sends_68_color_frames():
    layout = load_layout()
    transport = FakeTransport()
    source = FakeSource([np.zeros(2048, dtype=np.float32) for _ in range(3)])
    daemon = HydraDaemon(
        transport=transport,
        source=source,
        analyzer=SpectrumAnalyzer(),
        detector=BeatDetector(),
        effect=SpectrumBeatEffect(layout),
    )
    daemon.run(max_frames=3, sleep=lambda seconds: None)
    assert len(transport.frames) == 3
    assert all(len(frame) == 68 for frame in transport.frames)


class FlakyTransport:
    def __init__(self):
        self.frames = []
        self.connects = 0
        self.fail_once = True

    def set_colors(self, colors):
        if self.fail_once:
            self.fail_once = False
            raise TransportError("down")
        self.frames.append(list(colors))

    def connect(self):
        self.connects += 1


def test_daemon_reconnects_after_transport_error():
    layout = load_layout()
    transport = FlakyTransport()
    source = FakeSource([np.zeros(2048, dtype=np.float32) for _ in range(3)])
    daemon = HydraDaemon(
        transport=transport,
        source=source,
        analyzer=SpectrumAnalyzer(),
        detector=BeatDetector(),
        effect=SpectrumBeatEffect(layout),
    )
    daemon.run(max_frames=2, sleep=lambda seconds: None)
    assert len(transport.frames) == 2
    assert transport.connects >= 1


def test_daemon_propagates_audio_error():
    class BrokenSource:
        def read(self, frames):
            raise AudioError("no audio")

    layout = load_layout()
    daemon = HydraDaemon(
        transport=FakeTransport(),
        source=BrokenSource(),
        analyzer=SpectrumAnalyzer(),
        detector=BeatDetector(),
        effect=SpectrumBeatEffect(layout),
    )
    with pytest.raises(AudioError, match="no audio"):
        daemon.run(max_frames=1, sleep=lambda seconds: None)
