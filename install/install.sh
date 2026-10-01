#!/bin/sh
# .SYNOPSIS
#     Pasang LifeOS di Linux & macOS: shim CLI, daemon autostart, health check.
#
# .DESCRIPTION
#     Pemasang Windows ada di install.ps1; ini pasangannya untuk POSIX.
#     Tiga bagian, semuanya opsional lewat flag (default: semua, DRY RUN):
#
#       --path       tulis shim `lifeos` ke ~/.local/bin (CLI jadi perintah)
#       --tasks      daemon: systemd --user (Linux) / launchd (macOS)
#       --autostart  aktifkan daemon agar jalan tiap login
#       --uninstall  copot semua yang dipasang di atas
#       --apply      eksekusi — tanpa flag ini cuma menampilkan rencana
#
#     Tidak ada yang diunduh dan tidak ada modul yang dipasang. Inti LifeOS
#     memakai Python stdlib saja; dependensi opsional (pillow, pystray) hanya
#     untuk asisten desktop — pasang sendiri dengan `pip install -r requirements.txt`.
#
#     Contoh:
#       sh install/install.sh                  # dry run, tampilkan saja
#       sh install/install.sh --apply          # pasang semua
#       sh install/install.sh --apply --path
#       sh install/install.sh --apply --uninstall
#
# POSIX sh murni (bash/dash/zsh sama saja).

set -u

# Lokasi skrip ini tanpa perintah eksternal (dirname bisa tak ada di lingkar
# PATH minimal) — cukup ekspansi parameter shell. Tanda \ dipakai bila skrip
# dipanggil dengan jalur Windows (sh.exe); di Linux/macOS jalur memakai /.
case $0 in
    *\\*) _self=$(printf '%s' "$0" | tr '\\' '/') ;;
    *)    _self=$0 ;;
