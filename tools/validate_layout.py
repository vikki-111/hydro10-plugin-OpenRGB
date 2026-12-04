from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LAYOUT_PATH = ROOT / "layout" / "hydra10.json"
OPENRGB_KEY = re.compile(r"^KEY_EN_[A-Z0-9_]+$")
KEYD_KEY = re.compile(r"^[a-z0-9_]+$")
EVDEV_KEY = re.compile(r"^KEY_[A-Z0-9_]+$")


class LayoutError(ValueError):
    pass


def load_layout(path: Path = LAYOUT_PATH) -> dict[str, Any]:
    return json.loads(path.read_text())


def validate_layout(data: dict[str, Any]) -> None:
    if data.get("name") != "Portronics Hydra 10":
        raise LayoutError("name must be 'Portronics Hydra 10'")
    if data.get("vid") != "258a" or data.get("pid") != "010c":
        raise LayoutError("vid/pid must be 258a/010c")
    rows = data.get("rows")
    cols = data.get("cols")
    if rows != 5 or cols != 15:
        raise LayoutError("rows/cols must be 5/15")

    keys = data.get("keys")
    if not isinstance(keys, list) or len(keys) != 68:
        raise LayoutError("keys must contain exactly 68 entries")

    ids: set[str] = set()
    positions: set[tuple[int, int]] = set()
    leds: set[int] = set()

    for index, key in enumerate(keys):
        for field in ("id", "label", "openrgb", "row", "col", "led"):
            if field not in key:
                raise LayoutError(f"key {index} missing {field}")

        key_id = key["id"]
        if not isinstance(key_id, str) or not key_id:
            raise LayoutError(f"key {index} has invalid id")
        if key_id in ids:
            raise LayoutError(f"duplicate id: {key_id}")
        ids.add(key_id)

        if not isinstance(key["label"], str) or not key["label"]:
            raise LayoutError(f"key {key_id} has empty label")
        if not OPENRGB_KEY.match(key["openrgb"]):
            raise LayoutError(f"key {key_id} has invalid openrgb name")

        row = key["row"]
        col = key["col"]
        led = key["led"]
        if not isinstance(row, int) or not 0 <= row < rows:
            raise LayoutError(f"key {key_id} row out of range")
        if not isinstance(col, int) or not 0 <= col < cols:
            raise LayoutError(f"key {key_id} col out of range")
        if not isinstance(led, int) or not 0 <= led < 126:
            raise LayoutError(f"key {key_id} led out of range")
        if (row, col) in positions:
            raise LayoutError(f"duplicate position: {row},{col}")
        positions.add((row, col))
        if led in leds:
            raise LayoutError(f"duplicate led index: {led}")
        leds.add(led)

        remappable = key_id != "fn"
        if remappable:
            if not isinstance(key.get("keyd"), str) or not KEYD_KEY.match(key["keyd"]):
                raise LayoutError(f"key {key_id} missing valid keyd name")
            if not isinstance(key.get("evdev"), str) or not EVDEV_KEY.match(key["evdev"]):
                raise LayoutError(f"key {key_id} missing valid evdev name")
        else:
            if key.get("keyd") is not None or key.get("evdev") is not None:
                raise LayoutError("fn must not have keyd/evdev names")

    if max(leds) != 95:
        raise LayoutError(f"expected max led index 95, got {max(leds)}")
