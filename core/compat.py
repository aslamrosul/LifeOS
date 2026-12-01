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
    core.compat.pid_alive(pid)  -> PID masih hidup? (tanpa risiko bunuh proses)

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
# PyInstaller menyetel sys.frozen — dipakai untuk membedakan instalasi source
# (python lifeos.py ...) dengan build exe (lifeos.exe) yang TIDAK membawa
# asisten desktop (lihat install/build-exe.ps1).
IS_FROZEN = bool(getattr(sys, "frozen", False))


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


def pid_alive(pid: int) -> bool:
    """PID ini masih hidup? Aman dipanggil untuk PID milik proses lain.

    JANGAN pakai ``os.kill(pid, 0)`` di Windows: di sana sinyal selain
    CTRL_C/CTRL_BREAK diterjemahkan jadi ``TerminateProcess`` — bukan ngecek,
    tapi membunuh. Windows pakai OpenProcess + GetExitCodeProcess (SINCHRONIZE
    saja, tanpa hak terminate), POSIX pakai os.kill(pid, 0) yang memang aman.
    """
    if pid <= 0:
        return False
    try:
        if IS_WIN:
            import ctypes

            k32 = ctypes.windll.kernel32
            # GetExitCodeProcess minta PROCESS_QUERY_[LIMITED_]INFORMATION;
            # SYNCHRONIZE saja membuatnya gagal dan proses hidup terbaca mati.
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            SYNCHRONIZE = 0x00100000
            STILL_ACTIVE = 259
            access = PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE
            handle = k32.OpenProcess(access, False, pid)
            if not handle:
                return False                       # tak ada / akses ditolak
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(handle, ctypes.byref(code))
            k32.CloseHandle(handle)
            return bool(ok) and code.value == STILL_ACTIVE
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True                                # ada, beda user
    except Exception:
        return False


def launcher_hint(kind: str = "assistant") -> str:
    """Cara menjalankan ulang sesuatu — teks bantuan yang mengikuti platform.

    Build exe (``IS_FROZEN``) tidak membawa ``desk/`` sama sekali — asisten
    desktop, pystray, dan Pillow sengaja dikecualikan (install/build-exe.ps1).
    Karena itu hint-nya harus jujur: menyuruh user membuka berkas yang tidak
    pernah ada di instalasinya hanya membingungkan.
    """
    if kind == "assistant":
        if IS_FROZEN:
            return ("tidak termasuk di build exe — unduh `Source code (zip)` "
                    "lalu `install\\install.ps1 -Apply`")
        return "desk/start-assistant.vbs" if IS_WIN else "desk/start-assistant.sh"
    if IS_FROZEN:
        return "install/install.ps1 (dari Source code (zip))"
    return "install/install.ps1" if IS_WIN else "install/install.sh"


def temp_dir() -> str:
    """Folder temp sistem (Windows: %TEMP%, POSIX: $TMPDIR/tmp)."""
    try:
        return tempfile.gettempdir()
    except Exception:                       # pragma: no cover - defensif
        return "/tmp" if IS_POSIX else r"C:\Windows\Temp"


def local_lan_ips() -> list[str]:
    """Daftar IPv4 LAN privat mesin ini untuk pairing iOS/Android/desktop."""
    import ipaddress
    import socket

    found: list[str] = []

    def _add(ip: str) -> None:
        if not ip or ip in found or ip.startswith("127."):
            return
        try:
            addr = ipaddress.ip_address(ip)
            if addr.version == 4 and (addr.is_private or addr.is_link_local):
                found.append(ip)
        except ValueError:
            pass

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            _add(sock.getsockname()[0])
        finally:
            sock.close()
    except OSError:
        pass

    if IS_MAC and found:
        return found

    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            _add(ip)
    except OSError:
        pass

    return found or ["127.0.0.1"]


def is_private_host(host: str) -> bool:
    """True bila host adalah loopback, IP LAN privat/Tailscale, atau nama .local.

    Menolak domain publik dan IP publik agar DNS-rebinding tetap terblokir
    saat server berjalan dalam mode LAN untuk aplikasi iOS/Android.
    """
    import ipaddress

    name = (host or "").strip().strip("[]").lower()
    if not name:
        return False
    if name in ("localhost", "127.0.0.1", "::1"):
        return True
    if name.endswith(".local") and " " not in name and "/" not in name:
        return True
    try:
        addr = ipaddress.ip_address(name)
        if addr.is_loopback or addr.is_private or addr.is_link_local:
            return True
        # Tailscale / CGNAT range 100.64.0.0/10
        if addr.version == 4 and addr in ipaddress.ip_network("100.64.0.0/10"):
            return True
        return False
    except ValueError:
        return False
