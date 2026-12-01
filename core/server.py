"""
server.py — the local HTTP API and static host for the LifeOS dashboard.

Stdlib ``http.server`` in a thread. Design decisions that matter on a laptop
with 15 GB of RAM and a spinning disk:

  * **Threading, not async.** The work is I/O on local SQLite plus short git
    calls. Threads are simpler and a peak of a few connections costs nothing.
  * **A tiny router** instead of a framework. The API surface is about twenty
    routes; a dependency would cost more than it saves.
  * **Every handler is time-bounded.** Nothing in a request may trigger a full
    scan; scans run in the background and the client polls ``/api/scan``.
  * **Loopback only.** Binds to 127.0.0.1 and refuses requests whose Host
    header is not local, so a page on the open internet cannot reach it through
    a DNS-rebinding trick.
"""

from __future__ import annotations

import hmac
import json
import mimetypes
import re
import secrets
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from core.compat import PLATFORM_NAME, is_private_host, local_lan_ips
from core.config import APP_VERSION, config
from core.db import get_db
from core.log import get_logger
from core.vault import get_vault, wib

log = get_logger("lifeos.server")

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"

Handler = Callable[["ApiRequest"], Any]


class ApiRequest:
    """Parsed request handed to each route."""

    def __init__(self, handler: "LifeOSHandler", method: str, path: str, query: dict, body: dict):
        self.handler = handler
        self.method = method
        self.path = path
        self.query = query
        self.body = body
        self._vault = get_vault()

    # Convenience accessors used by routes.
    def q(self, key: str, default: Any = None) -> Any:
        value = self.query.get(key)
        return default if value in (None, "") else value

    def q_int(self, key: str, default: int) -> int:
        try:
            return int(self.q(key, default))
        except (TypeError, ValueError):
            return default

    def b(self, key: str, default: Any = None) -> Any:
        value = self.body.get(key)
        return default if value in (None, "") else value

    @property
    def vault(self):
        return self._vault


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
ROUTES: dict[tuple[str, str], Handler] = {}


def route(method: str, pattern: str):
    """Register a handler. ``{name}`` segments become keyword arguments."""

    regex = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern)

    def decorator(func: Handler) -> Handler:
        ROUTES[(method, re.compile(f"^{regex}$"))] = func
        return func

    return decorator


# ------------------------------ overview ----------------------------------- #
@route("GET", "/api/status")
def _status(req: ApiRequest) -> dict:
    from agents.detect import detect_drives
    from modules.digest import today_stats
    from modules.insights import streak

    db = get_db()
    stats = today_stats()
    agents = db.list_agents()
    installed = [a for a in agents if a.get("installed")]
    repos = db.list_repos(limit=500)

    return {
        "app": config.get("app"),
        "now": wib().isoformat(),
        "vault": {
            "root": str(req.vault.root),
            "exists": req.vault.exists,
            "counts": db.note_counts(),
        },
        "agents": {
            "total": len(agents),
            "installed": len(installed),
            "missing": len(agents) - len(installed),
            "by_kind": _tally(a.get("kind", "?") for a in installed),
            "by_family": _tally(a.get("family", "?") for a in installed),
        },
        "repos": {
            "total": len(repos),
            "dirty": len([r for r in repos if r.get("dirty_files")]),
        },
        "sessions": {
            "indexed": len(db.recent_sessions(limit=100000)),
            "today": stats["sessions_today"],
            "agents_active": stats["agents_active"],
        },
        "tasks": {
            "open": stats["tasks_open"],
            "overdue": stats["tasks_overdue"],
            "done_today": stats["tasks_done"],
        },
        "insights": {"today": stats["insights_today"], "streak": streak()},
        "logbook": stats["logbook"],
        "drives": detect_drives(),
        "telegram": _telegram_status(),
        "last_sync": db.kv_get("last_sync"),
    }


