"""
focus.py — pencatat task yang sedang dikerjakan di laptop (jendela aktif).

Prinsipnya ringan tapi tetap informatif:

  * Satu thread daemon, sampling tiap beberapa detik lewat ctypes murni
    (tanpa psutil, tanpa dependensi tambahan) — jejak RAM < ~2 MB.
  * Yang disimpan hanya SEGMENTEN: aplikasi + judul jendela + waktu
    mulai/selesai. Tanpa screenshot, tanpa keystroke, tanpa isi jendela.
  * Judul dipotong dan di-scrub dulu (pattern token/secret umum diganti
    [REDACTED]) sebelum masuk SQLite.
  * Baris ditulis HANYA saat jendela berganti + heartbeat end tiap 30 dtk,
    jadi bukan 17 ribu tulisan per hari.

Lihat lognya:
    python lifeos.py focus            # ringkasan per aplikasi + log terbaru
    dashboard -> panel "Aktivitas"    # http://127.0.0.1:8130/#activity
"""

from __future__ import annotations

import ctypes
import re
import sys
import threading
import time
from datetime import timedelta
from pathlib import Path

# Perekam jendela aktif memakai Win32 (GetForegroundWindow + QueryFull-
# ProcessImageNameW). Di Linux/macOS modul tetap bisa diimpor — hanya
# perekamnya yang nonaktif, supaya `lifeos serve`, dashboard, dan otak
# tidak crash saat mengimport modules.focus.
IS_WIN = sys.platform == "win32"
if IS_WIN:
    from ctypes import wintypes
else:
    wintypes = None                     # type: ignore[assignment]

from core.config import config, wib_now
from core.db import get_db
from core.log import get_logger

log = get_logger("lifeos.focus")

MAX_TITLE = 160
HEARTBEAT_SEC = 30           # perpanjang segmen aktif tiap N detik
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# rahasia yang kebetulan ada di judul jendela -> jangan ikut tersimpan
_SECRET_RE = re.compile(
    r"(?i)\b("
    r"sk-[A-Za-z0-9_-]{8,}"
    r"|ghp_[A-Za-z0-9]{12,}"
    r"|github_pat_[A-Za-z0-9_]{12,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|AIza[0-9A-Za-z_-]{20,}"
    r"|(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|passwd|secret)"
    r"\s*[=:]\s*\S+"
    r")"
)

_PROC_CACHE: dict[int, str] = {}   # pid -> nama exe (batas 512 entri)


# --------------------------------------------------------------------------- #
# Perekam jendela aktif (Win32 lewat ctypes)
# --------------------------------------------------------------------------- #
def _proc_name(pid: int) -> str:
    """Nama exe dari pid (di-cache; QueryFullProcessImageNameW, tanpa psutil)."""
    if not pid or not IS_WIN:
        return "?"
    hit = _PROC_CACHE.get(pid)
    if hit:
        return hit
    name = "?"
    try:
        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if handle:
            try:
                buf = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(1024)   # dalam karakter
                if k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                    name = Path(buf.value).name or "?"
            finally:
                k32.CloseHandle(handle)
    except Exception:
        pass
    if len(_PROC_CACHE) < 512:
        _PROC_CACHE[pid] = name
    return name


def get_focus() -> tuple[str, str] | None:
    """(aplikasi, judul jendela aktif) — None kalau tidak ada yang valid."""
    if not IS_WIN:
        return None                     # perekam fokus hanya di Windows
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd or not user32.IsWindowVisible(hwnd):
        return None
    # GetWindowTextW tidak mengirim pesan ke proses lain -> tidak bisa hang
    buf = ctypes.create_unicode_buffer(4096)
    user32.GetWindowTextW(hwnd, buf, 4096)
    title = (buf.value or "").strip()
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    proc = _proc_name(pid.value)
    if not title:
        title = proc
    return proc, _scrub(title)


