# -*- coding: utf-8 -*-
"""Data tema asisten desktop (preset Iron Cat & Bunny).

`~/.lifeos/theme.json` diisi user lewat halaman Settings. `THEME` adalah dict
TUNGGAL yang dimutasi di tempat (tidak pernah di-rebind), supaya objek yang
diimpor assistant.py, modul mixin, dan suite verifikasi selalu melihat isi
terbaru.
"""
from pathlib import Path

from uikit import ASSETS

# ---- tema kustom (diubah user dari halaman Settings) ------------------- #
THEME_FILE = Path.home() / ".lifeos" / "theme.json"
DEFAULT_THEME = {
    "preset": "ironcat",
    "accent": "#E8562A",         # judul LifeOS + tulisan aksen (oren)
    "side": "#FDF2E7",           # sidebar
    "chat": "#141421",           # panel chat
    "side_img": "",              # wallpaper sidebar ("" = tanpa gambar)
    "avatar": "",                # foto profil ("" = cat.png)
    "idle": "",                  # gif overlay ("" = iron_cat_idle.gif)
    "greet": "Halo!\nAku Iron Cat, siap bantu\nkamu hari ini! ✨",
    # bubble sapaan sidebar (digambar kode, bukan bagian wallpaper)
    "greet_bg": "#FFFFFF",       # latar bubble sapaan
    "greet_bd": "#F0DFCF",       # tepi bubble sapaan
    "greet_fg": "#5A3B2E",       # teks bubble sapaan
    # kartu "☀️ Motivasi Hari Ini" di dasar sidebar
    "mot": "“Sedikit demi sedikit,\nsetiap hari, tetap maju.”",
    "mot_bg": "#FFF9F2",         # latar kartu motivasi
    "mot_bd": "#F0DFCF",         # tepi kartu motivasi
    "mot_fg": "#7A5B45",         # teks motivasi
}
THEME: dict = dict(DEFAULT_THEME)   # diisi load_theme() saat start
# preset Bunny: SIDEBAR WARNA POLOS (seperti Iron Cat) — bukan wallpaper
# desain; teks sapaan & kartu motivasi digambar kode dengan warna pink bunny.
BUNNY = {
    "preset": "bunny",
    "accent": "#E8478F",
    "side": "#FDEAF2",
    "chat": "#131319",
    "side_img": "",
    "avatar": str(ASSETS / "bunny.png"),
    "idle": str(ASSETS / "bunny_idle.gif"),
    "greet": "Halo!\nAku Bunny, siap bantu\nkamu hari ini! ✨",
    "greet_bg": "#FFFFFF",
    "greet_bd": "#F9CFE0",
    "greet_fg": "#8A2A57",
    "mot": "“Sedikit demi sedikit,\nsetiap hari, tetap maju.”",
    "mot_bg": "#FFF0F7",
    "mot_bd": "#F9CFE0",
    "mot_fg": "#8E3F66",
}
# wallpaper "desain" = gambar sidebar buatan (tinggi >= 2.3x lebar) yang
# sudah membawa judul/sapaan/foto di dalamnya -> widget asli disembunyikan
WALL_DESIGN_RATIO = 2.3