def _telegram_status() -> dict:
    from notify.telegram import get_bot

    bot = get_bot()
    return {
        "configured": bot.configured,
        "chat_id": bot.chat_id or None,
        "has_token": bool(bot.token),
        "instructions": "" if bot.configured else bot.setup_instructions(),
    }


def _tally(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for value in values:
        key = str(value or "?")
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


# --------------------------------- agents ----------------------------------- #
@route("GET", "/api/agents")
def _agents(req: ApiRequest) -> dict:
    from agents.registry import FAMILY_META

    records = get_db().list_agents()
    include_missing = str(req.q("include", "1")).lower() in ("1", "true", "yes")
    if not include_missing:
        records = [r for r in records if r.get("installed")]

    for rec in records:
        meta = FAMILY_META.get(rec.get("family", ""), FAMILY_META["misc"])
        rec["family_label"] = meta["label"]
        rec["accent"] = meta["accent"]
        rec["blurb"] = meta["blurb"]
    return {"agents": records, "count": len(records)}


@route("GET", "/api/agents/{agent_id}/sessions")
def _agent_sessions(req: ApiRequest, agent_id: str) -> dict:
    from agents import sessions as session_reader

    limit = req.q_int("limit", 40)
    records = session_reader.read_agent_sessions(agent_id, limit)
    return {
        "agent_id": agent_id,
        "sessions": [r.to_row() for r in records],
        "count": len(records),
        "source": "live",
    }


@route("GET", "/api/sessions")
def _sessions(req: ApiRequest) -> dict:
    limit = req.q_int("limit", 40)
    agent_id = req.q("agent")
    return {
        "sessions": get_db().recent_sessions(limit=limit, agent_id=agent_id),
        "count": limit,
    }


# ---------------------------------- repos ----------------------------------- #
@route("GET", "/api/repos")
def _repos(req: ApiRequest) -> dict:
    from modules.repos import summary

    limit = req.q_int("limit", 200)
    records = get_db().list_repos(limit=limit)
    return {"repos": records, "summary": summary(records)}


@route("GET", "/api/repos/{name}/log")
def _repo_log(req: ApiRequest, name: str) -> dict:
    from modules.repos import git

    rows = get_db().list_repos(limit=500)
    match = next((r for r in rows if r["name"] == name), None)
    if not match:
        return {"error": f"repo '{name}' tidak ditemukan", "commits": []}
    code, out = git(
        ["log", "-15", "--format=%h%x1f%at%x1f%an%x1f%s"], Path(match["path"])
    )
    commits = []
    if code == 0:
        for line in out.splitlines():
            parts = line.split("\x1f")
            if len(parts) >= 4:
                commits.append(
                    {
                        "sha": parts[0],
                        "at": float(parts[1]) if parts[1].replace(".", "", 1).isdigit() else None,
                        "author": parts[2],
                        "subject": parts[3],
                    }
                )
    return {"repo": match, "commits": commits}


# ---------------------------------- notes ----------------------------------- #
@route("GET", "/api/notes")
def _notes(req: ApiRequest) -> dict:
    folder = req.q("folder")
    limit = req.q_int("limit", 100)
    return {"notes": get_db().list_notes(folder, limit), "counts": get_db().note_counts()}


@route("GET", "/api/note")
def _note(req: ApiRequest) -> dict:
    path = req.q("path", "")
    target = req.vault.root / path
    if not target.is_file() or not str(target.resolve()).startswith(
        str(req.vault.root.resolve())
    ):
        return {"error": "catatan tidak ditemukan"}
    meta, body = req.vault.read(target)
    return {"path": path, "meta": meta, "body": body}


@route("GET", "/api/search")
def _search(req: ApiRequest) -> dict:
    term = str(req.q("q", "")).strip()
    if not term:
        return {"results": []}
    return {"term": term, "results": req.vault.search(term, req.q_int("limit", 40))}


@route("GET", "/api/days")
def _days(req: ApiRequest) -> dict:
    """Daftar tanggal daily note + isi satu tanggal (riwayat harian)."""
    from core.vault import wib

    folder = req.vault.folder("daily")
    files = sorted(folder.glob("*.md"), reverse=True)
    days = [{"date": f.stem, "path": str(f.relative_to(req.vault.root)),
             "size": f.stat().st_size} for f in files]
    want = str(req.q("date", "")).strip()
    body = ""
    if want:
        # hanya nama tanggal YYYY-MM-DD — path traversal tak mungkin
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", want):
            return {"error": "format tanggal harus YYYY-MM-DD", "_http": 400}
        target = folder / f"{want}.md"
        if target.is_file():
            body = req.vault.read_raw(target)
        else:
            return {"days": days, "date": want, "body": "",
                    "exists": False, "today": wib().date().isoformat()}
    return {"days": days, "date": want, "body": body,
            "exists": bool(body), "today": wib().date().isoformat()}


@route("GET", "/api/insights")
def _insights(req: ApiRequest) -> dict:
    from modules.insights import counts_by_tag, list_insights, platform_split, streak

    return {
        "insights": list_insights(req.q_int("limit", 50), req.q("tag")),
        "tags": counts_by_tag(),
        "platforms": platform_split(),
        "streak": streak(),
    }


@route("POST", "/api/insight")
def _create_insight(req: ApiRequest) -> dict:
    from modules import insights

    text = str(req.b("text", "")).strip()
    if not text:
        return {"error": "teks insight kosong", "_http": 400}
    return insights.capture(
        text,
        title=str(req.b("title", "")),
        url=str(req.b("url", "")),
        source=str(req.b("source", "dashboard")),
        tags=req.b("tags", []) or [],
        project=str(req.b("project", "umum")),
        body=str(req.b("body", "")),
    )


@route("POST", "/api/upload")
def _upload(req: ApiRequest) -> dict:
    """Terima file (paste Ctrl+V / drag-drop dashboard, asisten desktop).

    Body JSON: ``{filename, data (base64), text?, title?, tags?, project?}``.
    Biner masuk ``90_Assets`` via ``vault.save_asset``; teks menyertainya
    dicatat sebagai insight dengan embed ``![[nama-berkas]]`` supaya langsung
    tampil di Obsidian. Batas body 2 MB sudah dijaga dispatcher.
    """
    import base64

    from modules import insights

    filename = str(req.b("filename", "")).strip()
    encoded = str(req.b("data", "")).strip()
    if not filename or not encoded:
        return {"error": "butuh filename + data base64", "_http": 400}
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error):
        return {"error": "data bukan base64 valid", "_http": 400}
    try:
        saved = req.vault.save_asset(raw, filename)
    except ValueError as exc:
        return {"error": str(exc), "_http": 400}
    text = str(req.b("text", "")).strip()
    record = insights.capture(
        f"{text}\n\n![[{saved.name}]]".strip() or f"![[{saved.name}]]",
        title=str(req.b("title", "")) or saved.stem,
        source="dashboard",
        tags=req.b("tags", []) or [],
        project=str(req.b("project", "umum")),
    )
    return {"asset": saved.name, "size": len(raw), **record}


