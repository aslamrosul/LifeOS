"""Cross-platform Mouse Tracker untuk LifeOS Bluey Companion.

Membaca koordinat fisik kursor secara real-time di Windows, macOS, dan Linux
dengan overhead CPU minimal dan nol dependensi eksternal, lalu menormalisasi
koordinat tersebut ke rentang 0..1000.
"""

import ctypes
import shutil
import subprocess
import sys
import threading
import time
from typing import Callable, Optional, Tuple


class _WinPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


def _detect_platform_label() -> str:
    if sys.platform == "win32":
        return "Windows"
    if sys.platform == "darwin":
        return "macOS"
    if sys.platform.startswith("linux"):
        return "Linux"
    return sys.platform


class MouseTracker:
    def __init__(self, fps: int = 60, deadzone: int = 2):
        self.fps = max(10, min(120, fps))
        self.interval = 1.0 / self.fps
        self.deadzone = deadzone
        self.platform = _detect_platform_label()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._callback: Optional[Callable[[int, int, int, int], None]] = None

        self._last_raw: Tuple[int, int] = (0, 0)
        self._last_norm: Tuple[int, int] = (500, 500)

        # Cached native handles (macOS CoreGraphics / Linux X11)
        self._cg = None
        self._cf = None
        self._x11 = None
        self._x11_display = None
        self._x11_root = None
        self._xdotool = shutil.which("xdotool") if sys.platform.startswith("linux") else None

        self.screen_width = 1920
        self.screen_height = 1080
        self._init_native_backend()
        self._update_screen_size()

    def _init_native_backend(self) -> None:
        if sys.platform == "darwin":
            try:
                cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
                cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
                cg.CGEventCreate.argtypes = [ctypes.c_void_p]
                cg.CGEventCreate.restype = ctypes.c_void_p
                cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
                cg.CGEventGetLocation.restype = _CGPoint
                cg.CGMainDisplayID.restype = ctypes.c_uint32
                cg.CGDisplayPixelsWide.argtypes = [ctypes.c_uint32]
                cg.CGDisplayPixelsWide.restype = ctypes.c_size_t
                cg.CGDisplayPixelsHigh.argtypes = [ctypes.c_uint32]
                cg.CGDisplayPixelsHigh.restype = ctypes.c_size_t
                cf.CFRelease.argtypes = [ctypes.c_void_p]
                self._cg = cg
                self._cf = cf
            except Exception:
                self._cg = None
                self._cf = None
        elif sys.platform.startswith("linux"):
            try:
                x11 = ctypes.CDLL("libX11.so.6")
                x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
                x11.XOpenDisplay.restype = ctypes.c_void_p
                disp = x11.XOpenDisplay(None)
                if disp:
                    x11.XDefaultScreen.argtypes = [ctypes.c_void_p]
                    x11.XDefaultScreen.restype = ctypes.c_int
                    x11.XDisplayWidth.argtypes = [ctypes.c_void_p, ctypes.c_int]
                    x11.XDisplayWidth.restype = ctypes.c_int
                    x11.XDisplayHeight.argtypes = [ctypes.c_void_p, ctypes.c_int]
                    x11.XDisplayHeight.restype = ctypes.c_int
                    x11.XRootWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
                    x11.XRootWindow.restype = ctypes.c_ulong
                    x11.XQueryPointer.argtypes = [
                        ctypes.c_void_p,
                        ctypes.c_ulong,
                        ctypes.POINTER(ctypes.c_ulong),
                        ctypes.POINTER(ctypes.c_ulong),
                        ctypes.POINTER(ctypes.c_int),
                        ctypes.POINTER(ctypes.c_int),
                        ctypes.POINTER(ctypes.c_int),
                        ctypes.POINTER(ctypes.c_int),
                        ctypes.POINTER(ctypes.c_uint),
                    ]
                    x11.XQueryPointer.restype = ctypes.c_int
                    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
                    screen = x11.XDefaultScreen(disp)
                    self._x11 = x11
                    self._x11_display = disp
                    self._x11_root = x11.XRootWindow(disp, screen)
            except Exception:
                self._x11 = None
                self._x11_display = None

    def _attach_desktop(self) -> None:
        """Pastikan thread terhubung ke active input desktop Windows."""
        if sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                h_desk = user32.OpenInputDesktop(0, False, 0x01FF)
                if h_desk:
                    user32.SetThreadDesktop(h_desk)
            except Exception:
                pass

    def _update_screen_size(self) -> None:
        """Ambil dimensi layar fisik utama lintas OS."""
        if sys.platform == "win32":
            try:
                self._attach_desktop()
                user32 = ctypes.windll.user32
                self.screen_width = max(1, int(user32.GetSystemMetrics(0)))
                self.screen_height = max(1, int(user32.GetSystemMetrics(1)))
            except Exception:
                pass
        elif sys.platform == "darwin" and self._cg is not None:
            try:
                did = self._cg.CGMainDisplayID()
                w = int(self._cg.CGDisplayPixelsWide(did))
                h = int(self._cg.CGDisplayPixelsHigh(did))
                if w > 0 and h > 0:
                    self.screen_width, self.screen_height = w, h
            except Exception:
                pass
        elif sys.platform.startswith("linux") and self._x11 is not None and self._x11_display:
            try:
                screen = self._x11.XDefaultScreen(self._x11_display)
                w = int(self._x11.XDisplayWidth(self._x11_display, screen))
                h = int(self._x11.XDisplayHeight(self._x11_display, screen))
                if w > 0 and h > 0:
                    self.screen_width, self.screen_height = w, h
            except Exception:
                pass

    def get_raw_position(self) -> Tuple[int, int]:
        """Ambil posisi mentah (piksel layar) kursor secara lintas platform."""
        if sys.platform == "win32":
            try:
                pt = _WinPoint()
                if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                    return int(pt.x), int(pt.y)
                self._attach_desktop()
                if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                    return int(pt.x), int(pt.y)
            except Exception:
                pass
            return self._last_raw

        if sys.platform == "darwin" and self._cg is not None:
            try:
                ev = self._cg.CGEventCreate(None)
                if ev:
                    pt = self._cg.CGEventGetLocation(ev)
                    if self._cf is not None:
                        self._cf.CFRelease(ev)
                    return int(pt.x), int(pt.y)
            except Exception:
                pass
            return self._last_raw

        if sys.platform.startswith("linux"):
            if self._x11 is not None and self._x11_display and self._x11_root:
                try:
                    root_ret = ctypes.c_ulong()
                    child_ret = ctypes.c_ulong()
                    rx = ctypes.c_int()
                    ry = ctypes.c_int()
                    wx = ctypes.c_int()
                    wy = ctypes.c_int()
                    mask = ctypes.c_uint()
                    ok = self._x11.XQueryPointer(
                        self._x11_display,
                        self._x11_root,
                        ctypes.byref(root_ret),
                        ctypes.byref(child_ret),
                        ctypes.byref(rx),
                        ctypes.byref(ry),
                        ctypes.byref(wx),
                        ctypes.byref(wy),
                        ctypes.byref(mask),
                    )
                    if ok:
                        return int(rx.value), int(ry.value)
                except Exception:
                    pass
            if self._xdotool:
                try:
                    out = subprocess.run(
                        [self._xdotool, "getmouselocation", "--shell"],
                        capture_output=True,
                        text=True,
                        timeout=0.3,
                    ).stdout
                    vals = {}
                    for line in out.splitlines():
                        if "=" in line:
                            k, v = line.split("=", 1)
                            vals[k.strip()] = v.strip()
                    if "X" in vals and "Y" in vals:
                        return int(vals["X"]), int(vals["Y"])
                except Exception:
                    pass
        return self._last_raw

    def get_normalized_position(self) -> Tuple[int, int]:
        """Ambil posisi kursor yang dinormalisasi ke rentang 0..1000."""
        raw_x, raw_y = self.get_raw_position()
        norm_x = int(max(0, min(1000, (raw_x / max(1, self.screen_width)) * 1000)))
        norm_y = int(max(0, min(1000, (raw_y / max(1, self.screen_height)) * 1000)))
        return norm_x, norm_y

    def start(self, callback: Optional[Callable[[int, int, int, int], None]] = None) -> None:
        """Mulai thread pemantauan kursor mouse di latar belakang."""
        if self._running:
            return
        self._callback = callback
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, name="BlueyMouseTracker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Hentikan thread pemantauan dan bebaskan handle native."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        if self._x11 is not None and self._x11_display:
            try:
                self._x11.XCloseDisplay(self._x11_display)
            except Exception:
                pass
            self._x11_display = None

    def _run_loop(self) -> None:
        self._attach_desktop()
        last_x, last_y = self.get_raw_position()
        while self._running:
            raw_x, raw_y = self.get_raw_position()
            dx = abs(raw_x - last_x)
            dy = abs(raw_y - last_y)

            if dx >= self.deadzone or dy >= self.deadzone:
                last_x, last_y = raw_x, raw_y
                norm_x = int(max(0, min(1000, (raw_x / max(1, self.screen_width)) * 1000)))
                norm_y = int(max(0, min(1000, (raw_y / max(1, self.screen_height)) * 1000)))
                self._last_raw = (raw_x, raw_y)
                self._last_norm = (norm_x, norm_y)

                if self._callback:
                    try:
                        self._callback(norm_x, norm_y, raw_x, raw_y)
                    except Exception as e:
                        print(f"[MouseTracker] Callback error: {e}")

            time.sleep(self.interval)


if __name__ == "__main__":
    tracker = MouseTracker(fps=30)
    print(f"Platform: {tracker.platform} | Layar: {tracker.screen_width}x{tracker.screen_height}")
    print("Menguji pelacakan mouse (tekan Ctrl+C untuk berhenti)...")
    try:
        def on_move(nx, ny, rx, ry):
            print(f"\rNormal: ({nx:4d}, {ny:4d}) | Piksel: ({rx:4d}, {ry:4d})", end="", flush=True)

        tracker.start(on_move)
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        tracker.stop()
        print("\nSelesai.")
