#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

: "${OPENRGB_SRC:?Set OPENRGB_SRC to an OpenRGB 1.1 source tree}"

qmake6 hydra10_plugin.pro
make -j"$(nproc)"

echo "Built: $(pwd)/build/libhydra10plugin.so"
