# -*- coding: utf-8 -*-
"""Hotkey global Ctrl+Alt+K — mixin milik Assistant.

Windows (jalur utama): RegisterHotKey di thread sendiri (nol CPU, WM_HOTKEY
dikirim ke jendela tak terlihat "LifeOS Hotkey"). Kalau gagal (kombinasi
terpegang proses lain), jatuh ke polling tiap 50 ms.

Linux/macOS: RegisterHotKey tidak ada, jadi memakai `pynput` bila terpasang
(pip install pynput). Tanpa pynput hotkey global memang mati — asisten tetap
bisa dibuka dari tray.
"""
import ctypes
import sys
import time

if sys.platform == "win32":
    from ctypes import wintypes
else:
    wintypes = None                     # type: ignore[assignment]


class HotkeyMixin:
    # -- hotkey global: Ctrl+Alt+K ------------------------------------- #
    @staticmethod
    def _combo_pressed() -> bool:
        """Ctrl+Alt+K sedang ditekan? GetAsyncKeyState murah (~µs)."""
        try:
            u32 = ctypes.windll.user32
            k = u32.GetAsyncKeyState(0x4B) & 0x8000       # K
            ctrl = (u32.GetAsyncKeyState(0x11) & 0x8000) or \
                   (u32.GetAsyncKeyState(0xA2) & 0x8000)   # Ctrl L/R
            alt = (u32.GetAsyncKeyState(0x12) & 0x8000) or \
                  (u32.GetAsyncKeyState(0xA5) & 0x8000)    # Alt L/R
            return bool(k and ctrl and alt)
        except Exception:
            return False

    def _hk_scan(self, hit: bool) -> None:
        """Satu kali cek hotkey — edge-triggered, satu tean = satu aksi."""
        if hit and self._hk_armed:
            self._hk_armed = False
            self._act_q.put("toggle")
        elif not hit:
            self._hk_armed = True

    def _hk_loop(self) -> None:
        """FALLBACK: poll hotkey tiap 50ms (dipakai kalau RegisterHotKey
        gagal — mis. kombinasi sudah dipakai aplikasi lain)."""
        while not self._dead:
            try:
                self._hk_scan(self._combo_pressed())
            except Exception:
                pass
            time.sleep(0.05)

    def _hk_register(self) -> bool:
        """Jalur UTAMA: RegisterHotKey(Ctrl+Alt+K) di thread sendiri.

        Kenapa bukan polling: GetAsyncKeyState ternyata tidak melihat
        status tombol di mesin ini (diuji: 256 kunci disampel 3 detik tak
        satu pun terbaca, injeksi pun lolos). RegisterHotKey disampaikan
        sistem sebagai WM_HOTKEY ke jendela kita — nol CPU, tak pernah
        meleset walau tombol ditekan sebentar.

        Jendela tersembunyi sengaja ATAS (top-level), bukan message-only,
        supaya bisa diperiksa dari proses lain (EnumWindows by class) untuk
        membuktikan hotkey benar-benar terdaftar.
        """
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        # restype + argtypes WAJIB: default c_int memotong pointer di x64,
        # dan tanpa argtypes str Python dikirim sebagai char* padahal API-nya
        # Wide -> nama kelas salah kapital & CreateWindowExW gagal (1407).
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.DefWindowProcW.argtypes = [wintypes.HWND, ctypes.c_uint,
                                          wintypes.WPARAM, wintypes.LPARAM]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
            wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE,
            ctypes.c_void_p]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int,
                                          ctypes.c_uint, ctypes.c_uint]
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.GetMessageW.restype = ctypes.c_int
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG),
                                       wintypes.HWND, ctypes.c_uint,
                                       ctypes.c_uint]
        user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.restype = ctypes.c_ssize_t
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        WM_HOTKEY = 0x0312
        MOD_ALT, MOD_CTRL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
        VK_K = 0x4B
        HK_ID = 0x4C4F           # 'LO'
        CLS = "LifeOSHotkeyWnd"

        WNDPROC = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, ctypes.c_uint,
            wintypes.WPARAM, wintypes.LPARAM)

        @WNDPROC
        def wndproc(hwnd, msg, wp, lp):
            try:
                if msg == WM_HOTKEY:
                    self._act_q.put("toggle")
                    return 0
            except Exception:
                pass
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        class WNDCLASS(ctypes.Structure):
            _fields_ = [("style", ctypes.c_uint),
                        ("lpfnWndProc", WNDPROC),
                        ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int),
                        ("hInstance", wintypes.HINSTANCE),
                        ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE),   # wintypes tak punya HCURSOR
                        ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR),
                        ("lpszClassName", wintypes.LPCWSTR)]

        hinst = kernel32.GetModuleHandleW(None)
        # jaga referensi: ctypes menyimpan callback di dalam struct
        self._hk_wc = WNDCLASS(0, wndproc, 0, 0, hinst, None, None, None,
                               None, CLS)
        user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
        user32.RegisterClassW.restype = wintypes.ATOM
        if not user32.RegisterClassW(ctypes.byref(self._hk_wc)):
            if kernel32.GetLastError() != 1410:      # 1410 = class sudah ada
                return False
        hwnd = user32.CreateWindowExW(
            0x0080, CLS, "LifeOS Hotkey", 0,          # WS_EX_TOOLWINDOW
            0, 0, 0, 0, None, None, hinst, None)
        if not hwnd:
            return False
        self._hk_tid = kernel32.GetCurrentThreadId()   # sebelum hwnd: destroy()
        self._hk_hwnd = hwnd                            # bisa membacanya kapan saja
        if not user32.RegisterHotKey(hwnd, HK_ID,
                                     MOD_ALT | MOD_CTRL | MOD_NOREPEAT, VK_K):
            user32.DestroyWindow(hwnd)
            self._hk_hwnd = None
            self._hk_tid = None
            return False

        msg = wintypes.MSG()
        while not self._dead:
            n = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if n <= 0:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        try:
            user32.UnregisterHotKey(hwnd, HK_ID)
            user32.DestroyWindow(hwnd)
        except Exception:
            pass
        self._hk_hwnd = None
        self._hk_tid = None
        return True

    def _hk_pynput(self) -> bool:
        """Linux/macOS: global hotkey lewat pynput (opsional). True = aktif.

        macOS minta izin Accessibility (System Settings -> Privacy &
        Accessibility) sebelum listener boleh membaca tombol; Linux butuh
        X11 (di Wayland sering ditolak). Gagal di sini bukan error fatal:
        asisten tetap jalan, hanya hotkeynya yang mati — buka dari tray.
        """
        try:
            from pynput import keyboard
        except ImportError:
            print("[hotkey] pynput tidak terpasang -> hotkey global mati "
                  "(pip install pynput); buka asisten dari tray")
            return False
        try:
            listener = keyboard.GlobalHotKeys(
                {"<ctrl>+<alt>+k": lambda: self._act_q.put("toggle")})
            listener.start()
        except Exception as exc:
            print(f"[hotkey] pynput gagal ({exc}) -> hotkey global mati")
            return False
        self._hk_listener = listener
        print("[hotkey] pynput aktif (Ctrl+Alt+K)")
        while not self._dead:            # thread ini daemon: mati bersama proses
            time.sleep(0.2)
        try:
            listener.stop()
        except Exception:
            pass
        return True

    def _hk_run(self) -> None:
        """Entry thread hotkey: RegisterHotKey dulu, kalau gagal polling."""
        if sys.platform != "win32":
            self._hk_pynput()
            return
        try:
            if self._hk_register():
                return
        except Exception as exc:
            print(f"[hotkey] RegisterHotKey gagal ({exc}) -> polling")
        else:
            print("[hotkey] tak bisa daftar (jendela/kombinasi) -> polling")
        self._hk_loop()
