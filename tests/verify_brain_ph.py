# -*- coding: utf-8 -*-
"""Uji dua perbaikan:
(1) kolom input: klik mana pun = mulai nulis baru; placeholder tak pernah
    nempel / ikut terkirim (alur ask() asli dengan brain dimock);
(2) brain tahan respons content=null + snippet aktivitas punya rincian
    per tugas (judul jendela).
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

import json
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


# ---------------- (1) placeholder via alur ask() asli ----------------
# Bagian ini butuh jendela nyata; di runner headless (Linux tanpa X/Wayland)
# dilewati dengan SKIP — bukan gagal.
app = None
try:
    if (CI and sys.platform != "win32") or not _state.display_ok():
        raise _state.NoDisplay("jendela Tk/fokus GUI tidak tersedia di runner CI non-Windows")
    import assistant as A
    app = A.Assistant()
    if app.skin != "kucing":
        app.set_skin("kucing")
    pump(app)
    e = app.entry

    ck("klik <Button-1> terikat _ph_in di kolom", "_ph_in" in str(e.bind("<Button-1>")),
       e.bind("<Button-1>"))
    ck("klik pill terikat _ph_click", "_ph_click" in str(app._k_pill.bind("<Button-1>")),
       app._k_pill.bind("<Button-1>"))

    # mock brain supaya ask() tak menyentuh jaringan
    from notify import brain
    _orig_chat = brain.chat
    brain.chat = lambda _t: "jawaban uji"
    try:
        # --- siklus kirim saat kolom FOKUS (Enter): kolom harus KOSONG,
        #     bukan terisi placeholder, lalu klik = nol total
        e.focus_set()
        pump(app, 3)
        for cycle in (1, 2, 3):
            e.delete(0, "end")
            e.insert("end", f"pesan siklus {cycle}")
            app.ask()
            pump(app, 10, 0.05)
            ck(f"siklus {cycle}: kolom kosong habis kirim (fokus)",
               e.get() == "", repr(e.get()))
            e.event_generate("<Button-1>", x=4, y=4)
            pump(app, 3)
            ck(f"siklus {cycle}: klik tetap nol", e.get() == "", repr(e.get()))
            e.insert("end", "halo")
            ck(f"siklus {cycle}: ketikan mulai dari nol", e.get() == "halo",
               repr(e.get()))

        # --- kirim saat kolom BLUR: placeholder muncul, KLIK menghapus
        e.delete(0, "end")
        app.focus_set()               # fokus pindah ke jendela
        pump(app, 3)
        e.insert("end", "pesan blur")
        app.ask()
        pump(app, 10, 0.05)
        ck("kirim saat blur: placeholder terpasang", e.get() == A.INPUT_PH,
           repr(e.get()))
        e.event_generate("<Button-1>", x=4, y=4)
        pump(app, 3)
        ck("klik menghapus placeholder (kasus 'kedua kali')",
           e.get() == "", repr(e.get()))

        # --- spasi tak membuat placeholder divergen
        e.delete(0, "end")
        e.insert("end", "   ")
        app._ph_out()
        pump(app, 3)
        ck("spasi -> placeholder persis INPUT_PH (tanpa sisa)",
           e.get() == A.INPUT_PH, repr(e.get()))
        ck("_ph_in mentolerir spasi mengelilingi placeholder",
           (e.delete(0, "end"), e.insert("end", "  " + A.INPUT_PH + " "),
            app._ph_in(), e.get())[3] == "", repr(e.get()))

        # --- klik area pill (di luar kolom) ikut fokuskan + bersihkan
        e.insert("end", A.INPUT_PH)
        app._k_pill.event_generate("<Button-1>", x=3, y=3)
        pump(app, 4)
        ck("klik pill: fokus ke kolom + placeholder lenyap",
           e.get() == "", repr(e.get()))

        # --- jaring pengaman: placeholder di awal pesan tak ikut terkirim
        e.focus_set()
        e.delete(0, "end")
        e.insert("end", A.INPUT_PH + "telecrm lagi ngapain?")
        n_before = len(app._msgs)
        app.ask()
        pump(app, 10, 0.05)
        # _msgs = [pesan user, jawaban]; pesan user ada di indeks n_before
        user_msg = app._msgs[n_before][0] if len(app._msgs) > n_before else ""
        ck("pesan terkirim tanpa placeholder",
           len(app._msgs) >= n_before + 1 and "Tulis pesan" not in user_msg
           and "telecrm lagi ngapain?" in user_msg, repr(user_msg))
        ck("kolom kosong habis kirim itu", e.get() == "", repr(e.get()))
    finally:
        brain.chat = _orig_chat

    # skin aplikasi juga ikut perbaikan
    app.set_skin("aplikasi")
    pump(app, 8)
    b2 = app.entry.bind("<Button-1>")
    ck("skin aplikasi: klik terikat _ph_in", "_ph_in" in str(b2), b2)
    app.set_skin("kucing")   # biarkan file skin = kucing
    pump(app, 8)
except _state.NoDisplay as exc:
    print(f"SKIP: {exc} -> uji placeholder (GUI) dilewati")
finally:
    try:
        if app is not None:
            app.destroy()
    except Exception:
        pass

# ---------------- (2) brain tahan content=null ----------------
from notify import brain  # noqa: E402

# snippet aktivitas: rincian per tugas (judul jendela)
snip = brain._focus_snippet()
if "belum ada kegiatan" in snip or "NONAKTIF" in snip:
    # mesin bersih (mis. runner CI) atau OS tanpa perekam fokus Win32
    print("SKIP  snippet fokus kosong/nonaktif "
          "-> 3 cek isi snippet dilewati")
    ck("snippet tetap wajar (< 3500 karakter)", 0 < len(snip) < 3500, len(snip))
else:
    ck("snippet memuat rincian PER TUGAS (judul jendela)",
       "per tugas (aplikasi + judul jendela" in snip,
       snip[:150].replace("\n", " | "))
    ck("snippet menjelaskan makna judul (tab/jendela AKTIF)",
       "tab/jendela AKTIF" in snip, snip[:150].replace("\n", " | "))
    ck("snippet ada riwayat terakhir (8 entri)", "riwayat terakhir" in snip)
    ck("snippet tetap wajar (< 3500 karakter)", 0 < len(snip) < 3500, len(snip))


class _FakeRes:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


calls = {"n": 0}
_orig = brain.urllib.request.urlopen


def _fake(url_or_req, timeout=None, **kw):
    calls["n"] += 1
    if calls["n"] == 1:
        return _FakeRes({"choices": [{"message": {"content": None}}]})
    if calls["n"] == 2:
        return _FakeRes({"nonsense": True})
    return _FakeRes({"choices": [{"message": {"content": " jawaban uji "}}]})


# Mesin bersih (runner CI) tidak punya OPENROUTER_API_KEY, sehingga
# _api_key() melempar RuntimeError SEBELUM urlopen dipanggil. Yang diuji di
# sini perilaku respons model — bukan pengambilan kunci — jadi pakai kunci semu.
_orig_key = brain._api_key
brain._api_key = lambda: "kunci-uji-semu"
brain.urllib.request.urlopen = _fake
try:
    try:
        brain._call_model("m/tes", "q", "mem")
        ck("content=null melempar ValueError (bukan AttributeError)", False,
           "tidak ada exception")
    except ValueError as exc:
        ck("content=null melempar ValueError (bukan AttributeError)", True,
           str(exc))
    except AttributeError as exc:
        ck("content=null melempar ValueError (bukan AttributeError)", False,
           f"AttributeError: {exc}")

    calls["n"] = 0
    try:
        brain._call_model("m/tes", "q", "mem")
        ck("respons tak berformat melempar ValueError", False,
           "tidak ada exception")
    except ValueError as exc:
        ck("respons tak berformat melempar ValueError", True, str(exc))
    except AttributeError as exc:
        ck("respons tak berformat melempar ValueError", False,
           f"AttributeError: {exc}")

    seq = {"i": 0}

    def _fake3(url_or_req, timeout=None, **kw):
        seq["i"] += 1
        if seq["i"] == 1:
            return _FakeRes({"choices": [{"message": {"content": None}}]})
        if seq["i"] == 2:
            return _FakeRes({"choices": [{"message": {"content": ""}}]})
        return _FakeRes({"choices": [{"message": {"content": "jawaban uji"}}]})
    brain.urllib.request.urlopen = _fake3
    try:
        ans = brain._llm("tes", "mem")
        ck("_llm lompati model gagal -> dapat jawaban berikutnya",
           ans == "jawaban uji", repr(ans))
        ck("dipanggil sampai sukses (3x)", seq["i"] == 3, seq["i"])
    except Exception as exc:
        ck("_llm lompati model gagal -> dapat jawaban berikutnya", False,
           f"{type(exc).__name__}: {exc}")
finally:
    brain.urllib.request.urlopen = _orig
    brain._api_key = _orig_key

print(f"\n{'LULUS' if not FAILS else 'GAGAL'}: {len(FAILS)} gagal")
if FAILS:
    print("gagal:", FAILS)
sys.exit(1 if FAILS else 0)
