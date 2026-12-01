"""Setup wizard LifeOS — kesan pertama untuk pengguna baru.

Pengguna yang klik 2x ``lifeos.exe`` (atau ``LifeOS.command`` / ``.desktop``)
tanpa argumen mendarat di sini bila ``app.setup_done`` belum diset:

    Selamat datang (Asya pixel) -> Obsidian (opsional, bisa LEWATI) ->
    Telegram (default LEWATI) -> Tutorial -> Selesai.

Aturan:
  * Tanpa tkinter (Linux/macOS tanpa python3-tk, atau ``--terminal``):
    wizard teks dengan alur yang sama di console.
  * Obsidian TIDAK PERNAH wajib. Default = pakai (disarankan), tapi user
    bisa pilih "Lewati" — LifeOS tetap jalan penuh memakai folder internal
    di ``~/.lifeos/vault``. Bila user pilih pakai, wizard yang buatkan
    folder + struktur + contoh catatan otomatis (Windows/macOS/Linux sama).
  * Telegram TIDAK PERNAH wajib. Default = lewati; aplikasi penuh tanpa bot.
  * Data selalu milik mesin ini (vault + ``~/.lifeos`` user bersangkutan) —
    tidak ada yang bergabung ke siapa pun.
  * Logika murni (``setup_state`` / ``apply_setup``) bebas Tk supaya bisa
    diuji headless; ``lifeos setup --check`` hanya melapor (exit 0).
"""

from __future__ import annotations

import os
import shutil
import sys
import webbrowser
from pathlib import Path
from urllib.parse import quote as _urlquote

from core.compat import IS_FROZEN
from core.config import config
from core.log import get_logger

log = get_logger("lifeos.setup")

OBSIDIAN_DOWNLOAD = "https://obsidian.md/download"

TUTORIAL = [
    ("Ringkasan", "Hari ini dalam satu layar: agent, repo, tugas, insight.",
     "today", "Lihat angka, lalu tekan Pindai ulang bila baru install."),
    ("Catat", "Tulis ide / tempel link (Ctrl+Enter). Tempel gambar "
     "(Ctrl+V) atau seret file — otomatis masuk Obsidian.",
     "capture", "Coba tempel satu screenshot ke zona titik-titik."),
    ("Tugas", "Pengingat bahasa Indonesia: 'besok jam 9', "
     "'setiap tanggal 25'. Klik ✓ bila selesai.", "tasks",
     "Buat satu tugas 'Coba LifeOS'."),
    ("Aktivitas", "Kegiatan laptop per aplikasi + judul jendela, "
     "dicatat daemon otomatis.", "activity",
     "Biarkan daemon jalan 10 menit, grafik terisi sendiri."),
    ("Sistem", "Kapasitas disk, status Telegram, tombol pesan tes.",
     "system", "Tes Telegram dari sini bila nanti di-setup."),
]

SHORTCUTS = [
    ("Ctrl+Enter", "simpan insight (panel Catat)"),
    ("Ctrl+V", "tempel gambar ke Catat / chat asisten"),
    ("Ctrl+Alt+K", "tampil/sembunyi asisten (Windows; POSIX butuh pynput)"),
    ("Enter", "kirim chat asisten"),
]


def shortcuts() -> list[tuple[str, str]]:
    """Daftar shortcut yang jujur untuk build yang sedang berjalan.

    ``lifeos.exe`` sengaja tidak membawa ``desk/assistant.py`` (Pillow/pystray
    dikecualikan, lihat install/build-exe.ps1). Menjanjikan Ctrl+Alt+K di
    layar pengguna yang cuma punya exe membuat mereka mencari kucing yang
    tak pernah ada di instalasinya — jadi ganti dengan asal-usulnya.
    """
    if not IS_FROZEN:
        return SHORTCUTS
    return [
        (k, ("tak ada di build exe — asisten desktop butuh `Source code (zip)` "
             "+ Python (install\\install.ps1)" if k == "Ctrl+Alt+K" else v))
        for k, v in SHORTCUTS
    ]


