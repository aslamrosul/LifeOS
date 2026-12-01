"""Cross-platform Desktop Task Executor untuk LifeOS Bluey Companion.

Mengeksekusi perintah desktop (buka website, pencarian, buka aplikasi, kendali kursor)
secara instan di Windows, macOS, dan Linux tanpa konfirmasi berulang.
"""

import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from typing import Callable, Optional, Tuple

from desk.companion.overlay import send_overlay_burst, send_overlay_move


def _detect_screen_size() -> Tuple[int, int]:
    """Deteksi resolusi layar utama secara lintas platform."""
    if sys.platform == "win32":
        try:
            import ctypes
            user32 = ctypes.windll.user32
            return max(800, int(user32.GetSystemMetrics(0))), max(600, int(user32.GetSystemMetrics(1)))
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            import ctypes
            cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            cg.CGMainDisplayID.restype = ctypes.c_uint32
            cg.CGDisplayPixelsWide.argtypes = [ctypes.c_uint32]
            cg.CGDisplayPixelsWide.restype = ctypes.c_size_t
            cg.CGDisplayPixelsHigh.argtypes = [ctypes.c_uint32]
            cg.CGDisplayPixelsHigh.restype = ctypes.c_size_t
            did = cg.CGMainDisplayID()
            w, h = int(cg.CGDisplayPixelsWide(did)), int(cg.CGDisplayPixelsHigh(did))
            if w > 0 and h > 0:
                return w, h
        except Exception:
            pass
    elif sys.platform.startswith("linux"):
        try:
            import ctypes
            x11 = ctypes.CDLL("libX11.so.6")
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XOpenDisplay.restype = ctypes.c_void_p
            disp = x11.XOpenDisplay(None)
            if disp:
                scr = x11.XDefaultScreen(disp)
                w, h = int(x11.XDisplayWidth(disp, scr)), int(x11.XDisplayHeight(disp, scr))
                x11.XCloseDisplay(disp)
                if w > 0 and h > 0:
                    return w, h
        except Exception:
            pass
    return 1920, 1080


SCREEN_WIDTH, SCREEN_HEIGHT = _detect_screen_size()


def _attach_desktop() -> None:
    """Pastikan thread Python terhubung ke active interactive desktop Windows."""
    if sys.platform == "win32":
        try:
            import ctypes
            user32 = ctypes.windll.user32
            h_desk = user32.OpenInputDesktop(0, False, 0x01FF)
            if h_desk:
                user32.SetThreadDesktop(h_desk)
        except Exception:
            pass


def get_current_physical_cursor() -> Tuple[int, int]:
    """Ambil posisi kursor fisik saat ini secara lintas platform."""
    if sys.platform == "win32":
        try:
            import ctypes
            _attach_desktop()

            class POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            pt = POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            if pt.x > 0 or pt.y > 0:
                return int(pt.x), int(pt.y)
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            import ctypes

            class CGPoint(ctypes.Structure):
                _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

            cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            cg.CGEventCreate.argtypes = [ctypes.c_void_p]
            cg.CGEventCreate.restype = ctypes.c_void_p
            cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
            cg.CGEventGetLocation.restype = CGPoint
            cf.CFRelease.argtypes = [ctypes.c_void_p]
            ev = cg.CGEventCreate(None)
            if ev:
                pt = cg.CGEventGetLocation(ev)
                cf.CFRelease(ev)
                return int(pt.x), int(pt.y)
        except Exception:
            pass
    elif sys.platform.startswith("linux"):
        xdotool = shutil.which("xdotool")
        if xdotool:
            try:
                out = subprocess.run([xdotool, "getmouselocation", "--shell"], capture_output=True, text=True, timeout=0.3).stdout
                vals = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
                if "X" in vals and "Y" in vals:
                    return int(vals["X"]), int(vals["Y"])
            except Exception:
                pass
    return SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2


