# -*- coding: utf-8 -*-
"""verify_charselect.py — uji layar pilih karakter gaya game (assistant.py).

Membuka aplikasi skin, layar select, hit-test, pick/step, denyut glow,
pilih karakter -> tema berubah, dan membersihkan state saat rebuild.
Tema/skin dikembalikan seperti semula di blok finally.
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
sys.path.insert(0, str(ROOT))

import tkinter as tk

import assistant as A

PASS = FAIL = 0
SHOT = str(OUT / "shot_charselect.png")


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}   {extra}")


orig_skin = A.load_skin()
orig_theme = dict(A.THEME)
app = None

try:
    app = A.Assistant()
    pump_end = time.time() + 0.4
    while time.time() < pump_end:
        app.update()
        time.sleep(0.02)

    app.set_skin("aplikasi")
    app._ap_goto("settings")
    pump_end = time.time() + 0.3
    while time.time() < pump_end:
        app.update()
        time.sleep(0.02)

    # --- 1. tombol di Settings ------------------------------------------------
    def find_btns(widget, text):
        out = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    if isinstance(c, tk.Button) and c.cget("text") == text:
                        out.append(c)
                except Exception:
                    pass
                walk(c)

        walk(widget)
        return out

    check("tombol 'Pilih Karakter' di Settings",
          len(find_btns(app, "\U0001f3ae Pilih Karakter")) == 1)

    # --- 2. buka layar --------------------------------------------------------
    app._cs_open()
    # UI digambar penuh oleh kode, jadi foto langsung terpasang — tunggu
    # saja bila timer Tk telat (jangan andalkan pompa tetap)
    deadline = time.time() + 3.0
    while time.time() < deadline and app._cs_img is None:
        app.update()
        time.sleep(0.02)
    pump_end = time.time() + 0.25     # settle: glow final
    while time.time() < pump_end:
        app.update()
        time.sleep(0.02)
    win = app._cs_win
    check("layar select terbuka", win is not None and win.winfo_exists())
    check("ukuran 640 x 786 (CS_W x CS_H)",
          (app._cs_w, app._cs_h) == (A.Assistant.CS_W, A.Assistant.CS_H)
          == (640, 786), (app._cs_w, app._cs_h))
    check("artwork choose-character.png tak dipakai",
          not hasattr(A.Assistant, "CS_IMG"))
    check("sumber gambar hanya cat.png & bunny.png",
          all(p.name in ("cat.png", "bunny.png")
              for p in A.Assistant.CS_ART.values())
          and all(p.exists() for p in A.Assistant.CS_ART.values()),
          list(map(str, A.Assistant.CS_ART.values())))
    cv = app._cs_cv
    check("dua karakter digambar (item gambar 'photo')",
          len(cv.find_withtag("photo")) == 2, cv.find_withtag("photo"))
    check("foto karakter termuat (PhotoImage)", app._cs_img is not None)
    check("canvas punya banyak item hasil kode",
          len(cv.find_all()) >= 20, len(cv.find_all()))
    check("pita judul digambar (teks Select Your Character)",
          any(cv.type(i) == "text" and
              cv.itemcget(i, "text") == "Select Your Character"
              for i in cv.find_all()))
    check("tombol Choose digambar (teks)",
          any(cv.type(i) == "text" and cv.itemcget(i, "text") == "Choose"
              for i in cv.find_all()))
    glow = cv.find_withtag("glow")
    check("glow pilihan digambar (>=3 item)", len(glow) >= 3, len(glow))
    check("buka ulang idempoten (lift, bukan duplikat)",
          (app._cs_open() or True) and app._cs_win is win)

    # --- 3. hit-test ----------------------------------------------------------
    W, H = app._cs_w, app._cs_h

    def hit(fx, fy):
        return app._cs_hit(int(fx * W), int(fy * H))

    check("hit choose", hit(0.5, 0.86) == "choose", hit(0.5, 0.86))
    check("hit close", hit(0.90, 0.06) == "close", hit(0.90, 0.06))
    check("hit prev", hit(0.05, 0.36) == "prev", hit(0.05, 0.36))
    check("hit next", hit(0.95, 0.36) == "next", hit(0.95, 0.36))
    check("hit ironcat", hit(0.15, 0.69) == "ironcat", hit(0.15, 0.69))
    check("hit bunny", hit(0.6, 0.5) == "bunny", hit(0.6, 0.5))
    check("hit piringan Iron Cat", hit(0.19, 0.77) == "ironcat",
          hit(0.19, 0.77))
    check("hit piringan Bunny", hit(0.60, 0.76) == "bunny", hit(0.60, 0.76))
    check("hit area kosong -> None", hit(0.5, 0.10) is None, hit(0.5, 0.10))
    for nm, (bx0, by0, bx1, by1) in app.CS_BOX.items():   # layout kode px
        check(f"hit pusat kotak {nm}",
              app._cs_hit((bx0 + bx1) // 2, (by0 + by1) // 2) == nm, nm)

    # --- 4. pick & step -------------------------------------------------------
    check("pilihan awal valid", app._cs_sel in ("ironcat", "bunny"), app._cs_sel)
    app._cs_pick("bunny")
    check("pick bunny", app._cs_sel == "bunny", app._cs_sel)
    check("glow digambar ulang", len(cv.find_withtag("glow")) >= 3)
    app._cs_step(1)
    check("step maju wrap -> ironcat", app._cs_sel == "ironcat", app._cs_sel)
    app._cs_step(-1)
    check("step mundur wrap -> bunny", app._cs_sel == "bunny", app._cs_sel)
    app._cs_pick("hantu")            # tidak valid -> diabaikan
    check("pick nama tak dikenal diabaikan", app._cs_sel == "bunny")

    # --- 5. denyut glow -------------------------------------------------------
    # deterministik: panggil _cs_tick langsung. Sampling wall-clock fluktuatif
    # (timer Tk bisa telat >1 s saat mesin sibuk), jadi jangan dipakai di sini.
    v0 = app._cs_pulse
    app._cs_tick()
    v1 = app._cs_pulse
    app._cs_tick()
    v2 = app._cs_pulse
    check("pulse berdenyut (2 nilai beda)", v1 != v0 and v2 == v0,
          (v0, v1, v2))
    check("timer pulse dijadwalkan ulang", app._cs_job is not None)

    # --- 6. keyboard binding --------------------------------------------------
    check("binding Esc terpasang", bool(win.bind("<Escape>")))
    check("binding Enter terpasang", bool(win.bind("<Return>")))
    check("binding Left/Right", bool(win.bind("<Left>")) and
          bool(win.bind("<Right>")))

    # --- 7. screenshot --------------------------------------------------------
    if CI:
        print("  skip  screenshot (CI: runner tanpa layar nyata)")
    else:
        try:
            from PIL import ImageGrab
            x, y = win.winfo_rootx(), win.winfo_rooty()
            img = ImageGrab.grab(bbox=(x, y, x + app._cs_w, y + app._cs_h))
            img.save(SHOT)
            check("screenshot tersimpan", True, SHOT)
        except Exception as exc:
            check("screenshot tersimpan", False, exc)

    # --- 8. pilih karakter -> tema berubah, layar tertutup --------------------
    app._cs_pick("bunny")
    app._cs_choose()
    pump_end = time.time() + 0.5
    while time.time() < pump_end:
        app.update()
        time.sleep(0.02)
    check("layar tertutup setelah pilih", app._cs_win is None, app._cs_win)
    check("tema menjadi preset bunny",
          A.THEME.get("preset") == "bunny", A.THEME.get("preset"))
    check("timer pulse berhenti", app._cs_job is None, app._cs_job)

    # --- 9. rebuild membersihkan state layar ---------------------------------
    app._cs_open()
    check("buka lagi setelah rebuild ok", app._cs_win is not None)
    stale = app._cs_win
    app._rebuild()
    pump_end = time.time() + 0.3
    while time.time() < pump_end:
        app.update()
        time.sleep(0.02)
    check("_rebuild reset state layar", app._cs_win is None, app._cs_win)
    try:
        alive = stale.winfo_exists()
    except Exception:
        alive = False
    check("_rebuild menghancurkan Toplevel select", not alive)

    # --- 10. setelah rebuild, tombol Settings tetap ada ----------------------
    app._ap_goto("settings")
    check("tombol tetap ada setelah rebuild",
          len(find_btns(app, "\U0001f3ae Pilih Karakter")) == 1)

except Exception as exc:                              # pragma: no cover
    check("alur utama tanpa exception", False, exc)
    import traceback
    traceback.print_exc()

finally:
    if app is not None:
        try:
            app._cs_close()
        except Exception:
            pass
        try:
            A.THEME.clear()
            A.THEME.update(orig_theme)
            A.save_theme()
            A.apply_theme()
        except Exception:
            pass
        try:
            if app.skin != orig_skin:
                app.set_skin(orig_skin)
        except Exception:
            pass
        try:
            app.destroy()
        except Exception:
            pass

print(f"\n  {PASS} pass, {FAIL} fail\n")
sys.exit(1 if FAIL else 0)
