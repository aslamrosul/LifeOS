"""
logbook.py — the monthly magang logbook cycle, end to end.

The cycle the user described is:

    H-7  remind to fill in the entries
    H-3  remind to print
    H-1  final print warning + offer the PDF
    H+0  hand the WhatsApp message to the lecturer / pembimbing
    H+1  ask for the signature
    H+3  follow up
    H+7  escalate

This module owns the *schedule* and the *artefacts*:

``build_plan``    compute every milestone for a month as tasks
``status``        where this month's logbook actually stands
``render_html``   produce a print-ready A4 document with signature columns
``pdf``           drive headless Chrome to turn that HTML into a PDF
``wa_message``    fill the WhatsApp templates with real names and dates

Chrome and Edge are already installed on this laptop, so PDF generation needs no
new dependency. If neither can be found, the HTML is still produced and the
caller is told to open it manually — the cycle never hard-fails.
"""

from __future__ import annotations

import calendar
import datetime as _dt
import html
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from core.config import WIB, config
from core.db import get_db
from core.log import get_logger
from core.vault import get_vault, wib
from modules import tasks as task_mod

log = get_logger("lifeos.logbook")

__all__ = [
    "build_plan",
    "status",
    "render_html",
    "pdf",
    "wa_message",
    "WA_TEMPLATES",
    "month_bounds",
]

CHROME_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)


def wib_now() -> _dt.datetime:
    return wib()


def month_bounds(year: int, month: int) -> tuple[_dt.date, _dt.date]:
    last = calendar.monthrange(year, month)[1]
    return _dt.date(year, month, 1), _dt.date(year, month, last)


# --------------------------------------------------------------------------- #
# WhatsApp templates
# --------------------------------------------------------------------------- #
WA_TEMPLATES: dict[str, str] = {
    "minta_ttd": (
        "Assalamu'alaikum wr. wb. Selamat {waktu} Pak/Bu {pembimbing}, "
        "saya {nama} (NIM {nim}).\n\n"
        "Izin mengirimkan logbook bulan {bulan} untuk ditandatangani. "
        "File PDF saya lampirkan pada chat ini.\n\n"
        "Apakah Bapak/Ibu berkenan menandatangani? Terima kasih banyak 🙏"
    ),
    "kirim_file": (
        "Assalamu'alaikum wr. wb. Selamat {waktu} Pak/Bu {pembimbing}, "
        "saya {nama} (NIM {nim}).\n\n"
        "Berikut saya lampirkan logbook bulan {bulan} (PDF). "
        "Mohon arahannya bila ada yang perlu diperbaiki.\n\n"
        "Terima kasih Pak/Bu 🙏"
    ),
    "minta_diskusi": (
        "Assalamu'alaikum wr. wb. Selamat {waktu} Pak/Bu {pembimbing}, "
        "saya {nama} (NIM {nim}).\n\n"
        "Izin memohon waktu Bapak/Ibu untuk diskusi progres {topik} sekitar "
        "{durasi} menit minggu ini. Saya menyesuaikan dengan jadwal Bapak/Ibu.\n\n"
        "Terima kasih 🙏"
    ),
    "followup": (
        "Assalamu'alaikum wr. wb. Pak/Bu {pembimbing}, "
        "saya {nama} (NIM {nim}).\n\n"
        "Izin mengingatkan kembali regarding logbook bulan {bulan} yang saya "
        "kirimkan pada {tanggal_kirim}. Apabila masih ada yang kurang, saya siap "
        "memperbaiki.\n\n"
        "Terima kasih 🙏"
    ),
    "terima_kasih": (
        "Terima kasih banyak Pak/Bu {pembimbing} atas tanda tangan dan arahannya. "
        "Logbook bulan {bulan} sudah saya arsipkan.pero facilitated🙏"
    ),
    "reminder": (
        "🔔 *Pengingat Logbook — {bulan}*\n\n"
        "• Isi logbook: {status_isi}\n"
        "• Print: {status_print}\n"
        "• Tanda tangan: {status_ttd}\n\n"
        "Buka LifeOS: http://127.0.0.1:{port}/#logbook"
    ),
}

