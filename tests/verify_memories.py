"""Halaman Memories desktop harus-complete (cermin /memori Telegram)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'desk'))
sys.path.insert(0, str(ROOT / 'tests'))
import _state
_state.guard()

import assistant as A

FAILS = 0


def ck(name, cond, info=""):
    global FAILS
    if not cond:
        FAILS += 1
    print(("OK   " if cond else "FAIL ") + name +
          ("" if info == "" else f"   [{str(info)[:60]}]"))


def walk(w):
    out = [w]
    for c in w.winfo_children():
        out.extend(walk(c))
    return out


app = A.Assistant()
try:
    app.set_skin("aplikasi")
    app.update()
    app._ap_goto("memories")
    app.update()
    fr = app._ap_pages["memories"]
    texts = [w for w in walk(fr) if w.winfo_class() == "Text"]
    body = str(texts[0].get("1.0", "end")) if texts else ""
    for section in ("── INSIGHT ──", "── LOG KERJA ──",
                    "── OBROLAN TERAKHIR ──", "── TUGAS TERBUKA ──",
                    "Vault:"):
        ck(f"memories memuat '{section.strip('─ ')}'", section in body)
    ck("judul halaman menyebut insight/log/obrolan/tugas",
       "Memories" in str(app._ap_h_title.cget("text")),
       app._ap_h_title.cget("text"))
finally:
    try:
        app.destroy()
    except Exception:
        pass

print(f"\n{'LULUS' if not FAILS else 'GAGAL'}: {FAILS} gagal")
sys.exit(1 if FAILS else 0)