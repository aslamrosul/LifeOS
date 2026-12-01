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
import os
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
    from core.compat import IS_FROZEN, launcher_hint, running_pids

    pids = running_pids("assistant.py")
    if pids:
        return True, "PID " + ", ".join(str(p) for p in pids)
    if IS_FROZEN:
        # Jangan menyarankan berkas yang memang tak dikemas di lifeos.exe.
        return False, f"tak berjalan — build exe tak membawa asisten ({launcher_hint('assistant')})"
    return False, f"tak berjalan — jalankan: lifeos assistant start ({launcher_hint('assistant')})"


def _assistant_autostart_status() -> tuple[bool, str]:
    """Launcher asisten di Startup — tanpa ini kucing hilang tiap reboot.

    Autostart login lama HANYA mendaftarkan daemon (`lifeos serve`), jadi
    setelah reboot tak ada yang memegang Ctrl+Alt+K dan hotkey terasa mati.
    """
    import os as _os

    from core.compat import IS_FROZEN, IS_WIN, launcher_hint

    if IS_FROZEN:
        return False, f"tak bisa — build exe tak membawa asisten ({launcher_hint('assistant')})"
    if not IS_WIN:
        return True, "manual di POSIX (lifeos assistant start)"
    link = Path(_os.environ.get("APPDATA", "")) / (
        r"Microsoft\Windows\Start Menu\Programs\Startup\LifeOS-Assistant.vbs")
    if not link.is_file():
        return False, "belum terpasang — kucing tak nyala lagi setelah reboot " \
                      "(install\\install.ps1 -Apply -AutoStart)"
    try:
        if link.read_bytes()[:3] == b"\xef\xbb\xbf":
            return False, f"{link.name}: ada BOM (WSH error 800A0408)"
    except OSError as exc:
        return False, f"{link.name}: {exc}"
    return True, str(link)


def _hotkey_status() -> tuple[bool, str]:
    """Jendela tak terlihat 'LifeOS Hotkey' tempat RegisterHotKey bersemayam."""
    from core.compat import IS_FROZEN, IS_WIN, PLATFORM_NAME

    if IS_FROZEN:
        # RegisterHotKey dipegang proses asisten; build exe tak punya asisten.
        return False, "tak ada — build exe tak membawa asisten (pemilik hotkey)"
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
    # Launcher asisten ikut dicek: BOM di sini juga mematikan kucing tiap login.
    repo_asst = Path(__file__).resolve().parent / "lifeos-assistant.vbs"
    startup_asst = Path(os.environ.get("APPDATA", "")) / (
        r"Microsoft\Windows\Start Menu\Programs\Startup\LifeOS-Assistant.vbs")
    kandidat = (repo, startup, repo_asst, startup_asst)
    masalah: list[str] = []
    ada: list[str] = []
    for path in kandidat:
        if not path.is_file():
            continue                          # memang belum terpasang
        ada.append(path.name)
        try:
            head = path.read_bytes()[:3]
        except OSError as exc:
            masalah.append(f"{path.name}: {exc}")
            continue
        if head == b"\xef\xbb\xbf":
            masalah.append(f"{path.name}: ada BOM")
    if not ada:
        return False, f"belum terpasang (jalankan {launcher_hint('installer')} -Apply)"
    if masalah:
        return False, "; ".join(masalah)
    return True, "tanpa BOM (" + ", ".join(ada) + ")"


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
    results.append(("Asisten autostart", *_assistant_autostart_status()))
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


def _daemon_lockfile() -> Path:
    return Path(config.home) / "state" / "daemon.lock"


