#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
xcrun clang -std=c11 -Os -Wall -Wextra -dynamiclib -arch arm64 -mmacosx-version-min=14.0 \
  -framework IOKit -framework CoreFoundation -Wl,-weak-lIOReport \
  macos/sensors.c -o mlx_hud/sensors.dylib
