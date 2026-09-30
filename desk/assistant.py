"""Asisten desktop LifeOS: 3 skin dalam 1 jendela (tkinter, ringan).

Skin "kucing"   : overlay transparan tanpa bingkai — GIF kucing besi animasi,
                 bubble chat kiri-atas, tombol melayang kanan-atas, pill input
                 melayang. Ukuran CUSTOM: seret sudut kanan-bawah (grip),
                 disimpan di ~/.lifeos/kscale.txt (klik-ganda = reset 100%),
                 ATAU pilih preset 100% / 66% / 33% lewat tombol 📐.
Skin "aplikasi" : jendela aplikasi penuh ala mockup — sidebar krem (LifeOS,
                 sapaan, kucing, menu navigasi yang BISA diklik: Chat, Today,
                 Memories, Tasks, Settings + motivasi) + panel chat gelap
                 (avatar bulat cat.png, bubble bertimestamp, quick actions,
                 input pill dengan 📎 lampir file & 🙂 emoji). Header punya
                 menu ⋯ (bersihkan chat, pengaturan, dsb). Dibuka via ⛶.
Skin "komik"    : jendela chat bubble komik (versi lama) — tetap ada, via 🎨.

Tema kustom      : warna aksen/background, wallpaper sidebar, foto profil &
                 idle GIF bisa diganti user dari Settings — disimpan di
                 ~/.lifeos/theme.json (preset: Iron Cat / Bunny).

Pindah skin: 🎨 (kucing <-> komik), ⛶ (kucing -> aplikasi), 🐱 (aplikasi ->
kucing), atau `--skin kucing|komik|aplikasi`. Pilihan di ~/.lifeos/skin.txt.

Tutup/minimize: dari jendela expand, − maupun ✕ KEMBALI ke overlay kucing
(jendela tak pernah lenyap). Dari kucing, − maupun ✕ hanya menyembunyikan —
proses tetap hidup. Panggil lagi: hotkey global Ctrl+Alt+K atau klik ikon
tray (menu: Buka / Overlay kucing / Keluar). Keluar TOTAL hanya dari tray.

Jalan: python desk/assistant.py   (atau start-assistant.vbs tanpa console)
"""
import ctypes
import json
import os
import queue
import sys
import threading
import time
import webbrowser
from ctypes import wintypes
from pathlib import Path

# HARUS sebelum Tk dibuat: render tajam pada layar 125% + koordinat piksel fisik
try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass

import tkinter as tk  # noqa: E402
from tkinter import font as tkfont  # noqa: E402

sys.path.insert(0, "D:/01_Development/LifeOS")
from notify import brain  # noqa: E402

ASSETS = Path(__file__).resolve().parent / "assets"
GIF_PATH = ASSETS / "iron_cat_idle.gif"
CAT_PATH = ASSETS / "cat.png"
SKIN_FILE = Path.home() / ".lifeos" / "skin.txt"
KSCALE_FILE = Path.home() / ".lifeos" / "kscale.txt"
CRASH_LOG = Path.home() / ".lifeos" / "logs" / "assistant.log"
SKINS = ("kucing", "komik", "aplikasi")


def log_crash(text: str = "") -> None:
    """Tulis traceback ke ~/.lifeos/logs/assistant.log (rotasi 512 KB).

    Asisten hampir selalu dibuka tanpa console (start-assistant.vbs), jadi
    traceback yang cuma dicetak ke stderr lenyap tak terlihat — berkas ini
    satu-satunya jejak kalau jendela mendadak hilang.
    """
    if not text:
        import traceback as _tb
        text = _tb.format_exc()
    try:
        CRASH_LOG.parent.mkdir(parents=True, exist_ok=True)
        if CRASH_LOG.exists() and CRASH_LOG.stat().st_size > 512 * 1024:
            CRASH_LOG.replace(CRASH_LOG.with_suffix(".log.old"))
        with open(CRASH_LOG, "a", encoding="utf-8") as fh:
            fh.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n"
                     f"{text.rstrip()}\n")
    except OSError:
        pass                                # log gagal tak boleh bikin crash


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


def _file_snippet(path: Path, limit: int = 4000) -> str:
    """Isi file teks untuk konteks brain (kosong kalau biner/gagal)."""
    try:
        data = path.read_bytes()[:60000]
    except OSError:
        return ""
    text = data.decode("utf-8", errors="replace")
    if text.count("\x00") > 8:
        return ""
    return text[:limit]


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
# palet aplikasi (mockup gambar 2)
AP_SIDE = "#FDF2E7"                      # sidebar krem
AP_SIDE_ACT = "#FBDCC8"                  # menu aktif
AP_ORANGE = "#E8562A"                    # judul LifeOS
AP_NAV = "#5B4A3F"
AP_NAV_ACT = "#D9481F"
AP_CHAT = "#141421"                      # panel chat gelap
AP_SEP = "#232331"
AP_BOT = "#242433"                       # bubble jawaban
AP_ME = "#4A2226"                        # bubble user (merah marun)
AP_TXT = "#E9E9F0"
AP_TIME = "#8E8EA5"
AP_DIM = "#6E6E85"                       # placeholder input
AP_PILL = "#1B1B29"
AP_EDGE = "#2A2A3D"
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
ACCENT = DEFAULT_THEME["accent"]    # aksen aktif (dipakai widget aplikasi)
GREET = DEFAULT_THEME["greet"]      # teks sapaan sidebar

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


def apply_theme() -> None:
    """Terapkan tema ke palet modul (dipanggil tiap load/ganti tema)."""
    global AP_SIDE, AP_SIDE_ACT, AP_ORANGE, AP_NAV, AP_NAV_ACT, AP_CHAT, \
        AP_SEP, AP_BOT, AP_ME, AP_PILL, AP_EDGE, ACCENT, GREET
    a = THEME.get("accent") or DEFAULT_THEME["accent"]
    side = THEME.get("side") or DEFAULT_THEME["side"]
    chat = THEME.get("chat") or DEFAULT_THEME["chat"]
    ACCENT = a
    GREET = THEME.get("greet") or DEFAULT_THEME["greet"]
    AP_ORANGE = a
    AP_NAV_ACT = _dark(a, 0.12)
    AP_SIDE = side
    AP_SIDE_ACT = _mix(side, a, 0.14)
    AP_NAV = "#D8CFC6" if _lum(side) < 0.45 else "#5B4A3F"
    AP_CHAT = chat
    AP_SEP = _mix(chat, "#FFFFFF", 0.07)
    AP_BOT = _mix(chat, "#FFFFFF", 0.065)
    AP_PILL = _mix(chat, "#FFFFFF", 0.035)
    AP_EDGE = _mix(chat, "#FFFFFF", 0.09)
    AP_ME = _mix(chat, a, 0.25)


def load_theme() -> dict:
    """Baca tema user; tulis default kalau belum ada/korup."""
    global THEME
    ok = False
    try:
        data = json.loads(THEME_FILE.read_text(encoding="utf-8"))
        t = dict(DEFAULT_THEME)
        for k in DEFAULT_THEME:
            if isinstance(data.get(k), str):
                t[k] = data[k]
        THEME = t
        ok = True
    except Exception:
        THEME = dict(DEFAULT_THEME)
    if not ok:
        save_theme()
    apply_theme()
    return THEME