@route("POST", "/api/chat")
def _chat(req: ApiRequest) -> dict:
    """Kirim chat dari dashboard. Masuk riwayat bersama seperti Telegram
    dan asisten (channel='dashboard'), jawabannya dari otak yang sama."""
    from notify import brain

    text = str(req.b("text", "")).strip()
    if not text:
        return {"error": "teks chat kosong", "_http": 400}
    return {"answer": brain.chat(text, channel="dashboard")}


# ---------------------------------- tasks ----------------------------------- #
@route("GET", "/api/tasks")
def _tasks(req: ApiRequest) -> dict:
    from modules.tasks import overdue, upcoming

    status = str(req.q("status", "open"))
    rows = get_db().list_tasks(status=status, limit=req.q_int("limit", 100), include_done=True)
    return {
        "tasks": rows,
        "overdue": [t["task_uid"] for t in overdue()],
        "upcoming": [t["task_uid"] for t in upcoming(req.q_int("days", 7))],
    }


@route("POST", "/api/task")
def _create_task(req: ApiRequest) -> dict:
    from modules.tasks import add

    title = str(req.b("title", "")).strip()
    if not title:
        return {"error": "judul tugas kosong", "_http": 400}
    record = add(
        title,
        notes=str(req.b("notes", "")),
        when=str(req.b("when", "")),
        due_at=req.b("due_at"),
        rrule=str(req.b("rrule", "")),
        kind=str(req.b("kind", "task")),
        priority=int(req.b("priority", 2) or 2),
        tags=req.b("tags", []) or [],
        project=str(req.b("project", "")),
        source="dashboard",
    )
    return {"task": record}


