#!/bin/sh
# Peluncur Bluey Desktop Companion untuk macOS & Linux.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT"
PY=${LIFEOS_PYTHON:-$(command -v python3 || command -v python)}
exec "$PY" desk/companion/server.py "$@"