# ------------------------------------------------- obsidian (opsional) --- #
def detect_obsidian() -> tuple[bool, str]:
    """Cek apakah aplikasi Obsidian terpasang. Kembalikan (ya, detail).

    Murni deteksi lokal, tanpa efek samping, jalan di Windows/macOS/Linux.
    """
    found = shutil.which("obsidian")
    if found:
        return True, found
    cands: list[Path] = []
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        cands = [Path(local) / "Obsidian" / "Obsidian.exe",
                 Path(pf) / "Obsidian" / "Obsidian.exe",
                 Path(pf86) / "Obsidian" / "Obsidian.exe"]
    elif sys.platform == "darwin":
        cands = [Path("/Applications/Obsidian.app"),
                 Path.home() / "Applications" / "Obsidian.app"]
    else:
        cands = [Path("/usr/bin/obsidian"),
                 Path("/snap/bin/obsidian"),
                 Path.home() / ".local" / "bin" / "obsidian"]
    for cand in cands:
        try:
            if cand.exists():
                return True, str(cand)
        except OSError:
            continue
    return False, ""


def internal_vault() -> Path:
    """Folder data internal bila user melewati Obsidian."""
    return Path(config.home) / "vault"


def default_obsidian_vault() -> Path:
    """Saran folder vault Obsidian (belum tentu ada — wizard yang buatkan)."""
    try:
        cur = Path(config.vault)
        if cur and str(cur) != str(internal_vault()):
            return cur
    except (OSError, TypeError):
        pass
    if sys.platform == "win32":
        legacy = Path(r"D:\ObsidianVault")
        try:
            if legacy.is_dir() or not Path.home().joinpath(
                    "ObsidianVault").exists():
                # Mesin Windows lama memakai D:\ObsidianVault; mesin baru
                # tanpa drive D akan jatuh ke ~/ObsidianVault di bawah.
                if legacy.drive and Path(legacy.drive).exists():
                    return legacy
        except OSError:
            pass
    return Path.home() / "ObsidianVault"


def ensure_vault_structure(target: Path) -> Path:
    """Buatkan folder + struktur + contoh catatan. Idempoten, semua OS."""
    from core.vault import Vault

    target = Path(target).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    Vault(target).ensure()
    readme = target / "Selamat datang.md"
    try:
        if not readme.exists() and not any(target.glob("*.md")):
            readme.write_text(
                "# Selamat datang di LifeOS\n\n"
                "Vault ini dibuat otomatis oleh wizard setup.\n\n"
                "Buka folder ini sebagai vault di Obsidian "
                "(Open folder as vault), lalu kembali ke LifeOS.\n",
                encoding="utf-8",
            )
    except OSError:
        pass
    return target


def open_folder(path: str | Path) -> bool:
    """Buka folder di file manager bawaan OS. True bila perintah terkirim."""
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
            return True
        import subprocess

        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except (OSError, AttributeError, RuntimeError):
        return False


def open_obsidian_download() -> bool:
    """Buka halaman unduh Obsidian di browser. True bila terkirim."""
    try:
        return bool(webbrowser.open(OBSIDIAN_DOWNLOAD))
    except (webbrowser.Error, OSError):
        return False


def try_open_in_obsidian(path: str | Path) -> bool:
    """Coba buka vault di aplikasi Obsidian via URI. Gagal = False (aman)."""
    try:
        return bool(webbrowser.open(
            "obsidian://open?path=" + _urlquote(str(path))))
    except (webbrowser.Error, OSError):
        return False


# ---------------------------------------------------------------- logika --- #
def setup_state() -> dict:
    """Kondisi setup saat ini. Murni, tanpa efek samping, tanpa Tk."""
    from notify.telegram import get_bot

    vault = Path(config.vault)
    installed, detail = detect_obsidian()
    return {
        "setup_done": bool(config.get("app.setup_done", False)),
        "use_obsidian": bool(config.get("vault.use_obsidian", True)),
        "obsidian_installed": installed,
        "obsidian_path": detail,
        "vault": str(vault),
        "vault_exists": vault.is_dir(),
        "internal_vault": str(internal_vault()),
        "telegram": get_bot().configured,
        "home": str(config.home),
        "version": str(config.get("app.version", "?")),
    }


