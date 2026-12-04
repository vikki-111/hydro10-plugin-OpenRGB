# Hydra 10 OpenRGB Plugin (M0–M1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a working OpenRGB 1.1 plugin that detects the Portronics Hydra 10 in wired mode, exposes 68 per-key LEDs, sends direct-LED frames, keeps the keyboard in direct mode, survives replug, and shows device status in its plugin tab.

**Architecture:** A dynamic OpenRGB plugin (Qt6 `Q_PLUGIN_METADATA`, plugin API 5) enumerates HID `258a:010c`, selects the vendor interface, and registers a custom `RGBController` with 68 LEDs in a 15×5 matrix. The controller builds 520-byte feature reports using a layout JSON as the single source of truth. A small read-only probe tool validates the protocol before the plugin is wired in.

**Tech Stack:** C++17, Qt6 (Core/Gui/Widgets), qmake6, hidapi-hidraw, OpenRGB 1.1 source headers, Python 3.14 + uv + pytest for layout/protocol tests and the bring-up probe.

**Spec:** `docs/superpowers/specs/2026-12-04-hydra10-control-center-design.md`

## Global Constraints

- OpenRGB **1.1**, plugin API **5**. Build against the `release_1.1` source tree.
- Plugin license: **GPL-2.0-or-later**.
- Wired USB only for per-key RGB (`258a:010c`). The 2.4 GHz dongle (`3554:fa09`) is not controlled by the plugin.
- Exactly **68 keys**, **15×5 matrix**, **126-slot RGB buffer**, **520-byte feature reports**.
- Only commands **`0x08`** (direct LED) and **`0x82`** (read info). Never `0x04` or `0x0A`.
- Keepalive: resend the last Direct frame every **1 second**.
- Layout JSON is the single source of truth. Generated C++ layout header must not be hand-edited.
- No root daemon. The udev rule grants access to the desktop user.
- Do not match other `258a:010c` keyboards. Require product string `Hydra 10` when available.
- Python tools run with `uv run --with pytest` or `uv run --with hidapi`; do not add global Python packages.

## Review Focus

These are the failure modes most likely to bite a real user. Each has a test in the task that owns the code.

1. **Another `258a:010c` keyboard is controlled by mistake** (AULA/Redragon share the ID). Expected: detection rejects product strings that do not contain `Hydra 10`. Tested in Task 7 (`matches_hydra10`).
2. **Sparse vendor LED indices produce a wrong or overflowing frame.** Expected: key 68 maps to vendor index 95, not 67; the frame stays within 520 bytes. Tested in Tasks 1 and 3.
3. **Replug leaves a stale `/dev/hidraw*` handle.** Expected: the plugin notices the closed handle, reconnects to the new path, and color updates resume. Tested in Tasks 7, 8, and 10.
4. **Direct mode drops without keepalive, or Off mode keeps resending colors.** Expected: keepalive only in Direct, once per second; Off sends zeros only. Tested in Task 3 (`should_send_keepalive`) and Task 10.
5. **Report size or report-ID mistakes** (hidapi wants the report ID as byte 0; the report is 520 bytes). Expected: exact header `06 08 00 00 01 00 7A 01`, zero padding, 520 bytes. Tested in Tasks 3 and 4 (golden frames + probe dry-run).

---

### Task 1: Layout data and validator

**Files:**
- Create: `layout/hydra10.json`
- Create: `tools/__init__.py`
- Create: `tools/validate_layout.py`
- Create: `tests/conftest.py`
- Test: `tests/test_layout.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `load_layout(path=LAYOUT_PATH) -> dict`, `validate_layout(data: dict) -> None`, `LayoutError`, `LAYOUT_PATH`. Later tasks import these.

- [ ] **Step 1: Write the failing layout test**

Create `tests/test_layout.py`:

```python
from copy import deepcopy

import pytest

from tools.validate_layout import LayoutError, load_layout, validate_layout


def test_layout_is_valid():
    validate_layout(load_layout())


def test_known_keys_and_sparse_indices():
    keys = {key["id"]: key for key in load_layout()["keys"]}
    assert len(keys) == 68
    assert keys["esc"]["led"] == 1
    assert keys["space"]["led"] == 35
    assert keys["right"]["led"] == 95
    assert keys["fn"]["keyd"] is None
    assert keys["fn"]["evdev"] is None
    assert keys["fn"]["openrgb"] == "KEY_EN_RIGHT_FUNCTION"


def test_rejects_duplicate_led_index():
    data = deepcopy(load_layout())
    data["keys"][1]["led"] = data["keys"][0]["led"]
    with pytest.raises(LayoutError, match="duplicate led"):
        validate_layout(data)


