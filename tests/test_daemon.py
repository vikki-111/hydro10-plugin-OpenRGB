import numpy as np

from hydra10.beat import BeatDetector
from hydra10.daemon import HydraDaemon
from hydra10.effects import SpectrumBeatEffect
from hydra10.layout import load_layout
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