def apply_setup(vault_path: str = "", use_telegram: bool = False,
                token: str = "", chat: str = "",
                use_obsidian: bool = True) -> dict:
    """Tulis pilihan user. Dipakai GUI maupun terminal. Kembalikan laporan."""
    from core.vault import Vault
    import core.vault as _vault_mod

    report: dict = {"vault": "", "telegram": "dilewati",
                    "obsidian": "dipakai" if use_obsidian else "dilewati",
                    "errors": []}
    if use_obsidian:
        target = Path(vault_path or "").expanduser() or default_obsidian_vault()
    else:
        target = internal_vault()
    try:
        config.set("vault.use_obsidian", bool(use_obsidian))
        config.set("paths.vault", str(target))
        config.ensure_dirs()
        Vault(target).ensure()
        try:
            if _vault_mod._vault is None:
                _vault_mod._vault = Vault(target)
            else:
                _vault_mod._vault.root = target
        except (AttributeError, OSError):
            pass
        ensure_vault_structure(target)
        report["vault"] = str(target)
    except OSError as exc:
        report["errors"].append(f"vault: {exc}")
    if use_telegram:
        if not (token.strip() and chat.strip()):
            report["errors"].append("telegram: token/chat kosong")
        else:
            config.set_secret("TELEGRAM_BOT_TOKEN", token.strip())
            config.set_secret("TELEGRAM_CHAT_ID", chat.strip())
            config.set("notify.telegram_enabled", True)
            report["telegram"] = "aktif"
    else:
        config.set("notify.telegram_enabled", False)
    if not report["errors"]:
        config.set("app.setup_done", True)
    config.save()
    log.info("setup: obsidian=%s vault=%s telegram=%s",
             report["obsidian"], report["vault"], report["telegram"])
    return report


def test_telegram(token: str, chat: str) -> str:
    """Cek token ke API Telegram tanpa menyimpan. Kembalikan '@user'."""
    from notify.telegram import TelegramBot

    bot = TelegramBot(token=token.strip(), chat_id=chat.strip())
    me = bot.get_me()
    return "@" + str(me.get("username") or me.get("id"))


# --------------------------------------------------------------- terminal --- #
def run_terminal() -> int:
    """Wizard teks (fallback bila Tk tak ada). Return 0 bila selesai."""
    print()
    print("  LifeOS setup — 3 langkah, 2 menit")
    print("  Data hanya di laptop ini, tidak bergabung ke siapa pun.")
    print()
    st = setup_state()
    if st["obsidian_installed"]:
        print(f"  Obsidian terpasang ({st['obsidian_path']}).")
    else:
        print("  Obsidian belum terdeteksi — tidak masalah, bisa dipasang")
        print(f"  nanti dari {OBSIDIAN_DOWNLOAD}")
    print("  Mau pakai Obsidian? (disarankan Ya — catatan bisa dibuka di")
    print("  aplikasi Obsidian; Lewati = LifeOS pakai folder internal saja)")
    ans = input("  Pakai Obsidian? [Ya/lewati]: ").strip().lower()
    use_obs = ans not in ("t", "tidak", "no", "n", "lewati", "skip", "l")
    vault = ""
    if use_obs:
        default = st["vault"] if st["use_obsidian"] else str(
            default_obsidian_vault())
        vault = input(f"  Folder vault Obsidian [{default}]: ").strip() or default
        print("  Folder + struktur + contoh catatan akan dibuatkan otomatis.")
        if not st["obsidian_installed"]:
            dl = input("  Buka halaman unduh Obsidian sekarang? [y/N]: "
                       ).strip().lower()
            if dl in ("y", "ya", "yes"):
                open_obsidian_download()
    else:
        print("  Obsidian dilewati — LifeOS pakai folder internal:")
        print(f"  {st['internal_vault']} (dibuatkan otomatis).")
    print()
    print("  Telegram? (opsional — aplikasi penuh tanpanya)")
    tele = input("  Setup Telegram sekarang? [Lewati]: ").strip().lower()
    token = chat = ""
    use_tele = tele in ("y", "ya", "s", "setup", "ya!".strip("!"), "yes")
    if use_tele:
        token = input("  Token bot (dari @BotFather): ").strip()
        chat = input("  Chat ID kamu: ").strip()
        try:
            print(f"  Bot terhubung: {test_telegram(token, chat)}")
        except Exception as exc:
            print(f"  Tes gagal ({exc}) — Telegram dilewati, bisa setup nanti.")
            use_tele, token, chat = False, "", ""
    print()
    print("  Tutorial singkat:")
    for title, desc, _hash, tip in TUTORIAL:
        print(f"    {title}: {desc} -> {tip}")
    print("  Shortcut: " + ", ".join(f"{k} = {v}" for k, v in shortcuts()))
    print()
    rep = apply_setup(vault, use_tele, token, chat, use_obsidian=use_obs)
    if rep["errors"]:
        print("  Belum selesai:")
        for err in rep["errors"]:
            print(f"    - {err}")
        return 1
    print(f"  Selesai. Obsidian: {rep['obsidian']} | Vault: {rep['vault']} "
          f"| Telegram: {rep['telegram']}")
    if use_obs and not st["obsidian_installed"]:
        print("  Buka folder vault sebagai vault di Obsidian setelah install:")
        print(f"  {rep['vault']}")
    return 0


