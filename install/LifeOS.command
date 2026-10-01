#!/bin/sh
# LifeOS.command — KLIK DUA KALI di macOS untuk menjalankan LifeOS.
#
# Membuka Terminal, lalu menyalakan dashboard + membukanya di browser.
# Kalau macOS menolak ("unidentified developer" / quarantine) karena berkas
# diunduh dari internet, jalankan sekali di Terminal:
#   xattr -d com.apple.quarantine LifeOS.command
# atau: klik kanan > Open.
set -u
DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
PY=""
for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
    echo "LifeOS butuh Python 3.10+ (https://www.python.org/downloads/)."
    echo "Tekan Enter untuk tutup."; read -r _
    exit 1
fi
cd "$DIR" || exit 1
exec "$PY" lifeos.py serve --open
