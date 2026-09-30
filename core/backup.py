# -*- coding: utf-8 -*-
"""Cadangkan / pulihkan data runtime LifeOS (`~/.lifeos`).

Isi cadangan: konfigurasi, tema, skin, skala, model, index SQLite (disalin
konsisten lewat API backup sqlite, bukan `copy` biasa), log, dan state.

Berkas `secrets.json` (API key & token bot) **tidak ikut** kecuali diminta
eksplisit lewat ``with_secrets=True``, supaya zip cadangan aman dipindahkan
atau disinkronkan tanpa membocorkan rahasia.

Pemakaian::

    from core.backup import backup, restore
    zip_path = backup()                 # -> Path
    restore(zip_path, yes=True)
"""
from __future__ import annotations

import datetime as _dt
import sqlite3
import zipfile
from pathlib import Path

from core.config import config

__all__ = ["backup", "restore", "default_out_dir"]

# database WAL / shared-memory tak boleh ikut: isinya potongan transaksi yang
# bisa menabrak isi utama saat dipulihkan.
_SKIP_SUFFIX = ("-wal", "-shm", "-journal")
_SKIP_NAMES = {"secrets.json"}

# log adalah data berjalan — dipulihkan dari zip berarti menimpa berkas yang
# sedang dipegang proses daemon. Ikut diarsipkan (bisa dibuka manual), tapi tak
# pernah ditulis balik.
_RESTORE_SKIP = ("logs/",)


def default_out_dir() -> Path:
    """Folder tujuan default: sibling `~/.lifeos`, di luar vault Obsidian."""
    return config.home.parent / ".lifeos-backups"


def _iter_files() -> list[Path]:
    home = config.home
    if not home.is_dir():
        return []
    return sorted(p for p in home.rglob("*") if p.is_file())


def _skip(path: Path, with_secrets: bool) -> bool:
    name = path.name
    if name in _SKIP_NAMES and not with_secrets:
        return True
    return name.endswith(_SKIP_SUFFIX)


def _db_copy(target: Path) -> Path:
    """Salin DB yang sedang dipakai daemon tanpa risuko file sobek."""
    src = config.db_path
    if not src.exists():                       # pragma: no cover - jarang
        raise FileNotFoundError(src)
    if src.stat().st_size == 0:                # DB kosong: baca biasa saja
        return src
    tmp = target.with_suffix(".snapshot")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    try:
        out = sqlite3.connect(str(tmp))
        try:
            conn.backup(out)                   # snapshot konsisten
        finally:
            out.close()
    finally:
        conn.close()
    return tmp


def backup(out_dir: Path | str | None = None,
           with_secrets: bool = False) -> Path:
    """Buat arsip zip berisi `~/.lifeos`. Kembalikan path zip-nya."""
    home = config.home
    if not home.is_dir():
        raise FileNotFoundError(f"data LifeOS tak ada: {home}")

    dest = Path(out_dir) if out_dir else default_out_dir()
    dest.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    zip_path = dest / f"lifeos-backup-{stamp}.zip"

    db_rel = config.db_path.relative_to(home).as_posix()
    snap: Path | None = None

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in _iter_files():
            if _skip(path, with_secrets):
                continue
            rel = path.relative_to(home).as_posix()
            if rel == db_rel:
                continue                       # DB ditangani terpisah
            try:
                zf.write(path, rel)
            except OSError:
                continue                       # file hilang di tengah jalan

        if config.db_path.exists():
            try:
                snap = _db_copy(dest / f".snap-{stamp}.db")
                zf.write(snap, db_rel)
            except (OSError, sqlite3.Error):
                if snap and snap.exists():     # pragma: no cover - defensif
                    snap.unlink(missing_ok=True)
                snap = None
                # jatuh: tulin apa adanya, asal ada isinya
                if config.db_path.exists() and config.db_path.stat().st_size:
                    zf.write(config.db_path, db_rel)

    if snap and snap.exists():
        snap.unlink(missing_ok=True)
    return zip_path


def _daemon_alive() -> bool:
    """True bila dashboard menjawab — berarti daemon sedang memegang DB."""
    import urllib.error
    import urllib.request

    port = int(config.get("server.port") or 8130)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1.2):
            return True
    except urllib.error.HTTPError:
        return True                     # ada yang jawab = hidup
    except Exception:
        return False


def restore(zip_path: Path | str, yes: bool = False, force: bool = False
            ) -> tuple[list[str], Path, list[str]]:
    """Pulihkan isi zip ke `~/.lifeos`.

    Kembalikan ``(daftar_berkas, cadangan_safety, yang_dilewati)``.

    Pengaman, dari yang paling penting:

    * daemon harus sudah mati — kalau hidup, `state/lifeos.db` yang sedang
      ditulis akan ketimpa dan WAL lamanya merusak isinya;
    * WAL/SHM lama ikut dibuang begitu DB baru tertulis (DB hasil snapshot
      sudah utuh tanpa WAL);
    * `logs/` tak pernah ditulis balik (berkas itu dipegang proses berjalan);
    * state sekarang dicadangkan dulu supaya pemulihan bisa dibatalkan;
    * berkas yang tak ada di zip dibiarkan utuh, termasuk `secrets.json`
      kalau zip memang tanpa rahasia.
    """
    src = Path(zip_path)
    if not src.is_file():
        raise FileNotFoundError(f"zip tak ditemukan: {src}")

    home = config.home
    with zipfile.ZipFile(src) as zf:
        names = zf.namelist()
        # tolak zip-slip: setiap entry wajib jatuh di dalam home
        bad = [n for n in names
               if not (home / n).resolve().is_relative_to(home.resolve())]
        if bad:
            raise ValueError(f"entry tak aman di zip: {bad[0]}")

        if _daemon_alive() and not force:
            port = int(config.get("server.port") or 8130)
            raise RuntimeError(
                f"daemon masih jalan di port {port} — pulihkan saat daemon "
                f"mati, atau pakai --force bila yakin tidak menulis data")

        if not yes and not _confirm(src.name):
            raise RuntimeError("dibatalkan")

        # cadangkan dulu kondisi sekarang (setelah konfirmasi)
        safety = backup(with_secrets=True)

        db_rel = config.db_path.relative_to(home).as_posix()
        written: list[str] = []
        skipped: list[str] = []
        for name in names:
            if name.endswith("/"):
                continue
            if any(name.startswith(p) for p in _RESTORE_SKIP):
                skipped.append(name)
                continue
            target = home / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(name) as rf, open(target, "wb") as wf:
                wf.write(rf.read())
            written.append(name)
            if name == db_rel:
                # WAL/SHM bekas DB lama wajib hilang: isinya transaksi dari
                # file lama akan ditempel ke DB baru saat dibuka.
                for tail in _SKIP_SUFFIX:
                    (home / (db_rel + tail)).unlink(missing_ok=True)
    return written, safety, skipped


def _confirm(label: str) -> bool:
    import sys

    if not sys.stdin.isatty():
        return False
    try:
        jawab = input(f"  Timpa data di {config.home} dari {label}? "
                      f"(state sekarang ikut dicadangkan) [y/N] ")
    except (EOFError, KeyboardInterrupt):      # pragma: no cover
        return False
    return jawab.strip().lower() in {"y", "yes"}