def run_check() -> int:
    """`lifeos setup --check`: laporkan status, selalu exit 0."""
    st = setup_state()
    obs = "dipakai" if st["use_obsidian"] else "dilewati"
    inst = ("terpasang" if st["obsidian_installed"]
            else "belum terdeteksi")
    print(f"  setup_done : {'ya' if st['setup_done'] else 'belum'}")
    print(f"  obsidian   : {obs} ({inst})")
    print(f"  vault      : {st['vault']} "
          f"({'ada' if st['vault_exists'] else 'belum ada'})")
    print(f"  telegram   : {'aktif' if st['telegram'] else 'belum setup'}")
    print(f"  home       : {st['home']}")
    return 0


# ------------------------------------------------------------------- GUI --- #
_preview = None


def ensure_preview_server():
    """Nyalakan dashboard sekali supaya tombol Buka pada tutorial hidup."""
    global _preview
    if _preview is not None:
        return _preview
    from core.server import serve

    host = str(config.get("server.host", "127.0.0.1"))
    port = int(config.get("server.port", 8130))
    _preview = serve(host, port)
    return _preview


def shutdown_preview() -> None:
    global _preview
    if _preview is not None:
        try:
            _preview.shutdown()
        except Exception:
            pass
        _preview = None


def _open_panel(panel_hash: str) -> None:
    try:
        httpd = ensure_preview_server()
        host, port = httpd.server_address[:2]
        webbrowser.open(f"http://{host}:{port}/#{panel_hash}")
    except Exception as exc:
        log.warn("gagal buka panel: %s", exc)


ASYA_MAP = [
    '...KK......KK...',
    '...KOK....KOK...',
    '...KOPK..KOPK...',
    '...KOOKKKKOOK...',
    '....KOOOOOOK....',
    '..KOOOOOOOOOOK..',
    '..KOOWWWWWWOOK..',
    '..KOEEWWWWEEOK..',
    '..KOOWWPPWWOOK..',
    '...KOWWWWWWOK...',
    '....KOOOOOOK....',
    '.....KOKKOK.....',
    '......KKKK......',
]
ASYA_PAL = {'K': '#2a2138', 'O': '#f5a524', 'W': '#fff4e0',
            'P': '#ff8fa3', 'E': '#2a2138'}


def _paint_asya(canvas, px: int = 12) -> None:
    canvas.delete("all")
    for y, row in enumerate(ASYA_MAP):
        for x, ch in enumerate(row):
            if ch == '.':
                continue
            canvas.create_rectangle(x * px, y * px, x * px + px, y * px + px,
                                    fill=ASYA_PAL[ch], outline="")


