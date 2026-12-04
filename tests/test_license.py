from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPDX = "SPDX-License-Identifier: GPL-2.0-or-later"


def test_gpl_license_text_is_present():
    text = (ROOT / "LICENSE").read_text()
    assert "GNU GENERAL PUBLIC LICENSE" in text
    assert "Version 2" in text


def test_plugin_sources_have_gpl_spdx_headers():
    sources = [
        path
        for path in sorted((ROOT / "plugin" / "src").iterdir())
        if path.suffix in {".h", ".cpp"}
    ]
    assert sources
    for path in sources:
        assert SPDX in path.read_text(), path

    project = (ROOT / "plugin" / "hydra10_plugin.pro").read_text()
    assert SPDX in project


def test_plugin_metadata_declares_license():
    metadata = (ROOT / "plugin" / "src" / "hydra10_plugin.json").read_text()
    assert "GPL-2.0-or-later" in metadata