def test_rejects_missing_keyd_name_on_remappable_key():
    data = deepcopy(load_layout())
    data["keys"][0]["keyd"] = None
    with pytest.raises(LayoutError, match="keyd"):
        validate_layout(data)
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run --with pytest pytest tests/test_layout.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'tools'` or `FileNotFoundError` for `layout/hydra10.json`.

- [ ] **Step 3: Write the validator**

Create `tools/__init__.py` (empty).

Create `tests/conftest.py` so `tools` imports work from every pytest invocation:

```python
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
```

Create `tools/validate_layout.py`:

```python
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
```

- [ ] **Step 4: Write the layout data**

Create `layout/hydra10.json`:

```json
{
  "name": "Portronics Hydra 10",
  "vid": "258a",
  "pid": "010c",
  "rows": 5,
  "cols": 15,
  "keys": [
    {"id":"esc","label":"Esc","openrgb":"KEY_EN_ESCAPE","keyd":"esc","evdev":"KEY_ESC","row":0,"col":0,"led":1},
    {"id":"key_1","label":"1","openrgb":"KEY_EN_1","keyd":"1","evdev":"KEY_1","row":0,"col":1,"led":7},
    {"id":"key_2","label":"2","openrgb":"KEY_EN_2","keyd":"2","evdev":"KEY_2","row":0,"col":2,"led":13},
    {"id":"key_3","label":"3","openrgb":"KEY_EN_3","keyd":"3","evdev":"KEY_3","row":0,"col":3,"led":19},
    {"id":"key_4","label":"4","openrgb":"KEY_EN_4","keyd":"4","evdev":"KEY_4","row":0,"col":4,"led":25},
    {"id":"key_5","label":"5","openrgb":"KEY_EN_5","keyd":"5","evdev":"KEY_5","row":0,"col":5,"led":31},
    {"id":"key_6","label":"6","openrgb":"KEY_EN_6","keyd":"6","evdev":"KEY_6","row":0,"col":6,"led":37},
    {"id":"key_7","label":"7","openrgb":"KEY_EN_7","keyd":"7","evdev":"KEY_7","row":0,"col":7,"led":43},
    {"id":"key_8","label":"8","openrgb":"KEY_EN_8","keyd":"8","evdev":"KEY_8","row":0,"col":8,"led":49},
    {"id":"key_9","label":"9","openrgb":"KEY_EN_9","keyd":"9","evdev":"KEY_9","row":0,"col":9,"led":55},
    {"id":"key_0","label":"0","openrgb":"KEY_EN_0","keyd":"0","evdev":"KEY_0","row":0,"col":10,"led":61},
    {"id":"minus","label":"-_","openrgb":"KEY_EN_MINUS","keyd":"minus","evdev":"KEY_MINUS","row":0,"col":11,"led":67},
    {"id":"equals","label":"=+","openrgb":"KEY_EN_EQUALS","keyd":"equal","evdev":"KEY_EQUAL","row":0,"col":12,"led":73},
    {"id":"backspace","label":"Backspace","openrgb":"KEY_EN_BACKSPACE","keyd":"backspace","evdev":"KEY_BACKSPACE","row":0,"col":13,"led":79},
    {"id":"home","label":"Home","openrgb":"KEY_EN_HOME","keyd":"home","evdev":"KEY_HOME","row":0,"col":14,"led":91},

    {"id":"tab","label":"Tab","openrgb":"KEY_EN_TAB","keyd":"tab","evdev":"KEY_TAB","row":1,"col":0,"led":2},
    {"id":"q","label":"Q","openrgb":"KEY_EN_Q","keyd":"q","evdev":"KEY_Q","row":1,"col":1,"led":8},
    {"id":"w","label":"W","openrgb":"KEY_EN_W","keyd":"w","evdev":"KEY_W","row":1,"col":2,"led":14},
    {"id":"e","label":"E","openrgb":"KEY_EN_E","keyd":"e","evdev":"KEY_E","row":1,"col":3,"led":20},
    {"id":"r","label":"R","openrgb":"KEY_EN_R","keyd":"r","evdev":"KEY_R","row":1,"col":4,"led":26},
    {"id":"t","label":"T","openrgb":"KEY_EN_T","keyd":"t","evdev":"KEY_T","row":1,"col":5,"led":32},
    {"id":"y","label":"Y","openrgb":"KEY_EN_Y","keyd":"y","evdev":"KEY_Y","row":1,"col":6,"led":38},
    {"id":"u","label":"U","openrgb":"KEY_EN_U","keyd":"u","evdev":"KEY_U","row":1,"col":7,"led":44},
    {"id":"i","label":"I","openrgb":"KEY_EN_I","keyd":"i","evdev":"KEY_I","row":1,"col":8,"led":50},
    {"id":"o","label":"O","openrgb":"KEY_EN_O","keyd":"o","evdev":"KEY_O","row":1,"col":9,"led":56},
    {"id":"p","label":"P","openrgb":"KEY_EN_P","keyd":"p","evdev":"KEY_P","row":1,"col":10,"led":62},
    {"id":"left_bracket","label":"[","openrgb":"KEY_EN_LEFT_BRACKET","keyd":"leftbrace","evdev":"KEY_LEFTBRACE","row":1,"col":11,"led":68},
    {"id":"right_bracket","label":"]","openrgb":"KEY_EN_RIGHT_BRACKET","keyd":"rightbrace","evdev":"KEY_RIGHTBRACE","row":1,"col":12,"led":74},
    {"id":"backslash","label":"\\","openrgb":"KEY_EN_ANSI_BACK_SLASH","keyd":"backslash","evdev":"KEY_BACKSLASH","row":1,"col":13,"led":80},
    {"id":"delete","label":"Del","openrgb":"KEY_EN_DELETE","keyd":"delete","evdev":"KEY_DELETE","row":1,"col":14,"led":92},

    {"id":"capslock","label":"CapsLock","openrgb":"KEY_EN_CAPS_LOCK","keyd":"capslock","evdev":"KEY_CAPSLOCK","row":2,"col":0,"led":3},
    {"id":"a","label":"A","openrgb":"KEY_EN_A","keyd":"a","evdev":"KEY_A","row":2,"col":1,"led":9},
    {"id":"s","label":"S","openrgb":"KEY_EN_S","keyd":"s","evdev":"KEY_S","row":2,"col":2,"led":15},
    {"id":"d","label":"D","openrgb":"KEY_EN_D","keyd":"d","evdev":"KEY_D","row":2,"col":3,"led":21},
    {"id":"f","label":"F","openrgb":"KEY_EN_F","keyd":"f","evdev":"KEY_F","row":2,"col":4,"led":27},
    {"id":"g","label":"G","openrgb":"KEY_EN_G","keyd":"g","evdev":"KEY_G","row":2,"col":5,"led":33},
    {"id":"h","label":"H","openrgb":"KEY_EN_H","keyd":"h","evdev":"KEY_H","row":2,"col":6,"led":39},
    {"id":"j","label":"J","openrgb":"KEY_EN_J","keyd":"j","evdev":"KEY_J","row":2,"col":7,"led":45},
    {"id":"k","label":"K","openrgb":"KEY_EN_K","keyd":"k","evdev":"KEY_K","row":2,"col":8,"led":51},
    {"id":"l","label":"L","openrgb":"KEY_EN_L","keyd":"l","evdev":"KEY_L","row":2,"col":9,"led":57},
    {"id":"semicolon","label":";","openrgb":"KEY_EN_SEMICOLON","keyd":"semicolon","evdev":"KEY_SEMICOLON","row":2,"col":10,"led":63},
    {"id":"quote","label":"'","openrgb":"KEY_EN_QUOTE","keyd":"apostrophe","evdev":"KEY_APOSTROPHE","row":2,"col":11,"led":69},
    {"id":"enter","label":"Enter","openrgb":"KEY_EN_ANSI_ENTER","keyd":"enter","evdev":"KEY_ENTER","row":2,"col":13,"led":81},
    {"id":"pageup","label":"PgUp","openrgb":"KEY_EN_PAGE_UP","keyd":"pageup","evdev":"KEY_PAGEUP","row":2,"col":14,"led":93},

    {"id":"left_shift","label":"Left Shift","openrgb":"KEY_EN_LEFT_SHIFT","keyd":"leftshift","evdev":"KEY_LEFTSHIFT","row":3,"col":0,"led":4},
    {"id":"z","label":"Z","openrgb":"KEY_EN_Z","keyd":"z","evdev":"KEY_Z","row":3,"col":1,"led":10},
    {"id":"x","label":"X","openrgb":"KEY_EN_X","keyd":"x","evdev":"KEY_X","row":3,"col":2,"led":16},
    {"id":"c","label":"C","openrgb":"KEY_EN_C","keyd":"c","evdev":"KEY_C","row":3,"col":3,"led":22},
    {"id":"v","label":"V","openrgb":"KEY_EN_V","keyd":"v","evdev":"KEY_V","row":3,"col":4,"led":28},
    {"id":"b","label":"B","openrgb":"KEY_EN_B","keyd":"b","evdev":"KEY_B","row":3,"col":5,"led":34},
    {"id":"n","label":"N","openrgb":"KEY_EN_N","keyd":"n","evdev":"KEY_N","row":3,"col":6,"led":40},
    {"id":"m","label":"M","openrgb":"KEY_EN_M","keyd":"m","evdev":"KEY_M","row":3,"col":7,"led":46},
    {"id":"comma","label":",","openrgb":"KEY_EN_COMMA","keyd":"comma","evdev":"KEY_COMMA","row":3,"col":8,"led":52},
    {"id":"period","label":".","openrgb":"KEY_EN_PERIOD","keyd":"dot","evdev":"KEY_DOT","row":3,"col":9,"led":58},
    {"id":"slash","label":"/","openrgb":"KEY_EN_FORWARD_SLASH","keyd":"slash","evdev":"KEY_SLASH","row":3,"col":10,"led":64},
    {"id":"right_shift","label":"Right Shift","openrgb":"KEY_EN_RIGHT_SHIFT","keyd":"rightshift","evdev":"KEY_RIGHTSHIFT","row":3,"col":12,"led":82},
    {"id":"up","label":"Up Arrow","openrgb":"KEY_EN_UP_ARROW","keyd":"up","evdev":"KEY_UP","row":3,"col":13,"led":88},
    {"id":"pagedown","label":"PgDn","openrgb":"KEY_EN_PAGE_DOWN","keyd":"pagedown","evdev":"KEY_PAGEDOWN","row":3,"col":14,"led":94},

    {"id":"left_control","label":"Left Ctrl","openrgb":"KEY_EN_LEFT_CONTROL","keyd":"leftcontrol","evdev":"KEY_LEFTCTRL","row":4,"col":0,"led":5},
    {"id":"left_meta","label":"Left Win","openrgb":"KEY_EN_LEFT_WINDOWS","keyd":"leftmeta","evdev":"KEY_LEFTMETA","row":4,"col":1,"led":11},
    {"id":"left_alt","label":"Left Alt","openrgb":"KEY_EN_LEFT_ALT","keyd":"leftalt","evdev":"KEY_LEFTALT","row":4,"col":2,"led":17},
    {"id":"space","label":"Space","openrgb":"KEY_EN_SPACE","keyd":"space","evdev":"KEY_SPACE","row":4,"col":6,"led":35},
    {"id":"right_alt","label":"Right Alt","openrgb":"KEY_EN_RIGHT_ALT","keyd":"rightalt","evdev":"KEY_RIGHTALT","row":4,"col":9,"led":53},
    {"id":"fn","label":"Fn","openrgb":"KEY_EN_RIGHT_FUNCTION","keyd":null,"evdev":null,"row":4,"col":10,"led":59},
    {"id":"right_control","label":"Right Ctrl","openrgb":"KEY_EN_RIGHT_CONTROL","keyd":"rightcontrol","evdev":"KEY_RIGHTCTRL","row":4,"col":11,"led":65},
    {"id":"left","label":"Left Arrow","openrgb":"KEY_EN_LEFT_ARROW","keyd":"left","evdev":"KEY_LEFT","row":4,"col":12,"led":83},
    {"id":"down","label":"Down Arrow","openrgb":"KEY_EN_DOWN_ARROW","keyd":"down","evdev":"KEY_DOWN","row":4,"col":13,"led":89},
    {"id":"right","label":"Right Arrow","openrgb":"KEY_EN_RIGHT_ARROW","keyd":"right","evdev":"KEY_RIGHT","row":4,"col":14,"led":95}
  ]
}
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_layout.py -v`

Expected: 4 passed.

- [ ] **Step 6: Commit**

```bash
git add layout/hydra10.json tools/__init__.py tools/validate_layout.py tests/conftest.py tests/test_layout.py
git commit -m "feat: add Hydra 10 layout data and validator"
```

---

### Task 2: Layout header generator

**Files:**
- Create: `tools/gen_layout_header.py`
- Test: `tests/test_gen_layout.py`
- Generated: `plugin/src/Hydra10Layout.h`

**Interfaces:**
- Consumes: `tools.validate_layout.load_layout`, `validate_layout`.
- Produces: `plugin/src/Hydra10Layout.h` with `hydra10::KEY_COUNT` (from `Hydra10Protocol.h`), `MATRIX_WIDTH`, `MATRIX_HEIGHT`, `MAX_LED_INDEX`, `KeyDef`, `KEYS`, `LED_INDICES`, `MATRIX`.

- [ ] **Step 1: Write the failing generator test**

Create `tests/test_gen_layout.py`:

```python
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_generates_expected_header(tmp_path):
    output = tmp_path / "Hydra10Layout.h"
    env = {**os.environ, "HYDRA10_OUT": str(output)}
    subprocess.run(
        [sys.executable, str(ROOT / "tools" / "gen_layout_header.py")],
        check=True,
        env=env,
    )
    text = output.read_text()
    assert '#include "Hydra10Protocol.h"' in text
    assert "constexpr std::size_t MATRIX_WIDTH = 15;" in text
    assert "constexpr std::size_t MATRIX_HEIGHT = 5;" in text
    assert "constexpr std::uint8_t MAX_LED_INDEX = 95;" in text
    assert "const std::array<KeyDef, KEY_COUNT> KEYS" in text
    assert text.count("    {KEY_EN_") == 68
    assert "constexpr std::array<std::uint8_t, KEY_COUNT> LED_INDICES" in text
    assert "constexpr std::array<std::uint32_t, MATRIX_WIDTH * MATRIX_HEIGHT> MATRIX" in text
    assert "0xFFFFFFFF" in text
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run --with pytest pytest tests/test_gen_layout.py -v`

Expected: FAIL because `tools/gen_layout_header.py` does not exist.

- [ ] **Step 3: Write the generator**

Create `tools/gen_layout_header.py`:

```python
#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.validate_layout import load_layout, validate_layout  # noqa: E402

DEFAULT_OUT = ROOT / "plugin" / "src" / "Hydra10Layout.h"


def main() -> None:
    data = load_layout()
    validate_layout(data)

    keys = data["keys"]
    rows = data["rows"]
    cols = data["cols"]
    matrix = [0xFFFFFFFF] * (rows * cols)
    for index, key in enumerate(keys):
        matrix[key["row"] * cols + key["col"]] = index

    lines: list[str] = []
    lines.append("// Generated by tools/gen_layout_header.py. Do not edit.")
    lines.append("#pragma once")
    lines.append("")
    lines.append("#include <array>")
    lines.append("#include <cstdint>")
    lines.append("")
    lines.append('#include "Hydra10Protocol.h"')
    lines.append('#include "RGBControllerKeyNames.h"')
    lines.append("")
    lines.append("namespace hydra10 {")
    lines.append(f"constexpr std::size_t MATRIX_WIDTH = {cols};")
    lines.append(f"constexpr std::size_t MATRIX_HEIGHT = {rows};")
    lines.append(f"constexpr std::uint8_t MAX_LED_INDEX = {max(k['led'] for k in keys)};")
    lines.append("")
    lines.append("struct KeyDef")
    lines.append("{")
    lines.append("    const char* name;")
    lines.append("    std::uint8_t row;")
    lines.append("    std::uint8_t col;")
    lines.append("    std::uint8_t led;")
    lines.append("    const char* keyd;")
    lines.append("};")
    lines.append("")
    lines.append("const std::array<KeyDef, KEY_COUNT> KEYS = {{")
    for key in keys:
        keyd = f'"{key["keyd"]}"' if key["keyd"] is not None else "nullptr"
        lines.append(
            f'    {{{key["openrgb"]}, {key["row"]}, {key["col"]}, '
            f'{key["led"]}, {keyd}}},'
        )
    lines.append("}};")
    lines.append("")
    lines.append("constexpr std::array<std::uint8_t, KEY_COUNT> LED_INDICES = {{")
    lines.append("    " + ", ".join(str(key["led"]) for key in keys))
    lines.append("}};")
    lines.append("")
    lines.append(
        "constexpr std::array<std::uint32_t, MATRIX_WIDTH * MATRIX_HEIGHT> MATRIX = {{"
    )
    for row in range(rows):
        values = matrix[row * cols : (row + 1) * cols]
        formatted = ", ".join(
            "0xFFFFFFFF" if value == 0xFFFFFFFF else str(value) for value in values
        )
        lines.append(f"    {formatted},")
    lines.append("}};")
    lines.append("")
    lines.append("} // namespace hydra10")
    lines.append("")

    output = Path(os.environ.get("HYDRA10_OUT", DEFAULT_OUT))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines))
    print(f"wrote {output} ({len(keys)} keys, {rows}x{cols} matrix)")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run the generator test**

