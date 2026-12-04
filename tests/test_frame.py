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
