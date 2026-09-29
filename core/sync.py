"""
sync.py — one function that brings the whole index up to date.

Every surface (dashboard, Telegram, digest) reads from SQLite, so somebody has
to do the reading. This module is that somebody, and it is the only place that
knows the full order of operations:

    1. agents   — probe the catalog, upsert the roster
    2. sessions — read each agent's own store, upsert session metadata
    3. repos    — discover git trees, upsert branch/commit state
    4. vault    — index the Obsidian notes

Each phase is independently guarded, so a single unreadable store degrades one
panel rather than breaking the page. ``stages`` lets a caller run a subset, which
matters because phase 2 is the slow one on a 1.5 GB database.
"""

from __future__ import annotations

import threading
import time
from typing import Iterable

from core.config import config
from core.db import get_db
from core.log import get_logger

log = get_logger("lifeos.sync")

__all__ = ["sync", "sync_async", "full_sync", "ScanState", "state"]


class ScanState:
    """Shared, thread-safe progress record so the UI can show a live scan."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.running = False
        self.stage = "idle"
        self.progress = 0.0
        self.message = ""
        self.started_at: float | None = None
        self.finished_at: float | None = None
        self.error: str | None = None
        self.last_result: dict = {}

    def begin(self) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running = True
            self.stage = "mulai"
            self.progress = 0.0
            self.error = None
            self.started_at = time.time()
            self.finished_at = None
            return True

    def step(self, stage: str, progress: float, message: str = "") -> None:
        with self._lock:
            self.stage = stage
            self.progress = max(0.0, min(1.0, progress))
            if message:
                self.message = message

    def end(self, result: dict | None = None, error: str | None = None) -> None:
        with self._lock:
            self.running = False
            self.stage = "selesai" if not error else "gagal"
            self.progress = 1.0 if not error else self.progress
            self.finished_at = time.time()
            self.error = error
            if result:
                self.last_result = result

    def snapshot(self) -> dict:
        with self._lock:
            elapsed = None
            if self.started_at:
                end = self.finished_at or time.time()
                elapsed = round(end - self.started_at, 1)
            return {
                "running": self.running,
                "stage": self.stage,
                "progress": round(self.progress, 3),
                "message": self.message,
                "elapsed_sec": elapsed,
                "error": self.error,
                "last_result": self.last_result,
            }


state = ScanState()


def _sync_agents(limit_sessions: int) -> dict:
    from agents.detect import detect_all
    from agents.sessions import read_agent_sessions

    state.step("agent", 0.05, "memindai katalog agent…")
    known, auto = detect_all(include_auto=True, deep=False)
    records = known + auto
    for rec in records:
        get_db().upsert_agent(rec)
    state.step("agent", 0.35, f"{len(records)} entri agent")

    state.step("sesi", 0.4, "membaca riwayat sesi…")
    sessions: list[dict] = []
    per_agent = 40
    installed = [r for r in records if r.get("installed")]
    for index, rec in enumerate(installed, 1):
        try:
            read = read_agent_sessions(rec["agent_id"], per_agent)
        except Exception as exc:
            log.warn("gagal baca sesi %s: %s", rec["agent_id"], exc)
            continue
        sessions.extend(r.to_row() for r in read)
        if rec["agent_id"] == "opencode":
            # Counting the real session count here is cheaper than doing it twice.
            try:
                total = _count_opencode_sessions()
                if total >= 0:
                    get_db().execute(
                        "UPDATE agents SET sessions=? WHERE agent_id='opencode'",
                        (total,),
                    )
            except Exception as exc:
                log.warn("hitung sesi opencode gagal: %s", exc)
        state.step(
            "sesi",
            0.4 + 0.45 * index / max(1, len(installed)),
            f"membaca sesi {rec['name']}…",
        )

    get_db().upsert_sessions(sessions)
    return {"agents": len(records), "installed": len(installed), "sessions": len(sessions)}


def _count_opencode_sessions() -> int:
    from agents.registry import SPECS_BY_ID, expand

    spec = SPECS_BY_ID.get("opencode")
    if spec is None or not spec.sessions:
        return -1
    path = expand(spec.sessions[0].path)
    import sqlite3

    if not path.is_file():
        return -1
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        return int(conn.execute("SELECT COUNT(*) FROM session_v2").fetchone()[0])
    except sqlite3.Error:
        return -1
    finally:
        conn.close()


def _sync_repos(deep: bool) -> dict:
    from modules import repos as repos_mod

    state.step("repo", 0.88, "memindai repository git…")
    result = repos_mod.scan(persist=True, deep=deep)
    return {"repos": result["count"], "elapsed": result["elapsed_sec"]}


def _sync_vault() -> dict:
    from core.vault import get_vault

    state.step("vault", 0.95, "mengindeks catatan Obsidian…")
    rows = get_vault().index()
    get_db().upsert_notes(rows)
    return {"notes": len(rows)}


def sync(stages: Iterable[str] = ("agents", "repos", "vault"), deep: bool = False) -> dict:
    """Run the requested stages. Returns a summary; never raises."""
    if not state.begin():
        return {"skipped": True, "reason": "scan sudah berjalan"}

    stages = tuple(stages)
    summary: dict = {"stages": list(stages), "deep": deep}
    started = time.time()
    try:
        if "agents" in stages:
            summary.update(_sync_agents(0))
        if "repos" in stages:
            summary.update(_sync_repos(deep))
        if "vault" in stages:
            summary.update(_sync_vault())
        get_db().kv_set("last_sync", time.time())
        state.end(summary)
        summary["elapsed_sec"] = round(time.time() - started, 2)
        log.info("sinkronisasi selesai: %s", summary)
    except Exception as exc:
        log.exception("sinkronisasi gagal")
        state.end(summary, error=str(exc))
        summary["error"] = str(exc)
    return summary


def sync_async(stages: Iterable[str] = ("agents", "repos", "vault"), deep: bool = False) -> bool:
    """Kick off a scan in a daemon thread. Returns False if one is already running."""
    if not state.begin():
        return False
    state.end({"note": "see sync()"})
    state.running = False  # sync() re-claims the state
    threading.Thread(
        target=sync, args=(tuple(stages), deep), name="lifeos-sync", daemon=True
    ).start()
    return True


def full_sync(deep: bool = False) -> dict:
    return sync(("agents", "repos", "vault"), deep=deep)


if __name__ == "__main__":  # pragma: no cover
    import json

    from core.log import setup_logging

    setup_logging()
    result = full_sync(deep="--deep" in __import__("sys").argv)
    print(json.dumps(result, indent=2, ensure_ascii=False))
