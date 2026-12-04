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
