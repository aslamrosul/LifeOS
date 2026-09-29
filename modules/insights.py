"""
insights.py — capture and curate ideas into the vault.

This is the "I saw something on YouTube / X / a blog and must not lose it" path.
The user can reach it from four places, and all four land in the same place:

    lifeos insight "..." --tag ai --url https://...
    POST /api/insight  (dashboard, Ctrl+N)
    Telegram  /note <text>
    lifeos quick "..."          (the one-word capture)

Notes go to ``50_Insights``. Unprocessed ones show up in the inbox nudge, and
the digest counts them so a week of capture is visible as a trend.
"""

from __future__ import annotations

import datetime as _dt
import re
import time
from pathlib import Path
from typing import Any, Iterable

from core.db import get_db
from core.log import get_logger
from core.vault import get_vault, slugify, wib
from modules import tasks as task_mod

log = get_logger("lifeos.insights")

__all__ = [
    "capture",
    "quick",
    "list_insights",
    "counts_by_tag",
    "streak",
    "inbox_nudge",
    "URL_RE",
    "PLATFORMS",
]

URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)

PLATFORMS = {
    "youtube.com": "youtube",
    "youtu.be": "youtube",
    "x.com": "x",
    "twitter.com": "x",
    "instagram.com": "instagram",
    "tiktok.com": "tiktok",
    "facebook.com": "facebook",
    "reddit.com": "reddit",
    "github.com": "github",
    "medium.com": "medium",
    "linkedin.com": "linkedin",
    "telegram.me": "telegram",
    "t.me": "telegram",
    "docs.google.com": "docs",
    "notion.so": "notion",
    "figma.com": "figma",
    "scholar.google.com": "scholar",
    "arxiv.org": "paper",
}

# Tags inferred from the text when the caller does not supply any.
TAG_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(ai|llm|gpt|gemini|claude|model|prompt|rag|fine.?tun)\b", re.I), "ai"),
    (re.compile(r"\b(logbook|magang|internship|kuliah|skripsi|kampus)\b", re.I), "kuliah"),
    (re.compile(r"\b(bug|error|stack ?trace|traceback|exception|fix)\b", re.I), "debug"),
    (re.compile(r"\b(ide|setup|install|config|konfigurasi)\b", re.I), "setup"),
    (re.compile(r"\b(ide|gagasan|ide\b|fikir|rencana|plan|todo)\b", re.I), "ide"),
    (re.compile(r"\b(baca|book|artikel|paper|riset|study)\b", re.I), "belajar"),
    (re.compile(r"\b(money|uang|bootcamp|project|produk|build)\b", re.I), "project"),
]


def _infer_tags(text: str) -> list[str]:
    found = {tag for pattern, tag in TAG_RULES if pattern.search(text)}
    for match in URL_RE.finditer(text):
        host = re.sub(r"^www\.", "", match.group(0).lower())
        host = host.split("/")[0]
        platform = PLATFORMS.get(host)
        if platform:
            found.add(platform)
    return sorted(found)


def _platform_of(url: str) -> str:
    match = re.match(r"https?://([^/]+)", url or "", re.IGNORECASE)
    if not match:
        return ""
    host = re.sub(r"^www\.", "", match.group(1).lower())
    return PLATFORMS.get(host, host.split(".")[0] if host else "")


def capture(
    text: str,
    *,
    title: str = "",
    url: str = "",
    source: str = "manual",
    tags: Iterable[str] | None = None,
    project: str = "umum",
    body: str = "",
) -> dict:
    """Store one insight note. Returns a small receipt the UI can render."""
    text = (text or "").strip()
    if not text and not body and not url:
        raise ValueError("insight kosong")

    found_url = url or (URL_RE.search(text).group(0) if URL_RE.search(text) else "")
    clean_tags = {t.lstrip("#").strip().lower() for t in (tags or []) if t.strip()}
    clean_tags |= set(_infer_tags(f"{text} {found_url} {body}"))
    if found_url:
        platform = _platform_of(found_url)
        if platform:
            clean_tags.add(platform)

    heading = (title or text or found_url).strip()
    heading = re.split(r"[\n]", heading)[0][:120]

    content = body.strip() or text
    if found_url and found_url not in content:
        content = f"{content}\n\n{found_url}"

    path = get_vault().log_insight(
        title=heading,
        body=content,
        source=source,
        url=found_url,
        tags=sorted(clean_tags),
        project=project,
    )

    get_db().add_activity(
        "insight",
        f"Insight: {heading[:80]}",
        source=source,
        ref=str(path),
        project=project,
        meta={"tags": sorted(clean_tags), "url": found_url},
    )
    log.info("insight disimpan: %s", path.name)
    return {
        "ok": True,
        "path": str(path),
        "name": path.name,
        "title": heading,
        "tags": sorted(clean_tags),
        "url": found_url,
    }


