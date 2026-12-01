"""Uji: halaman Riwayat desktop memuat daftar tanggal + isi catatan.

Menutup permintaan 2 Okt: "tambahkan di Today/menu bar untuk melihat history
catatan kemarin juga semua tanggal". Halaman ini juga jadi penjaga agar menu
Riwayat tak hilang diam-diam saat refactor.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'desk'))
sys.path.insert(0, str(ROOT / 'tests'))
import _state
_state.guard()

import assistant as A

FAILS = []


def ck(name, cond, info=""):
    print(("OK   " if cond else "FAIL ") + name +
          ("" if info == "" else f"   [{info}]"))
    if not cond:
        FAILS.append(name)


def walk(widget):
    """Semua widget turunan (Text tersembunyi di dalam Frame)."""
    out = [widget]
    for child in widget.winfo_children():
        out.extend(walk(child))
    return out


from core.vault import get_vault

_vault = get_vault()
_daily_dir = _vault.folder("daily")
_daily_dir.mkdir(parents=True, exist_ok=True)
_seeded_daily = None
if not list(_daily_dir.glob("*.md")):
    _seeded_daily = _daily_dir / "2026-12-01.md"
    _seeded_daily.write_text("# 2026-12-01\n\n- Catatan uji CI\n", encoding="utf-8")

app = A.Assistant()
try:
    app.set_skin("aplikasi")
    app.update()
    ck("menu 'riwayat' terdaftar", "riwayat" in app._ap_nav,
       sorted(app._ap_nav))

    app._ap_goto("riwayat")
    app.update()
    frame = app._ap_pages.get("riwayat")
    ck("halaman riwayat dibangun",
       frame is not None and bool(frame.winfo_children()))

    kinds = [w.winfo_class() for w in walk(frame)]
    ck("ada area teks isi catatan", any(k == "Text" for k in kinds), kinds)

    import re as _re

    dates = [w.cget("text") for w in walk(frame)
             if w.winfo_class() == "Button"
             and _re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(w.cget("text")))]
    ck("daftar tanggal daily note tampil", bool(dates), dates[:5])

    texts = [w for w in walk(frame) if w.winfo_class() == "Text"]
    filled = [w for w in texts if str(w.get("1.0", "end")).strip()]
    ck("isi catatan tanggal terbaru terbaca", bool(filled),
       len(filled) and str(filled[0].get("1.0", "end"))[:60])
    ck("judul halaman memuat 'Riwayat'",
       "Riwayat" in str(app._ap_h_title.cget("text")),
       app._ap_h_title.cget("text"))
finally:
    try:
        app.destroy()
    except Exception:
        pass
    if _seeded_daily is not None:
        try:
            _seeded_daily.unlink()
        except OSError:
            pass

print(f"\n{'LULUS' if not FAILS else 'GAGAL'}: {len(FAILS)} gagal")
if FAILS:
    print("gagal:", FAILS)
sys.exit(1 if FAILS else 0)