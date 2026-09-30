"""
vault.py — the Obsidian vault as LifeOS's content layer.

Everything a human would want to read, search, edit and sync lives in plain
Markdown. This module is the only place that touches the filesystem inside the
vault, which keeps note-writing rules (frontmatter shape, filename convention,
redaction) in one auditable spot.

Writes are atomic: content goes to a ``.tmp`` sibling and is then ``replace``d,
so a crash mid-write can never truncate a note Obsidian is reading.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Iterable

from . import frontmatter as fm
from .config import WIB, config
from .log import get_logger, redact

log = get_logger("lifeos.vault")

__all__ = ["Vault", "slugify", "get_vault"]

_SLUG_STRIP = re.compile(r"[^a-z0-9]+")
_TAG_STRIP = re.compile(r"[^\w\s\-]", re.UNICODE)


def slugify(text: str, max_words: int = 5) -> str:
    """Lowercase, ascii-folded, hyphenated slug of at most ``max_words`` words."""
    folded = unicodedata.normalize("NFKD", text)
    ascii_only = folded.encode("ascii", "ignore").decode("ascii").lower()
    words = [w for w in _SLUG_STRIP.split(ascii_only) if w]
    if not words:
        # Non-latin input (e.g. all Chinese/emoji) still needs a stable filename.
        digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
        return f"note-{digest}"
    return "-".join(words[:max_words])


def wib() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone(_dt.timedelta(seconds=WIB)))


def wib_stamp() -> str:
    return wib().strftime("%Y-%m-%d %H:%M")


def wib_compact() -> str:
    return wib().strftime("%Y-%m-%d-%H%M")


class Vault:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root else config.vault
        self.layout = config.get("vault_layout", {}) or {}

    # -- paths ----------------------------------------------------------- #
    def folder(self, key: str) -> Path:
        name = self.layout.get(key) or key
        return self.root / name

    @property
    def exists(self) -> bool:
        return self.root.is_dir()

    def ensure(self) -> None:
        try:
            for name in self.layout.values():
                (self.root / str(name)).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.warn("gagal membuat folder vault: %s", exc)

    def _atomic_write(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        try:
            tmp.write_text(content, encoding="utf-8")
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    # -- read ------------------------------------------------------------ #
    def read(self, path: Path) -> tuple[dict, str]:
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            log.warn("gagal baca %s: %s", path, exc)
            return {}, ""
        return fm.split(content)

    def read_raw(self, path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def read_meta(self, path: Path) -> dict:
        return self.read(path)[0]

    def iter_notes(
        self, folder: str | None = None, recursive: bool = True
    ) -> Iterable[Path]:
        base = self.folder(folder) if folder else self.root
        if not base.is_dir():
            return []
        pattern = "**/*.md" if recursive else "*.md"
        return (p for p in base.glob(pattern) if p.is_file())

    # -- index ----------------------------------------------------------- #
    def index(self) -> list[dict]:
        """Walk the whole vault and return indexable note records."""
        rows: list[dict] = []
        if not self.exists:
            log.warn("vault tidak ditemukan: %s", self.root)
            return rows

        for path in self.root.rglob("*.md"):
            try:
                if ".obsidian" in path.parts or ".trash" in path.parts:
                    continue
                stat = path.stat()
            except OSError:
                continue

            rel = path.relative_to(self.root)
            folder = str(rel.parent).replace("\\", "/")
            folder = "" if folder == "." else folder

            meta, body = self.read(path)
            title = meta.get("title")
            if not isinstance(title, str) or not title.strip():
                for line in body.splitlines():
                    if line.startswith("#"):
                        title = line.lstrip("#").strip()
                        break
                else:
                    title = path.stem

            kind = _infer_kind(folder, meta)
            rows.append(
                {
                    "path": str(rel).replace("\\", "/"),
                    "folder": folder,
                    "title": str(title)[:200],
                    "created_at": _ts(meta.get("date") or meta.get("created")),
                    "updated_at": float(stat.st_mtime),
                    "size": int(stat.st_size),
                    "kind": kind,
                    "meta": {
                        "tags": _as_list(meta.get("tags")),
                        "source": meta.get("source"),
                        "project": meta.get("project"),
                        "status": meta.get("status"),
                    },
                }
            )
        return rows

    def search(self, term: str, limit: int = 40) -> list[dict]:
        """Substring search over note titles and bodies, newest first."""
        needle = term.strip().lower()
        if not needle:
            return []
        hits: list[tuple[float, dict]] = []
        for path in self.root.rglob("*.md"):
            try:
                if ".obsidian" in path.parts:
                    continue
                stat = path.stat()
                content = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if needle not in content.lower():
                continue
            meta, body = fm.split(content)
            title = str(meta.get("title") or path.stem)
            excerpt = _excerpt(body, needle)
            hits.append(
                (
                    float(stat.st_mtime),
                    {
                        "path": str(path.relative_to(self.root)).replace("\\", "/"),
                        "title": title,
                        "excerpt": excerpt,
                        "mtime": float(stat.st_mtime),
                        "tags": _as_list(meta.get("tags")),
                    },
                )
            )
        hits.sort(reverse=True)
        return [h for _, h in hits[:limit]]

    # -- write ----------------------------------------------------------- #
    def write(self, path: Path, meta: dict, body: str) -> Path:
        """Write a note with redacted metadata, creating parents as needed."""
        safe_meta = {k: _redact_deep(v) for k, v in (meta or {}).items()}
        content = fm.join(safe_meta, redact(body))
        self._atomic_write(path, content)
        return path

    def append(self, path: Path, line: str, header: str | None = None) -> Path:
        """Append one line, creating the file with ``header`` when absent."""
        clean = redact(line).rstrip()
        if path.exists():
            current = self.read_raw(path)
            if clean and clean in current.splitlines():
                return path  # idempotent: never duplicate a line
            prefix = "" if current.endswith("\n") or not current else "\n"
            self._atomic_write(path, current + prefix + clean + "\n")
        else:
            body = f"{header}\n\n" if header else ""
            self._atomic_write(path, body + clean + "\n")
        return path

    # -- assets (gambar/file dari paste, drag-drop, Telegram, asisten) ----- #
    ASSET_EXTS = {
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp",
        ".pdf", ".mp4", ".mp3", ".wav",
        ".txt", ".md", ".log", ".csv", ".json",
    }
    ASSET_MAX_BYTES = 8 * 1024 * 1024

    def save_asset(self, data: bytes, filename: str) -> Path:
        """Simpan biner ke ``90_Assets`` dengan nama unik. Kembalikan path.

        Menolak ekstensi di luar ``ASSET_EXTS`` dan data > 8 MB supaya vault
        tidak jadi tempat sampah biner. Penulisan atomik seperti note.
        """
        if not data:
            raise ValueError("data aset kosong")
        if len(data) > self.ASSET_MAX_BYTES:
            raise ValueError(f"aset {len(data)} byte melebihi 8 MB")
        suffix = Path(filename or "").suffix.lower()
        if suffix not in self.ASSET_EXTS:
            raise ValueError(f"ekstensi '{suffix or '?'}' tidak diizinkan")
        stem = slugify(Path(filename).stem or "aset") or "aset"
        stamp = wib_compact()
        folder = self.folder("assets")
        folder.mkdir(parents=True, exist_ok=True)
        for attempt in range(100):
            tail = "" if attempt == 0 else f"-{attempt}"
            path = folder / f"{stamp}-{stem}{tail}{suffix}"
            if not path.exists():
                break
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        log.info("aset disimpan: %s (%d byte)", path.name, len(data))
        return path

    def log_task(
        self,
        *,
        title: str,
        summary: str,
        source: str,
        project: str = "umum",
        files_changed: list[str] | None = None,
        prompt: str = "",
        decisions: list[str] | None = None,
        next_steps: list[str] | None = None,
        tags: list[str] | None = None,
    ) -> Path:
        """Create the canonical ``00_Inbox`` activity note, per vault AGENTS.md."""
        folder = self.folder("inbox")
        stamp = wib_compact()
        name = f"{stamp}-{source}-{slugify(title)}.md"
        path = folder / name

        meta: dict[str, Any] = {
            "date": wib_stamp(),
            "source": source,
            "project": project,
            "task": title,
            "files_changed": files_changed or [],
            "prompt_asli": prompt,
            "tags": sorted(set(["agentos", *(tags or [])])),
            "logged_by": "lifeos",
        }

        lines = [f"# {title}", "", "## Ringkasan", "", redact(summary).strip(), ""]
        if decisions:
            lines += ["## Keputusan", ""]
            lines += [f"- {redact(d)}" for d in decisions]
            lines.append("")
        if next_steps:
            lines += ["## Next", ""]
            lines += [f"- [ ] {redact(s)}" for s in next_steps]
            lines.append("")

        self.write(path, meta, "\n".join(lines))
        self.touch_daily(f"- {wib().strftime('%H:%M')} [{title}]({name}) ({source}) — {redact(summary).strip().splitlines()[0][:120] if summary.strip() else ''}")
        log.info("log dibuat: %s", path.name)
        return path

    def log_insight(
        self,
        *,
        title: str,
        body: str,
        source: str = "manual",
        url: str = "",
        tags: list[str] | None = None,
        project: str = "umum",
    ) -> Path:
        """Create a ``50_Insights`` note. Used by capture, Telegram and the CLI."""
        folder = self.folder("insights")
        stamp = wib_compact()
        path = folder / f"{stamp}-{source}-{slugify(title)}.md"

        clean_tags = sorted({t.lstrip("#").strip() for t in (tags or []) if t.strip()})
        meta: dict[str, Any] = {
            "date": wib_stamp(),
            "source": source,
            "project": project,
            "type": "insight",
            "tags": clean_tags or ["insight"],
        }
        if url:
            meta["url"] = url

        lines = [f"# {title}", ""]
        if url:
            lines += [f"🔗 {url}", ""]
        lines.append(redact(body).strip())
        if clean_tags:
            lines += ["", " ".join("#" + t for t in clean_tags)]

        self.write(path, meta, "\n".join(lines) + "\n")
        log.info("insight dibuat: %s", path.name)
        return path

    def touch_daily(self, line: str, date: _dt.date | None = None) -> Path:
        day = date or wib().date()
        path = self.folder("daily") / f"{day.isoformat()}.md"
        header = f"# {day.isoformat()}"
        self.append(path, line, header=header)
        return path

    # -- logbook --------------------------------------------------------- #
    def logbook_for(self, year: int, month: int) -> Path:
        return self.folder("logbook") / f"{year}-{month:02d}.md"

    def has_logbook(self, year: int, month: int) -> bool:
        return self.logbook_for(year, month).exists()

    # -- templates ------------------------------------------------------- #
    def template(self, name: str) -> str:
        """Load a template, trying the vault first, then the bundled folder."""
        for candidate in (
            self.folder("templates") / f"{name}.md",
            Path(__file__).resolve().parent.parent / "templates" / f"{name}.md",
        ):
            if candidate.exists():
                return self.read_raw(candidate)
        return ""

    def list_templates(self) -> list[str]:
        out: list[str] = []
        for base in (self.folder("templates"), Path(__file__).resolve().parent.parent / "templates"):
            if base.is_dir():
                out.extend(p.stem for p in base.glob("*.md"))
        return sorted(set(out))


def _infer_kind(folder: str, meta: dict) -> str:
    declared = meta.get("type")
    if isinstance(declared, str) and declared.strip():
        return declared.strip()
    head = (folder or "").split("/")[0]
    mapping = {
        "00_Inbox": "log",
        "10_Daily": "daily",
        "20_Projects": "project",
        "30_Agents": "agent",
        "40_Logbook": "logbook",
        "50_Insights": "insight",
        "60_Tasks": "task",
        "90_Assets": "asset",
    }
    return mapping.get(head, "note")


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [p.strip() for p in re.split(r"[,\s]+", value) if p.strip()]
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


def _redact_deep(value: Any) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: _redact_deep(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_deep(v) for v in value]
    return value


def _ts(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        for parser in (
            lambda s: _dt.datetime.fromisoformat(s),
            lambda s: _dt.datetime.strptime(s, "%Y-%m-%d %H:%M"),
            lambda s: _dt.datetime.strptime(s, "%Y-%m-%d"),
        ):
            try:
                parsed = parser(text)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=_dt.timezone(_dt.timedelta(seconds=WIB)))
                return parsed.timestamp()
            except (ValueError, TypeError):
                continue
    return None


def _excerpt(body: str, needle: str, width: int = 190) -> str:
    flat = " ".join(body.split())
    idx = flat.lower().find(needle)
    if idx < 0:
        return flat[:width]
    start = max(0, idx - width // 3)
    return ("…" if start else "") + flat[start : start + width].strip() + (
        "…" if start + width < len(flat) else ""
    )


_vault: Vault | None = None


def get_vault() -> Vault:
    global _vault
    if _vault is None:
        _vault = Vault()
    return _vault
