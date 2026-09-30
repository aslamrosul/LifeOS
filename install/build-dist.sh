#!/bin/sh
# build-dist.sh — arsip rilis LifeOS untuk Linux & macOS.
#
# Pasangan POSIX dari install/build-exe.ps1 (Windows). Bedanya: di sini
# tidak ada PyInstaller — pengguna Linux/macOS memakai Python sistem
# (3.10+), jadi yang diarsipkan adalah snapshot source + aset dashboard:
#
#     lifeos-<versi>-linux.tar.gz   (dibangun di ubuntu-latest)
#     lifeos-<versi>-macos.tar.gz   (dibangun di macos-latest)
#
# Isi arsip: lifeos.py, core/, agents/, modules/, notify/, capture/,
# dashboard/, web/, desk/, install/, docs/, tests/, requirements.txt,
# README.md, CHANGELOG.md. Yang TIDAK ikut: .git, __pycache__, dist/,
# build/, .lifeos, log, dan berkas rahasia.
#
# Contoh:
#   sh install/build-dist.sh              # bangun + checksum
#   sh install/build-dist.sh --check       # hanya validasi isi (tanpa arsip)
#
# POSIX sh murni (bash/dash/zsh sama saja).

set -u

case $0 in
    *\\*) _self=$(printf '%s' "$0" | tr '\\' '/') ;;
    *)    _self=$0 ;;
esac
case $_self in
    */*) SCRIPT_DIR=$(CDPATH= cd -- "${_self%/*}" && pwd) ;;
    *)   SCRIPT_DIR=$(pwd) ;;
esac
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
OUT_DIR="$ROOT/dist"

CHECK=0
for arg in "$@"; do
    case "$arg" in
        --check) CHECK=1 ;;
        -h|--help) sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) printf '  ! argumen tak dikenal: %s (lihat --help)\n' "$arg"; exit 2 ;;
    esac
done

OS=$(uname -s 2>/dev/null || echo unknown)
case "$OS" in
    Darwin) DIST_OS=macos ;;
    Linux)  DIST_OS=linux ;;
    *) printf '  ! OS tak didukung untuk arsip rilis: %s\n' "$OS"; exit 1 ;;
esac

# Versi = APP_VERSION di core/config.py (satu sumber kebenaran).
VER=$(python3 -c "import sys; sys.path.insert(0, '$ROOT'); from core.config import APP_VERSION; print(APP_VERSION)" 2>/dev/null || true)
if [ -z "$VER" ]; then
    printf '  ! gagal membaca APP_VERSION (butuh python3)\n'
    exit 1
fi

NAME="lifeos-$VER-$DIST_OS"
STAGE="$OUT_DIR/$NAME"

printf '   LIFEOS DIST BUILDER (%s)\n' "$DIST_OS"
printf '  ============================================================\n'
printf '   Root   : %s\n' "$ROOT"
printf '   Versi  : %s\n' "$VER"
printf '   Arsip  : %s.tar.gz\n' "$NAME"

# ---- validasi isi: berkas wajib harus ada sebelum diarsip -----------------
MISSING=0
for f in lifeos.py core/config.py core/server.py web/index.html web/app.js \
         install/install.sh requirements.txt README.md CHANGELOG.md; do
    if [ ! -e "$ROOT/$f" ]; then
        printf '  ! hilang: %s\n' "$f"
        MISSING=1
    fi
done
if [ "$MISSING" -eq 1 ]; then exit 1; fi
printf '  + berkas wajib lengkap\n'

if [ "$CHECK" -eq 1 ]; then
    printf '  Mode --check: selesai (tanpa arsip).\n'
    exit 0
fi

# ---- arsip langsung dari source (tanpa staging) ------------------------------
# bsdtar (macOS) dan GNU tar (Linux) sama-sama paham --exclude, jadi tidak
# perlu `cp --parents` yang tidak ada di macOS.
cd "$ROOT" || exit 1
mkdir -p "$OUT_DIR" || exit 1
rm -f "$OUT_DIR/$NAME.tar.gz"
tar -czf "$OUT_DIR/$NAME.tar.gz" \
    --exclude='*__pycache__*' \
    --exclude='*.pyc' \
    --exclude='*.log' \
    lifeos.py requirements.txt README.md CHANGELOG.md SECURITY.md CONTRIBUTING.md \
    core agents modules notify capture dashboard web desk install docs tools tests \
    || exit 1
MB=$(du -h "$OUT_DIR/$NAME.tar.gz" | cut -f1)
printf '  + %s.tar.gz (%s)\n' "$NAME" "$MB"

# ---- checksum ---------------------------------------------------------------
cd "$OUT_DIR" || exit 1

if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$NAME.tar.gz" > SHA256SUMS-"$DIST_OS".txt
else
    shasum -a 256 "$NAME.tar.gz" > SHA256SUMS-"$DIST_OS".txt
fi
printf '  + SHA256SUMS-%s.txt\n' "$DIST_OS"
cat SHA256SUMS-"$DIST_OS".txt
printf '\n'
exit 0
