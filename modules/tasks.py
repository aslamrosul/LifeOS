"""
tasks.py — tasks, reminders and recurring rituals.

Backed by the ``tasks`` table in :mod:`core.db`, with a small RRULE subset that
is enough for real-life scheduling ("every 28th at 09:00", "every weekday",
"every 3 days") without pulling in a date library.

Why tasks live in SQLite *and* optionally in the vault: the database is what
makes "what is due in the next 7 days" a cheap indexed query, while a mirrored
note keeps reminders visible inside Obsidian, which is where the user already
works. The ``note_path`` column links the two.
"""

from __future__ import annotations

import calendar
import datetime as _dt
import hashlib
import re
import time
from typing import Any, Iterable

from core.config import WIB, config
from core.db import get_db
from core.log import get_logger

log = get_logger("lifeos.tasks")

__all__ = [
    "add",
    "complete",
    "drop",
    "list_tasks",
    "due",
    "upcoming",
    "overdue",
    "parse_when",
    "make_uid",
    "expand_rrule",
    "next_occurrence",
    "WEEKDAYS",
]

WEEKDAYS = {
    "mon": 0, "senin": 0,
    "tue": 1, "selasa": 1,
    "wed": 2, "rabu": 2,
    "thu": 3, "kamis": 3,
    "fri": 4, "jumat": 4,
    "sat": 5, "sabtu": 5,
    "sun": 6, "minggu": 6,
}

_MONTHS_ID = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    "januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "jun": 6,
    "juli": 7, "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12,
}

# Matches a 4-digit year, a date, a day-of-month, a time, a weekday, "setiap N hari".
_NUM = r"(\d{1,4})"
_DAYOFMONTH = re.compile(rf"(?:setiap\s+)?(?:tanggal|tgl)?\s*{_NUM}\b", re.IGNORECASE)
_DAILY = re.compile(rf"(?:setiap|harian|per)\s*{_NUM}\s*hari", re.IGNORECASE)
_TIME = re.compile(r"\b(?:jam|pukul|pk)?\s*(\d{1,2})[:.](\d{2})\b", re.IGNORECASE)
# "jam 10" / "pukul 9" without minutes. Must not match bare numbers such as
# "tanggal 25", so it requires an explicit time word.
_TIME_HOUR = re.compile(
    r"\b(?:jam|pukul|pk)\s*(\d{1,2})\b(?!\s*[:.]\d)", re.IGNORECASE
)
_YEAR = re.compile(rf"\b{_NUM}\b")
_EVERY_NTH = re.compile(rf"setiap\s+{_NUM}\s*(hari|minggu|bulan)", re.IGNORECASE)
# "minggu" doubles as both "week" and "Sunday" in Indonesian, so it is matched
# only when it is not acting as the recurrence word in "tiap/setiap/per minggu".
_WEEKDAY = re.compile(
    r"(?<!tiap )(?<!per )(?<!setiap )\b("
    + "|".join(sorted((k for k in WEEKDAYS if k != "minggu"), key=len, reverse=True))
    + r"|minggu)\b",
    re.IGNORECASE,
)
_NTH = re.compile(rf"ke-{_NUM}|{_NUM}(?:nya)?\b", re.IGNORECASE)


def wib() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone(_dt.timedelta(seconds=WIB)))


def make_uid(prefix: str, seed: str) -> str:
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}:{digest}"