Run: `uv run --with pytest pytest tests/test_gen_layout.py -v`

Expected: 1 passed.

- [ ] **Step 5: Generate the real header**

Run: `uv run python tools/gen_layout_header.py`

Expected: `wrote .../plugin/src/Hydra10Layout.h (68 keys, 5x15 matrix)`.

- [ ] **Step 6: Commit**

```bash
git add tools/gen_layout_header.py tests/test_gen_layout.py plugin/src/Hydra10Layout.h
git commit -m "feat: generate OpenRGB layout header from JSON"
```

---

### Task 3: Protocol module and tests

**Files:**
- Create: `plugin/src/Hydra10Protocol.h`
- Create: `plugin/src/Hydra10Protocol.cpp`
- Test: `tests/cpp/test_protocol.cpp`
- Test: `tests/test_safety.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `hydra10::REPORT_SIZE`, `LED_SLOTS`, `KEY_COUNT`, `Rgb`, `Frame`, `Colors`, `LedIndices`, `build_direct_frame`, `build_zero_frame`, `build_info_query`, `is_direct_frame`, `is_zero_frame`, `should_send_keepalive`.

- [ ] **Step 1: Write the failing protocol test**

Create `tests/cpp/test_protocol.cpp`:

```cpp
#include "Hydra10Protocol.h"

#include <cassert>
#include <chrono>
#include <iostream>

int main()
{
    using namespace hydra10;

    static_assert(REPORT_SIZE == 520);
    static_assert(KEY_COUNT == 68);
    static_assert(LED_SLOTS == 126);

    Colors colors{};
    LedIndices leds{};
    leds[0] = 1;
    colors[0] = {0x12, 0x34, 0x56};
    leds[1] = 95;
    colors[1] = {0xAA, 0xBB, 0xCC};

    Frame frame = build_direct_frame(colors, leds);
    assert(frame.size() == 520);
    assert(frame[0] == 0x06);
    assert(frame[1] == 0x08);
    assert(frame[2] == 0x00);
    assert(frame[3] == 0x00);
    assert(frame[4] == 0x01);
    assert(frame[5] == 0x00);
    assert(frame[6] == 0x7A);
    assert(frame[7] == 0x01);
    assert(frame[8 + 1 * 3] == 0x12);
    assert(frame[8 + 1 * 3 + 1] == 0x34);
    assert(frame[8 + 1 * 3 + 2] == 0x56);
    assert(frame[8 + 95 * 3] == 0xAA);
    assert(frame[8 + 95 * 3 + 1] == 0xBB);
    assert(frame[8 + 95 * 3 + 2] == 0xCC);
    assert(frame[8] == 0x00);
    assert(frame[519] == 0x00);
    assert(is_direct_frame(frame));
    assert(!is_zero_frame(frame));

    Frame zero = build_zero_frame();
    assert(is_zero_frame(zero));

    Frame query = build_info_query();
    assert(query.size() == 520);
    assert(query[0] == 0x06);
    assert(query[1] == 0x82);
    assert(query[2] == 0x01);
    assert(query[3] == 0x00);
    assert(query[4] == 0x01);
    assert(query[5] == 0x00);
    assert(query[6] == 0x06);

    assert(should_send_keepalive(true, std::chrono::milliseconds(1001)));
    assert(!should_send_keepalive(true, std::chrono::milliseconds(999)));
    assert(!should_send_keepalive(false, std::chrono::milliseconds(5000)));

    std::cout << "protocol tests passed\n";
    return 0;
}
```

Create `tests/test_safety.py`:

```python
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_protocol_has_no_persistent_config_commands():
    source = (ROOT / "plugin" / "src" / "Hydra10Protocol.cpp").read_text().lower()
    assert "0x04" not in source
    assert "0x0a" not in source
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```bash
g++ -std=c++17 -Wall -Wextra -Iplugin/src tests/cpp/test_protocol.cpp plugin/src/Hydra10Protocol.cpp -o /tmp/hydra10_protocol_test
```

Expected: FAIL because `Hydra10Protocol.h` does not exist.

Also run: `uv run --with pytest pytest tests/test_safety.py -v`

Expected: FAIL because the protocol file does not exist.

- [ ] **Step 3: Write the protocol header**

Create `plugin/src/Hydra10Protocol.h`:

```cpp
#pragma once

#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>

namespace hydra10 {

constexpr std::size_t REPORT_SIZE = 520;
constexpr std::size_t LED_SLOTS = 126;
constexpr std::size_t KEY_COUNT = 68;
constexpr std::uint8_t REPORT_ID = 0x06;
constexpr std::uint8_t CMD_DIRECT = 0x08;
constexpr std::uint8_t CMD_INFO = 0x82;

struct Rgb
{
    std::uint8_t r = 0;
    std::uint8_t g = 0;
    std::uint8_t b = 0;
};

using Frame = std::array<std::uint8_t, REPORT_SIZE>;
using Colors = std::array<Rgb, KEY_COUNT>;
using LedIndices = std::array<std::uint8_t, KEY_COUNT>;

Frame build_direct_frame(const Colors& colors, const LedIndices& led_indices);
Frame build_zero_frame();
Frame build_info_query();
bool is_direct_frame(const Frame& frame);
bool is_zero_frame(const Frame& frame);
bool should_send_keepalive(bool direct_mode, std::chrono::milliseconds since_last_update);

} // namespace hydra10
```

- [ ] **Step 4: Write the protocol implementation**

Create `plugin/src/Hydra10Protocol.cpp`:

```cpp
#include "Hydra10Protocol.h"

namespace hydra10 {

namespace {

Frame make_header(std::uint8_t command, std::uint16_t length)
{
    Frame frame{};
    frame[0] = REPORT_ID;
    frame[1] = command;
    frame[2] = 0x00;
    frame[3] = 0x00;
    frame[4] = 0x01;
    frame[5] = 0x00;
    frame[6] = static_cast<std::uint8_t>(length & 0xFF);
    frame[7] = static_cast<std::uint8_t>((length >> 8) & 0xFF);
    return frame;
}

} // namespace

Frame build_direct_frame(const Colors& colors, const LedIndices& led_indices)
{
    Frame frame = make_header(CMD_DIRECT, 0x017A);

    for (std::size_t index = 0; index < KEY_COUNT; ++index)
    {
        const std::size_t offset = 8 + static_cast<std::size_t>(led_indices[index]) * 3;
        if (offset + 2 >= frame.size())
        {
            continue;
        }

        frame[offset]     = colors[index].r;
        frame[offset + 1] = colors[index].g;
        frame[offset + 2] = colors[index].b;
    }

    return frame;
}

Frame build_zero_frame()
{
    return build_direct_frame(Colors{}, LedIndices{});
}

Frame build_info_query()
{
    Frame frame{};
    frame[0] = REPORT_ID;
    frame[1] = CMD_INFO;
    frame[2] = 0x01;
    frame[3] = 0x00;
    frame[4] = 0x01;
    frame[5] = 0x00;
    frame[6] = 0x06;
    return frame;
}

bool is_direct_frame(const Frame& frame)
{
    return frame[0] == REPORT_ID && frame[1] == CMD_DIRECT;
}

bool is_zero_frame(const Frame& frame)
{
    if (!is_direct_frame(frame))
    {
        return false;
    }

    for (std::size_t index = 8; index < frame.size(); ++index)
    {
        if (frame[index] != 0)
        {
            return false;
        }
    }

    return true;
}

bool should_send_keepalive(bool direct_mode, std::chrono::milliseconds since_last_update)
{
    return direct_mode && since_last_update > std::chrono::seconds(1);
}

} // namespace hydra10
```

- [ ] **Step 5: Run the tests to verify they pass**

Run:

```bash
g++ -std=c++17 -Wall -Wextra -Iplugin/src tests/cpp/test_protocol.cpp plugin/src/Hydra10Protocol.cpp -o /tmp/hydra10_protocol_test
/tmp/hydra10_protocol_test
uv run --with pytest pytest tests/test_safety.py -v
```

Expected: `protocol tests passed` and `1 passed`.

- [ ] **Step 6: Commit**

```bash
git add plugin/src/Hydra10Protocol.h plugin/src/Hydra10Protocol.cpp tests/cpp/test_protocol.cpp tests/test_safety.py
git commit -m "feat: add testable Hydra 10 HID protocol framing"
```

---

### Task 4: Bring-up probe and Python frame builder

**Files:**
- Create: `tools/hydra10_frame.py`
- Create: `tools/probe_hydra10.py`
- Test: `tests/test_frame.py`

**Interfaces:**
- Consumes: `layout/hydra10.json`.
- Produces: `build_direct_frame(colors, led_indices) -> bytes`, `build_zero_frame(led_indices) -> bytes`, `build_info_query() -> bytes`, `load_led_indices() -> list[int]`. The probe CLI is `--list`, `--info`, `--test solid|row`, `--dry-run`, `--color RRGGBB`.

- [ ] **Step 1: Write the failing frame test**

Create `tests/test_frame.py`:

```python
import subprocess
import sys
from pathlib import Path

from tools.hydra10_frame import REPORT_SIZE, build_direct_frame, build_info_query

ROOT = Path(__file__).resolve().parents[1]


def test_direct_frame_header_and_sparse_mapping():
    frame = build_direct_frame([(0x12, 0x34, 0x56)], [1])
    assert len(frame) == REPORT_SIZE == 520
    assert frame[:8] == bytes((0x06, 0x08, 0x00, 0x00, 0x01, 0x00, 0x7A, 0x01))
    assert frame[8:11] == b"\x00\x00\x00"
    assert frame[11:14] == b"\x12\x34\x56"
    assert frame[-1] == 0


def test_info_query_header():
    frame = build_info_query()
    assert len(frame) == 520
    assert frame[:7] == bytes((0x06, 0x82, 0x01, 0x00, 0x01, 0x00, 0x06))


def test_probe_dry_run():
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "probe_hydra10.py"), "--test", "row", "--dry-run"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "06 08 00 00 01 00 7a 01" in result.stdout.lower()
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run --with pytest pytest tests/test_frame.py -v`

Expected: FAIL because `tools/hydra10_frame.py` does not exist.

- [ ] **Step 3: Write the Python frame builder**

Create `tools/hydra10_frame.py`:

```python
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
```

- [ ] **Step 4: Write the probe**

Create `tools/probe_hydra10.py`:

