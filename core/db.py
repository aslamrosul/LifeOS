"""
db.py — LifeOS's own SQLite state store.

The vault stays the human-readable source of truth; this database is the *index*.
Scanning twenty-odd agent stores takes seconds, and the dashboard needs answers in
milliseconds, so detection results, session metadata, tasks and the activity feed
are cached here and refreshed on a schedule.

Design
  * One connection, WAL mode, thread-safe via ``check_same_thread=False`` plus a
    re-entrant lock. Every public method is safe to call from the HTTP handler
    threads and the scheduler thread.
  * Schema is created and migrated idempotently on open.
  * Nothing here is authoritative for note *content*; only for structure.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

from .config import config
from .log import get_logger

log = get_logger("lifeos.db")

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS agents (
    agent_id     TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    family       TEXT,
    kind         TEXT,              -- ide | cli | extension | automation | platform
    vendor       TEXT,
    home_dir     TEXT,
    data_dir     TEXT,
    config_dir   TEXT,
    cli_path     TEXT,
    version      TEXT,
    installed    INTEGER DEFAULT 1,
    health       TEXT,              -- ok | degraded | missing | unknown
    sessions     INTEGER DEFAULT 0,
    last_active  REAL,
    detected_at  REAL,
    meta         TEXT DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_agents_family ON agents(family);

CREATE TABLE IF NOT EXISTS sessions (
    session_uid   TEXT PRIMARY KEY,  -- agent_id:external_id
    agent_id      TEXT NOT NULL,
    external_id   TEXT,
    title         TEXT,
    cwd           TEXT,
    model         TEXT,
    started_at    REAL,
    updated_at    REAL,
    messages      INTEGER DEFAULT 0,
    tokens_in     INTEGER DEFAULT 0,
    tokens_out    INTEGER DEFAULT 0,
    cost          REAL DEFAULT 0,
    archived      INTEGER DEFAULT 0,
    meta          TEXT DEFAULT '{}',
    indexed_at    REAL
);
CREATE INDEX IF NOT EXISTS idx_sessions_agent ON sessions(agent_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated_at DESC);

CREATE TABLE IF NOT EXISTS repos (
    path          TEXT PRIMARY KEY,
    name          TEXT,
    group_name    TEXT,
    vcs           TEXT,
    branch        TEXT,
    last_commit   TEXT,
    last_commit_at REAL,
    dirty_files   INTEGER DEFAULT 0,
    ahead         INTEGER DEFAULT 0,
    behind        INTEGER DEFAULT 0,
    detected_at   REAL,
    meta          TEXT DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_repos_activity ON repos(last_commit_at DESC);

CREATE TABLE IF NOT EXISTS tasks (
    task_uid      TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    notes         TEXT,
    kind          TEXT DEFAULT 'task',   -- task | reminder | ritual
    status        TEXT DEFAULT 'open',   -- open | doing | done | dropped
    priority      INTEGER DEFAULT 2,     -- 1 high .. 3 low
    due_at        REAL,
    rrule         TEXT,
    remind_at     REAL,
    reminded_at   REAL,
    repeat_count  INTEGER DEFAULT 0,
    tags          TEXT DEFAULT '[]',
    source        TEXT DEFAULT 'lifeos',
    project       TEXT,
    created_at    REAL,
    updated_at    REAL,
    completed_at  REAL,
    meta          TEXT DEFAULT '{}',
    note_path     TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(status, due_at);
CREATE INDEX IF NOT EXISTS idx_tasks_remind ON tasks(remind_at);

CREATE TABLE IF NOT EXISTS activity (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         REAL NOT NULL,
    agent_id   TEXT,
    source     TEXT,                  -- lifeos | telegram | cli | system | schedule
    kind       TEXT,                  -- session | commit | task | insight | scan | alert
    title      TEXT,
    detail     TEXT,
    project    TEXT,
    ref        TEXT,
    meta       TEXT DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_activity_ts ON activity(ts DESC);

CREATE TABLE IF NOT EXISTS notes (
    path        TEXT PRIMARY KEY,
    folder      TEXT,
    title       TEXT,
    created_at  REAL,
    updated_at  REAL,
    size        INTEGER,
    kind        TEXT,
    meta        TEXT DEFAULT '{}',
    indexed_at  REAL
);
CREATE INDEX IF NOT EXISTS idx_notes_folder ON notes(folder, updated_at DESC);

-- segmen jendela aktif (pencatat task di laptop): aplikasi + judul + rentang
CREATE TABLE IF NOT EXISTS focus (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    proc      TEXT NOT NULL,
    title     TEXT NOT NULL,
    start_at  REAL NOT NULL,
    end_at    REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_focus_start ON focus(start_at DESC);
CREATE INDEX IF NOT EXISTS idx_focus_span ON focus(start_at, end_at);
CREATE INDEX IF NOT EXISTS idx_focus_proc ON focus(proc, start_at DESC);

CREATE TABLE IF NOT EXISTS kv (
    key   TEXT PRIMARY KEY,
    value TEXT
);

-- --------------------------------------------------------------------------- LinkedIn
-- Pipeline konten LinkedIn (modules/linkedin.py): pola postingan orang
-- (struktur saja, bukan frasa), bank ide berbasis bukti repo, dan antrean
-- post dengan alur semi-otomatis: draft -> proposed -> scheduled -> published.
-- Kolom metrik bernilai NULL berarti DATA NOT PUBLICLY AVAILABLE — jangan
-- pernah diganti angka karangan.
CREATE TABLE IF NOT EXISTS li_patterns (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    url        TEXT,
    author     TEXT,
    text       TEXT NOT NULL,
    hook       TEXT,
    structure  TEXT DEFAULT '{}',   -- JSON: hook_type, paragraf, list, CTA, dsb
    source     TEXT DEFAULT 'manual',
    created_at REAL
);
CREATE INDEX IF NOT EXISTS idx_li_patterns_created ON li_patterns(created_at DESC);

CREATE TABLE IF NOT EXISTS li_ideas (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL,
    evidence   TEXT,                -- file/kalimat bukti di repo
    pillar     TEXT,                -- BUILDING | ENGINEERING | SECURITY | BEHIND
    audience   TEXT,
    format     TEXT,                -- text | carousel | video | diagram
    value      TEXT,                -- LOW | MEDIUM | HIGH | VERY HIGH
    status     TEXT DEFAULT 'new',  -- new | used
    created_at REAL
);
CREATE INDEX IF NOT EXISTS idx_li_ideas_status ON li_ideas(status, id);

CREATE TABLE IF NOT EXISTS li_posts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    title        TEXT NOT NULL,
    body         TEXT DEFAULT '',
    hooks        TEXT DEFAULT '[]', -- JSON [hookA, hookB, hookC]
    pillar       TEXT DEFAULT '',
    audience     TEXT DEFAULT '',
    format       TEXT DEFAULT '',
    visual       TEXT DEFAULT '',
    cta          TEXT DEFAULT '',
    hashtags     TEXT DEFAULT '',
    evidence     TEXT DEFAULT '',
    pattern_id   INTEGER,
    idea_id      INTEGER,
    status       TEXT DEFAULT 'draft',
      -- draft | proposed | approved | scheduled | published | rejected
    scheduled_at REAL,
    published_at REAL,
    post_url     TEXT,
    impressions  INTEGER,           -- NULL = DATA NOT PUBLICLY AVAILABLE
    reactions    INTEGER,
    comments     INTEGER,
    reposts      INTEGER,
    profile_views INTEGER,
    link_clicks  INTEGER,
    created_at   REAL,
    updated_at   REAL
);
CREATE INDEX IF NOT EXISTS idx_li_posts_status ON li_posts(status, scheduled_at);
"""


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else config.db_path
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self.open()

    # -- lifecycle ------------------------------------------------------- #
    def open(self) -> None:
        with self._lock:
            if self._conn is not None:
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                str(self.path), check_same_thread=False, timeout=15.0
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.executescript(SCHEMA)
            conn.execute(
                "INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)",
                (str(SCHEMA_VERSION),),
            )
            conn.commit()
            self._conn = conn
            log.debug("db terbuka: %s", self.path)

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                finally:
                    self._conn = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self.open()
        assert self._conn is not None
        return self._conn

    # -- primitives ------------------------------------------------------ #
    def execute(self, sql: str, params: Any = ()) -> sqlite3.Cursor:
        """Run one statement.

        ``params`` may be a mapping (for ``:name`` placeholders) or a sequence.
        Converting a mapping with ``tuple()`` is a trap: it yields the *keys*, so
        SQLite would happily store column names as their own values instead of
        raising. Named placeholders therefore get the mapping passed through.
        """
        with self._lock:
            bound = params if isinstance(params, dict) else tuple(params)
            cur = self.conn.execute(sql, bound)
            self.conn.commit()
            return cur

    def executemany(self, sql: str, rows: Iterable[Any]) -> int:
        if isinstance(rows, dict):
            # A single mapping is a valid one-row batch.
            rows = [rows]
        prepared = [
            r if isinstance(r, (dict, list)) else tuple(r) for r in rows
        ]
        with self._lock:
            cur = self.conn.executemany(sql, prepared)
            self.conn.commit()
            return cur.rowcount

    def query(self, sql: str, params: Any = ()) -> list[dict]:
        with self._lock:
            cur = self.conn.execute(sql, params if isinstance(params, dict) else tuple(params))
            return [_row_to_dict(r) for r in cur.fetchall()]

    def query_one(self, sql: str, params: Any = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: Iterable[Any] = (), default: Any = None) -> Any:
        row = self.query_one(sql, params)
        if not row:
            return default
        value = next(iter(row.values()), default)
        return default if value is None else value

    # -- kv -------------------------------------------------------------- #
    def kv_get(self, key: str, default: Any = None) -> Any:
        raw = self.scalar("SELECT value FROM kv WHERE key=?", (key,))
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return raw

    def kv_set(self, key: str, value: Any) -> None:
        self.execute(
            "INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)",
            (key, json.dumps(value, ensure_ascii=False, default=str)),
        )

    # -- agents ---------------------------------------------------------- #
    def upsert_agent(self, rec: dict) -> None:
        payload = {
            "agent_id": rec["agent_id"],
            "name": rec.get("name", rec["agent_id"]),
            "family": rec.get("family"),
            "kind": rec.get("kind"),
            "vendor": rec.get("vendor"),
            "home_dir": rec.get("home_dir"),
            "data_dir": rec.get("data_dir"),
            "config_dir": rec.get("config_dir"),
            "cli_path": rec.get("cli_path"),
            "version": rec.get("version"),
            "installed": 1 if rec.get("installed", True) else 0,
            "health": rec.get("health", "unknown"),
            "sessions": int(rec.get("sessions", 0) or 0),
            "last_active": rec.get("last_active"),
            "detected_at": time.time(),
            "meta": json.dumps(rec.get("meta", {}), ensure_ascii=False, default=str),
        }
        self.execute(
            """
            INSERT INTO agents(agent_id,name,family,kind,vendor,home_dir,data_dir,
                               config_dir,cli_path,version,installed,health,sessions,
                               last_active,detected_at,meta)
            VALUES(:agent_id,:name,:family,:kind,:vendor,:home_dir,:data_dir,
                   :config_dir,:cli_path,:version,:installed,:health,:sessions,
                   :last_active,:detected_at,:meta)
            ON CONFLICT(agent_id) DO UPDATE SET
                name=excluded.name, family=excluded.family, kind=excluded.kind,
                vendor=excluded.vendor, home_dir=excluded.home_dir,
                data_dir=excluded.data_dir, config_dir=excluded.config_dir,
                cli_path=excluded.cli_path, version=excluded.version,
                installed=excluded.installed, health=excluded.health,
                sessions=excluded.sessions, last_active=excluded.last_active,
                detected_at=excluded.detected_at, meta=excluded.meta
            """,
            payload,
        )

    def list_agents(self, installed_only: bool = False) -> list[dict]:
        sql = "SELECT * FROM agents"
        if installed_only:
            sql += " WHERE installed=1"
        sql += " ORDER BY installed DESC, family, name"
        rows = self.query(sql)
        for row in rows:
            row["meta"] = _load_json(row.get("meta"), {})
        return rows

    # -- sessions -------------------------------------------------------- #
    def upsert_sessions(self, rows: list[dict]) -> int:
        if not rows:
            return 0
        payload = []
        now = time.time()
        for rec in rows:
            payload.append(
                (
                    rec["session_uid"],
                    rec["agent_id"],
                    rec.get("external_id"),
                    rec.get("title"),
                    rec.get("cwd"),
                    rec.get("model"),
                    rec.get("started_at"),
                    rec.get("updated_at"),
                    int(rec.get("messages", 0) or 0),
                    int(rec.get("tokens_in", 0) or 0),
                    int(rec.get("tokens_out", 0) or 0),
                    float(rec.get("cost", 0) or 0),
                    1 if rec.get("archived") else 0,
                    json.dumps(rec.get("meta", {}), ensure_ascii=False, default=str),
                    now,
                )
            )
        return self.executemany(
            """
            INSERT INTO sessions(session_uid,agent_id,external_id,title,cwd,model,
                started_at,updated_at,messages,tokens_in,tokens_out,cost,archived,
                meta,indexed_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(session_uid) DO UPDATE SET
                title=excluded.title, cwd=excluded.cwd, model=excluded.model,
                started_at=excluded.started_at, updated_at=excluded.updated_at,
                messages=excluded.messages, tokens_in=excluded.tokens_in,
                tokens_out=excluded.tokens_out, cost=excluded.cost,
                archived=excluded.archived, meta=excluded.meta,
                indexed_at=excluded.indexed_at
            """,
            payload,
        )

    def recent_sessions(self, limit: int = 50, agent_id: str | None = None) -> list[dict]:
        if agent_id:
            return self.query(
                "SELECT * FROM sessions WHERE agent_id=? "
                "ORDER BY COALESCE(updated_at,0) DESC LIMIT ?",
                (agent_id, limit),
            )
        return self.query(
            "SELECT * FROM sessions ORDER BY COALESCE(updated_at,0) DESC LIMIT ?", (limit,)
        )

    # -- repos ----------------------------------------------------------- #
    def upsert_repos(self, rows: list[dict]) -> int:
        if not rows:
            return 0
        payload = [
            (
                r["path"],
                r.get("name"),
                r.get("group_name"),
                r.get("vcs"),
                r.get("branch"),
                r.get("last_commit"),
                r.get("last_commit_at"),
                int(r.get("dirty_files", 0) or 0),
                int(r.get("ahead", 0) or 0),
                int(r.get("behind", 0) or 0),
                time.time(),
                json.dumps(r.get("meta", {}), ensure_ascii=False, default=str),
            )
            for r in rows
        ]
        return self.executemany(
            """
            INSERT INTO repos(path,name,group_name,vcs,branch,last_commit,
                last_commit_at,dirty_files,ahead,behind,detected_at,meta)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(path) DO UPDATE SET
                name=excluded.name, group_name=excluded.group_name, vcs=excluded.vcs,
                branch=excluded.branch, last_commit=excluded.last_commit,
                last_commit_at=excluded.last_commit_at,
                dirty_files=excluded.dirty_files, ahead=excluded.ahead,
                behind=excluded.behind, detected_at=excluded.detected_at,
                meta=excluded.meta
            """,
            payload,
        )

    def list_repos(self, limit: int = 200) -> list[dict]:
        rows = self.query(
            "SELECT * FROM repos ORDER BY COALESCE(last_commit_at,0) DESC LIMIT ?",
            (limit,),
        )
        for row in rows:
            row["meta"] = _load_json(row.get("meta"), {})
        return rows

    # -- tasks ----------------------------------------------------------- #
    def upsert_task(self, rec: dict) -> None:
        now = time.time()
        existing = self.query_one(
            "SELECT * FROM tasks WHERE task_uid=?", (rec["task_uid"],)
        )
        created = (existing or {}).get("created_at") or now
        payload = {
            "task_uid": rec["task_uid"],
            "title": rec["title"],
            "notes": rec.get("notes"),
            "kind": rec.get("kind", "task"),
            "status": rec.get("status", (existing or {}).get("status", "open")),
            "priority": int(rec.get("priority", (existing or {}).get("priority", 2)) or 2),
            "due_at": rec.get("due_at"),
            "rrule": rec.get("rrule"),
            "remind_at": rec.get("remind_at"),
            "reminded_at": rec.get("reminded_at"),
            "repeat_count": int(rec.get("repeat_count", (existing or {}).get("repeat_count", 0)) or 0),
            "tags": json.dumps(rec.get("tags", []) or [], ensure_ascii=False),
            "source": rec.get("source", "lifeos"),
            "project": rec.get("project"),
            "created_at": created,
            "updated_at": now,
            "completed_at": rec.get("completed_at"),
            "meta": json.dumps(rec.get("meta", {}), ensure_ascii=False, default=str),
            "note_path": rec.get("note_path"),
        }
        self.execute(
            """
            INSERT INTO tasks(task_uid,title,notes,kind,status,priority,due_at,rrule,
                remind_at,reminded_at,repeat_count,tags,source,project,created_at,
                updated_at,completed_at,meta,note_path)
            VALUES(:task_uid,:title,:notes,:kind,:status,:priority,:due_at,:rrule,
                :remind_at,:reminded_at,:repeat_count,:tags,:source,:project,:created_at,
                :updated_at,:completed_at,:meta,:note_path)
            ON CONFLICT(task_uid) DO UPDATE SET
                title=excluded.title, notes=excluded.notes, kind=excluded.kind,
                status=excluded.status, priority=excluded.priority, due_at=excluded.due_at,
                rrule=excluded.rrule, remind_at=excluded.remind_at,
                reminded_at=excluded.reminded_at, repeat_count=excluded.repeat_count,
                tags=excluded.tags, source=excluded.source, project=excluded.project,
                updated_at=excluded.updated_at, completed_at=excluded.completed_at,
                meta=excluded.meta, note_path=excluded.note_path
            """,
            payload,
        )

    def list_tasks(
        self,
        status: str | None = "open",
        limit: int = 200,
        include_done: bool = False,
    ) -> list[dict]:
        clauses: list[str] = []
        params: list[Any] = []
        if status and status != "all":
            if include_done and status == "open":
                clauses.append("status IN ('open','doing')")
            else:
                clauses.append("status=?")
                params.append(status)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(limit)
        rows = self.query(
            f"SELECT * FROM tasks {where} ORDER BY "
            f"COALESCE(due_at, 1e18) ASC, priority ASC, updated_at DESC LIMIT ?",
            params,
        )
        for row in rows:
            row["tags"] = _load_json(row.get("tags"), [])
            row["meta"] = _load_json(row.get("meta"), {})
        return rows

    def get_task(self, task_uid: str) -> dict | None:
        row = self.query_one("SELECT * FROM tasks WHERE task_uid=?", (task_uid,))
        if row:
            row["tags"] = _load_json(row.get("tags"), [])
            row["meta"] = _load_json(row.get("meta"), {})
        return row

    def delete_task(self, task_uid: str) -> None:
        self.execute("DELETE FROM tasks WHERE task_uid=?", (task_uid,))

    def due_reminders(self, now: float | None = None) -> list[dict]:
        now = now if now is not None else time.time()
        rows = self.query(
            "SELECT * FROM tasks WHERE status IN ('open','doing') "
            "AND remind_at IS NOT NULL AND remind_at <= ? "
            "AND (reminded_at IS NULL OR reminded_at < ?) "
            "ORDER BY remind_at ASC",
            (now, now - 300),
        )
        for row in rows:
            row["tags"] = _load_json(row.get("tags"), [])
        return rows

    # -- activity -------------------------------------------------------- #
    def add_activity(
        self,
        kind: str,
        title: str,
        *,
        ts: float | None = None,
        agent_id: str | None = None,
        source: str = "lifeos",
        detail: str | None = None,
        project: str | None = None,
        ref: str | None = None,
        meta: dict | None = None,
    ) -> int:
        cur = self.execute(
            "INSERT INTO activity(ts,agent_id,source,kind,title,detail,project,ref,meta) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                ts if ts is not None else time.time(),
                agent_id,
                source,
                kind,
                title,
                detail,
                project,
                ref,
                json.dumps(meta or {}, ensure_ascii=False, default=str),
            ),
        )
        return int(cur.lastrowid or 0)

    def list_activity(self, limit: int = 60, kind: str | None = None) -> list[dict]:
        if kind:
            return self.query(
                "SELECT * FROM activity WHERE kind=? ORDER BY ts DESC LIMIT ?",
                (kind, limit),
            )
        return self.query("SELECT * FROM activity ORDER BY ts DESC LIMIT ?", (limit,))

    # -- notes ----------------------------------------------------------- #
    def upsert_notes(self, rows: list[dict]) -> int:
        if not rows:
            return 0
        payload = [
            (
                r["path"],
                r.get("folder"),
                r.get("title"),
                r.get("created_at"),
                r.get("updated_at"),
                int(r.get("size", 0) or 0),
                r.get("kind"),
                json.dumps(r.get("meta", {}), ensure_ascii=False, default=str),
                time.time(),
            )
            for r in rows
        ]
        return self.executemany(
            """
            INSERT INTO notes(path,folder,title,created_at,updated_at,size,kind,meta,indexed_at)
            VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(path) DO UPDATE SET
                folder=excluded.folder, title=excluded.title,
                created_at=excluded.created_at, updated_at=excluded.updated_at,
                size=excluded.size, kind=excluded.kind, meta=excluded.meta,
                indexed_at=excluded.indexed_at
            """,
            payload,
        )

    def list_notes(self, folder: str | None = None, limit: int = 100) -> list[dict]:
        if folder:
            return self.query(
                "SELECT * FROM notes WHERE folder=? ORDER BY updated_at DESC LIMIT ?",
                (folder, limit),
            )
        return self.query("SELECT * FROM notes ORDER BY updated_at DESC LIMIT ?", (limit,))

    def note_counts(self) -> dict[str, int]:
        rows = self.query(
            "SELECT folder, COUNT(*) AS n FROM notes GROUP BY folder ORDER BY n DESC"
        )
        return {str(r["folder"]): int(r["n"]) for r in rows if r["folder"]}

    def prune(self, keep_activity: int = 5000) -> None:
        self.execute(
            "DELETE FROM activity WHERE id NOT IN "
            "(SELECT id FROM activity ORDER BY ts DESC LIMIT ?)",
            (keep_activity,),
        )

    def vacuum(self) -> None:
        with self._lock:
            self.conn.execute("VACUUM")


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {key: row[key] for key in row.keys()}


def _load_json(raw: Any, default: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


_db: Database | None = None
_db_lock = threading.Lock()


def get_db() -> Database:
    """Process-wide singleton."""
    global _db
    with _db_lock:
        if _db is None:
            _db = Database()
        return _db