@route("POST", "/api/task/{task_uid}/done")
def _done_task(req: ApiRequest, task_uid: str) -> dict:
    from modules.tasks import complete

    record = complete(task_uid)
    if not record:
        return {"error": "tugas tidak ditemukan", "_http": 404}
    return {"task": record}


@route("POST", "/api/task/{task_uid}/drop")
def _drop_task(req: ApiRequest, task_uid: str) -> dict:
    from modules.tasks import drop

    return {"ok": drop(task_uid)}


# --------------------------------- logbook ---------------------------------- #
@route("GET", "/api/logbook")
def _logbook(req: ApiRequest) -> dict:
    from modules.logbook import status

    now = wib()
    return {
        "status": status(req.q_int("year", now.year) or now.year, req.q_int("month", now.month) or now.month),
        "tasks": [t for t in get_db().list_tasks("open", limit=200) if t.get("project") == "logbook"],
    }


@route("GET", "/api/logbook/wa")
def _logbook_wa(req: ApiRequest) -> dict:
    from modules.logbook import WA_TEMPLATES, wa_message

    kind = str(req.q("kind", "minta_ttd"))
    now = wib()
    try:
        message = wa_message(
            kind,
            nama=str(req.q("nama", "")),
            nim=str(req.q("nim", "")),
            pembimbing=str(req.q("pembimbing", "")),
            year=req.q_int("year", now.year),
            month=req.q_int("month", now.month),
            topik=str(req.q("topik", "magang")),
            durasi=str(req.q("durasi", "20")),
        )
    except KeyError:
        return {"error": f"templat '{kind}' tidak dikenal", "_http": 404}
    return {"kind": kind, "message": message, "templates": sorted(WA_TEMPLATES)}


@route("POST", "/api/logbook/pdf")
def _logbook_pdf(req: ApiRequest) -> dict:
    from modules.logbook import pdf

    now = wib()
    return pdf(
        req.q_int("year", now.year) or now.year,
        req.q_int("month", now.month) or now.month,
        nama=str(req.b("nama", "")),
        nim=str(req.b("nim", "")),
        pembimbing=str(req.b("pembimbing", "")),
    )


@route("POST", "/api/logbook/plan")
def _logbook_plan(req: ApiRequest) -> dict:
    from modules.logbook import build_plan

    now = wib()
    created = build_plan(
        req.q_int("year", now.year) or now.year, req.q_int("month", now.month) or now.month
    )
    return {"created": len(created), "tasks": created}


# -------------------------------- linkedin ---------------------------------- #
@route("GET", "/api/linkedin")
def _linkedin(req: ApiRequest) -> dict:
    """Ringkasan panel LinkedIn: status, antrean post, bank ide, pola."""
    from modules.linkedin import list_ideas, list_patterns, list_posts, status_summary

    return {
        "status": status_summary(),
        "posts": list_posts(status=str(req.q("status", "all")),
                            limit=max(1, req.q_int("limit", 50))),
        "ideas": list_ideas(status=str(req.q("ideas", "new")),
                            limit=max(1, req.q_int("ideas_limit", 20))),
        "patterns": list_patterns(limit=max(1, req.q_int("patterns_limit", 10))),
    }