```python
#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.hydra10_frame import (  # noqa: E402
    build_direct_frame,
    build_info_query,
    load_led_indices,
    row_pattern,
    solid_colors,
)

VID = 0x258A
PID = 0x010C
INTERFACE = 1


def require_hid():
    try:
        import hid  # type: ignore
    except ImportError:
        sys.exit(
            "Python hidapi is missing. Run: "
            "uv run --with hidapi python tools/probe_hydra10.py --info"
        )
    return hid


def find_device(hid) -> dict | None:
    for device in hid.enumerate(VID, PID):
        if device.get("interface_number") == INTERFACE:
            return device
    return None


def print_device(device: dict) -> None:
    print(f"path:        {device.get('path')}")
    print(f"product:     {device.get('product_string')}")
    print(f"manufacturer:{device.get('manufacturer_string')}")
    print(f"interface:   {device.get('interface_number')}")
    print(f"usage_page:  {device.get('usage_page')}")
    print(f"usage:       {device.get('usage')}")


def open_device(hid, device: dict):
    handle = hid.device()
    try:
        handle.open_path(device["path"])
    except Exception as error:  # noqa: BLE001 - hidapi raises different types
        sys.exit(
            f"Could not open {device['path']}: {error}\n"
            "Install the udev rule: sudo scripts/install_udev.sh"
        )
    return handle


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only bring-up probe for the Hydra 10")
    parser.add_argument("--list", action="store_true", help="list matching HID devices")
    parser.add_argument("--info", action="store_true", help="send the 0x82 info query")
    parser.add_argument("--test", choices=("solid", "row"), help="send a direct-LED test frame")
    parser.add_argument("--color", default="ff0000", help="solid color as RRGGBB")
    parser.add_argument("--dry-run", action="store_true", help="print the frame instead of sending")
    args = parser.parse_args()

    led_indices = load_led_indices()

    if args.dry_run:
        if not args.test:
            parser.error("--dry-run requires --test")
        colors = (
            solid_colors(len(led_indices), tuple(bytes.fromhex(args.color)))
            if args.test == "solid"
            else row_pattern(len(led_indices))
        )
        frame = build_direct_frame(colors, led_indices)
        print(f"frame: {frame[:8].hex(' ')} ... {len(frame)} bytes")
        return

    hid = require_hid()

    if args.list:
        devices = list(hid.enumerate(VID, PID))
        if not devices:
            print("No 258a:010c device found. Switch to Wired mode and connect USB-C.")
            return
        for device in devices:
            print_device(device)
            print()
        return

    device = find_device(hid)
    if device is None:
        sys.exit("Hydra 10 vendor interface not found. Use Wired mode and USB-C.")

    print_device(device)
    handle = open_device(hid, device)
    try:
        if args.info:
            handle.send_feature_report(build_info_query())
            response = bytes(handle.get_feature_report(0x06, 520))
            print(f"info: {response.hex(' ')}")
            if len(response) > 13:
                print(f"model_id_byte13: 0x{response[13]:02x}")
        if args.test:
            colors = (
                solid_colors(len(led_indices), tuple(bytes.fromhex(args.color)))
                if args.test == "solid"
                else row_pattern(len(led_indices))
            )
            frame = build_direct_frame(colors, led_indices)
            handle.send_feature_report(frame)
            print(f"sent {args.test} frame ({len(frame)} bytes)")
    finally:
        handle.close()


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_frame.py -v`

Expected: 3 passed.

Also run: `uv run python tools/probe_hydra10.py --test row --dry-run`

Expected: `frame: 06 08 00 00 01 00 7a 01 ... 520 bytes`.

- [ ] **Step 6: Commit**

```bash
git add tools/hydra10_frame.py tools/probe_hydra10.py tests/test_frame.py
git commit -m "feat: add Hydra 10 frame builder and read-only probe"
```

---

### Task 5: Udev rule and installer

**Files:**
- Create: `packaging/udev/99-hydra10.rules`
- Create: `scripts/install_udev.sh`
- Test: `tests/test_udev.py`

**Interfaces:**
- Consumes: nothing.
- Produces: a udev rule that grants the desktop user access to both USB IDs; an installer that reloads udev.

- [ ] **Step 1: Write the failing udev test**

Create `tests/test_udev.py`:

```python
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_udev_rule_covers_both_ids_and_access():
    text = (ROOT / "packaging" / "udev" / "99-hydra10.rules").read_text()
    for expected in (
        'ATTRS{idVendor}=="258a"',
        'ATTRS{idProduct}=="010c"',
        'ATTRS{idVendor}=="3554"',
        'ATTRS{idProduct}=="fa09"',
        'MODE="0660"',
        'GROUP="input"',
        'TAG+="uaccess"',
    ):
        assert expected in text


def test_installer_has_valid_bash_syntax():
    subprocess.run(
        ["bash", "-n", str(ROOT / "scripts" / "install_udev.sh")],
        check=True,
    )
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run --with pytest pytest tests/test_udev.py -v`

Expected: FAIL because the rule and installer do not exist.

- [ ] **Step 3: Write the udev rule**

Create `packaging/udev/99-hydra10.rules`:

```udev
# Portronics Hydra 10 — wired vendor interface
KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="258a", ATTRS{idProduct}=="010c", MODE="0660", GROUP="input", TAG+="uaccess"
SUBSYSTEM=="usb", ATTRS{idVendor}=="258a", ATTRS{idProduct}=="010c", MODE="0660", GROUP="input", TAG+="uaccess"

# Portronics Hydra 10 — 2.4 GHz dongle (diagnostics only)
KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="3554", ATTRS{idProduct}=="fa09", MODE="0660", GROUP="input", TAG+="uaccess"
SUBSYSTEM=="usb", ATTRS{idVendor}=="3554", ATTRS{idProduct}=="fa09", MODE="0660", GROUP="input", TAG+="uaccess"
```

- [ ] **Step 4: Write the installer**

Create `scripts/install_udev.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RULE="$ROOT/packaging/udev/99-hydra10.rules"
TARGET="/etc/udev/rules.d/99-hydra10.rules"
TARGET_USER="${SUDO_USER:-$USER}"

if ! id -nG "$TARGET_USER" | tr ' ' '\n' | grep -qx input; then
    echo "Adding $TARGET_USER to the input group..."
    sudo usermod -aG input "$TARGET_USER"
    echo "Log out and back in for the group change to take effect."
fi

sudo install -Dm644 "$RULE" "$TARGET"
sudo udevadm control --reload-rules
sudo udevadm trigger

echo "Installed $TARGET"
echo "Unplug and replug the keyboard, then run:"
echo "  uv run --with hidapi python tools/probe_hydra10.py --info"
```

Make it executable: `chmod +x scripts/install_udev.sh`.

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_udev.py -v`

Expected: 2 passed.

Optional, if available: `udevadm verify packaging/udev/99-hydra10.rules`

Expected: no errors.

- [ ] **Step 6: Commit**

```bash
git add packaging/udev/99-hydra10.rules scripts/install_udev.sh tests/test_udev.py
git commit -m "feat: add Hydra 10 udev rule and installer"
```

---

### Task 6: Plugin skeleton that builds and loads

**Files:**
- Create: `plugin/hydra10_plugin.pro`
- Create: `plugin/src/OpenRGBHydra10Plugin.h`
- Create: `plugin/src/OpenRGBHydra10Plugin.cpp`
- Create: `plugin/src/Hydra10PluginWidget.h`
- Create: `plugin/src/Hydra10PluginWidget.cpp`
- Create: `plugin/build.sh`

**Interfaces:**
- Consumes: OpenRGB 1.1 source headers via `OPENRGB_SRC`.
- Produces: `build/libhydra10plugin.so`, a loadable OpenRGB plugin with a `Hydra 10` tab and a Rescan button. Later tasks add the controller.

- [ ] **Step 1: Write the qmake project**

Create `plugin/hydra10_plugin.pro`:

```qmake
QT += core gui widgets

TEMPLATE = lib
CONFIG += plugin c++17
TARGET = hydra10plugin
DESTDIR = $$PWD/build

OPENRGB_SRC = $$(OPENRGB_SRC)
isEmpty(OPENRGB_SRC) {
    error("Set OPENRGB_SRC to an OpenRGB 1.1 source tree")
}

INCLUDEPATH += \
    $$PWD/src \
    $$OPENRGB_SRC \
    $$OPENRGB_SRC/RGBController \
    $$OPENRGB_SRC/dependencies/json

LIBS += -lhidapi-hidraw

HEADERS += \
    src/OpenRGBHydra10Plugin.h \
    src/Hydra10PluginWidget.h

SOURCES += \
    src/OpenRGBHydra10Plugin.cpp \
    src/Hydra10PluginWidget.cpp
```

- [ ] **Step 2: Write the plugin widget**

Create `plugin/src/Hydra10PluginWidget.h`:

```cpp
#pragma once

#include <QString>
#include <QWidget>

#include <functional>

class QLabel;
class QPushButton;

class Hydra10PluginWidget : public QWidget
{
    Q_OBJECT

public:
    explicit Hydra10PluginWidget(QWidget* parent = nullptr);

    void SetStatus(const QString& status, const QString& detail);
    void SetRescanCallback(std::function<void()> callback);

private:
    QLabel* status_label = nullptr;
    QLabel* detail_label = nullptr;
    QPushButton* rescan_button = nullptr;
    std::function<void()> rescan_callback;
};
```

Create `plugin/src/Hydra10PluginWidget.cpp`:

```cpp
#include "Hydra10PluginWidget.h"

#include <QHBoxLayout>
#include <QLabel>
#include <QPushButton>
#include <QVBoxLayout>

Hydra10PluginWidget::Hydra10PluginWidget(QWidget* parent)
    : QWidget(parent)
{
    auto* layout = new QVBoxLayout(this);

    status_label = new QLabel("Hydra 10 not connected", this);
    detail_label = new QLabel(
        "Switch the keyboard to Wired mode and connect the USB-C cable.", this);
    detail_label->setWordWrap(true);

    rescan_button = new QPushButton("Rescan", this);
    connect(rescan_button, &QPushButton::clicked, this, [this]() {
        if (rescan_callback)
        {
            rescan_callback();
        }
    });

    auto* button_row = new QHBoxLayout();
    button_row->addWidget(rescan_button);
    button_row->addStretch();

    layout->addWidget(status_label);
    layout->addWidget(detail_label);
    layout->addLayout(button_row);
    layout->addStretch();
}

void Hydra10PluginWidget::SetStatus(const QString& status, const QString& detail)
{
    status_label->setText(status);
    detail_label->setText(detail);
}

void Hydra10PluginWidget::SetRescanCallback(std::function<void()> callback)
{
    rescan_callback = std::move(callback);
}
```

- [ ] **Step 3: Write the plugin skeleton**

Create `plugin/src/OpenRGBHydra10Plugin.h`:

```cpp
#pragma once

#include <QObject>
#include <QTimer>
#include <QWidget>

#include "OpenRGBPluginInterface.h"

class Hydra10PluginWidget;

class OpenRGBHydra10Plugin : public QObject, public OpenRGBPluginInterface
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID OpenRGBPluginInterface_IID)
    Q_INTERFACES(OpenRGBPluginInterface)

public:
    OpenRGBHydra10Plugin();
    ~OpenRGBHydra10Plugin() override;

    OpenRGBPluginInfo GetPluginInfo() override;
    unsigned int GetPluginAPIVersion() override;
    void Load(OpenRGBPluginAPIInterface* plugin_api_ptr) override;
    QWidget* GetWidget() override;
    QMenu* GetTrayMenu() override;
    void Unload() override;
    void OnProfileAboutToLoad() override;
    void OnProfileLoad(nlohmann::json profile_data) override;
    nlohmann::json OnProfileSave() override;
    unsigned char* OnSDKCommand(unsigned int pkt_id, unsigned char* pkt_data,
                                unsigned int* pkt_size) override;
    void ProfileManagerUpdated(unsigned int update_reason) override;
    void ResourceManagerUpdated(unsigned int update_reason) override;
    void SettingsManagerUpdated(unsigned int update_reason) override;

