"""
repos.py — discover and track every git repository on the machine.

Two phases, deliberately separated by cost:

``discover``
    Walk configured roots for ``.git``. Bounded by a directory budget and a
    skip-list (``node_modules``, ``.venv``, ``AppData``) because a naive
    ``D:\\`` walk on this laptop takes minutes and thrashes the disk.

``inspect``
    Run ``git`` per repository for branch, last commit and dirty count. Capped
    and parallelised through a thread pool, since each call is an external
    process with real latency.

The 7 "Jev" repositories the user works on are ordinary entries in this output;
nothing is hardcoded for them.
"""

from __future__ import annotations

import concurrent.futures
import os
import subprocess
import time
from pathlib import Path
from typing import Iterable

from core.config import config
from core.log import get_logger

log = get_logger("lifeos.repos")

__all__ = ["discover", "inspect", "scan", "git"]

SKIP_DIRS = {
    "node_modules", ".venv", "venv", "__pycache__", ".git", ".svn", ".hg",
    "AppData", "$RECYCLE.BIN", "System Volume Information", "Windows",
    "Program Files", "Program Files (x86)", "ProgramData", "build", "dist",
    ".next", ".nuxt", "target", "vendor", ".gradle", ".m2", ".cargo",
    ".rustup", ".npm", ".bun", ".cache", ".pnpm-store", "site-packages",
    ".idea", ".vs", "coverage", ".pytest_cache", ".mypy_cache", "bin", "obj",
    ".venv-linux", "venv312", "__pypackages__", ".tox", ".parcel-cache",
    "Temp", "tmp", "cache", "WUDownloadCache", "seekpreviews", "subtitles",
}

GIT_TIMEOUT = 12


def _env() -> dict:
    """A git environment that never blocks on credential or editor prompts."""
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_PAGER"] = "cat"
    env["LC_ALL"] = "C"
    return env


def git(args: list[str], cwd: Path, timeout: int = GIT_TIMEOUT) -> tuple[int, str]:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            # Never inherit the console code page. Commit subjects and author
            # names here are frequently non-ASCII, and cp1252 would raise
            # UnicodeDecodeError inside a reader thread.
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=_env(),
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    return result.returncode, (result.stdout or "").strip()


def _looks_like_repo(path: Path) -> bool:
    git_path = path / ".git"
    if git_path.is_dir():
        return True
    # Worktrees and submodules use a .git *file* containing "gitdir: ...".
    return git_path.is_file()


def discover(
    roots: Iterable[str] | None = None,
    dir_budget: int = 60_000,
    max_repos: int = 400,
    max_depth: int = 6,
) -> list[Path]:
    """Find git repositories under the given roots, breadth-first and depth-capped.

    The walk is breadth-first with a hard ``max_depth``. Both matter: a plain
    depth-first walk on this machine spent 65 seconds descending into toolchains,
    and a depth cap of 4 finished in 0.2s but silently missed 20 real projects
    under ``Environments\\laragon`` and ``Environments\\xampp``. Depth 6 finds all
    70 in under four seconds, which is the right trade.
    """
    roots = list(roots or config.get("agents.repo_roots", []) or [])
    found: list[Path] = []
    seen: set[str] = set()
    visited = 0

    for root_raw in roots:
        root = Path(root_raw)
        if not root.is_dir():
            continue
        frontier: list[Path] = [root]
        depth = 0
        while frontier and depth < max_depth:
            next_frontier: list[Path] = []
            for current in frontier:
                if visited >= dir_budget:
                    log.warn("budget direktori habis (%d)", dir_budget)
                    return found
                if len(found) >= max_repos:
                    log.warn("batas %d repo tercapai, berhenti", max_repos)
                    return found
                try:
                    children = sorted(current.iterdir())
                except (OSError, PermissionError):
                    continue
                visited += 1
                for child in children:
                    try:
                        if not child.is_dir():
                            continue
                    except OSError:
                        continue
                    if child.name in SKIP_DIRS:
                        continue
                    if _looks_like_repo(child):
                        key = str(child).lower()
                        if key not in seen:
                            seen.add(key)
                            found.append(child)
                        continue  # a repo is a leaf; nested repos are ignored
                    next_frontier.append(child)
            frontier = next_frontier
            depth += 1
    return found


def _group_name(path: Path, roots: Iterable[str]) -> str:
    for root_raw in roots or ():
        root = Path(root_raw)
        try:
            rel = path.relative_to(root)
        except ValueError:
            continue
        head = rel.parts[0] if rel.parts else ""
        return f"{root.name}/{head}" if len(rel.parts) > 1 or head else root.name
    return ""


