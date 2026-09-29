"""
sessions.py — read real conversation metadata out of every agent's own store.

Each agent invented its own storage. This module normalises all of them into one
:class:`SessionRecord` shape so the dashboard, the digest and the Telegram bot
never need to know which tool produced a session.

Guarantees
  * Read-only. Every SQLite handle opens with ``mode=ro``; nothing here can
    modify an agent's database.
  * Bounded. A hard cap on rows and on bytes streamed, so a 1.5 GB database or a
    200k-line JSONL cannot stall the daemon.
  * Fails soft. An agent with an unreadable or future-schema store is skipped
    with a warning, never an exception that aborts a scan.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterator

from .registry import SPECS_BY_ID, AgentSpec, SessionSource, expand
from core.log import get_logger

log = get_logger("lifeos.sessions")

__all__ = ["SessionRecord", "read_agent_sessions", "read_all", "peek_text"]

MAX_ROWS_PER_SOURCE = 400
MAX_BYTES_PER_FILE = 64 * 1024 * 1024
MAX_JSONL_LINES = 20_000


@dataclass
class SessionRecord:
    session_uid: str
    agent_id: str
    external_id: str = ""
    title: str = ""
    cwd: str = ""
    model: str = ""
    started_at: float | None = None
    updated_at: float | None = None
    messages: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    archived: bool = False
    meta: dict[str, Any] = field(default_factory=dict)

    def to_row(self) -> dict:
        return asdict(self)


def _ts(value: Any) -> float | None:
    """Coerce the many timestamp encodings agents use into epoch seconds."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        # Heuristic: anything past year 33658 is milliseconds, not seconds.
        num = float(value)
        return num / 1000.0 if num > 1e11 else num
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.isdigit():
            return _ts(int(text))
        try:
            from datetime import datetime

            cleaned = text.replace("Z", "+00:00")
            return datetime.fromisoformat(cleaned).timestamp()
        except ValueError:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    from datetime import datetime

                    return datetime.strptime(text, fmt).timestamp()
                except ValueError:
                    continue
    return None


