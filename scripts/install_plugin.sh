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
