#!/bin/sh
# Build the ROM and launch it in mGBA.
#
# Usage:  ./project/tools/play.sh [extra mgba args...]
#         make play
#
# Warm rebuilds take ~40s. See project/docs/reference/dev-environment.md.
set -eu

cd "$(dirname "$0")/../.."

ROM=pokeemerald.gba

JOBS=$(sysctl -n hw.ncpu 2>/dev/null || echo 4)
make -j"$JOBS"

# Prefer the .app bundle's binary over the bare `mgba` on PATH. Homebrew's
# /opt/homebrew/bin/mgba is a bundle-less executable, which macOS TCC cannot
# attribute -- so it never gets Input Monitoring and gamepads stay dead.
# Running the binary inside mGBA.app gives it a bundle identity.
APP_BIN=$(ls -d /Applications/mGBA.app/Contents/MacOS/mGBA \
               /opt/homebrew/Cellar/mgba/*/mGBA.app/Contents/MacOS/mGBA \
          2>/dev/null | tail -1 || true)

if [ -n "$APP_BIN" ]; then
    exec "$APP_BIN" "$ROM" "$@"
elif command -v mgba >/dev/null 2>&1; then
    echo "play.sh: no mGBA.app found, falling back to bare mgba (gamepads may not work)" >&2
    exec mgba "$ROM" "$@"
else
    echo "play.sh: mGBA not found. Install with: brew install mgba" >&2
    exit 1
fi
