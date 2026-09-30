#!/bin/sh
# LifeOS: jalankan asisten desktop tanpa jendela konsol (Linux/macOS).
# Pasangan dari desk/start-assistant.vbs di Windows.
#
#   sh desk/start-assistant.sh        # latar belakang, log ke ~/.lifeos/logs
#   LIFEOS_PYTHON=/usr/bin/python3.12 sh desk/start-assistant.sh
#
# Asisten tetap hidup setelah terminal ditutup (nohup). Tutup total: klik
# kanan ikon tray -> Keluar.
# Lokasi berkas ini tanpa perintah eksternal (dirname bisa tak ada).
case $0 in
    *\\*) _self=$(printf '%s' "$0" | tr '\\' '/') ;;
    *)    _self=$0 ;;
esac
case $_self in
    */*) HERE=$(CDPATH= cd -- "${_self%/*}" && pwd) ;;
    *)   HERE=$(pwd) ;;
esac

PY=${LIFEOS_PYTHON:-}
if [ -z "$PY" ]; then
    PY=$(command -v python3 2>/dev/null || true)
fi
if [ -z "$PY" ]; then
    PY=$(command -v python 2>/dev/null || true)
fi
if [ -z "$PY" ]; then
    echo "python3 tidak ditemukan di PATH" >&2
    exit 1
fi

LOG_DIR="$HOME/.lifeos/logs"
mkdir -p "$LOG_DIR" 2>/dev/null || LOG_DIR="/tmp"
LOG="$LOG_DIR/assistant.log"

# dependensi asisten desktop ada di requirements.txt (pillow, pystray)
"$PY" "$HERE/assistant.py" >>"$LOG" 2>&1 &
PID=$!
sleep 1
if kill -0 "$PID" 2>/dev/null; then
    echo "LifeOS asisten berjalan (PID $PID) — log: $LOG"
    echo "Hotkey global butuh 'pip install pynput' (opsional)."
else
    echo "Asisten gagal start — lihat $LOG" >&2
    exit 1
fi
