# Hydra 10 Effects Companion (M2–M3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an effects-first Python daemon and CLI that drives the 68-key Hydra 10 over the OpenRGB SDK, with a working **spectrum + beat music visualizer**, static and animated presets, profiles, and a systemd user service.

**Architecture:** A Python package (`hydra10`) connects to OpenRGB's SDK, discovers the `Portronics Hydra 10` virtual controller, and streams 68-color frames. A daemon owns the effect loop, audio capture (PipeWire monitor via `parec`), FFT spectrum analysis, beat detection, and profile persistence. A CLI starts effects, lists audio sources, checks the environment, and runs the daemon. Keyd remapping is out of scope.

**Tech Stack:** Python 3.12, uv, NumPy, `openrgb-python` (OpenRGB SDK client), Click, Rich, tomli-w, PipeWire/PulseAudio tools (`pactl`, `parec`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-04-hydra10-control-center-design.md`

## Global Constraints

- Effects-first: **no keyd**, no remapping, no layer editor, no privileged helpers.
- Per-key effects require **wired USB-C** and the OpenRGB plugin; do not write HID directly from the companion.
- OpenRGB must run with **`--server`** and **`Server.all_controllers=true`**; the SDK only exposes plugin controllers when that setting is true.
- The plugin exposes **68 LEDs in physical key order**; frames are 68 RGB tuples.
- Audio capture is **local-only**; default to the PipeWire/Pulse monitor source. Never upload audio.
- 20–30 FPS target; drop stale audio/frames rather than block.
- Python **3.12** via uv (the tested `openrgb-python` path); do not rely on the system 3.14 interpreter.
- Keyd is not installed or modified by this plan.

## Review Focus

1. **No monitor/low audio:** the daemon must not crash or emit random beats when the selected monitor is silent or unavailable; `doctor` must explain how to pick a source.
2. **False beats on steady tones:** beat detection must use adaptive spectral flux with cooldown, not raw volume; a sustained tone must not strobe.
3. **Stale audio/backpressure:** audio capture must not grow an unbounded queue; the render loop drops stale frames.
4. **OpenRGB disconnect/reconnect:** the daemon retries the SDK and does not crash when OpenRGB restarts.
5. **Frame correctness:** every frame has exactly 68 colors; column mapping and beat pulses are deterministic and covered by golden tests.

---

### Task 1: Package scaffold, layout model, and palette

**Files:**
- Create: `pyproject.toml`
- Create: `.python-version`
- Create: `src/hydra10/__init__.py`
- Create: `src/hydra10/config.py`
- Create: `src/hydra10/layout.py`
- Create: `src/hydra10/palette.py`
- Create: `src/hydra10/data/hydra10.json` (copy of `layout/hydra10.json`)
- Test: `tests/test_layout_model.py`
- Test: `tests/test_palette.py`

**Interfaces:**
- Consumes: `layout/hydra10.json`.
- Produces: `load_layout() -> Layout`; `Key(index, id, label, row, col, led)`; `Layout.keys`, `.rows`, `.cols`, `.key_at(row,col)`, `.column(col)`; `PALETTES`, `palette_color(name, t)`.

- [ ] **Step 1: Write the failing layout test**

Create `tests/test_layout_model.py`:

```python
from pathlib import Path

from hydra10.layout import load_layout

ROOT = Path(__file__).resolve().parents[1]


def test_layout_has_68_keys_in_physical_order():
    layout = load_layout()
    assert len(layout.keys) == 68
    assert layout.rows == 5
    assert layout.cols == 15
    assert layout.keys[0].label == "Esc"
    assert layout.keys[0].led == 1
    assert layout.keys[-1].label == "Right Arrow"
    assert layout.keys[-1].led == 95
    assert layout.key_at(0, 0).label == "Esc"
    assert layout.key_at(4, 14).label == "Right Arrow"


def test_packaged_layout_matches_repo_layout():
    packaged = (Path(__file__).resolve().parents[1] / "src/hydra10/data/hydra10.json").read_text()
    canonical = (ROOT / "layout/hydra10.json").read_text()
    assert packaged == canonical
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_layout_model.py -v`

Expected: FAIL because the package and data file do not exist.

- [ ] **Step 3: Write the package metadata and copy the layout data**

Create `pyproject.toml`:

```toml
[project]
name = "hydra10"
version = "0.1.0"
description = "Effects companion for the Portronics Hydra 10"
requires-python = ">=3.12,<3.13"
dependencies = [
    "click>=8.1",
    "numpy>=2.0",
    "openrgb-python>=0.3.8",
    "rich>=13.0",
    "tomli-w>=1.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[project.scripts]
hydra10 = "hydra10.cli:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/hydra10"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

Create `.python-version` with `3.12`.

Create `src/hydra10/__init__.py` (empty).

Create `src/hydra10/config.py`:

```python
from pathlib import Path
import os

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hydra10"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "hydra10"
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "hydra10"
CONFIG_PATH = CONFIG_DIR / "config.toml"
SOCKET_PATH = RUNTIME_DIR / "daemon.sock"
```

Copy the canonical layout into the package:

```bash
mkdir -p src/hydra10/data
cp layout/hydra10.json src/hydra10/data/hydra10.json
```

- [ ] **Step 4: Write the layout model**

Create `src/hydra10/layout.py`:

```python
from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.resources import files
from typing import Iterable


@dataclass(frozen=True)
class Key:
    index: int
    id: str
    label: str
    row: int
    col: int
    led: int


@dataclass(frozen=True)
class Layout:
    keys: tuple[Key, ...]
    rows: int
    cols: int

    def key_at(self, row: int, col: int) -> Key:
        for key in self.keys:
            if key.row == row and key.col == col:
                return key
        raise KeyError((row, col))

    def column(self, col: int) -> Iterable[Key]:
        return (key for key in self.keys if key.col == col)


def load_layout() -> Layout:
    data = json.loads(files("hydra10").joinpath("data/hydra10.json").read_text())
    keys = tuple(
        Key(
            index=index,
            id=entry["id"],
            label=entry["label"],
            row=entry["row"],
            col=entry["col"],
            led=entry["led"],
        )
        for index, entry in enumerate(data["keys"])
    )
    return Layout(keys=keys, rows=data["rows"], cols=data["cols"])
```

- [ ] **Step 5: Write the palette**

Create `src/hydra10/palette.py`:

```python
from __future__ import annotations

Color = tuple[int, int, int]

PALETTES: dict[str, list[Color]] = {
    "catppuccin": [
        (245, 224, 220),
        (242, 205, 205),
        (245, 194, 231),
        (203, 166, 247),
        (243, 139, 168),
        (235, 160, 172),
        (250, 179, 135),
        (249, 226, 175),
        (166, 227, 161),
        (148, 226, 213),
        (137, 220, 235),
        (116, 199, 236),
        (137, 180, 250),
        (180, 190, 254),
    ],
    "warm": [
        (255, 214, 102),
        (255, 170, 80),
        (255, 120, 70),
        (255, 70, 90),
        (200, 50, 120),
    ],
    "ice": [
        (220, 245, 255),
        (150, 220, 255),
        (90, 180, 255),
        (80, 120, 255),
        (140, 90, 255),
    ],
}


def _clamp(value: float) -> int:
    return max(0, min(255, int(round(value))))


def palette_color(name: str, t: float) -> Color:
    colors = PALETTES.get(name, PALETTES["catppuccin"])
    t = max(0.0, min(1.0, t))
    if len(colors) == 1:
        return colors[0]
    scaled = t * (len(colors) - 1)
    index = min(int(scaled), len(colors) - 2)
    fraction = scaled - index
    start, end = colors[index], colors[index + 1]
    return tuple(_clamp(a + (b - a) * fraction) for a, b in zip(start, end))
```

- [ ] **Step 6: Write the palette test**

Create `tests/test_palette.py`:

```python
from hydra10.palette import PALETTES, palette_color


def test_palette_endpoints_are_exact():
    assert palette_color("catppuccin", 0.0) == PALETTES["catppuccin"][0]
    assert palette_color("catppuccin", 1.0) == PALETTES["catppuccin"][-1]


def test_unknown_palette_falls_back_to_catppuccin():
    assert palette_color("does-not-exist", 0.5) == palette_color("catppuccin", 0.5)
```

- [ ] **Step 7: Sync dependencies and run the tests**

Run:

```bash
uv sync --extra dev
uv run pytest tests/test_layout_model.py tests/test_palette.py -v
```

Expected: 4 passed.

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml .python-version src/hydra10 tests/test_layout_model.py tests/test_palette.py
git commit -m "feat: add effects companion package, layout model, and palette"
```

---

### Task 2: OpenRGB SDK transport

**Files:**
- Create: `src/hydra10/sdk.py`
- Test: `tests/test_sdk.py`

**Interfaces:**
- Consumes: `openrgb.OpenRGBClient`, `openrgb.utils.RGBColor`.
- Produces: `DEVICE_NAME`, `TransportError`, `OpenRGBTransport.connect()`, `.set_colors(colors)`, `.close()`, `.is_connected()`; `FakeTransport` in tests.

- [ ] **Step 1: Write the failing transport test**

Create `tests/test_sdk.py`:

```python
import pytest

from hydra10.sdk import DEVICE_NAME, OpenRGBTransport, TransportError


class FakeDevice:
    def __init__(self):
        self.frames = []

    def set_colors(self, colors, fast=False):
        self.frames.append((list(colors), fast))


class FakeClient:
    def __init__(self, devices=None):
        self.devices = devices or []
        self.closed = False

    def get_devices_by_name(self, name):
        return self.devices

    def close(self):
        self.closed = True


def test_connect_selects_hydra_and_sends_68_colors():
    device = FakeDevice()
    transport = OpenRGBTransport(client_factory=lambda name: FakeClient([device]))
    transport.connect()
    colors = [(index, 0, 0) for index in range(68)]
    transport.set_colors(colors)
    assert device.frames
    sent, fast = device.frames[-1]
    assert len(sent) == 68
    assert sent[0].red == 0
    assert fast is True


def test_connect_raises_when_device_missing():
    transport = OpenRGBTransport(client_factory=lambda name: FakeClient([]))
    with pytest.raises(TransportError, match=DEVICE_NAME):
        transport.connect()


def test_set_colors_rejects_wrong_length():
    device = FakeDevice()
    transport = OpenRGBTransport(client_factory=lambda name: FakeClient([device]))
    transport.connect()
    with pytest.raises(ValueError):
        transport.set_colors([(0, 0, 0)])
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_sdk.py -v`

Expected: FAIL because `hydra10.sdk` does not exist.

- [ ] **Step 3: Write the transport**

Create `src/hydra10/sdk.py`:

```python
from __future__ import annotations

from collections.abc import Sequence
from typing import Callable

from openrgb import OpenRGBClient
from openrgb.utils import RGBColor

DEVICE_NAME = "Portronics Hydra 10"


class TransportError(RuntimeError):
    pass


class OpenRGBTransport:
    def __init__(
        self,
        client_factory: Callable[..., OpenRGBClient] = OpenRGBClient,
        device_name: str = DEVICE_NAME,
    ):
        self.client_factory = client_factory
        self.device_name = device_name
        self.client = None
        self.device = None

    def connect(self) -> None:
        self.close()
        self.client = self.client_factory(name="hydra10")
        devices = self.client.get_devices_by_name(self.device_name)
        if not devices:
            raise TransportError(
                f"{self.device_name} not found. Start OpenRGB with --server and "
                "set Server.all_controllers=true, then load the Hydra 10 plugin."
            )
        self.device = devices[0]

    def set_colors(self, colors: Sequence[tuple[int, int, int]]) -> None:
        if len(colors) != 68:
            raise ValueError(f"expected 68 colors, got {len(colors)}")
        if self.device is None:
            raise TransportError("not connected")
        self.device.set_colors([RGBColor(*color) for color in colors], fast=True)

    def is_connected(self) -> bool:
        return self.device is not None

    def close(self) -> None:
        if self.client is not None:
            self.client.close()
        self.client = None
        self.device = None
```

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_sdk.py -v`

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/hydra10/sdk.py tests/test_sdk.py
git commit -m "feat: add OpenRGB SDK transport"
```

---

### Task 3: Audio monitor capture and spectrum analysis

**Files:**
- Create: `src/hydra10/audio.py`
- Create: `src/hydra10/spectrum.py`
- Test: `tests/test_audio.py`
- Test: `tests/test_spectrum.py`

**Interfaces:**
- Consumes: `pactl`, `parec`, NumPy.
- Produces: `default_monitor() -> str | None`, `list_monitors() -> list[str]`, `ParecSource.read(frames) -> np.ndarray`, `AudioError`; `SpectrumFrame(levels, bass, energy)`, `SpectrumAnalyzer.analyze(samples) -> SpectrumFrame`, `.edges`.

- [ ] **Step 1: Write the failing spectrum test**

Create `tests/test_spectrum.py`:

```python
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_spectrum.py -v`

Expected: FAIL because `hydra10.spectrum` does not exist.

- [ ] **Step 3: Write the spectrum analyzer**

Create `src/hydra10/spectrum.py`:

```python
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
```

- [ ] **Step 4: Run the spectrum test**

Run: `uv run pytest tests/test_spectrum.py -v`

Expected: 2 passed.

- [ ] **Step 5: Write the failing audio test**

Create `tests/test_audio.py`:

```python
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
```

- [ ] **Step 6: Run the audio test to verify it fails**

Run: `uv run pytest tests/test_audio.py -v`

Expected: FAIL because `hydra10.audio` does not exist.

- [ ] **Step 7: Write the audio source**

Create `src/hydra10/audio.py`:

```python
from __future__ import annotations

import subprocess
from typing import Sequence

import numpy as np


class AudioError(RuntimeError):
    pass


def default_monitor() -> str | None:
    try:
        sink = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    return f"{sink}.monitor" if sink else None


def list_monitors() -> list[str]:
    try:
        output = subprocess.check_output(["pactl", "list", "short", "sinks"], text=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return []
    monitors = []
    for line in output.splitlines():
        fields = line.split("\t")
        if len(fields) >= 2:
            monitors.append(f"{fields[1]}.monitor")
    return monitors


class ParecSource:
    def __init__(self, monitor: str | None = None, sample_rate: int = 48000):
        self.monitor = monitor or default_monitor()
        if not self.monitor:
            raise AudioError("No monitor source found. Run `hydra10 audio devices`.")
        self.sample_rate = sample_rate
        self.process: subprocess.Popen | None = None

    def open(self) -> None:
        command = [
            "parec",
            f"--device={self.monitor}",
            "--format=float32le",
            f"--rate={self.sample_rate}",
            "--channels=1",
            "--latency-msec=20",
        ]
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read(self, frames: int) -> np.ndarray:
        if self.process is None or self.process.stdout is None:
            raise AudioError("audio source is not open")
        raw = self.process.stdout.read(frames * 4)
        if not raw:
            raise AudioError("audio source closed")
        return np.frombuffer(raw, dtype="<f4")

    def close(self) -> None:
        if self.process is not None:
            self.process.terminate()
            self.process = None
```

- [ ] **Step 8: Run the audio and spectrum tests**

Run: `uv run pytest tests/test_audio.py tests/test_spectrum.py -v`

Expected: 4 passed.

- [ ] **Step 9: Commit**

```bash
git add src/hydra10/audio.py src/hydra10/spectrum.py tests/test_audio.py tests/test_spectrum.py
git commit -m "feat: add PipeWire monitor capture and spectrum analysis"
```

---

### Task 4: Beat detection

**Files:**
- Create: `src/hydra10/beat.py`
- Test: `tests/test_beat.py`

**Interfaces:**
- Consumes: `np.ndarray` levels.
- Produces: `Beat(is_beat, strength)`; `BeatDetector.process(levels, now) -> Beat`; `.cooldown`, `.threshold`.

- [ ] **Step 1: Write the failing beat test**

Create `tests/test_beat.py`:

```python
import numpy as np

from hydra10.beat import BeatDetector


def test_click_track_triggers_beats():
    detector = BeatDetector(cooldown=0.1)
    levels = np.zeros(15, dtype=np.float32)
    beats = []
    now = 0.0
    for frame in range(60):
        if frame in (10, 30, 50):
            levels = np.ones(15, dtype=np.float32)
        else:
            levels = np.zeros(15, dtype=np.float32)
        result = detector.process(levels, now)
        if result.is_beat:
            beats.append(frame)
        now += 1 / 30
    assert 10 in beats
    assert 30 in beats
    assert 50 in beats


def test_steady_tone_does_not_trigger_beats():
    detector = BeatDetector(cooldown=0.1)
    stable = np.full(15, 0.6, dtype=np.float32)
    beats = sum(
        detector.process(stable, frame / 30).is_beat
        for frame in range(60)
    )
    assert beats == 0
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_beat.py -v`

Expected: FAIL because `hydra10.beat` does not exist.

- [ ] **Step 3: Write the beat detector**

Create `src/hydra10/beat.py`:

```python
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
```

- [ ] **Step 4: Run the beat test**

Run: `uv run pytest tests/test_beat.py -v`

Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add src/hydra10/beat.py tests/test_beat.py
git commit -m "feat: add adaptive spectral-flux beat detection"
```

---

### Task 5: Effects engine and spectrum + beat effect

**Files:**
- Create: `src/hydra10/effects.py`
- Test: `tests/test_effects.py`

**Interfaces:**
- Consumes: `Layout`, `palette_color`, `SpectrumFrame`.
- Produces: `Color`, `Frame`, `AudioState(levels, bass, beat, beat_strength, timestamp)`, `StaticEffect`, `RainbowEffect`, `SpectrumBeatEffect`, `make_effect(name, layout, **params)`.

- [ ] **Step 1: Write the failing effect test**

Create `tests/test_effects.py`:

```python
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
    layout = load_layout()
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
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_effects.py -v`

Expected: FAIL because `hydra10.effects` does not exist.

- [ ] **Step 3: Write the effects**

Create `src/hydra10/effects.py`:

```python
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
```

- [ ] **Step 4: Run the effect tests**

Run: `uv run pytest tests/test_effects.py -v`

Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/hydra10/effects.py tests/test_effects.py
git commit -m "feat: add effects engine with spectrum and beat rendering"
```

---

### Task 6: Profiles, daemon, and CLI

**Files:**
- Create: `src/hydra10/profiles.py`
- Create: `src/hydra10/daemon.py`
- Create: `src/hydra10/cli.py`
- Create: `src/hydra10/__main__.py`
- Test: `tests/test_profiles.py`
- Test: `tests/test_daemon.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: transport, audio, spectrum, beat, effects.
- Produces: `load_config()`, `save_config()`, `DEFAULT_CONFIG`; `HydraDaemon.run(max_frames=None, sleep=time.sleep)`; CLI `hydra10` commands.

- [ ] **Step 1: Write the failing profile test**

Create `tests/test_profiles.py`:

```python
from hydra10.profiles import DEFAULT_CONFIG, load_config, save_config


def test_config_roundtrip(tmp_path):
    path = tmp_path / "config.toml"
    config = dict(DEFAULT_CONFIG)
    config["audio"]["sensitivity"] = 1.7
    save_config(config, path)
    loaded = load_config(path)
    assert loaded["audio"]["sensitivity"] == 1.7
    assert loaded["effects"]["spectrum"]["type"] == "spectrum_beat"


def test_missing_config_returns_defaults(tmp_path):
    assert load_config(tmp_path / "missing.toml") == DEFAULT_CONFIG
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run pytest tests/test_profiles.py -v`

Expected: FAIL because `hydra10.profiles` does not exist.

- [ ] **Step 3: Write the profiles module**

Create `src/hydra10/profiles.py`:

```python
from __future__ import annotations

import copy
import tomllib
from pathlib import Path

import tomli_w

from hydra10.config import CONFIG_PATH

DEFAULT_CONFIG = {
    "audio": {
        "monitor": "auto",
        "sensitivity": 1.0,
        "smoothing": 0.75,
    },
    "effects": {
        "spectrum": {
            "type": "spectrum_beat",
            "palette": "catppuccin",
            "beat_gain": 0.65,
            "ambient": 0.03,
        },
        "rainbow": {
            "type": "rainbow",
            "speed": 1.0,
        },
    },
}


def load_config(path: Path = CONFIG_PATH) -> dict:
    if not path.exists():
        return copy.deepcopy(DEFAULT_CONFIG)
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    merged = copy.deepcopy(DEFAULT_CONFIG)
    for section, values in data.items():
        if isinstance(values, dict) and isinstance(merged.get(section), dict):
            merged[section].update(values)
        else:
            merged[section] = values
    return merged


def save_config(config: dict, path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomli_w.dumps(config))
```

- [ ] **Step 4: Run the profile test**

Run: `uv run pytest tests/test_profiles.py -v`

Expected: 2 passed.

- [ ] **Step 5: Write the failing daemon test**

Create `tests/test_daemon.py`:

```python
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
```

- [ ] **Step 6: Run the daemon test to verify it fails**

Run: `uv run pytest tests/test_daemon.py -v`

Expected: FAIL because `hydra10.daemon` does not exist.

- [ ] **Step 7: Write the daemon**

Create `src/hydra10/daemon.py`:

```python
from __future__ import annotations

import time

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
            except RuntimeError:
                break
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
                self.transport.connect()
                continue
            elapsed = time.monotonic() - started
            if elapsed < frame_time:
                sleep(frame_time - elapsed)
```

- [ ] **Step 8: Run the daemon test**

Run: `uv run pytest tests/test_daemon.py -v`

Expected: 1 passed.

- [ ] **Step 9: Write the CLI**

Create `src/hydra10/cli.py`:

```python
from __future__ import annotations

import socket
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from hydra10 import audio
from hydra10.beat import BeatDetector
from hydra10.config import CONFIG_PATH
from hydra10.daemon import HydraDaemon
from hydra10.effects import make_effect
from hydra10.layout import load_layout
from hydra10.profiles import DEFAULT_CONFIG, load_config, save_config
from hydra10.sdk import DEVICE_NAME, OpenRGBTransport
from hydra10.spectrum import SpectrumAnalyzer

console = Console()


@click.group()
def main() -> None:
    """Hydra 10 effects companion."""


@main.command("audio")
def audio_devices() -> None:
    """List available monitor sources."""
    monitors = audio.list_monitors()
    if not monitors:
        console.print("No monitor sources found. Is PipeWire/PulseAudio running?")
        return
    for monitor in monitors:
        console.print(monitor)


@main.command("doctor")
def doctor() -> None:
    """Check OpenRGB, plugin, and audio prerequisites."""
    issues = []
    try:
        with socket.create_connection(("127.0.0.1", 6742), timeout=1):
            pass
    except OSError:
        issues.append("OpenRGB SDK is not listening on 127.0.0.1:6742. Start `openrgb --server`.")

    try:
        config_path = Path.home() / ".config/OpenRGB/OpenRGB.json"
        text = config_path.read_text()
        if '"all_controllers": true' not in text.replace(" ", ""):
            issues.append("Set Server.all_controllers=true so the SDK exposes plugin controllers.")
    except OSError:
        issues.append("OpenRGB config not found; start OpenRGB once.")

    try:
        transport = OpenRGBTransport()
        transport.connect()
        console.print(f"OpenRGB device: {DEVICE_NAME} connected")
        transport.close()
    except Exception as error:  # noqa: BLE001 - diagnostic boundary
        issues.append(str(error))

    if not audio.list_monitors():
        issues.append("No monitor sources; check PipeWire/PulseAudio and pactl.")
    if issues:
        for issue in issues:
            console.print(f"[red]FAIL[/red] {issue}")
        raise SystemExit(1)
    console.print("[green]All checks passed[/green]")


def _run_audio_effect(
    name: str,
    monitor: str | None,
    palette: str,
    sensitivity: float,
    seconds: float | None,
) -> None:
    layout = load_layout()
    transport = OpenRGBTransport()
    transport.connect()
    source = audio.ParecSource(monitor)
    source.open()
    analyzer = SpectrumAnalyzer(sensitivity=sensitivity)
    detector = BeatDetector()
    effect_impl = make_effect(name, layout, palette=palette)
    daemon = HydraDaemon(transport, source, analyzer, detector, effect_impl)
    try:
        if seconds is None:
            daemon.run()
        else:
            daemon.run(max_frames=int(seconds * daemon.fps))
    finally:
        source.close()
        transport.close()


@main.command("effect")
@click.argument("name", default="audio")
@click.option("--monitor", default=None)
@click.option("--palette", default="catppuccin")
@click.option("--sensitivity", default=1.0, type=float)
@click.option("--seconds", default=None, type=float)
def effect(name: str, monitor: str | None, palette: str, sensitivity: float, seconds: float | None) -> None:
    """Run an effect until interrupted."""
    _run_audio_effect(name, monitor, palette, sensitivity, seconds)


@main.command("status")
def status() -> None:
    """Show the connected OpenRGB device and modes."""
    transport = OpenRGBTransport()
    transport.connect()
    device = transport.device
    table = Table(title="Hydra 10")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Device", device.name)
    table.add_row("LEDs", str(len(device.leds)))
    table.add_row("Modes", ", ".join(mode.name for mode in device.modes))
    console.print(table)
    transport.close()


@main.command("daemon")
def daemon_command() -> None:
    """Run the foreground daemon (systemd uses this)."""
    _run_audio_effect("audio", None, "catppuccin", 1.0, None)


if __name__ == "__main__":
    main()
```

Create `src/hydra10/__main__.py`:

```python
from hydra10.cli import main

if __name__ == "__main__":
    main()
```

- [ ] **Step 10: Run the profile, daemon, and CLI tests**

Run: `uv run pytest tests/test_profiles.py tests/test_daemon.py -v`

Expected: 3 passed.

Add a CLI smoke test:

```python
from click.testing import CliRunner

from hydra10.cli import main


def test_audio_devices_lists_monitors(monkeypatch):
    monkeypatch.setattr("hydra10.cli.audio.list_monitors", lambda: ["sink.monitor"])
    result = CliRunner().invoke(main, ["audio"])
    assert result.exit_code == 0
    assert "sink.monitor" in result.output
```

- [ ] **Step 11: Run the full suite**

Run: `uv run pytest -v`

Expected: all tests pass (the M0–M1 tests plus the companion tests).

- [ ] **Step 12: Commit**

```bash
git add src/hydra10 tests/test_profiles.py tests/test_daemon.py tests/test_cli.py
git commit -m "feat: add profiles, effect daemon, and CLI"
```

---

### Task 7: Packaging, systemd, and docs

**Files:**
- Create: `packaging/systemd/hydra10d.service`
- Create: `packaging/waybar/hydra10.jsonc`
- Create: `docs/effects.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: the CLI and daemon.
- Produces: a user service, a Waybar snippet, effect documentation.

- [ ] **Step 1: Write the systemd unit**

Create `packaging/systemd/hydra10d.service`:

```ini
[Unit]
Description=Hydra 10 effects daemon
After=graphical-session.target
PartOf=graphical-session.target

[Service]
ExecStart=%h/.local/bin/hydra10 daemon
Restart=on-failure
RestartSec=2

[Install]
WantedBy=graphical-session.target
```

- [ ] **Step 2: Write the Waybar snippet**

Create `packaging/waybar/hydra10.jsonc`:

```jsonc
"custom/hydra10": {
  "exec": "hydra10 status",
  "interval": 5,
  "return-type": "text",
  "tooltip": true
}
```

- [ ] **Step 3: Write the effects doc**

Create `docs/effects.md`:

```markdown
# Effects and music sync

## Start OpenRGB

The companion uses the OpenRGB SDK, not HID directly:

```sh
openrgb --startminimized --server
```

Make sure `Server.all_controllers` is `true` in `~/.config/OpenRGB/OpenRGB.json`.

## List monitor sources

```sh
hydra10 audio devices
```

If the default source is silent, pass the active sink's monitor:

```sh
hydra10 effect audio --monitor alsa_output.pci-0000_05_00.6.analog-stereo.monitor
```

## Spectrum + beat

```sh
hydra10 effect audio --palette catppuccin --sensitivity 1.2
```

The effect maps log-spaced frequency bands to the 15 keyboard columns and adds
a decaying pulse on detected beats. Static and rainbow presets are available:

```sh
hydra10 effect static
hydra10 effect rainbow
```

## Profiles

`~/.config/hydra10/config.toml` stores the monitor, sensitivity, smoothing,
palette, and beat gain. Keep audio capture local; the companion never uploads it.
```

- [ ] **Step 4: Update README**

Add an effects quick start:

````markdown
## Effects companion

```sh
uv sync
uv run hydra10 doctor
uv run hydra10 audio devices
uv run hydra10 effect audio
```

For the systemd unit, install the console script into `~/.local/bin`:

```sh
uv tool install .
hydra10 doctor
```

See `docs/effects.md` for monitor selection, profiles, and music sync.
````

- [ ] **Step 5: Validate docs and CLI**

Run:

```bash
uv sync
uv run hydra10 --help
uv run hydra10 doctor || true
```

Expected: CLI help lists `audio`, `doctor`, `effect`, `status`, and `daemon`.

- [ ] **Step 6: Commit**

```bash
git add packaging/systemd/hydra10d.service packaging/waybar/hydra10.jsonc docs/effects.md README.md
git commit -m "docs: add effects companion packaging and usage docs"
```

---

### Task 8: Hardware verification

**Files:**
- Create: `docs/m2-m3-verification.md`

**Interfaces:**
- Consumes: installed plugin, OpenRGB SDK, audio monitor, keyboard.
- Produces: a recorded pass/fail checklist for M2–M3.

- [ ] **Step 1: Start OpenRGB and check the device**

Run:

```bash
openrgb --startminimized --server > /tmp/openrgb.log 2>&1 &
echo $! > /tmp/openrgb.pid
sleep 3
uv run hydra10 status
uv run hydra10 doctor
```

Expected: `Portronics Hydra 10`, 68 LEDs, modes Off/Direct; doctor passes (or explains a fixable audio issue).

- [ ] **Step 2: Verify the default monitor and choose the active sink**

Run:

```bash
uv run hydra10 audio devices
pactl get-default-sink
```

Expected: at least one monitor is listed. If the default sink is silent, use the active analog/headphone sink's monitor in the next step.

- [ ] **Step 3: Run the spectrum + beat effect**

Play music on the selected sink, then run:

```bash
uv run hydra10 effect audio --monitor <active-monitor> --sensitivity 1.2
```

Expected:
- The keyboard shows moving frequency-band columns.
- Bass/beat pulses are visible and roughly align with the music.
- Silence does not strobe; the effect settles to the ambient level.
- Ctrl+C exits cleanly and the keyboard returns to its onboard effect.

- [ ] **Step 4: Verify static and rainbow presets**

Run:

```bash
uv run hydra10 effect static
uv run hydra10 effect rainbow
```

Expected: static fills the board; rainbow cycles smoothly. Each exits with Ctrl+C.

- [ ] **Step 5: Record the results**

Create `docs/m2-m3-verification.md`:

```markdown
# M2-M3 effects verification

**Date:** 2026-12-04
**Branch:** feature/hydra10-effects
**Host:** EndeavourOS, Hyprland, OpenRGB 1.1, PipeWire

| Check | Result |
|---|---|
| `hydra10 status` sees Portronics Hydra 10 with 68 LEDs | |
| `hydra10 doctor` passes the OpenRGB and audio checks | |
| `hydra10 audio devices` lists monitors | |
| Spectrum columns track real music | |
| Beat pulses align with real music | |
| Silence does not strobe | |
| Ctrl+C returns the keyboard to its onboard effect | |
| Static preset fills the board | |
| Rainbow preset cycles smoothly | |
```

Replace each blank with `pass`/`fail` and a note. Do not leave blanks.

- [ ] **Step 6: Commit**

```bash
git add docs/m2-m3-verification.md
git commit -m "test: record Hydra 10 effects verification"
```

---

## Plan self-review

- **Spec coverage (M2–M3):** layout/palette, SDK transport, audio monitor, FFT spectrum, beat detection, static/rainbow/spectrum effects, profiles, daemon, CLI, docs, hardware verification. Keyd is explicitly out of scope.
- **Placeholder scan:** no `TBD`/`TODO`; the verification table's blank result cells are runtime fields the executor fills with observed pass/fail.
- **Type consistency:** `Layout`/`Key`, `SpectrumFrame`, `AudioState`, `Beat`, `Frame`, `OpenRGBTransport`, and `HydraDaemon` names match across tasks.
- **Review Focus:** no-monitor/silence (Tasks 3, 4, 8), false beats (Task 4), stale audio (Task 6), reconnect (Tasks 2, 6), 68-color frames (Tasks 5, 6, 8).