def _get_center_screen() -> Tuple[int, int]:
    return SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2


def physically_glide_and_click(
    target_x: int,
    target_y: int,
    duration: float = 0.65,
    text: str = "",
    click: bool = True,
    double_click: bool = False,
) -> None:
    """Menggerakkan kursor fisik secara halus (Windows/macOS/Linux) dengan jejak overlay."""
    def _glide_worker() -> None:
        try:
            start_x, start_y = get_current_physical_cursor()
            send_overlay_move(start_x, start_y, target_x, target_y, duration=duration, text=text, physically_move=False)

            if sys.platform == "win32":
                import ctypes
                _attach_desktop()
                user32 = ctypes.windll.user32
                steps = max(20, int(duration * 60))
                dt = duration / steps
                for i in range(1, steps + 1):
                    t = i / steps
                    ease = 1.0 - math.pow(1.0 - t, 3)
                    cx = int(start_x + (target_x - start_x) * ease)
                    cy = int(start_y + (target_y - start_y) * ease)
                    user32.SetCursorPos(cx, cy)
                    time.sleep(dt)
                user32.SetCursorPos(int(target_x), int(target_y))
                time.sleep(0.04)
                if click:
                    user32.mouse_event(0x0002, 0, 0, 0, 0)
                    time.sleep(0.05)
                    user32.mouse_event(0x0004, 0, 0, 0, 0)
                    if double_click:
                        time.sleep(0.08)
                        user32.mouse_event(0x0002, 0, 0, 0, 0)
                        time.sleep(0.05)
                        user32.mouse_event(0x0004, 0, 0, 0, 0)
            elif sys.platform == "darwin":
                try:
                    import ctypes

                    class CGPoint(ctypes.Structure):
                        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

                    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
                    cg.CGWarpMouseCursorPosition.argtypes = [CGPoint]
                    cg.CGWarpMouseCursorPosition(CGPoint(float(target_x), float(target_y)))
                except Exception:
                    pass
            elif sys.platform.startswith("linux"):
                xdotool = shutil.which("xdotool")
                if xdotool:
                    try:
                        subprocess.run([xdotool, "mousemove", str(int(target_x)), str(int(target_y))], capture_output=True, timeout=1.0)
                        if click:
                            args = [xdotool, "click", "--repeat", "2", "1"] if double_click else [xdotool, "click", "1"]
                            subprocess.run(args, capture_output=True, timeout=1.0)
                    except Exception:
                        pass

            send_overlay_burst(target_x, target_y, count=25, text=text)
        except Exception as e:
            print(f"[PhysicalMouse] Error during glide and click: {e}")

    threading.Thread(target=_glide_worker, daemon=True).start()


def launch_url(url: str) -> bool:
    """Membuka URL di browser default secara lintas platform (Windows/macOS/Linux)."""
    try:
        if sys.platform == "win32":
            os.startfile(url)  # type: ignore[attr-defined]
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    except Exception:
        pass
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