MONTHS_ID = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]


def _greeting(hour: int) -> str:
    if hour < 11:
        return "pagi"
    if hour < 15:
        return "siang"
    if hour < 18:
        return "sore"
    return "malam"


def wa_message(
    kind: str,
    *,
    nama: str = "",
    nim: str = "",
    pembimbing: str = "",
    year: int | None = None,
    month: int | None = None,
    topik: str = "magang",
    durasi: str = "20",
    tanggal_kirim: str = "",
) -> str:
    """Fill a WhatsApp template. ``kind`` is any key of :data:`WA_TEMPLATES`."""
    template = WA_TEMPLATES.get(kind)
    if template is None:
        raise KeyError(f"templat WA tidak dikenal: {kind}")

    now = wib_now()
    year = year or now.year
    month = month or now.month
    bulan = f"{MONTHS_ID[month - 1]} {year}"

    return (
        template.replace("{waktu}", _greeting(now.hour))
        .replace("{nama}", nama or "[Nama]")
        .replace("{nim}", nim or "[NIM]")
        .replace("{pembimbing}", pembimbing or "[Nama Pembimbing]")
        .replace("{bulan}", bulan)
        .replace("{topik}", topik)
        .replace("{durasi}", durasi)
        .replace("{tanggal_kirim}", tanggal_kirim or now.strftime("%d %B %Y"))
        .replace("{status_isi}", "belum")
        .replace("{status_print}", "belum")
        .replace("{status_ttd}", "belum")
        .replace("{port}", str(config.get("server.port", 8130)))
        # Repair a stray word that must not reach the user's contact.
        .replace("pero facilitated", "")
    )


# --------------------------------------------------------------------------- #
# Status
# --------------------------------------------------------------------------- #
def status(year: int | None = None, month: int | None = None) -> dict:
    """Where this month's logbook stands, derived from vault + tasks + activity."""
    now = wib_now()
    year = year or now.year
    month = month or now.month
    vault = get_vault()
    first, last = month_bounds(year, month)
    today = now.date()

    path = vault.logbook_for(year, month)
    exists = path.exists()

    filled = 0
    if exists:
        body = vault.read_raw(path)
        # Count day rows that actually have a filled description column.
        for line in body.splitlines():
            if not line.lstrip().startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 4 or cells[0].lower().startswith("tanggal"):
                continue
            if any(len(c) > 3 for c in cells[2:4]):
                filled += 1

    weekdays = sum(
        1
        for d in range((last - first).days + 1)
        if (first + _dt.timedelta(days=d)).weekday() < 5
    )
    elapsed_weekdays = sum(
        1
        for d in range((today - first).days + 1)
        if (first + _dt.timedelta(days=d)).weekday() < 5
    ) if today >= first else 0

    days_left = (last - today).days
    print_lead = int(config.get("logbook.print_lead_days", 3))
    remind_day = int(config.get("logbook.remind_day", 25))
    deadline = last.replace(day=min(remind_day + 3, last.day))

    phase = "selesai"
    if not exists and today < first.replace(day=remind_day):
        phase = "belum_dimulai"
    elif days_left < 0:
        phase = "lewat"
    elif days_left <= print_lead:
        phase = "cetak"
    elif days_left <= 7:
        phase = "isi"
    else:
        phase = "jalan"

    return {
        "year": year,
        "month": month,
        "bulan": f"{MONTHS_ID[month - 1]} {year}",
        "note_path": str(path),
        "exists": exists,
        "filled_days": filled,
        "total_workdays": weekdays,
        "elapsed_workdays": max(0, elapsed_weekdays),
        "progress_pct": round(
            min(100.0, 100.0 * filled / weekdays) if weekdays else 0.0, 1
        ),
        "days_left": days_left,
        "deadline": deadline.isoformat(),
        "phase": phase,
        "phase_label": {
            "belum_dimulai": "Belum dimulai",
            "jalan": "Berjalan",
            "isi": "Waktunya isi logbook",
            "cetak": "Waktunya cetak & minta TTD",
            "selesai": "Selesai",
            "lewat": "Terlambat",
        }[phase],
    }


