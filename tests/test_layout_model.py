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
