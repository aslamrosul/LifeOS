# -*- coding: utf-8 -*-
"""Jaring pengaman state ~/.lifeos untuk suite yang dijalankan langsung.

`run_all.py` menyimpan lalu memulihkan berkas state (theme.json, skin.txt,
kscale.txt, model.txt). Tapi kalau suite dipanggil sendiri:

    python tests/verify_cs_scale.py

state pengguna ikut tertimpa dan tidak pernah kembali — preset ukuran 66%
bisa hilang diam-diam menjadi 33%. Kejadian nyata 2026-09-30.

Cukup dua baris di suite mana pun (sesudah sys.path disiapkan):

    import _state
    _state.guard()

Snapshot diambil saat dipanggil, pemulihan dijalankan atexit saat proses
keluar — baik sukses maupun gagal.
"""
import atexit
import os

STATE_DIR = os.path.expanduser("~/.lifeos")
FILES = ("theme.json", "skin.txt", "kscale.txt", "model.txt")
_snap = {}
_armed = False


def _snapshot() -> None:
    for name in FILES:
        path = os.path.join(STATE_DIR, name)
        try:
            with open(path, "rb") as fh:
                _snap[name] = fh.read()
        except OSError:
            _snap[name] = None


def _restore() -> None:
    for name, data in _snap.items():
        path = os.path.join(STATE_DIR, name)
        try:
            if data is None:            # dulu tidak ada -> jangan tinggalkan
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, "wb") as fh:
                    fh.write(data)
        except OSError:
            pass                         # state bukan urusan kematian suite


def guard() -> None:
    """Snapshot state sekarang; pulihkan persis seperti semula saat keluar."""
    global _armed
    if _armed:
        return
    _armed = True
    _snapshot()
    atexit.register(_restore)


class NoDisplay(Exception):
    """Dilempar saat jendela Tk tak bisa dibuat (runner headless)."""


_probe_done = False
_probe_ok = False


def display_ok() -> bool:
    """Tk bisa membuat jendela di mesin ini?

    Linux CI tanpa X/Wayland tidak bisa membuat jendela sama sekali. Uji
    yang butuh asisten hidup dilewati dengan SKIP — bukan dihitung gagal,
    karena itu keterbatasan runner, bukan kerusakan kode.
    """
    global _probe_done, _probe_ok
    if _probe_done:
        return _probe_ok
    _probe_done = True
    try:
        import tkinter as tk

        probe = tk.Tk()
        probe.withdraw()
        probe.destroy()
        _probe_ok = True
    except Exception as exc:                    # noqa: BLE001
        _probe_ok = False
        print(f"INFO: display Tk tak tersedia "
              f"({exc.__class__.__name__}: {exc})")
    return _probe_ok