def run_gui() -> bool:
    """Wizard grafis. True bila user menekan Selesai (setup tersimpan)."""
    import tkinter as tk
    from tkinter import filedialog, messagebox

    BG, FG, ACC = "#14101d", "#f4efff", "#f5a524"
    root = tk.Tk()
    root.title("LifeOS Setup")
    root.geometry("680x560")
    root.configure(bg=BG)
    done = {"ok": False}
    _st0 = setup_state()
    data = {"vault": _st0["vault"],
            "use_obsidian": _st0.get("use_obsidian", True),
            "use_tele": False, "token": "", "chat": ""}

    title = tk.Label(root, text="", font=("Segoe UI", 15, "bold"),
                     bg=BG, fg=ACC)
    title.pack(pady=(14, 2))
    body = tk.Frame(root, bg=BG)
    body.pack(fill=tk.BOTH, expand=True, padx=22, pady=6)
    nav = tk.Frame(root, bg=BG)
    nav.pack(fill=tk.X, padx=22, pady=12)
    step = {"n": 0}

    def lbl(parent, text, **kw):
        kw.setdefault("bg", BG)
        kw.setdefault("fg", FG)
        kw.setdefault("font", ("Segoe UI", 10))
        kw.setdefault("wraplength", 620)
        kw.setdefault("justify", tk.LEFT)
        return tk.Label(parent, text=text, **kw)

    def clear():
        for w in body.winfo_children():
            w.destroy()

    # -- halaman ------------------------------------------------------ #
    def page_welcome():
        title.configure(text="Halo! Aku Asya 🐱")
        import tkinter as _tk  # noqa: F401 (menegaskan butuh Tk asli)
        c = _tk.Canvas(body, width=16 * 12, height=13 * 12, bg=BG,
                       highlightthickness=0)
        c.pack(pady=8)
        _paint_asya(c)
        lbl(body, "LifeOS menyatukan semua agent AI di laptop ini + pengingat, "
                  "logbook, dan catatan.\n\n5 langkah, sekitar 2 menit. "
                  "Obsidian opsional — bisa dilewati. "
                  "Data hanya di laptop ini — tidak bergabung ke siapa pun.").pack()

    def page_vault():
        title.configure(text="Langkah 2/5 — Obsidian (opsional)")
        lbl(body, "Mau pakai Obsidian? Kalau YA, LifeOS yang buatkan "
                  "semuanya: folder vault + struktur + contoh catatan, "
                  "di Windows/macOS/Linux sama.\nKalau LEWATI, LifeOS tetap "
                  "jalan penuh memakai folder internal otomatis.").pack()
        installed, detail = detect_obsidian()
        if installed:
            status_txt = f"Obsidian terpasang ({detail})."
        else:
            status_txt = ("Obsidian belum terdeteksi di laptop ini — "
                          "tidak masalah, vault tetap dibuatkan dulu.")
        status = lbl(body, status_txt,
                     fg="#8be89b" if installed else "#f5a524")
        status.pack(anchor=tk.W, pady=(8, 0))
        btnrow = tk.Frame(body, bg=BG)
        btnrow.pack(anchor=tk.W, pady=4)
        tk.Button(btnrow, text="Unduh Obsidian",
                  command=open_obsidian_download).pack(side=tk.LEFT)
        tk.Button(btnrow, text="Buka folder vault",
                  command=lambda: open_folder(
                      ent.get().strip() or data["vault"])).pack(
                          side=tk.LEFT, padx=8)
        mode_obs = tk.StringVar(
            value="pakai" if data.get("use_obsidian", True) else "lewati")
        step["mode_obs"] = mode_obs
        tk.Radiobutton(body, text="Pakai Obsidian (disarankan)",
                       variable=mode_obs, value="pakai", bg=BG, fg=FG,
                       selectcolor=BG, font=("Segoe UI", 10),
                       activebackground=BG).pack(anchor=tk.W, pady=(8, 0))
        tk.Radiobutton(body, text="Lewati — tanpa Obsidian "
                                  "(pakai folder internal otomatis)",
                       variable=mode_obs, value="lewati", bg=BG, fg=FG,
                       selectcolor=BG, font=("Segoe UI", 10),
                       activebackground=BG).pack(anchor=tk.W)
        frm = tk.Frame(body, bg=BG)
        frm.pack(fill=tk.X, pady=6)
        lbl(frm, "Folder vault:").pack(anchor=tk.W)
        row = tk.Frame(frm, bg=BG)
        row.pack(fill=tk.X)
        ent = tk.Entry(row, width=58, font=("Segoe UI", 10))
        ent.insert(0, data["vault"])
        ent.pack(side=tk.LEFT)

        def _choose():
            picked = filedialog.askdirectory()
            if picked:
                ent.delete(0, tk.END)
                ent.insert(0, picked)

        def _auto():
            suggest = (ent.get().strip() or default_obsidian_vault()
                       if mode_obs.get() == "pakai"
                       else str(internal_vault()))
            try:
                ensure_vault_structure(suggest)
                ent.delete(0, tk.END)
                ent.insert(0, suggest)
                err.configure(text=f"Dibuatkan: {suggest}",
                              fg="#8be89b")
            except OSError as exc:
                err.configure(text=f"Gagal membuat: {exc}", fg="#ff8fa3")

        tk.Button(row, text="Pilih…", command=_choose).pack(side=tk.LEFT,
                                                           padx=8)
        tk.Button(row, text="Buatkan otomatis", command=_auto).pack(
            side=tk.LEFT)
        err = lbl(body, "", fg="#ff8fa3")
        err.pack()
        step["ent"] = ent
        step["err"] = err

        def _toggle(*_a):
            use = mode_obs.get() == "pakai"
            ent.configure(state=tk.NORMAL if use else tk.DISABLED)
            if not use:
                ent.delete(0, tk.END)
                ent.insert(0, str(internal_vault()))
                err.configure(text="Mode tanpa Obsidian — folder internal "
                                   "dipakai otomatis.", fg="#f5a524")
            else:
                if ent.get().strip() == str(internal_vault()):
                    ent.delete(0, tk.END)
                    ent.insert(0, str(default_obsidian_vault()))
                err.configure(text="", fg="#ff8fa3")

        try:
            mode_obs.trace_add("write", _toggle)
        except AttributeError:
            mode_obs.trace("w", lambda *_a: _toggle())
        _toggle()

    def page_telegram():
        title.configure(text="Langkah 3/5 — Telegram (opsional)")
        lbl(body, "Telegram itu remote control LifeOS dari HP: /task, /note, "
                  "kirim foto masuk Obsidian.\nLEWATI SAJA bila belum butuh — "
                  "aplikasi 100% jalan tanpanya, bisa setup kapan pun "
                  "dari panel Sistem.").pack()
        mode = tk.StringVar(value="skip" if not data["use_tele"] else "setup")
        step["mode"] = mode
        tk.Radiobutton(body, text="Lewati dulu (disarankan untuk mulai)",
                       variable=mode, value="skip", bg=BG, fg=FG,
                       selectcolor=BG, font=("Segoe UI", 10),
                       activebackground=BG).pack(anchor=tk.W, pady=(10, 0))
        tk.Radiobutton(body, text="Setup Telegram sekarang (agak ribet: "
                                  "perlu @BotFather)",
                       variable=mode, value="setup", bg=BG, fg=FG,
                       selectcolor=BG, font=("Segoe UI", 10),
                       activebackground=BG).pack(anchor=tk.W)
        frm = tk.Frame(body, bg=BG)
        frm.pack(fill=tk.X, pady=10)
        lbl(frm, "Token bot:").pack(anchor=tk.W)
        tok = tk.Entry(frm, width=58, show="•", font=("Segoe UI", 10))
        tok.insert(0, data["token"])
        tok.pack(anchor=tk.W)
        lbl(frm, "Chat ID:").pack(anchor=tk.W)
        cht = tk.Entry(frm, width=30, font=("Segoe UI", 10))
        cht.insert(0, data["chat"])
        cht.pack(anchor=tk.W)
        res = lbl(frm, "", fg="#8be89b")
        res.pack(anchor=tk.W)

        def tes():
            try:
                res.configure(text="Terhubung: " + test_telegram(
                    tok.get(), cht.get()), fg="#8be89b")
            except Exception as exc:
                res.configure(text=f"Gagal: {exc}", fg="#ff8fa3")

        tk.Button(frm, text="Tes koneksi", command=tes).pack(anchor=tk.W,
                                                             pady=6)
        step["tok"], step["cht"] = tok, cht
        step["res"] = res

    def page_tutorial():
        title.configure(text="Langkah 4/5 — Cara pakai (klik Buka)")
        lbl(body, "Tiap baris = satu halaman dashboard. Klik Buka untuk "
                  "melihat langsung (dashboard nyala otomatis).").pack()
        for name, desc, hsh, tip in TUTORIAL:
            row = tk.Frame(body, bg=BG)
            row.pack(fill=tk.X, pady=3)
            tk.Button(row, text="Buka",
                      command=lambda h=hsh: _open_panel(h)).pack(side=tk.LEFT)
            lbl(row, f"  {name}: {desc} Coba: {tip}").pack(side=tk.LEFT)
        lbl(body, "Shortcut: " + "  ·  ".join(
            f"{k} = {v}" for k, v in shortcuts())).pack(pady=(10, 0))

    def page_finish():
        title.configure(text="Langkah 5/5 — Siap!")
        obs = ("dipakai" if data.get("use_obsidian", True)
               else "dilewati (folder internal)")
        tele = "aktif" if data["use_tele"] else "dilewati (bisa kapan pun)"
        lbl(body, f"Obsidian: {obs}\nVault: {data['vault']}\n"
                  f"Telegram: {tele}\n\n"
                  f"Tekan Selesai — LifeOS yang buatkan semuanya, lalu "
                  f"dashboard terbuka di browser. "
                  f"Jendela hitam (console) = mesinnya; jangan ditutup "
                  f"selama memakai LifeOS.").pack()
        if IS_FROZEN:
            lbl(body, "\nBuild exe ini hanya CLI + dashboard. Kucing "
                      "(asisten desktop) TIDAK ikut terpaket — kalau mau "
                      "kucing & Ctrl+Alt+K, unduh `Source code (zip)` dari "
                      "halaman Release lalu jalankan install\\install.ps1 "
                      "-Apply.").pack()

    pages = [page_welcome, page_vault, page_telegram, page_tutorial,
             page_finish]

    # -- navigasi ------------------------------------------------------ #
    def collect() -> bool:
        """Simpan isian halaman aktif. False + pesan bila tak valid."""
        n = step["n"]
        if n == 1:
            ent = step.get("ent")
            err = step.get("err")
            mode_obs = step.get("mode_obs")
            if ent is None:
                return True
            use_obs = True if mode_obs is None else (
                mode_obs.get() == "pakai")
            data["use_obsidian"] = use_obs
            if not use_obs:
                data["vault"] = str(internal_vault())
                return True
            data["vault"] = ent.get().strip() or str(
                default_obsidian_vault())
            if not data["vault"]:
                if err is not None:
                    err.configure(text="Isi folder vault dulu "
                                       "atau tekan Buatkan otomatis.")
                return False
        if n == 2:
            mode = step.get("mode")
            tok = step.get("tok")
            cht = step.get("cht")
            res = step.get("res")
            if mode is None or tok is None or cht is None:
                return True
            data["use_tele"] = mode.get() == "setup"
            data["token"], data["chat"] = (tok.get(),
                                           cht.get())
            if data["use_tele"] and not (data["token"].strip()
                                         and data["chat"].strip()):
                if res is not None:
                    res.configure(
                        text="Isi token + chat ID, atau pilih Lewati.",
                        fg="#ff8fa3")
                return False
        return True

    def show():
        clear()
        pages[step["n"]]()

    def nxt():
        if not collect():
            return
        if step["n"] < len(pages) - 1:
            step["n"] += 1
            back.configure(state=tk.NORMAL)
            if step["n"] == len(pages) - 1:
                nxt_btn.configure(text="Selesai")
            show()
        else:
            rep = apply_setup(data["vault"], data["use_tele"], data["token"],
                              data["chat"],
                              use_obsidian=data.get("use_obsidian", True))
            if rep["errors"]:
                messagebox.showerror("Belum selesai", "\n".join(rep["errors"]))
                return
            if data.get("use_obsidian", True):
                try_open_in_obsidian(rep["vault"])
            done["ok"] = True
            shutdown_preview()
            root.destroy()

    def bck():
        if step["n"] > 0:
            collect()
            step["n"] -= 1
            nxt_btn.configure(text="Lanjut")
            if step["n"] == 0:
                back.configure(state=tk.DISABLED)
            show()

    back = tk.Button(nav, text="Kembali", command=bck, state=tk.DISABLED)
    back.pack(side=tk.LEFT)
    nxt_btn = tk.Button(nav, text="Lanjut", command=nxt,
                        bg=ACC, font=("Segoe UI", 10, "bold"))
    nxt_btn.pack(side=tk.RIGHT)
    show()
    root.mainloop()
    return done["ok"]


def cmd_entry(args) -> int:
    """Titik masuk `lifeos setup`. Dipanggil dari lifeos.py."""
    if getattr(args, "check", False):
        return run_check()
    if not getattr(args, "terminal", False):
        try:
            ok = run_gui()
            print("  Setup selesai." if ok else "  Setup dibatalkan.")
            return 0 if ok else 1
        except ImportError:
            print("  Tkinter tak ada (pasang python3-tk) — lanjut mode teks.")
        except Exception as exc:
            log.exception("wizard gagal")
            print(f"  Wizard gagal ({exc}) — lanjut mode teks.")
    return run_terminal()


def needs_setup() -> bool:
    return not bool(config.get("app.setup_done", False))
