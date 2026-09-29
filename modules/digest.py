"""
digest.py — the daily and weekly summary.

Answering "what did I actually work on?" is hard when activity is spread across
ten tools, four databases and two log formats. The digest normalises all of it
into one readable block, and the same function feeds three surfaces: the
Telegram ``/digest`` command, the dashboard's Today tab, and a nightly
notification.

Sources merged
  agent sessions started or updated today
  git commits made today across tracked repos
  LifeOS tasks completed today
  insights captured today
  the logbook's current position
"""

from __future__ import annotations

import html
import time
from datetime import timedelta

from core.db import get_db
from core.log import get_logger
from core.vault import wib

log = get_logger("lifeos.digest")

__all__ = ["build_digest", "today_stats", "activity_by_day"]


def _is_today(epoch: float | None) -> bool:
    if not epoch:
        return False
    return wib().fromtimestamp(epoch).date() == wib().date()


def today_stats() -> dict:
    """Counters for the dashboard's top row. Cheap: all SQLite, no scanning."""
    db = get_db()
    now = wib()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    sessions = [
        s
        for s in db.recent_sessions(limit=400)
        if (s.get("updated_at") or 0) >= midnight
    ]
    active_agents = sorted({s["agent_id"] for s in sessions})

    commits = [
        r
        for r in db.list_repos(limit=500)
        if (r.get("last_commit_at") or 0) >= midnight
    ]
    done_today = [
        t
        for t in db.list_tasks("all", limit=500, include_done=True)
        if _is_today(t.get("completed_at"))
    ]
    open_tasks = db.list_tasks("open", limit=200)

    from modules import insights
    from modules.logbook import status as logbook_status

    insight_rows = [i for i in insights.list_insights(limit=300) if _is_today(i["mtime"])]

    return {
        "date": now.strftime("%Y-%m-%d"),
        "sessions_today": len(sessions),
        "agents_active": active_agents,
        "agents_active_count": len(active_agents),
        "commits_today": len(commits),
        "repos_touched": [r["name"] for r in commits[:8]],
        "tasks_done": len(done_today),
        "tasks_open": len(open_tasks),
        "tasks_overdue": len([t for t in open_tasks if (t.get("due_at") or 0) < time.time()]),
        "insights_today": len(insight_rows),
        "logbook": logbook_status(now.year, now.month),
    }


def activity_by_day(days: int = 14) -> list[dict]:
    """Per-day counts for the dashboard's activity chart."""
    db = get_db()
    now = wib()
    buckets: dict[str, dict] = {}
    for offset in range(days - 1, -1, -1):
        day = (now - timedelta(days=offset)).strftime("%Y-%m-%d")
        buckets[day] = {"date": day, "sessions": 0, "commits": 0, "insights": 0, "tasks": 0}

    for session in db.recent_sessions(limit=1000):
        stamp = session.get("updated_at")
        if not stamp:
            continue
        key = wib().fromtimestamp(stamp).strftime("%Y-%m-%d")
        if key in buckets:
            buckets[key]["sessions"] += 1

    for repo in db.list_repos(limit=500):
        stamp = repo.get("last_commit_at")
        if not stamp:
            continue
        key = wib().fromtimestamp(stamp).strftime("%Y-%m-%d")
        if key in buckets:
            buckets[key]["commits"] += 1

    for row in db.list_activity(limit=3000):
        key = wib().fromtimestamp(row["ts"]).strftime("%Y-%m-%d")
        if key not in buckets:
            continue
        if row["kind"] == "insight":
            buckets[key]["insights"] += 1
        elif row["kind"] == "task":
            buckets[key]["tasks"] += 1

    return list(buckets.values())


def build_digest(as_text: bool = True) -> str | dict:
    """The unified daily summary. Returns markdown text or a structured dict."""
    stats = today_stats()
    db = get_db()

    recent_sessions = [
        s for s in db.recent_sessions(limit=10)
        if _is_today(s.get("updated_at"))
    ][:6]
    open_tasks = sorted(
        [t for t in db.list_tasks("open", limit=50) if t.get("due_at")],
        key=lambda t: t["due_at"],
    )[:5]

    logbook = stats["logbook"]

    if not as_text:
        return {
            "stats": stats,
            "sessions": recent_sessions,
            "tasks": open_tasks,
            "logbook": logbook,
        }

    now = wib()
    lines = [
        f"📅 *Rekap {now.strftime('%d %B %Y')}* — {now.strftime('%H:%M')} WIB",
        "",
        f"🤖 {stats['agents_active_count']} agent aktif · "
        f"💬 {stats['sessions_today']} sesi · "
        f"📝 {stats['commits_today']} commit",
        f"💡 {stats['insights_today']} insight · "
        f"✅ {stats['tasks_done']} tugas selesai",
        "",
    ]

    if recent_sessions:
        lines.append("*Sesi hari ini*")
        for rec in recent_sessions:
            title = html.escape(str(rec.get("title") or "(tanpa judul)"))[:64]
            lines.append(f"  • [{rec['agent_id']}] {title}")
        lines.append("")

    if stats["repos_touched"]:
        lines.append("*Commit hari ini*")
        for name in stats["repos_touched"]:
            lines.append(f"  • {name}")
        lines.append("")

    if logbook["phase"] in ("isi", "cetak", "lewat"):
        lines.append(
            f"📘 *Logbook {logbook['bulan']}* — {logbook['phase_label']}\n"
            f"   {logbook['filled_days']}/{logbook['total_workdays']} hari, "
            f"sisa {logbook['days_left']} hari"
        )
        if logbook["phase"] in ("cetak", "lewat"):
            lines.append("   /pdf untuk kirim, /wa ttd untuk pesan ke pembimbing")
        lines.append("")

    if open_tasks:
        lines.append("*⏳ Berikutnya*")
        for row in open_tasks:
            when = wib().fromtimestamp(row["due_at"]).strftime("%d %b %H:%M")
            lines.append(f"  • {html.escape(str(row['title'])[:60])} — {when}")
        lines.append("")

    if not recent_sessions and not stats["repos_touched"] and not open_tasks:
        lines.append("_Belum ada aktivitas tercatat hari ini._")
        lines.append("Coba /note untuk menyimpan ide, atau /task untuk pengingat.")

    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover
    from core.log import make_console_utf8, setup_logging

    setup_logging()
    make_console_utf8()
    print(build_digest())
    print()
    print("— 14 hari terakhir —")
    for row in activity_by_day():
        print(
            f"  {row['date']}  sesi:{row['sessions']:<3} "
            f"commit:{row['commits']:<3} insight:{row['insights']:<3} task:{row['tasks']}"
        )