@route("POST", "/api/linkedin/propose")
def _linkedin_propose(req: ApiRequest) -> dict:
    from modules.linkedin import propose

    try:
        picked = propose(count=max(1, int(req.b("count", 2) or 2)),
                         notify=bool(req.b("notify", True)))
    except ValueError as exc:
        return {"error": str(exc), "_http": 400}
    return {"posts": picked}


@route("POST", "/api/linkedin/{post_id}/approve")
def _linkedin_approve(req: ApiRequest, post_id: str) -> dict:
    from modules.linkedin import approve

    try:
        return {"post": approve(int(post_id))}
    except ValueError as exc:
        return {"error": str(exc), "_http": 400}


@route("POST", "/api/linkedin/{post_id}/reject")
def _linkedin_reject(req: ApiRequest, post_id: str) -> dict:
    from modules.linkedin import reject

    try:
        return {"post": reject(int(post_id))}
    except ValueError as exc:
        return {"error": str(exc), "_http": 400}


@route("POST", "/api/linkedin/{post_id}/schedule")
def _linkedin_schedule(req: ApiRequest, post_id: str) -> dict:
    from modules.linkedin import schedule

    when = str(req.b("when", "")).strip()
    if not when:
        return {"error": "waktu kosong", "_http": 400}
    try:
        return {"post": schedule(int(post_id), when)}
    except ValueError as exc:
        return {"error": str(exc), "_http": 400}


@route("POST", "/api/linkedin/{post_id}/publish")
def _linkedin_publish(req: ApiRequest, post_id: str) -> dict:
    """Semi-otomatis: isi clipboard + buka composer LinkedIn di mesin ini."""
    from modules.linkedin import publish

    try:
        result = publish(int(post_id), open_browser=bool(req.b("browser", True)),
                         url=str(req.b("url", "")))
    except ValueError as exc:
        return {"error": str(exc), "_http": 400}
    return {"post": result, "copied": result.pop("_copied", False),
            "browser": result.pop("_browser", False)}


@route("POST", "/api/linkedin/{post_id}/published")
def _linkedin_published(req: ApiRequest, post_id: str) -> dict:
    """Catat post sudah tayang (+ URL opsional)."""
    from modules.linkedin import mark_published

    try:
        return {"post": mark_published(int(post_id),
                                       url=str(req.b("url", "")))}
    except ValueError as exc:
        return {"error": str(exc), "_http": 400}


@route("POST", "/api/linkedin/{post_id}/metrics")
def _linkedin_metrics(req: ApiRequest, post_id: str) -> dict:
    from modules.linkedin import record_metrics

    allowed = ("impressions", "reactions", "comments", "reposts",
               "profile_views", "link_clicks")
    given = {k: req.b(k) for k in allowed if req.b(k) not in (None, "")}
    if not given:
        return {"error": "tidak ada metrik yang dikirim", "_http": 400}
    try:
        return {"post": record_metrics(int(post_id), **given)}
    except (ValueError, TypeError) as exc:
        return {"error": str(exc), "_http": 400}


@route("POST", "/api/linkedin/analyze")
def _linkedin_analyze(req: ApiRequest) -> dict:
    """Simpan pola struktur dari teks tempel (bukan scraping)."""
    from modules.linkedin import analyze_text

    text = str(req.b("text", "")).strip()
    if not text:
        return {"error": "teks kosong", "_http": 400}
    try:
        saved = analyze_text(text, url=str(req.b("url", "")),
                             source=str(req.b("source", "dashboard")))
    except ValueError as exc:
        return {"error": str(exc), "_http": 400}
    return {"pattern": saved}


# --------------------------------- activity --------------------------------- #
@route("GET", "/api/activity")
def _activity(req: ApiRequest) -> dict:
    from modules.digest import activity_by_day, build_digest

    return {
        "days": activity_by_day(req.q_int("days", 14)),
        "recent": get_db().list_activity(limit=req.q_int("limit", 40), kind=req.q("kind")),
        "digest": build_digest(as_text=True),
    }


