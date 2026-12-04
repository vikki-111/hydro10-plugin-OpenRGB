from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_protocol_has_no_persistent_config_commands():
    source = (ROOT / "plugin" / "src" / "Hydra10Protocol.cpp").read_text().lower()
    assert "0x04" not in source
    assert "0x0a" not in source
