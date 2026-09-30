

import os as _os
import sys as _sys
from pathlib import Path as _Path

ROOT = _Path(__file__).resolve().parents[1]
OUT = _Path(__file__).resolve().parent / "_out"
OUT.mkdir(parents=True, exist_ok=True)
CI = bool(_os.environ.get("CI"))
_sys.path.insert(0, str(ROOT / "desk"))
_sys.path.insert(0, str(ROOT))
# Verifikasi fitur tema: wallpaper sidebar, warna aksen, foto profil,
# idle GIF, preset, topmost. Jalankan: python -u -X utf8 verify_theme.py
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(ROOT))
import _state                 # jaring pengaman state ~/.lifeos
_state.guard()                # snapshot kini, pulih saat keluar
sys.path.insert(0, str(ROOT / "desk"))
sys.argv = ["assistant.py", "kucing"]

import tkinter as tk                      # noqa: E402
import assistant as A                     # noqa: E402
from tkinter import colorchooser, filedialog, messagebox  # noqa: E402

# menu Tk = modal loop di Windows -> stub untuk otomasi (produksi tetap asli)
A.Assistant._pop_menu = lambda self, m, x, y: None

PASS, FAIL = 0, 0
CHAT_DEFAULT = A.THEME["chat"]


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS  {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}  {extra}")


def pump(app, ms=350):
    """Biarkan timer after() berjalan (wallpaper repaint tertunda 60-150ms)."""
    end = time.time() + ms / 1000
    while time.time() < end:
        app.update()
        time.sleep(0.02)


# ---- setup: paksa tema default dulu --------------------------------------
A.THEME.clear()
A.THEME.update(A.DEFAULT_THEME)
A.apply_theme()

app = A.Assistant()
pump(app, 200)

# 1. file tema dibuat
check("theme.json dibuat", A.THEME_FILE.exists(), str(A.THEME_FILE))
data = json.loads(A.THEME_FILE.read_text(encoding="utf-8"))
check("theme.json default", data["accent"] == "#E8562A" and
      data["side_img"] == "", str(data)[:120])

# 2. overlay kucing topmost (jangan ketutup aplikasi lain)
check("kucing topmost", bool(app.attributes("-topmost")))

# 3. ganti skin ke aplikasi
app.set_skin("aplikasi")
pump(app, 250)
check("skin aplikasi", app.skin == "aplikasi")
check("tanpa wallpaper: label tanpa gambar",
      str(app._ap_wall_lbl.cget("image")) == "")
check("tanpa wallpaper: nav tanpa irisan",
      not app._ap_nav["chat"].find_withtag("wall"))

# 4. warna aksen via dialog (di-mock)
colorchooser.askcolor = lambda **kw: ((232, 71, 143), "#E8478F")
app._ap_goto("settings")
app._theme_pick_color("accent", "tes")
pump(app, 250)
check("aksen -> modul ACCENT", A.ACCENT == "#E8478F", A.ACCENT)
check("aksen -> AP_ORANGE", A.AP_ORANGE == "#E8478F", A.AP_ORANGE)
check("aksen -> AP_NAV_ACT dihasilkan", A.AP_NAV_ACT.startswith("#"))
check("kembali ke halaman settings setelah rebuild",
      app._ap_page == "settings", app._ap_page)
check("label info tema berisi aksen",
      "#E8478F" in str(app._ap_theme_lbl.cget("text")))
head_fills = [app._ap_head.itemcget(i, "fill")
              for i in app._ap_head.find_all()
              if app._ap_head.type(i) == "text"]
check("judul LifeOS pakai aksen baru", "#E8478F" in head_fills,
      str(head_fills))
data = json.loads(A.THEME_FILE.read_text(encoding="utf-8"))
check("aksen tersimpan di theme.json", data["accent"] == "#E8478F",
      str(data.get("accent")))

# 5. warna panel chat via dialog (di-mock)
colorchooser.askcolor = lambda **kw: ((17, 34, 51), "#112233")
app._theme_pick_color("chat", "tes")
pump(app, 250)
check("panel chat -> AP_CHAT", A.AP_CHAT == "#112233", A.AP_CHAT)
check("warna turunan ikut (AP_BOT/SEP)",
      A.AP_BOT != "#242433" and A.AP_SEP != "#232331",
      f"{A.AP_BOT} {A.AP_SEP}")