def _str(value: Any, limit: int = 400) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        try:
            text = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(value)
    else:
        text = str(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _row_get(row: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        try:
            if name in row.keys():
                value = row[name]
                if value is not None:
                    return value
        except (AttributeError, TypeError, ValueError):
            continue
    return default


def _row_keys(row: Any) -> list[str]:
    try:
        return list(row.keys())
    except AttributeError:
        return []


# --------------------------------------------------------------------------- #
# SQLite
# --------------------------------------------------------------------------- #
def _open_ro(path: Path) -> sqlite3.Connection | None:
    if not path.is_file():
        return None
    try:
        uri = f"file:{path.as_posix()}?mode=ro&immutable=0"
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as exc:
        log.warn("gagal buka sqlite %s: %s", path, exc)
        return None


def _read_sqlite(
    agent: AgentSpec, src: SessionSource, limit: int
) -> Iterator[SessionRecord]:
    path = expand(src.path)
    conn = _open_ro(path)
    if conn is None:
        return

    try:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        table = src.table
        if not table:
            # Pick the most plausible session table when unspecified.
            for candidate in ("session_v2", "session", "sessions", "thread"):
                if candidate in tables:
                    table = candidate
                    break
        if not table or table not in tables:
            return

        columns = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}

        if src.query:
            query = src.query
            # A caller-supplied statement may or may not carry a placeholder.
            # Only bind when it actually expects a parameter, otherwise SQLite
            # rejects the statement outright.
            if ":limit" in query:
                query = query.replace(":limit", str(int(limit)))
            params: tuple = (limit,) if "?" in query else ()
        else:
            order = "updated_at" if "updated_at" in columns else (
                "time_updated" if "time_updated" in columns else "rowid"
            )
            query = f"SELECT * FROM {table} ORDER BY {order} DESC LIMIT ?"
            params = (limit,)
        query = query.replace("LIMIT 400", f"LIMIT {int(limit)}")

        rows = conn.execute(query, params).fetchall()
    except sqlite3.Error as exc:
        log.warn("query gagal %s.%s: %s", src.path, src.table, exc)
        return
    finally:
        conn.close()

    for row in rows:
        keys = set(_row_keys(row))
        ext = _str(_row_get(row, "id", "session_id", "uuid", "thread_id"), 120)

        title = _str(
            _row_get(row, "title", "name", "summary", "slug", "description")
        )
        cwd = _str(_row_get(row, "directory", "cwd", "workdir", "path", "root"), 400)
        model = _str(_row_get(row, "model", "model_id", "agent"), 200)

        started = _ts(
            _row_get(row, "time_created", "created_at", "created", "time_start")
        )
        updated = _ts(
            _row_get(row, "time_updated", "updated_at", "updated", "time_modified")
        )
        if updated is None:
            updated = started

        tokens_in = _int(
            _row_get(row, "tokens_input", "input_tokens", "tokens_in", "prompt_tokens")
        )
        tokens_out = _int(
            _row_get(row, "tokens_output", "output_tokens", "tokens_out", "completion_tokens")
        )
        cost = _float(_row_get(row, "cost", "total_cost", "cost_usd"))
        archived = bool(_row_get(row, "time_archived", "archived", default=0) or 0)
        messages = _int(_row_get(row, "messages", "message_count", "num_messages"))

        # Older/alternate schema: the interesting fields live in a JSON blob.
        blob = _row_get(row, "data", "json", "payload", "meta")
        if blob:
            parsed = _try_json(blob)
            if isinstance(parsed, dict):
                title = title or _str(
                    parsed.get("title") or parsed.get("text") or parsed.get("displayText")
                )
                cwd = cwd or _str(parsed.get("directory") or parsed.get("cwd"))
                model = model or _str(
                    _as_dict(parsed.get("model")).get("modelID")
                    or parsed.get("model")
                )
                started = started or _ts(
                    parsed.get("time", {}).get("created")
                    if isinstance(parsed.get("time"), dict)
                    else parsed.get("created")
                )

        if not title:
            title = ext or "(tanpa judul)"

        yield SessionRecord(
            session_uid=f"{agent.agent_id}:{ext or len(list(())) or abs(hash(cwd))}",
            agent_id=agent.agent_id,
            external_id=ext,
            title=title,
            cwd=cwd,
            model=model,
            started_at=started,
            updated_at=updated,
            messages=messages,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost=cost,
            archived=archived,
            meta={"source": src.label or src.kind, "kind": src.kind},
        )


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _try_json(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, (bytes, bytearray)):
        try:
            value = value.decode("utf-8", "replace")
        except Exception:
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text or text[0] not in "[{":
            return None
        try:
            return json.loads(text)
        except ValueError:
            return None
    return None


# --------------------------------------------------------------------------- #
# JSONL
# --------------------------------------------------------------------------- #
def _read_jsonl(
    agent: AgentSpec, src: SessionSource, limit: int
) -> Iterator[SessionRecord]:
    path = expand(src.path)
    if not path.is_file():
        return
    try:
        if path.stat().st_size > MAX_BYTES_PER_FILE:
            return
    except OSError:
        return

    grouped: dict[str, dict] = {}
    order: list[str] = []

    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh):
                if n > MAX_JSONL_LINES:
                    break
                line = line.strip()
                if not line or line[0] != "{":
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(rec, dict):
                    continue

                key = _str(
                    rec.get("sessionId")
                    or rec.get("session_id")
                    or rec.get("conversationId")
                    or rec.get("project")
                    or rec.get("cwd")
                    or "default",
                    120,
                )
                entry = grouped.get(key)
                if entry is None:
                    entry = {
                        "external_id": key,
                        "title": _str(
                            rec.get("display")
                            or rec.get("title")
                            or rec.get("text")
                            or rec.get("prompt")
                        ),
                        "cwd": _str(rec.get("cwd") or rec.get("projectPath")),
                        "model": _str(rec.get("model")),
                        "started": _ts(rec.get("timestamp") or rec.get("time")),
                        "updated": _ts(rec.get("timestamp") or rec.get("time")),
                        "messages": 0,
                        "tokens_in": _int(rec.get("inputTokens")),
                        "tokens_out": _int(rec.get("outputTokens")),
                    }
                    grouped[key] = entry
                    order.append(key)
                else:
                    entry["messages"] += 1
                    stamp = _ts(rec.get("timestamp") or rec.get("time"))
                    if stamp and (entry["updated"] is None or stamp > entry["updated"]):
                        entry["updated"] = stamp
                    if not entry["title"]:
                        entry["title"] = _str(
                            rec.get("display")
                            or rec.get("title")
                            or rec.get("text")
                            or rec.get("prompt")
                        )
                entry["updated"] = entry["updated"] or entry["started"]
    except OSError as exc:
        log.warn("gagal baca jsonl %s: %s", path, exc)
        return

    ordered = sorted(
        (grouped[k] for k in order),
        key=lambda e: e.get("updated") or 0,
        reverse=True,
    )[:limit]

    for entry in ordered:
        yield SessionRecord(
            session_uid=f"{agent.agent_id}:{entry['external_id']}",
            agent_id=agent.agent_id,
            external_id=entry["external_id"],
            title=entry["title"] or entry["external_id"],
            cwd=entry["cwd"],
            model=entry["model"],
            started_at=entry["started"],
            updated_at=entry["updated"],
            messages=entry["messages"],
            tokens_in=entry["tokens_in"],
            tokens_out=entry["tokens_out"],
            meta={"source": src.label or "jsonl", "kind": "jsonl"},
        )


