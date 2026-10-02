# -*- coding: utf-8 -*-
"""Tes UI assistant: preset ukuran 📐, menu sidebar, menu ⋯, emoji, lampiran 📎.

Catatan: _pop_menu (tk_popup) di-stub — di Windows menu Tk masuk modal loop
yang menunggu klik mouse asli, sehingga update() dari skrip akan menggantung.
Produksi tetap normal (user klik menu -> tertutup). Dengan stub kita tetap
menguji: binding tombol terpicu, menu dibuat dengan label benar, dan invoke
setiap entri benar-benar mengekseksi aksinya.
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

import importlib.util
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(ROOT))
import _state                 # jaring pengaman state ~/.lifeos
_state.guard()                # snapshot kini, pulih saat keluar
sys.argv = ["assistant.py", "kucing"]

spec = importlib.util.spec_from_file_location(
    "assistant", str(ROOT / "desk" / "assistant.py"))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

results = []
posted = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name +
          (" | " + str(info) if info is not None and info != "" else ""),
          flush=True)


def pump(app, n=6, dt=0.03):
    for _ in range(n):
        time.sleep(dt)
        app.update()


# stub tk_popup (lihat catatan di atas)
A.Assistant._pop_menu = staticmethod(
    lambda m, x, y, n: posted.append((x, y, n)))

app = None
try:
    app = A.Assistant()
    app.update()
    S = A.SCALE
    print("step: app dibuat", flush=True)

    # ================= skin kucing =================
    check("kucing: 6 tombol melayang (✕ ⛶ – 🎨 📐 🎭)",
          set(app._k_btns) == {"✕", "⛶", "–", "🎨", "📐", "🎭"},
          sorted(app._k_btns))

    # klik 📐 -> menu preset dibuat + post terpanggil
    b = app._k_btns["📐"]
    bs = int(24 * app._k_s)
    b.event_generate("<Button-1>", x=bs // 2, y=bs // 2)
    pump(app)
    m = app._k_menu
    check("kucing: klik 📐 memicu menu ukuran",
          m is not None, m is not None)
    check("kucing: menu 📐 ikut dipost (tk_popup terpanggil)",
          len(posted) >= 1, posted)

    # isi menu: 3 preset + catatan grip
    labels = []
    if m is not None:
        for i in range(8):
            try:
                labels.append(m.entrycget(i, "label"))
            except Exception:
                break
    check("kucing: menu berisi preset 100/66/33",
          any("100%" in x for x in labels) and
          any("66%" in x for x in labels) and
          any("33%" in x for x in labels), labels)

    # invoke 66% (entri memang di-unpost, invoke tetap mengeksekusi command)
    if m is not None:
        idx = next((i for i, x in enumerate(labels) if "66%" in x), None)
        if idx is not None:
            m.invoke(idx)
            pump(app, 8)
        check("kucing: preset 66% diterapkan",
              abs(app._k_scale - 0.66) < 0.02, app._k_scale)
        check("kucing: 66% tersimpan ke kscale.txt",
              abs(A.load_kscale() - 0.66) < 0.02, A.load_kscale())
        check("kucing: lebar jendela ikut 66%",
              app._k_w == int(A.K_W0 * S * 0.66), app._k_w)

    # 33% (jalur yang sama dipakai tombol Settings)
    app._k_set_scale(0.33)
    pump(app, 8)
    check("kucing: preset 33% diterapkan + lebar ikut",
          abs(app._k_scale - 0.33) < 0.02 and
          app._k_w == int(A.K_W0 * S * 0.33), (app._k_scale, app._k_w))

    # menu 📐 tetap terpicu pada ukuran 33%
    posted.clear()
    b = app._k_btns["📐"]
    bs = int(24 * app._k_s)
    b.event_generate("<Button-1>", x=max(1, bs // 2), y=max(1, bs // 2))
    pump(app)
    check("kucing: menu 📐 tetap terpicu di ukuran 33%",
          app._k_menu is not None and len(posted) >= 1,
          (app._k_menu is not None, posted))
    if app._k_menu is not None:
        labels = []
        for i in range(8):
            try:
                labels.append(app._k_menu.entrycget(i, "label"))
            except Exception:
                break
        idx = next((i for i, x in enumerate(labels) if "100%" in x), None)
        if idx is not None:
            app._k_menu.invoke(idx)
            pump(app, 8)
    check("kucing: kembali ke 100%",
          abs(app._k_scale - 1.0) < 0.02 and
          app._k_w == int(A.K_W0 * S), (app._k_scale, app._k_w))

    # ikon emot di pill kucing -> pilih emoji masuk input
    posted.clear()
    app._k_pill.event_generate("<Button-1>", x=int(18 * app._k_s),
                               y=int(18 * app._k_s))
    pump(app)
    em = app._emoji_m
    check("kucing: klik ikon emot di pill memicu pemilih emoji",
          em is not None and len(posted) >= 1, (em is not None, posted))
    check("kucing: pemilih emoji berisi >= 10 emoji",
          len(app.EMOJIS) >= 10, len(app.EMOJIS))
    if em is not None:
        em.invoke(0)
        pump(app)
        check("kucing: emoji masuk ke kolom input",
              app.EMOJIS[0] in app.entry.get(), app.entry.get())
        app.entry.delete(0, "end")

    # ================= skin aplikasi =================
    print("step: pindah ke aplikasi", flush=True)
    app.set_skin("aplikasi")
    pump(app, 10)
    # menu Riwayat (catatan harian per tanggal) ditambahkan 2026-10-02
    check("aplikasi: menu sidebar ada & ter-binding",
          set(app._ap_nav) == {"chat", "today", "riwayat", "memories",
                               "tasks", "settings"}, sorted(app._ap_nav))

    def click_nav(key):
        nc = app._ap_nav[key]
        nc.event_generate("<Button-1>", x=5, y=5)
        pump(app, 8)

    # Today
    click_nav("today")
    fr = app._ap_pages.get("today")
    check("aplikasi: klik Today -> halaman Today terbuka",
          app._ap_page == "today" and fr is not None and fr.winfo_ismapped(),
          app._ap_page)
    check("aplikasi: header berubah jadi Today",
          app._ap_h_title.cget("text") == "Today",
          app._ap_h_title.cget("text"))
    check("aplikasi: panel chat disembunyikan di halaman Today",
          not app.canvas.winfo_ismapped(), app.canvas.winfo_ismapped())
    kids = list(fr.winfo_children()) if fr else []
    check("aplikasi: halaman Today punya kotak teks isi catatan",
          any(w.winfo_class() == "Text" for w in kids),
          [w.winfo_class() for w in kids])

    # Memories & Tasks & Settings
    click_nav("memories")
    fr = app._ap_pages.get("memories")
    check("aplikasi: klik Memories -> halaman terbuka + judul benar",
          app._ap_page == "memories" and fr is not None and fr.winfo_ismapped()
          and app._ap_h_title.cget("text") == "Memories",
          app._ap_h_title.cget("text"))

    click_nav("tasks")
    fr = app._ap_pages.get("tasks")
    check("aplikasi: klik Tasks -> halaman terbuka + judul benar",
          app._ap_page == "tasks" and fr is not None and fr.winfo_ismapped()
          and app._ap_h_title.cget("text") == "Tasks",
          app._ap_h_title.cget("text"))

    click_nav("settings")
    fr = app._ap_pages.get("settings")
    n_children = len(fr.winfo_children()) if fr else 0
    check("aplikasi: klik Settings -> halaman pengaturan terbuka",
          app._ap_page == "settings" and fr is not None and fr.winfo_ismapped()
          and n_children >= 4, n_children)
    btn_texts = []
    if fr:
        for w in fr.winfo_children():
            for sub in getattr(w, "winfo_children", lambda: [])():
                for b2 in getattr(sub, "winfo_children", lambda: [])():
                    if b2.winfo_class() == "Button":
                        btn_texts.append(b2.cget("text"))
    check("aplikasi: Settings punya tombol skin + ukuran + pintasan",
          any("100%" in t for t in btn_texts) and
          any("kucing" in t for t in btn_texts) and
          any("Telegram" in t for t in btn_texts), btn_texts)

    # kembali ke Chat
    click_nav("chat")
    check("aplikasi: kembali ke Chat -> panel chat tampil lagi",
          app._ap_page == "chat" and app.canvas.winfo_ismapped()
          and app._ap_h_title.cget("text") == "Chat",
          app._ap_h_title.cget("text"))

    # menu ⋯ header
    posted.clear()
    app._ap_more_btn.event_generate("<Button-1>", x=3, y=3)
    pump(app)
    mm = app._ap_more
    labels = []
    if mm is not None:
        for i in range(12):
            try:
                labels.append(mm.entrycget(i, "label"))
            except Exception:
                break
    check("aplikasi: klik ⋯ memicu menu header + post",
          mm is not None and len(posted) >= 1 and
          any("Bersihkan chat" in x for x in labels), labels)

    # aksi menu ⋯: bersihkan chat
    app._msgs.append(("pesan tes lama", True))
    app._redraw()
    if mm is not None and labels:
        idx = next((i for i, x in enumerate(labels)
                    if "Bersihkan chat" in x), None)
        if idx is not None:
            mm.invoke(idx)
            pump(app)
    check("aplikasi: menu ⋯ -> Bersihkan chat mengosongkan riwayat",
          app._msgs == [], app._msgs)

    # emoji 🙂 di pill input
    app.update()
    pw = app._ap_pill.winfo_width()
    ph = int(46 * S)
    posted.clear()
    app._ap_pill.event_generate("<Button-1>", x=int(pw - 74 * S), y=ph // 2)
    pump(app)
    em = app._emoji_m
    check("aplikasi: klik 🙂 di pill memicu pemilih emoji",
          em is not None and len(posted) >= 1, (em is not None, posted))
    if em is not None:
        em.invoke(len(app.EMOJIS) - 1)   # 🐱
        pump(app)
        check("aplikasi: emoji terpilih masuk input",
              app.EMOJIS[-1] in app.entry.get(), app.entry.get())
        app.entry.delete(0, "end")

    # lampiran 📎 (file dialog di-mock)
    import tkinter.filedialog as fd
    tmp = Path(tempfile.gettempdir()) / "tes_lampiran.txt"
    tmp.write_text("ISI FILE TES 12345", encoding="utf-8")
    old_fd = fd.askopenfilename
    fd.askopenfilename = lambda **kw: str(tmp)
    try:
        app._ap_pill.event_generate("<Button-1>", x=int(20 * S), y=ph // 2)
        pump(app)
    finally:
        fd.askopenfilename = old_fd
    check("aplikasi: klik 📎 memilih file & label lampiran muncul",
          app._ap_attach == str(tmp) and app._ap_att_lbl is not None
          and app._ap_att_lbl.winfo_ismapped(),
          getattr(app, "_ap_attach", None))
    check("aplikasi: label lampiran menyebut nama file",
          app._ap_att_lbl is not None and tmp.name in
          app._ap_att_lbl.cget("text"),
          None if app._ap_att_lbl is None else app._ap_att_lbl.cget("text"))

    # kirim pesan berlampiran -> isi file ikut jadi konteks
    caps = []
    app._work = lambda t: (caps.append(t), app._q.put("jawaban tes"))
    app.entry.delete(0, "end")
    app.entry.insert(0, "baca file ini")
    app.ask()
    pump(app, 15)
    check("lampiran: isi file ikut ke brain ([LAMPIRAN: ...])",
          bool(caps) and "[LAMPIRAN" in caps[0] and
          "ISI FILE TES 12345" in caps[0],
          caps[0][:120] if caps else None)
    check("lampiran: bubble chat menampilkan ikon 📎",
          len(app._msgs) >= 2 and "📎" in app._msgs[-2][0],
          app._msgs[-2][0] if len(app._msgs) >= 2 else app._msgs)
    check("lampiran: label dilepas setelah kirim",
          app._ap_attach is None and app._ap_att_lbl is None,
          app._ap_attach)
    check("jawaban placeholder diganti jawaban asli",
          bool(app._msgs) and app._msgs[-1][1] is False and
          "jawaban tes" in app._msgs[-1][0],
          app._msgs[-1] if app._msgs else None)

    # skin komik masih hidup (smoke)
    print("step: smoke komik", flush=True)
    app.set_skin("komik")
    pump(app, 6)
    check("komik: skin lama tetap jalan",
          app.skin == "komik" and hasattr(app, "feed") and
          app.canvas.winfo_exists(), app.skin)

except Exception:
    traceback.print_exc()
    results.append(False)
    print("FAIL <tidak ada exception>", flush=True)
finally:
    # kembalikan keadaan: skin kucing, ukuran 100%
    try:
        A.save_skin("kucing")
        A.save_kscale(1.0)
        if app is not None and app.winfo_exists():
            app.set_skin("kucing")
            pump(app, 6)
    except Exception as exc:
        print("cleanup:", exc, flush=True)
    check("state: skin.txt=kucing & kscale.txt=1.0",
          A.load_skin() == "kucing" and abs(A.load_kscale() - 1.0) < 0.01,
          (A.load_skin(), A.load_kscale()))
    try:
        if app is not None and app.winfo_exists():
            app.destroy()
    except Exception:
        pass

fails = results.count(False)
print("\n%d/%d lulus" % (len(results) - fails, len(results)), flush=True)
sys.exit(1 if fails else 0)
