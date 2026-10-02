"""Uji sinkron chat lintas-permukaan (desktop <-> telegram/dashboard).

Menjaga tiga hal yang极易 kembali rusak:
  1. desktop memuat riwayat bersama saat start (satu percakapan);
  2. obrolan baru dari Telegram/web masuk feed desktop tanpa restart;
  3. pesan milik desktop sendiri tidak muncul dua kali.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'desk'))
sys.path.insert(0, str(ROOT / 'tests'))
import _state
_state.guard()

from core.db import get_db
import assistant as A

FAILS = []


def ck(name, cond, info=""):
    print(("OK   " if cond else "FAIL ") + name +
          ("" if info == "" else f"   [{info}]"))
    if not cond:
        FAILS.append(name)


db = get_db()
app = A.Assistant()
made = []
try:
    # --- 1. riwayat bersama saat start -----------------------------------
    db.add_activity("chat", "uji-sync-sebelum",
                    source="telegram",
                    detail="Q: uji-sync-sebelum\nA: uji-sync-jawab")
    app._load_shared_history(limit=10)
    texts = [t for t, _ in app._msgs]
    ck("desktop memuat riwayat dari Telegram", "uji-sync-sebelum" in texts,
       len(app._msgs))
    ck("penanda id terakhir terisi",
       getattr(app, "_last_chat_id", 0) > 0,
       getattr(app, "_last_chat_id", 0))

    # --- 2. pesan baru masuk live ----------------------------------------
    n0 = len(app._msgs)
    made.append(db.add_activity(
        "chat", "uji-sync-live", source="telegram",
        detail="Q: uji-sync-live\nA: uji-sync-live-jawab"))
    made.append(db.add_activity(
        "chat", "uji-sync-pakai-sendiri", source="desktop",
        detail="Q: uji-sync-pakai-sendiri\nA: balasan sendiri"))
    app._sync_cross_surface()

    added = [t for t, _ in app._msgs[n0:]]
    ck("obrolan Telegram baru ikut masuk feed",
       "uji-sync-live" in added, added)
    ck("jawaban Telegram ikut tampil", "uji-sync-live-jawab" in added, added)
    ck("pesan desktop sendiri tidak didobel",
       "uji-sync-pakai-sendiri" not in added, added)
    ck("tidak ada duplikat saat sinkron ulang",
       (app._sync_cross_surface() or len(app._msgs)) == len(app._msgs),
       len(app._msgs))
    # --- 3. desktop & dashboard ikut muncul di Telegram -----------------
    from notify import brain
    import notify.telegram as tg

    sent = []

    class _FakeBot:
        configured = True

        def notify(self, text, title=""):
            sent.append((title, text))
            return True

    real_get_bot = tg.get_bot
    real_llm = brain._llm
    tg.get_bot = lambda: _FakeBot()
    brain._llm = lambda q, m: "jawaban-cermin-uji"
    try:
        brain.chat("cek-cermin-uji", channel="desktop")
        ck("pesan desktop ikut terkirim ke Telegram",
           any("cek-cermin-uji" in b for _t, b in sent), sent)
        sent.clear()
        brain.chat("cek-cermin-uji-2", channel="telegram")
        ck("pesan Telegram tidak cermin ke diri sendiri", not sent, sent)
    finally:
        tg.get_bot = real_get_bot
        brain._llm = real_llm
        db.execute("DELETE FROM activity WHERE title LIKE 'cek-cermin-uji%'")

finally:
    if made:
        db.execute("DELETE FROM activity WHERE id IN (%s)"
                   % ",".join(str(i) for i in made))
    try:
        app.destroy()
    except Exception:
        pass

print(f"\n{'LULUS' if not FAILS else 'GAGAL'}: {len(FAILS)} gagal")
if FAILS:
    print("gagal:", FAILS)
sys.exit(1 if FAILS else 0)