# --------------------------------------------------------------------------- #
# Loose files (a directory of per-conversation files)
# --------------------------------------------------------------------------- #
_CODEX_ROLLOUT = re.compile(r"rollout-\d{4}-\d{2}-\d{2}T[\d-]+-([0-9a-f]{8,})")
_CLAUDE_PROJECT = re.compile(r"^(.+?)-([0-9a-f]{8,})$")


def _read_files(
    agent: AgentSpec, src: SessionSource, limit: int
) -> Iterator[SessionRecord]:
    root = expand(src.path)
    if not root.is_dir():
        return

    candidates: list[tuple[float, Path]] = []
    try:
        for child in root.rglob("*"):
            if not child.is_file() or child.suffix.lower() not in (".json", ".jsonl", ".md", ".log", ".txt"):
                continue
            # Some agents write a bare file plus a "<stem>.messages" companion.
            # Keeping both double-counts the same conversation.
            if child.stem.endswith((".messages", ".meta", ".index", ".lock")):
                continue
            try:
                candidates.append((child.stat().st_mtime, child))
            except OSError:
                continue
            if len(candidates) >= 8000:
                break
    except OSError as exc:
        log.warn("gagal memindai %s: %s", root, exc)
        return

    candidates.sort(reverse=True)

    emitted = 0
    for mtime, path in candidates:
        if emitted >= limit:
            break
        ext = _infer_external_id(agent.agent_id, path)
        cwd = _infer_cwd(path)

        messages = 0
        tokens_in = tokens_out = 0
        if path.suffix.lower() in (".jsonl", ".json"):
            try:
                if path.stat().st_size <= 4 * 1024 * 1024:
                    with path.open("r", encoding="utf-8", errors="replace") as fh:
                        for n, line in enumerate(fh):
                            if n > 4000:
                                break
                            rec = _try_json(line)
                            if not isinstance(rec, dict):
                                continue
                            messages += 1
                            tokens_in += _int(rec.get("inputTokens") or rec.get("input_tokens"))
                            tokens_out += _int(rec.get("outputTokens") or rec.get("output_tokens"))
                            if not cwd:
                                found = rec.get("cwd") or rec.get("workdir")
                                if isinstance(found, str) and found.strip():
                                    cwd = found.strip()[:400]
            except OSError:
                pass

        title = _infer_title(path)
        if not title or title.lower().startswith(("session ", "rollout")):
            preview = _first_text(path)
            if preview:
                title = preview

        yield SessionRecord(
            session_uid=f"{agent.agent_id}:{ext}",
            agent_id=agent.agent_id,
            external_id=ext,
            title=title,
            cwd=cwd,
            started_at=mtime,
            updated_at=mtime,
            messages=messages,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            meta={"source": src.label or "files", "kind": "files", "path": str(path)},
        )
        emitted += 1


def _infer_external_id(agent_id: str, path: Path) -> str:
    name = path.stem
    match = _CODEX_ROLLOUT.search(name) or _CLAUDE_PROJECT.match(name)
    if match:
        return match.group(1)
    return str(path.relative_to(path.anchor)) if path.is_absolute() else name


def _infer_cwd(path: Path) -> str:
    """Claude encodes the project directory into the filename slug."""
    parts = path.parts
    for marker in ("projects", "sessions"):
        if marker in parts:
            idx = len(parts) - 1 - parts[::-1].index(marker)
            if idx + 1 < len(parts):
                decoded = _decode_slug(parts[idx + 1])
                # Year/date buckets ("2026", "09", "28") are not directories.
                if decoded and not re.fullmatch(r"\d{2,4}(-\d{2})*", decoded):
                    return decoded
    return ""


def _first_text(path: Path, max_chars: int = 120) -> str:
    """Peek the first human-readable line, so a session gets a real title."""
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return ""
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh):
                if n > 60:
                    break
                rec = _try_json(line)
                if not isinstance(rec, dict):
                    continue
                for key in (
                    "displayText", "display", "title", "text", "prompt",
                    "content", "message", "userMessage",
                ):
                    value = rec.get(key)
                    if isinstance(value, str) and value.strip():
                        return re.sub(r"\s+", " ", value).strip()[:max_chars]
                    if isinstance(value, dict):
                        nested = value.get("text") or value.get("content")
                        if isinstance(nested, str) and nested.strip():
                            return re.sub(r"\s+", " ", nested).strip()[:max_chars]
    except OSError:
        return ""
    return ""