private:
    void ScanForDevice();

    OpenRGBPluginAPIInterface* plugin_api = nullptr;
    QTimer* scan_timer = nullptr;
    Hydra10PluginWidget* widget = nullptr;
};
```

Create `plugin/src/OpenRGBHydra10Plugin.cpp`:

```cpp
#include "OpenRGBHydra10Plugin.h"

#include "Hydra10PluginWidget.h"

#include <QAction>
#include <QMenu>
#include <QString>

OpenRGBHydra10Plugin::OpenRGBHydra10Plugin() = default;
OpenRGBHydra10Plugin::~OpenRGBHydra10Plugin() = default;

OpenRGBPluginInfo OpenRGBHydra10Plugin::GetPluginInfo()
{
    OpenRGBPluginInfo info;
    info.Name = "Portronics Hydra 10";
    info.Description = "Per-key RGB control for the Portronics Hydra 10 over wired USB.";
    info.Version = "0.1.0";
    info.Commit = "dev";
    info.URL = "";
    info.Location = OPENRGB_PLUGIN_LOCATION_TOP;
    info.Label = "Hydra 10";
    info.ProtocolVersion = OPENRGB_PLUGIN_API_VERSION;
    return info;
}

unsigned int OpenRGBHydra10Plugin::GetPluginAPIVersion()
{
    return OPENRGB_PLUGIN_API_VERSION;
}

void OpenRGBHydra10Plugin::Load(OpenRGBPluginAPIInterface* plugin_api_ptr)
{
    plugin_api = plugin_api_ptr;

    scan_timer = new QTimer(this);
    scan_timer->setInterval(2000);
    connect(scan_timer, &QTimer::timeout, this, &OpenRGBHydra10Plugin::ScanForDevice);
    scan_timer->start();

    ScanForDevice();
}

QWidget* OpenRGBHydra10Plugin::GetWidget()
{
    if (!widget)
    {
        widget = new Hydra10PluginWidget();
        widget->SetRescanCallback([this]() { ScanForDevice(); });
    }
    return widget;
}

QMenu* OpenRGBHydra10Plugin::GetTrayMenu()
{
    auto* menu = new QMenu("Hydra 10");
    auto* rescan = menu->addAction("Rescan");
    connect(rescan, &QAction::triggered, this, [this]() { ScanForDevice(); });
    return menu;
}

void OpenRGBHydra10Plugin::Unload()
{
    if (scan_timer)
    {
        scan_timer->stop();
        delete scan_timer;
        scan_timer = nullptr;
    }
    widget = nullptr;
    plugin_api = nullptr;
}

void OpenRGBHydra10Plugin::ScanForDevice()
{
    if (!widget)
    {
        return;
    }

    widget->SetStatus(
        "Hydra 10 not connected",
        "Switch the keyboard to Wired mode and connect the USB-C cable.");
}

void OpenRGBHydra10Plugin::OnProfileAboutToLoad() {}

void OpenRGBHydra10Plugin::OnProfileLoad(nlohmann::json) {}

nlohmann::json OpenRGBHydra10Plugin::OnProfileSave()
{
    return nlohmann::json::object();
}

unsigned char* OpenRGBHydra10Plugin::OnSDKCommand(unsigned int, unsigned char*,
                                                  unsigned int* pkt_size)
{
    if (pkt_size)
    {
        *pkt_size = 0;
    }
    return nullptr;
}

void OpenRGBHydra10Plugin::ProfileManagerUpdated(unsigned int) {}
void OpenRGBHydra10Plugin::ResourceManagerUpdated(unsigned int) {}
void OpenRGBHydra10Plugin::SettingsManagerUpdated(unsigned int) {}
```

- [ ] **Step 4: Write the build script**

Create `plugin/build.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

: "${OPENRGB_SRC:?Set OPENRGB_SRC to an OpenRGB 1.1 source tree}"

qmake6 hydra10_plugin.pro
make -j"$(nproc)"

echo "Built: $(pwd)/build/libhydra10plugin.so"
```

Make it executable: `chmod +x plugin/build.sh`.

- [ ] **Step 5: Clone OpenRGB 1.1 and build the skeleton**

Run:

```bash
if [ ! -d /tmp/opencode/OpenRGB-1.1 ]; then
  git clone --depth 1 --branch release_1.1 \
    https://github.com/CalcProgrammer1/OpenRGB.git \
    /tmp/opencode/OpenRGB-1.1
fi
cd plugin
OPENRGB_SRC=/tmp/opencode/OpenRGB-1.1 ./build.sh
test -f build/libhydra10plugin.so
ldd build/libhydra10plugin.so | grep -E 'Qt6Core|hidapi'
```

Expected: build succeeds; `test -f` exits 0; `ldd` shows Qt6Core and hidapi.

- [ ] **Step 6: Commit**

```bash
git add plugin/hydra10_plugin.pro plugin/src/OpenRGBHydra10Plugin.h \
  plugin/src/OpenRGBHydra10Plugin.cpp plugin/src/Hydra10PluginWidget.h \
  plugin/src/Hydra10PluginWidget.cpp plugin/build.sh
git commit -m "feat: add loadable OpenRGB Hydra 10 plugin skeleton"
```

---

### Task 7: HID device matcher and controller

**Files:**
- Create: `plugin/src/Hydra10Device.h`
- Create: `plugin/src/Hydra10Device.cpp`
- Create: `plugin/src/Hydra10Controller.h`
- Create: `plugin/src/Hydra10Controller.cpp`
- Modify: `plugin/hydra10_plugin.pro`
- Test: `tests/cpp/test_device_match.cpp`

**Interfaces:**
- Consumes: `hydra10::Frame`, `Colors`, `LedIndices`, `build_direct_frame`, `build_zero_frame`, `build_info_query`.
- Produces: `Hydra10DeviceInfo`; `matches_hydra10`; `find_hydra10`; `Hydra10Controller` with `is_open`, `path`, `name`, `open`, `close`, `send_frame`, `send_colors`, `send_zero`, `query_info`.

- [ ] **Step 1: Write the failing device matcher test**

Create `tests/cpp/test_device_match.cpp`:

```cpp
#include "Hydra10Device.h"

#include <cassert>
#include <iostream>

int main()
{
    assert(matches_hydra10(0x258A, 0x010C, 1, 0xFF00, 0x0001, "Hydra 10"));
    assert(matches_hydra10(0x258A, 0x010C, 1, 0x0000, 0x0000, "Hydra 10"));
    assert(!matches_hydra10(0x258A, 0x010C, 0, 0xFF00, 0x0001, "Hydra 10"));
    assert(!matches_hydra10(0x258A, 0x010C, 1, 0xFF00, 0x0001, "AULA F75"));
    assert(!matches_hydra10(0x258A, 0x010C, 1, 0xFF00, 0x0001, "Redragon K686"));
    assert(!matches_hydra10(0x3554, 0xFA09, 1, 0xFF00, 0x0001, "Hydra 10"));

    std::cout << "device match tests passed\n";
    return 0;
}
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```bash
g++ -std=c++17 -Wall -Wextra -Iplugin/src tests/cpp/test_device_match.cpp plugin/src/Hydra10Device.cpp -lhidapi-hidraw -o /tmp/hydra10_device_test
```

Expected: FAIL because `Hydra10Device.h` does not exist.

- [ ] **Step 3: Write the device matcher**

Create `plugin/src/Hydra10Device.h`:

```cpp
#pragma once

#include <optional>
#include <string>

struct Hydra10DeviceInfo
{
    std::string path;
    std::string product;
    int interface_number = -1;
    unsigned short usage_page = 0;
    unsigned short usage = 0;
};

bool matches_hydra10(int vid, int pid, int interface_number,
                     unsigned short usage_page, unsigned short usage,
                     const std::string& product);

std::optional<Hydra10DeviceInfo> find_hydra10();
```

Create `plugin/src/Hydra10Device.cpp`:

```cpp
#include "Hydra10Device.h"

#include <hidapi/hidapi.h>

#include <cctype>
#include <cstdlib>
#include <cwchar>
#include <string>

namespace {

std::string wchar_to_utf8(const wchar_t* text)
{
    if (!text)
    {
        return {};
    }

    std::mbstate_t state{};
    const wchar_t* source = text;
    const std::size_t length = std::wcsrtombs(nullptr, &source, 0, &state);
    if (length == static_cast<std::size_t>(-1))
    {
        return {};
    }

    std::string result(length, '\0');
    std::wcsrtombs(result.data(), &source, length, &state);
    return result;
}

bool product_is_hydra10(std::string product)
{
    if (product.empty())
    {
        return true;
    }

    for (char& character : product)
    {
        character = static_cast<char>(std::tolower(static_cast<unsigned char>(character)));
    }
    return product.find("hydra 10") != std::string::npos;
}

} // namespace

bool matches_hydra10(int vid, int pid, int interface_number,
                     unsigned short usage_page, unsigned short usage,
                     const std::string& product)
{
    if (vid != 0x258A || pid != 0x010C)
    {
        return false;
    }
    if (interface_number != 1)
    {
        return false;
    }
    if (!product_is_hydra10(product))
    {
        return false;
    }
    if (usage_page != 0 && usage_page != 0xFF00)
    {
        return false;
    }
    if (usage_page == 0xFF00 && usage != 0x0001)
    {
        return false;
    }
    return true;
}

std::optional<Hydra10DeviceInfo> find_hydra10()
{
    hid_device_info* devices = hid_enumerate(0x258A, 0x010C);
    std::optional<Hydra10DeviceInfo> result;

    for (hid_device_info* device = devices; device != nullptr; device = device->next)
    {
        Hydra10DeviceInfo info;
        info.path = device->path ? device->path : "";
        info.product = wchar_to_utf8(device->product_string);
        info.interface_number = device->interface_number;
        info.usage_page = device->usage_page;
        info.usage = device->usage;

        if (matches_hydra10(device->vendor_id, device->product_id,
                            info.interface_number, info.usage_page, info.usage,
                            info.product))
        {
            result = info;
            break;
        }
    }

    if (devices)
    {
        hid_free_enumeration(devices);
    }
    return result;
}
```

- [ ] **Step 4: Write the HID controller**

Create `plugin/src/Hydra10Controller.h`:

