# -*- coding: utf-8 -*-
"""Jembatan antar sistem operasi — satu tempat untuk semua panggilan ber-OS.

Windows adalah platform resmi LifeOS (pemasang `install.ps1`, hotkey
RegisterHotKey, perekam fokus Win32, peluncur VBS). Tetapi CLI inti
(`lifeos status/note/task/backup/serve/...`) dijanjikan jalan di Linux dan
macOS juga, jadi setiap pemanggilan yang bergantung OS melewati modul ini:

    core.compat.no_console()    -> kwargs anti-jendela-konsol (hanya Windows)
    core.compat.open_path(p)    -> startfile (Win) / open (mac) / xdg-open
    core.compat.find_browser()  -> Chrome/Edge/Chromium headless lintas OS
    core.compat.running_pids()  -> PID proses: CIM (Win) / pgrep (POSIX)

Aturan main: tidak ada fungsi di sini yang boleh melempar exception — gagal
berarti nilai aman ("", [], False), karena pemanggilnya cuma ingin melapor,
bukan mati. Stdlib saja, tanpa dependensi tambahan.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
IS_POSIX = not IS_WIN
PLATFORM_NAME = {
    "win32": "Windows",
    "darwin": "macOS",
    "linux": "Linux",
}.get(sys.platform, sys.platform)


def no_console() -> dict:
    """kwargs subprocess supaya jendela konsol Windows tidak ikut muncul.

    `CREATE_NO_WINDOW` hanya ada di Windows; di POSIX cukup dict kosong.
    """
    if not IS_WIN:
        return {}
    try:
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    except Exception:                       # pragma: no cover - defensif
        return {}


def open_path(path: str | Path) -> bool:
    """Buka file/pakai aplikasi default sistem. True kalau perintah terkirim."""
    target = str(path)
    try:
        if IS_WIN:
            os.startfile(target)            # type: ignore[attr-defined]
            return True
        cmd = ["open", target] if IS_MAC else ["xdg-open", target]
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


# Kandidat Windows: path tetap (lebih andal daripada PATH yang sering kosong).
_CHROME_WIN = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)
# Nama di PATH untuk Linux/macOS (juga menangkap instalasi Windows via PATH).
# Hanya Chrome/Edge/Chromium — Firefox tidak mengenali flag headless
# `--headless=new --print-to-pdf` yang dipakai modules/logbook.py.
_BROWSER_NAMES = (
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
    "microsoft-edge", "chrome", "msedge", "chrome.exe", "msedge.exe",
)


def find_browser() -> str:
    """Executable browser untuk render PDF headless; "" kalau tak ditemukan."""
    if IS_WIN:
        for cand in _CHROME_WIN:
            try:
                if Path(cand).exists():
                    return cand
            except OSError:
                continue
    for name in _BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return ""


def running_pids(needle: str, timeout: float = 25.0) -> list[int]:
    """PID proses yang perintahnya mengandung `needle` (proses sendiri dibuang).

    Windows: PowerShell/CIM. Linux & macOS: `pgrep -f`. Gagal = daftar kosong —
    pemanggil (`lifeos doctor`, runner uji) cukup melaporkan "tak berjalan".
    """
    me = os.getpid()
    try:
        if IS_WIN:
            escaped = needle.replace("'", "''")
            ps = (
                "(Get-CimInstance Win32_Process "
                "-Filter \"Name like 'python%'\" | Where-Object { "
                f"$_.CommandLine -like '*{escaped}*' }} | "
                "ForEach-Object { $_.ProcessId }) -join ','"
            )
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True, text=True, timeout=timeout,
                **no_console(),
            ).stdout or ""
            raw = out.replace(",", " ").split()
        else:
            out = subprocess.run(
                ["pgrep", "-f", needle],
                capture_output=True, text=True, timeout=timeout,
                **no_console(),
            ).stdout or ""
            raw = out.split()
        pids = [int(x) for x in raw if str(x).strip().isdigit()]
        return [p for p in pids if p != me]
    except Exception:
        return []


def launcher_hint(kind: str = "assistant") -> str:
    """Cara menjalankan ulang sesuatu — teks bantuan yang mengikuti platform."""
    if kind == "assistant":
        return "desk/start-assistant.vbs" if IS_WIN else "desk/start-assistant.sh"
    return "install/install.ps1" if IS_WIN else "install/install.sh"


def temp_dir() -> str:
    """Folder temp sistem (Windows: %TEMP%, POSIX: $TMPDIR/tmp)."""
    try:
        return tempfile.gettempdir()
    except Exception:                       # pragma: no cover - defensif
        return "/tmp" if IS_POSIX else r"C:\Windows\Temp"
