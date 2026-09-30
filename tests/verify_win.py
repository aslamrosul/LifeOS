# -*- coding: utf-8 -*-
"""Uji perilaku tombol jendela (desain baru):

(1) dari jendela expand (⛶): − (minimize) dan ✕ (tutup) KEMBALI ke overlay
    kucing — jendela tidak pernah lenyap.
(2) dari kucing: − dan ✕ hanya menyembunyikan (proses hidup).
(3) panggil lagi: hotkey global Ctrl+Alt+K (edge-triggered) + ikon tray
    (pystray) dengan menu Buka / Overlay kucing / Keluar.
(4) keluar TOTAL hanya lewat menu tray.
"""

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
OUT = _Path(__file__).resolve().parent / "_out"
OUT.mkdir(parents=True, exist_ok=True)
CI = bool(_os.environ.get("CI"))
_sys.path.insert(0, str(ROOT / "desk"))
_sys.path.insert(0, str(ROOT))

import sys
import time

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


def pump(app, n=8, dt=0.03):
    for _ in range(n):
        app.update()
        time.sleep(dt)


def wait_until(app, fn, timeout=4.0):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        time.sleep(0.03)
        if fn():
            return True
    return False


def drain(q):
    try:
        while True:
            q.get_nowait()
    except Exception:
        pass


src = open(A.__file__, encoding="utf-8").read()
ck("WM_DELETE_WINDOW diarahkan ke _on_close",
   'protocol("WM_DELETE_WINDOW", self._on_close)' in src)
ck("handler <Unmap> terpasang (tombol − expand)",
   'self.bind("<Unmap>", self._on_unmap)' in src)

app = A.Assistant()
try:
    if app.skin != "kucing":
        app.set_skin("kucing")
    pump(app)

    # ---------- (1) ✕ dari kucing = sembunyi, bukan mati ----------
    app._on_close()
    pump(app, 12)
    ck("✕ dari kucing -> jendela disembunyikan",
       not app.winfo_ismapped(), f"mapped={app.winfo_ismapped()}")
    ck("proses tetap hidup setelah ✕ (bisa dipanggil lagi)",
       not app._dead, app._dead)

    # ---------- (2) hotkey/tray memanggilnya lagi ----------
    app.show_lifeos()
    pump(app, 12)
    ck("show_lifeos() memunculkan jendela kembali",
       app.winfo_ismapped(), app.winfo_ismapped())
    ck("kucing tetap topmost setelah dipanggil",
       bool(app.attributes("-topmost")), app.attributes("-topmost"))

    # ---------- (3) edge-triggered Ctrl+Alt+K ----------
    before = app._act_q.qsize()
    app._hk_scan(True)
    app._hk_scan(True)
    app._hk_scan(True)          # tahan tombol -> hanya 1 aksi
    ck("hotkey edge: 1 tean = 1 aksi (tahan tombol tidak nembak)",
       app._act_q.qsize() - before == 1, app._act_q.qsize() - before)
    app._hk_scan(False)
    app._hk_scan(True)
    ck("hotkey: dilepas lalu ditekan lagi -> aksi baru",
       app._act_q.qsize() - before == 2, app._act_q.qsize() - before)
    drain(app._act_q)

    # ---------- (4) aksi antrean diproses di main thread ----------
    app.withdraw()
    pump(app, 6)
    app._act_q.put("show")
    pump(app, 20, 0.05)
    ck("aksi 'show' dari antrean -> jendela tampil lagi",
       app.winfo_ismapped(), app.winfo_ismapped())

    # ---------- (4b) aksi 'toggle' dari hotkey Ctrl+Alt+K ----------
    app._act_q.put("toggle")
    pump(app, 20, 0.05)
    ck("toggle saat jendela tampil -> disembunyikan",
       not app.winfo_ismapped(), app.winfo_ismapped())
    app._act_q.put("toggle")
    pump(app, 20, 0.05)
    ck("toggle saat jendela sembunyi -> tampil lagi",
       app.winfo_ismapped(), app.winfo_ismapped())

    # ---------- (5) ikon tray (pystray) ----------
    app._tray_start()
    pump(app, 10, 0.05)
    ck("ikon tray dibuat (pystray)", app._tray is not None, app._tray)
    if app._tray is not None:
        try:
            labels = [str(i.text) for i in app._tray.menu]
        except Exception as exc:
            labels = [f"(err {exc})"]
        ck("menu tray berisi Buka / Overlay kucing / Keluar",
           any("Buka" in s for s in labels) and
           any("kucing" in s for s in labels) and
           any("Keluar" in s for s in labels), labels)

    # ---------- (6) dari expand: ✕ -> kucing ----------
    app.set_skin("aplikasi")
    pump(app, 15, 0.05)
    ck("buka jendela expand", app.skin == "aplikasi", app.skin)
    app._on_close()
    pump(app, 15, 0.05)
    ck("✕ dari expand -> kembali ke overlay kucing",
       app.skin == "kucing" and app.winfo_ismapped(),
       f"skin={app.skin} mapped={app.winfo_ismapped()}")

    # ---------- (7) dari expand: − (minimize) -> kucing ----------
    app.set_skin("aplikasi")
    pump(app, 15, 0.05)
    ck("buka jendela expand (2)", app.skin == "aplikasi", app.skin)
    app.iconify()
    ok = wait_until(app, lambda: app.skin == "kucing", timeout=4.0)
    pump(app, 10, 0.05)
    ck("− (minimize) dari expand -> kembali ke overlay kucing",
       ok and app.skin == "kucing",
       f"skin={app.skin} ok={ok} mapped={app.winfo_ismapped()}")

    # ---------- (8) tombol ✕ kucing -> withdraw, bukan destroy ----------
    spy = {"destroy": 0, "withdraw": 0}
    app.destroy = lambda *a, **k: spy.__setitem__(
        "destroy", spy["destroy"] + 1)
    app.withdraw_btn = lambda: spy.__setitem__(
        "withdraw", spy["withdraw"] + 1)
    app._rebuild()
    pump(app, 8)
    b = app._k_btns["✕"]
    bs = int(24 * app._k_s)
    b.event_generate("<Button-1>", x=bs // 2, y=bs // 2)
    pump(app, 10)
    ck("klik ✕ kucing -> sembunyikan (withdraw), bukan destroy",
       spy["withdraw"] == 1 and spy["destroy"] == 0, str(spy))
    del app.destroy
    del app.withdraw_btn
    drain(app._act_q)
    app.show_lifeos()
    pump(app, 8)

    # ---------- (9) keluar TOTAL dari menu tray ----------
    app._act_q.put("quit")
    pump(app, 20, 0.05)
    ck("aksi 'quit' -> proses benar-benar keluar", bool(app._dead), app._dead)
    ck("ikon tray dihentikan saat keluar", app._tray is None, app._tray)
    app = None
finally:
    if app is not None:
        try:
            app._stop_tray()
        except Exception:
            pass
        for _ in range(6):
            try:
                app.update()
            except Exception:
                break
            time.sleep(0.03)
        try:
            if not app._dead:
                app.set_skin("kucing")
                app.destroy()
        except Exception:
            pass

print(f"\n{'LULUS' if not FAILS else 'GAGAL'}: {len(FAILS)} gagal")
if FAILS:
    print("gagal:", FAILS)
sys.exit(1 if FAILS else 0)
