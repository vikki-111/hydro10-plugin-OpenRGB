from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SpectrumFrame:
    levels: np.ndarray
    bass: float
    energy: float


class SpectrumAnalyzer:
    def __init__(
        self,
        sample_rate: int = 48000,
        fft_size: int = 2048,
        bands: int = 15,
        smoothing: float = 0.75,
        sensitivity: float = 1.0,
    ):
        self.sample_rate = sample_rate
        self.fft_size = fft_size
        self.smoothing = smoothing
        self.sensitivity = sensitivity
        self.frequencies = np.fft.rfftfreq(fft_size, 1 / sample_rate)
        self.edges = np.geomspace(40.0, min(16000.0, sample_rate / 2), bands + 1)
        self._band_bins = [
            np.where((self.frequencies >= low) & (self.frequencies < high))[0]
            for low, high in zip(self.edges[:-1], self.edges[1:])
        ]
        self._smoothed = np.zeros(bands, dtype=np.float32)

    def analyze(self, samples) -> SpectrumFrame:
        data = np.asarray(samples, dtype=np.float32)
        if data.size == 0:
            return SpectrumFrame(self._smoothed.copy(), 0.0, 0.0)
        if data.size > self.fft_size:
            data = data[-self.fft_size :]
        window = np.hanning(data.size).astype(np.float32)
        magnitude = np.abs(np.fft.rfft(data * window, n=self.fft_size))
        magnitude /= max(1.0, data.size / 2.0)
        bands = np.array(
            [magnitude[index].mean() if index.size else 0.0 for index in self._band_bins],
            dtype=np.float32,
        )
        db = 20.0 * np.log10(bands + 1e-9)
        normalized = np.clip((db + 60.0) / 60.0, 0.0, 1.0) * self.sensitivity
        self._smoothed = np.maximum(normalized, self._smoothed * self.smoothing)
        return SpectrumFrame(
            levels=self._smoothed.copy(),
            bass=float(self._smoothed[:3].mean()),
            energy=float(self._smoothed.mean()),
        )