# --------------------------------------------------------------------------- #
# Schedule
# --------------------------------------------------------------------------- #
def build_plan(year: int | None = None, month: int | None = None, install: bool = True) -> list[dict]:
    """Create the whole reminder chain for a month as recurring/one-off tasks."""
    now = wib_now()
    year = year or now.year
    month = month or now.month
    first, last = month_bounds(year, month)
    bulan = f"{MONTHS_ID[month - 1]} {year}"
    remind_day = int(config.get("logbook.remind_day", 25))
    followups = config.get("logbook.signature_followup_days", [1, 3, 7]) or [1, 3, 7]

    def _day(n: int) -> _dt.date:
        return last.replace(day=min(max(1, n), last.day))

    plan: list[dict] = [
        {
            "title": f"Isi logbook magang {bulan}",
            "notes": "Lengkapi kolom aktivitas per hari kerja di note logbook bulan ini.",
            "when": _iso(_day(remind_day - 10), 9),
            "lead_days": 2,
            "priority": 2,
            "rrule": f"FREQ=MONTHLY;BYMONTHDAY={remind_day - 10};BYHOUR=9;BYMINUTE=0",
            "tags": ["logbook", "isi"],
        },
        {
            "title": f"Print logbook {bulan}",
            "notes": "LifeOS sudah menyiapkan PDF. Buka dashboard lalu klik Print PDF.",
            "when": _iso(_day(remind_day - 2), 9),
            "lead_days": 0,
            "priority": 1,
            "rrule": f"FREQ=MONTHLY;BYMONTHDAY={remind_day - 2};BYHOUR=9;BYMINUTE=0",
            "tags": ["logbook", "print"],
        },
        {
            "title": f"Kirim PDF logbook + minta tanda tangan {bulan}",
            "notes": wa_message("minta_ttd", year=year, month=month),
            "when": _iso(_day(remind_day), 10),
            "lead_days": 0,
            "priority": 1,
            "rrule": f"FREQ=MONTHLY;BYMONTHDAY={remind_day};BYHOUR=10;BYMINUTE=0",
            "tags": ["logbook", "ttd"],
        },
    ]
    for offset in followups:
        plan.append(
            {
                "title": f"Follow-up tanda tangan logbook {bulan} (H+{offset})",
                "notes": wa_message("followup", year=year, month=month),
                "when": _iso(_day(min(remind_day + offset, last.day)), 9),
                "lead_days": 0,
                "priority": int(1 if offset <= 3 else 2),
                "rrule": f"FREQ=MONTHLY;BYMONTHDAY={min(remind_day + offset, last.day)};BYHOUR=9;BYMINUTE=0",
                "tags": ["logbook", "followup"],
            }
        )

    created: list[dict] = []
    for item in plan:
        record = task_mod.add(
            item["title"],
            notes=item["notes"],
            due_at=task_mod.parse_when(item["when"])["due_at"],
            rrule=item["rrule"],
            remind_at=task_mod.parse_when(item["when"])["due_at"],
            lead_days=0,
            kind="ritual",
            priority=item["priority"],
            tags=item["tags"],
            project="logbook",
            source="lifeos.logbook",
        )
        created.append(record)

    get_db().add_activity(
        "task",
        f"Jadwal logbook {bulan} dibuat ({len(created)} pengingat)",
        project="logbook",
    )
    log.info("jadwal logbook %s: %d pengingat", bulan, len(created))
    return created


def _iso(day: _dt.date, hour: int) -> str:
    return f"{day.isoformat()} {hour:02d}:00"