# 6. preset Bunny (LATAR WARNA POLOS seperti Iron Cat, tanpa wallpaper)
app._theme_preset("bunny")
pump(app, 450)
check("preset bunny", A.THEME["preset"] == "bunny")
check("bunny TANPA wallpaper (latar warna polos)", A.THEME["side_img"] == "",
      A.THEME["side_img"])
check("avatar bunny", A.THEME["avatar"].endswith("bunny.png"))
check("idle bunny", A.THEME["idle"].endswith("bunny_idle.gif"))
check("sapaan bunny", "Bunny" in A.THEME["greet"])
check("AP_CHAT bunny", A.AP_CHAT == "#131319", A.AP_CHAT)
check("settings tetap terbuka setelah preset",
      app._ap_page == "settings", app._ap_page)
check("label wallpaper kosong", str(app._ap_wall_lbl.cget("image")) in
      ("", "none"), str(app._ap_wall_lbl.cget("image")))
check("irisan wallpaper di menu nav hilang",
      not app._ap_nav["chat"].find_withtag("wall"))
check("cache avatar pakai jalur bunny",
      any(isinstance(k, tuple) and "bunny.png" in str(k)
          for k in app._ap_imgs), str(list(app._ap_imgs)))

# 6b. mode normal: judul + bubble sapaan + kartu motivasi digambar kode
check("design mode mati (latar polos)", app._ap_design is False)
check("judul sidebar digambar",
      any(app._ap_head.type(i) == "text" for i in app._ap_head.find_all()),
      str(app._ap_head.find_all()))
_greet = app._ap_wall_parts[2]          # bubble sapaan
_g_fills = {app._ap_wall_parts[2].itemcget(i, "fill")
            for i in _greet.find_all() if _greet.type(i) == "text"}
_g_rect = [i for i in _greet.find_all() if _greet.type(i) in ("polygon",
                                                              "rectangle")]
check("bubble sapaan digambar (bukan baked di wallpaper)", bool(_g_rect),
      str([(i, _greet.type(i)) for i in _greet.find_all()]))
check("bubble sapaan pakai warna bunny", bool(_g_rect) and
      _greet.itemcget(_g_rect[0], "outline").upper() == "#F9CFE0",
      _greet.itemcget(_g_rect[0], "outline") if _g_rect else "(tak ada)")
check("teks sapaan pakai warna bunny", "#8A2A57" in
      {f.upper() for f in _g_fills}, str(_g_fills))
_catc = app._ap_wall_parts[3]           # foto karakter
check("foto karakter digambar",
      any(_catc.type(i) == "image" for i in _catc.find_all()),
      str([(i, _catc.type(i)) for i in _catc.find_all()]))
_card = app._ap_wall_parts[0]           # kartu motivasi
_c_fills = {_card.itemcget(i, "fill") for i in _card.find_all()
            if _card.type(i) in ("rectangle", "polygon")}
check("kartu motivasi pakai warna bunny",
      "#FFF0F7" in {f.upper() for f in _c_fills}, str(_c_fills))
check("kartu motivasi tetap digambar",
      any(_card.type(i) in ("rectangle", "polygon", "text")
          for i in _card.find_all()))

# 6c. wallpaper desain tetap didukung kalau dipilih manual
app._theme_set("side_img", str(
    Path(str(ROOT / "desk" / "assets")) /
    "backrgound-expand-bunny.png"))
pump(app, 500)
check("wallpaper desain dipilih manual -> mode desain aktif",
      app._ap_design is True, app._ap_design)
check("label wallpaper punya gambar",
      str(app._ap_wall_lbl.cget("image")) not in ("", "none"))
check("irisan wallpaper di menu nav",
      bool(app._ap_nav["chat"].find_withtag("wall")))
check("irisan wallpaper di judul sidebar",
      bool(app._ap_head.find_withtag("wall")))
check("irisan wallpaper di kartu motivasi",
      bool(app._ap_wall_parts[0].find_withtag("wall")))
check("judul sidebar tak digambar (desain)",
      not [i for i in app._ap_head.find_all()
           if app._ap_head.type(i) == "text"],
      str(app._ap_head.find_all()))
_greet = app._ap_wall_parts[2]          # bubble sapaan
check("bubble sapaan disembunyikan (desain)",
      not [i for i in _greet.find_all() if _greet.type(i) != "image"],
      str([(i, _greet.type(i)) for i in _greet.find_all()]))