```cpp
#pragma once

#include <hidapi/hidapi.h>

#include <mutex>
#include <string>

#include "Hydra10Protocol.h"

class Hydra10Controller
{
public:
    Hydra10Controller(hid_device* device, std::string path);
    ~Hydra10Controller();

    Hydra10Controller(const Hydra10Controller&) = delete;
    Hydra10Controller& operator=(const Hydra10Controller&) = delete;

    bool is_open() const;
    std::string path() const;
    static std::string name();

    bool open(const std::string& new_path);
    void close();

    bool send_frame(const hydra10::Frame& frame);
    bool send_colors(const hydra10::Colors& colors, const hydra10::LedIndices& led_indices);
    bool send_zero(const hydra10::LedIndices& led_indices);
    bool query_info(hydra10::Frame& response);

private:
    mutable std::mutex io_mutex;
    hid_device* dev = nullptr;
    std::string device_path;
};
```

Create `plugin/src/Hydra10Controller.cpp`:

```cpp
#include "Hydra10Controller.h"

#include <utility>

Hydra10Controller::Hydra10Controller(hid_device* device, std::string path)
    : dev(device), device_path(std::move(path))
{
}

Hydra10Controller::~Hydra10Controller()
{
    close();
}

bool Hydra10Controller::is_open() const
{
    std::lock_guard<std::mutex> lock(io_mutex);
    return dev != nullptr;
}

std::string Hydra10Controller::path() const
{
    std::lock_guard<std::mutex> lock(io_mutex);
    return device_path;
}

std::string Hydra10Controller::name()
{
    return "Portronics Hydra 10";
}

bool Hydra10Controller::open(const std::string& new_path)
{
    std::lock_guard<std::mutex> lock(io_mutex);

    if (dev)
    {
        hid_close(dev);
        dev = nullptr;
    }

    dev = hid_open_path(new_path.c_str());
    if (dev)
    {
        device_path = new_path;
    }
    return dev != nullptr;
}

void Hydra10Controller::close()
{
    std::lock_guard<std::mutex> lock(io_mutex);
    if (dev)
    {
        hid_close(dev);
        dev = nullptr;
    }
}

bool Hydra10Controller::send_frame(const hydra10::Frame& frame)
{
    std::lock_guard<std::mutex> lock(io_mutex);
    if (!dev)
    {
        return false;
    }

    const int result = hid_send_feature_report(dev, frame.data(), frame.size());
    if (result < 0)
    {
        hid_close(dev);
        dev = nullptr;
        return false;
    }
    return true;
}

bool Hydra10Controller::send_colors(const hydra10::Colors& colors,
                                    const hydra10::LedIndices& led_indices)
{
    return send_frame(hydra10::build_direct_frame(colors, led_indices));
}

bool Hydra10Controller::send_zero(const hydra10::LedIndices& led_indices)
{
    (void)led_indices;
    return send_frame(hydra10::build_zero_frame());
}

bool Hydra10Controller::query_info(hydra10::Frame& response)
{
    std::lock_guard<std::mutex> lock(io_mutex);
    if (!dev)
    {
        return false;
    }

    hydra10::Frame query = hydra10::build_info_query();
    if (hid_send_feature_report(dev, query.data(), query.size()) < 0)
    {
        hid_close(dev);
        dev = nullptr;
        return false;
    }

    response.fill(0);
    response[0] = hydra10::REPORT_ID;
    const int result = hid_get_feature_report(dev, response.data(), response.size());
    if (result < 0)
    {
        hid_close(dev);
        dev = nullptr;
        return false;
    }
    return true;
}
```

- [ ] **Step 5: Add the sources to the qmake project**

Modify `plugin/hydra10_plugin.pro` to add:

```qmake
HEADERS += \
    src/Hydra10Controller.h \
    src/Hydra10Device.h \
    src/Hydra10Protocol.h

SOURCES += \
    src/Hydra10Controller.cpp \
    src/Hydra10Device.cpp \
    src/Hydra10Protocol.cpp
```

- [ ] **Step 6: Run the tests to verify they pass**

Run:

```bash
g++ -std=c++17 -Wall -Wextra -Iplugin/src tests/cpp/test_device_match.cpp plugin/src/Hydra10Device.cpp -lhidapi-hidraw -o /tmp/hydra10_device_test
/tmp/hydra10_device_test
cd plugin && OPENRGB_SRC=/tmp/opencode/OpenRGB-1.1 ./build.sh
test -f build/libhydra10plugin.so
```

Expected: `device match tests passed`; build succeeds; `.so` exists.

- [ ] **Step 7: Commit**

```bash
git add plugin/src/Hydra10Device.h plugin/src/Hydra10Device.cpp \
  plugin/src/Hydra10Controller.h plugin/src/Hydra10Controller.cpp \
  plugin/hydra10_plugin.pro tests/cpp/test_device_match.cpp
git commit -m "feat: add Hydra 10 HID matcher and controller"
```

---

### Task 8: RGB controller and plugin registration

**Files:**
- Create: `plugin/src/RGBController_Hydra10.h`
- Create: `plugin/src/RGBController_Hydra10.cpp`
- Modify: `plugin/src/OpenRGBHydra10Plugin.h`
- Modify: `plugin/src/OpenRGBHydra10Plugin.cpp`
- Modify: `plugin/hydra10_plugin.pro`

**Interfaces:**
- Consumes: `Hydra10Controller`, `hydra10::KEYS`, `MATRIX`, `LED_INDICES`, `find_hydra10`, `should_send_keepalive`.
- Produces: an OpenRGB controller named `Portronics Hydra 10` with 68 LEDs and Direct/Off modes; plugin registration, reconnect, and widget status.

- [ ] **Step 1: Write the RGB controller header**

Create `plugin/src/RGBController_Hydra10.h`:

```cpp
#pragma once

#include <atomic>
#include <chrono>
#include <string>
#include <thread>

#include "Hydra10Controller.h"
#include "Hydra10Layout.h"
#include "RGBController.h"

class RGBController_Hydra10 : public RGBController
{
public:
    explicit RGBController_Hydra10(Hydra10Controller* controller_ptr);
    ~RGBController_Hydra10() override;

    void SetupZones();

    void DeviceUpdateLEDs() override;
    void DeviceUpdateZoneLEDs(int zone) override;
    void DeviceUpdateSingleLED(int led) override;
    void DeviceUpdateMode() override;

    bool reconnect(const std::string& path);
    bool is_connected() const;
    std::string path() const;

private:
    void KeepaliveThreadFunction();

    Hydra10Controller* controller = nullptr;
    std::atomic<bool> keepalive_thread_run{false};
    std::thread* keepalive_thread = nullptr;
    std::chrono::steady_clock::time_point last_update_time;
};
```

- [ ] **Step 2: Write the RGB controller implementation**

Create `plugin/src/RGBController_Hydra10.cpp`:

```cpp
#include "RGBController_Hydra10.h"

#include <algorithm>

namespace {
constexpr unsigned int HYDRA10_MODE_OFF = 0;
constexpr unsigned int HYDRA10_MODE_DIRECT = 1;
}

RGBController_Hydra10::RGBController_Hydra10(Hydra10Controller* controller_ptr)
    : controller(controller_ptr)
{
    name = controller->name();
    type = DEVICE_TYPE_KEYBOARD;
    vendor = "Portronics";
    description = "Portronics Hydra 10";
    location = "HID: " + controller->path();
    serial = "";

    mode off;
    off.name = "Off";
    off.value = HYDRA10_MODE_OFF;
    off.flags = 0;
    off.color_mode = MODE_COLORS_NONE;
    modes.push_back(off);

    mode direct;
    direct.name = "Direct";
    direct.value = HYDRA10_MODE_DIRECT;
    direct.flags = MODE_FLAG_HAS_PER_LED_COLOR;
    direct.color_mode = MODE_COLORS_PER_LED;
    modes.push_back(direct);

    active_mode = HYDRA10_MODE_DIRECT;
    SetupZones();

    last_update_time = std::chrono::steady_clock::now();
    keepalive_thread_run = true;
    keepalive_thread = new std::thread(&RGBController_Hydra10::KeepaliveThreadFunction, this);
}

RGBController_Hydra10::~RGBController_Hydra10()
{
    keepalive_thread_run = false;
    if (keepalive_thread)
    {
        keepalive_thread->join();
        delete keepalive_thread;
        keepalive_thread = nullptr;
    }
    delete controller;
    controller = nullptr;
}

void RGBController_Hydra10::SetupZones()
{
    zone new_zone;
    new_zone.name = ZONE_EN_KEYBOARD;
    new_zone.type = ZONE_TYPE_MATRIX;
    new_zone.matrix_map.height = hydra10::MATRIX_HEIGHT;
    new_zone.matrix_map.width = hydra10::MATRIX_WIDTH;
    new_zone.matrix_map.map.assign(hydra10::MATRIX.begin(), hydra10::MATRIX.end());
    new_zone.leds_count = hydra10::KEY_COUNT;
    new_zone.leds_min = hydra10::KEY_COUNT;
    new_zone.leds_max = hydra10::KEY_COUNT;

    leds.resize(hydra10::KEY_COUNT);
    for (std::size_t index = 0; index < hydra10::KEY_COUNT; ++index)
    {
        leds[index].name = hydra10::KEYS[index].name;
        leds[index].value = 0;
    }

    zones.push_back(new_zone);
    SetupColors();
}

void RGBController_Hydra10::DeviceUpdateLEDs()
{
    hydra10::Colors frame_colors{};
    const std::size_t count = std::min<std::size_t>(colors.size(), hydra10::KEY_COUNT);

    for (std::size_t index = 0; index < count; ++index)
    {
        frame_colors[index].r = RGBGetRValue(colors[index]);
        frame_colors[index].g = RGBGetGValue(colors[index]);
        frame_colors[index].b = RGBGetBValue(colors[index]);
    }

    controller->send_colors(frame_colors, hydra10::LED_INDICES);
    last_update_time = std::chrono::steady_clock::now();
}

void RGBController_Hydra10::DeviceUpdateZoneLEDs(int)
{
    DeviceUpdateLEDs();
}

void RGBController_Hydra10::DeviceUpdateSingleLED(int)
{
    DeviceUpdateLEDs();
}

void RGBController_Hydra10::DeviceUpdateMode()
{
    const bool off_mode =
        active_mode >= 0 &&
        active_mode < static_cast<int>(modes.size()) &&
        modes[active_mode].value == HYDRA10_MODE_OFF;

    if (off_mode)
    {
        controller->send_zero(hydra10::LED_INDICES);
        last_update_time = std::chrono::steady_clock::now();
    }
    else
    {
        DeviceUpdateLEDs();
    }
}

bool RGBController_Hydra10::reconnect(const std::string& new_path)
{
    if (!controller->open(new_path))
    {
        return false;
    }

    location = "HID: " + new_path;
    return true;
}

bool RGBController_Hydra10::is_connected() const
{
    return controller->is_open();
}

std::string RGBController_Hydra10::path() const
{
    return controller->path();
}

void RGBController_Hydra10::KeepaliveThreadFunction()
{
    while (keepalive_thread_run.load())
    {
        const bool direct_mode =
            active_mode >= 0 &&
            active_mode < static_cast<int>(modes.size()) &&
            modes[active_mode].value == HYDRA10_MODE_DIRECT;

        const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - last_update_time);

        if (hydra10::should_send_keepalive(direct_mode, elapsed))
        {
            DeviceUpdateLEDs();
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(500));
    }
}
```