esac
case $_self in
    */*) SCRIPT_DIR=$(CDPATH= cd -- "${_self%/*}" && pwd) ;;
    *)   SCRIPT_DIR=$(pwd) ;;
esac
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
LIFEOS_PY="$ROOT/lifeos.py"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/lifeos.service"
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST="$PLIST_DIR/com.lifeos.daemon.plist"
BIN_DIR="$HOME/.local/bin"
SHIM="$BIN_DIR/lifeos"

APPLY=0
UNINSTALL=0
WANT_PATH=0
WANT_TASKS=0
WANT_AUTO=0
WANT_ANY=0
OS=$(uname -s 2>/dev/null || echo unknown)

say()  { printf '  %s\n' "$1"; }
ok()   { printf '  + %s\n' "$1"; }
warn() { printf '  ! %s\n' "$1"; }
skip() { printf '  - %s\n' "$1"; }

# run <deskripsi> <perintah...>   : jalankan, atau lapor di mode dry run
run() {
    _desc=$1
    shift
    if [ "$APPLY" -eq 0 ]; then
        skip "akan $_desc"
        return 0
    fi
    if "$@"; then
        ok "$_desc"
    else
        warn "$_desc (gagal — cek manual)"
        return 1
    fi
}

for arg in "$@"; do
    case "$arg" in
        --apply)      APPLY=1 ;;
        --uninstall)  UNINSTALL=1 ;;
        --path)       WANT_PATH=1; WANT_ANY=1 ;;
        --tasks)      WANT_TASKS=1; WANT_ANY=1 ;;
        --autostart)  WANT_AUTO=1; WANT_ANY=1 ;;
        --dry-run)    APPLY=0 ;;
        -h|--help)
            sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *)            warn "argumen tak dikenal: $arg (lihat --help)"; exit 2 ;;
    esac
done

# Default: semua bagian, masih dry run.
if [ "$WANT_ANY" -eq 0 ]; then
    WANT_PATH=1; WANT_TASKS=1; WANT_AUTO=1
fi

# ---------------------------------------------------------------- Python ----
PY=${LIFEOS_PYTHON:-}
if [ -z "$PY" ]; then
    PY=$(command -v python3 2>/dev/null || true)
fi
if [ -z "$PY" ]; then
    PY=$(command -v python 2>/dev/null || true)
fi

printf '   LIFEOS INSTALLER (Linux/macOS)\n'
printf '  ============================================================\n'
printf '   Root   : %s\n' "$ROOT"
printf '   OS     : %s\n' "$OS"
if [ -n "$PY" ]; then
    printf '   Python : %s (%s)\n' "$PY" "$("$PY" -c 'import sys;print(".".join(map(str, sys.version_info[:3])))' 2>/dev/null || echo '?')"
else
    printf '   Python : TIDAK DITEMUKAN\n'
fi
if [ "$APPLY" -eq 1 ]; then
    printf '   Mode   : LIVE\n'
else
    printf '   Mode   : DRY RUN (tambah --apply)\n'
fi

if [ -z "$PY" ]; then
    warn 'python3 tidak ada di PATH. Pasang Python 3.10+ lalu ulangi.'
    exit 1
fi
if [ ! -f "$LIFEOS_PY" ]; then
    warn "lifeos.py tidak ditemukan di $LIFEOS_PY"
    exit 1
fi

# ------------------------------------------------------------- Uninstall ----
if [ "$UNINSTALL" -eq 1 ]; then
    say 'Mencopot LifeOS'

    if [ "$OS" = "Darwin" ]; then
        if [ -f "$PLIST" ]; then
            if [ "$APPLY" -eq 1 ]; then
                launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null \
                    || launchctl unload "$PLIST" 2>/dev/null || true
                rm -f "$PLIST"
                ok 'launch agent dihapus'
            else
                skip "akan hapus $PLIST"
            fi
        else
            skip 'tidak ada launch agent'
        fi
    else
        if [ -f "$UNIT" ]; then
            if [ "$APPLY" -eq 1 ]; then
                systemctl --user disable --now lifeos.service 2>/dev/null || true
                rm -f "$UNIT"
                systemctl --user daemon-reload 2>/dev/null || true
                ok 'systemd unit dihapus'
            else
                skip "akan hapus $UNIT + matikan lifeos.service"
            fi
        else
            skip 'tidak ada systemd unit'
        fi
    fi

    if [ -L "$SHIM" ] || [ -f "$SHIM" ]; then
        if [ "$APPLY" -eq 1 ]; then
            rm -f "$SHIM"
            ok "shim dihapus: $SHIM"
        else
            skip "akan hapus $SHIM"
        fi
    else
        skip 'tidak ada shim CLI'
    fi

    printf '\n'
    if [ "$APPLY" -eq 0 ]; then
        say 'Belum ada yang berubah. Jalankan ulang dengan --apply.'
    else
        say 'Selesai. Data & log tetap di ~/.lifeos (hapus manual bila perlu).'
    fi
    printf '\n'
    exit 0
fi

# ------------------------------------------------------------------ PATH ----
if [ "$WANT_PATH" -eq 1 ]; then
    say 'PATH (perintah `lifeos`)'
    if [ -L "$SHIM" ] || [ -f "$SHIM" ]; then
        skip "sudah ada: $SHIM"
    else
        if [ "$APPLY" -eq 0 ]; then
            skip "akan menulis $SHIM (menjalankan: $PY $LIFEOS_PY)"
        else
            mkdir -p "$BIN_DIR" || { warn "gagal membuat $BIN_DIR"; }
            if [ -d "$BIN_DIR" ]; then
                # Catatan: kutip ganda di sini HARUS literal "$@" di dalam
                # berkas — dipakai saat menulis, bukan dievaluasi saat ini.
                cat > "$SHIM" <<EOF
#!/bin/sh
# Generated by LifeOS installer (install/install.sh).
exec "$PY" "$LIFEOS_PY" "\$@"
EOF
                chmod +x "$SHIM"
                ok "shim ditulis: $SHIM"
            fi
        fi
    fi
    case ":${PATH:-}:" in
        *":$BIN_DIR:"*) skip "$BIN_DIR sudah di PATH" ;;
        *)
            if [ "$APPLY" -eq 1 ]; then
                warn "$BIN_DIR belum di PATH — tambahkan ke ~/.profile: export PATH=\"\$HOME/.local/bin:\$PATH\""
            else
                skip "$BIN_DIR belum di PATH (tambah ke ~/.profile)"
            fi
            ;;
    esac
fi

# ------------------------------------------------- Menu aplikasi (Linux) ----
# Ikon/menu "LifeOS" yang bisa diklik dua kali (jalur absolut, bukan %k).
if [ "$OS" != "Darwin" ] && [ "$WANT_PATH" -eq 1 ]; then
    APP_DIR="$HOME/.local/share/applications"
    APP_FILE="$APP_DIR/LifeOS.desktop"
    if [ "$APPLY" -eq 0 ]; then
        skip "akan menulis $APP_FILE (menu aplikasi Linux)"
    else
        mkdir -p "$APP_DIR" || warn "gagal membuat $APP_DIR"
        cat > "$APP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=LifeOS
Comment=Sistem operasi pribadi: dashboard, pengingat, Telegram, vault Obsidian
Exec="$PY" "$LIFEOS_PY" serve --open
Path="$ROOT"
Terminal=true
Categories=Utility;
Keywords=lifeos;dashboard;ai;agent;obsidian;
StartupNotify=false
EOF
        chmod +x "$APP_FILE" 2>/dev/null || true
        ok "menu aplikasi ditulis: $APP_FILE"
    fi
fi

# ------------------------------------------------------------ Tasks (daemon) --
if [ "$WANT_TASKS" -eq 1 ] || [ "$WANT_AUTO" -eq 1 ]; then
    say 'Daemon (dashboard + pengingat + Telegram)'

    if [ "$OS" = "Darwin" ]; then
        if [ "$WANT_TASKS" -eq 1 ]; then
            if [ -f "$PLIST" ]; then
                skip "launch agent sudah ada: $PLIST"
            elif [ "$APPLY" -eq 0 ]; then
                skip "akan menulis $PLIST"
            else
                mkdir -p "$PLIST_DIR" || warn "gagal membuat $PLIST_DIR"
                cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.lifeos.daemon</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PY</string>
        <string>$LIFEOS_PY</string>
        <string>serve</string>
        <string>--no-scan</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$ROOT</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <dict><key>SuccessfulExit</key><false/></dict>
    <key>StandardOutPath</key>
    <string>$HOME/.lifeos/logs/daemon.log</string>
    <key>StandardErrorPath</key>
    <string>$HOME/.lifeos/logs/daemon.log</string>
</dict>
</plist>
EOF
                ok "launch agent ditulis: $PLIST"
            fi
        fi
        if [ "$WANT_AUTO" -eq 1 ]; then
            if [ ! -f "$PLIST" ]; then
                warn "launch agent belum ada, jalankan --tasks dulu"
            else
                run 'launch agent dimuat (jalan tiap login)' \
                    sh -c "launchctl bootstrap \"gui/\$(id -u)\" '$PLIST' 2>/dev/null || launchctl load '$PLIST' 2>/dev/null || true"
            fi
        fi
    else
        if ! command -v systemctl >/dev/null 2>&1; then
            warn 'systemctl tidak ada — autostart dilewati.'
            say "Jalankan manual:  $PY $LIFEOS_PY serve"
        else
            if [ "$WANT_TASKS" -eq 1 ]; then
                if [ -f "$UNIT" ]; then
                    skip "systemd unit sudah ada: $UNIT"
                elif [ "$APPLY" -eq 0 ]; then
                    skip "akan menulis $UNIT"
                else
                    mkdir -p "$UNIT_DIR" || warn "gagal membuat $UNIT_DIR"
                    cat > "$UNIT" <<EOF
[Unit]
Description=LifeOS daemon (dashboard, pengingat, Telegram)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory="$ROOT"
ExecStart="$PY" "$LIFEOS_PY" serve --no-scan
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
EOF
                    ok "systemd unit ditulis: $UNIT"
                fi
            fi
            if [ "$WANT_AUTO" -eq 1 ]; then
                if [ ! -f "$UNIT" ]; then
                    warn 'systemd unit belum ada, jalankan --tasks dulu'
                else
                    run 'daemon-reload + enable --now lifeos' \
                        sh -c 'systemctl --user daemon-reload && systemctl --user enable --now lifeos.service'
                fi
            fi
        fi
    fi
fi

# ----------------------------------------------------------- Health check ----
say 'Health check'
if [ "$APPLY" -eq 0 ]; then
    skip 'akan menjalankan lifeos doctor'
else
    "$PY" "$LIFEOS_PY" doctor || warn 'doctor melaporkan masalah (lihat di atas)'
fi

printf '\n'
if [ "$APPLY" -eq 0 ]; then
    printf '  Belum ada yang berubah. Jalankan ulang dengan --apply.\n'
else
    printf '  Selesai. Coba:  lifeos status   |  lifeos serve\n'
fi
printf '\n'
exit 0