_catc = app._ap_wall_parts[3]           # foto karakter
check("foto karakter disembunyikan (desain)",
      not [i for i in _catc.find_all() if _catc.type(i) != "image"],
      str([(i, _catc.type(i)) for i in _catc.find_all()]))
check("nav tetap digambar di atas wallpaper",
      any(app._ap_nav["chat"].type(i) == "text"
          for i in app._ap_nav["chat"].find_all()))
check("kartu motivasi tetap digambar di desain",
      any(app._ap_wall_parts[0].type(i) in ("rectangle", "polygon", "text")
          for i in app._ap_wall_parts[0].find_all()))
# kembali polos untuk tes berikutnya
app._theme_set("side_img", "")
pump(app, 350)

# 6d. kustomisasi warna & teks bubble sapaan / kartu motivasi
from tkinter import colorchooser as _cc, simpledialog as _sd   # noqa: E402
_cc.askcolor = lambda **kw: ((1, 2, 3), "#010203")
app._theme_pick_color("greet_bg", "tes")
pump(app, 300)
_greet = app._ap_wall_parts[2]          # canvas dibuat ulang -> raih lagi
_g_rect = [i for i in _greet.find_all() if _greet.type(i) in ("polygon",
                                                              "rectangle")]
check("warna bubble bisa diganti", A.THEME["greet_bg"] == "#010203",
      A.THEME.get("greet_bg"))
check("bubble sapaan repaint pakai warna baru",
      bool(_g_rect) and _greet.itemcget(_g_rect[0], "fill").upper()
      == "#010203",
      _greet.itemcget(_g_rect[0], "fill") if _g_rect else "(tak ada)")
_cc.askcolor = lambda **kw: ((4, 5, 6), "#040506")
app._theme_pick_color("mot_bg", "tes")
pump(app, 300)
_card = app._ap_wall_parts[0]
check("warna kartu motivasi bisa diganti",
      "#040506" in {f.upper() for f in
                     {_card.itemcget(i, "fill") for i in _card.find_all()
                      if _card.type(i) in ("rectangle", "polygon")}},
      str({_card.itemcget(i, "fill") for i in _card.find_all()
           if _card.type(i) in ("rectangle", "polygon")}))
_sd.askstring = lambda *a, **kw: "Halo dari\\nuser"
app._theme_ask_text("greet", "tes")
pump(app, 300)
check("teks sapaan bisa diganti (\\n -> baris baru)",
      A.THEME["greet"] == "Halo dari\nuser", repr(A.THEME.get("greet")))
_sd.askstring = lambda *a, **kw: "Baru semangat!"
app._theme_ask_text("mot", "tes")
pump(app, 300)
_card = app._ap_wall_parts[0]
check("teks motivasi bisa diganti",
      A.THEME["mot"] == "Baru semangat!", repr(A.THEME.get("mot")))
check("kartu motivasi repaint teks baru",
      any(_card.itemcget(i, "text") == "Baru semangat!"
          for i in _card.find_all() if _card.type(i) == "text"),
      str([_card.itemcget(i, "text") for i in _card.find_all()
           if _card.type(i) == "text"]))
# tombol kustomisasi ada di halaman Settings
app._ap_goto("settings")
_fr = app._ap_pages.get("settings")
_btns = []
if _fr is not None:
    for w in _fr.winfo_children():
        for w2 in getattr(w, "winfo_children", lambda: [])():
            if isinstance(w2, tk.Button):
                _btns.append(str(w2.cget("text")))
            for w3 in getattr(w2, "winfo_children", lambda: [])():
                if isinstance(w3, tk.Button):
                    _btns.append(str(w3.cget("text")))
check("tombol ubah teks sapaan ada", any("sapaan" in b for b in _btns),
      str(_btns))
check("tombol ubah teks motivasi ada", any("motivasi" in b.lower()
                                           for b in _btns), str(_btns))
check("tombol warna bubble & kartu ada",
      any("bubble" in b for b in _btns) and
      any("kartu" in b for b in _btns), str(_btns))
# preset bunny mengembalikan warna/teks bunny
app._theme_preset("bunny")
pump(app, 350)
check("preset bunny reset warna bubble",
      A.THEME["greet_bd"] == "#F9CFE0" and A.THEME["mot_bg"] == "#FFF0F7",
      f"{A.THEME.get('greet_bd')} {A.THEME.get('mot_bg')}")