- [ ] **Step 3: Extend the plugin header**

Replace `plugin/src/OpenRGBHydra10Plugin.h` with:

```cpp
#pragma once

#include <QObject>
#include <QTimer>
#include <QWidget>

#include <string>

#include "OpenRGBPluginInterface.h"

class Hydra10PluginWidget;
class RGBController_Hydra10;

class OpenRGBHydra10Plugin : public QObject, public OpenRGBPluginInterface
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID OpenRGBPluginInterface_IID)
    Q_INTERFACES(OpenRGBPluginInterface)

public:
    OpenRGBHydra10Plugin();
    ~OpenRGBHydra10Plugin() override;

    OpenRGBPluginInfo GetPluginInfo() override;
    unsigned int GetPluginAPIVersion() override;
    void Load(OpenRGBPluginAPIInterface* plugin_api_ptr) override;
    QWidget* GetWidget() override;
    QMenu* GetTrayMenu() override;
    void Unload() override;
    void OnProfileAboutToLoad() override;
    void OnProfileLoad(nlohmann::json profile_data) override;
    nlohmann::json OnProfileSave() override;
    unsigned char* OnSDKCommand(unsigned int pkt_id, unsigned char* pkt_data,
                                unsigned int* pkt_size) override;
    void ProfileManagerUpdated(unsigned int update_reason) override;
    void ResourceManagerUpdated(unsigned int update_reason) override;
    void SettingsManagerUpdated(unsigned int update_reason) override;

private:
    void ScanForDevice();
    void RegisterController(const std::string& path);
    void UnregisterController();

    OpenRGBPluginAPIInterface* plugin_api = nullptr;
    QTimer* scan_timer = nullptr;
    Hydra10PluginWidget* widget = nullptr;
    RGBController_Hydra10* controller = nullptr;
};
```

- [ ] **Step 4: Extend the plugin implementation**

Replace `plugin/src/OpenRGBHydra10Plugin.cpp` with:

```cpp
#include "OpenRGBHydra10Plugin.h"

#include "Hydra10Controller.h"
#include "Hydra10Device.h"
#include "Hydra10PluginWidget.h"
#include "RGBController_Hydra10.h"

#include <hidapi/hidapi.h>

#include <QAction>
#include <QMenu>
#include <QString>

#include <iomanip>
#include <sstream>
#include <string>

namespace {

std::string hex_prefix(const hydra10::Frame& frame, std::size_t count)
{
    std::ostringstream output;
    for (std::size_t index = 0; index < count; ++index)
    {
        if (index != 0)
        {
            output << ' ';
        }
        output << std::hex << std::setw(2) << std::setfill('0')
               << static_cast<int>(frame[index]);
    }
    return output.str();
}

} // namespace

OpenRGBHydra10Plugin::OpenRGBHydra10Plugin() = default;
OpenRGBHydra10Plugin::~OpenRGBHydra10Plugin() = default;

OpenRGBPluginInfo OpenRGBHydra10Plugin::GetPluginInfo()
{
    OpenRGBPluginInfo info;
    info.Name = "Portronics Hydra 10";
    info.Description = "Per-key RGB control for the Portronics Hydra 10 over wired USB.";
    info.Version = "0.1.0";
    info.Commit = "dev";
    info.URL = "";
    info.Location = OPENRGB_PLUGIN_LOCATION_TOP;
    info.Label = "Hydra 10";
    info.ProtocolVersion = OPENRGB_PLUGIN_API_VERSION;
    return info;
}

unsigned int OpenRGBHydra10Plugin::GetPluginAPIVersion()
{
    return OPENRGB_PLUGIN_API_VERSION;
}

void OpenRGBHydra10Plugin::Load(OpenRGBPluginAPIInterface* plugin_api_ptr)
{
    plugin_api = plugin_api_ptr;

    scan_timer = new QTimer(this);
    scan_timer->setInterval(2000);
    connect(scan_timer, &QTimer::timeout, this, &OpenRGBHydra10Plugin::ScanForDevice);
    scan_timer->start();

    ScanForDevice();
}

QWidget* OpenRGBHydra10Plugin::GetWidget()
{
    if (!widget)
    {
        widget = new Hydra10PluginWidget();
        widget->SetRescanCallback([this]() { ScanForDevice(); });
    }
    return widget;
}

QMenu* OpenRGBHydra10Plugin::GetTrayMenu()
{
    auto* menu = new QMenu("Hydra 10");
    auto* rescan = menu->addAction("Rescan");
    connect(rescan, &QAction::triggered, this, [this]() { ScanForDevice(); });
    return menu;
}

void OpenRGBHydra10Plugin::Unload()
{
    if (scan_timer)
    {
        scan_timer->stop();
        delete scan_timer;
        scan_timer = nullptr;
    }

    UnregisterController();

    widget = nullptr;
    plugin_api = nullptr;
}

void OpenRGBHydra10Plugin::ScanForDevice()
{
    if (!plugin_api)
    {
        return;
    }

    const auto device = find_hydra10();
    if (!device)
    {
        if (widget)
        {
            widget->SetStatus(
                "Hydra 10 not connected",
                "Switch the keyboard to Wired mode and connect the USB-C cable.");
        }
        return;
    }

    if (!controller)
    {
        RegisterController(device->path);
        return;
    }

    if (controller->path() != device->path || !controller->is_connected())
    {
        controller->reconnect(device->path);
    }

    if (widget)
    {
        if (controller->is_connected())
        {
            widget->SetStatus(
                "Hydra 10 connected · 68 LEDs",
                QString::fromStdString(device->path));
        }
        else
        {
            widget->SetStatus(
                "Hydra 10 reconnect failed",
                "Check the cable and the hidraw permissions. Run the udev installer if needed.");
        }
    }
}

void OpenRGBHydra10Plugin::RegisterController(const std::string& path)
{
    hid_device* device = hid_open_path(path.c_str());
    if (!device)
    {
        if (widget)
        {
            widget->SetStatus(
                "Hydra 10 found, open failed",
                "Check hidraw permissions. Run: sudo scripts/install_udev.sh");
        }
        return;
    }

    auto* hid_controller = new Hydra10Controller(device, path);

    hydra10::Frame info{};
    std::string detail = path + "\n68 LEDs · Modes: Direct, Off";
    if (hid_controller->query_info(info))
    {
        detail += "\nInfo: " + hex_prefix(info, 32);
    }

    controller = new RGBController_Hydra10(hid_controller);
    plugin_api->RegisterVirtualRGBControllerInThread(controller);

    if (widget)
    {
        widget->SetStatus("Hydra 10 connected · 68 LEDs", QString::fromStdString(detail));
    }
}

void OpenRGBHydra10Plugin::UnregisterController()
{
    if (controller)
    {
        if (plugin_api)
        {
            plugin_api->UnregisterVirtualRGBController(controller);
        }
        delete controller;
        controller = nullptr;
    }
}

void OpenRGBHydra10Plugin::OnProfileAboutToLoad() {}

void OpenRGBHydra10Plugin::OnProfileLoad(nlohmann::json) {}

nlohmann::json OpenRGBHydra10Plugin::OnProfileSave()
{
    return nlohmann::json::object();
}

unsigned char* OpenRGBHydra10Plugin::OnSDKCommand(unsigned int, unsigned char*,
                                                  unsigned int* pkt_size)
{
    if (pkt_size)
    {
        *pkt_size = 0;
    }
    return nullptr;
}

void OpenRGBHydra10Plugin::ProfileManagerUpdated(unsigned int) {}
void OpenRGBHydra10Plugin::ResourceManagerUpdated(unsigned int) {}
void OpenRGBHydra10Plugin::SettingsManagerUpdated(unsigned int) {}
```

- [ ] **Step 5: Add the RGB controller to the qmake project**

Modify `plugin/hydra10_plugin.pro` to add:

```qmake
HEADERS += \
    src/RGBController_Hydra10.h

SOURCES += \
    src/RGBController_Hydra10.cpp
```

- [ ] **Step 6: Build and verify the plugin**

Run:

```bash
cd plugin
OPENRGB_SRC=/tmp/opencode/OpenRGB-1.1 ./build.sh
test -f build/libhydra10plugin.so
```

Expected: build succeeds; `.so` exists. If the compiler reports a missing `KEY_EN_*` symbol, check that `OPENRGB_SRC/RGBController/RGBControllerKeyNames.h` is in the include path and that the generated layout header was produced.

- [ ] **Step 7: Commit**

```bash
git add plugin/src/RGBController_Hydra10.h plugin/src/RGBController_Hydra10.cpp \
  plugin/src/OpenRGBHydra10Plugin.h plugin/src/OpenRGBHydra10Plugin.cpp \
  plugin/hydra10_plugin.pro
git commit -m "feat: register a 68-LED Hydra 10 OpenRGB controller"
```

---

### Task 9: Install script and docs

**Files:**
- Create: `scripts/install_plugin.sh`
- Create: `docs/protocol.md`
- Create: `docs/openrgb-plugin.md`
- Create: `README.md`
- Test: `tests/test_docs.py`

**Interfaces:**
- Consumes: `plugin/build/libhydra10plugin.so`.
- Produces: user-level plugin install; documentation with build, safety, verification, and troubleshooting.

- [ ] **Step 1: Write the failing docs test**

Create `tests/test_docs.py`:

```python
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_docs_state_safety_and_wired_limits():
    plugin_doc = (ROOT / "docs" / "openrgb-plugin.md").read_text().lower()
    protocol_doc = (ROOT / "docs" / "protocol.md").read_text().lower()
    combined = plugin_doc + protocol_doc
    assert "wired" in combined
    assert "0x08" in combined
    assert "0x04" in combined
    assert "0x0a" in combined
    assert "gpl-2.0-or-later" in combined
    assert "520" in combined


def test_install_plugin_has_valid_bash_syntax():
    subprocess.run(
        ["bash", "-n", str(ROOT / "scripts" / "install_plugin.sh")],
        check=True,
    )
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `uv run --with pytest pytest tests/test_docs.py -v`

Expected: FAIL because the docs and script do not exist.

- [ ] **Step 3: Write the install script**

Create `scripts/install_plugin.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE="$ROOT/plugin/build/libhydra10plugin.so"
DEST="${XDG_CONFIG_HOME:-$HOME/.config}/OpenRGB/plugins"

if [[ ! -f "$SOURCE" ]]; then
    echo "Plugin not built. Run:"
    echo "  cd plugin && OPENRGB_SRC=/path/to/OpenRGB-1.1 ./build.sh"
    exit 1
fi