def quick(text: str, source: str = "quick") -> dict:
    """Capture with automatic routing: a URL becomes a link note, else a note."""
    if URL_RE.search(text) and len(text) < 400:
        return capture(text, source=source, title="", tags=["quick-capture"])
    return capture(text, source=source, tags=["quick-capture"])


def list_insights(limit: int = 50, tag: str | None = None) -> list[dict]:
    folder = get_vault().folder("insights")
    out: list[dict] = []
    if not folder.is_dir():
        return out

    for path in sorted(folder.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            stat = path.stat()
        except OSError:
            continue
        meta, body = get_vault().read(path)
        tags = meta.get("tags")
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]
        tags = [str(t) for t in (tags or [])]
        if tag and tag not in tags:
            continue
        title = str(meta.get("title") or path.stem)
        out.append(
            {
                "name": path.name,
                "path": str(path),
                "title": title,
                "url": str(meta.get("url") or ""),
                "source": meta.get("source", ""),
                "project": meta.get("project", ""),
                "tags": tags,
                "mtime": stat.st_mtime,
                "excerpt": " ".join(body.split())[:220],
            }
        )
        if len(out) >= limit:
            break
    return out


def counts_by_tag(days: int = 30) -> list[dict]:
    """Tag frequency over a window, for the dashboard's bar chart."""
    since = time.time() - days * 86400
    tally: dict[str, int] = {}
    for item in list_insights(limit=1000):
        if item["mtime"] < since:
            continue
        for tag in item["tags"] or ["tanpa-tag"]:
            tally[tag] = tally.get(tag, 0) + 1
    return [
        {"tag": tag, "count": count}
        for tag, count in sorted(tally.items(), key=lambda kv: -kv[1])[:24]
    ]


def platform_split(days: int = 30) -> list[dict]:
    since = time.time() - days * 86400
    tally: dict[str, int] = {}
    for item in list_insights(limit=1000):
        if item["mtime"] < since:
            continue
        platform = _platform_of(item.get("url", ""))
        key = platform or "catatan manual"
        tally[key] = tally.get(key, 0) + 1
    return [
        {"platform": key, "count": count}
        for key, count in sorted(tally.items(), key=lambda kv: -kv[1])[:12]
    ]


def streak() -> dict:
    """Consecutive days with at least one capture, ending today or yesterday."""
    folder = get_vault().folder("insights")
    days: set[_dt.date] = set()
    if folder.is_dir():
        for path in folder.glob("*.md"):
            try:
                days.add(_dt.date.fromtimestamp(path.stat().st_mtime))
            except (OSError, ValueError):
                continue
    if not days:
        return {"current": 0, "best": 0, "total_days": 0, "today": False}

    today = wib().date()
    cursor = today if today in days else today - _dt.timedelta(days=1)
    current = 0
    while cursor in days:
        current += 1
        cursor -= _dt.timedelta(days=1)

    ordered = sorted(days)
    best = run = 1
    for prev, nxt in zip(ordered, ordered[1:]):
        run = run + 1 if (nxt - prev).days == 1 else 1
        best = max(best, run)

    return {
        "current": current,
        "best": best,
        "total_days": len(days),
        "today": today in days,
    }


def inbox_nudge(hour: int = 21) -> str | None:
    """Evening nudge text when nothing was captured today, else ``None``."""
    today = wib().date()
    folder = get_vault().folder("insights")
    captured = False
    if folder.is_dir():
        for path in folder.glob("*.md"):
            try:
                if _dt.date.fromtimestamp(path.stat().st_mtime) == today:
                    captured = True
                    break
            except (OSError, ValueError):
                continue
    if captured:
        return None

    pending = len(get_vault().list_templates()) and _inbox_count()
    lines = [
        "🌙 *LifeOS — rekap harian*",
        "",
        "Belum ada insight yang masuk hari ini.",
        "Kalau ada video/pemikiran yang mau disimpan, kirim saja ke sini:",
        "  /note ide kamu",
        "  /note <link YouTube atau X>",
        "",
    ]
    if pending:
        lines.append(f"📥 {pending} file masih di inbox, belum dirapikan.")
    return "\n".join(lines)


def _inbox_count() -> int:
    folder = get_vault().folder("inbox")
    if not folder.is_dir():
        return 0
    return sum(1 for _ in folder.glob("*.md"))


if __name__ == "__main__":  # pragma: no cover
    from core.log import setup_logging

    setup_logging()
    print("capture:", capture(
        "Bedakan Jev (puter desktop) sama Laya (puter web) — biar tidak salah pilih",
        source="cli", tags=["jev", "laya"],
    ))
    print("streak  :", streak())
    print("tag     :", counts_by_tag())
    print("platform:", platform_split())