@route("GET", "/api/focus")
def _focus(req: ApiRequest) -> dict:
    """Pencatat aktivitas: segmen jendela aktif (task yang dikerjakan)."""
    from modules.focus import overview

    return overview(
        days=max(1, req.q_int("days", 1)),
        limit=max(1, req.q_int("limit", 60)),
    )


@route("GET", "/api/drives")
def _drives(req: ApiRequest) -> dict:
    from agents.detect import detect_drives

    return {"drives": detect_drives()}


# ----------------------------------- scan ----------------------------------- #
@route("GET", "/api/scan")
def _scan_state(req: ApiRequest) -> dict:
    from core.sync import state

    return state.snapshot()


@route("POST", "/api/scan")
def _scan_run(req: ApiRequest) -> dict:
    from core.sync import sync_async

    stages = req.b("stages", ["agents", "repos", "vault"]) or ["agents", "repos", "vault"]
    started = sync_async(stages, deep=bool(req.b("deep", False)))
    return {"started": started, "reason": None if started else "scan sudah berjalan"}


# --------------------------------- telegram --------------------------------- #
@route("POST", "/api/telegram/test")
def _telegram_test(req: ApiRequest) -> dict:
    from notify.telegram import get_bot

    bot = get_bot()
    if not bot.configured:
        return {"ok": False, "instructions": bot.setup_instructions()}
    sent = bot.notify(
        "Tes notifikasi LifeOS. Kalau pesan ini sampai,\notifikasi Telegram sudah berfungsi.",
        title="LifeOS · Tes",
    )
    return {"ok": sent, "configured": True}


@route("GET", "/api/health")
def _health(req: ApiRequest) -> dict:
    lan_mode = bool(getattr(req.handler.server, "lan_mode", False))
    is_local = req.handler._is_loopback_client()
    return {
        "ok": True,
        "app": config.get("app.name", "LifeOS"),
        "version": APP_VERSION,
        "platform": PLATFORM_NAME,
        "lan": lan_mode,
        "auth_required": bool(lan_mode and not is_local),
        "companion_port": 8135,
    }


@route("GET", "/api/mobile/info")
def _mobile_info(req: ApiRequest) -> dict:
    lan_mode = bool(getattr(req.handler.server, "lan_mode", False))
    port = int(req.handler.server.server_address[1])
    ips = local_lan_ips()
    return {
        "ok": True,
        "version": APP_VERSION,
        "platform": PLATFORM_NAME,
        "lan_enabled": lan_mode,
        "port": port,
        "companion_port": 8135,
        "ips": ips,
        "urls": [f"http://{ip}:{port}" for ip in ips],
        "token_configured": bool(config.secret("LIFEOS_API_TOKEN")),
        "pwa_ready": True,
        "platforms": ["windows", "linux", "macos", "android", "ios"],
    }


@route("GET", "/api/config")
def _get_config(req: ApiRequest) -> dict:
    data = config.as_dict()
    # Never expose a token, even a redacted one.
    data.pop("notify", None)
    return {"config": data, "telegram": _telegram_status()}


@route("POST", "/api/config")
def _set_config(req: ApiRequest) -> dict:
    updates = req.body.get("config") or {}
    if not isinstance(updates, dict):
        return {"error": "config harus object", "_http": 400}
    for dotted, value in updates.items():
        config.set(str(dotted), value)
    config.save()
    return {"ok": True, "saved": list(updates)}


def get_or_create_api_token() -> str:
    """Ambil atau buat LIFEOS_API_TOKEN untuk autentikasi klien LAN (iOS/Android)."""
    existing = config.secret("LIFEOS_API_TOKEN")
    if existing:
        return existing
    token = secrets.token_urlsafe(24)
    config.set_secret("LIFEOS_API_TOKEN", token)
    return token


def rotate_api_token() -> str:
    """Buat ulang LIFEOS_API_TOKEN baru dan simpan aman di secrets.json."""
    token = secrets.token_urlsafe(24)
    config.set_secret("LIFEOS_API_TOKEN", token)
    return token


