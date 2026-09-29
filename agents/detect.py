"""
detect.py — probe the catalog and report what is actually installed.

For every :class:`~agents.registry.AgentSpec` this module answers four questions
cheaply and without executing the agent:

    installed   does at least one config/data directory exist?
    health      ok | degraded | missing  (missing config, CLI absent, etc.)
    version     read from a version file or ``--version`` when cheap
    sessions    how much session history exists, and how fresh

Session *counting* is separate from session *reading* (see :mod:`agents.sessions`),
because a count only needs directory sizes and stat calls while a read has to
parse files. The dashboard can therefore render the roster instantly and fill in
conversation details a moment later.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from .registry import (
    SPECS,
    AgentSpec,
    SessionSource,
    all_drive_roots,
    discover_candidates,
    expand,
)
from core.log import get_logger

log = get_logger("lifeos.detect")

__all__ = ["detect_all", "probe_spec", "detect_drives", "sizing"]


def sizing(path: Path) -> dict[str, Any]:
    """Cheap size/mtime/count summary for a directory, bounded in depth."""
    info = {"path": str(path), "exists": False, "files": 0, "bytes": 0, "mtime": 0.0}
    if not path.exists():
        return info
    info["exists"] = True
    if path.is_file():
        try:
            stat = path.stat()
        except OSError:
            return info
        info.update(files=1, bytes=stat.st_size, mtime=stat.st_mtime)
        return info

    files = 0
    total = 0
    newest = 0.0
    try:
        for child in path.rglob("*"):
            if not child.is_file():
                continue
            try:
                stat = child.stat()
            except OSError:
                continue
            files += 1
            total += stat.st_size
            if stat.st_mtime > newest:
                newest = stat.st_mtime
            if files >= 20_000:  # safety valve on pathological trees
                break
    except OSError:
        pass
    info.update(files=files, bytes=total, mtime=newest)
    return info


_VERSION_FILES = {
    "version.json": r'"version"\s*:\s*"([^"]+)"',
    "package.json": r'"version"\s*:\s*"([^"]+)"',
}


def _read_version_file(root: Path) -> str:
    for name, pattern in _VERSION_FILES.items():
        candidate = root / name
        if not candidate.is_file():
            continue
        try:
            text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return ""


def _cli_version(cli_path: str) -> str:
    """Ask a CLI its version, but only for cheap, well-known invocations."""
    if not cli_path:
        return ""
    name = Path(cli_path).stem.lower()
    if name.startswith("opencode"):
        args = ["--version"]
    elif name in ("claude", "codex", "gemini", "copilot", "hermes", "n8n", "aider"):
        args = ["--version"]
    else:
        return ""
    try:
        result = subprocess.run(
            [cli_path, *args],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    out = (result.stdout or result.stderr or "").strip()
    match = re.search(r"(\d+\.\d+\.\d+(?:[-+][\w.]+)?)", out)
    return match.group(1) if match else out.splitlines()[0][:40] if out else ""


def _count_sessions(spec: AgentSpec) -> tuple[int, float, list[dict]]:
    """Return (session_count, newest_mtime, per-source detail)."""
    count = 0
    newest = 0.0
    details: list[dict] = []

    for src in spec.sessions:
        path = expand(src.path)
        detail = {
            "kind": src.kind,
            "label": src.label or src.kind,
            "path": str(path),
            "count": 0,
            "mtime": 0.0,
            "available": path.exists(),
            "counts_as_sessions": src.counts_as_sessions,
        }
        if not path.exists():
            details.append(detail)
            continue

        if src.kind == "sqlite":
            try:
                stat = path.stat()
                detail["bytes"] = stat.st_size
                detail["mtime"] = stat.st_mtime
                newest = max(newest, stat.st_mtime)
            except OSError:
                pass
            # Counting rows in a 1.5 GB table is not free; the session reader
            # does it on demand. Mark the total as "not yet known" so callers
            # can tell "zero sessions" apart from "not counted yet".
            if src.counts_as_sessions:
                detail["count"] = -1
        elif src.kind in ("jsonl", "json"):
            try:
                stat = path.stat()
                detail["mtime"] = stat.st_mtime
                detail["bytes"] = stat.st_size
                newest = max(newest, stat.st_mtime)
            except OSError:
                pass
            # Line count for jsonl is a fast streaming pass.
            if src.kind == "jsonl" and path.is_file():
                try:
                    with path.open("r", encoding="utf-8", errors="replace") as fh:
                        detail["count"] = sum(1 for _ in fh)
                except OSError:
                    detail["count"] = 0
        else:  # files
            info = sizing(path)
            detail["mtime"] = info["mtime"]
            detail["bytes"] = info["bytes"]
            detail["count"] = info["files"]
            newest = max(newest, info["mtime"])

        if src.counts_as_sessions:
            count += max(0, detail["count"])
        details.append(detail)

    # A negative component means "present but not counted yet" — propagate that
    # so the dashboard can say "belum dihitung" instead of a misleading zero.
    if any(d["count"] < 0 for d in details if d["counts_as_sessions"]):
        total: int | float = -1
    else:
        total = count

    return total, newest, details


def probe_spec(spec: AgentSpec, deep: bool = False) -> dict[str, Any]:
    """Produce one agent record. Pure filesystem + optional cheap --version."""
    config_dir = spec.first_existing(spec.config_dirs)
    data_dir = spec.first_existing(spec.data_dirs)
    cli_path = spec.resolve_cli() if spec.cli_commands else ""

    installed = bool(config_dir or data_dir or cli_path)
    marks_found: list[str] = []
    for mark in spec.marks:
        if config_dir and (config_dir / mark).exists():
            marks_found.append(mark)
        elif data_dir and (data_dir / mark).exists():
            marks_found.append(mark)

    version = ""
    for base in (config_dir, data_dir):
        if base and base.is_dir() and not version:
            version = _read_version_file(base)
    if not version and deep and cli_path:
        version = _cli_version(cli_path)

    sessions_count, last_active, session_details = _count_sessions(spec)

    # Health: a CLI on PATH but no config dir usually means a broken/partial
    # install, and a config dir with an unreadable session store is degraded.
    if not installed:
        health = "missing"
    elif spec.kind == "cli" and not config_dir and not data_dir:
        health = "degraded"
    elif not session_details or not any(d["available"] for d in session_details):
        # Config present but no session source found — still fine, just quiet.
        health = "ok"
    else:
        health = "ok"

    return {
        "agent_id": spec.agent_id,
        "name": spec.name,
        "family": spec.family,
        "kind": spec.kind,
        "vendor": spec.vendor,
        "home_dir": str(config_dir) if config_dir else "",
        "data_dir": str(data_dir) if data_dir else "",
        "config_dir": str(config_dir) if config_dir else "",
        "cli_path": cli_path,
        "version": version,
        "installed": installed,
        "health": health,
        "sessions": sessions_count,
        "last_active": last_active or None,
        "summary": spec.summary,
        "marks_found": marks_found,
        "session_sources": session_details,
        "tags": list(spec.tags),
        "auto": bool(getattr(spec, "auto", False)),
    }

def detect_drives() -> list[dict]:
    """Report every fixed drive with free/total space, for the dashboard."""
    import shutil

    out: list[dict] = []
    for root in all_drive_roots():
        usage = shutil.disk_usage(root)
        out.append(
            {
                "drive": str(root),
                "total": usage.total,
                "used": usage.used,
                "free": usage.free,
                "used_pct": round((usage.used / usage.total) * 100, 1)
                if usage.total
                else 0.0,
            }
        )
    return out


def detect_all(
    include_auto: bool = True, deep: bool = False
) -> tuple[list[dict], list[dict]]:
    """Probe the whole catalog.

    Returns ``(known_records, auto_records)``. Auto records are agents found by
    the heuristic drive sweep that are not in the curated catalog — surfaced so a
    newly installed agent shows up as "belum terdaftar" rather than being
    silently ignored.
    """
    known: list[dict] = []
    for spec in SPECS:
        try:
            known.append(probe_spec(spec, deep=deep))
        except Exception as exc:  # never let one agent break the whole scan
            log.warn("probe gagal untuk %s: %s", spec.agent_id, exc)
            known.append(
                {
                    "agent_id": spec.agent_id,
                    "name": spec.name,
                    "family": spec.family,
                    "kind": spec.kind,
                    "installed": False,
                    "health": "error",
                    "session_sources": [],
                    "error": str(exc),
                }
            )

    auto: list[dict] = []
    if include_auto:
        known_paths = set()
        for rec in known:
            for key in ("home_dir", "data_dir", "config_dir"):
                if rec.get(key):
                    known_paths.add(str(Path(rec[key]).name).lower())
        for cand in discover_candidates():
            name = str(Path(cand["config_dirs"][0]).name).lower()
            if name in known_paths:
                continue
            try:
                auto.append(probe_spec(AgentSpec(**cand), deep=False))
            except Exception:
                continue

    return known, auto


if __name__ == "__main__":  # pragma: no cover
    from core.log import setup_logging

    setup_logging()
    known, auto = detect_all(deep=False)
    installed = [r for r in known if r["installed"]]
    print(f"\nTERPASANG: {len(installed)} dari {len(known)} entri katalog")
    print(f"DITEMUKAN OTOMATIS: {len(auto)}\n")
    for rec in sorted(installed, key=lambda r: (r["family"], r["name"])):
        ver = f" v{rec['version']}" if rec["version"] else ""
        sess = rec["sessions"]
        sess_disp = "belum dihitung" if sess < 0 else f"{sess} sesi"
        assets = sum(
            d["count"]
            for d in rec["session_sources"]
            if not d["counts_as_sessions"] and d["count"] > 0
        )
        if assets:
            sess_disp += f" +{assets} aset"
        last = (
            time.strftime("%Y-%m-%d", time.localtime(rec["last_active"]))
            if rec["last_active"]
            else "-"
        )
        print(
            f"  [{rec['health']:8}] {rec['name']:<22}{ver:<12} "
            f"{sess_disp:>16}  last:{last}"
        )
    if auto:
        print("\n belum terdaftar (ditemukan otomatis):")
        for rec in auto:
            print(f"    + {rec['name']}  ({rec['config_dir']})")
    print()
