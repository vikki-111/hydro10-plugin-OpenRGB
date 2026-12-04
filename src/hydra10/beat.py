from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Beat:
    is_beat: bool
    strength: float


class BeatDetector:
    def __init__(
        self,
        history: int = 43,
        threshold: float = 1.5,
        cooldown: float = 0.12,
    ):
        self.history: deque[float] = deque(maxlen=history)
        self.threshold = threshold
        self.cooldown = cooldown
        self._previous = np.zeros(15, dtype=np.float32)
        self._last_beat = -1e9

    def process(self, levels, now: float) -> Beat:
        current = np.asarray(levels, dtype=np.float32)
        flux = float(np.maximum(current - self._previous, 0.0).sum())
        self._previous = current.copy()
        self.history.append(flux)
        mean = float(np.mean(self.history))
        std = float(np.std(self.history))
        gate = mean + self.threshold * std + 1e-6
        is_beat = flux > gate and (now - self._last_beat) >= self.cooldown
        if is_beat:
            self._last_beat = now
        strength = float(min(1.0, flux / max(gate, 1e-6)))
        return Beat(is_beat=is_beat, strength=strength)