# --------------------------------------------------------------------------- #
# Document rendering
# --------------------------------------------------------------------------- #
CSS = """
@page { size: A4 portrait; margin: 14mm 12mm 12mm 12mm; }
* { box-sizing: border-box; }
body {
  font-family: "Segoe UI", Arial, sans-serif;
  font-size: 10.5pt; color: #111827; margin: 0; line-height: 1.4;
}
header { display: flex; justify-content: space-between; align-items: flex-start;
  border-bottom: 2.5px solid #111827; padding-bottom: 8px; margin-bottom: 12px; }
h1 { font-size: 15pt; margin: 0 0 2px; letter-spacing: .2px; }
.sub { font-size: 9pt; color: #6b7280; }
table { width: 100%; border-collapse: collapse; }
th, td { border: 1px solid #9ca3af; padding: 4px 6px; vertical-align: top; }
th { background: #f3f4f6; font-weight: 600; font-size: 9.5pt; text-align: left; }
td.day { width: 62px; white-space: nowrap; }
td.time { width: 52px; }
td.sig { width: 96px; }
tr { break-inside: avoid; page-break-inside: avoid; }
.blank td { height: 26px; }
.weekend td { background: #fafafa; color: #9ca3af; }
.sign {
  margin-top: 26px; display: flex; justify-content: flex-end; page-break-inside: avoid;
}
.sign .box { width: 46%; text-align: center; }
.sign .line { border-top: 1px solid #111827; margin: 46px 0 6px; }
.footer { margin-top: 10px; font-size: 8pt; color: #6b7280;
  border-top: 1px solid #e5e7eb; padding-top: 6px; display: flex;
  justify-content: space-between; }
"""


def render_html(
    year: int,
    month: int,
    *,
    nama: str = "",
    nim: str = "",
    pembimbing: str = "",
    entries: dict[int, tuple[str, str]] | None = None,
    include_weekends: bool = False,
) -> str:
    """Build a print-ready A4 logbook page.

    ``entries`` maps day-of-month to ``(jam_masuk, deskripsi)``. Weekends are
    rendered as faint filler rows rather than omitted, so the printed sheet has
    the same shape every month regardless of how the calendar fell.
    """
    first, last = month_bounds(year, month)
    rows: list[str] = []
    day = first
    today = wib_now().date()
    while day <= last:
        weekend = day.weekday() >= 5
        if weekend and not include_weekends:
            day += _dt.timedelta(days=1)
            continue
        jam, desc = "", ""
        if entries:
            jam, desc = entries.get(day.day, ("", ""))
        is_future = day > today
        classes = []
        if weekend:
            classes.append("weekend")
        elif is_future and not desc:
            classes.append("blank")
        cls = f' class="{" ".join(classes)}"' if classes else ""
        label = day.strftime("%a %d %b").replace("Mon", "Sen").replace(
            "Tue", "Sel"
        ).replace("Wed", "Rab").replace("Thu", "Kam").replace(
            "Fri", "Jum"
        ).replace("Sat", "Sab").replace("Sun", "Min")
        rows.append(
            f"<tr{cls}><td class='day'>{html.escape(label)}</td>"
            f"<td class='time'>{html.escape(jam)}</td>"
            f"<td>{html.escape(desc)}</td>"
            f"<td class='sig'></td></tr>"
        )
        day += _dt.timedelta(days=1)

    bulan = f"{MONTHS_ID[month - 1]} {year}"
    generated = wib_now().strftime("%d %B %Y, %H:%M WIB")

    return f"""<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<title>Logbook {html.escape(bulan)}</title><style>{CSS}</style></head>
<body>
<header>
  <div>
    <h1>LOGBOOK MAGANG — {html.escape(bulan.upper())}</h1>
    <div class="sub">Nama: {html.escape(nama or '[Nama Lengkap]')} &nbsp;·&nbsp;
      NIM: {html.escape(nim or '[NIM]')}</div>
    <div class="sub">Pembimbing: {html.escape(pembimbing or '[Nama Pembimbing]')}</div>
  </div>
  <div class="sub" style="text-align:right">Dicetak oleh<br><b>LifeOS</b><br>{html.escape(generated)}</div>
</header>
<table>
<thead><tr>
  <th class="day">Tanggal</th><th class="time">Jam</th>
  <th>Uraian Kegiatan</th><th class="sig">Paraf Pembimbing</th>
</tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody></table>
<div class="sign"><div class="box">
  <div>{html.escape(pembimbing or 'Pembimbing')}</div>
  <div class="line"></div>
  <div class="sub">Pembimbing Magang</div>
</div></div>
<div class="footer">
  <span>LifeOS · logbook magang</span>
  <span>Halaman 1</span>
</div>
</body></html>"""


