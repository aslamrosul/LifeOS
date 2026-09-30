"""
bridge.py — make every AI agent on this machine log through LifeOS.

The user's problem: four-plus agents each have their own idea of where a task
log goes, and the rules are duplicated across four config files that drift apart.
The fix is a single canonical instruction block, generated from this file, and
written into every agent's global config in one pass.

What it touches
    opencode   ~/.config/opencode/AGENTS.md
    cline      ~/.cline/AGENTS.md            (+ .clinerules shim)
    claude     ~/.claude/CLAUDE.md
    codex      ~/.codex/AGENTS.md
    workbuddy  ~/.workbuddy-ai/AGENTS.md
    antigravity  ~/.antigravity/AGENTS.md

Every write is idempotent: the block is delimited by HTML comments and is
replaced wholesale, so running this twice changes nothing. Files are backed up
once, as ``<name>.lifeos-bak``, and never overwritten if that backup exists --
the first version that ever worked is always recoverable.

Agent files are *appended to*, never truncated. Anything the user wrote by hand
above the block is preserved.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import sys
from pathlib import Path
from typing import Iterable

from core.config import config
from core.log import get_logger
from core.vault import wib

log = get_logger("lifeos.bridge")

__all__ = ["BLOCK", "AGENTS", "install", "uninstall", "status", "render_block"]

BEGIN = "<!-- BEGIN LIFEOS (do not edit this block; regenerate with: lifeos bridge) -->"
END = "<!-- END LIFEOS -->"

# The canonical instruction every agent receives. Kept deliberately short:
# long rule blocks get skimmed, and a skimming agent logs badly.
#
# Semua path di dalamnya DIGENERASI dari mesin yang sedang menjalankan
# `lifeos bridge` — bukan hardcode D:\... — supaya blok yang tertulis ke
# AGENTS.md agent lain tetap benar di instalasi Windows baru, Linux, macOS,
# bahkan kalau repo dipindah folder.
_REPO = Path(__file__).resolve().parents[1]
_LIFEOS_PY = str(_REPO / "lifeos.py")
_VAULT = str(config.vault)
_SHELL = "powershell" if sys.platform == "win32" else "bash"
_PY = "python" if sys.platform == "win32" else "python3"

BLOCK = f"""
{BEGIN}

## LifeOS — wajib untuk semua agent AI di laptop ini

Semua pekerjaanmu WAJIB dicatat lewat LifeOS. Ini satu-satunya pintu masuk,
supaya opencode, cline, antigravity, workbuddy, claude, dan codex punya satu
riwayat yang bisa dibaca dashboard dan dikirim ke Telegram.

Vault Obsidian: `{_VAULT}` — tetap sumber kebenaran untuk konten.
LifeOS menambah index, pengingat, dan rekap. Jangan mengarang folder baru.

### 1. Catat setiap task yang selesai

```{_SHELL}
{_PY} "{_LIFEOS_PY}" log --title "<judul task>" --summary "<2-4 kalimat: apa yang dikerjakan dan hasil>" --files "a.py,b.py" --decisions "alasan pilihan solusi"
```

`--prompt` diisi prompt user verbatim. `--source` otomatis terisi dari nama agent.

### 2. Simpan insight

```{_SHELL}
{_PY} "{_LIFEOS_PY}" note "<ide>" --tag <tag>
```

### 3. Buat pengingat

```{_SHELL}
{_PY} "{_LIFEOS_PY}" task "<judul>" --when "besok jam 9"
```

Pahami bahasa Indonesia: `besok`, `lusa`, `pagi/siang/sore`, `jam 14:30`,
`setiap tanggal 25 jam 9`, `setiap 3 hari`, `tiap minggu Senin`, `2026-10-01 20:00`.

### 4. Sebelum jawab, cek konteks (opsional tapi berguna)

```{_SHELL}
{_PY} "{_LIFEOS_PY}" status
{_PY} "{_LIFEOS_PY}" agents
```

### Aturan keras

- JANGAN tulis secrets. LifeOS sudah menyaring otomatis, tapi jangan pernah
  menempelkan API key atau token ke dalam ringkasan.
- JANGAN gagalkan task utama hanya karena logging gagal. Kalau LifeOS error,
  lanjutkan pekerjaan lalu sebutkan singkat di jawaban akhir.
- JANGAN membuat file log manual di vault. Semua lewat LifeOS.
- Kalau user minta "ingat", "ingatkan", "pengingat", atau "kirim ke telegram",
  itu fitur LifeOS, bukan tugas manual. Panggil `lifeos task`.