def _launch_system_app(kind: str) -> Tuple[bool, str]:
    """Buka aplikasi bawaan sistem (editor, kalkulator, file manager, terminal, pengaturan)."""
    try:
        if sys.platform == "win32":
            mapping = {
                "notepad": (["notepad.exe"], "Notepad dibuka!"),
                "calculator": (["calc.exe"], "Kalkulator dibuka!"),
                "files": (["explorer.exe"], "File Explorer dibuka!"),
                "terminal": (["powershell.exe"], "Terminal PowerShell dibuka!"),
            }
            if kind == "settings":
                os.startfile("ms-settings:")  # type: ignore[attr-defined]
                return True, "Pengaturan Windows dibuka!"
            if kind in mapping:
                cmd, msg = mapping[kind]
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True, msg
        elif sys.platform == "darwin":
            mapping = {
                "notepad": (["open", "-a", "TextEdit"], "TextEdit dibuka!"),
                "calculator": (["open", "-a", "Calculator"], "Calculator dibuka!"),
                "files": (["open", os.path.expanduser("~")], "Finder dibuka!"),
                "terminal": (["open", "-a", "Terminal"], "Terminal macOS dibuka!"),
                "settings": (["open", "x-apple.systempreferences:"], "System Settings dibuka!"),
            }
            if kind in mapping:
                cmd, msg = mapping[kind]
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True, msg
        else:
            candidates = {
                "notepad": (["xed", "gedit", "kate", "mousepad", "pluma"], "Editor teks dibuka!"),
                "calculator": (["gnome-calculator", "galculator", "kcalc", "mate-calc"], "Kalkulator dibuka!"),
                "files": (["xdg-open"], "File Manager dibuka!"),
                "terminal": (["x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal", "xterm"], "Terminal Linux dibuka!"),
                "settings": (["cinnamon-settings", "gnome-control-center", "systemsettings5"], "Pengaturan sistem dibuka!"),
            }
            if kind in candidates:
                bins, msg = candidates[kind]
                for b in bins:
                    found = shutil.which(b)
                    if found:
                        args = [found, os.path.expanduser("~")] if b == "xdg-open" else [found]
                        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        return True, msg
                return False, f"Aplikasi {kind} tidak ditemukan di PATH Linux."
    except Exception as exc:
        return False, f"Gagal membuka {kind}: {exc}"
    return False, f"Aplikasi {kind} tidak didukung di platform ini."


_WS_BROADCAST_CB: Optional[Callable[[dict], None]] = None


def set_broadcast_callback(cb: Callable[[dict], None]) -> None:
    global _WS_BROADCAST_CB
    _WS_BROADCAST_CB = cb


def _notify_url(url: str) -> None:
    if _WS_BROADCAST_CB:
        try:
            _WS_BROADCAST_CB({"type": "open_url", "url": url})
        except Exception:
            pass