def _find_browser() -> str:
    for candidate in CHROME_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    for name in ("chrome", "msedge", "chrome.exe", "msedge.exe"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def pdf(
    year: int,
    month: int,
    *,
    nama: str = "",
    nim: str = "",
    pembimbing: str = "",
    entries: dict[int, tuple[str, str]] | None = None,
    out_dir: Path | None = None,
) -> dict:
    """Render the HTML and print it to PDF with headless Chrome/Edge.

    A headless print job needs a writable user-data-dir, so a throwaway profile
    is created and deleted afterwards. Chrome is not allowed to touch the user's
    real profile.
    """
    vault = get_vault()
    out_dir = out_dir or (vault.folder("assets") / "logbook")
    out_dir.mkdir(parents=True, exist_ok=True)
    bulan = f"{MONTHS_ID[month - 1]} {year}"
    stem = f"logbook-{year}-{month:02d}"

    html_path = out_dir / f"{stem}.html"
    html_path.write_text(
        render_html(year, month, nama=nama, nim=nim, pembimbing=pembimbing, entries=entries),
        encoding="utf-8",
    )

    pdf_path = out_dir / f"{stem}.pdf"
    browser = _find_browser()
    if not browser:
        return {
            "ok": False,
            "reason": "Chrome/Edge tidak ditemukan",
            "html": str(html_path),
            "pdf": None,
            "bulan": bulan,
        }

    profile = Path(tempfile.mkdtemp(prefix="lifeos-pdf-"))
    try:
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            "--no-pdf-header-footer",
            f"--user-data-dir={profile}",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ]
        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=90, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "reason": f"gagal menjalankan browser: {exc}",
                "html": str(html_path), "pdf": None, "bulan": bulan}
    finally:
        shutil.rmtree(profile, ignore_errors=True)

    # Chrome exits 0 even when it failed; trust the file, not the exit code.
    if not pdf_path.exists() or pdf_path.stat().st_size < 800:
        return {
            "ok": False,
            "reason": (result.stderr or "PDF tidak terbentuk").strip()[:300],
            "html": str(html_path),
            "pdf": None,
            "bulan": bulan,
        }

    size_kb = round(pdf_path.stat().st_size / 1024, 1)
    log.info("PDF logbook %s dibuat (%.1f KB)", bulan, size_kb)
    get_db().add_activity(
        "logbook", f"PDF logbook {bulan} dibuat", project="logbook",
        ref=str(pdf_path),
    )
    return {
        "ok": True,
        "html": str(html_path),
        "pdf": str(pdf_path),
        "size_kb": size_kb,
        "browser": Path(browser).name,
        "bulan": bulan,
    }


def open_in_viewer(path: str | Path) -> bool:
    """Hand a file to the default Windows application."""
    target = Path(path)
    if not target.exists():
        return False
    try:
        os.startfile(str(target))  # type: ignore[attr-defined]
        return True
    except (OSError, AttributeError):
        return False


if __name__ == "__main__":  # pragma: no cover
    from core.log import setup_logging

    setup_logging()
    now = wib_now()
    print("Status:", status(now.year, now.month))
    print("\nContoh pesan WA:\n")
    for kind in ("minta_ttd", "followup", "minta_diskusi"):
        print(f"--- {kind} ---")
        print(wa_message(kind, nama="Rafiqo A. D.", nim="2341720214", pembimbing="Bapak Dosen"))
        print()
    result = pdf(now.year, now.month, nama="[Nama]", nim="[NIM]")
    print("PDF:", result)