check("preset bunny reset teks sapaan",
      "Bunny" in A.THEME["greet"], A.THEME["greet"])

# 7. idle GIF bunny di overlay (ukuran otomatis + anchor center + topmost)
app.set_skin("kucing")
pump(app, 250)
check("gif bunny dimuat", bool(app._gif_frames) and
      str(app._gif_path).endswith("bunny_idle.gif"),
      f"frames={len(app._gif_frames)} path={app._gif_path}")
if app._gif_frames:
    kotak = int(A.K_CAT0 * A.SCALE * app._k_scale)
    fw = app._gif_frames[0].width()
    fh = app._gif_frames[0].height()
    check("gif muat dalam kotak kucing & jaga rasio",
          fw <= kotak and fh <= kotak and abs(fw - fh) <= 2,
          f"{fw}x{fh} kotak={kotak}")
check("gif anchor center (pas di tengah)",
      app._gif_label.place_info().get("anchor") == "center",
      str(app._gif_label.place_info()))
check("kucing tetap topmost setelah rebuild",
      bool(app.attributes("-topmost")))

# 8. upload avatar via file dialog (di-mock) — file valid diterima
app.set_skin("aplikasi")
pump(app, 250)
app._ap_goto("settings")
filedialog.askopenfilename = lambda **kw: str(
    Path(str(ROOT / "desk" / "assets")) / "cat.png")
err = []
messagebox.showerror = lambda *a, **kw: err.append(a)
app._theme_pick("avatar", (("Gambar", "*.*"),))
pump(app, 250)
check("upload avatar valid diterima",
      A.THEME["avatar"].endswith("cat.png"), A.THEME["avatar"])
check("tidak ada error dialog", not err, str(err))

# 9. file sampah (bukan gambar) ditolak
filedialog.askopenfilename = lambda **kw: str(ROOT / "lifeos.py")
before = A.THEME["avatar"]
app._theme_pick("avatar", (("Gambar", "*.*"),))
pump(app, 250)
check("file non-gambar ditolak", A.THEME["avatar"] == before and err,
      f"avatar={A.THEME['avatar']} err={err}")

# 10. upload GIF idle (di-mock) + auto ukuran saat overlay
filedialog.askopenfilename = lambda **kw: str(
    Path(str(ROOT / "desk" / "assets")) / "bunny_idle.gif")
app._theme_pick("idle", (("GIF", "*.gif"),))
pump(app, 250)
check("upload gif idle diterima",
      A.THEME["idle"].endswith("bunny_idle.gif"), A.THEME["idle"])

# 11. tanpa wallpaper (tombol ✖) -> kembali polos
app._theme_set("side_img", "")
pump(app, 350)
check("wallpaper dilepas", A.THEME["side_img"] == "")
check("label wallpaper kosong lagi",
      str(app._ap_wall_lbl.cget("image")) in ("", "none"))
check("irisan nav hilang", not app._ap_nav["chat"].find_withtag("wall"))

# 12. preset Iron Cat -> kembali default persis
app._theme_preset("ironcat")
pump(app, 400)
check("reset tema default",
      A.THEME["accent"] == "#E8562A" and A.THEME["chat"] == "#141421" and
      A.THEME["side"] == "#FDF2E7" and A.THEME["avatar"] == "" and
      A.THEME["idle"] == "" and A.THEME["side_img"] == "",
      str(A.THEME))
check("AP_SIDEBAR default", A.AP_SIDE == "#FDF2E7", A.AP_SIDE)
check("settings tetap terbuka", app._ap_page == "settings", app._ap_page)
check("mode normal setelah reset",
      app._ap_design is False and
      any(app._ap_head.type(i) == "text" for i in app._ap_head.find_all()),
      str(app._ap_head.find_all()))

# 13. gif default (iron cat) saat overlay dibuka lagi
app.set_skin("kucing")
pump(app, 250)
check("gif default iron cat", bool(app._gif_frames) and
      str(app._gif_path).endswith("iron_cat_idle.gif"), str(app._gif_path))
check("kucing topmost akhir", bool(app.attributes("-topmost")))

# 14. bersih: kembalikan skin.txt ke kucing, tutup app
app.set_skin("kucing")
pump(app, 150)
A.save_skin("kucing")
app.destroy()

print(f"\n{PASS} PASS / {FAIL} FAIL (total {PASS + FAIL})")
sys.exit(1 if FAIL else 0)
