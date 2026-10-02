"""
cli.py — the command line for LifeOS.

Design rule: every command works *without* the daemon running. The daemon only
adds background scheduling and Telegram long-polling. That matters because the
user will type ``lifeos note "..."`` from a terminal inside a coding session and
should not have to care whether a background process is alive.

Commands are grouped by verb:
    status / doctor / scan          what is going on
    agents / sessions / repos       look things up
    note / task / tasks / done      create and manage
    logbook / pdf / wa              the monthly magang cycle
    insight / insights / search     capture and recall
    digest                          the daily summary
    serve / start / stop            the daemon
    telegram setup / test           notifications
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

# Allow running as `python lifeos.py` from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.config import APP_VERSION, config  # noqa: E402
from core.compat import PLATFORM_NAME as _PLATFORM_NAME  # noqa: E402
from core.compat import launcher_hint as _launcher_hint  # noqa: E402
from core.log import get_logger, make_console_utf8, setup_logging  # noqa: E402

_LAUNCHER = _launcher_hint("assistant")

log = get_logger("lifeos.cli")

BOLD = "\x1b[1m"
DIM = "\x1b[2m"
RESET = "\x1b[0m"
GREEN = "\x1b[32m"
YELLOW = "\x1b[33m"
RED = "\x1b[31m"
CYAN = "\x1b[36m"


def _print(data, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return
    if isinstance(data, str):
        print(data)
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _table(rows: list[dict], columns: list[tuple[str, str]]) -> None:
    """columns = [(key, header)] — a plain aligned table, no dependency.

    Values under ``_when_keys`` are pre-formatted, because the caller knows
    which columns hold epoch timestamps and the table does not.
    """
    if not rows:
        print(f"{DIM}  (kosong){RESET}")
        return
    for row in rows:
        for key in ("last_active", "updated_at", "mtime", "due_at", "created_at"):
            if row.get(key):
                row[key] = _when(row[key])
    widths = {}
    for key, header in columns:
        widths[key] = max(
            len(header),
            *(len(_cell(r.get(key))) for r in rows),
        )
    header_line = "  " + "  ".join(
        header.ljust(widths[key]) for key, header in columns
    )
    print(f"{DIM}{header_line}{RESET}")
    print(f"{DIM}  {'  '.join('-' * widths[key] for key, _ in columns)}{RESET}")
    for row in rows:
        line = "  " + "  ".join(
            _cell(row.get(key)).ljust(widths[key]) for key, _ in columns
        )
        print(line)


def _cell(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "ya" if value else "tidak"
    text = str(value).replace("\n", " ")
    return text if len(text) <= 60 else text[:57] + "..."


def _when(epoch) -> str:
    if not epoch:
        return "-"
    from core.vault import wib

    return wib().fromtimestamp(epoch).strftime("%d %b %H:%M")


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def detect_source() -> str:
    """Work out which agent is calling us, from the environment.

    The bridge tells every agent to run the same command, so LifeOS has to name
    the caller itself rather than rely on a --source flag nobody will remember.
    """
    import os

    probes = (
        ("CLAUDECODE", "claude"), ("CLAUDE_CODE", "claude"),
        ("CODEX_SANDBOX", "codex"), ("CODEX_HOME", "codex"),
        ("CLINE_ACTIVE", "cline"), ("WORKBUDDY_HOME", "workbuddy"),
        ("ANTIGRAVITY_HOME", "antigravity"),
        ("OPENCODE", "opencode"), ("OPENCODE_SESSION", "opencode"),
    )
    for key, name in probes:
        if os.environ.get(key):
            return name

    term = (os.environ.get("TERM_PROGRAM") or "").lower()
    if "opencode" in term or os.environ.get("OPENCODE_BIN_PATH"):
        return "opencode"
    if "vscode" in term or os.environ.get("VSCODE_PID"):
        return "vscode"

    editor = (os.environ.get("VSCODE_CWD") or os.environ.get("TERM_PROGRAM_VERSION") or "").lower()
    if "antigravity" in editor:
        return "antigravity"

    return "manual"


def cmd_log(args) -> int:
    """Canonical activity log. This is what every agent calls."""
    from core.vault import get_vault

    title = " ".join(args.title).strip()
    if not title:
        print(f"  {RED}Judul task kosong.{RESET}")
        return 2
    if not (args.summary or "").strip():
        print(f"  {YELLOW}Catatan: --summary kosong, log tetap dibuat.{RESET}")

    source = args.source or detect_source()
    files = [f.strip() for f in (args.files or "").split(",") if f.strip()]
    decisions = [d for d in (args.decisions or []) if d.strip()]
    next_steps = [n for n in (args.next_step or []) if n.strip()]

    path = get_vault().log_task(
        title=title,
        summary=args.summary or "",
        source=source,
        project=args.project or "umum",
        files_changed=files,
        prompt=args.prompt or "",
        decisions=decisions,
        next_steps=next_steps,
        tags=args.tag or [],
    )
    print(f"  {GREEN}Log tersimpan{RESET} [{source}] {path.name}")
    print(f"  {DIM}{path}{RESET}")
    return 0


def cmd_bridge(args) -> int:
    """Install or inspect the LifeOS instruction block in agent configs."""
    from agents.bridge import install, status, uninstall

    if args.action == "status":
        print()
        for row in status():
            mark = f"{GREEN}OK  {RESET}" if row["installed"] else (
                f"{YELLOW}--  {RESET}" if row["config_exists"] else f"{DIM}none{RESET}"
            )
            print(f"  [{mark}] {row['label']:<14}{DIM}{row['path']}{RESET}")
        print()
        return 0

    if args.action == "remove":
        rows = uninstall(dry_run=not args.apply)
        print(f"  {len(rows)} berkas dibersihkan.")
        return 0

    rows = install(dry_run=not args.apply)
    print()
    print(f"  LifeOS bridge — {'DRY RUN' if not args.apply else 'LIVE'}")
    print(f"  {'=' * 58}")
    for row in rows:
        mark = {"created": "+", "updated": "~", "unchanged": "=", "skipped": "-"}.get(
            row["action"], "?"
        )
        color = GREEN if row["action"] in ("created", "updated") else DIM
        print(f"  [{color}{mark}{RESET}] {row['label']:<14}{row['action']:<10}{row['path']}")
    print()
    if not args.apply:
        print("  Jalankan ulang dengan --apply untuk menulis.")
    print()
    return 0


def cmd_status(args) -> int:
    from agents.detect import detect_drives
    from core.db import get_db
    from notify.telegram import get_bot

    db = get_db()
    agents = [a for a in db.list_agents() if a.get("installed")]
    repos = db.list_repos(limit=500)
    open_tasks = db.list_tasks("open", limit=50)
    sessions = len(db.recent_sessions(limit=99999))
    notes = int(db.scalar("SELECT COUNT(*) FROM notes", (), 0) or 0)
    disks = detect_drives()
    bot = get_bot()

    # `--json` wajib benar-benar mengeluarkan JSON (bukan teks yang
    # setengah sunyi) — dipakai integrasi & suite verify_cli.
    if args.json:
        return _print({
            "agents": len(agents),
            "repos": len(repos),
            "sessions": sessions,
            "notes": notes,
            "tasks_open": len(open_tasks),
            "disks": disks,
            "telegram": bool(bot.configured),
            "vault": str(config.vault),
            "home": str(config.state_dir),
        }, True) or 0

    print()
    print(f"  {BOLD}LifeOS{RESET} {DIM}— sistem operasi pribadi{RESET}")
    print(f"  {DIM}{'=' * 58}{RESET}")
    print(f"  Agent AI terpasang : {BOLD}{len(agents)}{RESET}")
    print(f"  Repo git dilacak   : {BOLD}{len(repos)}{RESET}")
    print(f"  Sesi terindeks     : {BOLD}{sessions}{RESET}")
    print(f"  Catatan vault      : {BOLD}{notes}{RESET}")
    print(f"  Tugas aktif        : {BOLD}{len(open_tasks)}{RESET}")

    print()
    for disk in disks:
        if disk["drive"] not in ("C:\\", "D:\\"):
            continue
        flag = ""
        if disk["drive"] == "C:\\" and disk["used_pct"] > 90:
            flag = f"  {RED}<-- PENUH, bersihkan!{RESET}"
        print(
            f"  {disk['drive']:<5} {disk['used_pct']:>5.1f}% terpakai, "
            f"sisa {disk['free'] / (1024**3):>6.2f} GB{flag}"
        )

    print(
        "  Telegram           : "
        + (f"{GREEN}aktif{RESET}" if bot.configured else f"{YELLOW}belum dikonfigurasi{RESET}")
    )
    print()
    if not args.json:
        from modules.digest import build_digest

        print(build_digest(as_text=True))
    return 0


def _daemon_status() -> tuple[bool, str]:
    """Dashboard hidup di port? (GET / — daemon idempoten, boleh dobel.)"""
    import urllib.error
    import urllib.request

    port = int(config.get("server.port") or 8130)
    url = f"http://127.0.0.1:{port}/"
    try:
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            return True, f"{url} -> HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        return True, f"{url} -> HTTP {exc.code}"     # ada yang jawab = hidup
    except Exception as exc:
        return False, f"{url} ({exc.__class__.__name__})"


def _assistant_status() -> tuple[bool, str]:
    """Proses desk/assistant.py — pemilik tray + thread hotkey."""
    from core.compat import launcher_hint, running_pids

    pids = running_pids("assistant.py")
    if pids:
        return True, "PID " + ", ".join(str(p) for p in pids)
    return False, f"tak berjalan ({launcher_hint('assistant')})"


def _hotkey_status() -> tuple[bool, str]:
    """Jendela tak terlihat 'LifeOS Hotkey' tempat RegisterHotKey bersemayam."""
    from core.compat import IS_WIN, PLATFORM_NAME

    if not IS_WIN:
        # RegisterHotKey itu API Windows. Di Linux/macOS asisten memakai
        # pynput (opsional); kalau tak terpasang, hotkey global memang off.
        return True, f"n/a di {PLATFORM_NAME} (via pynput bila terpasang)"
    import ctypes
    from ctypes import wintypes

    try:
        u32 = ctypes.windll.user32
        u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u32.FindWindowW.restype = wintypes.HWND
        hwnd = u32.FindWindowW(None, "LifeOS Hotkey")
    except Exception as exc:
        return False, f"gagal cek: {exc.__class__.__name__}"
    if hwnd:
        return True, "jendela hotkey aktif (Ctrl+Alt+K)"
    return False, "tak ada — mode polling atau asisten belum jalan"


def _vbs_status() -> tuple[bool, str]:
    """BOM di depan .vbs bikin WSH error 800A0408 tiap login (pernah kejadian)."""
    import os

    from core.compat import IS_WIN, launcher_hint

    if not IS_WIN:
        return True, f"n/a — peluncur {launcher_hint('installer')}"
    repo = Path(__file__).resolve().parent / "lifeos-daemon.vbs"
    startup = Path(os.environ.get("APPDATA", "")) / (
        r"Microsoft\Windows\Start Menu\Programs\Startup\LifeOS.vbs")
    masalah: list[str] = []
    for path in (repo, startup):
        if not path.is_file():
            continue                          # memang belum terpasang
        try:
            head = path.read_bytes()[:3]
        except OSError as exc:
            masalah.append(f"{path.name}: {exc}")
            continue
        if head == b"\xef\xbb\xbf":
            masalah.append(f"{path.name}: ada BOM")
    if masalah:
        return False, "; ".join(masalah)
    checked = "lifeos-daemon.vbs" + (
        " + LifeOS.vbs startup" if startup.is_file() else "")
    return True, f"tanpa BOM ({checked})"


def cmd_doctor(args) -> int:
    """Environment health check. Never mutates anything."""
    import shutil
    import sqlite3

    from core.db import get_db
    from core.vault import get_vault

    results: list[tuple[str, bool, str]] = []

    results.append(("Python >= 3.10", sys.version_info >= (3, 10), sys.version.split()[0]))
    results.append(("Sistem operasi", True,
                    f"{_PLATFORM_NAME} ({sys.platform})"))
    results.append(("sqlite3", True, sqlite3.sqlite_version))

    vault = get_vault()
    results.append(
        ("Vault Obsidian", vault.exists, str(vault.root))
    )
    try:
        vault.ensure()
        writable = vault.folder("inbox").is_dir()
    except OSError:
        writable = False
    results.append(("Vault bisa ditulis", writable, str(vault.folder("inbox"))))

    try:
        db = get_db()
        db.scalar("SELECT 1")
        db_ok, db_note = True, str(get_db().path)
    except Exception as exc:
        db_ok, db_note = False, str(exc)
    results.append(("Database LifeOS", db_ok, db_note))

    from core.compat import find_browser

    browser = find_browser()
    results.append(("Chrome/Edge (untuk PDF)", bool(browser), browser or "tidak ditemukan"))

    from agents.detect import detect_all

    known, auto = detect_all(include_auto=True)
    installed = [r for r in known + auto if r.get("installed")]
    results.append(("Agent terdeteksi", bool(installed), f"{len(installed)} agent"))

    from notify.telegram import get_bot

    bot = get_bot()
    results.append(("Telegram", bot.configured, "aktif" if bot.configured else "belum diset"))

    results.append(("Daemon (dashboard)", *_daemon_status()))
    results.append(("Asisten desktop", *_assistant_status()))
    results.append(("Hotkey Ctrl+Alt+K", *_hotkey_status()))
    results.append(("Launcher VBS", *_vbs_status()))

    for tool in ("git", "opencode", "claude", "node"):
        found = shutil.which(tool)
        results.append((f"CLI {tool}", bool(found), found or "tidak ada di PATH"))

    print()
    print(f"  {BOLD}LifeOS doctor{RESET}")
    print(f"  {DIM}{'=' * 58}{RESET}")
    for label, ok, note in results:
        mark = f"{GREEN}OK  {RESET}" if ok else f"{YELLOW}WARN{RESET}"
        print(f"  [{mark}] {label:<28}{DIM}{note}{RESET}")
    print()
    failed = [r for r in results if not r[1]]
    if failed:
        print(f"  {YELLOW}{len(failed)} item perlu perhatian.{RESET}")
    else:
        print(f"  {GREEN}Semua siap.{RESET}")
    return 0


def cmd_backup(args) -> int:
    """Cadangkan ~/.lifeos ke zip (tanpa rahasia, kecuali --with-secrets)."""
    from core.backup import backup

    try:
        zip_path = backup(out_dir=args.out, with_secrets=args.with_secrets)
    except (OSError, ValueError) as exc:
        print(f"  {YELLOW}Gagal:{RESET} {exc}")
        return 1
    size_kb = zip_path.stat().st_size / 1024
    print()
    print(f"  {GREEN}Cadangan tersimpan{RESET}")
    print(f"  {DIM}{zip_path}{RESET}")
    print(f"  {DIM}{size_kb:,.0f} KB | "
          f"{'SERTA secrets.json' if args.with_secrets else 'rahasia TIDAK ikut'}"
          f"{RESET}")
    print()
    print(f"  Pulihkan dengan: {BOLD}lifeos restore \"{zip_path}\"{RESET}")
    print()
    return 0


def cmd_restore(args) -> int:
    """Pulihkan ~/.lifeos dari zip hasil lifeos backup."""
    from core.backup import restore

    try:
        written, safety, skipped = restore(args.zip, yes=args.yes,
                                           force=args.force)
    except FileNotFoundError as exc:
        print(f"  {YELLOW}Tidak ada:{RESET} {exc}")
        return 1
    except ValueError as exc:
        print(f"  {YELLOW}Zip ditolak:{RESET} {exc}")
        return 1
    except RuntimeError as exc:
        if str(exc) == "dibatalkan":
            print(f"  {DIM}Dibatalkan. Tidak ada yang diubah.{RESET}")
        else:
            print(f"  {YELLOW}Ditolak:{RESET} {exc}")
        return 1
    except OSError as exc:
        print(f"  {YELLOW}Gagal memulihkan:{RESET} {exc}")
        return 1

    print()
    print(f"  {GREEN}Pemulihan selesai:{RESET} {len(written)} berkas ditulis")
    print(f"  {DIM}Cadangan kondisi sebelum restore:{RESET} {safety}")
    if skipped:
        print(f"  {DIM}{len(skipped)} berkas log tidak disentuh "
              f"(berkas sedang berjalan).{RESET}")
    if any(n == "secrets.json" for n in written):
        print(f"  {YELLOW}Isi zip memuat secrets.json — rahasia ikut "
              f"ditimpa.{RESET}")
    else:
        print(f"  {DIM}secrets.json tidak ada di zip: rahasia lama "
              f"dipertahankan.{RESET}")
    print()
    print(f"  {DIM}Bila asisten sudah berjalan, mulai ulang: "
          f"{_LAUNCHER}{RESET}")
    print()
    return 0


def cmd_scan(args) -> int:
    from core.sync import full_sync

    result = full_sync(deep=args.deep)
    print()
    if args.json:
        _print(result, True)
    else:
        for key, value in result.items():
            if key != "stages":
                print(f"  {key:<16} {value}")
    return 0


def cmd_agents(args) -> int:
    """List agents.

    Reads the SQLite index by default. A live probe is available with --live,
    but it is the wrong default here: the cheap probe deliberately reports the
    session count of a SQLite-backed agent as "unknown", so a live listing
    would silently omit the very agent with the most history.
    """
    from agents.detect import detect_all
    from core.db import get_db

    if args.live:
        known, auto = detect_all(include_auto=True)
        records = [dict(r) for r in known + auto if r.get("installed")]
    else:
        records = [dict(r) for r in get_db().list_agents() if r.get("installed")]
        if not records:
            # Hanya pindai AGENT — tahap repo bisa memakan puluhan detik
            # dan membuat `lifeos agents` tampak macet. Sisanya dipasang
            # lewat `lifeos scan`.
            print(f"  {YELLOW}Index kosong. Memindai agent...{RESET}\n")
            from core.sync import sync

            sync(stages=("agents",))
            records = [dict(r) for r in get_db().list_agents() if r.get("installed")]

    if not args.all:
        with_sessions = [r for r in records if (r.get("sessions") or 0) > 0]
        records = with_sessions or records

    if args.json:
        return _print(records, True) or 0
    _table(
        sorted(records, key=lambda r: (r.get("family", ""), r.get("name", ""))),
        [("name", "AGENT"), ("kind", "JENIS"), ("version", "VERSI"),
         ("sessions", "SESI"), ("last_active", "TERAKHIR"), ("family", "FAMILI")],
    )
    print()
    print(f"  {DIM}total {len(records)} agent{RESET}")
    return 0


def cmd_sessions(args) -> int:
    from agents.sessions import read_all, read_agent_sessions

    if args.agent:
        records = [r.to_row() for r in read_agent_sessions(args.agent, args.limit)]
    else:
        records = [rec.to_row()
                   for group in read_all(args.limit).values() for rec in group]
        records.sort(key=lambda r: r.get("updated_at") or 0, reverse=True)
        records = records[: args.limit]

    if args.json:
        return _print(records, True) or 0
    for rec in records:
        title = _cell(rec.get("title"))
        print(
            f"  {DIM}{_when(rec.get('updated_at')):<14}{RESET}"
            f"{CYAN}{rec.get('agent_id', '?'):<12}{RESET}{title}"
        )
    print()
    print(f"  {DIM}total {len(records)} sesi{RESET}")
    return 0


def cmd_repos(args) -> int:
    from core.db import get_db

    records = get_db().list_repos(limit=args.limit)
    if args.json:
        return _print(records, True) or 0
    print()
    for rec in records:
        dirty = f" {YELLOW}*{rec['dirty_files']}{RESET}" if rec.get("dirty_files") else ""
        subject = _cell((rec.get("meta") or {}).get("subject"))
        print(
            f"  {DIM}{_when(rec.get('last_commit_at')):<14}{RESET}"
            f"{rec.get('name', '?'):<26}{DIM}{rec.get('branch', ''):<14}{RESET}{subject}{dirty}"
        )
    print()
    print(f"  {DIM}total {len(records)} repo{RESET}")
    return 0


def cmd_note(args) -> int:
    from modules import insights

    text = " ".join(args.text).strip()
    if not text:
        print(f"  {RED}Teks insight kosong.{RESET}")
        return 2
    result = insights.capture(
        text,
        source=args.source,
        tags=args.tag or [],
        title=args.title or "",
        url=args.url or "",
        project=args.project or "umum",
    )
    print(f"  {GREEN}Tersimpan{RESET} {result['path']}")
    if result["tags"]:
        print(f"  {DIM}tag: {' '.join('#' + t for t in result['tags'])}{RESET}")
    return 0


def cmd_task(args) -> int:
    from modules import tasks as task_mod

    text = " ".join(args.text).strip()
    if not text:
        print(f"  {RED}Judul tugas kosong.{RESET}")
        return 2
    record = task_mod.add(
        text,
        when=args.when or "",
        notes=args.notes or "",
        priority=args.priority,
        tags=args.tag or [],
        project=args.project or "",
        kind="ritual" if args.rrule else "task",
        source="cli",
    )
    from core.vault import wib

    when = wib().fromtimestamp(record["due_at"]).strftime("%A, %d %B %Y %H:%M")
    print(f"  {GREEN}Tugas dibuat{RESET}")
    print(f"  {record['title']}")
    print(f"  {DIM}jatuh tempo: {when} WIB{RESET}")
    if record.get("rrule"):
        print(f"  {DIM}berulang   : {record['rrule']}{RESET}")
    return 0


def cmd_tasks(args) -> int:
    from modules import tasks as task_mod

    rows = task_mod.list_tasks(args.status, limit=args.limit)
    if args.json:
        return _print(rows, True) or 0
    now = time.time()
    print()
    for index, row in enumerate(rows, 1):
        late = (row.get("due_at") or 0) < now
        flag = f"{RED}lewat{RESET}" if late else ""
        repeat = f" {CYAN}[berulang]{RESET}" if row.get("rrule") else ""
        print(
            f"  {index:>3}. {row['title']}{repeat}\n"
            f"       {DIM}{_when(row.get('due_at'))} WIB {flag}{RESET}"
        )
    print()
    print(f"  {DIM}{len(rows)} tugas{RESET}")
    return 0


def cmd_done(args) -> int:
    from modules import tasks as task_mod

    rows = task_mod.list_tasks("open", limit=200)
    if not 1 <= args.number <= len(rows):
        print(f"  {RED}Tugas nomor {args.number} tidak ada.{RESET} (total {len(rows)})")
        return 2
    record = task_mod.complete(rows[args.number - 1]["task_uid"])
    if not record:
        print(f"  {RED}Gagal menandai selesai.{RESET}")
        return 1
    print(f"  {GREEN}Selesai{RESET} {record['title']}")
    if record.get("rrule") and record.get("status") == "open":
        print(f"  {DIM}diulang ke {_when(record.get('due_at'))}{RESET}")
    return 0


def cmd_logbook(args) -> int:
    from modules import logbook as logbook_mod
    from core.vault import wib

    now = wib()
    if args.action == "plan":
        created = logbook_mod.build_plan(now.year, now.month)
        print(f"  {GREEN}{len(created)} pengingat dibuat{RESET}")
        for record in created:
            print(f"    - {record['title']}")
        return 0

    status = logbook_mod.status(now.year, now.month)
    if args.json:
        return _print(status, True) or 0
    print()
    print(f"  {BOLD}Logbook {status['bulan']}{RESET}")
    print(f"  {DIM}{'=' * 58}{RESET}")
    print(f"  Status          : {status['phase_label']}")
    print(f"  Terisi          : {status['filled_days']}/{status['total_workdays']} hari ({status['progress_pct']}%)")
    print(f"  Sisa waktu      : {status['days_left']} hari (batas {status['deadline']})")
    print(f"  Note            : {status['note_path']}")
    if not status["exists"]:
        print(f"  {DIM}Belum ada note. LifeOS bisa membuat PDF kosong untuk dicetak:{RESET}")
        print(f"  {DIM}  lifeos pdf{RESET}")
    print()
    return 0


def cmd_pdf(args) -> int:
    from modules import logbook as logbook_mod
    from core.vault import wib

    now = wib()
    result = logbook_mod.pdf(
        now.year, now.month,
        nama=args.nama or "", nim=args.nim or "", pembimbing=args.pembimbing or "",
    )
    if not result.get("ok"):
        print(f"  {RED}Gagal:{RESET} {result.get('reason')}")
        print(f"  {DIM}HTML tetap dibuat: {result.get('html')}{RESET}")
        return 1
    print(f"  {GREEN}PDF siap{RESET} ({result['size_kb']} KB, {result['browser']})")
    print(f"  {result['pdf']}")
    if args.print:
        from modules.logbook import open_in_viewer

        open_in_viewer(result["pdf"])
    return 0


def cmd_wa(args) -> int:
    from modules import logbook as logbook_mod

    message = logbook_mod.wa_message(
        args.kind,
        nama=args.nama or "", nim=args.nim or "", pembimbing=args.pembimbing or "",
        topik=args.topik or "magang", durasi=args.durasi or "20",
    )
    print()
    print(message)
    print()
    if args.copy:
        try:
            import subprocess

            subprocess.run(["clip"], input=message.encode("utf-16-le"), check=True)
            print(f"  {GREEN}Tersalin ke clipboard{RESET}")
        except Exception as exc:
            print(f"  {YELLOW}Gagal menyalin otomatis ({exc}); salin manual.{RESET}")
    return 0


def cmd_quick(args) -> int:
    """`lifeos quick <teks|link>` — simpan cepat tanpa banyak opsi.

    Dulu parser `quick` menunjuk ke cmd_insights yang membaca args.quick
    yang tak pernah ada -> AttributeError. Handler sendiri, tegas.
    """
    from modules import insights

    result = insights.quick(args.text, source="quick")
    print(f"  {GREEN}Tersimpan{RESET} {result['name']}")
    return 0


def cmd_insights(args) -> int:
    from modules import insights

    quick = getattr(args, "quick", None)
    if quick:
        result = insights.quick(quick, source="quick")
        print(f"  {GREEN}Tersimpan{RESET} {result['name']}")
        return 0
    rows = insights.list_insights(limit=args.limit)
    if args.json:
        return _print(rows, True) or 0
    for row in rows:
        tags = " ".join("#" + t for t in (row.get("tags") or [])[:4])
        print(f"  {DIM}{_when(row['mtime']):<14}{RESET}{_cell(row['title'])}  {DIM}{tags}{RESET}")
    print()
    print(f"  {DIM}{len(rows)} insight{RESET}")
    return 0


def cmd_search(args) -> int:
    from core.vault import get_vault

    results = get_vault().search(" ".join(args.term), limit=args.limit)
    for row in results:
        print(f"  {CYAN}{row['path']}{RESET}")
        print(f"    {_cell(row['title'])}")
        print(f"    {DIM}{_cell(row['excerpt'])}{RESET}")
    print()
    print(f"  {DIM}{len(results)} hasil{RESET}")
    return 0


def cmd_digest(args) -> int:
    from modules.digest import build_digest

    print()
    print(build_digest())
    return 0


def cmd_focus(args) -> int:
    from modules.focus import day_start, fmt_dur, recorder, recent, summary

    days = max(1, int(args.days or 1))
    since = day_start(days - 1)
    now = time.time()

    by_app = summary(since, now, group="proc")
    by_task = summary(since, now, group="task")
    log_rows = recent(args.limit)

    label = "hari ini" if days == 1 else f"{days} hari terakhir"
    print()
    print(f"  {BOLD}Aktivitas laptop{RESET} {DIM}— {label}{RESET}")
    print(f"  {DIM}{'=' * 58}{RESET}")
    # recorder jalan di proses daemon — di sini cukup deteksi rekaman segar
    fresh = bool(log_rows) and (now - (log_rows[0]["end_at"] or 0)) <= 120
    if recorder.running:
        state = f"{GREEN}aktif{RESET}"
    elif fresh:
        state = f"{GREEN}aktif{RESET} {DIM}(via daemon){RESET}"
    else:
        state = f"{YELLOW}mati{RESET}"
    total = sum(int(r["sec"] or 0) for r in by_app)
    print(f"  Pencatat          : {state} "
          f"{DIM}(tiap {config.get('focus.interval_sec', 5)} dtk){RESET}")
    print(f"  Total fokus       : {BOLD}{fmt_dur(total)}{RESET} di {len(by_app)} aplikasi")

    if by_app:
        print()
        print(f"  {DIM}Per aplikasi:{RESET}")
        for row in by_app[:12]:
            sec = int(row["sec"] or 0)
            pct = (100.0 * sec / total) if total else 0.0
            print(f"    {_cell(row['proc']):<26} {fmt_dur(sec):>9}  {pct:>4.0f}%")

    if by_task:
        print()
        print(f"  {DIM}Per task (judul jendela):{RESET}")
        for row in by_task[: args.limit]:
            sec = int(row["sec"] or 0)
            print(f"    {fmt_dur(sec):>9}  {_cell(row['proc']):<20} {_cell(row['title'])}")

    if log_rows:
        print()
        print(f"  {DIM}Log terbaru:{RESET}")
        for row in log_rows:
            dur = int((row["end_at"] or 0) - (row["start_at"] or 0))
            print(f"    {_when(row['start_at'])}  {fmt_dur(dur):>8}  "
                  f"{_cell(row['proc']):<20} {_cell(row['title'])}")

    if not by_app and not log_rows:
        print()
        print(f"  {DIM}Belum ada data — daemon (lifeos serve) yang mencatat otomatis.{RESET}")
        print(f"  {DIM}Buka dashboard -> panel Aktivitas untuk melihat log.{RESET}")
    print()
    return 0


def cmd_setup(args) -> int:
    """Wizard kesan pertama: vault, Telegram (opsional), tutorial."""
    from desk import setup_wizard

    return int(setup_wizard.cmd_entry(args) or 0)


def cmd_serve(args) -> int:
    from core.server import serve
    from core.sync import sync_async
    from notify.telegram import get_bot

    config.ensure_dirs()
    host = args.host or config.get("server.host", "127.0.0.1")
    port = args.port or int(config.get("server.port", 8130))

    httpd = serve(host, port, open_browser=args.open)
    url = f"http://{host}:{httpd.server_address[1]}"
    print()
    print(f"  {BOLD}LifeOS berjalan{RESET}")
    print(f"  Dashboard : {CYAN}{url}{RESET}")
    print(f"  Log       : {config.log_dir / 'lifeos.log'}")
    print(f"  {DIM}Ctrl+C untuk berhenti{RESET}")
    print()

    bot = get_bot()
    if not bot.start():
        print(f"  {YELLOW}Telegram belum aktif.{RESET} lifeos telegram setup")
    else:
        print(f"  {GREEN}Telegram aktif.{RESET}")

    from modules import focus as focus_mod

    focus_on = focus_mod.start()
    print(
        "  Pencatat aktivitas : "
        + (f"{GREEN}aktif{RESET}" if focus_on else f"{YELLOW}mati{RESET}")
    )

    if not args.no_scan:
        sync_async()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n  Berhenti.")
        bot.stop()
        focus_mod.stop()
        httpd.shutdown()
    return 0


def cmd_telegram(args) -> int:
    from notify.telegram import get_bot

    bot = get_bot()
    if args.action == "setup":
        if not args.token or not args.chat:
            print(bot.setup_instructions())
            return 1
        config.set_secret("TELEGRAM_BOT_TOKEN", args.token)
        config.set_secret("TELEGRAM_CHAT_ID", args.chat)
        print(f"  {GREEN}Tersimpan di {config.secrets_path}{RESET}")
        bot = get_bot()
        if bot.configured:
            try:
                me = bot.get_me()
                print(f"  {GREEN}Bot terhubung: @{me.get('username')}{RESET}")
                bot.notify("LifeOS tersambung. Kirim /help untuk melihat perintah.",
                           title="LifeOS")
                print(f"  {GREEN}Pesan tes terkirim.{RESET}")
            except Exception as exc:
                print(f"  {RED}Token ditolak: {exc}{RESET}")
                return 1
        return 0

    if args.action == "test":
        if not bot.configured:
            print(bot.setup_instructions())
            return 1
        ok = bot.notify("Tes notifikasi LifeOS.", title="LifeOS · Tes")
        print(f"  {'Berhasil terkirim.' if ok else 'Gagal mengirim.'}")
        return 0 if ok else 1

    if args.action == "send":
        print(bot.send(" ".join(args.message) or "Halo dari LifeOS"))
        return 0

    print(bot.setup_instructions())
    return 0


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lifeos",
        description="LifeOS — sistem operasi pribadi untuk semua agent AI di laptop Anda.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""contoh:
  lifeos status                     ringkasan hari ini
  lifeos doctor                     cek kesehatan sistem
  lifeos scan                       pindai ulang agent & repo
  lifeos agents                     daftar agent AI terpasang
  lifeos note "ide baru" --tag ai   simpan insight ke Obsidian
  lifeos quick "https://youtu.be/x" simpan link cepat
  lifeos task "Print logbook besok jam 9"
  lifeos tasks                      daftar tugas
  lifeos done 1                     tandai tugas pertama selesai
  lifeos logbook                    status logbook bulan ini
  lifeos pdf --nama "..." --nim "..." --print
  lifeos wa ttd --pembimbing "..."  pesan WhatsApp siap kirim
  lifeos serve --open               jalankan dashboard
  lifeos telegram setup --token ... --chat ...
""",
    )
    parser.add_argument("--json", action="store_true", help="keluaran JSON")
    parser.add_argument(
        "--version", action="version",
        version=f"{config.get('app.name') or 'LifeOS'} {APP_VERSION}",
    )
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser(
        "log", aliases=["l"],
        help="catat activity ke vault (dipakai semua agent AI)",
        epilog="""contoh:
  lifeos log --title "Fix login" --summary "Perbaiki guard middleware." \\
            --files "a.py,b.py" --decisions "pakai cookie httpOnly"
""",
    )
    p.add_argument("--title", nargs="+", required=True)
    p.add_argument("--summary", default="")
    p.add_argument("--files", default="", help="daftar file diubah, dipisah koma")
    p.add_argument("--decisions", action="append", help="alasan pilihan solusi (boleh berulang)")
    p.add_argument("--next", dest="next_step", action="append", help="langkah lanjut")
    p.add_argument("--prompt", default="", help="prompt user verbatim")
    p.add_argument("--source", default="", help="default: dideteksi otomatis")
    p.add_argument("--project", default="umum")
    p.add_argument("--tag", "-t", action="append")
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("bridge", help="pasang aturan LifeOS ke semua agent")
    p.add_argument("action", nargs="?", default="install",
                   choices=["install", "status", "remove"])
    p.add_argument("--apply", action="store_true")
    p.set_defaults(func=cmd_bridge)

    sub.add_parser("status", help="ringkasan hari ini").set_defaults(func=cmd_status)
    sub.add_parser("doctor", help="cek kesehatan sistem").set_defaults(func=cmd_doctor)

    p = sub.add_parser("backup", help="cadangkan ~/.lifeos ke zip",
                       epilog="""contoh:
  lifeos backup
  lifeos backup --out D:\\cadangan --with-secrets
""")
    p.add_argument("--out", help="folder tujuan (default: ~/.lifeos-backups)")
    p.add_argument("--with-secrets", action="store_true",
                   help="ikut sertakan secrets.json (rahasia — hati-hati)")
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("restore", help="pulihkan data dari zip cadangan",
                       epilog="""contoh:
  lifeos restore "C:\\Users\\x\\.lifeos-backups\\lifeos-backup-20260930-031000.zip" --yes
""")
    p.add_argument("zip", help="berkas .zip hasil lifeos backup")
    p.add_argument("--yes", action="store_true",
                   help="tanpa konfirmasi (wajib bila bukan TTY)")
    p.add_argument("--force", action="store_true",
                   help="lanjut walau daemon masih jalan (berisiko!)")
    p.set_defaults(func=cmd_restore)

    p = sub.add_parser("scan", help="pindai agent, repo, vault")
    p.add_argument("--deep", action="store_true", help="status git + ahead/behind (lebih lambat)")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("agents", help="daftar agent AI")
    p.add_argument("--all", action="store_true", help="termasuk yang tanpa sesi")
    p.add_argument("--live", action="store_true",
                   help="probe filesystem langsung, bukan baca index")
    p.set_defaults(func=cmd_agents)

    p = sub.add_parser("sessions", help="sesi terbaru")
    p.add_argument("agent", nargs="?", help="id agent, mis. opencode")
    p.add_argument("--limit", type=int, default=25)
    p.set_defaults(func=cmd_sessions)

    p = sub.add_parser("repos", help="daftar repository")
    p.add_argument("--limit", type=int, default=25)
    p.set_defaults(func=cmd_repos)

    p = sub.add_parser("note", aliases=["n"], help="simpan insight ke Obsidian")
    p.add_argument("text", nargs="+")
    p.add_argument("--tag", "-t", action="append")
    p.add_argument("--title")
    p.add_argument("--url")
    p.add_argument("--source", default="cli")
    p.add_argument("--project", default="umum")
    p.set_defaults(func=cmd_note)

    p = sub.add_parser("quick", help="simpan cepat (link atau ide)")
    p.add_argument("text")
    p.set_defaults(func=cmd_quick)

    p = sub.add_parser("task", aliases=["t"], help="buat pengingat")
    p.add_argument("text", nargs="+")
    p.add_argument("--when", "-w", help="kapan, mis. 'besok jam 10' atau 'setiap tanggal 25 jam 9'")
    p.add_argument("--notes")
    p.add_argument("--priority", type=int, default=2)
    p.add_argument("--rrule", action="store_true", help="forced recurring")
    p.add_argument("--tag", "-t", action="append")
    p.add_argument("--project")
    p.set_defaults(func=cmd_task)

    p = sub.add_parser("tasks", help="daftar tugas")
    p.add_argument("--status", default="open", choices=["open", "done", "all"])
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=cmd_tasks)

    p = sub.add_parser("done", help="tandai tugas selesai")
    p.add_argument("number", type=int)
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("logbook", help="status siklus logbook")
    p.add_argument("action", nargs="?", default="status", choices=["status", "plan"])
    p.set_defaults(func=cmd_logbook)

    p = sub.add_parser("pdf", help="buat PDF logbook bulan ini")
    p.add_argument("--nama")
    p.add_argument("--nim")
    p.add_argument("--pembimbing")
    p.add_argument("--print", action="store_true", help="langsung buka di printer default")
    p.set_defaults(func=cmd_pdf)

    p = sub.add_parser("wa", help="pesan WhatsApp siap kirim")
    p.add_argument("kind", nargs="?", default="minta_ttd",
                   help="minta_ttd | kirim_file | minta_diskusi | followup | terima_kasih")
    p.add_argument("--nama")
    p.add_argument("--nim")
    p.add_argument("--pembimbing")
    p.add_argument("--topik", default="magang")
    p.add_argument("--durasi", default="20")
    p.add_argument("--copy", action="store_true", help="salin ke clipboard")
    p.set_defaults(func=cmd_wa)

    p = sub.add_parser("insights", help="daftar insight")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_insights)

    p = sub.add_parser("search", help="cari di vault")
    p.add_argument("term", nargs="+")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_search)

    sub.add_parser("digest", help="rekap harian").set_defaults(func=cmd_digest)

    p = sub.add_parser(
        "focus",
        help="log task yang sedang dikerjakan di laptop (jendela aktif)",
        epilog="contoh:  lifeos focus  |  lifeos focus --days 7 --limit 20",
    )
    p.add_argument("--days", type=int, default=1, help="rentang hari (1 = hari ini)")
    p.add_argument("--limit", type=int, default=15, help="jumlah baris per task/log")
    p.set_defaults(func=cmd_focus)

    p = sub.add_parser("serve", aliases=["start"], help="jalankan daemon + dashboard")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.add_argument("--open", action="store_true", help="buka browser otomatis")
    p.add_argument("--no-scan", action="store_true", help="jangan pindai saat start")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("setup", help="wizard kesan pertama (vault, Telegram, tutorial)")
    p.add_argument("--terminal", action="store_true", help="paksa mode teks (tanpa Tk)")
    p.add_argument("--check", action="store_true", help="hanya laporkan status setup")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("telegram", help="konfigurasi notifikasi Telegram")
    p.add_argument("action", nargs="?", default="help",
                   choices=["setup", "test", "send", "help"])
    p.add_argument("--token")
    p.add_argument("--chat")
    p.add_argument("message", nargs="*")
    p.set_defaults(func=cmd_telegram)

    return parser


def main(argv: list[str] | None = None) -> int:
    make_console_utf8()
    setup_logging()

    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        # Klik dua kali (EXE / .command / .desktop) tanpa argumen:
        # pengguna baru -> wizard dulu; sisanya langsung dashboard.
        # --help/--version tetap ditangani argparse sebelum sampai sini.
        from desk import setup_wizard

        if setup_wizard.needs_setup():
            code = setup_wizard.cmd_entry(
                type("Args", (), {"check": False, "terminal": False})())
            if code != 0:
                return code
        import argparse as _argparse

        serve_args = _argparse.Namespace(host=None, port=None, open=True,
                                         no_scan=False, json=False)
        return int(cmd_serve(serve_args) or 0)
    try:
        return int(args.func(args) or 0)
    except KeyboardInterrupt:
        print("\n  Dihentikan.")
        return 130
    except Exception as exc:
        log.exception("perintah gagal")
        print(f"\n  {RED}Gagal:{RESET} {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
