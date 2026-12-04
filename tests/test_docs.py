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
