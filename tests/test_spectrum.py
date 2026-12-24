import numpy as np

from hydra10.spectrum import SpectrumAnalyzer


def sine(frequency, sample_rate=48000, length=4096, amplitude=0.5):
    t = np.arange(length, dtype=np.float32) / sample_rate
    return (amplitude * np.sin(2 * np.pi * frequency * t)).astype(np.float32)


def test_spectrum_peak_lands_in_the_expected_band():
    analyzer = SpectrumAnalyzer(sample_rate=48000, fft_size=2048, bands=15)
    frame = analyzer.analyze(sine(440))
    peak = int(np.argmax(frame.levels))
    assert analyzer.edges[peak] <= 440 < analyzer.edges[peak + 1]
    assert frame.levels[peak] > 0.4


def test_silence_produces_no_energy():
    analyzer = SpectrumAnalyzer()
    frame = analyzer.analyze(np.zeros(4096, dtype=np.float32))
    assert float(np.max(frame.levels)) < 0.05
    assert frame.energy < 0.05