def inspect_one(path: Path, roots: Iterable[str], deep: bool = False) -> dict:
    """Branch, last commit and dirty count for one repository.

    ``deep`` controls the two expensive extras: a full ``git status`` that walks
    untracked files, and an ahead/behind query that shells out once per repo.
    Both are skipped by default because together they turned a 70-repo scan
    from ~20s into ~95s on this laptop.
    """
    record: dict = {
        "path": str(path),
        "name": path.name,
        "group_name": _group_name(path, roots),
        "vcs": "git",
        "branch": "",
        "last_commit": "",
        "last_commit_at": None,
        "dirty_files": 0,
        "ahead": 0,
        "behind": 0,
        "meta": {},
    }

    code, branch = git(["rev-parse", "--abbrev-ref", "HEAD"], path)
    if code == 0:
        record["branch"] = branch

    code, out = git(["log", "-1", "--format=%H%x1f%an%x1f%at%x1f%s"], path)
    if code == 0 and out.count("\x1f") >= 3:
        parts = out.split("\x1f")
        record["last_commit"] = parts[0][:12]
        record["meta"]["author"] = parts[1]
        # %at is a raw epoch integer — no timezone parsing, no locale involved.
        try:
            record["last_commit_at"] = float(parts[2])
        except (ValueError, IndexError):
            pass
        if len(parts) > 3:
            record["meta"]["subject"] = parts[3][:300]

    if deep:
        code, status = git(["status", "--porcelain"], path, timeout=25)
        if code == 0 and status:
            record["dirty_files"] = len(status.splitlines())

        # Ahead/behind only means something when an upstream is configured.
        code, counts = git(["rev-list", "--left-right", "--count", "@{u}...HEAD"], path)
        if code == 0:
            parts = counts.split()
            if len(parts) == 2:
                try:
                    record["behind"] = int(parts[0])
                    record["ahead"] = int(parts[1])
                except ValueError:
                    pass

    return record


def inspect(
    paths: Iterable[Path],
    roots: Iterable[str] | None = None,
    workers: int = 8,
    deep: bool = False,
) -> list[dict]:
    paths = list(paths)
    if not paths:
        return []
    roots = list(roots or config.get("agents.repo_roots", []) or [])
    out: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(inspect_one, p, roots, deep): p for p in paths}
        for future in concurrent.futures.as_completed(futures):
            try:
                out.append(future.result())
            except Exception as exc:
                log.warn("inspect gagal %s: %s", futures[future], exc)
    out.sort(key=lambda r: r.get("last_commit_at") or 0, reverse=True)
    return out


def scan(persist: bool = True, deep: bool = False) -> dict:
    """Full discover + inspect pass. Optionally cache the result in SQLite."""
    started = time.time()
    roots = config.get("agents.repo_roots", []) or []
    paths = discover(
        roots,
        max_repos=int(config.get("agents.max_repos_per_scan", 400)),
    )
    log.info("ditemukan %d repo", len(paths))
    records = inspect(paths, roots, deep=deep)
    elapsed = time.time() - started

    if persist:
        try:
            from core.db import get_db

            get_db().upsert_repos(records)
        except Exception as exc:
            log.warn("gagal menyimpan repo: %s", exc)

    return {
        "repos": records,
        "count": len(records),
        "elapsed_sec": round(elapsed, 2),
        "roots": roots,
    }


def summary(records: list[dict]) -> dict:
    """Aggregate stats the dashboard shows at a glance."""
    if not records:
        return {"total": 0, "dirty": 0, "branches": {}, "groups": {}}
    branches: dict[str, int] = {}
    groups: dict[str, int] = {}
    dirty = 0
    for rec in records:
        branch = rec.get("branch") or "(detached)"
        branches[branch] = branches.get(branch, 0) + 1
        group = rec.get("group_name") or "lainnya"
        groups[group] = groups.get(group, 0) + 1
        if rec.get("dirty_files"):
            dirty += 1
    return {
        "total": len(records),
        "dirty": dirty,
        "branches": dict(sorted(branches.items(), key=lambda kv: -kv[1])[:12]),
        "groups": dict(sorted(groups.items(), key=lambda kv: -kv[1])[:12]),
    }


if __name__ == "__main__":  # pragma: no cover
    import json

    from core.log import setup_logging

    setup_logging()
    result = scan()
    print(f"\n{result['count']} repo dalam {result['elapsed_sec']}s\n")
    print(json.dumps(summary(result["repos"]), indent=2, ensure_ascii=False))
    print("\n10 repo terakhir aktif:")
    for rec in result["repos"][:10]:
        when = (
            time.strftime("%Y-%m-%d %H:%M", time.localtime(rec["last_commit_at"]))
            if rec.get("last_commit_at")
            else "-"
        )
        flag = f" *{rec['dirty_files']}*" if rec.get("dirty_files") else ""
        print(
            f"  {when}  {rec['name'][:28]:<28} {rec.get('branch','')[:18]:<18}"
            f" {rec.get('group_name','')}{flag}"
        )