def save_theme() -> None:
    try:
        THEME_FILE.parent.mkdir(parents=True, exist_ok=True)
        THEME_FILE.write_text(json.dumps(THEME, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    except Exception:
        pass


class _KItem:
    """Pengganti widget untuk skin kucing (punya .destroy())."""

    def __init__(self, fn) -> None:
        self._fn = fn

    def destroy(self) -> None:
        fn, self._fn = self._fn, (lambda: None)
        fn()


class Assistant(tk.Tk):
    EMOJIS = ("😀", "😂", "😍", "😎", "🤔", "👍", "🙏",
              "🔥", "❤️", "✨", "✅", "🐱")
    # preset warna aksen (tulisan oranye) di Settings
    ACCENT_SWATCHES = (
        ("#E8562A", "🟧 Oren"), ("#E8478F", "🌸 Pink"),
        ("#7C3AED", "🟪 Ungu"), ("#2F80ED", "🔵 Biru"),
        ("#16A34A", "🟢 Hijau"), ("#F5C542", "🟡 Emas"),
    )

    def report_callback_exception(self, exc_type, exc, tb) -> None:
        """Error di dalam callback Tk (gambar, klik, timer) ikut tercatat.

        Tanpa override ini, jendela bisa tiba-tiba mati tanpa jejak sama
        sekali ketika asisten jalan tersembunyi di belakang layar.
        """
        import traceback as _tb

        log_crash("".join(_tb.format_exception(exc_type, exc, tb)))
        super().report_callback_exception(exc_type, exc, tb)

    def __init__(self) -> None:
        super().__init__()
        self.title("LifeOS")
        load_theme()             # tema kustom user -> palet modul
        self.skin = self._cli_skin() or load_skin()
        self._big = False
        self._q: queue.Queue[str] = queue.Queue()
        self._msgs: list[tuple[str, bool]] = []
        self._placeholder: object | None = None
        self._k_pending = False
        self._k_scale = load_kscale()
        self._k_s = SCALE * self._k_scale
        self._gif_frames: list = []
        self._gif_durs: list[int] = []
        self._gif_target: int | None = None
        self._gif_path: Path | None = None   # sumber gif (ikut tema)
        self._gif_idx = 0
        self._gif_job = None
        self._gif_label: tk.Label | None = None
        self._ph_fg = PIX_TEXT
        self._ph_grey = "#B9A396"

        arg = sys.argv[1] if len(sys.argv) > 1 and "x" in sys.argv[1] else ""
        aw, ah = SMALL_W, SMALL_H
        if arg:
            try:
                aw, ah = (int(v) for v in arg.split("x")[:2])
            except ValueError:
                aw, ah = SMALL_W, SMALL_H
        sw = ctypes.windll.user32.GetSystemMetrics(0)   # piksel fisik, stabil
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        self._small_w = aw
        self._small_geo = f"{aw}x{ah}+{max(0, sw - aw - int(40 * SCALE))}" \
                          f"+{max(0, sh - ah - int(130 * SCALE))}"
        self._big_geo = f"{BIG_W}x{BIG_H}+{max(0, sw - BIG_W - int(40 * SCALE))}" \
                        f"+{max(0, sh - BIG_H - int(130 * SCALE))}"
        kw, kh = int(K_W0 * SCALE * self._k_scale), \
            int(K_H0 * SCALE * self._k_scale)
        self._k_geo = f"{kw}x{kh}+{max(0, sw - kw - int(30 * SCALE))}" \
                      f"+{max(0, sh - kh - int(90 * SCALE))}"
        self._cur_geo = self._small_geo
        self._cur_w = aw

        self.font = tkfont.Font(family="Comic Sans MS", size=9)
        self.font_big = tkfont.Font(family="Comic Sans MS", size=11)
        self.font_k = tkfont.Font(family="Comic Sans MS", size=10,
                                  weight="bold")
        self.font_app = tkfont.Font(family="Comic Sans MS", size=11)
        self._ap_imgs: dict[int, object] = {}   # avatar bulat per ukuran
        # state halaman sidebar & alat bantu (aplikasi/kucing)
        self._ap_page = "chat"
        self._ap_pages: dict[str, tk.Frame] = {}
        self._ap_nav: dict[str, tk.Canvas] = {}
        self._ap_attach: str | None = None       # jalur file lampiran (📎)
        self._ap_att_lbl: object | None = None
        self._ap_more: object | None = None      # menu ⋯ header
        self._k_menu: object | None = None       # menu ukuran 📐
        self._emoji_m: object | None = None      # pemilih emoji 🙂
        # wallpaper sidebar (tema): label dasar + irisan per widget anak
        self._ap_wall_lbl: object | None = None
        self._ap_wall_parts: list = []           # canvas anak beralas wallpaper
        self._ap_wall_refs: list = []            # jaga PhotoImage tetap hidup
        self._ap_wall_pil = None                 # cache PIL ukuran penuh
        self._ap_wall_key: tuple | None = None
        self._ap_wall_job = None
        self._ap_design = False                  # wallpaper = desain sidebar?
        self._ap_nav_rows: list = []             # area klik menu sidebar
        self._ap_theme_lbl: object | None = None  # label info tema (Settings)
        self._tm_win: object | None = None        # dialog colorchooser
        # layar pilih karakter (gaya game) — digambar penuh oleh kode canvas
        self._cs_win: object | None = None        # Toplevel layar select
        self._cs_cv: object | None = None         # canvas layar select
        self._cs_img = None                       # PhotoImage karakter aktif
        self._cs_photos: dict = {}                # cache foto cat/bunny
        self._cs_sel = "ironcat"                  # karakter terpilih
        self._cs_w = 0
        self._cs_h = 0
        self._cs_job: object | None = None        # timer denyut glow
        self._cs_pulse = True
        self._cs_drag: tuple | None = None        # state drag jendela

        self.attributes("-topmost", True)
        self._last_rw = 0
        self._resize_job = None
        self._dead = False
        self._jobs: set = set()          # timer after yang harus dibatalkan
        self.bind("<Configure>", self._on_configure)
        # (−) minimize jendela expand -> kembali ke overlay kucing
        self.bind("<Unmap>", self._on_unmap)
        self.bind_all("<MouseWheel>", self._on_wheel)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # aksi dari luar thread (ikon tray, hotkey global) -> antre ke main
        self._act_q: queue.Queue = queue.Queue()
        self._hk_armed = True           # hotkey edge-triggered (fallback)
        self._hk_tid: int | None = None  # thread RegisterHotKey (untuk WM_QUIT)
        self._hk_hwnd: int | None = None
        self._hk_wc = None               # jaga referensi WNDPROC ctypes
        self._min_guard = False         # cegah Unmap ganda saat rebuild
        self._tray = None               # pystray.Icon (kalau terpasang)

        self._build()
        self._later(100, self._pump)
        self._later(500, self._ensure_onscreen)

    # -- penjadwal & penutupan bersih --------------------------------- #
    def _later(self, ms: int, fn) -> None:
        """after() yang tercatat, supaya bisa dibatalkan saat jendela ditutup
        (kalau tidak, callback menyala setelah interpreter mati -> error)."""
        if self._dead:
            return
        job_id = None

        def runner() -> None:
            self._jobs.discard(job_id)
            if not self._dead:
                fn()

        job_id = self.after(ms, runner)
        self._jobs.add(job_id)

    def destroy(self) -> None:
        self._dead = True
        # matikan thread hotkey (kalau pakai RegisterHotKey) + ikon tray
        tid = getattr(self, "_hk_tid", None)
        if tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)
            except Exception:
                pass
            self._hk_tid = None
        self._stop_tray()
        self._cancel_anim()
        for job in list(self._jobs):
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._jobs.clear()
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except Exception:
                pass
            self._resize_job = None
        super().destroy()

    # -- skin --------------------------------------------------------- #
    @staticmethod
    def _cli_skin() -> str | None:
        for a in sys.argv[1:]:
            if a in SKINS:
                return a
        return None

    def set_skin(self, name: str) -> None:
        if name == self.skin:
            return
        save_skin(name)
        self.skin = name
        self._teardown()
        self.deiconify()
        self._build()
        self.lift()
        self._later(500, self._ensure_onscreen)

    def _teardown(self) -> None:
        """Bersihkan anak jendela & state skin sebelum build ulang."""
        self._cancel_anim()
        for job_attr in ("_resize_job", "_ap_wall_job"):
            job = getattr(self, job_attr, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, job_attr, None)
        for w in list(self.winfo_children()):
            w.destroy()
        self._placeholder = None
        self._k_pending = False
        # widget halaman/menu ikut hancur bersama anak jendela
        self._ap_attach = None
        self._ap_att_lbl = None
        self._ap_more = None
        self._k_menu = None
        self._emoji_m = None
        self._tm_win = None
        self._ap_pages = {}
        self._ap_nav = {}
        self._ap_nav_rows = []
        self._ap_page = "chat"
        self._ap_wall_lbl = None
        self._ap_wall_parts = []
        self._ap_wall_refs = []
        # layar pilih karakter ikut hancur sebagai anak jendela
        self._cs_win = None
        self._cs_cv = None
        self._cs_job = None
        self._cs_drag = None
        self._cs_img = None
        self._cs_photos = {}

    def _rebuild(self) -> None:
        """Bangun ulang skin aktif (perubahan tema) — skin.txt tetap sama."""
        page = self._ap_page if self.skin == "aplikasi" else None
        self._teardown()
        self._build()
        self.lift()
        if page and page != "chat":
            self._ap_goto(page)

    def _build(self) -> None:
        if self.skin == "kucing":
            self._build_kucing()
        elif self.skin == "aplikasi":
            self._build_aplikasi()
        else:
            self._build_komik()

    def _on_wheel(self, event: tk.Event) -> None:
        if (self.skin in ("komik", "aplikasi") and hasattr(self, "canvas")
                and self.canvas.winfo_exists()):
            self.canvas.yview_scroll(-1 * (event.delta // 120), "units")

    # ---------------- skin: komik (jendela biasa) --------------------- #
    def _build_komik(self) -> None:
        self.overrideredirect(False)
        try:
            self.attributes("-transparentcolor", "")
        except Exception:
            pass
        self.configure(bg=BG)
        self.resizable(True, True)
        self.geometry(self._big_geo if self._big else self._small_geo)
        self._cur_geo = self._big_geo if self._big else self._small_geo
        self._cur_w = BIG_W if self._big else self._small_w
        self.attributes("-topmost", True)   # komik tetap di atas (rebuild
        #                                  # overrideredirect menghapus bit)

        # bar atas
        top = tk.Frame(self, bg=BG)
        top.pack(fill=tk.X, padx=6, pady=(4, 0))
        tk.Label(top, text="LifeOS", bg=BG, fg="#cfcfe8",
                 font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        for sym, cmd in (("🎨", lambda: self.set_skin("kucing")),
                         ("🎭", self._cs_open),
                         ("⛶", self.toggle), ("📱", self.open_tele),
                         ("✕", self.withdraw_btn)):
            tk.Button(top, text=sym, command=cmd, bg=BG, fg="#a0a0c0",
                      relief=tk.FLAT, font=("Segoe UI", 8), bd=0,
                      padx=2, cursor="hand2").pack(side=tk.RIGHT)

        # bar input (sebelum canvas expand supaya tidak gepeng)
        bar = tk.Frame(self, bg=BG)
        bar.pack(side=tk.BOTTOM, fill=tk.X, padx=6, pady=(0, 6))
        self.entry = tk.Entry(bar, bg="#313244", fg="white",
                              font=("Comic Sans MS", 9), relief=tk.FLAT,
                              insertbackground="white")
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5)
        self.entry.bind("<Return>", lambda _e: self.ask())
        tk.Button(bar, text="➤", command=self.ask, bg="#7c3aed", fg="white",
                  relief=tk.FLAT, font=("Segoe UI", 9, "bold"), bd=0,
                  padx=7, cursor="hand2").pack(side=tk.RIGHT, padx=(5, 0))
        self.entry.focus_set()

        # riwayat bubble
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.scroll = tk.Scrollbar(self, orient=tk.VERTICAL,
                                   command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.scroll.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 3), pady=6)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True,
                         padx=(6, 0), pady=6)
        self.feed = tk.Frame(self.canvas, bg=BG)
        self._win = self.canvas.create_window((0, 0), window=self.feed,
                                              anchor="nw")
        self.feed.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(
            self._win, width=e.width))
        self._redraw()

    # ---------------- skin: kucing (overlay transparan) --------------- #
    def _build_kucing(self) -> None:
        S = self._k_s = SCALE * self._k_scale
        self.font_k.configure(size=max(7, int(10 * self._k_scale)))
        w, h = int(K_W0 * S), int(K_H0 * S)
        self._k_w, self._k_h = w, h
        self.overrideredirect(True)
        self.attributes("-transparentcolor", KEY)
        self.configure(bg=KEY)
        self.resizable(False, False)
        # geo default dihitung ulang tiap build (ikut kscale)
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        self._k_geo = f"{w}x{h}+{max(0, sw - w - int(30 * SCALE))}" \
                      f"+{max(0, sh - h - int(90 * SCALE))}"
        self.geometry(self._k_geo)
        self._cur_geo = self._k_geo
        self._cur_w = w
        # WAJIB setelah overrideredirect+geometry: rebuild jendela menghapus
        # gaya WS_EX_TOPMOST -> overlay bisa ketutup aplikasi lain.
        self.attributes("-topmost", True)
        self._ph_fg, self._ph_grey = PIX_TEXT, "#B9A396"

        cat = int(K_CAT0 * S)
        pill_h = int(K_PILL_H0 * S)
        pill_w = w - int(40 * S)
        pill_x = (w - pill_w) // 2
        pill_y = h - pill_h - int(12 * S)
        cat_y = pill_y - cat - int(6 * S)
        # Panggung bubble hanya menutupi zona DI ATAS kucing. Kalau canvas
        # menutupi kucing, latar KEY-nya menimpa piksel kucing -> ikut
        # jadi transparan (kucing hilang, bug: color-key berlaku di pixel
        # komposit akhir jendela).
        self._k_bubble_budget = cat_y - int(8 * S)
        self._k_maxw = int(w * 0.66)
        self._k_pad_l = int(14 * S)
        # Panggung mulai DI BAWAH baris tombol melayang (12S + 24S = 36S,
        # + jarak 8S). Dulu panggung mulai di y=0 sehingga begitu chat
        # panjang dan digulir, bubble lama ikut naik ke baris tombol
        # ✕ ⛶ – 🎨 📐 🎭 dan tembus ke baliknya (bug yang dilaporkan).
        self._k_top = int(44 * S)
        self._k_y0 = int(6 * S)         # padding atas DALAM panggung

        # lapisan dasar (tempat drag)
        base = tk.Canvas(self, bg=KEY, highlightthickness=0, width=w, height=h)
        base.place(x=0, y=0, relwidth=1, relheight=1)
        base.bind("<ButtonPress-1>", self._drag_start)
        base.bind("<B1-Motion>", self._drag_move)

        # kucing GIF (frame bisa tak sama besar — anchor center biar selalu
        # pas di tengah kotak kucing)
        self._load_gif(cat)
        if self._gif_frames:
            self._gif_label = tk.Label(self, image=self._gif_frames[0], bg=KEY,
                                       borderwidth=0)
            self._gif_label.place(x=w // 2, y=cat_y + cat // 2,
                                  anchor="center")
            self._gif_label.bind("<ButtonPress-1>", self._drag_start)
            self._gif_label.bind("<B1-Motion>", self._drag_move)
            self._gif_idx = 0
            self._gif_job = self.after(self._gif_durs[0], self._k_anim)
        else:
            self._gif_label = tk.Label(self, text="🐱", bg=KEY,
                                       font=("Segoe UI Emoji", int(60 * S)))
            self._gif_label.place(x=w // 2, y=cat_y + cat // 2,
                                  anchor="center")

        # panggung bubble (kiri-atas) — hanya sampai batas atas kucing, dan
        # mulai di bawah baris tombol melayang (lihat _k_top).
        # yscrollincrement + roda mouse = chat di atas kepala bisa digulir.
        stage_h = max(int(60 * S), cat_y - self._k_top)
        self._k_stage = tk.Canvas(self, bg=KEY, highlightthickness=0,
                                  width=w, height=stage_h,
                                  yscrollincrement=max(8, int(20 * S)))
        self._k_stage.place(x=0, y=self._k_top, width=w, height=stage_h)
        self._k_stage.bind("<ButtonPress-1>", self._drag_start)
        self._k_stage.bind("<B1-Motion>", self._drag_move)
        self._k_stage.bind("<MouseWheel>", self._k_wheel)

        # pill input melayang
        pill = tk.Canvas(self, bg=KEY, highlightthickness=0,
                         width=pill_w, height=pill_h)
        pill.place(x=pill_x, y=pill_y)
        self._k_pill = pill
        # klik pill mana pun = fokus kolom + mulai nulis (lihat _ph_click)
        pill.bind("<Button-1>", self._ph_click)
        self._oval_rect(pill, 2, 2, pill_w - 2, pill_h - 2, pill_h / 2,
                        fill=CREAM, outline=PIX_RED, width=int(2.5 * S))
        pill.create_oval(int(9 * S), int(9 * S),
                         int(27 * S), int(27 * S),
                         fill="#C9A18B", outline=PIX_OUT, width=1,
                         tags="kemo")
        pill.create_text(int(18 * S), int(18 * S), text="🙂",
                         font=("Segoe UI Emoji", max(7, int(9 * S))),
                         fill="#FFFFFF", tags="kemo")
        pill.tag_bind("kemo", "<Button-1>", self._emoji_menu)
        pill.create_text(int(34 * S), pill_h / 2, text="|",
                         fill="#D9C6B8", font=("Segoe UI", int(10 * S)))

        ex = pill_x + int(38 * S)
        ewidth = pill_w - int(38 * S) - int(52 * S)
        self.entry = tk.Entry(self, bg=CREAM, fg=PIX_TEXT, relief=tk.FLAT,
                              font=("Comic Sans MS", int(10 * S)),
                              insertbackground=PIX_TEXT, bd=0)
        self.entry.place(x=ex, y=pill_y + int(8 * S), width=ewidth,
                         height=pill_h - int(16 * S))
        self.entry.insert(0, INPUT_PH)
        self.entry.configure(fg=self._ph_grey)
        self.entry.bind("<FocusIn>", self._ph_in)
        self.entry.bind("<FocusOut>", self._ph_out)
        # klik = mulai nulis baru. Kalau entry sudah fokus (mis. habis kirim
        # pesan: placeholder dipasang sambil fokus), FocusIn tak berapi
        # saat diklik -> ketikan menempel di placeholder. Klik selalu berapi.
        self.entry.bind("<Button-1>", self._ph_in)
        self.entry.bind("<Return>", lambda _e: self.ask())

        # tombol kirim bulat
        s = int(34 * S)
        sb = tk.Canvas(self, bg=KEY, highlightthickness=0, width=s, height=s,
                       cursor="hand2")
        sb.place(x=pill_x + pill_w - s - int(6 * S),
                 y=pill_y + (pill_h - s) // 2)
        self._oval_rect(sb, 1, 1, s - 1, s - 1, int(10 * S),
                        fill=PIX_RED, outline=PIX_OUT, width=1.5)
        sb.create_text(s / 2, s / 2, text="➤", fill="#FFFFFF",
                       font=("Segoe UI", int(11 * S), "bold"))
        sb.bind("<Button-1>", lambda _e: self.ask())

        # tombol melayang kanan-atas: ✕ ⛶ – 🎨 📐 (🎨 = ganti skin,
        # 📐 = atur ukuran 100% / 66% / 33% — posisi di samping 🎨)
        # ✕ dan – SAMA: sembunyikan saja, proses tetap hidup supaya bisa
        # dipanggil lagi lewat ikon tray / Ctrl+Alt+K (keluar = menu tray)
        bs = int(24 * S)
        gap = int(5 * S)
        x = w - int(12 * S) - bs
        btns: list[tuple[str, tk.Canvas]] = []
        for sym, fill, fg, cmd in (
            ("✕", PIX_RED, "#FFFFFF", self.withdraw_btn),
            ("⛶", PIX_GOLD, "#5A3A05", self._open_full),
            ("–", PIX_GOLD, "#5A3A05", self.withdraw_btn),
            ("🎨", "#6D5BD0", "#FFFFFF", lambda: self.set_skin("komik")),
            ("📐", "#2E9BA8", "#FFFFFF", self._k_size_menu),
            ("🎭", "#E8478F", "#FFFFFF", self._cs_open),
        ):
            b = tk.Canvas(self, bg=KEY, highlightthickness=0, width=bs,
                          height=bs, cursor="hand2")
            b.place(x=x, y=int(12 * S))
            b.create_oval(1, 1, bs - 1, bs - 1, fill=fill, outline=PIX_OUT,
                          width=1.5)
            b.create_text(bs / 2, bs / 2, text=sym, fill=fg,
                          font=("Segoe UI", int(8 * S), "bold"))
            b.bind("<Button-1>", lambda _e, c=cmd: c())
            btns.append((sym, b))
            x -= bs + gap
        self._k_btns = dict(btns)
        # 📐 butuh event klik supaya menu muncul tepat di bawah tombol
        for sym, b in btns:
            if sym == "📐":
                b.bind("<Button-1>", lambda e, bb=b: self._k_size_menu(e))

        # grip ukuran (sudut kanan-bawah) — DIBUAT TERAKHIR agar di atas.
        # Seret untuk ubah ukuran (tersimpan); klik-ganda = reset 100%.
        # Segitiga solid, bukan garis tipis: piksel berwarna = bisa diklik
        # (area color-key tembus klik), jadi pegangannya harus solid.
        gs = int(20 * S)
        grip = tk.Canvas(self, bg=KEY, highlightthickness=0, width=gs,
                         height=gs, cursor="sizing")
        grip.place(x=w - gs, y=h - gs)
        grip.create_polygon(int(3 * S), gs - int(3 * S),
                            gs - int(3 * S), int(3 * S),
                            gs - int(3 * S), gs - int(3 * S),
                            fill="#F3E1D0", outline=PIX_OUT,
                            width=max(1, int(1.5 * S)))
        for i in (1, 2):
            grip.create_line(gs - int((3 + i * 6) * S), gs - int(5 * S),
                             gs - int(5 * S), gs - int((3 + i * 6) * S),
                             fill="#C9A18B", width=max(1, int(1.5 * S)))
        grip.bind("<ButtonPress-1>", self._grip_press)
        grip.bind("<B1-Motion>", self._grip_move)
        grip.bind("<ButtonRelease-1>", self._grip_release)
        grip.bind("<Double-Button-1>", lambda _e: self._grip_reset())

        self._k_redraw()

    # -- grip ukuran custom (skin kucing) ----------------------------- #
    def _grip_press(self, event: tk.Event) -> None:
        self._rs_x, self._rs_y = event.x_root, event.y_root
        self._rs_w0, self._rs_h0 = self._k_w, self._k_h
        self._rs_nw, self._rs_nh = self._k_w, self._k_h

    def _grip_move(self, event: tk.Event) -> None:
        min_w = int(K_W0 * SCALE * K_MIN_SCALE)
        min_h = int(K_H0 * SCALE * K_MIN_SCALE)
        w = max(min_w, min(1500, self._rs_w0 + (event.x_root - self._rs_x)))
        h = max(min_h, min(1150, self._rs_h0 + (event.y_root - self._rs_y)))
        self._rs_nw, self._rs_nh = w, h
        self.geometry(f"{w}x{h}")

    def _grip_release(self, _event: tk.Event) -> None:
        w = getattr(self, "_rs_nw", self._k_w)
        scale = round(w / (K_W0 * SCALE), 3)
        scale = min(2.2, max(K_MIN_SCALE, scale))
        self._k_scale = scale
        save_kscale(scale)
        self._k_rebuild(keep_pos=True)
        self._cs_resize()

    def _grip_reset(self) -> None:
        self._k_scale = 1.0
        save_kscale(1.0)
        self._k_rebuild(keep_pos=True)
        self._cs_resize()

    # -- menu ukuran (preset 100% / 66% / 33%) ------------------------ #
    def _k_size_menu(self, event: tk.Event | None = None) -> None:
        """Tombol 📐: pilih preset ukuran overlay (klik ganti kapan saja)."""
        old = getattr(self, "_k_menu", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
            self._k_menu = None
        m = tk.Menu(self, tearoff=0, bg=CREAM, fg=PIX_TEXT,
                    activebackground=AP_SIDE_ACT, activeforeground=PIX_TEXT,
                    borderwidth=0, font=("Segoe UI", 9))
        for val, name in ((1.0, "100%  (normal)"), (0.66, "66%  (sedang)"),
                          (K_MIN_SCALE, "33%  (kecil)")):
            mark = "●" if abs(self._k_scale - val) < 0.02 else "○"
            m.add_command(label=f"   {mark}  Ukuran {name}",
                          command=lambda v=val: self._k_set_scale(v))
        m.add_separator()
        m.add_command(label="Seret sudut kanan-bawah = ukuran bebas",
                      state=tk.DISABLED)
        self._k_menu = m
        x = event.x_root if event is not None else self.winfo_rootx() + 8
        y = event.y_root if event is not None else self.winfo_rooty() + 8
        self._pop_menu(m, x, y, 5)

    def _k_set_scale(self, v: float) -> None:
        """Terapkan ukuran overlay + simpan (dipakai menu 📐 & Settings)."""
        v = round(min(2.2, max(K_MIN_SCALE, float(v))), 3)
        m = getattr(self, "_k_menu", None)
        if m is not None:
            try:
                m.unpost()
            except Exception:
                pass
            self._k_menu = None
        self._k_scale = v
        save_kscale(v)
        if self.skin == "kucing":
            # tunggu menu dilepas dulu, baru bangun ulang overlay
            self._later(10, self._k_rebuild)
        self._cs_resize()          # layar pilih karakter ikut ukuran baru

    @staticmethod
    def _pop_menu(m: tk.Menu, x: int, y: int, entries: int) -> None:
        """Tampilkan menu popup; kalau nyaris keluar layar, geser ke atas."""
        est = entries * 23 + 14
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        yy = int(y)
        if yy + est > sh:
            yy = max(4, int(y) - est)
        try:
            m.tk_popup(int(x), yy)
        except tk.TclError:
            pass

    def _emoji_menu(self, event: tk.Event | None = None) -> None:
        """Ikon 🙂 / lingkaran di pill: pilih emoji lalu masuk ke input."""
        old = getattr(self, "_emoji_m", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
            self._emoji_m = None
        m = tk.Menu(self, tearoff=0, bg=CREAM, fg=PIX_TEXT,
                    activebackground=AP_SIDE_ACT, borderwidth=0,
                    font=("Segoe UI Emoji", 11))
        for em in self.EMOJIS:
            m.add_command(label=f"   {em}   ",
                          command=lambda e=em: self._ap_insert(e))
        self._emoji_m = m
        x = event.x_root if event is not None else self.winfo_rootx() + 8
        y = event.y_root if event is not None else self.winfo_rooty() + 8
        self._pop_menu(m, x, y, len(self.EMOJIS))

    def _ap_insert(self, s: str) -> None:
        """Sisipkan teks/emoji ke kolom input (placeholder dibersihkan dulu)."""
        e = getattr(self, "entry", None)
        if e is None or not e.winfo_exists():
            return
        try:
            if e.get() == INPUT_PH:
                e.delete(0, tk.END)
                e.configure(fg=self._ph_fg)
            e.insert(tk.INSERT, s)
            e.focus_set()
        except tk.TclError:
            pass

    def _k_rebuild(self, keep_pos: bool = True) -> None:
        """Bangun ulang overlay dengan kscale baru (posisi dipertahankan)."""
        px, py = self.winfo_x(), self.winfo_y()
        self._cancel_anim()
        for w in list(self.winfo_children()):
            w.destroy()
        self._build_kucing()
        if keep_pos:
            geo = f"{self._k_w}x{self._k_h}+{px}+{py}"
            self.geometry(geo)
            self._cur_geo = geo
        self._k_redraw()
        self.lift()

    # ---------------- overlay: bubble, anim, drag --------------------- #
    def _load_gif(self, target: int) -> None:
        """Muat idle GIF (ikut tema) — ukuran otomatis pas di kotak kucing."""
        path = self._t_idle()
        if self._gif_frames and self._gif_target == target and \
                self._gif_path == path:
            return
        try:
            from PIL import Image, ImageSequence, ImageTk

            im = Image.open(path)
            # piksel art (palet sempit) -> NEAREST biar tajam; mulus -> LANCZOS
            cols = im.convert("RGB").getcolors(maxcolors=200000) or []
            resample = Image.LANCZOS if len(cols) > 300 else Image.NEAREST
            frames, durs = [], []
            for f in ImageSequence.Iterator(im):
                rgba = f.convert("RGBA")
                w0, h0 = rgba.size
                # muat dalam kotak target, JAGA RASIO (gif bebas rasio apa aja)
                if (w0, h0) != (target, target):
                    sc = target / max(w0, h0)
                    rgba = rgba.resize((max(1, round(w0 * sc)),
                                        max(1, round(h0 * sc))), resample)
                # sembunyikan latar transparan lewat warna kunci
                key = Image.new("RGBA", rgba.size, (1, 2, 3, 255))
                rgb = Image.alpha_composite(key, rgba).convert("RGB")
                frames.append(ImageTk.PhotoImage(rgb))
                durs.append(max(30, int(f.info.get("duration", 70) or 70)))
            self._gif_frames, self._gif_durs = frames, durs
            self._gif_target = target
            self._gif_path = path
        except Exception:
            self._gif_frames, self._gif_durs = [], []
            self._gif_target = None
            self._gif_path = None

    def _k_anim(self) -> None:
        self._gif_job = None
        if self.skin != "kucing" or not self._gif_frames:
            return
        self._gif_idx = (self._gif_idx + 1) % len(self._gif_frames)
        if self._gif_label is not None:
            self._gif_label.configure(image=self._gif_frames[self._gif_idx])
        self._gif_job = self.after(self._gif_durs[self._gif_idx], self._k_anim)

    def _cancel_anim(self) -> None:
        if self._gif_job is not None:
            self.after_cancel(self._gif_job)
            self._gif_job = None

    def _drag_start(self, event: tk.Event) -> None:
        self._drag_x, self._drag_y = event.x_root, event.y_root
        self._drag_geo_x = self.winfo_x()
        self._drag_geo_y = self.winfo_y()

    def _drag_move(self, event: tk.Event) -> None:
        nx = self._drag_geo_x + (event.x_root - self._drag_x)
        ny = self._drag_geo_y + (event.y_root - self._drag_y)
        self.geometry(f"+{nx}+{ny}")

    def _k_wheel(self, event: tk.Event) -> str:
        """Gulir chat di atas kepala (roda mouse / dua jari touchpad).

        Isi digambar dari y=0 ke bawah, jadi roda ke ATAS = mundur ke
        pesan lama; otomatis kembali ke bawah (pesan terbaru) tiap redraw.
        """
        st = getattr(self, "_k_stage", None)
        if st is None or not event.delta:
            return "break"
        n = event.delta // 120
        if n == 0:                       # touchpad kadang kirim delta kecil
            n = 1 if event.delta > 0 else -1
        try:
            st.yview_scroll(-n, "units")  # roda atas -> pesan lama
        except Exception:
            pass
        return "break"

    def _k_draw_bubble(self, text: str, me: bool, y: int, font: tkfont.Font,
                       maxw: int) -> int:
        S = self._k_s
        st = self._k_stage
        lines = self._wrap(text, maxw, font)
        tw = max(font.measure(ln) for ln in lines)
        lh = font.metrics("linespace")
        px, py = int(12 * S), int(9 * S)
        bw, bh = tw + 2 * px, lh * len(lines) + 2 * py
        x1, y1 = self._k_pad_l, y
        x2, y2 = x1 + bw, y1 + bh
        fill = CREAM_ME if me else CREAM
        r = bh / 2 if len(lines) <= 2 else int(14 * S)
        tag = "b"
        # ekor mengarah ke kucing (kanan-bawah)
        tail = int(11 * S)
        st.create_polygon(x2 - int(26 * S), y2 - 3,
                          x2 - int(16 * S), y2 + tail,
                          x2 - int(8 * S), y2 - 3,
                          fill=fill, outline=PIX_OUT, width=int(2 * S),
                          smooth=True, tags=tag)
        self._oval_rect(st, x1, y1, x2, y2, r, fill=fill, outline=PIX_OUT,
                        width=int(2 * S), tags=tag)
        st.create_text((x1 + x2) / 2, (y1 + y2) / 2, text="\n".join(lines),
                       font=font, fill=PIX_TEXT, width=bw - 4,
                       justify=tk.CENTER if len(lines) <= 2 else tk.LEFT,
                       tags=tag)
        return y2 + int(7 * S)

    def _k_redraw(self) -> None:
        if self.skin != "kucing" or not hasattr(self, "_k_stage"):
            return
        S = self._k_s
        st = self._k_stage
        st.delete("all")
        font = self.font_k
        maxw = self._k_maxw
        y = getattr(self, "_k_y0", int(10 * S))
        # riwayat 40 pesan terakhir digambar penuh di scrollregion, jadi
        # pesan lama bisa digulir ke atas (dulu hanya 6 dan terpotong).
        for text, me in list(self._msgs)[-40:]:
            y = self._k_draw_bubble(text, me, y, font, maxw)
        if self._k_pending:
            y = self._k_draw_bubble(PLACEHOLDER, False, y, font, maxw)
        try:
            st.configure(scrollregion=(0, 0, self._k_w, y))
            st.yview_moveto(1.0)   # jangkar bawah: terbaru dekat kepala
        except Exception:
            pass

    # ---------------- skin: aplikasi (mockup gambar 2) ---------------- #
    def _build_aplikasi(self) -> None:
        S = SCALE
        self._ap_page = "chat"        # tiap build baru mulai dari Chat
        self._ap_pages = {}
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        aw, ah = int(A_W0 * S), int(A_H0 * S)
        geo = f"{aw}x{ah}+{max(0, sw - aw - int(60 * S))}" \
              f"+{max(0, sh - ah - int(70 * S))}"
        self.overrideredirect(False)
        try:
            self.attributes("-transparentcolor", "")
        except Exception:
            pass
        self.configure(bg=AP_CHAT)
        self.resizable(True, True)
        self.geometry(geo)
        self._cur_geo = geo
        self._cur_w = aw
        self._ph_fg, self._ph_grey = AP_TXT, AP_DIM
        self.attributes("-topmost", False)   # jendela penuh: bukan overlay

        # ===== sidebar krem =====
        side_w = int(A_SIDE0 * S)
        side = tk.Frame(self, bg=AP_SIDE, width=side_w)
        side.pack(side=tk.LEFT, fill=tk.Y)
        side.pack_propagate(False)
        self._ap_side = side
        # wallpaper sidebar (tema) — label pertama = lapisan paling bawah;
        # tiap widget anak di atasnya diberi irisan gambar yang sama, jadi
        # komposisinya mulus (warna kartu/menu menyatu dengan wallpaper)
        wl = tk.Label(side, bg=AP_SIDE, borderwidth=0, relief=tk.FLAT)
        wl.place(x=0, y=0, relwidth=1, relheight=1)
        self._ap_wall_lbl = wl
        side.bind("<Configure>", self._ap_wall_on_cfg)
        # wallpaper desain sudah membawa judul/sapaan/foto di dalam gambar:
        # widget asli TIDAK digambar (ruangnya tetap disisakan supaya nav
        # & kartu tetap di posisi sama; ruang kosong diisi irisan wallpaper)
        self._ap_design = self._wall_is_design()

        # kartu motivasi: pack BAWAH dulu sebelum anak atas (kalau setelah
        # anak atas, ruangnya kebagian 0 dan kartu tidak muncul)
        card_h = int(76 * S)
        cw = side_w - int(36 * S)
        card = tk.Canvas(side, bg=AP_SIDE, highlightthickness=0,
                         width=cw, height=card_h)
        # di design mode: kartu menyentuh dasar supaya kartu baked di
        # wallpaper (yang terpotong crop) tertutup seluruhnya
        card.pack(side=tk.BOTTOM, padx=int(18 * S),
                  pady=(int(8 * S), 0 if self._ap_design else int(10 * S)))
        self._oval_rect(card, 0, 0, cw, card_h, int(14 * S),
                        fill=THEME.get("mot_bg") or "#FFF9F2",
                        outline=THEME.get("mot_bd") or "#F0DFCF", width=1.5)
        card.create_text(int(14 * S), int(16 * S), text="☀️ Motivasi Hari Ini",
                         anchor="w", font=("Segoe UI", int(9 * S), "bold"),
                         fill=ACCENT)
        card.create_text(int(14 * S), int(54 * S),
                         text=THEME.get("mot") or
                              "“Sedikit demi sedikit,\nsetiap hari, "
                              "tetap maju.”", anchor="w", justify=tk.LEFT,
                         font=("Comic Sans MS", int(8 * S)),
                         fill=THEME.get("mot_fg") or "#7A5B45")
        av = self._avatar(int(32 * S))
        if av is not None:
            card.create_image(cw - int(28 * S), card_h - int(20 * S),
                              image=av)
        self._wallpart(card)

        # judul digambar di canvas (bukan Label) supaya wallpaper tembus
        f_title = tkfont.Font(family="Segoe UI", size=int(19 * S),
                              weight="bold")
        f_sub = tkfont.Font(family="Segoe UI", size=int(8 * S))
        th = f_title.metrics("linespace")
        sh = f_sub.metrics("linespace")
        head = tk.Canvas(side, bg=AP_SIDE, highlightthickness=0,
                         width=side_w - int(40 * S),
                         height=th + sh * 2 + int(4 * S))
        head.pack(fill=tk.X, padx=int(20 * S), pady=(int(12 * S), 0))
        if not self._ap_design:
            head.create_text(0, 0, text="✨ LifeOS", anchor="nw",
                             font=f_title, fill=AP_ORANGE)
            head.create_text(0, th,
                             text="Asisten AI untuk hari yang\n"
                                  "lebih produktif dan menyenangkan.",
                             anchor="nw", justify=tk.LEFT, font=f_sub,
                             fill="#9A8B7E")
        self._ap_head = head
        self._wallpart(head)

        # bubble sapaan (teks ikut tema)
        greet_font = tkfont.Font(family="Comic Sans MS", size=int(10 * S),
                                 weight="bold")
        gtxt = GREET
        glines = gtxt.split("\n")
        gw = max(greet_font.measure(t) for t in glines) + int(28 * S)
        gh = greet_font.metrics("linespace") * len(glines) + int(24 * S)
        gc = tk.Canvas(side, bg=AP_SIDE, highlightthickness=0,
                       width=gw + int(4 * S), height=gh + int(14 * S))
        gc.pack(padx=int(20 * S), pady=(int(8 * S), 0))
        self._wallpart(gc)
        if not self._ap_design:
            g_bg = THEME.get("greet_bg") or "#FFFFFF"
            g_bd = THEME.get("greet_bd") or "#F0DFCF"
            g_fg = THEME.get("greet_fg") or "#5A3B2E"
            self._oval_rect(gc, 2, 2, gw + 2, gh + 2, int(16 * S),
                            fill=g_bg, outline=g_bd, width=1.5)
            gc.create_polygon(int(16 * S), gh - 2, int(24 * S), gh + 12,
                              int(40 * S), gh - 2, fill=g_bg,
                              outline=g_bd, width=1.5, smooth=True)
            gc.create_text(gw / 2 + 2, gh / 2 + 2, text="\n".join(glines),
                           font=greet_font, fill=g_fg, justify=tk.CENTER)

        # karakter besar (cat.png / tema: bunny.png / upload user)
        cat_w = side_w - int(110 * S)   # ruang untuk 5 menu + kartu bawah
        av_path = self._t_avatar()
        key = ("cat", str(av_path), cat_w)
        if key not in self._ap_imgs:
            photo = self._pil_photo(av_path, cat_w)
            if photo is not None:
                self._ap_imgs[key] = photo
        cat_img = self._ap_imgs.get(key)
        if cat_img is not None:
            catc = tk.Canvas(side, bg=AP_SIDE, highlightthickness=0,
                             width=cat_w, height=cat_img.height())
            catc.pack(padx=int(20 * S), pady=(int(4 * S), int(6 * S)))
            if not self._ap_design:
                catc.create_image(0, 0, anchor="nw", image=cat_img)
            self._wallpart(catc)

        # menu navigasi — bisa diklik, ganti halaman di panel kanan
        nav_w = side_w - int(36 * S)
        nav_h = int(40 * S)
        self._ap_nav = {}
        self._ap_nav_size = (nav_w, nav_h)
        for icon, label, key in (
            ("💬", "Chat", "chat"), ("📅", "Today", "today"),
            ("📖", "Memories", "memories"), ("✅", "Tasks", "tasks"),
            ("⚙️", "Settings", "settings"),
        ):
            nc = tk.Canvas(side, bg=AP_SIDE, highlightthickness=0,
                           width=nav_w, height=nav_h, cursor="hand2")
            nc.pack(padx=int(18 * S), pady=int(2 * S))
            nc.bind("<Button-1>", lambda _e, k=key: self._ap_goto(k))
            self._ap_nav[key] = nc
            self._wallpart(nc)
            self._ap_nav_paint(nc, key)

        # ===== panel chat =====
        main = tk.Frame(self, bg=AP_CHAT)
        main.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._ap_main = main

        # header chat (ikon/judul/subjudul ikut halaman aktif)
        hdr = tk.Frame(main, bg=AP_CHAT)
        hdr.pack(fill=tk.X, padx=int(18 * S), pady=(int(12 * S), int(8 * S)))
        self._ap_h_icon = tk.Label(hdr, text="💬", bg=AP_CHAT, fg="white",
                                   font=("Segoe UI Emoji", int(13 * S)))
        self._ap_h_icon.pack(side=tk.LEFT)
        tt = tk.Frame(hdr, bg=AP_CHAT)
        tt.pack(side=tk.LEFT, padx=(int(8 * S), 0))
        self._ap_h_title = tk.Label(tt, text="Chat", bg=AP_CHAT, fg="white",
                                    anchor="w",
                                    font=("Segoe UI", int(13 * S), "bold"))
        self._ap_h_title.pack(anchor="w")
        self._ap_h_sub = tk.Label(
            tt, text=AP_PAGE_SUB["chat"], bg=AP_CHAT, fg="#7A7A90",
            font=("Segoe UI", int(8 * S)))
        self._ap_h_sub.pack(anchor="w")
        # tombol kembali ke overlay (kucing)
        back = tk.Label(hdr, text="🐈", bg=AP_CHAT, fg=ACCENT,
                        cursor="hand2", font=("Segoe UI Emoji", int(11 * S)))
        back.pack(side=tk.RIGHT, padx=(int(8 * S), 0))
        back.bind("<Button-1>", lambda _e: self.set_skin("kucing"))
        # menu titik-3 (⋯) — bersihkan chat, pengaturan, dll.
        more = tk.Label(hdr, text="⋯", bg=AP_CHAT, fg="#9A9AB0",
                        cursor="hand2",
                        font=("Segoe UI", int(13 * S), "bold"))
        more.pack(side=tk.RIGHT, padx=int(6 * S))
        more.bind("<Button-1>", self._ap_more_menu)
        self._ap_more_btn = more
        # pill status Online
        op_w, op_h = int(78 * S), int(26 * S)
        op = tk.Canvas(hdr, bg=AP_CHAT, highlightthickness=0,
                       width=op_w, height=op_h, cursor="hand2")
        op.pack(side=tk.RIGHT, padx=(0, int(6 * S)))
        self._oval_rect(op, 0, 0, op_w, op_h, op_h / 2,
                        fill="#123524", outline="#1E5B3A", width=1.5)
        op.create_oval(int(12 * S), op_h / 2 - int(4 * S),
                       int(20 * S), op_h / 2 + int(4 * S), fill="#22C55E")
        op.create_text(int(28 * S), op_h / 2, text="Online", anchor="w",
                       font=("Segoe UI", int(8 * S), "bold"), fill="#4ADE80")
        op.bind("<Button-1>", lambda _e: self.open_tele())
        tk.Frame(main, bg=AP_SEP, height=1).pack(fill=tk.X)

        # bar bawah dulu (input lalu quick actions) -> canvas di sisa atas
        in_h = int(46 * S)
        inrow = tk.Frame(main, bg=AP_CHAT)
        inrow.pack(side=tk.BOTTOM, fill=tk.X, padx=int(16 * S),
                   pady=(int(8 * S), int(14 * S)))
        self._ap_inrow = inrow
        self._ap_pill = tk.Canvas(inrow, bg=AP_CHAT, highlightthickness=0,
                                  height=in_h, cursor="arrow")
        self._ap_pill.pack(fill=tk.X)
        self._ap_pill.bind("<Configure>", self._ap_pill_layout)
        tk.Frame(main, bg=AP_CHAT, height=int(6 * S)).pack(side=tk.BOTTOM)

        qa = tk.Frame(main, bg=AP_CHAT)
        qa.pack(side=tk.BOTTOM, fill=tk.X, padx=int(16 * S),
                pady=(0, int(4 * S)))
        self._ap_qa = qa
        tk.Label(qa, text="⚡ Quick Actions", bg=AP_CHAT, fg=ACCENT,
                 font=("Segoe UI", int(9 * S), "bold")).pack(side=tk.LEFT)
        for label, prompt in (
            ("📅 Buat rencana harian", "buat rencana harian untuk hari ini"),
            ("✅ To-do list", "buat to-do list untuk hari ini"),
            ("🔍 Cari informasi", "cari informasi tentang "),
            ("💡 Minta saran", "kasih saran untuk hari ini"),
        ):
            f = tkfont.Font(family="Segoe UI", size=int(8 * S))
            cwid = f.measure(label) + int(28 * S)
            ch = int(28 * S)
            chip = tk.Canvas(qa, bg=AP_CHAT, highlightthickness=0,
                             width=cwid, height=ch, cursor="hand2")
            chip.pack(side=tk.LEFT, padx=(0, int(7 * S)))
            self._oval_rect(chip, 0, 0, cwid, ch, ch / 2,
                            fill=AP_PILL, outline=AP_EDGE, width=1.5)
            chip.create_text(cwid / 2, ch / 2, text=label, fill="#D6D6E3",
                             font=f)
            if prompt:
                chip.bind("<Button-1>",
                          lambda _e, p=prompt: self._chip_fill(p))

        # riwayat chat — scrollbar custom gelap (scrollbar native tkinter
        # putih, di panel gelap terlihat menyolok; thumb hilang kalau muat)
        self._ap_sb = tk.Canvas(main, bg=AP_CHAT, highlightthickness=0,
                                width=int(12 * S))
        self._ap_sb.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, int(2 * S)),
                         pady=(int(4 * S), int(6 * S)))
        self._ap_sb_frac = (0.0, 1.0)
        self._ap_sb_geo = (0, 0, 0)
        self._ap_sb.bind("<Configure>", lambda _e: self._ap_sb_draw())
        self._ap_sb.bind("<ButtonPress-1>", self._ap_sb_press)
        self._ap_sb.bind("<B1-Motion>", self._ap_sb_drag)

        self.canvas = tk.Canvas(main, bg=AP_CHAT, highlightthickness=0)
        self.canvas.configure(yscrollcommand=self._ap_onscroll)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True,
                         padx=(int(4 * S), 0), pady=(0, 0))
        self.feed = tk.Frame(self.canvas, bg=AP_CHAT)
        self._win = self.canvas.create_window((0, 0), window=self.feed,
                                              anchor="nw")
        self.feed.bind("<Configure>", lambda _e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(
            self._win, width=e.width))
        self._redraw()
        # wallpaper sidebar: gambar setelah layout sidebar stabil
        self._later(150, self._ap_wall_paint)

    def _ap_pill_layout(self, event: tk.Event) -> None:
        """Isi pill input (rounded) + entry + tombol kirim, ikut lebar."""
        S = SCALE
        c = self._ap_pill
        c.delete("all")
        c.bind("<Button-1>", self._ph_click)   # klik pill = fokus + nulis
        w, h = event.width, int(46 * S)
        c.configure(height=h)
        self._oval_rect(c, 1, 1, w - 1, h - 1, h / 2,
                        fill=AP_PILL, outline=AP_EDGE, width=1.5)
        c.create_text(int(20 * S), h / 2, text="📎",
                      font=("Segoe UI Emoji", int(10 * S)), fill="#8A8AA0",
                      tags="pin")
        c.tag_bind("pin", "<Button-1>", self._ap_pick_file)
        # entry
        ex = int(42 * S)
        ewidth = w - int(42 * S) - int(120 * S)
        entry = getattr(self, "entry", None)
        if entry is None or not entry.winfo_exists() or \
                str(entry.master) != str(c.master):
            entry = tk.Entry(c.master, bg=AP_PILL, fg=AP_TXT, relief=tk.FLAT,
                             font=("Comic Sans MS", int(10 * S)),
                             insertbackground=AP_TXT, bd=0)
            entry.insert(0, INPUT_PH)
            entry.configure(fg=self._ph_grey)
            entry.bind("<FocusIn>", self._ph_in)
            entry.bind("<FocusOut>", self._ph_out)
            # klik = mulai nulis baru walau entry sudah fokus (lihat _kucing)
            entry.bind("<Button-1>", self._ph_in)
            entry.bind("<Return>", lambda _e: self.ask())
            self.entry = entry
        entry.place(x=ex, y=int(7 * S), width=max(60, ewidth),
                    height=h - int(14 * S))
        # emoji + tombol kirim
        c.create_text(w - int(74 * S), h / 2, text="🙂",
                      font=("Segoe UI Emoji", int(10 * S)), fill="#8A8AA0",
                      tags="emo")
        c.tag_bind("emo", "<Button-1>", self._emoji_menu)
        s = int(34 * S)
        sx, sy = w - int(58 * S), (h - s) // 2
        self._oval_rect(c, sx, sy, sx + s, sy + s, int(10 * S),
                        fill=PIX_RED, outline="", tags="send")
        c.create_text(sx + s / 2, sy + s / 2, text="➤", fill="#FFFFFF",
                      font=("Segoe UI", int(11 * S), "bold"), tags="send")
        c.tag_bind("send", "<Button-1>", lambda _e: self.ask())

    def _chip_fill(self, prompt: str) -> None:
        if not hasattr(self, "entry") or not self.entry.winfo_exists():
            return
        self.entry.delete(0, tk.END)
        self.entry.insert(0, prompt)
        self.entry.configure(fg=self._ph_fg)
        self.entry.focus_set()

    # -- navigasi sidebar (halaman Chat/Today/Memories/Tasks/Settings) -- #
    def _ap_nav_paint(self, c: tk.Canvas, key: str) -> None:
        """Gambar satu item menu sidebar (highlight kalau halaman aktif)."""
        try:
            if not c.winfo_exists():
                return
        except tk.TclError:
            return
        S = SCALE
        nav_w, nav_h = getattr(self, "_ap_nav_size", (264, 40))
        active = key == self._ap_page
        icon, label = AP_NAV_META[key]
        c.delete("all")
        if active:
            self._oval_rect(c, 0, 0, nav_w, nav_h, int(12 * S),
                            fill=AP_SIDE_ACT, outline="")
        elif THEME.get("side_img"):
            # Ada wallpaper: label gelap di atas artwork (mis. badan bunny)
            # nyaris tak terbaca. Kasih alas kartu solid — irisan wallpaper
            # selalu diturunkan paling bawah oleh _ap_wall_paint, jadi alas
            # ini menutupinya dan teks tetap kontras.
            self._oval_rect(c, 0, 0, nav_w, nav_h, int(12 * S),
                            fill=THEME.get("greet_bg") or "#FFFFFF",
                            outline=THEME.get("greet_bd") or "#F0DFCF",
                            width=1.5)
        c.create_text(int(16 * S), nav_h / 2, text=icon,
                      font=("Segoe UI Emoji", int(10 * S)), anchor="w")
        c.create_text(int(44 * S), nav_h / 2, text=label, anchor="w",
                      font=("Segoe UI", int(10 * S),
                            "bold" if active else "normal"),
                      fill=AP_NAV_ACT if active else AP_NAV)
        c.create_text(nav_w - int(14 * S), nav_h / 2, text="›",
                      font=("Segoe UI", int(11 * S)), anchor="e",
                      fill=AP_NAV_ACT if active else "#B9A99B")
        # delete("all" menghapus irisan wallpaper -> repaint lagi (tertunda)
        if THEME.get("side_img"):
            self._later(60, self._ap_wall_paint)

    def _ap_goto(self, key: str) -> None:
        """Klik menu sidebar: ganti halaman, judul header, dan highlight."""
        if key not in AP_NAV_META:
            return
        self._ap_page = key
        for k, nc in getattr(self, "_ap_nav", {}).items():
            self._ap_nav_paint(nc, k)
        icon, label = AP_NAV_META[key]
        self._ap_h_icon.configure(text=icon)
        self._ap_h_title.configure(text=label)
        self._ap_h_sub.configure(text=AP_PAGE_SUB[key])

        # halaman lama dibuang — data dibaca segar tiap kunjungan (ringan)
        for fr in list(self._ap_pages.values()):
            try:
                fr.destroy()
            except Exception:
                pass
        self._ap_pages.clear()

        S = SCALE
        if key == "chat":
            if not self.canvas.winfo_ismapped():
                self._ap_qa.pack(side=tk.BOTTOM, fill=tk.X,
                                 padx=int(16 * S), pady=(0, int(4 * S)))
                self._ap_sb.pack(side=tk.RIGHT, fill=tk.Y,
                                 padx=(0, int(2 * S)),
                                 pady=(int(4 * S), int(6 * S)))
                self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True,
                                 padx=(int(4 * S), 0))
            self.canvas.yview_moveto(1.0)
            return

        self._ap_qa.pack_forget()
        self._ap_sb.pack_forget()
        self.canvas.pack_forget()
        fr = self._ap_page_frame(key)
        fr.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

    def _ap_page_frame(self, key: str) -> tk.Frame:
        """Bangun halaman sidebar (dibuat on-demand supaya hemat memori)."""
        fr = tk.Frame(self._ap_main, bg=AP_CHAT)
        self._ap_pages[key] = fr
        if key == "today":
            self._ap_fill_today(fr)
        elif key == "memories":
            self._ap_fill_memories(fr)
        elif key == "tasks":
            self._ap_fill_tasks(fr)
        elif key == "settings":
            self._ap_fill_settings(fr)
        return fr

    def _ap_text_page(self, fr: tk.Frame, title: str, body: str) -> None:
        """Halaman sederhana: judul + kotak teks scroll (mousewheel)."""
        S = SCALE
        tk.Label(fr, text=title, bg=AP_CHAT, fg=ACCENT, anchor="w",
                 font=("Segoe UI", int(12 * S), "bold")).pack(
            fill=tk.X, padx=int(18 * S), pady=(int(14 * S), int(6 * S)))
        t = tk.Text(fr, bg=AP_PILL, fg=AP_TXT, relief=tk.FLAT, bd=0,
                    wrap=tk.WORD, font=("Comic Sans MS", int(10 * S)),
                    padx=int(14 * S), pady=int(12 * S),
                    selectbackground="#3A3A52", highlightthickness=0)
        t.pack(fill=tk.BOTH, expand=True, padx=int(18 * S),
               pady=(0, int(14 * S)))
        t.insert("1.0", body)
        t.configure(state=tk.DISABLED)
        t.bind("<MouseWheel>",
               lambda e: (t.yview_scroll(-1 * (e.delta // 120), "units"),
                          "break")[1])

    def _ap_fill_today(self, fr: tk.Frame) -> None:
        lines: list[str] = []
        try:
            from core.config import config
            day = time.strftime("%Y-%m-%d")
            p = (config.vault /
                 str(config.get("vault_layout.daily", "10_Daily")) /
                 f"{day}.md")
            if p.exists():
                txt = p.read_text(encoding="utf-8", errors="replace").strip()
                lines.append(txt if txt else "(catatan hari ini masih kosong)")
            else:
                lines.append("(catatan hari ini belum dibuat — kirim pesan "
                             "apa saja ke asisten untuk mulai)")
        except Exception as exc:
            lines.append(f"(gagal membaca catatan: {exc})")
        try:
            from modules import tasks as task_mod
            up = task_mod.upcoming(days=1)
            over = task_mod.overdue()
            lines.append("\n⏰  TUGAS 24 JAM KE DEPAN")
            if over:
                lines.append(f"⚠ {len(over)} tugas terlambat — "
                             "lihat halaman Tasks")
            if up:
                for t in up:
                    when = time.strftime("%H:%M", time.localtime(t["due_at"]))
                    lines.append(f"• {when}   {t.get('title', '')}")
            elif not over:
                lines.append("(tidak ada tugas jatuh tempo hari ini)")
        except Exception as exc:
            lines.append(f"(gagal membaca tugas: {exc})")
        self._ap_text_page(fr, "📅  Today — " + time.strftime("%d %b %Y"),
                           "\n".join(lines))

    def _ap_fill_memories(self, fr: tk.Frame) -> None:
        try:
            from core.config import config
            folder = (config.vault /
                      str(config.get("vault_layout.insights", "50_Insights")))
            files = sorted(folder.glob("*.md"), reverse=True)[:15]
            if not files:
                body = ("(belum ada insight tersimpan)\n"
                        "Katakan \"ingat ...\" di chat untuk mulai "
                        "menyimpan memori.")
            else:
                parts = []
                for f in files:
                    txt = f.read_text(encoding="utf-8",
                                      errors="replace").strip()
                    parts.append(f"◆ {f.stem}\n{txt[:400]}")
                body = "\n\n".join(parts)
        except Exception as exc:
            body = f"(gagal membaca memori: {exc})"
        self._ap_text_page(fr, "📖  Memories — insight tersimpan", body)

    def _ap_fill_tasks(self, fr: tk.Frame) -> None:
        try:
            from modules import tasks as task_mod
            open_tasks = task_mod.list_tasks("open")
            if not open_tasks:
                body = ("(tidak ada tugas terbuka)\n"
                        "Buat lewat chat: \"ingat ... jam 5 sore\"")
            else:
                open_tasks.sort(key=lambda t: (t.get("due_at") or 0))
                now = time.time()
                parts = []
                for t in open_tasks[:40]:
                    due = t.get("due_at")
                    if due:
                        stamp = time.strftime("%d %b %H:%M",
                                              time.localtime(due))
                        if due < now:
                            stamp = f"⚠ {stamp} (terlambat)"
                    else:
                        stamp = "— tanpa tenggat"
                    rep = "  🔁" if t.get("rrule") else ""
                    parts.append(f"[ ] {stamp}   {t.get('title', '')}{rep}")
                parts.append(f"\n{len(open_tasks)} tugas terbuka.")
                body = "\n".join(parts)
        except Exception as exc:
            body = f"(gagal membaca tugas: {exc})"
        self._ap_text_page(fr, "✅  Tasks — tugas & pengingat", body)

    def _ap_fill_settings(self, fr: tk.Frame) -> None:
        S = SCALE
        tk.Label(fr, text="⚙️  Settings", bg=AP_CHAT, fg=ACCENT,
                 anchor="w", font=("Segoe UI", int(12 * S), "bold")).pack(
            fill=tk.X, padx=int(18 * S), pady=(int(14 * S), int(8 * S)))

        def row(title: str) -> tk.Frame:
            r = tk.Frame(fr, bg=AP_CHAT)
            r.pack(fill=tk.X, padx=int(18 * S), pady=int(5 * S))
            tk.Label(r, text=title, bg=AP_CHAT, fg=AP_TXT, anchor="w",
                     font=("Segoe UI", int(10 * S), "bold")).pack(anchor="w")
            b = tk.Frame(r, bg=AP_CHAT)
            b.pack(anchor="w", pady=(int(4 * S), 0))
            return b

        def btn(parent: tk.Frame, text: str, cmd) -> tk.Button:
            w = tk.Button(parent, text=text, command=cmd, bg=AP_PILL,
                          fg=AP_TXT, activebackground="#3A3A52",
                          activeforeground="#FFFFFF", relief=tk.FLAT,
                          bd=0, cursor="hand2", padx=int(10 * S),
                          pady=int(4 * S), font=("Segoe UI", int(9 * S)))
            w.pack(side=tk.LEFT, padx=(0, int(6 * S)))
            return w

        b1 = row("Tampilan (skin)")
        for name in SKINS:
            btn(b1, f"🖼 {name}", lambda n=name: self.set_skin(n))

        b2 = row("Ukuran overlay kucing")
        for v, label in ((1.0, "100%"), (0.66, "66%"),
                         (K_MIN_SCALE, "33%")):
            btn(b2, label, lambda x=v: self._k_set_scale(x))

        b3 = row("Pintasan")
        btn(b3, "📱 Bot Telegram", self.open_tele)
        btn(b3, "📁 Buka Obsidian", self._open_vault)
        btn(b3, "🗑 Bersihkan chat", self._ap_clear_chat)

        b4 = row("Teman (karakter) & tema")
        btn(b4, "🎮 Pilih Karakter", self._cs_open)
        btn(b4, "🦸 Iron Cat", lambda: self._theme_preset("ironcat"))
        btn(b4, "🐰 Bunny", lambda: self._theme_preset("bunny"))

        b5 = row("Warna aksen (judul & tulisan oranye)")
        for hexc, label in self.ACCENT_SWATCHES:
            sw = tk.Button(
                b5, text=label, bg=hexc,
                fg="#FFFFFF" if _lum(hexc) < 0.62 else "#141420",
                command=lambda c=hexc: self._theme_set("accent", c),
                relief=tk.FLAT, bd=0, cursor="hand2", padx=int(8 * S),
                pady=int(4 * S), font=("Segoe UI", int(9 * S)))
            sw.pack(side=tk.LEFT, padx=(0, int(6 * S)))
        btn(b5, "🎨 Pilih…", lambda: self._theme_pick_color(
            "accent", "Warna aksen (tulisan oranye)"))

        b6 = row("Background (warna / gambar)")
        btn(b6, "🎨 Warna panel chat…", lambda: self._theme_pick_color(
            "chat", "Warna panel chat"))
        btn(b6, "🎨 Warna sidebar…", lambda: self._theme_pick_color(
            "side", "Warna sidebar"))
        btn(b6, "🖼 Wallpaper sidebar…", lambda: self._theme_pick(
            "side_img", (("Gambar", "*.png;*.jpg;*.jpeg;*.webp;*.bmp"),
                         ("Semua file", "*.*"))))
        btn(b6, "✖ Tanpa wallpaper", lambda: self._theme_set("side_img", ""))

        b7 = row("Foto profil (karakter)")
        btn(b7, "🐱 Kucing", lambda: self._theme_set("avatar", ""))
        btn(b7, "🐰 Kelinci", lambda: self._theme_set(
            "avatar", str(ASSETS / "bunny.png")))
        btn(b7, "📤 Upload gambar…", lambda: self._theme_pick(
            "avatar", (("Gambar", "*.png;*.jpg;*.jpeg;*.webp;*.gif"),
                       ("Semua file", "*.*"))))

        b8 = row("Idle GIF (overlay kucing)")
        btn(b8, "🎞 Kucing", lambda: self._theme_set("idle", ""))
        btn(b8, "🎞 Kelinci", lambda: self._theme_set(
            "idle", str(ASSETS / "bunny_idle.gif")))
        btn(b8, "📤 Upload GIF…", lambda: self._theme_pick(
            "idle", (("GIF", "*.gif"), ("Semua file", "*.*"))))

        b9 = row("Teks sapaan (bubble \"Halo! ...\")")
        btn(b9, "✏️ Teks sapaan…", lambda: self._theme_ask_text(
            "greet", "Teks sapaan sidebar"))
        btn(b9, "🎨 Latar bubble…", lambda: self._theme_pick_color(
            "greet_bg", "Warna latar bubble sapaan"))
        btn(b9, "🎨 Tepi bubble…", lambda: self._theme_pick_color(
            "greet_bd", "Warna tepi bubble sapaan"))
        btn(b9, "🎨 Teks bubble…", lambda: self._theme_pick_color(
            "greet_fg", "Warna teks bubble sapaan"))

        b10 = row("Kartu ☀️ Motivasi Hari Ini")
        btn(b10, "✏️ Teks motivasi…", lambda: self._theme_ask_text(
            "mot", "Teks motivasi hari ini"))
        btn(b10, "🎨 Latar kartu…", lambda: self._theme_pick_color(
            "mot_bg", "Warna latar kartu motivasi"))
        btn(b10, "🎨 Tepi kartu…", lambda: self._theme_pick_color(
            "mot_bd", "Warna tepi kartu motivasi"))
        btn(b10, "🎨 Teks motivasi…", lambda: self._theme_pick_color(
            "mot_fg", "Warna teks motivasi"))

        self._ap_theme_lbl = tk.Label(
            fr,
            text=f"Aksen {THEME['accent']}  ·  panel {THEME['chat']}  ·  "
                 f"wallpaper "
                 f"{Path(THEME['side_img']).name if THEME['side_img'] else 'tidak ada'}"
                 f"  ·  profil "
                 f"{Path(THEME['avatar']).name if THEME['avatar'] else 'cat.png'}"
                 f"  ·  idle "
                 f"{Path(THEME['idle']).name if THEME['idle'] else 'iron_cat_idle.gif'}",
            bg=AP_CHAT, fg=AP_DIM, justify=tk.LEFT, anchor="nw",
            font=("Segoe UI", int(8 * S)))
        self._ap_theme_lbl.pack(fill=tk.X, padx=int(18 * S),
                                pady=(int(4 * S), 0))

        try:
            mf = Path.home() / ".lifeos" / "model.txt"
            model = (mf.read_text(encoding="utf-8").strip()
                     if mf.exists() else "openrouter/free (default)")
        except Exception:
            model = "?"
        tk.Label(fr, text=f"Model brain: {model}\n"
                          "Ukuran bebas overlay: seret sudut kanan-bawah "
                          "jendela kucing (klik-ganda = reset 100%).",
                 bg=AP_CHAT, fg=AP_DIM, justify=tk.LEFT, anchor="nw",
                 font=("Segoe UI", int(8 * S))).pack(
            fill=tk.X, padx=int(18 * S), pady=(int(12 * S), 0))

    # ---------------- wallpaper sidebar (tema) ------------------------- #
    def _wallpart(self, c: tk.Canvas) -> None:
        """Catat canvas sidebar anak yang perlu dialasi wallpaper."""
        self._ap_wall_parts.append(c)

    def _ap_wall_on_cfg(self, event: tk.Event) -> None:
        """Sidebar berubah ukuran -> tunda repaint wallpaper 80ms."""
        if event.width < 4:
            return
        if self._ap_wall_job is not None:
            try:
                self.after_cancel(self._ap_wall_job)
            except Exception:
                pass
            self._ap_wall_job = None
        self._ap_wall_job = self.after(80, self._ap_wall_paint)

    def _wall_is_design(self) -> bool:
        """Wallpaper = gambar desain sidebar (membawa judul/sapaan sendiri)?"""
        p = THEME.get("side_img") or ""
        if not p or not Path(p).exists():
            return False
        try:
            from PIL import Image
            with Image.open(p) as im:
                w, h = im.size
            return h >= int(WALL_DESIGN_RATIO * w)
        except Exception:
            return False

    def _wall_full(self, path: str, w: int, h: int):
        """Foto wallpaper -> ukuran sidebar (di-cache).

        Wallpaper desain: skala lebar penuh + crop dari ATAS, supaya judul
        dan bubble dalam gambar tidak terpotong. Wallpaper biasa: cover.
        """
        from PIL import Image, ImageOps
        try:
            mt = int(Path(path).stat().st_mtime)
        except OSError:
            mt = 0
        key = (path, w, h, mt)
        if self._ap_wall_key == key and self._ap_wall_pil is not None:
            return self._ap_wall_pil
        im = Image.open(path).convert("RGB")
        sw, sh = im.size
        design = sh >= int(WALL_DESIGN_RATIO * sw)
        if design and sw > 0 and sh > 0:
            # cover tanpa distorsi; anchor kiri-atas -> judul/bubble utuh
            sc = max(w / sw, h / sh)
            im2 = im.resize((max(w, round(sw * sc)),
                             max(h, round(sh * sc))), Image.LANCZOS)
            im2 = im2.crop((0, 0, w, h))
        else:
            im2 = ImageOps.fit(im, (w, h), method=Image.LANCZOS)
        self._ap_wall_pil, self._ap_wall_key = im2, key
        self._ap_wall_design = design
        return im2

    def _ap_wall_paint(self) -> None:
        """Gambar wallpaper sidebar + irisan gambar di tiap widget anak.

        Anak sidebar (judul, kartu, menu, foto) punya latar solid — kalau
        wallpaper cuma jadi latar penuh, kotak-kotak itu menutupinya. Tiap
        anak diberi potongan wallpaper di posisinya -> komposisi mulus.
        """
        self._ap_wall_job = None
        side = getattr(self, "_ap_side", None)
        lbl = self._ap_wall_lbl
        if side is None or lbl is None:
            return
        try:
            if not side.winfo_exists():
                return
        except tk.TclError:
            return
        path = THEME.get("side_img") or ""
        if not path or not Path(path).exists():
            # mode polos: bersihkan gambar, kembali warna solid
            try:
                lbl.configure(image="", bg=AP_SIDE)
                for c in self._ap_wall_parts:
                    if c.winfo_exists():
                        c.delete("wall")
            except tk.TclError:
                pass
            self._ap_wall_refs = []
            self._ap_wall_pil = None
            self._ap_wall_key = None
            return
        refs: list = []
        try:
            side.update_idletasks()
            w, h = side.winfo_width(), side.winfo_height()
            if w < 10 or h < 10:
                return
            from PIL import ImageTk
            full = self._wall_full(path, w, h)
            full_tk = ImageTk.PhotoImage(full)
            lbl.configure(image=full_tk, bg=AP_SIDE)
            refs.append(full_tk)
            sx, sy = side.winfo_rootx(), side.winfo_rooty()
            for c in self._ap_wall_parts:
                try:
                    if not c.winfo_exists():
                        continue
                    cw, ch = c.winfo_width(), c.winfo_height()
                    if cw < 4 or ch < 4:
                        continue
                    ox = c.winfo_rootx() - sx     # posisi anak di dalam sidebar
                    oy = c.winfo_rooty() - sy
                    crop = full.crop((ox, oy, ox + cw, oy + ch))
                    pic = ImageTk.PhotoImage(crop)
                    got = c.find_withtag("wall")
                    if got:
                        c.itemconfig(got[0], image=pic)
                        c.coords(got[0], 0, 0)
                    else:
                        c.create_image(0, 0, anchor="nw", image=pic,
                                       tags="wall")
                    c.tag_lower("wall")
                    refs.append(pic)
                except tk.TclError:
                    continue
            self._ap_wall_refs = refs
        except Exception:
            self._ap_wall_refs = refs

    # ---------------- tema (warna & aset) ------------------------------ #
    def _theme_save_apply(self) -> None:
        """Simpan tema, terapkan ke palet, bangun ulang skin aktif."""
        save_theme()
        apply_theme()
        self._ap_imgs.clear()        # avatar lama tak berlaku
        self._gif_frames = []        # gif lama tak berlaku
        self._gif_durs = []
        self._gif_target = None
        self._gif_path = None
        self._rebuild()

    def _theme_set(self, key: str, value: str) -> None:
        THEME[key] = value
        if key in ("accent", "side", "chat", "side_img"):
            THEME["preset"] = "custom"
        self._theme_save_apply()

    def _theme_preset(self, name: str) -> None:
        base = dict(DEFAULT_THEME) if name == "ironcat" else dict(BUNNY)
        THEME.clear()
        THEME.update(base)
        self._theme_save_apply()

    def _theme_pick(self, key: str, ftypes) -> None:
        """Pilih file gambar/gif untuk tema (dialog dari jendela tersembunyi
        supaya tidak ketutup window topmost; file yang bukan gambar ditolak)."""
        from tkinter import filedialog
        parent = self
        w = getattr(self, "_tm_win", None)
        try:
            if w is None or not w.winfo_exists():
                w = None
        except Exception:
            w = None
        if w is None:
            try:
                w = tk.Toplevel(self)
                w.withdraw()
                self._tm_win = w
            except Exception:
                w = self
        parent = w
        p = filedialog.askopenfilename(parent=parent, title="Pilih file tema",
                                       filetypes=ftypes)
        if not p:
            return
        try:
            from PIL import Image
            Image.open(p).verify()      # tolak file yang bukan gambar/gagal
        except Exception:
            try:
                from tkinter import messagebox
                messagebox.showerror("Tema", "File bukan gambar yang valid.",
                                     parent=parent)
            except Exception:
                pass
            return
        self._theme_set(key, p)

    def _theme_pick_color(self, key: str, title: str) -> None:
        from tkinter import colorchooser
        res = colorchooser.askcolor(color=THEME.get(key) or None,
                                    title=title, parent=self)
        if res and res[1]:
            self._theme_set(key, res[1])

    def _theme_ask_text(self, key: str, title: str) -> None:
        """Edit teks tema (sapaan / motivasi) lewat dialog input."""
        from tkinter import simpledialog
        cur = (THEME.get(key) or "").replace("\n", "\\n")
        res = simpledialog.askstring(title,
                                     "Teks (gunakan \\n untuk baris baru):",
                                     initialvalue=cur,
                                     parent=self)
        if res is None:
            return
        res = res.replace("\\n", "\n").strip()
        if res:
            self._theme_set(key, res)

    # -- layar pilih karakter (gaya game) ------------------------------- #
    # UI digambar 100% oleh kode canvas Tk: panel membulat, sorot, bintang,
    # pita judul, kartu + podium batu-emas, piringan nama, panah, tombol
    # Choose. Gambar yang dipakai HANYA cat.png (Iron Cat) & bunny.png —
    # choose-character.png tidak dipakai lagi.
    # Interaksi tetap hit-test kotak piksel, supaya deterministik walau
    # sudut jendela pakai color-key transparan.
    # Ukuran layar = desain di bawah x kscale (ikuti preset ukuran overlay:
    # 100% / 66% / 33% lewat tombol 📐 / drag grip / baris Settings).
    CS_W, CS_H = 640, 786                      # desain 100% (px, sebelum x kscale)
    CS_CHARS = ("ironcat", "bunny")
    CS_NAMES = {"ironcat": "Iron Cat", "bunny": "Bunny"}
    CS_ART = {"ironcat": ASSETS / "cat.png", "bunny": ASSETS / "bunny.png"}
    CS_CARD = {                                # kartu karakter (x0,y0,x1,y1)
        "ironcat": (68, 168, 314, 600),
        "bunny":   (326, 168, 572, 600),
    }
    CS_PLATE = {                               # piringan nama (px) -> glow
        "ironcat": (103, 546, 279, 592),
        "bunny":   (361, 546, 537, 592),
    }
    CS_BOX = {                                 # kotak klik (px desain)
        "choose":  (164, 612, 476, 698),
        "close":   (564, 14, 628, 78),
        "prev":    (8, 264, 60, 316),
        "next":    (580, 264, 632, 316),
        "ironcat": (68, 168, 314, 608),        # kartu + piringan namanya
        "bunny":   (326, 168, 572, 608),
    }
    CS_ORDER = ("choose", "close", "prev", "next", "ironcat", "bunny")

    def _cs_scale(self) -> float:
        """Faktor ukuran layar select — selalu ikut ukuran overlay (kscale)."""
        try:
            v = float(getattr(self, "_k_scale", 1.0))
        except Exception:
            v = 1.0
        return round(min(2.2, max(K_MIN_SCALE, v)), 3)

    def _cs_resize(self) -> None:
        """Ukuran overlay berubah -> layar pilih ikut menyesuaikan (kscale).

        Tidak ada layar select terbuka? Langsung diam (tanpa efek samping).
        Pilihan yang sedang dibuka dipertahankan.
        """
        win = getattr(self, "_cs_win", None)
        if win is None:
            return
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        sel = getattr(self, "_cs_sel", None)
        try:
            self._cs_close()
        except Exception:
            return
        try:
            self._cs_open()
        except Exception:
            return
        if sel in self.CS_CHARS:
            self._cs_sel = sel
            try:
                self._cs_draw()
            except Exception:
                pass

    def _cs_open(self) -> None:
        """Buka layar pilih karakter — memilih karakter = ganti tema."""
        win = getattr(self, "_cs_win", None)
        try:
            if win is not None and win.winfo_exists():
                win.lift()
                return
        except Exception:
            pass
        self._cs_win = None
        # ukuran ikut preset ukuran overlay (kscale) + di-clamp biar muat layar
        s = self._cs_scale()
        try:
            smx = ctypes.windll.user32.GetSystemMetrics(0)
            smy = ctypes.windll.user32.GetSystemMetrics(1)
        except Exception:
            smx = smy = 0
        if smy > 60:
            s = min(s, round((smy - 60) / self.CS_H, 3))
        if smx > 60:
            s = min(s, round((smx - 60) / self.CS_W, 3))
        self._cs_s = max(K_MIN_SCALE, s)
        w = max(160, round(self.CS_W * self._cs_s))
        h = max(220, round(self.CS_H * self._cs_s))

        win = tk.Toplevel(self)
        win.overrideredirect(True)
        try:
            win.attributes("-transparentcolor", KEY)
        except Exception:
            pass
        try:
            win.attributes("-topmost", True)
        except Exception:
            pass
        cv = tk.Canvas(win, width=w, height=h, bg=KEY, highlightthickness=0,
                       borderwidth=0)
        cv.pack()
        self._cs_img = None
        self._cs_cv = cv
        self._cs_sparks: list = []
        self._cs_photos = {}
        self._cs_w, self._cs_h = w, h
        self._cs_win = win
        self._cs_pulse = True
        self._cs_drag = None

        # posisi: tengah pada induk, di-clamp ke layar
        try:
            px = self.winfo_rootx() + (self.winfo_width() - w) // 2
            py = self.winfo_rooty() + (self.winfo_height() - h) // 2
        except Exception:
            px = py = 0
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        px = max(0, min(int(px), sw - w))
        py = max(0, min(int(py), sh - h))
        win.geometry(f"{w}x{h}+{px}+{py}")

        cv.bind("<Button-1>", self._cs_press)
        cv.bind("<B1-Motion>", self._cs_motion)
        cv.bind("<ButtonRelease-1>", self._cs_release)
        for seq, fn in (("<Left>", lambda e: self._cs_step(-1)),
                        ("<Right>", lambda e: self._cs_step(1)),
                        ("<Return>", lambda e: self._cs_choose()),
                        ("<Escape>", lambda e: self._cs_close())):
            win.bind(seq, fn)
        try:
            win.focus_force()
        except Exception:
            pass

        self._cs_sel = THEME.get("preset") or "ironcat"
        if self._cs_sel not in self.CS_CHARS:
            self._cs_sel = "ironcat"
        self._cs_draw()                         # gambar UI dari nol + glow
        self._cs_job = win.after(500, self._cs_tick)

    def _cs_close(self) -> None:
        win = self._cs_win
        job = self._cs_job
        self._cs_win = None
        self._cs_cv = None
        self._cs_job = None
        self._cs_drag = None
        self._cs_sparks = []
        self._cs_img = None
        self._cs_photos = {}
        for attr in ("_cs_spark_job",):
            j = getattr(self, attr, None)
            if win is not None and j is not None:
                try:
                    win.after_cancel(j)
                except Exception:
                    pass
            setattr(self, attr, None)
        if win is not None and job is not None:
            try:
                win.after_cancel(job)
            except Exception:
                pass
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def _cs_hit(self, x: int, y: int) -> str | None:
        """Titik piksel -> nama tombol (kotak klik CS_BOX, urut CS_ORDER).

        Kotak disimpan dalam koordinat desain (100%); koordinat piksel event
        dibagi faktor ukuran `_cs_s` dulu supaya tetap benar di 66% / 33%.
        """
        k = getattr(self, "_cs_s", 1.0) or 1.0
        xd, yd = x / k, y / k
        for name in self.CS_ORDER:
            x0, y0, x1, y1 = self.CS_BOX[name]
            if x0 <= xd <= x1 and y0 <= yd <= y1:
                return name
        return None                              # area kosong = drag jendela

    def _cs_press(self, event: tk.Event) -> None:
        try:
            wx = self._cs_win.winfo_x() if self._cs_win else 0
            wy = self._cs_win.winfo_y() if self._cs_win else 0
        except Exception:
            wx = wy = 0
        self._cs_drag = (event.x_root, event.y_root, wx, wy,
                         self._cs_hit(event.x, event.y))

    def _cs_motion(self, event: tk.Event) -> None:
        d = self._cs_drag
        if not d or d[4] is not None or self._cs_win is None:
            return
        try:
            self._cs_win.geometry(
                f"+{d[2] + event.x_root - d[0]}+{d[3] + event.y_root - d[1]}")
        except Exception:
            pass

    def _cs_release(self, event: tk.Event) -> None:
        d = self._cs_drag
        self._cs_drag = None
        if not d:
            return
        moved = abs(event.x_root - d[0]) + abs(event.y_root - d[1])
        hit = d[4]
        tap = 8 * (getattr(self, "_cs_s", 1.0) or 1.0)
        if hit is None or moved > tap:
            return                               # drag, bukan klik
        if hit == "close":
            self._cs_close()
        elif hit == "choose":
            self._cs_choose()
        elif hit == "prev":
            self._cs_step(-1)
        elif hit == "next":
            self._cs_step(1)
        elif hit in self.CS_CHARS:
            self._cs_pick(hit)

    def _cs_pick(self, name: str) -> None:
        if name in self.CS_CHARS and name != self._cs_sel:
            self._cs_sel = name
            self._cs_draw()                     # kartu baru + glow terpilih
            self._cs_burst()                    # percikan di piringan terpilih

    def _cs_step(self, delta: int) -> None:
        i = self.CS_CHARS.index(self._cs_sel) if self._cs_sel in self.CS_CHARS else 0
        self._cs_sel = self.CS_CHARS[(i + delta) % len(self.CS_CHARS)]
        self._cs_draw()
        self._cs_burst()

    def _cs_choose(self) -> None:
        """Terapkan karakter terpilih sebagai tema, lalu tutup layar."""
        name = self._cs_sel if self._cs_sel in self.CS_CHARS else "ironcat"
        self._cs_close()                         # tutup dulu: rebuild bersih
        try:
            self._theme_preset(name)
        except Exception:
            pass

    # -- warna & gambar layar pilih ------------------------------------- #
    @staticmethod
    def _cs_mix(c1: str, c2: str, t: float) -> str:
        """Campur dua warna hex #RRGGBB (t=0 -> c1, t=1 -> c2)."""
        a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{max(0, min(255, int(round(x + (y - x) * t)))):02X}"
                             for x, y in zip(a, b))

    # -- gambar layar pilih (semua kode, tanpa artwork) ----------------- #
    @staticmethod
    def _cs_rr(cv: tk.Canvas, x0, y0, x1, y1, r, **kw):
        """Persegi membulat (polygon halus) — dipakai panel, kartu, tombol."""
        r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
        pts = (x0 + r, y0, x1 - r, y0, x1, y0 + r, x1, y1 - r,
               x1 - r, y1, x0 + r, y1, x0, y1 - r, x0, y0 + r)
        return cv.create_polygon(pts, smooth=True, **kw)

    def _cs_photo(self, name: str, size: int):
        """Foto karakter (cat.png / bunny.png) di-skala `size` — di-cache."""
        try:
            from PIL import Image, ImageTk
        except Exception:
            return None
        cache = getattr(self, "_cs_photos", None)
        if cache is None:
            cache = self._cs_photos = {}
        key = (name, size)
        got = cache.get(key)
        if got is not None:
            return got
        path = self.CS_ART.get(name)
        if path is None:
            return None
        try:
            im = Image.open(path).convert("RGBA").resize((size, size),
                                                         Image.LANCZOS)
            photo = ImageTk.PhotoImage(im)
        except Exception:
            return None
        cache[key] = photo
        return photo

    def _cs_bg(self, cv: tk.Canvas, w: int, h: int) -> None:
        """Latar: panel membulat (sudut transparan), sorot, bintang, bingkai."""
        import random
        k = getattr(self, "_cs_s", 1.0) or 1.0   # faktor ukuran (ikut overlay)
        lw = max(1, round(2 * k))
        r = round(28 * k)                        # sudut jendela
        cv.create_rectangle(0, 0, w, h, fill="#141433", outline="")
        # sorot lembut di tengah (elips menyempit ke bawah = gradasi)
        ccx, ccy = w / 2, 372 * k
        for i in range(9):
            rad = (300 - i * 24) * k             # 300 -> 108
            cv.create_oval(ccx - rad, ccy - rad, ccx + rad, ccy + rad,
                           fill=self._cs_mix("#181840", "#31316E", i / 8),
                           outline="")
        # sudut panel dibuang -> jendela terlihat membulat (transparan)
        for sx, sy, cx, cy in ((0, 0, r, r), (w - r, 0, w - r, r),
                               (0, h - r, r, h - r), (w - r, h - r, w - r, h - r)):
            cv.create_rectangle(sx, sy, sx + r, sy + r, fill=KEY, outline="")
            cv.create_oval(cx - r, cy - r, cx + r, cy + r,
                           fill="#141433", outline="")
        rnd = random.Random(7)          # deterministik: selalu sama
        for _ in range(40):
            sx = rnd.uniform(42 * k, w - 42 * k)
            sy = rnd.uniform(46 * k, h - 46 * k)
            rr = rnd.choice((1, 1, 1.5, 2)) * k
            cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr,
                           fill=rnd.choice(("#6E6EA6", "#8A8ACF", "#E8C77A")),
                           outline="")
        # bingkai emas mengikuti sudut membulat
        g, e = 10 * k, 46 * k
        cv.create_arc(g, g, e, e, start=90, extent=90, style=tk.ARC,
                      fill="", outline="#E8C77A", width=lw)
        cv.create_arc(w - e, g, w - g, e, start=0, extent=90,
                      style=tk.ARC, fill="", outline="#E8C77A", width=lw)
        cv.create_arc(w - e, h - e, w - g, h - g, start=270, extent=90,
                      style=tk.ARC, fill="", outline="#E8C77A", width=lw)
        cv.create_arc(g, h - e, e, h - g, start=180, extent=90,
                      style=tk.ARC, fill="", outline="#E8C77A", width=lw)
        t = 28 * k
        for a, b in (((t, g), (w - t, g)), ((t, h - g), (w - t, h - g)),
                     ((g, t), (g, h - t)), ((w - g, t), (w - g, h - t))):
            cv.create_line(*a, *b, fill="#E8C77A", width=lw)

    def _cs_banner(self, cv: tk.Canvas) -> None:
        """Pita judul + permata belah ketupat + sparkle; ✕ di kanan atas."""
        k = getattr(self, "_cs_s", 1.0) or 1.0
        lw = max(1, round(2 * k))
        f14 = ("Segoe UI", max(6, round(14 * k)), "bold")
        # ekor pita kiri & kanan (di bawah baris tombol ✕, tak saling tabrak)
        for pts in ((40, 94, 84, 86, 84, 148, 40, 140, 54, 117),
                    (600, 94, 556, 86, 556, 148, 600, 140, 586, 117)):
            cv.create_polygon(*[v * k for v in pts], fill="#C9974A",
                              outline="#F2D08A", width=lw)
        self._cs_rr(cv, 76 * k, 84 * k, 564 * k, 150 * k, 26 * k,
                    fill="#FFF4DE", outline="#E8C77A", width=max(1, round(3 * k)))
        cv.create_text(320 * k, 117 * k, text="Select Your Character",
                       fill="#6B3A1E",
                       font=("Segoe UI", max(6, round(24 * k)), "bold"))
        for cx, cy, gs in ((110, 117, 9), (530, 117, 9), (320, 88, 11)):
            cx, cy, gs = cx * k, cy * k, gs * k
            cv.create_polygon(cx, cy - gs, cx + gs, cy, cx, cy + gs,
                              cx - gs, cy, fill="#FF5C9E",
                              outline="#F2D08A", width=lw)
        cv.create_text(96 * k, 60 * k, text="✦", fill="#FFD34E", font=f14)
        cv.create_text(544 * k, 60 * k, text="✦", fill="#FFD34E", font=f14)
        # tombol tutup (sudut kanan atas, bebas dari ekor pita)
        cv.create_oval(570 * k, 21 * k, 626 * k, 77 * k, fill="#07070E",
                       outline="")
        cv.create_oval(568 * k, 18 * k, 624 * k, 74 * k, fill="#E4485F",
                       outline="#E8C77A", width=max(1, round(3 * k)))
        cv.create_text(596 * k, 45 * k, text="✕", fill="#FFFFFF",
                       font=("Segoe UI", max(6, round(20 * k)), "bold"))

    def _cs_arrow(self, cv: tk.Canvas, cx: int, cy: int, right: bool) -> None:
        """Panah belah ketupat kiri/kanan untuk ganti karakter (cx,cy desain)."""
        k = getattr(self, "_cs_s", 1.0) or 1.0
        x, y = cx * k, cy * k
        s = 26 * k
        cv.create_polygon(x, y - s, x + s, y, x, y + s, x - s, y,
                          fill="#26264E", outline="#E8C77A",
                          width=max(1, round(2 * k)))
        if right:
            cv.create_polygon(x - 6 * k, y - 11 * k, x + 9 * k, y,
                              x - 6 * k, y + 11 * k,
                              fill="#FF7BB0", outline="")
        else:
            cv.create_polygon(x + 6 * k, y - 11 * k, x - 9 * k, y,
                              x + 6 * k, y + 11 * k,
                              fill="#FF7BB0", outline="")

    def _cs_card(self, cv: tk.Canvas, name: str, selected: bool) -> None:
        """Satu kartu karakter: bingkai, podium batu-emas, foto, piringan nama."""
        k = getattr(self, "_cs_s", 1.0) or 1.0
        bx0, by0, bx1, by1 = self.CS_CARD[name]
        x0, y0, x1, y1 = (bx0 * k, by0 * k, bx1 * k, by1 * k)
        cx = (x0 + x1) / 2
        sel = "#FF7BB0" if selected else "#E8C77A"
        wsel = max(1, round((3 if selected else 2) * k))
        self._cs_rr(cv, x0 + 4 * k, y0 + 6 * k, x1 + 4 * k, y1 + 6 * k, 20 * k,
                    fill="#07070E", outline="")
        self._cs_rr(cv, x0, y0, x1, y1, 20 * k,
                    fill="#232352" if selected else "#1B1B3C",
                    outline=sel, width=wsel)
        self._cs_rr(cv, x0 + 8 * k, y0 + 8 * k, x1 - 8 * k, y1 - 8 * k, 14 * k,
                    fill="#15152F", outline="#3A3A6E")
        # podium batu-emas (3 lapis elips bertingkat)
        lw2 = max(1, round(2 * k))
        cv.create_oval(cx - 94 * k, 456 * k, cx + 94 * k, 500 * k,
                       fill="#C9974A", outline="#F2D08A", width=lw2)
        cv.create_oval(cx - 84 * k, 446 * k, cx + 84 * k, 486 * k,
                       fill="#E8C77A", outline="#F2D08A", width=lw2)
        cv.create_oval(cx - 74 * k, 438 * k, cx + 74 * k, 472 * k,
                       fill="#FFF0C4", outline="#C9974A", width=lw2)
        # karakter — satu-satunya gambar (cat.png / bunny.png), kaki di podium
        size = max(1, round((232 if selected else 196) * k))
        photo = self._cs_photo(name, size)
        if photo is not None:
            cv.create_image(cx, 452 * k - size / 2, image=photo,
                            tags=("photo", name))
            if selected:
                self._cs_img = photo             # rujukan kuat utk yg aktif
        # piringan nama
        pp0, pq0, pp1, pq1 = self.CS_PLATE[name]
        px0, py0, px1, py1 = pp0 * k, pq0 * k, pp1 * k, pq1 * k
        self._cs_rr(cv, px0, py0, px1, py1, 16 * k, fill="#FFF4DE",
                    outline=sel, width=wsel)
        cv.create_text((px0 + px1) / 2, (py0 + py1) / 2,
                       text=self.CS_NAMES[name], fill="#5B3A20",
                       font=("Segoe UI", max(6, round(15 * k)), "bold"))

    def _cs_choose_btn(self, cv: tk.Canvas) -> None:
        """Tombol Choose besar + teks petunjuk pintasan keyboard."""
        k = getattr(self, "_cs_s", 1.0) or 1.0
        f26 = ("Segoe UI", max(6, round(26 * k)), "bold")
        self._cs_rr(cv, 168 * k, 622 * k, 472 * k, 700 * k, 36 * k,
                    fill="#07070E", outline="")
        self._cs_rr(cv, 168 * k, 616 * k, 472 * k, 694 * k, 36 * k,
                    fill="#E4485F", outline="#E8C77A", width=max(1, round(3 * k)))
        self._cs_rr(cv, 176 * k, 624 * k, 464 * k, 686 * k, 30 * k,
                    outline="#FF9AB8", width=1)
        cv.create_text(320 * k, 659 * k, text="Choose", fill="#7A1024", font=f26)
        cv.create_text(320 * k, 655 * k, text="Choose", fill="#FFFFFF", font=f26)
        f14 = ("Segoe UI", max(6, round(14 * k)), "bold")
        cv.create_text(142 * k, 634 * k, text="✦", fill="#FFD34E", font=f14)
        cv.create_text(498 * k, 634 * k, text="✦", fill="#FFD34E", font=f14)
        cv.create_text(320 * k, 732 * k,
                       text="← → ganti karakter  ·  Enter pilih  ·  Esc tutup",
                       fill="#8A8ACF",
                       font=("Segoe UI", max(6, round(11 * k))))

    def _cs_draw(self) -> None:
        """Gambar ulang seluruh layar select dari nol (lalu glow pilihan)."""
        cv = self._cs_cv
        if cv is None:
            return
        try:
            if not cv.winfo_exists():
                return
            w, h = self._cs_w, self._cs_h
            cv.delete("all")
            self._cs_bg(cv, w, h)
            self._cs_banner(cv)
            self._cs_arrow(cv, 34, 290, False)
            self._cs_arrow(cv, 606, 290, True)
            for name in self.CS_CHARS:
                self._cs_card(cv, name, name == self._cs_sel)
            self._cs_choose_btn(cv)
            if self._cs_img is None:             # jaga-jaga bila foto gagal
                self._cs_img = self._cs_photo(
                    self._cs_sel, max(1, round(232 * (self._cs_s or 1.0))))
        except Exception:
            import traceback
            traceback.print_exc()                # gagambar: tunjukkan sebabnya
            return
        self._cs_paint()

    def _cs_burst(self) -> None:
        """Percikan ✦ di piringan terpilih saat ganti karakter (~270ms)."""
        win, cv = self._cs_win, self._cs_cv
        if win is None or cv is None:
            return
        try:
            if not win.winfo_exists():
                return
            import math
            w, h = self._cs_w, self._cs_h
            sj = getattr(self, "_cs_spark_job", None)
            if sj is not None:          # percikan lama: batalkan rantainya
                try:
                    win.after_cancel(sj)
                except Exception:
                    pass
            self._cs_spark_job = None
            cv.delete("spark")             # sisa percikan lama (klik cepat)
            k = getattr(self, "_cs_s", 1.0) or 1.0
            x0, y0, x1, y1 = self.CS_PLATE.get(
                self._cs_sel, self.CS_PLATE["ironcat"])
            x0, y0, x1, y1 = x0 * k, y0 * k, x1 * k, y1 * k
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            cols = ("#FFE66D", "#FF7BB0", "#FFD34E", "#FFFFFF")
            self._cs_sparks = []
            for kk in range(8):
                a = kk * (math.pi / 4) + 0.35
                pid = cv.create_text(cx, cy, text="✦", fill=cols[kk % 4],
                                     font=("Segoe UI",
                                           max(8, int(11 * SCALE * k)),
                                           "bold"),
                                     tags="spark")
                self._cs_sparks.append((pid, math.cos(a), math.sin(a)))
            self._cs_spark_i = 0
            self._cs_spark_job = win.after(45, self._cs_spark_step)
        except Exception:
            self._cs_sparks = []

    def _cs_spark_step(self) -> None:
        win, cv = self._cs_win, self._cs_cv
        sparks = getattr(self, "_cs_sparks", None)
        if win is None or cv is None or not sparks:
            return
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        self._cs_spark_i = getattr(self, "_cs_spark_i", 0) + 1
        step = self._cs_spark_i
        try:
            k = getattr(self, "_cs_s", 1.0) or 1.0
            for pid, vx, vy in sparks:
                cv.move(pid, vx * 10 * k, vy * 10 * k)
                if step >= 3:
                    cv.itemconfig(pid, text="✧")
                if step >= 6:
                    cv.delete(pid)
            if step >= 6:
                self._cs_sparks = []
                self._cs_spark_job = None
                return
        except Exception:
            self._cs_sparks = []
            self._cs_spark_job = None
            return
        try:
            self._cs_spark_job = win.after(45, self._cs_spark_step)
        except Exception:
            self._cs_spark_job = None

    def _cs_paint(self) -> None:
        """Glow pilihan: rangka ganda + ✦ di sudut kartu terpilih."""
        win, cv = self._cs_win, self._cs_cv
        if win is None or cv is None:
            return
        try:
            if not win.winfo_exists():
                return
            cv.delete("glow")
            on = self._cs_pulse
            k = getattr(self, "_cs_s", 1.0) or 1.0
            bx0, by0, bx1, by1 = self.CS_CARD.get(self._cs_sel,
                                                  self.CS_CARD["ironcat"])
            x0, y0, x1, y1 = bx0 * k, by0 * k, bx1 * k, by1 * k
            cv.create_rectangle(x0 - 4 * k, y0 - 4 * k, x1 + 4 * k, y1 + 4 * k,
                                outline="#FFD34E" if on else "#F2B705",
                                width=max(1, round((3 if on else 2) * k)),
                                tags="glow")
            cv.create_rectangle(x0 - 9 * k, y0 - 9 * k, x1 + 9 * k, y1 + 9 * k,
                                outline="#FF7BB0" if on else "#E8478F",
                                width=1, dash=(max(2, round(5 * k)),
                                               max(2, round(4 * k))),
                                tags="glow")
            for sx, sy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
                cv.create_text(sx, sy, text="✦" if on else "✧",
                               fill="#FFE66D" if on else "#FFF3B0",
                               font=("Segoe UI", max(6, int(13 * SCALE * k)),
                                     "bold"),
                               tags="glow")
        except Exception:
            self._cs_job = None

    def _cs_tick(self) -> None:
        """Denyut glow tiap 500ms — berhenti sendiri saat jendela ditutup."""
        self._cs_job = None
        win = self._cs_win
        if win is None:
            return
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        self._cs_pulse = not self._cs_pulse
        self._cs_paint()
        try:
            self._cs_job = win.after(500, self._cs_tick)
        except Exception:
            self._cs_job = None

    # -- menu ⋯ header + aksi yang lain -------------------------------- #
    def _ap_more_menu(self, event: tk.Event) -> None:
        """Menu titik-3 di sebelah pill Online & ikon kucing."""
        old = getattr(self, "_ap_more", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
            self._ap_more = None
        m = tk.Menu(self, tearoff=0, bg="#242433", fg="#E9E9F0",
                    activebackground="#3A3A52", activeforeground="#FFFFFF",
                    borderwidth=0, font=("Segoe UI", 9))
        m.add_command(label="🗑  Bersihkan chat", command=self._ap_clear_chat)
        m.add_command(label="⚙️  Pengaturan",
                      command=lambda: self._ap_goto("settings"))
        m.add_command(label="🐱  Kembali ke overlay",
                      command=lambda: self._later(
                          1, lambda: self.set_skin("kucing")))
        m.add_command(label="📱  Buka bot Telegram", command=self.open_tele)
        m.add_command(label="📁  Buka folder Obsidian",
                      command=self._open_vault)
        m.add_separator()
        m.add_command(label="✕  Tutup", command=self._on_close)
        self._ap_more = m
        self._pop_menu(m, event.x_root, event.y_root + 4, 8)

    def _ap_clear_chat(self) -> None:
        self._msgs.clear()
        self._placeholder = None
        if hasattr(self, "feed") and self.skin in ("komik", "aplikasi"):
            self._redraw()
        elif self.skin == "kucing":
            self._k_redraw()

    def _open_vault(self) -> None:
        try:
            from core.config import config
            os.startfile(str(config.vault))
        except Exception:
            pass

    # -- lampiran file (tombol 📎) ------------------------------------- #
    def _ap_pick_file(self, _event: tk.Event | None = None) -> None:
        """Pilih file; isinya (kalau teks) ikut jadi konteks jawaban."""
        try:
            from tkinter import filedialog
            p = filedialog.askopenfilename(
                parent=self, title="Lampirkan file ke chat",
                filetypes=[("Semua file", "*.*"),
                           ("Teks", "*.txt;*.md;*.py;*.json;*.csv;*.log")])
        except Exception:
            return
        if not p:
            return
        self._ap_attach = p
        self._ap_show_attach()

    def _ap_show_attach(self) -> None:
        p = getattr(self, "_ap_attach", None)
        if not p:
            self._ap_clear_attach()
            return
        lbl = getattr(self, "_ap_att_lbl", None)
        if lbl is None or not lbl.winfo_exists():
            lbl = tk.Label(self._ap_inrow, bg="#2A2A3D", fg="#D6D6E3",
                           anchor="w", cursor="hand2",
                           font=("Segoe UI", max(8, int(8 * SCALE))),
                           padx=int(8 * SCALE), pady=int(2 * SCALE))
            lbl.bind("<Button-1>", lambda _e: self._ap_clear_attach())
            self._ap_att_lbl = lbl
            lbl.pack(fill=tk.X, before=self._ap_pill,
                     pady=(0, int(4 * SCALE)))
        lbl.configure(text=f"📎 {Path(p).name}   (klik untuk hapus)")

    def _ap_clear_attach(self) -> None:
        self._ap_attach = None
        lbl = getattr(self, "_ap_att_lbl", None)
        if lbl is not None:
            try:
                if lbl.winfo_exists():
                    lbl.destroy()
            except Exception:
                pass
            self._ap_att_lbl = None

    # -- scrollbar custom (skin aplikasi) ------------------------------ #
    def _ap_onscroll(self, first: str, last: str) -> None:
        self._ap_sb_frac = (float(first), float(last))
        self._ap_sb_draw()

    def _ap_sb_draw(self) -> None:
        c = getattr(self, "_ap_sb", None)
        if c is None or not c.winfo_exists():
            return
        c.delete("all")
        first, last = getattr(self, "_ap_sb_frac", (0.0, 1.0))
        H, w = c.winfo_height(), c.winfo_width()
        if H < 20 or w < 4:
            return
        span = max(0.0, last - first)
        if span >= 0.999:            # konten muat semua: tanpa thumb
            self._ap_sb_geo = (H, 0, 0)
            return
        th = max(int(28 * SCALE), int(H * span))
        travel = H - th
        top = (first / max(1e-6, 1.0 - span)) * travel if travel > 0 else 0.0
        self._oval_rect(c, 2, top, w - 2, top + th, (w - 4) / 2,
                        fill="#2E2E42", outline="")
        self._ap_sb_geo = (H, th, travel)

    def _ap_sb_press(self, event: tk.Event) -> None:
        _H, th, travel = self._ap_sb_geo
        if travel <= 0:
            return
        first, last = getattr(self, "_ap_sb_frac", (0.0, 1.0))
        span = max(1e-6, last - first)
        top0 = (first / max(1e-6, 1.0 - span)) * travel
        if top0 <= event.y <= top0 + th:
            self._ap_sb_off = event.y - top0
            return
        # klik track: lompatkan posisi ke kursor
        self._ap_sb_off = th / 2
        y = max(0.0, min(float(travel), event.y - th / 2))
        self.canvas.yview_moveto((y / max(1e-6, travel)) *
                                 max(1e-6, 1.0 - span))

    def _ap_sb_drag(self, event: tk.Event) -> None:
        _H, th, travel = self._ap_sb_geo
        if travel <= 0:
            return
        first, last = getattr(self, "_ap_sb_frac", (0.0, 1.0))
        span = max(1e-6, last - first)
        y = max(0.0, min(float(travel),
                         event.y - getattr(self, "_ap_sb_off", 0)))
        self.canvas.yview_moveto((y / travel) * max(1e-6, 1.0 - span))

    def _pil_photo(self, path: Path, width: int):
        """Resize PNG sekali lalu PhotoImage (None kalau gagal)."""
        try:
            from PIL import Image, ImageTk

            im = Image.open(path).convert("RGBA")
            if im.width != width:
                im = im.resize((width, int(im.height * width / im.width)),
                               Image.LANCZOS)
            return ImageTk.PhotoImage(im)
        except Exception:
            return None

    def _t_avatar(self) -> Path:
        """Foto profil sesuai tema (fallback ke cat.png kalau file hilang)."""
        p = THEME.get("avatar") or ""
        path = Path(p) if p else CAT_PATH
        if not path.exists():
            path = CAT_PATH
        return path

    def _t_idle(self) -> Path:
        """Idle GIF overlay sesuai tema (fallback ke iron_cat_idle.gif)."""
        p = THEME.get("idle") or ""
        path = Path(p) if p else GIF_PATH
        if not path.exists():
            path = GIF_PATH
        return path

    def _avatar(self, px: int):
        """Foto profil dipotong lingkaran (di-cache per jalur + ukuran)."""
        path = self._t_avatar()
        key = (str(path), px)
        if key in self._ap_imgs:
            return self._ap_imgs[key]
        try:
            from PIL import Image, ImageDraw, ImageTk

            im = Image.open(path).convert("RGBA").resize(
                (px, px), Image.LANCZOS)
            mask = Image.new("L", (px, px), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, px - 1, px - 1), fill=255)
            im.putalpha(mask)
            photo = ImageTk.PhotoImage(im)
            self._ap_imgs[key] = photo
            return photo
        except Exception:
            return None

    # ---------------- bubble skin aplikasi ---------------------------- #
    def _say_app(self, text: str, me: bool, placeholder: bool = False):
        S = SCALE
        fw = self.canvas.winfo_width()
        if fw < 60:
            fw = max(80, self._cur_w - int(40 * S))
        font = self.font_app
        maxw = max(int(180 * S), min(fw - int(120 * S), int(560 * S)))
        lines = self._wrap(text, maxw, font)
        tw = max(font.measure(ln) for ln in lines)
        lh = font.metrics("linespace")
        pad_x, pad_y = int(16 * S), int(11 * S)
        time_h = int(16 * S)
        bw = tw + 2 * pad_x
        bh = lh * len(lines) + pad_y + time_h
        r = int(14 * S)

        row = tk.Frame(self.feed, bg=AP_CHAT)
        c = tk.Canvas(row, width=bw, height=bh, bg=AP_CHAT,
                      highlightthickness=0)
        fill = AP_ME if me else AP_BOT
        self._oval_rect(c, 0, 0, bw, bh, r, fill=fill, outline="")
        c.create_text(pad_x, pad_y // 2, text="\n".join(lines), font=font,
                      fill=AP_TXT, width=bw - 2 * pad_x, anchor="nw",
                      justify=tk.LEFT)
        stamp = time.strftime("%H:%M")
        c.create_text(bw - int(10 * S), bh - int(6 * S), text=stamp,
                      anchor="se", font=("Segoe UI", int(7 * S)),
                      fill="#B9B9CB" if me else AP_TIME)

        av_size = int(38 * S)
        av = tk.Canvas(row, width=av_size, height=av_size, bg=AP_CHAT,
                       highlightthickness=0)
        if me:
            # avatar user: lingkaran abu + sosok orang
            av.create_oval(1, 1, av_size - 1, av_size - 1, fill="#3D3D50",
                           outline="")
            cx, cy = av_size / 2, av_size / 2
            av.create_oval(cx - 6, cy - 11, cx + 6, cy + 1, fill="#9A9AB0",
                           outline="")
            av.create_arc(cx - 10, cy, cx + 10, cy + 22, start=180,
                          extent=180, fill="#9A9AB0", outline="",
                          style=tk.PIESLICE)
        else:
            photo = self._avatar(av_size)
            if photo is not None:
                av.create_image(av_size / 2, av_size / 2, image=photo)
            else:
                av.create_oval(1, 1, av_size - 1, av_size - 1,
                               fill=ACCENT, outline="")

        row.pack(fill=tk.X, pady=int(5 * S), padx=int(10 * S))
        if me:
            c.pack(side=tk.RIGHT, padx=(int(10 * S), 0))
            av.pack(side=tk.RIGHT, padx=(0, int(4 * S)))
        else:
            av.pack(side=tk.LEFT, padx=(0, int(10 * S)))
            c.pack(side=tk.LEFT)
        self.canvas.update_idletasks()
        self.canvas.yview_moveto(1.0)
        if placeholder:
            self._placeholder = row
        return c

    # ---------------- utility gambar/teks ----------------------------- #
    @staticmethod
    def _oval_rect(c: tk.Canvas, x1: float, y1: float, x2: float,
                   y2: float, r: float, **kw) -> int:
        """Persegi rounded (oval kalau r = tinggi/2) via polygon halus."""
        r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
               x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return c.create_polygon(pts, smooth=True, **kw)

    @staticmethod
    def _wrap(text: str, maxw: int, font: tkfont.Font) -> list[str]:
        lines: list[str] = []
        for para in text.split("\n"):
            cur = ""
            for word in para.split():
                trial = f"{cur} {word}".strip()
                if not cur or font.measure(trial) <= maxw:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
            lines.append(cur)
        return lines or [""]

    def _width(self) -> int:
        w = self.winfo_width()
        return w if w > 60 else self._cur_w

    def say(self, text: str, me: bool, placeholder: bool = False) -> object:
        if self.skin == "kucing":
            if placeholder:
                self._k_pending = True
                self._k_redraw()
                return _KItem(self._k_clear_pending)
            # jawaban/balasan datang -> gelembung "mikir…" ikut hilang
            self._k_pending = False
            self._k_redraw()
            return _KItem(lambda: None)

        if self.skin == "aplikasi":
            return self._say_app(text, me, placeholder)

        # skin komik
        fw = self.canvas.winfo_width()
        if fw < 60:
            fw = max(80, self._width() - int(26 * SCALE))
        font = self.font_big if self._big else self.font
        pad, vpad = int(20 * SCALE), int(12 * SCALE)
        marg, tail = int(4 * SCALE), int(9 * SCALE)
        maxw = max(int(70 * SCALE), fw - int(30 * SCALE))
        lines = self._wrap(text, maxw, font)
        tw = max(font.measure(ln) for ln in lines)
        lh = font.metrics("linespace")
        bw = tw + pad
        bh = lh * len(lines) + vpad
        row = tk.Frame(self.feed, bg=BG)
        c = tk.Canvas(row, width=bw + int(8 * SCALE),
                      height=bh + int(6 * SCALE) + tail,
                      bg=BG, highlightthickness=0)
        x1, y1 = marg, int(2 * SCALE)
        x2, y2 = x1 + bw, y1 + bh
        fill = USER_BG if me else BOT_BG
        fg = USER_FG if me else BOT_FG
        r = bh / 2 if len(lines) <= 2 else int(16 * SCALE)

        if me:
            c.create_polygon(x2 - int(30 * SCALE), y2 - int(4 * SCALE),
                             x2 - int(12 * SCALE), y2 + tail,
                             x2 - int(6 * SCALE), y2 - int(4 * SCALE),
                             fill=fill, outline=OUTLINE, width=1.4,
                             smooth=True)
        else:
            c.create_polygon(x1 + int(6 * SCALE), y2 - int(4 * SCALE),
                             x1 + int(12 * SCALE), y2 + tail,
                             x1 + int(30 * SCALE), y2 - int(4 * SCALE),
                             fill=fill, outline=OUTLINE, width=1.4,
                             smooth=True)
        self._oval_rect(c, x1, y1, x2, y2, r, fill=fill, outline=OUTLINE,
                        width=1.4)
        c.create_text((x1 + x2) / 2, (y1 + y2) / 2, text="\n".join(lines),
                      font=font, fill=fg, width=bw - 8,
                      justify=tk.CENTER if len(lines) <= 2 else tk.LEFT)

        row.pack(fill=tk.X, pady=1)
        c.pack(side=tk.RIGHT if me else tk.LEFT, padx=3)
        self.canvas.update_idletasks()
        self.canvas.yview_moveto(1.0)
        if placeholder:
            self._placeholder = row
        return c

    def _k_clear_pending(self) -> None:
        self._k_pending = False
        self._k_redraw()

    # -- placeholder kolom input (skin kucing & aplikasi) -------------- #
    def _ph_in(self, _e=None) -> None:
        cur = self.entry.get()
        if cur == INPUT_PH or cur.strip() == INPUT_PH:
            self.entry.delete(0, tk.END)
            self.entry.configure(fg=self._ph_fg)

    def _ph_click(self, _e=None) -> None:
        """Klik area pill (termasuk sela kanan-kiri teks) = fokus kolom
        + mulai nulis baru — jadi placeholder tak pernah nempel."""
        try:
            self.entry.focus_set()
        except Exception:
            return
        self._ph_in()

    def _ph_out(self, _e=None) -> None:
        if not self.entry.get().strip():
            self.entry.delete(0, tk.END)   # buang spasi sisa dulu, baru
            self.entry.insert(0, INPUT_PH)  # pasang placeholder persis
            self.entry.configure(fg=self._ph_grey)

    # -- aksi ---------------------------------------------------------- #
    def toggle(self) -> None:
        self._big = not self._big
        self._cur_geo = self._big_geo if self._big else self._small_geo
        self.geometry(self._cur_geo)
        self._cur_w = BIG_W if self._big else self._small_w
        self.update_idletasks()
        self._redraw()
        self._later(60, self._redraw)
        self._later(500, self._ensure_onscreen)

    def _open_full(self) -> None:
        """Dari overlay: buka jendela aplikasi penuh (tema mockup gambar 2)."""
        self.set_skin("aplikasi")

    def _on_configure(self, event: tk.Event) -> None:
        """Jendela di-drag/diubah ukuran -> bubble di-wrap ulang (debounce)."""
        if self.skin not in ("komik", "aplikasi") or event.widget is not self:
            return
        if event.width == self._last_rw:
            return
        self._last_rw = event.width
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(250, self._redraw)

    def _redraw(self) -> None:
        if self.skin not in ("komik", "aplikasi") or \
                not hasattr(self, "feed"):
            return
        self._resize_job = None
        self._last_rw = self._width()
        msgs = list(self._msgs)
        for child in list(self.feed.winfo_children()):
            child.destroy()
        self._placeholder = None
        for text, me in msgs:
            self.say(text, me)

    def _ensure_onscreen(self) -> None:
        """Kalau Windows menggeser jendela keluar layar, taruh kembali."""
        sw = ctypes.windll.user32.GetSystemMetrics(0)
        sh = ctypes.windll.user32.GetSystemMetrics(1)
        x, y = self.winfo_rootx(), self.winfo_rooty()
        w, h = self.winfo_width(), self.winfo_height()
        if x < 0 or y < 0 or x + w > sw or y + h > sh:
            self.geometry(self._cur_geo)

    def open_tele(self) -> None:
        webbrowser.open("https://t.me/LifeOSAsistenBot")

    def withdraw_btn(self) -> None:
        """Sembunyikan jendela (proses tetap hidup -> bisa dipanggil lagi
        lewat ikon tray atau Ctrl+Alt+K)."""
        self.withdraw()

    # -- tutup / minimize: expand <-> kucing --------------------------- #
    def _on_close(self) -> None:
        """Tombol ✕ title bar Windows (WM_DELETE_WINDOW).

        Dari jendela expand: jangan lenyap — kembali ke overlay kucing.
        Dari kucing: sembunyikan (keluar total ada di menu tray).
        """
        if self.skin == "aplikasi":
            self.set_skin("kucing")
        else:
            self.withdraw_btn()

    def _on_unmap(self, event: tk.Event) -> None:
        """Tombol − (minimize) di jendela expand -> kembali ke kucing.

        Tanpa ini jendela mengecil ke taskbar dan asisten seolah hilang.
        dipanggil juga saat anak widget dibongkar, jadi disaring: hanya
        jendela sendiri, skin expand, dan state benar-benar 'iconic'.
        """
        if event.widget is not self or self._dead or self._min_guard:
            return
        if self.skin != "aplikasi":
            return
        try:
            if self.state() != "iconic":
                return
        except Exception:
            return
        self._min_guard = True

        def go() -> None:
            try:
                if not self._dead:
                    self.set_skin("kucing")   # set_skin() juga deiconify
            finally:
                self._min_guard = False

        self.after(30, go)

    def show_lifeos(self) -> None:
        """Panggil kembali asisten (hotkey Ctrl+Alt+K / ikon tray)."""
        if self._dead:
            return
        try:
            self.deiconify()
        except Exception:
            return
        if self.skin == "kucing":
            try:
                self.attributes("-topmost", True)
            except Exception:
                pass
        try:
            self.lift()
        except Exception:
            return
        self._ensure_onscreen()

    def quit_app(self) -> None:
        """Keluar TOTAL — hanya lewat menu tray (jendela sering tak ada)."""
        self._stop_tray()
        self.destroy()

    # -- hotkey global: Ctrl+Alt+K ------------------------------------- #
    @staticmethod
    def _combo_pressed() -> bool:
        """Ctrl+Alt+K sedang ditekan? GetAsyncKeyState murah (~µs)."""
        try:
            u32 = ctypes.windll.user32
            k = u32.GetAsyncKeyState(0x4B) & 0x8000       # K
            ctrl = (u32.GetAsyncKeyState(0x11) & 0x8000) or \
                   (u32.GetAsyncKeyState(0xA2) & 0x8000)   # Ctrl L/R
            alt = (u32.GetAsyncKeyState(0x12) & 0x8000) or \
                  (u32.GetAsyncKeyState(0xA5) & 0x8000)    # Alt L/R
            return bool(k and ctrl and alt)
        except Exception:
            return False

    def _hk_scan(self, hit: bool) -> None:
        """Satu kali cek hotkey — edge-triggered, satu tean = satu aksi."""
        if hit and self._hk_armed:
            self._hk_armed = False
            self._act_q.put("show")
        elif not hit:
            self._hk_armed = True

    def _hk_loop(self) -> None:
        """FALLBACK: poll hotkey tiap 50ms (dipakai kalau RegisterHotKey
        gagal — mis. kombinasi sudah dipakai aplikasi lain)."""
        while not self._dead:
            try:
                self._hk_scan(self._combo_pressed())
            except Exception:
                pass
            time.sleep(0.05)

    def _hk_register(self) -> bool:
        """Jalur UTAMA: RegisterHotKey(Ctrl+Alt+K) di thread sendiri.

        Kenapa bukan polling: GetAsyncKeyState ternyata tidak melihat
        status tombol di mesin ini (diuji: 256 kunci disampel 3 detik tak
        satu pun terbaca, injeksi pun lolos). RegisterHotKey disampaikan
        sistem sebagai WM_HOTKEY ke jendela kita — nol CPU, tak pernah
        meleset walau tombol ditekan sebentar.

        Jendela tersembunyi sengaja ATAS (top-level), bukan message-only,
        supaya bisa diperiksa dari proses lain (EnumWindows by class) untuk
        membuktikan hotkey benar-benar terdaftar.
        """
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        # restype + argtypes WAJIB: default c_int memotong pointer di x64,
        # dan tanpa argtypes str Python dikirim sebagai char* padahal API-nya
        # Wide -> nama kelas salah kapital & CreateWindowExW gagal (1407).
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.DefWindowProcW.argtypes = [wintypes.HWND, ctypes.c_uint,
                                          wintypes.WPARAM, wintypes.LPARAM]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
            wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE,
            ctypes.c_void_p]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int,
                                          ctypes.c_uint, ctypes.c_uint]
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.GetMessageW.restype = ctypes.c_int
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG),
                                       wintypes.HWND, ctypes.c_uint,
                                       ctypes.c_uint]
        user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.restype = ctypes.c_ssize_t
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
        MOD_ALT, MOD_CTRL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
        VK_K = 0x4B
        HK_ID = 0x4C4F           # 'LO'
        CLS = "LifeOSHotkeyWnd"

        WNDPROC = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, ctypes.c_uint,
            wintypes.WPARAM, wintypes.LPARAM)

        @WNDPROC
        def wndproc(hwnd, msg, wp, lp):
            try:
                if msg == WM_HOTKEY:
                    self._act_q.put("show")
                    return 0
            except Exception:
                pass
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        class WNDCLASS(ctypes.Structure):
            _fields_ = [("style", ctypes.c_uint),
                        ("lpfnWndProc", WNDPROC),
                        ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int),
                        ("hInstance", wintypes.HINSTANCE),
                        ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE),   # wintypes tak punya HCURSOR
                        ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR),
                        ("lpszClassName", wintypes.LPCWSTR)]

        hinst = kernel32.GetModuleHandleW(None)
        # jaga referensi: ctypes menyimpan callback di dalam struct
        self._hk_wc = WNDCLASS(0, wndproc, 0, 0, hinst, None, None, None,
                               None, CLS)
        user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
        user32.RegisterClassW.restype = wintypes.ATOM
        if not user32.RegisterClassW(ctypes.byref(self._hk_wc)):
            if kernel32.GetLastError() != 1410:      # 1410 = class sudah ada
                return False
        hwnd = user32.CreateWindowExW(
            0x0080, CLS, "LifeOS Hotkey", 0,          # WS_EX_TOOLWINDOW
            0, 0, 0, 0, None, None, hinst, None)
        if not hwnd:
            return False
        self._hk_tid = kernel32.GetCurrentThreadId()   # sebelum hwnd: destroy()
        self._hk_hwnd = hwnd                            # bisa membacanya kapan saja
        if not user32.RegisterHotKey(hwnd, HK_ID,
                                     MOD_ALT | MOD_CTRL | MOD_NOREPEAT, VK_K):
            user32.DestroyWindow(hwnd)
            self._hk_hwnd = None
            self._hk_tid = None
            return False

        msg = wintypes.MSG()
        while not self._dead:
            n = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if n <= 0:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        try:
            user32.UnregisterHotKey(hwnd, HK_ID)
            user32.DestroyWindow(hwnd)
        except Exception:
            pass
        self._hk_hwnd = None
        self._hk_tid = None
        return True

    def _hk_run(self) -> None:
        """Entry thread hotkey: RegisterHotKey dulu, kalau gagal polling."""
        try:
            if self._hk_register():
                return
        except Exception as exc:
            print(f"[hotkey] RegisterHotKey gagal ({exc}) -> polling")
        else:
            print("[hotkey] tak bisa daftar (jendela/kombinasi) -> polling")
        self._hk_loop()

    # -- ikon tray (pystray) ------------------------------------------- #
    @staticmethod
    def _tray_image():
        """Ikon tray kecil digambar program (tanpa file PNG tambahan)."""
        from PIL import Image, ImageDraw

        n = 64
        img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((2, 2, n - 3, n - 3), radius=16, fill="#E8562A")
        d.ellipse((14, 18, 28, 34), fill="#141415")       # mata kiri
        d.ellipse((36, 18, 50, 34), fill="#141415")       # mata kanan
        d.polygon([(32, 36), (24, 46), (40, 46)], fill="#141415")   # hidung
        d.line([(8, 8), (18, 2)], fill="#141415", width=5)          # telinga
        d.line([(56, 8), (46, 2)], fill="#141415", width=5)
        return img

    def _tray_start(self) -> None:
        """Ikon tray supaya asisten tetap bisa dipanggil walau jendela
        disembunyikan. Pystray opsional: kalau belum terpasang, hotkey saja."""
        try:
            import pystray
        except Exception as exc:
            print(f"[tray] pystray tidak tersedia ({exc}) — pakai Ctrl+Alt+K")
            return
        menu = pystray.Menu(
            pystray.MenuItem("Buka LifeOS",
                             lambda: self._act_q.put("show"), default=True),
            pystray.MenuItem("Overlay kucing",
                             lambda: self._act_q.put("kucing")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Keluar", lambda: self._act_q.put("quit")),
        )
        try:
            self._tray = pystray.Icon("lifeos", self._tray_image(),
                                      "LifeOS", menu)
            threading.Thread(target=self._tray.run, daemon=True).start()
        except Exception as exc:
            print("[tray] gagal start:", exc)
            self._tray = None

    def _stop_tray(self) -> None:
        ic = getattr(self, "_tray", None)
        if ic is not None:
            try:
                ic.stop()
            except Exception:
                pass
            self._tray = None

    # -- chat ---------------------------------------------------------- #
    def ask(self) -> None:
        text = self.entry.get().strip()
        if text.startswith(INPUT_PH):     # jaring pengaman: placeholder tak
            text = text[len(INPUT_PH):].strip()   # boleh ikut terkirim
        if not text or text == INPUT_PH:
            return
        self.entry.delete(0, tk.END)
        if self.skin in ("kucing", "aplikasi"):
            # kalau kolom masih fokus (habis Enter), biarkan KOSONG — jangan
            # pasang placeholder. Placeholder sambil fokus membuat klik
            # berikutnya tak menghapus (bug: ketikan menyambung placeholder)
            try:
                blurred = str(self.entry.focus_get() or "") != str(self.entry)
            except Exception:
                blurred = True
            if blurred:
                self._ph_out()
            else:
                self.entry.configure(fg=self._ph_fg)
        payload = text
        attach = getattr(self, "_ap_attach", None)
        if attach:
            # isi file teks ikut dikirim ke brain; bubble tetap ringkas
            name = Path(attach).name
            snip = _file_snippet(Path(attach))
            payload = (f"{text}\n\n[LAMPIRAN: {name}]\n"
                       f"{snip or ('(file tidak terbaca sebagai teks: '
                                  f'{attach})')}")
            self._ap_clear_attach()
            text = f"{text}\n📎 {name}"
        self._msgs.append((text, True))
        self.say(text, me=True)
        self.say(PLACEHOLDER, me=False, placeholder=True)
        threading.Thread(target=self._work, args=(payload,), daemon=True).start()

    def _work(self, text: str) -> None:
        try:
            answer = brain.chat(text)
        except Exception as exc:
            answer = f"Ganggu sesaat ({exc}). Coba lagi ya."
        self._q.put(answer)

    def _pump(self) -> None:
        try:
            while True:
                answer = self._q.get_nowait()
                if self._placeholder is not None:
                    self._placeholder.destroy()
                    self._placeholder = None
                self._msgs.append((answer, False))
                self.say(answer, me=False)
        except queue.Empty:
            pass
        # aksi dari luar thread: ikon tray & hotkey global (Ctrl+Alt+K)
        try:
            while True:
                act = self._act_q.get_nowait()
                if act == "show":
                    self.show_lifeos()
                elif act == "kucing":
                    if self.skin != "kucing":
                        self.set_skin("kucing")
                    self.show_lifeos()
                elif act == "quit":
                    self.quit_app()
                    return
        except queue.Empty:
            pass
        if self._dead:
            return
        # overlay kucing: pastikan tetap paling atas (aplikasi lain bisa
        # mencuri WS_EX_TOPMOST) — dicek tiap ~3 detik saja, murah
        self._tm_tick = getattr(self, "_tm_tick", 0) + 1
        if self.skin == "kucing" and not self._dead and \
                self._tm_tick % 30 == 0:
            try:
                if not self.attributes("-topmost"):
                    self.attributes("-topmost", True)
            except Exception:
                pass
        self._later(100, self._pump)


if __name__ == "__main__":
    import traceback

    try:
        _app = Assistant()
        # ikon tray + hotkey global: jalan setelah jendela siap, dan TIDAK di
        # __init__ supaya suite verifikasi (yang membangun Assistant) tak
        # menyalakan thread/pystray tiap kali.
        _app._tray_start()
        threading.Thread(target=_app._hk_run, daemon=True).start()
        _app.mainloop()
    except SystemExit:
        raise
    except BaseException:
        _err = traceback.format_exc()
        log_crash(_err)                    # jejak permanen
        sys.stderr.write(_err)             # tetap terlihat bila ada console
        raise
