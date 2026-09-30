# -*- coding: utf-8 -*-
"""verify_cs_scale.py — layar pilih karakter ikut ukuran overlay (kscale).

Membuktikan 3 preset 100% / 66% / 33%: ukuran jendela, hit-test tetap benar,
layar ikut saat ukuran overlay berubah di tengah jalan, dan clamp biar muat
layar. kscale.txt dikembalikan seperti semula di blok finally.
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
import _state                 # jaring pengaman state ~/.lifeos
_state.guard()                # snapshot kini, pulih saat keluar

import assistant as A

PASS = FAIL = 0
SHOT66 = str(OUT / "cs_66.png")
SHOT33 = str(OUT / "cs_33.png")


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}   {extra}")


orig_k = A.load_kscale()
orig_skin = A.load_skin()
app = None
saved_save = A.save_kscale          # supaya uji tak menulis kscale.txt


def no_save(_v):
    pass


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        app.update()
        time.sleep(0.02)


def faktor(base):
    """Faktor yang benar: ikut kscale, lalu di-clamp biar muat layar.

    Menyalin rumus _cs_open supaya uji tetap berlaku di layar berapa pun
    (mis. runner CI 1024x768 — di sana 100% memang di-clamp jadi 0.901).
    """
    sw, sh = (A.ctypes.windll.user32.GetSystemMetrics(0),
              A.ctypes.windll.user32.GetSystemMetrics(1))
    s = round(min(2.2, max(A.K_MIN_SCALE, base)), 3)
    if sh > 60:
        s = min(s, round((sh - 60) / A.Assistant.CS_H, 3))
    if sw > 60:
        s = min(s, round((sw - 60) / A.Assistant.CS_W, 3))
    return max(A.K_MIN_SCALE, s)


def ukuran(s):
    """Ukuran jendela yang benar untuk faktor s (sama seperti _cs_open)."""
    return (max(160, round(A.Assistant.CS_W * s)),
            max(220, round(A.Assistant.CS_H * s)))


def pusat(box, s):
    """Titik tengah kotak desain -> koordinat piksel pada faktor s."""
    return (round((box[0] + box[2]) / 2 * s),
            round((box[1] + box[3]) / 2 * s))


try:
    A.save_kscale = no_save
    app = A.Assistant()
    app.set_skin("aplikasi")
    pump(0.3)
    app._k_scale = 1.0

    # --- 1. 100%: ikut desain; hanya di-clamp kalau layar tak muat ----------
    s1 = faktor(1.0)
    app._cs_open()
    pump(0.25)
    check("100% -> ukuran desain x faktor (clamp layar)",
          (app._cs_w, app._cs_h) == ukuran(s1),
          ((app._cs_w, app._cs_h), ukuran(s1), f"s={s1}"))
    check("100% -> _cs_s = faktor yang benar",
          abs(app._cs_s - s1) < 0.001, (app._cs_s, s1))
    bx = app.CS_BOX["choose"]
    p = pusat(bx, s1)
    check("100% hit choose (koordinat piksel)",
          app._cs_hit(*p) == "choose", (p, app._cs_hit(*p)))

    # --- 2. 66%: ukuran ikut, hit-test ikut --------------------------------
    s2 = faktor(0.66)
    app._k_scale = 0.66
    app._cs_resize()
    pump(0.25)
    check("66% -> ukuran desain x faktor", (app._cs_w, app._cs_h) == ukuran(s2),
          ((app._cs_w, app._cs_h), ukuran(s2), f"s={s2}"))
    check("66% -> _cs_s = faktor yang benar",
          abs(app._cs_s - s2) < 0.001, (app._cs_s, s2))
    ok_hit = True
    for nm in app.CS_ORDER:
        p = pusat(app.CS_BOX[nm], s2)
        if app._cs_hit(*p) != nm:
            ok_hit = False
            check(f"66% hit {nm}", False, (p, app._cs_hit(*p)))
    check("66% semua kotak klik kena (skala penuh)", ok_hit)
    check("66% foto di-cache sesuai ukuran baru",
          any(sz == round(232 * s2) for (_n, sz) in app._cs_photos),
          sorted(app._cs_photos))
    check("66% jumlah item canvas > 60",
          len(app._cs_cv.find_all()) > 60, len(app._cs_cv.find_all()))

    # --- 3. screenshot 66% berisi (bukan kanvas kosong) ---------------------
    if CI:
        print("  skip  screenshot 66% (CI: runner tanpa layar nyata)")
    else:
        try:
            from PIL import ImageGrab
            x, y = app._cs_win.winfo_rootx(), app._cs_win.winfo_rooty()
            img = ImageGrab.grab(bbox=(x, y, x + app._cs_w, y + app._cs_h))
            img.save(SHOT66)
            cols = img.convert("RGB").getcolors(maxcolors=1 << 20) or []
            check("screenshot 66% tersimpan & multi-warna",
                  len(cols) > 200, (len(cols), img.size))
            check("screenshot 66% sesuai ukuran jendela",
                  img.size == (app._cs_w, app._cs_h), img.size)
        except Exception as exc:
            check("screenshot 66% tersimpan & multi-warna", False, exc)

    # --- 4. 33% -------------------------------------------------------------
    s3 = faktor(0.33)
    app._k_scale = 0.33
    app._cs_resize()
    pump(0.25)
    check("33% -> ukuran desain x faktor", (app._cs_w, app._cs_h) == ukuran(s3),
          ((app._cs_w, app._cs_h), ukuran(s3), f"s={s3}"))
    p = pusat(app.CS_BOX["close"], s3)
    hit = app._cs_hit(*p)
    check("33% hit tombol tutup", hit == "close", (p, hit))
    if CI:
        print("  skip  screenshot 33% (CI: runner tanpa layar nyata)")
    else:
        try:
            from PIL import ImageGrab
            x, y = app._cs_win.winfo_rootx(), app._cs_win.winfo_rooty()
            img = ImageGrab.grab(bbox=(x, y, x + app._cs_w, y + app._cs_h))
            img.save(SHOT33)
            cols = img.convert("RGB").getcolors(maxcolors=1 << 20) or []
            check("screenshot 33% tersimpan & multi-warna",
                  len(cols) > 100, (len(cols), img.size))
        except Exception as exc:
            check("screenshot 33% tersimpan & multi-warna", False, exc)

    # --- 5. kecil = pilih kecil, tombol tetap di tempatnya ------------------
    app._cs_sel = "bunny"
    app._cs_draw()
    pump(0.15)
    check("33% pilihan bertahan setelah resize", app._cs_sel == "bunny",
          app._cs_sel)
    st = set(app._cs_cv.find_withtag("glow"))
    check("33% glow ikut skala (ada item)", len(st) >= 5, len(st))

    # --- 6. besar (200%) di-clamp agar muat layar ---------------------------
    s6 = faktor(2.2)
    app._k_scale = 2.2
    app._cs_resize()
    pump(0.25)
    sh = A.ctypes.windll.user32.GetSystemMetrics(1)
    sw = A.ctypes.windll.user32.GetSystemMetrics(0)
    check("200% di-clamp tinggi muat layar", app._cs_h <= sh - 60,
          (app._cs_h, sh))
    check("200% di-clamp lebar muat layar", app._cs_w <= sw - 60,
          (app._cs_w, sw))
    check("200% -> faktor maksimal yang muat layar",
          (app._cs_w, app._cs_h) == ukuran(s6),
          ((app._cs_w, app._cs_h), ukuran(s6), f"s={s6}"))
    check("200% tak lebih kecil dari 100%", app._cs_h >= ukuran(s1)[1],
          (app._cs_h, ukuran(s1)[1]))

    # --- 7. jalan lewat menu 📐 (_k_set_scale) -------------------------------
    app._k_set_scale(0.66)
    pump(0.25)
    check("menu 📐 -> layar select ikut 66%",
          (app._cs_w, app._cs_h) == ukuran(s2),
          ((app._cs_w, app._cs_h), ukuran(s2), f"s={s2}"))
    check("kscale.txt TIDAK tertulis saat uji",
          abs(A.load_kscale() - orig_k) < 0.001, A.load_kscale())

    # --- 8. tutup bersih ----------------------------------------------------
    app._cs_close()
    check("tutup bersih: state hilang", app._cs_win is None and
          app._cs_sparks == [], (app._cs_win, app._cs_sparks))

except Exception as exc:                              # pragma: no cover
    import traceback
    traceback.print_exc()
    FAIL += 1
    print(f"  FAIL exception: {exc!r}")
finally:
    A.save_kscale = saved_save
    try:
        if app is not None:
            app._cs_close()
            app._k_scale = orig_k
            A.save_kscale(orig_k)
            app.set_skin(orig_skin)
            app.destroy()
    except Exception:
        pass

print(f"\n  {PASS} pass, {FAIL} fail")
sys.exit(1 if FAIL else 0)
