# -*- coding: utf-8 -*-
"""Suite lintas platform: perintah CLI inti dijalankan apa adanya.

Bedanya dengan suite lain: yang diuji di sini HANYA `lifeos.py` — tanpa Tk,
tanpa display, tanpa Win32 — sehingga suite ini jalan di Windows, Linux,
maupun macOS. Semua perintah dijalankan pada LIFEOS_HOME / LIFEOS_VAULT
tiruan (folder temp), jadi state asli tidak pernah disentuh.

Jalankan: python -u -X utf8 tests/verify_cli.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import _state                 # jaring pengaman state ~/.lifeos
_state.guard()                # snapshot kini, pulih saat keluar

# Windows memakai cp1252 sebagai encoding stdout; keluaran CLI (mis. emoji
# kalender di `lifeos status`) membuat print() melempar UnicodeEncodeError
# bila suite dijalankan langsung tanpa PYTHONIOENCODING=utf-8.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

T = Path(tempfile.mkdtemp(prefix="lifeos-cli-"))
HOME = T / "home"
VAULT = T / "vault"
ENV = dict(os.environ)
ENV.update({"LIFEOS_HOME": str(HOME), "LIFEOS_VAULT": str(VAULT),
            "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
PY = sys.executable
LIFEOS = ROOT / "lifeos.py"
PASS = FAIL = 0


def ck(name: str, cond: bool, info="") -> None:
    global PASS, FAIL
    print(("OK   " if cond else "FAIL ") + name + ("" if info == "" else f"   [{info}]"))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def run(*args: str, timeout: float = 180):
    """-> (exit code, keluaran gabungan stdout+stderr)."""
    p = subprocess.run([PY, str(LIFEOS), *args], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=ENV, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def json_out(*args: str):
    code, out = run(*args)
    if code != 0:
        return code, None
    try:
        return 0, json.loads(out[out.index("{"):] if "{" in out else out)
    except Exception:
        return code, None


# ---- 1. identitas ----------------------------------------------------------
code, out = run("--version")
ck("lifeos --version keluar 0", code == 0, out[:200])
ck("lifeos --version menyebut versi", "LifeOS" in out and "1." in out, out[:120])

# ---- 2. dokter kesehatan (semua baris platform-aman) -----------------------
code, out = run("doctor")
ck("doctor keluar 0", code == 0, out[-300:])
ck("doctor menampilkan banner", "LifeOS doctor" in out, out[:200])
ck("doctor melaporkan sistem operasi", "Sistem operasi" in out,
   [ln for ln in out.splitlines() if "operasi" in ln])
ck("doctor cek daemon + asisten + hotkey",
   all(s in out for s in ("Daemon (dashboard)", "Asisten desktop",
                          "Asisten autostart",
                          "Hotkey Ctrl+Alt+K")),
   [ln for ln in out.splitlines() if any(
       k in ln for k in ("Asisten", "Hotkey", "Daemon"))])

# ---- 2b. asisten desktop: status + penjaga satu-daemon ---------------------
code, out = run("assistant", "status")
ck("lifeos assistant status keluar 0/1", code in (0, 1), out[-300:])
ck("assistant status melaporkan proses + hotkey",
   "proses" in out and "hotkey" in out, out[:300])

import lifeos as _cli                        # noqa: E402  (modul, bukan CLI)
from core import compat as _compat           # noqa: E402

_lock_bak = _cli._daemon_lockfile
_cli._daemon_lockfile = lambda: T / "daemon.lock"     # jangan sentuh home asli
try:
    _cli._daemon_lockfile().write_text("", encoding="utf-8")
    alasan = _cli._daemon_already_running("127.0.0.1", 59999)
    ck("penjaga daemon: kunci kosong = boleh jalan", alasan == "", alasan)

    dead = subprocess.Popen([PY, "-c", "pass"])
    dead.wait(timeout=60)
    _cli._daemon_lockfile().write_text(str(dead.pid), encoding="utf-8")
    alasan = _cli._daemon_already_running("127.0.0.1", 59999)
    ck("penjaga daemon: kunci berisi PID mati diabaikan", alasan == "", alasan)
    ck("pid_alive: proses mati terbaca mati", not _compat.pid_alive(dead.pid),
       dead.pid)

    live = subprocess.Popen([PY, "-c", "import time; time.sleep(60)"])
    try:
        _cli._daemon_lockfile().write_text(str(live.pid), encoding="utf-8")
        alasan = _cli._daemon_already_running("127.0.0.1", 59999)
        ck("penjaga daemon: PID hidup menahan daemon kedua",
           f"PID {live.pid}" in alasan, alasan)
        ck("pid_alive: proses hidup terbaca hidup",
           _compat.pid_alive(live.pid), live.pid)
    finally:
        live.kill()
        live.wait(timeout=60)

    # Kejujuran build exe: lifeos.exe tak pernah membawa desk/assistant.py,
    # jadi hint tak boleh menyuruh user membuka berkas yang tak ada.
    _bak_frozen, _bak_rp = _compat.IS_FROZEN, _compat.running_pids
    _compat.IS_FROZEN = True
    _compat.running_pids = lambda *a, **k: []     # proses boleh jalan di mesin uji
    try:
        ck("launcher_hint jujur di build exe",
           "build exe" in _compat.launcher_hint("assistant"),
           _compat.launcher_hint("assistant"))
        ok, note = _cli._assistant_status()
        ck("asisten di build exe: pesan menyebut build exe",
           (not ok) and "build exe" in note, note)
        ck("asisten di build exe tak menyarankan berkas hilang",
           "start-assistant.vbs" not in note, note)
    finally:
        _compat.IS_FROZEN, _compat.running_pids = _bak_frozen, _bak_rp
finally:
    _cli._daemon_lockfile = _lock_bak
    try:
        _cli._daemon_lockfile().unlink()
    except OSError:
        pass

# ---- 3. status (teks & JSON) ----------------------------------------------
code, out = run("status")
ck("status keluar 0", code == 0, out[-300:])
code, data = json_out("--json", "status")
ck("status --json terbaca sebagai JSON", code == 0 and isinstance(data, dict),
   str(data)[:160])

# ---- 4. catat: note / quick / log -----------------------------------------
before = set(VAULT.rglob("*.md")) if VAULT.exists() else set()
code, out = run("note", "catatan uji lintas platform", "--tag", "ci")
ck("note keluar 0", code == 0, out[-300:])
after = set(VAULT.rglob("*.md")) if VAULT.exists() else set()
ck("note membuat berkas di vault tiruan", len(after) > len(before),
   f"{len(before)} -> {len(after)}")

code, out = run("quick", "https://example.com/uji-lintas-platform")
ck("quick keluar 0", code == 0, out[-300:])

code, out = run("log", "--title", "uji CLI lintas platform",
                "--summary", "suite verify_cli menulis activity lewat CLI")
ck("log (activity) keluar 0", code == 0, out[-300:])

# ---- 5. tugas --------------------------------------------------------------
code, out = run("task", "pengingat uji CLI", "--when", "besok jam 9")
ck("task keluar 0", code == 0, out[-300:])
code, out = run("tasks")
ck("tasks keluar 0", code == 0, out[-300:])
ck("tasks menampilkan pengingat yang tadi dibuat",
   "pengingat uji CLI" in out, out[:300])

# ---- 6. baca: insights / search / sessions / agents / focus ---------------
# Elemen pertama = nama uji, sisanya argumen yang dikirim ke CLI.
CASES = (("insights", "insights"),
         ("search", "search", "uji-lintas-platform"),
         ("sessions", "sessions"),
         ("agents", "agents"),
         ("focus", "focus"),
         ("logbook", "logbook"),
         ("digest", "digest"))
for case in CASES:
    code, out = run(*case[1:])
    ck(f"{case[0]} keluar 0", code == 0, out[-300:])

# ---- 7. jembatan lintas OS -------------------------------------------------
p = subprocess.run(
    [PY, "-c", "from core.compat import find_browser, running_pids, "
               "no_console, open_path; print('compat ok')"],
    cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
    errors="replace", env=ENV, timeout=120)
ck("core.compat bisa dipakai di platform ini",
   p.returncode == 0, ((p.stdout or "") + (p.stderr or ""))[-300:])

# ---- 8. aset vault (paste / drag-drop / Telegram / asisten) ------------------
p = subprocess.run(
    [PY, "-c",
     "from core.vault import get_vault; "
     "v = get_vault(); "
     "p = v.save_asset(bytes(100), 'uji-aset.png'); "
     "assert p.is_file() and p.parent.name == '90_Assets', p; "
     "print('asset ok', p.name)"],
    cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
    errors="replace", env=ENV, timeout=120)
ck("save_asset menyimpan PNG ke 90_Assets",
   p.returncode == 0, ((p.stdout or "") + (p.stderr or ""))[-300:])

prog = "\n".join([
    "from core.vault import get_vault",
    "v = get_vault()",
    "outs = []",
    "try:",
    "    v.save_asset(bytes(10), 'jahat.exe')",
    "    outs.append('lolos-exe')",
    "except ValueError:",
    "    outs.append('tolak-exe')",
    "try:",
    "    v.ASSET_MAX_BYTES = 5",
    "    v.save_asset(bytes(10), 'g.png')",
    "    outs.append('lolos-besar')",
    "except ValueError:",
    "    outs.append('tolak-besar')",
    "print(' '.join(outs))",
])
p = subprocess.run(
    [PY, "-c", prog],
    cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
    errors="replace", env=ENV, timeout=120)
ck("save_asset menolak .exe dan data raksasa",
   p.returncode == 0 and "tolak-exe" in (p.stdout or "")
   and "tolak-besar" in (p.stdout or ""),
   ((p.stdout or "") + (p.stderr or ""))[-300:])

# ---- 9. wizard setup --check (headless, tanpa Tk) ----------------------------
code, out = run("setup", "--check")
ck("setup --check keluar 0", code == 0, out[-300:])
ck("setup --check melapor vault + telegram",
   "vault" in out and "telegram" in out, out[-300:])

print(f"\n{PASS} PASS / {FAIL} FAIL (total {PASS + FAIL})")
sys.exit(1 if FAIL else 0)
