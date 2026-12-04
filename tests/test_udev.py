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