# --------------------------------- handler ---------------------------------- #
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
PUBLIC_API_PATHS = {"/api/health"}


class LifeOSServer(ThreadingHTTPServer):
    """ThreadingHTTPServer tanpa reverse-DNS yang bisa menggantung startup.

    ``HTTPServer.server_bind`` memanggil ``socket.getfqdn(host)`` *setelah*
    ``bind()`` tetapi *sebelum* ``listen()`` (listen ada di
    ``server_activate`` yang dipanggil sesudah ``server_bind`` kembali —
    lihat ``socketserver.TCPServer.__init__``). Di macOS dengan resolver
    rusak, ``gethostbyaddr`` di dalam ``getfqdn`` bisa stall puluhan detik:
    port sudah ter-bind tapi belum listen sehingga terlihat mati.

    Override ini mengikat socket seperti biasa lalu mengisi ``server_name``
    tanpa DNS.

    ``allow_reuse_address = False``: di Windows, SO_REUSEADDR mengizinkan dua
    proses mengikat port yang sama (request nyasar acak). Lebih baik gagal
    dan jatuh ke port berikutnya (lihat ``serve()``) supaya tiap instance
    punya port sendiri yang jelas.
    """

    allow_reuse_address = False
    lan_mode: bool = False
    api_token: str = ""

    def server_bind(self) -> None:
        import socketserver

        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host
        self.server_port = port


class LifeOSHandler(BaseHTTPRequestHandler):
    server_version = "LifeOS"
    protocol_version = "HTTP/1.1"

    # -- plumbing -------------------------------------------------------- #
    def log_message(self, fmt: str, *args) -> None:  # noqa: N802
        log.debug("%s %s", self.address_string(), fmt % args)

    def _is_loopback_client(self) -> bool:
        addr = (self.client_address[0] if self.client_address else "") or ""
        return addr in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _host_allowed(self) -> bool:
        host = (self.headers.get("Host") or "").strip()
        if not host:
            return True
        name = host.rsplit(":", 1)[0] if ":" in host else host
        name = name.strip("[]")
        if name.lower() in ALLOWED_HOSTS:
            return True
        if bool(getattr(self.server, "lan_mode", False)):
            return is_private_host(name)
        return False

    def _api_authorized(self, path: str, query: dict) -> bool:
        if path in PUBLIC_API_PATHS:
            return True
        if self._is_loopback_client():
            return True
        if not bool(getattr(self.server, "lan_mode", False)):
            return False
        expected = getattr(self.server, "api_token", "") or config.secret("LIFEOS_API_TOKEN")
        if not expected:
            return False
        auth = (self.headers.get("Authorization") or "").strip()
        provided = ""
        if auth.lower().startswith("bearer "):
            provided = auth[7:].strip()
        elif "token" in query:
            provided = str(query.get("token") or "").strip()
        return bool(provided) and hmac.compare_digest(provided, expected)

    def _cors_headers(self) -> dict[str, str]:
        origin = (self.headers.get("Origin") or "").strip()
        if not origin and not bool(getattr(self.server, "lan_mode", False)):
            return {}
        return {
            "Access-Control-Allow-Origin": origin or "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
            "Vary": "Origin",
        }

    def _send(self, status: int, body: bytes, content_type: str,
              extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        merged = self._cors_headers()
        if extra:
            merged.update(extra)
        for key, value in merged.items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    # -- static ---------------------------------------------------------- #
    def _serve_static(self, path: str) -> None:
        rel = path.lstrip("/") or "index.html"
        target = (WEB_ROOT / rel).resolve()
        try:
            target.relative_to(WEB_ROOT.resolve())
        except ValueError:
            self._json({"error": "path traversal ditolak"}, 400)
            return
        if not target.is_file():
            target = WEB_ROOT / "index.html"
            if not target.is_file():
                self._json({"error": "UI belum terpasang", "web_root": str(WEB_ROOT)}, 404)
                return

        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            ctype = "text/javascript; charset=utf-8"
        elif target.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif target.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif target.suffix == ".webmanifest":
            ctype = "application/manifest+json; charset=utf-8"
        elif target.suffix == ".svg":
            ctype = "image/svg+xml"
        extra = {"Service-Worker-Allowed": "/"} if target.name == "sw.js" else None
        self._send(200, target.read_bytes(), ctype or "application/octet-stream", extra=extra)

    # -- dispatch -------------------------------------------------------- #
    def _dispatch(self, method: str) -> None:
        if not self._host_allowed():
            self._json({"error": "host tidak diizinkan"}, 403)
            return

        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}

        if not path.startswith("/api/"):
            self._serve_static(path)
            return

        if not self._api_authorized(path, query):
            self._json({"error": "token diperlukan untuk akses LAN", "auth_required": True}, 401)
            return

        body: dict = {}
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            if length > 2 * 1024 * 1024:
                self._json({"error": "body terlalu besar"}, 413)
                return
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                self._json({"error": "body bukan JSON valid"}, 400)
                return
            if not isinstance(body, dict):
                self._json({"error": "body harus object"}, 400)
                return

        for (route_method, pattern), handler in ROUTES.items():
            if route_method != method:
                continue
            match = pattern.match(path)
            if not match:
                continue
            request = ApiRequest(self, method, path, query, body)
            try:
                result = handler(request, **match.groupdict())
            except Exception as exc:
                log.error("route %s gagal: %s", path, exc)
                log.debug("%s", traceback.format_exc())
                self._json({"error": str(exc), "path": path}, 500)
                return
            # A route may override the HTTP code with "_http". The key is
            # deliberately obscure: a plain "status" would collide with routes
            # whose payload legitimately contains a "status" field.
            if isinstance(result, dict) and "_http" in result:
                self._json({k: v for k, v in result.items() if k != "_http"},
                           int(result["_http"]))
            else:
                self._json(result)
            return

        self._json({"error": f"rute tidak ditemukan: {method} {path}"}, 404)

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send(204, b"", "text/plain")