def _lock_pid() -> int:
    try:
        return int(_daemon_lockfile().read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0


def _http_up(host: str, port: int, timeout: float = 1.0) -> bool:
    import urllib.error
    import urllib.request

    try:
        with urllib.request.urlopen(f"http://{host}:{port}/", timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True                       # ada yang jawab = hidup
    except Exception:
        return False


def _daemon_already_running(host: str, port: int) -> str:
    """Alasan kenapa `serve` kedua harus keluar, atau "" bila boleh jalan.

    Dua daemon = dua long-poll Telegram yang berebut getUpdates (409 Conflict
    tiap siklus) + dua perekam fokus yang menulis log yang sama. Peluncur lama
    memang sengaja menduplikasi: `install.ps1` memasang VBS di Startup DAN
    scheduled task tiap logon + tiap 30 menit, keduanya memanggil `serve`.
    """
    from core.compat import pid_alive

    pid = _lock_pid()
    if pid and pid != os.getpid() and pid_alive(pid):
        return f"sudah jalan (PID {pid}, kunci {_daemon_lockfile()})"
    if _http_up(host, port):
        return f"sudah jalan (dashboard {host}:{port} menjawab)"
    return ""


def cmd_serve(args) -> int:
    from core.compat import local_lan_ips
    from core.server import serve
    from core.sync import sync_async
    from notify.telegram import get_bot

    config.ensure_dirs()
    lan = bool(getattr(args, "lan", False))
    host = args.host or ("0.0.0.0" if lan else config.get("server.host", "127.0.0.1"))
    if host in ("0.0.0.0", "::"):
        lan = True
    port = args.port or int(config.get("server.port", 8130))
    probe_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host

    if not getattr(args, "force", False):
        alasan = _daemon_already_running(probe_host, port)
        if alasan:
            print(f"  {YELLOW}Daemon {alasan}.{RESET}")
            print(f"  {DIM}Yang ini keluar — tak perlu dua daemon.{RESET}")
            print(f"  {DIM}Paksa: lifeos serve --force{RESET}")
            # Klik dua kali (EXE) = mau lihat dashboard. Daemon lama tetap
            # yang melayani, jadi buka yang sudah hidup, bukan mati di sini.
            if getattr(args, "open", False) and _http_up(probe_host, port):
                import webbrowser

                webbrowser.open(f"http://{probe_host}:{port}")
                print(f"  {DIM}Dashboard yang sudah jalan dibuka: "
                      f"http://{probe_host}:{port}{RESET}")
            return 0

    httpd = serve(host, port, open_browser=args.open, lan=lan)
    bound_port = httpd.server_address[1]
    url = f"http://{probe_host}:{bound_port}"
    lock = _daemon_lockfile()
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass
    print()
    print(f"  {BOLD}LifeOS berjalan{RESET}")
    print(f"  Dashboard : {CYAN}{url}{RESET}")
    if lan:
        for ip in local_lan_ips():
            print(f"  LAN/HP    : {CYAN}http://{ip}:{bound_port}{RESET}")
        print(f"  Pairing   : {DIM}lifeos mobile pair (token aman di secrets.json){RESET}")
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
    finally:
        try:
            if _lock_pid() == os.getpid():
                _daemon_lockfile().unlink()
        except OSError:
            pass
    return 0


def _assistant_script() -> Path | None:
    """Lokasi desk/assistant.py — None untuk build exe (tak dikemas)."""
    from core.compat import IS_FROZEN

    if IS_FROZEN:
        return None
    return Path(__file__).resolve().parent / "desk" / "assistant.py"


def _assistant_pids() -> list[int]:
    from core.compat import running_pids

    return running_pids("assistant.py")


def cmd_assistant(args) -> int:
    """Asisten desktop (kucing): start / stop / status.

    Kenapa perlu perintah ini: `Ctrl+Alt+K` dipegang proses asisten lewat
    RegisterHotKey. Asisten mati = tak ada yang mendengar tombolnya, dan
    dulu satu-satunya cara menyalakan adalah menghafal path
    `desk/start-assistant.vbs`. Autostart login hanya mendaftarkan daemon.
    """
    import importlib.util

    import subprocess

    from core.compat import IS_WIN, launcher_hint, no_console

    action = getattr(args, "assistant_action", None) or "status"

    if action == "status":
        ok1, msg1 = _assistant_status()
        ok2, msg2 = _hotkey_status()
        mark = lambda ok: f"{GREEN}OK  {RESET}" if ok else f"{YELLOW}WARN{RESET}"
        print()
        print(f"  {BOLD}Asisten desktop{RESET}")
        print(f"  [{mark(ok1)}] proses {DIM}{msg1}{RESET}")
        print(f"  [{mark(ok2)}] hotkey {DIM}{msg2}{RESET}")
        print()
        return 0 if ok1 else 1

    if action == "stop":
        pids = _assistant_pids()
        if not pids:
            print("  Asisten tidak berjalan.")
            return 0
        for pid in pids:
            if IS_WIN:
                subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                               capture_output=True, **no_console())
            else:
                import signal
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
        print(f"  {GREEN}Dimatikan{RESET} (PID {', '.join(map(str, pids))}).")
        return 0

    # ---- start ------------------------------------------------------------ #
    script = _assistant_script()
    if script is None:
        print(f"  {YELLOW}Build exe tidak membawa asisten desktop.{RESET}")
        print(f"  {DIM}Unduh `Source code (zip)` dari halaman Release, "
              f"lalu jalankan install\\install.ps1 -Apply.{RESET}")
        return 1
    if not script.is_file():
        print(f"  {YELLOW}{script} tidak ada{RESET} — instalasi tidak lengkap; "
              f"ulangi {launcher_hint('installer')}")
        return 1
    pids = _assistant_pids()
    if pids:
        print(f"  Sudah berjalan (PID {', '.join(map(str, pids))}).")
        return 0
    # Prasyarat asisten = satu-satunya bagian LifeOS yang pakai pihak-ketiga.
    kurang = [m for m in ("tkinter", "PIL")
              if importlib.util.find_spec(m) is None]
    if kurang:
        print(f"  {YELLOW}Prasyarat asisten belum ada: {', '.join(kurang)}{RESET}")
        print(f"  {DIM}python -m pip install -r requirements.txt"
              f"{'  (dan python3-tk bila Linux)' if not IS_WIN else ''}{RESET}")
        return 1
    if importlib.util.find_spec("pystray") is None:
        print(f"  {YELLOW}pystray belum ada{RESET} — ikon tray mati, "
              f"tapi kucing + Ctrl+Alt+K tetap jalan.")

    config.ensure_dirs()
    out_path = Path(config.log_dir) / "assistant.out"
    exe = Path(sys.executable)
    if IS_WIN and exe.stem.lower() == "python":
        # pythonw = tanpa jendela konsol sama sekali (kucing GUI).
        cand = exe.with_name("pythonw.exe")
        exe = cand if cand.exists() else exe
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(out_path, "a", encoding="utf-8", errors="replace")
        fh.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} "
                 f"lifeos assistant start =====\n")
        fh.flush()
    except OSError:
        fh = subprocess.DEVNULL

    kwargs: dict = {"cwd": str(script.parent.parent), "stdout": fh,
                    "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL}
    if not IS_WIN:
        kwargs["start_new_session"] = True       # POSIX: lepas dari terminal
    try:
        # no_console() sudah membawa CREATE_NO_WINDOW di Windows.
        proc = subprocess.Popen([str(exe), str(script)], **kwargs, **no_console())
    except OSError as exc:
        print(f"  {YELLOW}Gagal memanggil {exe}:{RESET} {exc}")
        return 1
    finally:
        if fh not in (subprocess.DEVNULL,):
            try:
                fh.close()
            except OSError:
                pass

    time.sleep(1.5)
    rc = proc.poll()
    if rc is not None:
        tail = ""
        try:
            tail = "".join(out_path.read_text(encoding="utf-8",
                                              errors="replace").splitlines(True)[-8:])
        except OSError:
            pass
        print(f"  {YELLOW}Asisten langsung berhenti (rc={rc}).{RESET}")
        if tail:
            print(f"  {DIM}{tail.rstrip()}{RESET}")
        print(f"  {DIM}Log: {out_path}  |  ~/.lifeos/logs/assistant.log{RESET}")
        return 1
    print(f"  {GREEN}Asisten dinyalakan{RESET} (PID {proc.pid}).")
    if IS_WIN:
        # RegisterHotKey jalan di thread terpisah — tunggu sebentar supaya
        # hasilnya bisa dilaporkan, bukan menekan Ctrl+Alt+K secara buta.
        hot = False
        for _ in range(6):
            time.sleep(0.5)
            hot = bool(_hotkey_status()[0])
            if hot:
                break
        mark = f"{GREEN}siap{RESET}" if hot else f"{YELLOW}belum{RESET}"
        print(f"  Hotkey Ctrl+Alt+K : {mark}")
        if not hot:
            print(f"  {DIM}Cek lagi: lifeos assistant status "
                  f"(kombinasi bisa dipegang aplikasi lain){RESET}")
    print(f"  {DIM}Ctrl+Alt+K = buka/tutup kucing, ikon tray = menu.{RESET}")
    return 0


def cmd_companion(args) -> int:
    """Jalankan server Bluey Desktop Companion (Windows/macOS/Linux + HP iOS/Android)."""
    from desk.companion.server import CompanionServer

    host = getattr(args, "host", None) or "0.0.0.0"
    port = int(getattr(args, "port", None) or 8135)
    overlay = (sys.platform == "win32" or bool(getattr(args, "overlay", False))) and not bool(
        getattr(args, "no_overlay", False)
    )
    server = CompanionServer(host=host, port=port, enable_overlay=overlay)
    server.start()
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n  Bluey Companion dihentikan.")
        server.stop()
    return 0


def cmd_mobile(args) -> int:
    """Pairing & info konektivitas multi-platform (iOS, Android, macOS, Linux, Windows)."""
    from core.compat import PLATFORM_NAME, local_lan_ips
    from core.server import get_or_create_api_token, rotate_api_token

    action = getattr(args, "mobile_action", None) or "pair"
    port = int(getattr(args, "port", None) or config.get("server.port", 8130))
    ips = local_lan_ips()

    if action == "status":
        payload = {
            "platform": PLATFORM_NAME,
            "version": APP_VERSION,
            "port": port,
            "companion_port": 8135,
            "ips": ips,
            "urls": [f"http://{ip}:{port}" for ip in ips],
            "token_configured": bool(config.secret("LIFEOS_API_TOKEN")),
            "supported_clients": ["iOS", "Android", "macOS", "Windows", "Linux", "PWA"],
        }
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
        print()
        print(f"  {BOLD}LifeOS Multi-Platform & Mobile{RESET}")
        print(f"  Host OS   : {PLATFORM_NAME}")
        print(f"  Port      : {port} (dashboard/API) | 8135 (Bluey companion)")
        print(f"  LAN IP    : {', '.join(ips)}")
        print(f"  API Token : {'tersimpan' if payload['token_configured'] else 'belum dibuat (jalankan: lifeos mobile pair)'}")
        print(f"  {DIM}Jalankan server LAN: lifeos serve --lan{RESET}")
        print()
        return 0

    token = rotate_api_token() if action == "rotate" else get_or_create_api_token()
    primary_ip = ips[0]
    pair_urls = [f"http://{ip}:{port}/?token={token}" for ip in ips]
    payload = {
        "action": action,
        "platform": PLATFORM_NAME,
        "version": APP_VERSION,
        "host": primary_ip,
        "port": port,
        "companion_port": 8135,
        "base_url": f"http://{primary_ip}:{port}",
        "pair_urls": pair_urls,
        "token": token,
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print()
    print(f"  {BOLD}LifeOS Pairing (iOS · Android · macOS · Windows · Linux){RESET}")
    if action == "rotate":
        print(f"  {GREEN}Token LAN baru berhasil dibuat.{RESET}")
    print(f"  Server URL : {CYAN}http://{primary_ip}:{port}{RESET}")
    print(f"  API Token  : {CYAN}{token}{RESET}")
    print()
    print("  1. Jalankan daemon mode LAN di komputer ini:")
    print(f"     {DIM}lifeos serve --lan{RESET}")
    print("  2. Di iPhone/iPad (Safari) atau Android (Chrome), buka link pairing:")
    for u in pair_urls:
        print(f"     {CYAN}{u}{RESET}")
    print("     Lalu pilih Add to Home Screen / Install App untuk mode PWA.")
    print("  3. Di aplikasi native LifeOS (Flutter iOS/Android/macOS/Windows/Linux):")
    print(f"     Isi Server URL = http://{primary_ip}:{port} dan tempel API Token di atas.")
    print()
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


def cmd_linkedin(args) -> int:
    """Pipeline konten LinkedIn: pola, ide, draft, propose, publish."""
    from modules import linkedin as li

    action = getattr(args, "li_action", None) or "status"
    try:
        if action == "status":
            s = li.status_summary()
            if args.json:
                _print(s, True)
                return 0
            print(f"\n  {BOLD}Antrean post{RESET}")
            for name, n in s["posts"].items():
                flag = {"draft": DIM, "proposed": YELLOW,
                        "approved": CYAN, "scheduled": CYAN,
                        "published": GREEN, "rejected": RED}[name]
                print(f"    {flag}{name:<10}{RESET} {n}")
            print(f"\n  {BOLD}Bank{RESET}")
            print(f"    ide baru   {s['ideas']['new']}"
                  f"  (terpakai {s['ideas']['used']})")
            print(f"    pola struktur {s['patterns']}")
            if s["next_scheduled"]:
                nxt = s["next_scheduled"]
                when = time.strftime(
                    "%Y-%m-%d %H:%M", time.localtime(nxt["scheduled_at"]))
                print(f"\n  berikutnya : #{nxt['id']} {nxt['title']} ({when})")
            print(f"\n  mode: {s['mode']}")
            return 0

        if action == "seed":
            result = li.seed_dir(args.dir)
            print(f"  {GREEN}Impor selesai{RESET} "
                  f"({result['ideas']} ide, {result['posts']} post final)")
            return 0

        if action == "scrape":
            result = li.scrape(args.url, timeout=args.timeout)
            if not result.get("ok"):
                print(f"  {YELLOW}Tidak bisa dibaca:{RESET} {result['reason']}")
                return 1
            saved = li.analyze_text(result["text"], url=args.url,
                                    source="playwright")
            print(f"  {GREEN}Pola tersimpan #{saved['id']}{RESET} "
                  f"hook_type={saved['hook_type']} "
                  f"paragraf={saved['paragraphs']} kata={saved['words']}")
            print(f"  {DIM}{saved['hook'][:120]}{RESET}")
            return 0

        if action == "analyze":
            text = args.text or ""
            if args.file:
                text = Path(args.file).read_text(encoding="utf-8")
            if not text.strip():
                print(f"  {RED}Tidak ada teks. Pakai --text atau --file.{RESET}")
                return 2
            saved = li.analyze_text(text, url=args.url or "",
                                    source="paste")
            print(f"  {GREEN}Pola tersimpan #{saved['id']}{RESET} "
                  f"hook_type={saved['hook_type']} "
                  f"paragraf={saved['paragraphs']} "
                  f"list={saved['numbered_list']} "
                  f"CTA_tanya={saved['cta_question']}")
            print(f"  {DIM}{saved['hook'][:120]}{RESET}")
            return 0

        if action == "patterns":
            rows = li.list_patterns(limit=args.limit)
            if args.json:
                _print(rows, True)
                return 0
            if not rows:
                print(f"  {DIM}Belum ada pola. Tempel post orang: "
                      "lifeos linkedin analyze --text \"...\"{RESET}")
                return 0
            for r in rows:
                st = r.get("structure") or {}
                print(f"  #{r['id']} {CYAN}{st.get('hook_type', '?'):<13}"
                      f"{RESET} {st.get('paragraphs', '?')}par "
                      f"CTA={st.get('cta_question')}  "
                      f"{DIM}{(r.get('hook') or '')[:70]}{RESET}")
            return 0

        if action == "idea":
            rec = li.add_idea(" ".join(args.title), evidence=args.evidence or "",
                              pillar=(args.pillar or "").upper(),
                              audience=args.audience or "",
                              fmt=args.format or "text",
                              value=(args.value or "").upper())
            print(f"  {GREEN}Ide #{rec['id']} tersimpan{RESET}: {rec['title']}")
            return 0

        if action == "ideas":
            rows = li.list_ideas(status=args.status, limit=args.limit)
            if args.json:
                _print(rows, True)
                return 0
            if not rows:
                print(f"  {DIM}(kosong){RESET}")
                return 0
            for r in rows:
                print(f"  #{r['id']:<4} [{r['status']:<4}] "
                      f"{(r['pillar'] or '-'):<12} {r['title'][:70]}")
                if r.get("evidence"):
                    print(f"        {DIM}bukti: {r['evidence'][:78]}{RESET}")
            return 0

        if action == "draft":
            rec = li.draft_from_idea(args.idea, pattern_id=args.pattern)
            post = li.get_post(rec["id"])
            print(f"  {GREEN}Draft #{post['id']} dibuat{RESET}: {post['title']}")
            for i, h in enumerate(post.get("hooks") or []):
                print(f"    hook {chr(65 + i)}: {h}")
            print(f"\n{post['body']}")
            print(f"\n  {DIM}Selanjutnya: lifeos linkedin propose "
                  f"atau lifeos linkedin approve {post['id']}{RESET}")
            return 0

        if action == "new":
            hooks = [args.hook] if args.hook else []
            body = args.body or ""
            if args.file:
                body = Path(args.file).read_text(encoding="utf-8")
            rec = li.new_post(" ".join(args.title), body=body, hooks=hooks,
                              pillar=(args.pillar or "").upper(),
                              evidence=args.evidence or "")
            print(f"  {GREEN}Draft #{rec['id']} tersimpan{RESET}")
            return 0

        if action in ("list", "posts"):
            rows = li.list_posts(status=args.status, limit=args.limit)
            if args.json:
                _print(rows, True)
                return 0
            if not rows:
                print(f"  {DIM}(antrean kosong — `lifeos linkedin seed` "
                      "mengimpor 10 post final){RESET}")
                return 0
            for r in rows:
                when = (time.strftime("%Y-%m-%d", time.localtime(r["scheduled_at"]))
                        if r.get("scheduled_at") else "-")
                print(f"  #{r['id']:<4} {r['status']:<10} {when:<11} "
                      f"{(r['pillar'] or '-'):<11} {r['title'][:60]}")
            return 0

        if action == "show":
            post = li.get_post(args.id)
            if args.json:
                _print(post, True)
                return 0
            print(f"  {BOLD}#{post['id']} — {post['title']}{RESET}")
            print(f"  status : {post['status']}   pillar: "
                  f"{post.get('pillar') or '-'}")
            if post.get("scheduled_at"):
                print(f"  jadwal : {time.strftime('%Y-%m-%d %H:%M', time.localtime(post['scheduled_at']))}")
            if post.get("published_at"):
                print(f"  tayang : {time.strftime('%Y-%m-%d %H:%M', time.localtime(post['published_at']))}"
                      f"  {post.get('post_url') or ''}")
            for i, h in enumerate(post.get("hooks") or []):
                print(f"  hook {chr(65 + i)}: {h}")
            print(f"\n{post.get('body') or '(body kosong)'}")
            if post.get("hashtags"):
                print(f"\n  {DIM}{post['hashtags']}{RESET}")
            met = {k: post.get(k) for k in
                   ("impressions", "reactions", "comments", "reposts",
                    "profile_views", "link_clicks")}
            if any(v not in (None, "DATA NOT PUBLICLY AVAILABLE") for v in met.values()):
                print(f"  metrik : {met}")
            else:
                print("  metrik : DATA NOT PUBLICLY AVAILABLE")
            return 0

        if action == "propose":
            picked = li.propose(count=args.count, notify=not args.no_notify,
                                reminder=args.reminder)
            print(f"  {GREEN}{len(picked)} post diusulkan{RESET} "
                  "(status: proposed)")
            for p in picked:
                hooks = p.get("hooks") or []
                print(f"  #{p['id']} {p['title']}")
                if hooks:
                    print(f"      {DIM}{hooks[0]}{RESET}")
            if not args.no_notify:
                print(f"  {DIM}notifikasi Telegram dengan tombol approve "
                      "sudah dikirim (kalau bot aktif){RESET}")
            if args.reminder:
                print(f"  {DIM}ritual mingguan dibuat: Usulkan post LinkedIn "
                      "(Senin jam 9){RESET}")
            print(f"\n  {DIM}approve: lifeos linkedin approve <id>"
                  f"  |  jadwal: lifeos linkedin schedule <id> "
                  f"\"selasa jam 9\"{RESET}")
            return 0

        if action == "approve":
            post = li.approve(args.id)
            print(f"  {GREEN}#{post['id']} di-approve{RESET} "
                  f"(status: {post['status']})")
            return 0

        if action == "reject":
            post = li.reject(args.id)
            print(f"  {YELLOW}#{post['id']} ditolak{RESET} "
                  f"(status: {post['status']})")
            return 0

        if action == "schedule":
            post = li.schedule(args.id, " ".join(args.when))
            when = time.strftime("%Y-%m-%d %H:%M",
                                 time.localtime(post["scheduled_at"]))
            print(f"  {GREEN}#{post['id']} dijadwalkan{RESET} {when} "
                  f"(status: {post['status']})")
            return 0

        if action == "publish":
            result = li.publish(args.id, open_browser=not args.no_browser,
                                url=args.url or "")
            print(f"  {GREEN}#{result['id']} siap publish{RESET} "
                  f"(status: {result['status']})")
            print(f"  clipboard : {'terisi' if result['_copied'] else 'GAGAL — salin manual'}")
            print(f"  browser   : {'composer LinkedIn dibuka' if result['_browser'] else 'tidak dibuka (--no-browser)'}")
            print(f"  {DIM}Tempel di LinkedIn lalu tekan publish. "
                  f"Catat: lifeos linkedin published {result['id']} "
                  "--url <url-post>{RESET}")
            return 0

        if action == "published":
            post = li.mark_published(args.id, url=args.url or "")
            print(f"  {GREEN}#{post['id']} tercatat tayang{RESET}"
                  + (f" {post['post_url']}" if post.get("post_url") else ""))
            return 0

        if action == "metrics":
            given = {k: getattr(args, k) for k in
                     ("impressions", "reactions", "comments", "reposts",
                      "profile_views", "link_clicks")
                     if getattr(args, k, None) is not None}
            post = li.record_metrics(args.id, **given)
            print(f"  {GREEN}Metrik #{post['id']} diperbarui{RESET}")
            for k in ("impressions", "reactions", "comments", "reposts",
                      "profile_views", "link_clicks"):
                print(f"    {k:<14}: {post.get(k)}")
            return 0

        print(f"  {RED}Aksi linkedin tidak dikenal: {action}{RESET}")
        return 2
    except (ValueError, RuntimeError) as exc:
        print(f"  {RED}Gagal:{RESET} {exc}")
        return 1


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
    p.add_argument("--lan", action="store_true",
                   help="buka akses LAN ber-token untuk iOS, Android, dan perangkat lain")
    p.add_argument("--open", action="store_true", help="buka browser otomatis")
    p.add_argument("--no-scan", action="store_true", help="jangan pindai saat start")
    p.add_argument("--force", action="store_true",
                   help="jalankan walau daemon lain sudah hidup (biasanya salah)")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser(
        "assistant",
        help="asisten desktop (kucing) — start / stop / status",
        epilog="contoh:  lifeos assistant start  |  lifeos assistant status",
    )
    p.add_argument("assistant_action", nargs="?", default="status",
                   choices=["start", "stop", "status"],
                   help="start=nyalakan, stop=matikan, status=cek (default)")
    p.set_defaults(func=cmd_assistant)

    p = sub.add_parser(
        "companion",
        help="jalankan Bluey Desktop Companion (WebSocket + PWA iOS/Android)",
        epilog="contoh:  lifeos companion  |  lifeos companion --port 8135 --no-overlay",
    )
    p.add_argument("--host", default="0.0.0.0", help="host bind (default: 0.0.0.0)")
    p.add_argument("--port", type=int, default=8135, help="port HTTP/WS (default: 8135)")
    p.add_argument("--overlay", action="store_true", help="paksa aktifkan overlay desktop (macOS/Linux)")
    p.add_argument("--no-overlay", action="store_true", help="matikan overlay desktop")
    p.set_defaults(func=cmd_companion)

    p = sub.add_parser(
        "mobile",
        help="pairing LAN & status klien multi-platform (iOS/Android/desktop)",
        epilog="contoh:  lifeos mobile pair  |  lifeos mobile status  |  lifeos mobile rotate",
    )
    p.add_argument("mobile_action", nargs="?", default="pair",
                   choices=["pair", "status", "rotate"],
                   help="pair=tampilkan URL & token, status=cek status, rotate=ganti token")
    p.add_argument("--port", type=int, help="port dashboard (default: 8130)")
    p.set_defaults(func=cmd_mobile)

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

    p = sub.add_parser(
        "linkedin",
        help="pipeline konten LinkedIn (pola, ide, draft, propose, publish)",
        epilog="""contoh:
  lifeos linkedin status               ringkasan antrean + bank
  lifeos linkedin seed --dir "D:\\01_Development\\Linkedin Upgrade"
                                       impor 50 ide + 10 post final
  lifeos linkedin analyze --text "..." simpan pola struktur postingan orang
  lifeos linkedin scrape <url>         baca post LinkedIn via Playwright
  lifeos linkedin ideas                bank ide berbasis bukti repo
  lifeos linkedin draft 51             draft post dari ide (LLM, struktur pola)
  lifeos linkedin propose              usulkan 2 post minggu ini + Telegram
  lifeos linkedin approve 3            setujui usulan
  lifeos linkedin schedule 3 "selasa jam 9"
  lifeos linkedin publish 3            salin ke clipboard + buka composer
  lifeos linkedin published 3 --url ...  catat post tayang
  lifeos linkedin metrics 3 --impressions 1200 --reactions 40
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.set_defaults(func=cmd_linkedin)
    psub = p.add_subparsers(dest="li_action")

    psub.add_parser("status", help="ringkasan antrean + bank (default)")

    q = psub.add_parser("seed", help="impor ide + post final dari folder laporan")
    q.add_argument("--dir", required=True, help="folder berisi 05_*.md & 06_*.md")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("analyze", help="simpan pola struktur dari teks tempel")
    q.add_argument("--text", default="")
    q.add_argument("--file", default="")
    q.add_argument("--url", default="")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("scrape", help="baca post LinkedIn (Playwright)")
    q.add_argument("url")
    q.add_argument("--timeout", type=int, default=30)
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("patterns", help="daftar pola tersimpan")
    q.add_argument("--limit", type=int, default=20)
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("idea", help="tambah ide baru ke bank")
    q.add_argument("title", nargs="+")
    q.add_argument("--evidence", default="")
    q.add_argument("--pillar", default="")
    q.add_argument("--audience", default="")
    q.add_argument("--format", dest="format", default="text")
    q.add_argument("--value", default="")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("ideas", help="daftar bank ide")
    q.add_argument("--status", default="all", choices=["all", "new", "used"])
    q.add_argument("--limit", type=int, default=60)
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("draft", help="buat draft post dari ide (LLM)")
    q.add_argument("idea", type=int)
    q.add_argument("--pattern", type=int, default=None,
                   help="id pola struktur (default: acak)")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("new", help="draft manual")
    q.add_argument("title", nargs="+")
    q.add_argument("--body", default="")
    q.add_argument("--file", default="")
    q.add_argument("--hook", default="")
    q.add_argument("--pillar", default="")
    q.add_argument("--evidence", default="")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("list", aliases=["posts"], help="daftar antrean post")
    q.add_argument("--status", default="all",
                   choices=["all", "draft", "proposed", "approved",
                            "scheduled", "published", "rejected"])
    q.add_argument("--limit", type=int, default=50)
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("show", help="detail satu post")
    q.add_argument("id", type=int)
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("propose", help="usulkan post terbaik minggu ini")
    q.add_argument("--count", type=int, default=2)
    q.add_argument("--no-notify", action="store_true")
    q.add_argument("--reminder", action="store_true",
                   help="buat ritual Senin jam 9")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("approve", help="setujui usulan post")
    q.add_argument("id", type=int)
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("reject", help="tolak usulan post")
    q.add_argument("id", type=int)
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("schedule", help="jadwalkan post")
    q.add_argument("id", type=int)
    q.add_argument("when", nargs="+")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("publish", help="salin badan post + buka composer (semi-otomatis)")
    q.add_argument("id", type=int)
    q.add_argument("--no-browser", action="store_true")
    q.add_argument("--url", default="")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("published", help="catat post sudah tayang")
    q.add_argument("id", type=int)
    q.add_argument("--url", default="")
    q.set_defaults(func=cmd_linkedin)

    q = psub.add_parser("metrics", help="catat metrik dari angka yang Anda ketik")
    q.add_argument("id", type=int)
    for name in ("impressions", "reactions", "comments", "reposts",
                 "profile-views", "link-clicks"):
        q.add_argument(f"--{name}", type=int, default=None,
                       dest=name.replace("-", "_"))
    q.set_defaults(func=cmd_linkedin)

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
