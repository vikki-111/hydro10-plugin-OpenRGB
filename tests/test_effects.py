import numpy as np

from hydra10.effects import AudioState, RainbowEffect, SpectrumBeatEffect, StaticEffect
from hydra10.layout import load_layout


def audio(levels=None, beat=False):
    return AudioState(
        levels=np.array(levels if levels is not None else [0.5] * 15, dtype=np.float32),
        bass=0.5,
        beat=beat,
        beat_strength=1.0 if beat else 0.0,
        timestamp=1.0,
    )


def test_static_effect_returns_68_colors():
    frame = StaticEffect((1, 2, 3)).render(1.0, audio())
    assert len(frame) == 68
    assert all(color == (1, 2, 3) for color in frame)


def test_spectrum_effect_maps_columns_and_beat_brightens():
    layout = load_layout()
    effect = SpectrumBeatEffect(layout, palette="catppuccin", ambient=0.0)
    quiet = effect.render(1.0, audio([0.0] * 15, beat=False))
    loud = effect.render(1.0, audio([1.0] * 15, beat=False))
    pulsed = effect.render(1.0, audio([1.0] * 15, beat=True))
    assert len(quiet) == len(loud) == len(pulsed) == 68
    assert sum(sum(color) for color in loud) > sum(sum(color) for color in quiet)
    assert sum(sum(color) for color in pulsed) >= sum(sum(color) for color in loud)


def test_rainbow_effect_is_deterministic_and_full_length():
    layout = load_layout()
    effect = RainbowEffect(layout, speed=0.5)
    first = effect.render(1.0, audio())
    second = effect.render(1.0, audio())
    assert first == second
    assert len(first) == 68