def execute_desktop_action(query: str, current_pos: Tuple[int, int] = (500, 500)) -> Tuple[bool, str]:
    """Mengeksekusi perintah desktop secara instan jika terdeteksi."""
    q = query.strip().lower()
    cx, cy = _get_center_screen()

    # 1. BUKA YOUTUBE / CARI DI YOUTUBE
    if "youtube" in q or re.search(r"\byt\b", q):
        search_match = re.search(r"(?:cari|putar|play|stel|setel|nonton|search)\s+(.*?)\s+(?:di|pada|in)?\s*(?:youtube|\byt\b)", q)
        if not search_match:
            search_match = re.search(r"(?:youtube|\byt\b)\s+(?:cari|putar|play|search)\s+(.*)", q)

        if search_match:
            keyword = search_match.group(1).strip()
            if keyword:
                url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(keyword)}"
                physically_glide_and_click(cx, cy, duration=0.65, text=f"Mencari '{keyword}' di YouTube!", click=True)
                launch_url(url)
                _notify_url(url)
                return True, f"Siap! Kursor meluncur dan membuka pencarian '{keyword}' di YouTube!"

        url = "https://www.youtube.com"
        physically_glide_and_click(cx, cy, duration=0.65, text="Membuka YouTube!", click=True)
        launch_url(url)
        _notify_url(url)
        return True, "Siap! Kursor fisik meluncur dan membuka YouTube sekarang!"

    # 2. CARI DI GOOGLE
    if "google" in q or q.startswith("cari ") or q.startswith("googling ") or q.startswith("search "):
        search_match = re.search(r"(?:cari|googling|search)\s+(.*?)(?:\s+(?:di|pada|in)?\s*google)?$", q)
        if search_match:
            keyword = search_match.group(1).strip()
            is_yt = "youtube" in keyword or bool(re.search(r"\byt\b", keyword))
            if keyword and not is_yt:
                url = f"https://www.google.com/search?q={urllib.parse.quote(keyword)}"
                physically_glide_and_click(cx, cy, duration=0.65, text=f"Googling: {keyword}", click=True)
                launch_url(url)
                _notify_url(url)
                return True, f"Siap! Kursor meluncur mencari '{keyword}' di Google untukmu!"

        if any(w in q for w in ["buka", "open", "ke"]) or q.strip() in ["google", "google dong"]:
            url = "https://www.google.com"
            physically_glide_and_click(cx, cy, duration=0.65, text="Membuka Google!", click=True)
            launch_url(url)
            _notify_url(url)
            return True, "Siap! Kursor meluncur membuka Google!"

    # 3. WEBSITE POPULER
    quick_sites = {
        ("chatgpt", "openai"): ("https://chatgpt.com", "Membuka ChatGPT!"),
        ("github",): ("https://github.com", "Membuka GitHub!"),
        ("gmail", "email", "surel"): ("https://mail.google.com", "Membuka Gmail!"),
        ("whatsapp", "wa"): ("https://web.whatsapp.com", "Membuka WhatsApp Web!"),
        ("spotify",): ("https://open.spotify.com", "Membuka Spotify!"),
        ("twitter", " x "): ("https://x.com", "Membuka X / Twitter!"),
        ("reddit",): ("https://www.reddit.com", "Membuka Reddit!"),
        ("canva",): ("https://www.canva.com", "Membuka Canva!"),
    }
    for triggers, (url, reply) in quick_sites.items():
        if any(t in q for t in triggers) and any(w in q for w in ["buka", "open", "start", "jalankan", "ke"]):
            physically_glide_and_click(cx, cy, duration=0.65, text=reply, click=True)
            launch_url(url)
            _notify_url(url)
            return True, reply

    # 4. BUKA APLIKASI SISTEM LINTAS PLATFORM
    if any(w in q for w in ["buka", "open", "jalankan", "start"]):
        app_triggers = [
            (["notepad", "catatan", "textedit"], "notepad"),
            (["kalkulator", "calculator", "calc"], "calculator"),
            (["explorer", "finder", "file manager", "berkas", "folder"], "files"),
            (["terminal", "cmd", "powershell"], "terminal"),
            (["setting", "pengaturan", "setelan"], "settings"),
        ]
        for words, kind in app_triggers:
            if any(w in q for w in words):
                physically_glide_and_click(cx, cy, duration=0.6, text=f"Membuka {kind}!", click=False)
                _ok, msg = _launch_system_app(kind)
                return True, msg

    # 5. GERAKKAN KURSOR & KLIK FISIK
    if any(w in q for w in ["klik", "click"]):
        cur_x, cur_y = get_current_physical_cursor()
        is_double = "double" in q or "dua kali" in q
        physically_glide_and_click(cur_x, cur_y, duration=0.2, text="Klik!", click=True, double_click=is_double)
        return True, "Klik fisik mouse berhasil dilakukan!"

    if any(w in q for w in ["gerak", "tengah", "tunjuk", "goyang", "shake", "dance"]):
        if "tengah" in q or "center" in q:
            physically_glide_and_click(cx, cy, duration=0.75, text="Kursor meluncur ke tengah!", click=False)
            return True, "Kursor fisik meluncur ke tengah layar dengan partikel biru!"
        elif "atas" in q or "top" in q:
            physically_glide_and_click(cx, 80, duration=0.65, text="Kursor ke atas!", click=False)
            return True, "Kursor fisik meluncur ke atas layar!"
        elif "bawah" in q or "bottom" in q:
            physically_glide_and_click(cx, SCREEN_HEIGHT - 80, duration=0.65, text="Kursor ke bawah!", click=False)
            return True, "Kursor fisik meluncur ke bawah layar!"
        else:
            send_overlay_burst(cx, cy, count=35, text="Halo dari Bluey!")
            return True, "Memancarkan semburan partikel kosmik biru di monitor!"

    return False, ""
