# -*- coding: utf-8 -*-
"""Uji dalam-proses: _hk_run benar-benar membuat jendela hotkey +
RegisterHotKey berhasil, dan proses lain DITOLAK memegang kombinasi sama."""

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
OUT = _Path(__file__).resolve().parent / "_out"
OUT.mkdir(parents=True, exist_ok=True)
CI = bool(_os.environ.get("CI"))
_sys.path.insert(0, str(ROOT / "desk"))
_sys.path.insert(0, str(ROOT))

# RegisterHotKey itu API Windows — di Linux/macOS hotkey global memakai
# pynput (diuji terpisah), jadi suite ini dilewati, bukan gagal.
if _sys.platform != "win32":
    print("SKIP: suite hotkey memakai RegisterHotKey — khusus Windows")
    _sys.exit(0)

import ctypes
import sys
import threading
import time

from ctypes import wintypes

sys.path.insert(0, str(ROOT / "desk"))
import _state                 # jaring pengaman state ~/.lifeos
_state.guard()                # snapshot kini, pulih saat keluar
import assistant as A  # noqa: E402

FAILS = []


def ck(name, cond, info=""):
    print(("OK   " if cond else "FAIL ") + name +
          ("" if info == "" else f"   [{info}]"))
    if not cond:
        FAILS.append(name)


u32 = ctypes.windll.user32
k32 = ctypes.windll.kernel32
u32.PostMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM,
                             wintypes.LPARAM]
u32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_uint,
                               ctypes.c_uint]
u32.IsWindowVisible.argtypes = [wintypes.HWND]
u32.IsWindowVisible.restype = ctypes.c_bool
u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

# suite ini menguji Mekanisme hotkey secara isolasi -> butuh kombinasi
# bebas. Kalau asisten sedang jalan, dialah yang memegang Ctrl+Alt+K dan
# suite ini harus dilewati (asisten yang berjalan diuji live_hotkey2.py).
k32.SetLastError(0)
if u32.RegisterHotKey(None, 0x9999, 0x0001 | 0x0002, 0x4B):
    u32.UnregisterHotKey(None, 0x9999)
elif k32.GetLastError() == 1409:
    print("SKIP: Ctrl+Alt+K sudah dipegang proses lain (asisten berjalan). "
          "Jalankan suite ini tanpa asisten; untuk asisten yang berjalan "
          "pakai live_hotkey2.py")
    sys.exit(0)

app = A.Assistant()
th = threading.Thread(target=app._hk_run, daemon=True)
th.start()
for _ in range(50):
    app.update()
    time.sleep(0.05)
    if getattr(app, "_hk_hwnd", None):
        break

print("hk_hwnd =", app._hk_hwnd, " hk_tid =", app._hk_tid)
ck("thread hotkey hidup", th.is_alive())
ck("jendela hotkey dibuat", bool(app._hk_hwnd), app._hk_hwnd)


def class_of(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return buf.value


hk = app._hk_hwnd
ck("class jendela hotkey benar", class_of(hk) == "LifeOSHotkeyWnd",
   class_of(hk))
ck("jendela hotkey tersembunyi (tak muncul di layar)",
   not bool(u32.IsWindowVisible(hk)), bool(u32.IsWindowVisible(hk)))

# proses lain mencoba merebut kombinasi yang sama
k32.SetLastError(0)
got = u32.RegisterHotKey(None, 0x1234, 0x0001 | 0x0002, 0x4B)
err = k32.GetLastError()
ck("proses lain DITOLAK pegang Ctrl+Alt+K (1409 = sudah dipakai)",
   (not got) and err == 1409, f"got={got} err={err}")
if got:
    u32.UnregisterHotKey(None, 0x1234)

# WM_HOTKEY masuk -> aksi 'show' terantre di main thread
before = app._act_q.qsize()
u32.PostMessageW(hk, 0x0312, 0x4C4F, (0x4B << 16) | 0x0003)
time.sleep(0.4)
ck("WM_HOTKEY -> aksi 'toggle' terantre", app._act_q.qsize() > before,
   app._act_q.qsize() - before)

app._dead = False
app.destroy()
time.sleep(0.4)
ck("thread hotkey berhenti setelah destroy (WM_QUIT)", not th.is_alive())

# setelah dilepas, kombinasi bebas lagi
time.sleep(0.3)
k32.SetLastError(0)
got2 = u32.RegisterHotKey(None, 0x1234, 0x0001 | 0x0002, 0x4B)
err2 = k32.GetLastError()
ck("setelah keluar, Ctrl+Alt+K bebas untuk aplikasi lain",
   bool(got2), f"got={got2} err={err2}")
if got2:
    u32.UnregisterHotKey(None, 0x1234)

print(f"\n{'LULUS' if not FAILS else 'GAGAL'}: {len(FAILS)} gagal")
if FAILS:
    print("gagal:", FAILS)
sys.exit(1 if FAILS else 0)
