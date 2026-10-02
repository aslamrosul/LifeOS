import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desk'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import _state
_state.guard()

import assistant as A
from core.db import get_db

app = A.Assistant()
try:
    app._load_shared_history(limit=5)
    n0 = len(app._msgs)
    last0 = getattr(app, "_last_chat_id", 0)
    print("setelah muat: %d pesan, _last_chat_id=%s" % (n0, last0))

    # simulasi pesan baru dari Telegram (source='telegram')
    new_id = get_db().add_activity(
        "chat", "pesan uji dari telegram",
        source="telegram",
        detail="Q: pesan uji dari telegram\nA: balasan uji dari telegram")
    # pesan desktop sendiri (harus DIABAIKAN)
    get_db().add_activity(
        "chat", "pesan uji dari desktop",
        source="desktop",
        detail="Q: pesan uji dari desktop\nA: balasan uji dari desktop")

    app._sync_cross_surface()
    n1 = len(app._msgs)
    print("setelah sync: %d pesan" % n1)
    assert n1 == n0 + 2, "harus +2 (1 Q + 1 A telegram)"
    texts = [t for t, _ in app._msgs]
    assert "pesan uji dari desktop" not in texts, "pesan desktop dobel!"
    assert texts[-1] == "balasan uji dari telegram"
    print("isi terakhir:", texts[-1])
    print("LIVE-SYNC-OK")

    # bersihkan artefak uji
    get_db().execute("DELETE FROM activity WHERE id IN (?, ?)",
                     (new_id, new_id + 1))
    print("artefak uji dibersihkan")
finally:
    try:
        app.destroy()
    except Exception:
        pass