def serve(
    host: str = "",
    port: int = 0,
    open_browser: bool = False,
    lan: bool = False,
    api_token: str = "",
) -> LifeOSServer:
    """Start the dashboard. Returns the running server object.

    Kalau port pilihan sudah dipakai (mis. daemon sudah jalan / EXE
    diklik dua kali), coba 9 port berikutnya supaya "klik = jalan".
    Saat ``lan=True`` (atau ``host='0.0.0.0'``), server menerima koneksi dari
    perangkat LAN (iOS/Android/macOS/Linux/Windows) dengan autentikasi Bearer token.
    """
    lan_mode = bool(lan or host in ("0.0.0.0", "::"))
    host = host or ("0.0.0.0" if lan_mode else str(config.get("server.host", "127.0.0.1")))
    wanted = port or int(config.get("server.port", 8130))
    token = api_token or (get_or_create_api_token() if lan_mode else "")

    httpd: LifeOSServer | None = None
    last_exc: Exception | None = None
    for attempt in range(10):
        try:
            httpd = LifeOSServer((host, wanted + attempt), LifeOSHandler)
            break
        except OSError as exc:
            last_exc = exc
    if httpd is None:
        raise last_exc or OSError(f"port {wanted} sibuk")
    httpd.lan_mode = lan_mode
    httpd.api_token = token
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, name="lifeos-http", daemon=True)
    thread.start()
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    log.info("dashboard http://%s:%d (lan=%s)", display_host, httpd.server_address[1], lan_mode)

    if open_browser:
        import webbrowser

        webbrowser.open(f"http://{display_host}:{httpd.server_address[1]}")
    return httpd


if __name__ == "__main__":  # pragma: no cover
    from core.log import setup_logging

    setup_logging()
    server = serve()
    print(f"LifeOS dashboard → http://{server.server_address[0]}:{server.server_address[1]}")
    print("Ctrl+C untuk berhenti.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        server.shutdown()
