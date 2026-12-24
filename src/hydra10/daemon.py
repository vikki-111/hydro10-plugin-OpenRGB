from __future__ import annotations

import time

from hydra10.audio import AudioError
from hydra10.beat import BeatDetector
from hydra10.effects import AudioState, Effect
from hydra10.sdk import TransportError
from hydra10.spectrum import SpectrumAnalyzer


class HydraDaemon:
    def __init__(self, transport, source, analyzer, detector, effect, fps: int = 30):
        self.transport = transport
        self.source = source
        self.analyzer = analyzer
        self.detector = detector
        self.effect = effect
        self.fps = fps
        self.frames_sent = 0

    def run(self, max_frames: int | None = None, sleep=time.sleep) -> None:
        frame_time = 1.0 / self.fps
        while max_frames is None or self.frames_sent < max_frames:
            started = time.monotonic()
            try:
                samples = self.source.read(self.analyzer.fft_size)
            except AudioError:
                raise
            spectrum = self.analyzer.analyze(samples)
            now = time.monotonic()
            beat = self.detector.process(spectrum.levels, now)
            audio = AudioState(
                levels=spectrum.levels,
                bass=spectrum.bass,
                beat=beat.is_beat,
                beat_strength=beat.strength,
                timestamp=now,
            )
            frame = self.effect.render(now, audio)
            try:
                self.transport.set_colors(frame)
                self.frames_sent += 1
            except TransportError:
                try:
                    self.transport.connect()
                except TransportError:
                    sleep(2.0)
                continue
            elapsed = time.monotonic() - started
            if elapsed < frame_time:
                sleep(frame_time - elapsed)
