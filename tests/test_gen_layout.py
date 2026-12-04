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
