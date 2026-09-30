# -*- coding: utf-8 -*-
"""Fondasi bersama asisten desktop: path, skala, geometri, warna statis,

state skin/ukuran di ~/.lifeos, dan helper warna. Semua isinya konstan atau
fungsi murni — tak ada yang di-rebind apply_theme(), jadi aman diimpor oleh
assistant.py maupun modul mixin.
"""
import ctypes
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"
GIF_PATH = ASSETS / "iron_cat_idle.gif"
CAT_PATH = ASSETS / "cat.png"
SKIN_FILE = Path.home() / ".lifeos" / "skin.txt"
KSCALE_FILE = Path.home() / ".lifeos" / "kscale.txt"
SKINS = ("kucing", "komik", "aplikasi")

def _scale() -> float:
    try:
        return ctypes.windll.user32.GetDpiForSystem() / 96.0
    except Exception:
        return 1.0


def load_skin() -> str:
    try:
        s = SKIN_FILE.read_text(encoding="utf-8").strip().lower()
        return s if s in SKINS else "kucing"
    except Exception:
        return "kucing"


def save_skin(name: str) -> None:
    try:
        SKIN_FILE.parent.mkdir(parents=True, exist_ok=True)
        SKIN_FILE.write_text(name, encoding="utf-8")
    except Exception:
        pass


def load_kscale() -> float:
    try:
        v = float(KSCALE_FILE.read_text(encoding="utf-8").strip())
        return min(2.2, max(K_MIN_SCALE, v))
    except Exception:
        return 1.0


def save_kscale(v: float) -> None:
    try:
        KSCALE_FILE.parent.mkdir(parents=True, exist_ok=True)
        KSCALE_FILE.write_text(f"{v:.3f}", encoding="utf-8")
    except Exception:
        pass

SCALE = _scale()
BASE_W, BASE_H = 180, 160               # komik kecil: 1/6 dari 360x480
SMALL_W, SMALL_H = int(BASE_W * SCALE), int(BASE_H * SCALE)
BIG_W, BIG_H = int(460 * SCALE), int(560 * SCALE)

# skin kucing (dimensi dasar 100%, dikali SCALE x kscale)
K_W0, K_H0 = 360, 520
K_CAT0 = 260
K_PILL_H0, K_PAD0 = 40, 12
K_MIN_SCALE = 0.33               # preset terkecil (33%) juga untuk grip

# skin aplikasi (mockup gambar 2), dimensi dasar 100% logical
A_W0, A_H0 = 1040, 740
A_SIDE0 = 300                            # lebar sidebar

BG = "#1e1e2e"
KEY = "#010203"                          # warna kunci jendela transparan
USER_BG = "#7c3aed"
BOT_BG = "#ffffff"
BOT_FG = "#141420"
USER_FG = "#ffffff"
OUTLINE = "#141420"
# palet pixel (referensi: kucing besi)
CREAM = "#FFF6EC"
CREAM_ME = "#FFE3C7"
PIX_OUT = "#A32A17"
PIX_TEXT = "#4A1408"
PIX_RED = "#E8352A"
PIX_GOLD = "#F5C542"
PLACEHOLDER = "mikir… ⏳"
INPUT_PH = "Tulis pesan di sini..."

AP_TXT = "#E9E9F0"
AP_TIME = "#8E8EA5"
AP_DIM = "#6E6E85"                       # placeholder input

# menu sidebar: kunci -> (ikon, label) + subjudul header per halaman
AP_NAV_META = {
    "chat": ("💬", "Chat"),
    "today": ("📅", "Today"),
    "memories": ("📖", "Memories"),
    "tasks": ("✅", "Tasks"),
    "settings": ("⚙️", "Settings"),
}
AP_PAGE_SUB = {
    "chat": "Tanya apa saja, rencanakan, cari informasi, atau sekadar ngobrol!",
    "today": "Catatan harian & jadwalmu hari ini.",
    "memories": "Insight dan memori yang tersimpan di Obsidian.",
    "tasks": "Tugas dan pengingat dari LifeOS.",
    "settings": "Pengaturan asisten, skin, dan ukuran overlay.",
}

def _h2r(c: str) -> tuple:
    c = str(c).lstrip("#")
    if len(c) != 6:
        return (0, 0, 0)
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _r2h(r) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(v))) for v in r)


def _mix(a: str, b: str, t: float) -> str:
    """Campur dua warna (t=0 -> a, t=1 -> b)."""
    ra, rb = _h2r(a), _h2r(b)
    return _r2h(tuple(ra[i] + (rb[i] - ra[i]) * t for i in range(3)))


def _dark(c: str, t: float) -> str:
    """Gelapkan warna (t=0.12 -> 12% lebih gelap)."""
    return _r2h(tuple(v * (1 - t) for v in _h2r(c)))


def _lum(c: str) -> float:
    r, g, b = _h2r(c)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255
