from __future__ import annotations

import colorsys
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from hydra10.layout import Layout
from hydra10.palette import palette_color

Color = tuple[int, int, int]
Frame = list[Color]


@dataclass(frozen=True)
class AudioState:
    levels: np.ndarray
    bass: float
    beat: bool
    beat_strength: float
    timestamp: float


class Effect(Protocol):
    def render(self, now: float, audio: AudioState) -> Frame: ...


class StaticEffect:
    def __init__(self, color: Color):
        self.color = color

    def render(self, now: float, audio: AudioState) -> Frame:
        return [self.color] * 68


class RainbowEffect:
    def __init__(self, layout: Layout, speed: float = 1.0, brightness: float = 1.0):
        self.layout = layout
        self.speed = speed
        self.brightness = brightness

    def render(self, now: float, audio: AudioState) -> Frame:
        frame: Frame = []
        for key in self.layout.keys:
            hue = (key.col / self.layout.cols + now * self.speed) % 1.0
            r, g, b = colorsys.hsv_to_rgb(hue, 0.85, self.brightness)
            frame.append((int(r * 255), int(g * 255), int(b * 255)))
        return frame


class SpectrumBeatEffect:
    def __init__(
        self,
        layout: Layout,
        palette: str = "catppuccin",
        ambient: float = 0.03,
        beat_gain: float = 0.65,
        gamma: float = 1.6,
    ):
        self.layout = layout
        self.palette = palette
        self.ambient = ambient
        self.beat_gain = beat_gain
        self.gamma = gamma
        self._pulse = 0.0
        self._last_now = 0.0

    def render(self, now: float, audio: AudioState) -> Frame:
        dt = max(0.0, now - self._last_now)
        self._last_now = now
        self._pulse = max(self._pulse - dt * 4.0, 0.0)
        if audio.beat:
            self._pulse = min(1.0, self._pulse + self.beat_gain * max(0.2, audio.beat_strength))

        frame: Frame = []
        levels = np.asarray(audio.levels, dtype=np.float32)
        for key in self.layout.keys:
            band = min(key.col, len(levels) - 1)
            level = float(max(self.ambient, levels[band] ** self.gamma))
            base = palette_color(self.palette, key.col / max(1, self.layout.cols - 1))
            row_shade = 1.0 - 0.08 * key.row
            pulse = self._pulse * row_shade
            color = tuple(
                min(255, int(channel * level * row_shade + 255 * pulse * 0.5))
                for channel in base
            )
            frame.append(color)
        return frame


def make_effect(name: str, layout: Layout, **params) -> Effect:
    if name == "static":
        return StaticEffect(tuple(params.get("color", (255, 255, 255))))
    if name == "rainbow":
        return RainbowEffect(
            layout,
            speed=float(params.get("speed", 1.0)),
            brightness=float(params.get("brightness", 1.0)),
        )
    if name in {"spectrum", "spectrum_beat", "audio"}:
        return SpectrumBeatEffect(
            layout,
            palette=str(params.get("palette", "catppuccin")),
            ambient=float(params.get("ambient", 0.03)),
            beat_gain=float(params.get("beat_gain", 0.65)),
        )
    raise ValueError(f"unknown effect: {name}")