def _decode_slug(slug: str) -> str:
    # Claude slugs look like "D--01-Development-Jev--Laya-jev-desktop".
    cleaned = re.sub(r"-[0-9a-f]{8,}$", "", slug)
    if "--" not in cleaned:
        return cleaned
    parts = [p for p in cleaned.split("--") if p]
    drive = parts[0] if parts and re.fullmatch(r"[A-Za-z]", parts[0]) else ""
    rest = parts[1:] if drive else parts
    if drive and rest:
        return drive + ":\\" + "\\".join(rest).replace("-", " ")
    return "\\".join(rest).replace("-", " ")


def _infer_title(path: Path) -> str:
    name = path.stem
    name = re.sub(r"^rollout-\d{4}-\d{2}-\d{2}T[\d\-]+Z?-", "", name)
    name = re.sub(r"-[0-9a-f]{8,}$", "", name)
    return name.replace("-", " ").replace("_", " ")[:200] or path.stem


READERS = {"sqlite": _read_sqlite, "jsonl": _read_jsonl, "files": _read_files}


def read_agent_sessions(agent_id: str, limit: int = 100) -> list[SessionRecord]:
    """Read sessions for one agent, newest first, across all its sources."""
    spec = SPECS_BY_ID.get(agent_id)
    if spec is None:
        return []

    out: list[SessionRecord] = []
    for src in sorted(spec.sessions, key=lambda s: s.priority):
        if not src.counts_as_sessions:
            continue
        if not expand(src.path).exists():
            continue
        reader = READERS.get(src.kind)
        if reader is None:
            continue
        try:
            collected = list(reader(spec, src, limit))
        except Exception as exc:  # one bad store must not kill the agent
            log.warn("pembacaan gagal %s/%s: %s", agent_id, src.label, exc)
            continue
        out.extend(collected)

    out.sort(key=lambda r: r.updated_at or 0, reverse=True)
    return out[:limit]


def read_all(limit_per_agent: int = 60) -> dict[str, list[SessionRecord]]:
    """Read every catalogued agent. Returns ``{agent_id: [SessionRecord]}``."""
    result: dict[str, list[SessionRecord]] = {}
    for spec in SPECS_BY_ID.values():
        try:
            records = read_agent_sessions(spec.agent_id, limit_per_agent)
        except Exception as exc:
            log.warn("read_all gagal untuk %s: %s", spec.agent_id, exc)
            continue
        if records:
            result[spec.agent_id] = records
    return result


def peek_text(agent_id: str, external_id: str, max_chars: int = 4000) -> str:
    """Best-effort first-message text for a session, for previews and search."""
    spec = SPECS_BY_ID.get(agent_id)
    if spec is None or not external_id:
        return ""

    for src in spec.sessions:
        path = expand(src.path)
        if not path.exists():
            continue
        if src.kind == "jsonl" and path.is_file():
            try:
                with path.open("r", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        rec = _try_json(line)
                        if not isinstance(rec, dict):
                            continue
                        text = _str(
                            rec.get("display")
                            or rec.get("text")
                            or rec.get("prompt"),
                            max_chars,
                        )
                        if text and (
                            external_id in _str(rec.get("sessionId"), 120)
                            or external_id in _str(rec.get("project"), 200)
                        ):
                            return text
            except OSError:
                continue
        if src.kind == "files" and path.is_dir():
            for child in path.rglob("*"):
                if not child.is_file():
                    continue
                if external_id in child.name or external_id in child.stem:
                    try:
                        return child.read_text(
                            encoding="utf-8", errors="replace"
                        )[:max_chars]
                    except OSError:
                        continue
    return ""


if __name__ == "__main__":  # pragma: no cover
    import sys

    from core.log import setup_logging

    setup_logging()
    wanted = sys.argv[1] if len(sys.argv) > 1 else None
    for agent_id, records in read_all(20).items():
        if wanted and agent_id != wanted:
            continue
        print(f"\n=== {agent_id}  ({len(records)} sesi) ===")
        for rec in records[:6]:
            when = (
                time.strftime("%Y-%m-%d %H:%M", time.localtime(rec.updated_at))
                if rec.updated_at
                else "-"
            )
            print(f"  {when}  msgs:{rec.messages:<4} {rec.title[:70]}")
            if rec.cwd:
                print(f"              {rec.cwd[:90]}")