install -Dm755 "$SOURCE" "$DEST/libhydra10plugin.so"
echo "Installed to $DEST/libhydra10plugin.so"
echo "Restart OpenRGB, then open the Hydra 10 tab."
```

Make it executable: `chmod +x scripts/install_plugin.sh`.

- [ ] **Step 4: Write the protocol doc**

Create `docs/protocol.md`:

````markdown
# Hydra 10 wired protocol

This document records the reverse-engineered behavior used by the plugin. It is
based on the community SignalRGB plugin and the OpenRGB Sinowealth 10C driver.

## Identity

- Wired USB: `258a:010c`, product `Hydra 10`
- Vendor interface: interface 1, Usage Page `0xFF00`, Report ID 6
- Feature report: 520 bytes including the report ID
- Direct-LED command: `0x08` (volatile; no persistent config)
- Info query: `0x82` (read-only)

## Direct frame

```text
06 08 00 00 01 00 7A 01  <RGB data>  <zero padding to 520 bytes>
```

- `06` report ID
- `08` direct LED command
- `00 00 01 00` target bytes (main config region)
- `7A 01` little-endian length: 378 bytes = 126 RGB slots
- RGB starts at byte 8: `8 + vendor_led_index * 3`
- 68 keys use sparse vendor indices up to 95; unused slots stay zero
- A keepalive frame every second keeps the keyboard in direct mode

## Safety

The plugin never sends `0x04` (config write) or `0x0A` (color-table write).
It never flashes firmware. Control is volatile and returns to the onboard
effect when OpenRGB stops sending frames.

## Credits

- MRtojisan, `portronics-hydra-10-SignalRGB-Plugin`
- OpenRGB, `SinowealthKeyboard10cController`
- The keyd project for the remapping layer (used by the companion, not this plugin)
````

- [ ] **Step 5: Write the plugin doc**

Create `docs/openrgb-plugin.md`:

````markdown
# OpenRGB Hydra 10 plugin

The plugin is a dynamic OpenRGB 1.1 plugin (API 5) that controls the Portronics
Hydra 10 over wired USB. It is licensed GPL-2.0-or-later.

## Requirements

- OpenRGB 1.1 with the SDK server enabled
- Qt6, qmake6, g++, hidapi-hidraw
- OpenRGB 1.1 source tree for headers

## Build

```sh
git clone --depth 1 --branch release_1.1 \
  https://github.com/CalcProgrammer1/OpenRGB.git /tmp/opencode/OpenRGB-1.1
cd plugin
OPENRGB_SRC=/tmp/opencode/OpenRGB-1.1 ./build.sh
```

## Install

```sh
cd ..
scripts/install_plugin.sh
```

The `.so` is copied to `~/.config/OpenRGB/plugins/`. Restart OpenRGB.

## Use

1. Switch the keyboard to Wired mode and connect USB-C.
2. Install the udev rule: `sudo scripts/install_udev.sh`.
3. Open OpenRGB. The `Hydra 10` tab shows connection and model info.
4. The device appears as `Portronics Hydra 10` with 68 LEDs.
5. Set a solid color or a per-key pattern. The top row test should light only
   the first 15 keys.

## Safety

- Only `0x08` direct-LED frames and the read-only `0x82` query are sent.
- `0x04` and `0x0A` config writes are never used.
- No firmware flashing.
- Per-key RGB requires wired USB-C; the 2.4 GHz dongle and Bluetooth expose no
  full LED channel.

## Troubleshooting

- No device: check `lsusb | grep 258a:010c`, the Wired switch, and the cable.
- Permission denied: run `sudo scripts/install_udev.sh`, then replug.
- Plugin missing: restart OpenRGB and check Settings -> Plugins.
- Wrong keys: adjust `layout/hydra10.json`, rerun
  `uv run python tools/gen_layout_header.py`, rebuild, reinstall.
````

- [ ] **Step 6: Write the README**

Create `README.md`:

````markdown
# Hydra 10 Control Center

Linux-native control for the Portronics Hydra 10 keyboard.

This milestone (M0-M1) contains the OpenRGB plugin and the hardware bring-up
tools. The Python companion UI, effects, and keyd integration follow in later
milestones.

## Quick start

```sh
sudo scripts/install_udev.sh
cd plugin
OPENRGB_SRC=/tmp/opencode/OpenRGB-1.1 ./build.sh
../scripts/install_plugin.sh
```

Switch the keyboard to Wired mode, connect USB-C, restart OpenRGB, and open the
`Hydra 10` tab.

See `docs/openrgb-plugin.md` and `docs/protocol.md` for details.
````

- [ ] **Step 7: Run the tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_docs.py -v`

Expected: 2 passed.

- [ ] **Step 8: Test the install script into a temporary config directory**

Run:

```bash
XDG_CONFIG_HOME=/tmp/opencode/hydra10-config scripts/install_plugin.sh
test -f /tmp/opencode/hydra10-config/OpenRGB/plugins/libhydra10plugin.so
```

Expected: install message and the file exists.

- [ ] **Step 9: Commit**

```bash
git add scripts/install_plugin.sh docs/protocol.md docs/openrgb-plugin.md README.md tests/test_docs.py
git commit -m "docs: add Hydra 10 plugin install and protocol docs"
```

---

### Task 10: Hardware verification and M1 acceptance

**Files:**
- Create: `docs/m0-m1-verification.md`

**Interfaces:**
- Consumes: the built plugin, udev rule, wired keyboard, OpenRGB SDK.
- Produces: a recorded pass/fail checklist for M0 and M1.

- [ ] **Step 1: Install and start OpenRGB**

Ensure OpenRGB's SDK server is enabled (Settings -> Start Server, port 6742), then run:

```bash
sudo pacman -S --needed openrgb
openrgb --version
lsusb | grep 258a:010c
sudo scripts/install_udev.sh
scripts/install_plugin.sh
openrgb --startminimized > /tmp/openrgb.log 2>&1 &
echo $! > /tmp/openrgb.pid
sleep 3
```

Expected: OpenRGB starts; the plugin log has no load errors. Check:

```bash
grep -iE 'hydra|plugin' /tmp/openrgb.log || true
```

- [ ] **Step 2: Verify the device over the SDK**

Run:

```bash
uv run --with openrgb-python python - <<'PY'
from openrgb import OpenRGBClient
client = OpenRGBClient()
print([device.name for device in client.devices])
hydra = client.get_devices_by_name("Portronics Hydra 10")[0]
print("leds:", len(hydra.leds))
print("modes:", [mode.name for mode in hydra.modes])
PY
```

Expected: the list contains `Portronics Hydra 10`; `leds: 68`; modes include `Off` and `Direct`.

If `openrgb-python` fails to import on Python 3.14, use
`uv run --python 3.12 --with openrgb-python python ...` for the same snippets.

- [ ] **Step 3: Verify solid color and per-key mapping**

Run:

```bash
uv run --with openrgb-python python - <<'PY'
import time

from openrgb import OpenRGBClient
from openrgb.utils import RGBColor

client = OpenRGBClient()
hydra = client.get_devices_by_name("Portronics Hydra 10")[0]

hydra.set_color(RGBColor(255, 0, 0))
print("Solid red for 5 seconds")
time.sleep(5)

colors = [RGBColor(0, 255, 0) if index < 15 else RGBColor(0, 0, 0)
          for index in range(68)]
hydra.set_colors(colors)
print("Top row green for 5 seconds")
time.sleep(5)
PY
```

Expected: the whole board turns red; then only the top row turns green. If the
pattern is shifted, fix the `led` values in `layout/hydra10.json`, regenerate the
header, rebuild, reinstall, and repeat.

- [ ] **Step 4: Verify Off mode and keepalive**

Run:

```bash
uv run --with openrgb-python python - <<'PY'
import time

from openrgb import OpenRGBClient
from openrgb.utils import RGBColor

client = OpenRGBClient()
hydra = client.get_devices_by_name("Portronics Hydra 10")[0]

hydra.set_mode("Off")
print("Lights off for 10 seconds")
time.sleep(10)

hydra.set_mode("Direct")
hydra.set_color(RGBColor(0, 0, 255))
print("Blue direct for 60 seconds")
time.sleep(60)
PY
```

Expected: Off turns the LEDs off; Direct blue stays blue for at least 60 seconds
without another command. For the full M1 acceptance, leave the blue Direct frame
running for 30 minutes and confirm it does not revert.

- [ ] **Step 5: Verify unplug/replug recovery**

Run:

```bash
uv run --with openrgb-python python - <<'PY'
import time

from openrgb import OpenRGBClient
from openrgb.utils import RGBColor

client = OpenRGBClient()
hydra = client.get_devices_by_name("Portronics Hydra 10")[0]

hydra.set_color(RGBColor(255, 0, 255))
print("Unplug the keyboard now, wait 3 seconds, then replug it")
time.sleep(10)

hydra.set_color(RGBColor(0, 255, 255))
print("replug color sent")
PY
```

Expected: after replug, the cyan command works without restarting OpenRGB. If it
does not, check the plugin tab and `journalctl`/`/tmp/openrgb.log` for
permission or path errors.

- [ ] **Step 6: Verify closing OpenRGB returns control to the keyboard**

Run:

```bash
kill "$(cat /tmp/openrgb.pid)" 2>/dev/null || true
sleep 5
```

Expected: after OpenRGB stops sending frames, the keyboard returns to its
onboard lighting effect within a few seconds. If it stays in the last Direct
frame, note the behavior and power-cycle the keyboard; do not add a config write
to force it.

- [ ] **Step 7: Record the results**

Create `docs/m0-m1-verification.md` with the checklist below. Replace each
`Result:` line with `pass` or `fail` and the observed output or note. Do not
leave `Result:` blank.

```markdown
# M0-M1 verification

| Check | Result |
|---|---|
| `lsusb` shows 258a:010c in Wired mode | Result: |
| OpenRGB lists Portronics Hydra 10 with 68 LEDs | Result: |
| Solid red covers the board | Result: |
| Top-row green pattern matches the physical top row | Result: |
| Off mode turns the LEDs off | Result: |
| Direct blue survives 30 minutes | Result: |
| Unplug/replug accepts a new color without restarting OpenRGB | Result: |
| Closing OpenRGB returns the keyboard to its onboard effect | Result: |
| Plugin tab shows connection and model info | Result: |
| No `0x04`/`0x0A` in `plugin/src/Hydra10Protocol.cpp` | Result: |
```

- [ ] **Step 8: Commit**

```bash
git add docs/m0-m1-verification.md
git commit -m "test: record Hydra 10 M0-M1 hardware verification"
```

---

## Plan self-review

- **Spec coverage (M0-M1):** layout data, protocol framing, probe, udev, plugin skeleton, detection, controller, 68-LED matrix, Direct/Off, keepalive, reconnect, plugin tab, build/install, docs, hardware verification. Covered by Tasks 1-10.
- **Placeholder scan:** no `TBD`, `TODO`, or unspecified implementation steps. The verification table's `Result:` lines are runtime fields the executor fills with observed pass/fail, not design placeholders.
- **Type consistency:** `hydra10::KEY_COUNT`, `LED_SLOTS`, `REPORT_SIZE`, `Frame`, `Colors`, `LedIndices`, `KEYS`, `LED_INDICES`, `MATRIX`, `should_send_keepalive`, `Hydra10Controller`, and `RGBController_Hydra10` names match across tasks.
- **Review Focus:** device matching test (Task 7), sparse LED index tests (Tasks 1 and 3), reconnect (Tasks 7, 8, 10), keepalive/Off (Tasks 3 and 10), report size/report ID (Tasks 3 and 4).