{END}
"""


def _home() -> Path:
    return Path(os.environ.get("USERPROFILE") or os.environ.get("HOME")
                or str(Path.home()))


def _appdata() -> Path:
    if raw := os.environ.get("APPDATA"):
        return Path(raw)
    if sys.platform == "win32":
        return _home() / "AppData" / "Roaming"
    # Linux/macOS: profil agent mengikuti XDG (opencode/cline/claude dsb.)
    if raw := os.environ.get("XDG_CONFIG_HOME"):
        return Path(raw)
    return _home() / ".config"


# id -> (label, [candidate paths relative to the profile])
AGENTS: dict[str, tuple[str, list[str]]] = {
    "opencode": ("OpenCode", [".config/opencode/AGENTS.md"]),
    "cline": ("Cline", [".cline/AGENTS.md", ".clinerules"]),
    "claude": ("Claude", [".claude/CLAUDE.md"]),
    "codex": ("Codex", [".codex/AGENTS.md"]),
    "workbuddy": ("WorkBuddy", [".workbuddy-ai/AGENTS.md", ".workbuddy/AGENTS.md"]),
    "antigravity": ("Antigravity", [".antigravity/AGENTS.md", ".antigravity-ide/AGENTS.md"]),
    "gstack": ("gstack", [".gstack/AGENTS.md"]),
}

_PATTERN = re.compile(
    re.escape(BEGIN) + r".*?" + re.escape(END) + r"\s*", re.DOTALL
)


def render_block() -> str:
    return BLOCK.strip() + "\n"


def _targets() -> list[tuple[str, Path]]:
    home = _home()
    out: list[tuple[str, Path]] = []
    for agent_id, (_label, rels) in AGENTS.items():
        for rel in rels:
            path = home / rel
            # Only report the first existing location per agent, plus the
            # canonical one so a fresh install still gets instructions.
            out.append((agent_id, path))
    return out


def _write(path: Path, block: str, dry_run: bool) -> str:
    """Insert or replace the block. Returns 'created' | 'updated' | 'unchanged' | 'skipped'."""
    if not path.parent.is_dir():
        return "skipped"

    existing = ""
    if path.exists():
        try:
            existing = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return "skipped"

    if BEGIN in existing:
        updated = _PATTERN.sub(block, existing, count=1)
        if updated == existing:
            return "unchanged"
        action = "updated"
    else:
        separator = "\n" if existing.strip() else ""
        updated = existing.rstrip("\n") + separator + "\n" + block
        action = "created"

    if dry_run:
        return action

    if action == "created" and path.exists():
        backup = path.with_name(path.name + ".lifeos-bak")
        if not backup.exists():
            try:
                backup.write_text(existing, encoding="utf-8")
            except OSError as exc:
                log.warn("gagal membuat backup %s: %s", backup, exc)
                return "skipped"

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(updated, encoding="utf-8")
    except OSError as exc:
        log.warn("gagal menulis %s: %s", path, exc)
        return "skipped"
    return action


def install(dry_run: bool = False, agents: Iterable[str] | None = None) -> list[dict]:
    """Write the LifeOS block into every agent's global config."""
    wanted = set(agents) if agents else None
    block = render_block()
    results: list[dict] = []
    seen_agents: set[str] = set()

    for agent_id, path in _targets():
        if wanted and agent_id not in wanted:
            continue
        if agent_id in seen_agents and path.exists():
            continue
        action = _write(path, block, dry_run)
        if action != "skipped":
            seen_agents.add(agent_id)
        results.append(
            {
                "agent": agent_id,
                "label": AGENTS[agent_id][0],
                "path": str(path),
                "action": action,
                "exists": path.exists(),
            }
        )

    if not dry_run:
        log.info("jembatan LifeOS dipasang untuk %d agent", len(seen_agents))
    return results


def uninstall(dry_run: bool = False) -> list[dict]:
    """Remove the block, leaving hand-written content intact."""
    results: list[dict] = []
    for agent_id, path in _targets():
        if not path.exists():
            continue
        try:
            existing = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if BEGIN not in existing:
            continue
        cleaned = _PATTERN.sub("", existing)
        results.append(
            {
                "agent": agent_id,
                "path": str(path),
                "action": "would-remove" if dry_run else "removed",
            }
        )
        if not dry_run:
            try:
                path.write_text(cleaned, encoding="utf-8")
            except OSError as exc:
                log.warn("gagal membersihkan %s: %s", path, exc)
    return results


def status() -> list[dict]:
    """Which agents currently carry the block."""
    out: list[dict] = []
    for agent_id, (label, rels) in AGENTS.items():
        present = False
        found_at = ""
        for rel in rels:
            path = _home() / rel
            if not path.exists():
                continue
            try:
                if BEGIN in path.read_text(encoding="utf-8", errors="replace"):
                    present = True
                    found_at = str(path)
                    break
            except OSError:
                continue
        out.append(
            {
                "agent": agent_id,
                "label": label,
                "installed": present,
                "path": found_at or str(_home() / rels[0]),
                "config_exists": any((_home() / rel).exists() for rel in rels),
            }
        )
    return out


if __name__ == "__main__":  # pragma: no cover
    from core.log import make_console_utf8, setup_logging

    setup_logging()
    make_console_utf8()

    import sys

    dry = "--apply" not in sys.argv
    print()
    print(f"  LifeOS Bridge — {'DRY RUN' if dry else 'LIVE'}")
    print(f"  {'=' * 58}")
    for row in install(dry_run=dry):
        mark = {"created": "+", "updated": "~", "unchanged": "=", "skipped": "-"}.get(
            row["action"], "?"
        )
        print(f"  [{mark}] {row['label']:<14}{row['action']:<10}{row['path']}")
    print()
    if dry:
        print("  Jalankan ulang dengan --apply untuk menulis.")
    print()
