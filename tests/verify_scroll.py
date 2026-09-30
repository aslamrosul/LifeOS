# -*- coding: utf-8 -*-
"""Uji fitur baru: (1) chat kucing di atas kepala bisa di-scroll,
(2) layar pilih karakter digambar penuh oleh kode (panel, kartu, podium,
    piringan, panah, Choose), foto hanya cat.png/bunny.png, percikan,
    tombol 🎭 di toolbar. Skin & tema dikembalikan di blok finally."""

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
OUT = _Path(__file__).resolve().parent / "_out"
OUT.mkdir(parents=True, exist_ok=True)
CI = bool(_os.environ.get("CI"))
_sys.path.insert(0, str(ROOT / "desk"))
_sys.path.insert(0, str(ROOT))

import re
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


def pump(app, n=6, dt=0.03):
    for _ in range(n):
        app.update()
        time.sleep(dt)


orig_skin = A.load_skin()
orig_theme = dict(A.THEME)
app = A.Assistant()
try:
    if app.skin != "kucing":
        app.set_skin("kucing")
    pump(app)

    st = app._k_stage
    # ---------- (1) scroll chat kucing ----------
    bound = st.bind("<MouseWheel>")
    ck("roda mouse terikat ke panggung chat", bool(bound), bound)
    ysi = int(float(st.cget("yscrollincrement")))
    ck("yscrollincrement >= 8 px", ysi >= 8, ysi)

    app._k_pending = False
    app._msgs.clear()
    for i in range(30):
        app._msgs.append(
            (f"pesan nomor {i} dibuat agak panjang supaya bubble-nya tinggi "
             f"dan total konten melebihi tinggi viewport panggung",
             i % 2 == 1))
    app._k_redraw()
    pump(app)

    n_bub = len(st.find_withtag("b"))
    ck("bubble digambar penuh (>6 pesan)", n_bub >= 30, n_bub)

    nums = [float(x) for x in re.findall(r"-?\d+", str(st.cget("scrollregion")))]
    vh = st.winfo_height()
    ck("scrollregion ter-set 4 angka", len(nums) == 4, nums)
    ck("konten lebih tinggi dari viewport (bisa digulir)",
       len(nums) == 4 and nums[3] > vh, f"content={nums[3] if nums else '?'} vh={vh}")

    yv = st.yview()
    ck("jangkar bawah: view akhir == 1.0 (terbaru di dekat kepala)",
       abs(yv[1] - 1.0) < 0.005, yv)

    class _E:
        delta = 120
    app._k_wheel(_E())
    pump(app, 3)
    yv2 = st.yview()
    ck("wheel ke atas menggeser ke pesan lama (posisi berubah)",
       yv2[1] < yv[1] - 1e-6 or yv2[0] < yv[0], f"{yv} -> {yv2}")

    class _E2:
        delta = -120
    app._k_wheel(_E2())
    pump(app, 3)
    yv3 = st.yview()
    ck("wheel ke bawah kembali ke bawah (posisi berubah lagi)",
       abs(yv3[1] - yv2[1]) > 1e-6, f"{yv2} -> {yv3}")

    # ---------- (2) toolbar kucing ----------
    ck("tombol 🎭 (pilih karakter) ada di toolbar kucing",
       "🎭" in getattr(app, "_k_btns", {}), list(getattr(app, "_k_btns", {})))

    # ---------- (3) layar pilih karakter: digambar penuh oleh kode ----------
    app._cs_open()
    # foto karakter terpasang langsung; tunggu saja bila timer Tk telat
    deadline = time.time() + 3.0
    while time.time() < deadline and app._cs_img is None:
        app.update()
        time.sleep(0.02)
    pump(app, 8, 0.04)               # settle: foto + glow
    cv = app._cs_cv
    ck("layar pilih karakter terbuka", cv is not None)
    ids = list(cv.find_withtag("all"))
    rects = [i for i in ids if cv.type(i) == "rectangle"]
    imgs = [i for i in ids if cv.type(i) == "image"]
    ovals = [i for i in ids if cv.type(i) == "oval"]
    arcs = [i for i in ids if cv.type(i) == "arc"]
    polys = [i for i in ids if cv.type(i) == "polygon"]
    ck("adegan: panel + kartu digambar (rect >=6)", len(rects) >= 6,
       len(rects))
    ck("adegan: bintang statis (oval >=20)", len(ovals) >= 20, len(ovals))
    ck("adegan: bingkai emas sudut membulat (arc >=4)", len(arcs) >= 4,
       len(arcs))
    ck("adegan: shape membulat dari kode (polygon >=8)", len(polys) >= 8,
       len(polys))
    ck("hanya foto karakter tampil (2 gambar: cat.png & bunny.png)",
       len(imgs) == 2, len(imgs))
    ck("foto tag 'photo' tersedia",
       len(list(cv.find_withtag("photo"))) == 2)
    ck("seni DI ATAS latar adegan (rect duluan)",
       bool(imgs) and bool(rects) and imgs[0] > rects[0],
       f"img={imgs[0] if imgs else '?'} rect={rects[0] if rects else '?'}")
    ck("ref foto karakter aktif tersimpan (_cs_img)", app._cs_img is not None)
    ck("tak ada artwork choose-character / zoom lama",
       not hasattr(app, "_cs_zoom_i") and not hasattr(app, "_cs_base"))

    # ganti karakter -> percikan + repaint kartu & glow
    app._cs_step(1)
    ck("percikan ✦ meledak (8 partikel) saat ganti karakter",
       len(list(cv.find_withtag("spark"))) == 8,
       len(list(cv.find_withtag("spark"))))
    deadline = time.time() + 3.0
    while time.time() < deadline and list(cv.find_withtag("spark")):
        app.update()
        time.sleep(0.02)
    pump(app, 14, 0.05)              # percikan beres (~270ms) + glow final
    ck("percikan bersih sendiri setelah ~270ms",
       len(list(cv.find_withtag("spark"))) == 0,
       len(list(cv.find_withtag("spark"))))
    ck("glow kartu terpasang lagi setelah repaint",
       len(list(cv.find_withtag("glow"))) >= 3,
       len(list(cv.find_withtag("glow"))))
    ck("_cs_sel berganti (prev/next wrap)", app._cs_sel in app.CS_CHARS,
       app._cs_sel)

    app._cs_close()
    pump(app, 4)
    ck("layar pilih karakter tertutup", app._cs_win is None)
finally:
    try:                                 # kembalikan skin & tema pengguna
        A.THEME.clear()
        A.THEME.update(orig_theme)
        A.save_theme()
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

print(f"\n{'LULUS' if not FAILS else 'GAGAL'}: {len(FAILS)} gagal")
if FAILS:
    print("gagal:", FAILS)
sys.exit(1 if FAILS else 0)