# --------------------------------------------------------------------------- #
# Natural-language "when"
# --------------------------------------------------------------------------- #
def parse_when(text: str, base: _dt.datetime | None = None) -> dict:
    """Best-effort parse of an Indonesian/English scheduling phrase.

    Returns ``{"due_at": epoch|None, "rrule": str|None, "matched": str}``.
    Anything unrecognised yields a due date of "tomorrow 09:00" so a reminder is
    never silently dropped.
    """
    now = base or wib()
    low = (text or "").lower()
    matched: list[str] = []
    rule: dict[str, Any] = {}

    # Explicit "every N days/weeks/months"
    every = _EVERY_NTH.search(low)
    if every:
        n = max(1, int(every.group(1)))
        unit = every.group(2)
        rule["freq"] = {"hari": "daily", "minggu": "weekly", "bulan": "monthly"}[unit]
        rule["interval"] = n
        matched.append(every.group(0))

    # "harian" / "tiap hari"
    if "harian" in low or "tiap hari" in low or "setiap hari" in low:
        rule.setdefault("freq", "daily")
        matched.append("harian")

    # day of month, e.g. "tanggal 25" or "25" near "setiap bulan"
    day_of_month = re.search(r"(?:setiap\s+bulan|per\s+bulan|bulanan|tanggal|tgl)\s*" + _NUM, low)
    if day_of_month:
        rule["freq"] = "monthly"
        rule["bymonthday"] = max(1, min(31, int(day_of_month.group(1))))
        matched.append(day_of_month.group(0))

    # weekday
    weekday = _WEEKDAY.search(low)
    if weekday:
        rule["freq"] = "weekly"
        rule["byweekday"] = WEEKDAYS[weekday.group(1).lower()]
        matched.append(weekday.group(0))

    # time of day
    hour, minute = 9, 0
    time_match = _TIME.search(low)
    if time_match:
        hour = int(time_match.group(1)) % 24
        minute = int(time_match.group(2)) % 60
        matched.append(time_match.group(0))
    else:
        hour_match = _TIME_HOUR.search(low)
        if hour_match:
            hour = int(hour_match.group(1)) % 24
            matched.append(hour_match.group(0))
    if not time_match and not _TIME_HOUR.search(low):
        if "pagi" in low:
            hour = 8
        elif "siang" in low:
            hour = 12
        elif "sore" in low:
            hour = 16
        elif "malam" in low:
            hour = 20
        elif "subuh" in low:
            hour = 5

    # relative day words
    day_offset = 0
    if "besok" in low:
        day_offset = 1
        matched.append("besok")
    elif "lusa" in low:
        day_offset = 2
        matched.append("lusa")
    elif "hari ini" in low or "nanti" in low:
        day_offset = 0
        matched.append("hari ini")
    elif "minggu depan" in low:
        day_offset = 7
        matched.append("minggu depan")

    # absolute date
    due: _dt.datetime | None = None
    for pattern, fmt in (
        (r"\b(\d{4})-(\d{2})-(\d{2})\b", "ymd"),
        (r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", "dmy"),
    ):
        found = re.search(pattern, low)
        if not found:
            continue
        a, b, c = (int(g) for g in found.groups())
        try:
            if fmt == "ymd":
                due = _dt.datetime(a, b, c, hour, minute, tzinfo=now.tzinfo)
            else:
                due = _dt.datetime(c, b, a, hour, minute, tzinfo=now.tzinfo)
        except ValueError:
            due = None
        if due:
            matched.append(found.group(0))
            break

    if due is None:
        due = (now + _dt.timedelta(days=day_offset)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        if due <= now and not rule:
            due += _dt.timedelta(days=1)

    # A "setiap tanggal 25" schedule must land on the 25th, whatever day today
    # happens to be. Roll forward (or to next month) until the day matches.
    if rule.get("freq") == "monthly" and rule.get("bymonthday"):
        want = int(rule["bymonthday"])
        if due.day != want:
            if want >= due.day:
                due = due.replace(day=min(want, _month_len(due)))
            else:
                due = _add_months(due, 1).replace(
                    day=min(want, _month_len(_add_months(due, 1)))
                )
            if due <= now:
                due = _add_months(due, 1).replace(
                    day=min(want, _month_len(_add_months(due, 1)))
                )

    # Only treat this as recurring if an actual recurrence was detected. A bare
    # time-of-day word ("besok pagi") must stay a one-off task.
    recurring = any(
        key in rule for key in ("freq", "interval", "bymonthday", "byweekday")
    )
    if recurring:
        rule["hour"] = hour
        rule["minute"] = minute
    rrule = _to_rrule(rule) if recurring else ""
    return {
        "due_at": due.timestamp(),
        "rrule": rrule,
        "matched": ", ".join(matched),
        "label": due.strftime("%Y-%m-%d %H:%M"),
    }


def _to_rrule(rule: dict[str, Any]) -> str:
    parts = [f"FREQ={rule.get('freq', 'DAILY').upper()}"]
    if rule.get("interval"):
        parts.append(f"INTERVAL={rule['interval']}")
    if rule.get("bymonthday"):
        parts.append(f"BYMONTHDAY={rule['bymonthday']}")
    if rule.get("byweekday") is not None:
        names = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
        parts.append(f"BYDAY={names[rule['byweekday']]}")
    parts.append(f"BYHOUR={rule.get('hour', 9)}")
    parts.append(f"BYMINUTE={rule.get('minute', 0)}")
    return ";".join(parts)


def _parse_rrule(rrule: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for chunk in (rrule or "").split(";"):
        if "=" not in chunk:
            continue
        key, _, value = chunk.partition("=")
        out[key.strip().upper()] = value.strip()
    return out


# --------------------------------------------------------------------------- #
# Recurrence
# --------------------------------------------------------------------------- #
def next_occurrence(
    after: float, rrule: str, hour: int = 9, minute: int = 0
) -> float | None:
    """Next firing time strictly after ``after``.

    Supports FREQ=DAILY/WEEKLY/MONTHLY/YEARLY with INTERVAL, BYMONTHDAY and
    BYDAY, plus the BYHOUR/BYMINUTE pair LifeOS writes itself. Anything more
    exotic returns ``None`` so the caller can stop rescheduling rather than loop.
    """
    if not rrule:
        return None
    spec = _parse_rrule(rrule)
    freq = spec.get("FREQ", "").upper()
    if freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return None

    try:
        interval = max(1, int(spec.get("INTERVAL", "1")))
    except ValueError:
        interval = 1

    bymonthday = None
    if spec.get("BYMONTHDAY"):
        try:
            bymonthday = int(spec["BYMONTHDAY"].split(",")[0])
        except ValueError:
            bymonthday = None

    byweekday = None
    if spec.get("BYDAY"):
        names = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
        byweekday = names.get(spec["BYDAY"].split(",")[0].upper())

    hh = int(spec.get("BYHOUR", hour or 9))
    mm = int(spec.get("BYMINUTE", minute or 0))

    base = _dt.datetime.fromtimestamp(after, _dt.timezone(_dt.timedelta(seconds=WIB)))
    cursor = base.replace(hour=hh % 24, minute=mm % 60, second=0, microsecond=0)
    if cursor <= base:
        cursor += _dt.timedelta(days=1)

    # Bounded search: 8 years of days is far past any sane schedule.
    for _ in range(8 * 366):
        if freq == "DAILY":
            if cursor > base and (byweekday is None or cursor.weekday() == byweekday):
                return cursor.timestamp()
            cursor += _dt.timedelta(days=interval)
        elif freq == "WEEKLY":
            if cursor > base and (byweekday is None or cursor.weekday() == byweekday):
                return cursor.timestamp()
            cursor += _dt.timedelta(days=7 * interval)
        elif freq == "MONTHLY":
            if cursor > base and (bymonthday is None or cursor.day == min(bymonthday, _month_len(cursor))):
                return cursor.timestamp()
            cursor = _add_months(cursor, interval)
        else:  # YEARLY
            if cursor > base and (
                bymonthday is None or cursor.day == min(bymonthday, _month_len(cursor))
            ):
                return cursor.timestamp()
            cursor = _add_months(cursor, 12 * interval)
    return None


def _month_len(when: _dt.datetime) -> int:
    return calendar.monthrange(when.year, when.month)[1]


def _add_months(when: _dt.datetime, months: int) -> _dt.datetime:
    month_index = when.month - 1 + months
    year = when.year + month_index // 12
    month = month_index % 12 + 1
    day = min(when.day, calendar.monthrange(year, month)[1])
    return when.replace(year=year, month=month, day=day)


def expand_rrule(start: float, rrule: str, count: int = 5) -> list[float]:
    """The next ``count`` occurrences after ``start``."""
    out: list[float] = []
    cursor = start
    for _ in range(count):
        nxt = next_occurrence(cursor, rrule)
        if nxt is None:
            break
        out.append(nxt)
        cursor = nxt
    return out


# --------------------------------------------------------------------------- #
# CRUD
# --------------------------------------------------------------------------- #
def add(
    title: str,
    *,
    notes: str = "",
    when: str = "",
    due_at: float | None = None,
    rrule: str = "",
    remind_at: float | None = None,
    lead_days: int = 0,
    kind: str = "task",
    priority: int = 2,
    tags: Iterable[str] | None = None,
    project: str = "",
    source: str = "lifeos",
    meta: dict | None = None,
) -> dict:
    """Create a task. ``when`` is a natural-language phrase parsed by :func:`parse_when`."""
    when = (when or "").strip()
    parsed: dict = {}
    if when and due_at is None and not rrule:
        parsed = parse_when(when)
        due_at = parsed["due_at"]
        rrule = parsed.get("rrule", "") or rrule
    elif when and due_at is None:
        parsed = parse_when(when)
        due_at = parsed["due_at"]

    if due_at is None:
        due_at = wib().replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
        if due_at <= time.time():
            due_at += 86400

    if remind_at is None:
        remind_at = due_at - max(0, lead_days) * 86400

    record = {
        "task_uid": make_uid("task", f"{title}|{due_at}|{rrule}"),
        "title": title.strip(),
        "notes": notes,
        "kind": kind,
        "status": "open",
        "priority": priority,
        "due_at": due_at,
        "rrule": rrule,
        "remind_at": remind_at,
        "tags": list(tags or []),
        "project": project,
        "source": source,
        "meta": {**({"parsed": parsed} if parsed else {}), **(meta or {})},
    }
    get_db().upsert_task(record)
    get_db().add_activity(
        "task",
        f"Tugas dibuat: {record['title']}",
        detail=parsed.get("matched", "") or None,
        project=project or None,
        ref=record["task_uid"],
    )
    log.info("tugas dibuat: %s (due %s)", record["title"], record["task_uid"])
    return get_db().get_task(record["task_uid"]) or record


def complete(task_uid: str, reschedule: bool = True) -> dict | None:
    """Mark done. A recurring task rolls forward to its next occurrence."""
    db = get_db()
    task = db.get_task(task_uid)
    if not task:
        return None

    db.execute(
        "UPDATE tasks SET status='done', completed_at=? WHERE task_uid=?",
        (time.time(), task_uid),
    )

    if reschedule and task.get("rrule"):
        nxt = next_occurrence(time.time(), task["rrule"])
        if nxt:
            db.execute(
                "UPDATE tasks SET status='open', due_at=?, remind_at=?, "
                "reminded_at=NULL, completed_at=NULL, repeat_count=repeat_count+1 "
                "WHERE task_uid=?",
                (nxt, nxt, task_uid),
            )
    db.add_activity("task", f"Tugas selesai: {task['title']}", ref=task_uid)
    return db.get_task(task_uid)


def drop(task_uid: str) -> bool:
    db = get_db()
    task = db.get_task(task_uid)
    db.delete_task(task_uid)
    if task:
        db.add_activity("task", f"Tugas dihapus: {task['title']}", ref=task_uid)
    return task is not None


def list_tasks(status: str = "open", limit: int = 100) -> list[dict]:
    return get_db().list_tasks(status=status, limit=limit, include_done=True)


def due(now: float | None = None) -> list[dict]:
    now = now if now is not None else time.time()
    return [
        t
        for t in list_tasks("open")
        if t.get("due_at") and t["due_at"] <= now + 3600
    ]


def overdue(now: float | None = None) -> list[dict]:
    now = now if now is not None else time.time()
    return [t for t in list_tasks("open") if t.get("due_at") and t["due_at"] < now]


def upcoming(days: int = 7) -> list[dict]:
    now = time.time()
    horizon = now + days * 86400
    out = [
        t
        for t in list_tasks("open")
        if t.get("due_at") and now <= t["due_at"] <= horizon
    ]
    out.sort(key=lambda t: t["due_at"])
    return out


def sweep() -> list[dict]:
    """Return reminders whose time has come and mark them as fired.

    Idempotent across restarts: a reminder is only returned if it has not been
    marked in the last five minutes, so a crash-and-restart cannot spam the user
    with the same message.
    """
    db = get_db()
    due_rows = db.due_reminders()
    for row in due_rows:
        db.execute(
            "UPDATE tasks SET reminded_at=? WHERE task_uid=?",
            (time.time(), row["task_uid"]),
        )
    return due_rows


if __name__ == "__main__":  # pragma: no cover
    from core.log import setup_logging

    setup_logging()
    print("Contoh jadwal yang dipahami LifeOS:\n")
    for phrase in (
        "Isi logbook setiap tanggal 25 jam 09:00",
        "Print logbook besok pagi",
        "Minta tanda tangan pembimbing setiap 3 hari jam 10:00",
        "Rekonsiliasi repo tiap minggu Senin",
        "Backup vault 2026-10-01 20:00",
    ):
        parsed = parse_when(phrase)
        print(f"  {phrase}")
        print(
            f"    -> {parsed['label']}  rrule={parsed['rrule'] or '(sekali)'}"
            f"  [{parsed['matched']}]\n"
        )
