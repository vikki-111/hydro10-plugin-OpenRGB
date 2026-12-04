from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
LAYOUT_PATH = ROOT / "layout" / "hydra10.json"
REPORT_SIZE = 520
LED_SLOTS = 126


def load_led_indices(path: Path = LAYOUT_PATH) -> list[int]:
    data = json.loads(path.read_text())
    return [key["led"] for key in data["keys"]]


def build_direct_frame(
    colors: Sequence[tuple[int, int, int]],
    led_indices: Sequence[int],
) -> bytes:
    if len(colors) != len(led_indices):
        raise ValueError("colors and led_indices must have the same length")

    frame = bytearray(REPORT_SIZE)
    frame[0] = 0x06
    frame[1] = 0x08
    frame[4] = 0x01
    frame[6] = 0x7A
    frame[7] = 0x01

    for color, led_index in zip(colors, led_indices):
        if not 0 <= led_index < LED_SLOTS:
            raise ValueError(f"led index out of range: {led_index}")
        red, green, blue = color
        offset = 8 + led_index * 3
        frame[offset : offset + 3] = bytes((red, green, blue))

    return bytes(frame)


def build_zero_frame(led_indices: Sequence[int]) -> bytes:
    return build_direct_frame([(0, 0, 0)] * len(led_indices), led_indices)


def build_info_query() -> bytes:
    frame = bytearray(REPORT_SIZE)
    frame[0:7] = bytes((0x06, 0x82, 0x01, 0x00, 0x01, 0x00, 0x06))
    return bytes(frame)


def solid_colors(count: int, color: tuple[int, int, int]) -> list[tuple[int, int, int]]:
    return [color] * count


def row_pattern(count: int) -> list[tuple[int, int, int]]:
    return [(255, 0, 0) if index < 15 else (0, 0, 0) for index in range(count)]
