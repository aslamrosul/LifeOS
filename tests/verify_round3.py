# -*- coding: utf-8 -*-
"""Uji tiga laporan:
(1) brain tahu kegiatan sekarang: ACTIVITY_RE longgar + 'now' lintas proses
    + blok fokus di depan memori lama.
(2) menu sidebar bunny punya alas kartu solid -> teks terbaca.
(3) bubble kucing tak pernah menembus baris tombol melayang (stage di bawah).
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

import re
import sys
import time

sys.path.insert(0, str(ROOT))
import _state                 # jaring pengaman state ~/.lifeos
_state.guard()                # snapshot kini, pulih saat keluar
sys.path.insert(0, str(ROOT / "desk"))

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


# ---------------- (1) brain / fokus ----------------
from notify import brain  # noqa: E402
from modules import focus as F  # noqa: E402

for q in ("saya sekarang mengerjakan apa?",
          "skarang saya lgi buka chrome",
          "saya sedang buka apa?",
          "lagi ngapain",
          "tab chrome buka apa",
          "telegram lagi ngapain",
          "aku lagi kerja apa"):
    ck(f"ACTIVITY_RE kena: {q!r}", bool(brain.ACTIVITY_RE.search(q)))

st = F.stats()
cur = F.current()
# Data aktivitas hanya ada kalau perekam (daemon) pernah/jalan di mesin ini.
# Runner CI bersih tidak punyanya — lewati dengan pesan, jangan dianggap gagal.
if st.get("now"):
    ck("stats()['now'] terisi walau perekam di proses lain",
       True, str(st.get("now")))
    ck("now punya proc+title",
       bool(st["now"].get("proc")) and bool(st["now"].get("title")),
       str(st.get("now")))
else:
    print("SKIP  perekam aktivitas tidak jalan di mesin ini "
          "-> 2 cek fokus 'now' dilewati")

if cur:
    ck("focus.current() baca dari SQLite", True, str(cur))
else:
    print("SKIP  belum ada riwayat fokus -> cek focus.current() dilewati")

snip = brain._focus_snippet()
if not snip or "belum ada kegiatan" in snip or "NONAKTIF" in snip:
    print("SKIP  snippet fokus kosong (belum ada kegiatan terekam) "
          "-> 2 cek snippet dilewati")
else:
    # baris "lagi fokus sekarang" hanya ditulis kalau perekam (daemon)
    # sedang hidup — syaratnya sama dengan cek stats()['now'] di atas.
    if st.get("now"):
        ck("snippet punya 'lagi fokus sekarang'", "lagi fokus sekarang" in snip,
           snip.splitlines()[-1] if snip else "(kosong)")
    else:
        print("SKIP  perekam tak jalan -> baris 'lagi fokus sekarang' "
              "boleh kosong")
    # rincian per tugas hanya ada bila hari ini benar-benar ada segmen
    try:
        ada_tugas = bool(F.summary(F.day_start(0), group="task"))
    except Exception:
        ada_tugas = False
    if ada_tugas:
        ck("snippet punya rincian per tugas (judul jendela)",
           "per tugas" in snip, str(len(snip)))
    else:
        print("SKIP  belum ada segmen tugas hari ini -> cek 'per tugas' "
              "dilewati")

# blok fokus harus DI DEPAN memori harian (bukan di belakang)
src = open(str(ROOT / "notify" / "brain.py"), encoding="utf-8").read()
ck("blok fokus disusun di depan memori", "act = _focus_snippet()" in src and
   "memory = _memory_snippet()" in src and
   src.index("act = _focus_snippet()") < src.index("memory = _memory_snippet()"))
ck("SYSTEM arahkan jawab kegiatan dari blok AKTIVITAS",
   "bisa diawali blok [AKTIVITAS" in brain.SYSTEM)

# ---------------- (2)+(3) overlay ----------------
import assistant as A  # noqa: E402

app = A.Assistant()
try:
    if app.skin != "kucing":
        app.set_skin("kucing")
    pump(app)

    S = app._k_s
    btns = getattr(app, "_k_btns", {})
    ck("toolbar kucing punya 6 tombol", len(btns) == 6, list(btns))
    btn_bottom = max(int(float(b.place_info()["y"])) + int(b.cget("height"))
                     for b in btns.values())
    stg = app._k_stage.place_info()
    stage_y = int(float(stg["y"]))
    ck("panggung chat mulai DI BAWAH baris tombol", stage_y >= btn_bottom,
       f"stage_y={stage_y} btn_bottom={btn_bottom}")
    ck("tinggi panggung positif", int(float(stg["height"])) > 20, stg["height"])

    # chat panjang -> gulir ke bawah (posisi terburuk: bubble lama naik)
    app._k_pending = False
    app._msgs.clear()
    for i in range(30):
        app._msgs.append((f"pesan nomor {i} dibuat agak panjang supaya "
                          f"bubble-nya tinggi dan totalnya melebihi tinggi "
                          f"viewport panggung", i % 2 == 1))
    app._k_redraw()
    pump(app)
    nums = [float(x) for x in re.findall(r"-?\d+", str(app._k_stage.cget("scrollregion")))]
    ck("konten lebih tinggi dari viewport (bisa digulir)",
       len(nums) == 4 and nums[3] > app._k_stage.winfo_height(),
       f"content={nums[3] if nums else '?'} vh={app._k_stage.winfo_height()}")
    yv = app._k_stage.yview()
    ck("jangkar bawah tetap 1.0", abs(yv[1] - 1.0) < 0.005, yv)

    # semua bubble terlihat harus berada di bawah baris tombol (window coords)
    top_scr = app._k_stage.winfo_rooty()          # layar y panggung
    last_btn_y = max(int(float(b.place_info()["y"])) + int(b.cget("height")) +
                     app.winfo_rooty() for b in btns.values())
    ck("tak ada bubble di zona tombol (panggung di bawah tombol)",
       top_scr >= last_btn_y, f"stage_screen_y={top_scr} btn_bottom={last_btn_y}")
    try:
        from PIL import ImageGrab
        app.attributes("-topmost", True)
        app.lift()
        for _ in range(10):
            app.update()
            time.sleep(0.04)
        app.update()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        w, h = app.winfo_width(), app.winfo_height()
        ImageGrab.grab(bbox=(x, y, x + w, y + h)).resize((w * 2, h * 2)).save(
            str(OUT / "shot_kucing_after.png"))
        print("     screenshot kucing -> shot_kucing_after.png")
    except Exception as exc:
        print("     screenshot kucing gagal:", exc)

    # ---------- (2) menu sidebar bunny (latar warna polos) ----------
    app._theme_preset("bunny")
    app.set_skin("aplikasi")
    for _ in range(30):
        app.update()
        time.sleep(0.05)
    side = app._ap_side
    for _ in range(8):
        side.update_idletasks()
        app.update()
        time.sleep(0.05)
    ck("bunny tanpa wallpaper (latar polos)",
       not A.THEME.get("side_img"), A.THEME.get("side_img"))
    ck("design mode bunny mati", app._ap_design is False, app._ap_design)
    for key, nc in app._ap_nav.items():
        active = key == app._ap_page
        rects = [i for i in nc.find_all() if nc.type(i) in ("rectangle",
                                                            "polygon")]
        texts = [i for i in nc.find_all() if nc.type(i) == "text"]
        ck(f"nav {key} punya label", bool(texts))
        if active:
            ck(f"nav aktif {key} punya alas highlight", bool(rects),
               f"items={nc.find_all()}")

    if CI:
        print("     skip uji piksel sidebar (CI: runner tanpa layar nyata)")
    else:
        # angkat jendela dulu supaya bbox screen-capture bukan jendela lain
        app.attributes("-topmost", True)
        app.lift()
        app.focus_force()
        for _ in range(12):
            app.update()
            time.sleep(0.04)
        from PIL import ImageGrab
        app.update()
        sx, sy = side.winfo_rootx(), side.winfo_rooty()
        sw, sh = side.winfo_width(), side.winfo_height()
        img = ImageGrab.grab(
            bbox=(sx, sy, sx + sw, sy + sh)).resize((sw * 2, sh * 2))
        img.save(str(OUT / "side_bunny_after.png"))
        # ukur LATAR di bawah label (bukan hurufnya): strip y = nh-8 masih
        # di dalam pil, jauh dari teks. Dulu strip ini penuh artwork -> ramai.
        px = img.load()
        worst = 0.0
        for k, nc in app._ap_nav.items():
            nx, ny = nc.winfo_rootx() - sx, nc.winfo_rooty() - sy
            nw, nh = nc.winfo_width(), nc.winfo_height()
            row = (ny + nh - 8) * 2
            xs = range((nx + 20) * 2, min((nx + nw - 20) * 2, img.size[0]), 3)
            vals = [px[x, row] for x in xs if row < img.size[1]]
            if not vals:
                continue
            lum = [0.299 * r + 0.587 * g + 0.114 * b for r, g, b in vals]
            spread = max(lum) - min(lum)
            worst = max(worst, spread)
            print(f"     nav {k:9s} bg strip spread={spread:6.1f}")
        ck("latar menu nav rata/terbaca (tanpa artwork tembus)", worst <= 40,
           f"worst_spread={worst}")
finally:
    try:
        app._theme_preset("ironcat")
        app.set_skin("kucing")
    except Exception:
        pass
    for _ in range(6):
        app.update()
        time.sleep(0.03)
    try:
        app.destroy()
    except Exception:
        pass

print(f"\n{'LULUS' if not FAILS else 'GAGAL'}: {len(FAILS)} gagal")
if FAILS:
    print("gagal:", FAILS)
sys.exit(1 if FAILS else 0)