def _scrub(title: str) -> str:
    return _SECRET_RE.sub("[REDACTED]", title).strip()[:MAX_TITLE]


# --------------------------------------------------------------------------- #
# Segmen di SQLite
# --------------------------------------------------------------------------- #
class FocusRecorder:
    """Thread daemon: catat jendela aktif -> tabel `focus`."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._cur_id: int | None = None
        self._cur_key: tuple[str, str] | None = None
        self._cur_start = 0.0
        self._last_heartbeat = 0.0
        self._last_prune = 0.0

    # -- lifecycle ------------------------------------------------------- #
    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self) -> bool:
        if not config.get("focus.enabled", True):
            log.info("focus recorder nonaktif (config focus.enabled=false)")
            return False
        if not IS_WIN:
            log.info("focus recorder nonaktif (khusus Windows; di %s "
                     "perekam jendela tidak tersedia)", sys.platform)
            return False
        if self.running:
            return True
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="focus", daemon=True)
        self._thread.start()
        log.info("focus recorder aktif (interval %ss)",
                 config.get("focus.interval_sec", 5))
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        try:
            self._close(time.time())   # tutup segmen terakhir dengan rapi
        except Exception:
            pass

    # -- loop -------------------------------------------------------------- #
    def _loop(self) -> None:
        try:
            get_db()               # buat skema focus saat start
        except Exception:
            log.exception("gagal siapkan db focus")
            return
        interval = max(2, int(config.get("focus.interval_sec", 5) or 5))
        while not self._stop.is_set():
            try:
                self._tick()
                if time.time() - self._last_prune > 3600:
                    self._prune()
                    self._last_prune = time.time()
            except Exception:
                log.exception("error di loop focus")
            self._stop.wait(interval)
        try:
            self._close(time.time())
        except Exception:
            pass

    def _tick(self) -> None:
        key = get_focus()
        now = time.time()
        if key != self._cur_key:
            self._close(now)
            if key is not None:
                self._open(key, now)
            return
        # jendela sama -> heartbeat (perpanjang end) tiap HEARTBEAT_SEC
        if self._cur_id and now - self._last_heartbeat >= HEARTBEAT_SEC:
            db = get_db()
            db.execute("UPDATE focus SET end_at=? WHERE id=?", (now, self._cur_id))
            self._last_heartbeat = now

    def _open(self, key: tuple[str, str], now: float) -> None:
        db = get_db()
        cur = db.execute(
            "INSERT INTO focus(proc,title,start_at,end_at) VALUES(?,?,?,?)",
            (key[0], key[1], now, now),
        )
        self._cur_id = int(cur.lastrowid or 0) or None
        self._cur_key = key
        self._cur_start = now
        self._last_heartbeat = now
        log.debug("focus mulai: %s — %s", key[0], key[1])

    def _close(self, now: float) -> None:
        if self._cur_id:
            try:
                db = get_db()
                db.execute(
                    "UPDATE focus SET end_at=? WHERE id=? AND end_at<?",
                    (max(now, 0), self._cur_id, max(now, 0)),
                )
            except Exception:
                pass
        self._cur_id = None
        self._cur_key = None
        self._cur_start = 0.0

    def _prune(self) -> None:
        keep = max(7, int(config.get("focus.keep_days", 60) or 60))
        cutoff = time.time() - keep * 86400
        db = get_db()
        db.execute("DELETE FROM focus WHERE start_at < ?", (cutoff,))
        log.debug("focus prune: data lebih lama dari %s hari dibersihkan", keep)


recorder = FocusRecorder()


def start() -> bool:
    return recorder.start()


def stop() -> None:
    recorder.stop()


# --------------------------------------------------------------------------- #
# Query (dipakai CLI + API dashboard)
# --------------------------------------------------------------------------- #
def day_start(days: int = 0) -> float:
    """Epoch awal hari WIB (days=0 hari ini, 1 = kemarin, ...)."""
    base = wib_now().replace(hour=0, minute=0, second=0, microsecond=0)
    if days:
        base = base - timedelta(days=days)
    return base.timestamp()


def summary(since: float, until: float | None = None,
            group: str = "proc") -> list[dict]:
    """Total detik per aplikasi (atau per aplikasi+judul) dalam rentang."""
    until = until if until is not None else time.time()
    cols = "proc" if group == "proc" else "proc, title"
    sql = (
        f"SELECT {cols}, "
        "SUM(MIN(end_at, ?) - MAX(start_at, ?)) AS sec, "
        "COUNT(*) AS segmen "
        "FROM focus WHERE end_at > ? AND start_at < ? "
        f"GROUP BY {cols} HAVING sec > 0 ORDER BY sec DESC"
    )
    return get_db().query(sql, (until, since, since, until))


def recent(limit: int = 60) -> list[dict]:
    return get_db().query(
        "SELECT * FROM focus ORDER BY start_at DESC LIMIT ?", (limit,)
    )


def current() -> dict | None:
    """Jendela yang sedang aktif, dibaca dari SQLite (aman lintas proses).

    Thread perekam hanya jalan di proses daemon; otak sering dipanggil dari
    proses assistant/Telegram yang tidak punya thread itu, sehingga
    `recorder._cur_key` kosong di sana dan `now` ikut hilang. Baris segmen
    yang sedang berjalan tetap diperpanjang heartbeat tiap HEARTBEAT_SEC,
    jadi cukup ambil baris terakhir yang `end_at`-nya masih segar.
    """
    now = time.time()
    grace = HEARTBEAT_SEC + max(15, 3 * int(config.get("focus.interval_sec", 5) or 5))
    row = get_db().query_one(
        "SELECT proc, title, start_at FROM focus "
        "WHERE end_at >= ? ORDER BY start_at DESC LIMIT 1",
        (now - grace,),
    )
    if not row:
        return None
    return {"proc": row["proc"], "title": row["title"],
            "since": float(row["start_at"] or 0)}


def stats() -> dict:
    """Ringkasan untuk dashboard/CLI (semua angka murah: SQLite)."""
    db = get_db()
    since = day_start(0)
    now = time.time()
    agg = db.query_one(
        "SELECT COUNT(*) AS segmen, "
        "COALESCE(SUM(MIN(end_at, ?) - MAX(start_at, ?)), 0) AS sec, "
        "COUNT(DISTINCT proc) AS apps "
        "FROM focus WHERE end_at > ? AND start_at < ?",
        (now, since, since, now),
    ) or {}
    top = summary(since, now, group="proc")[:5]
    cur = recorder._cur_key
    now_ctx = ({"proc": cur[0], "title": cur[1],
                "since": recorder._cur_start} if cur else current())
    return {
        # non-Windows: recorder tak bisa jalan -> laporkan mati, supaya otak
        # menjawab "belum terekam" alih-alih menjanjikan data yang tak ada
        "enabled": bool(config.get("focus.enabled", True)) and IS_WIN,
        "running": recorder.running,
        "interval_sec": int(config.get("focus.interval_sec", 5) or 5),
        "today": {
            "segments": int(agg.get("segmen") or 0),
            "apps": int(agg.get("apps") or 0),
            "seconds": int(agg.get("sec") or 0),
            "top": [{"proc": r["proc"], "seconds": int(r["sec"] or 0)} for r in top],
        },
        "now": now_ctx,
    }


def overview(days: int = 1, limit: int = 60) -> dict:
    """Payload panel Aktivitas di dashboard."""
    since = day_start(max(0, days - 1)) if days > 1 else day_start(0)
    return {
        "stats": stats(),
        "by_app": summary(since, group="proc"),
        "by_task": summary(since, group="task")[:15],
        "recent": recent(limit),
        "since": since,
    }


def fmt_dur(seconds: float) -> str:
    """Detik -> '1j 05m' / '12m 05s' / '45s'."""
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}j {m:02d}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"
