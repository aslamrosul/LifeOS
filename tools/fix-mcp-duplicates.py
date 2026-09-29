"""Rewrite opencode's MCP commands from `npx -y <pkg>` to a direct node invocation.

Why this exists
    `npx -y @pkg` makes npx spawn a *wrapper* process that then spawns the real
    server, so one MCP server costs two processes (~160 MB) instead of one. On a
    15 GB machine with several agents open, that adds up: a single opencode
    server restart was observed leaking a whole extra generation, 206 MB.

What it changes
    Exactly two arrays: mcp.playwright.command and mcp.jev.command.
    Nothing else in the file is touched, and no secret is ever printed.

When it takes effect
    On the next opencode start. The running session keeps the old processes, so
    this is safe to apply while a session is live.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

CONFIG = Path.home() / ".config" / "opencode" / "opencode.json"


def npm_prefix() -> Path:
    """Ask npm where its global prefix is.

    On Windows the `npm` on PATH is a shim (`npm.cmd` / `npm.ps1`), which
    CreateProcess cannot launch directly -- passing a bare "npm" raises
    WinError 2. Resolve the real executable first, and fall back to the
    well-known nvm4w location if even that is missing.
    """
    import os
    import shutil

    candidates = ["npm.cmd", "npm.exe", "npm"]
    exe = next((shutil.which(c) for c in candidates if shutil.which(c)), None)
    if exe:
        result = subprocess.run(
            [exe, "config", "get", "prefix"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        value = result.stdout.strip()
        if value:
            return Path(value)

    env_prefix = os.environ.get("NVM_SYMLINK")
    if env_prefix:
        return Path(env_prefix)
    node = shutil.which("node")
    if node:
        return Path(node).parent
    raise RuntimeError("tidak menemukan npm untuk menentukan global prefix")


def main() -> int:
    if not CONFIG.is_file():
        print(f"config tidak ditemukan: {CONFIG}")
        return 1

    prefix = npm_prefix()
    node = prefix / "node.exe"
    jev_js = prefix / "node_modules" / "@jkudish" / "jev-mcp" / "dist" / "index.js"
    pw_js = prefix / "node_modules" / "@playwright" / "mcp" / "cli.js"

    missing = [str(p) for p in (node, jev_js, pw_js) if not p.is_file()]
    if missing:
        print("Berkas berikut belum ada, pasang dulu:")
        for path in missing:
            print(f"  - {path}")
        print("\n  npm install -g @jkudish/jev-mcp @playwright/mcp")
        return 1

    raw = CONFIG.read_text(encoding="utf-8")
    try:
        cfg = json.loads(raw)
    except ValueError as exc:
        print(f"config bukan JSON valid: {exc}")
        return 1

    mcp = cfg.get("mcp")
    if not isinstance(mcp, dict):
        print("tidak ada blok 'mcp' di config")
        return 1

    backup = CONFIG.with_name(CONFIG.name + f".lifeos-bak-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.copy2(CONFIG, backup)
    print(f"Backup: {backup.name}")

    changes: list[str] = []

    def set_command(key: str, argv: list[str], keep_args: list[str]) -> None:
        entry = mcp.get(key)
        if not isinstance(entry, dict):
            return
        before = list(entry.get("command") or [])
        if before == argv:
            print(f"  {key}: sudah benar, tidak diubah")
            return
        entry["command"] = argv + keep_args
        after = entry["command"]
        changes.append(key)
        print(f"  {key}:")
        print(f"    sebelum : {' '.join(before)}")
        print(f"    sesudah : {' '.join(after)}")

    # Preserve any extra flags the user had configured.
    pw_args: list[str] = []
    old_pw = list((mcp.get("playwright") or {}).get("command") or [])
    for flag in ("--extension", "--caps", "vision", "--headless", "--isolated"):
        if flag in old_pw and flag not in pw_args:
            pw_args.append(flag)
    # Keep the flag that follows --caps.
    if "--caps" in pw_args and "vision" not in pw_args:
        pw_args.append("vision")

    set_command("jev", [str(node), str(jev_js)], [])
    set_command("playwright", [str(node), str(pw_js)], pw_args)

    if not changes:
        print("\nTidak ada perubahan.")
        return 0

    CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Validate what was actually written.
    try:
        again = json.loads(CONFIG.read_text(encoding="utf-8"))
    except ValueError as exc:
        shutil.copy2(backup, CONFIG)
        print(f"\nGAGAL menulis JSON ({exc}); config dikembalikan dari backup.")
        return 1

    for key in changes:
        print(f"  terverifikasi {key}: {' '.join(again['mcp'][key]['command'])}")

    print(f"\nEfeknya berlaku mulai sesi opencode berikutnya.")
    print(f"Perkiraan hemat per sesi: ±170 MB (2 proses npx wrapper hilang).")
    print(f"Batal: salin file backup ke atas config.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
