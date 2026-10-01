#!/usr/bin/env python3
"""drawer.py - Laci UI Rodi: atur jam shift + tulis catatan, dibuka via Ctrl+Alt+R.

Hanya stdlib (tkinter + ctypes + json + subprocess). Tidak menyentuh antrean
atau kode LifeOS lain: baca/tulis shifts.json, jalankan jam.ps1, tulis catatan.

Pakai:
    python rodi\\drawer.py            mulai tersembunyi (buka via Ctrl+Alt+R)
    python rodi\\drawer.py --show     mulai langsung terlihat
    powershell -File rodi\\drawer.py  (sama saja)
"""

import ctypes
import datetime as dt
import json
import subprocess
import sys
import threading
from pathlib import Path

RODI_DIR = Path(__file__).resolve().parent
SHIFTS_FILE = RODI_DIR / "shifts.json"
QUEUE_FILE = RODI_DIR / "queue.md"
NOTES_FILE = RODI_DIR / "catatan.md"
JAM_PS1 = RODI_DIR / "jam.ps1"

HOTKEY_MOD = 0x0002 | 0x0001  # Ctrl + Alt
HOTKEY_VK = 0x52              # R (Rodi)
HOTKEY_ID = 77
WM_HOTKEY = 0x0312


# --------------------------------------------------------------------------- #
# Logika murni (bisa dites tanpa GUI)
# --------------------------------------------------------------------------- #
def load_shifts():
    data = json.loads(SHIFTS_FILE.read_text(encoding="utf-8-sig"))
    return list(data.get("shifts", []))


def valid_time(s):
    """'HH:MM' valid -> True. Tolak selain 00-23:00-59."""
    try:
        h, m = s.strip().split(":")
        return 0 <= int(h) <= 23 and 0 <= int(m) <= 59 and len(h) <= 2 and len(m) == 2
    except (ValueError, AttributeError):
        return False


def stop_to_text(berhenti_jam):
    """0 -> '00:00' (sampai tengah malam), N -> 'HH:00'."""
    return "00:00" if int(berhenti_jam) == 0 else "%02d:00" % int(berhenti_jam)


def stop_from_text(s):
    """'HH:MM' -> jam int. Menit harus 00 (scheduler per jam). -1 bila salah."""
    if not valid_time(s):
        return -1
    h, m = (int(x) for x in s.strip().split(":"))
    if m != 0:
        return -1
    return h


def save_shifts(shifts):
    SHIFTS_FILE.write_text(
        json.dumps({"shifts": shifts}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def queue_counts():
    buka = selesai = 0
    if QUEUE_FILE.is_file():
        for line in QUEUE_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith("- [ ]") and "manual:" not in line:
                buka += 1
            elif line.startswith("- [x]"):
                selesai += 1
    return buka, selesai


def append_note(text):
    """Simpan catatan bertanggal ke catatan.md. Kembalikan baris tajuk."""
    text = text.strip()
    if not text:
        return ""
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    head = "## %s\n\n%s\n\n" % (stamp, text)
    old = NOTES_FILE.read_text(encoding="utf-8") if NOTES_FILE.is_file() else "# Catatan Rodi\n\n"
    NOTES_FILE.write_text(old + head, encoding="utf-8")
    return stamp


def recent_notes(n=3):
    if not NOTES_FILE.is_file():
        return "(belum ada catatan)"
    parts = NOTES_FILE.read_text(encoding="utf-8").split("## ")[1:]
    return "## ".join(parts[-n:]).strip() or "(belum ada catatan)"


def run_jam(*args, timeout=120):
    """Jalankan jam.ps1, kembalikan (rc, output gabungan)."""
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
           "-File", str(JAM_PS1)] + [str(a) for a in args]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           cwd=str(RODI_DIR.parent))
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT %ds" % timeout
    except Exception as exc:  # mis. powershell hilang
        return 1, "gagal: %s" % exc


def bootlog(msg):
    """Catat startup drawer agar masalah 'tidak muncul' bisa didiagnosis."""
    try:
        RUNS_DIR = RODI_DIR / "runs"
        RUNS_DIR.mkdir(exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(RUNS_DIR / "drawer.log", "a", encoding="utf-8") as fh:
            fh.write("[%s] %s\n" % (stamp, msg))
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Hotkey global Ctrl+Alt+R (ctypes saja, tanpa pip)
# --------------------------------------------------------------------------- #
def hotkey_loop(on_press, on_fail=None):
    try:
        user32 = ctypes.windll.user32
        if not user32.RegisterHotKey(None, HOTKEY_ID, HOTKEY_MOD, HOTKEY_VK):
            if on_fail:
                on_fail()
            return
        try:
            from ctypes import wintypes
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    on_press()
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)
    except Exception:
        if on_fail:
            on_fail()


# --------------------------------------------------------------------------- #
# GUI laci
# --------------------------------------------------------------------------- #
def build_gui(start_visible, ping=False):
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.title("Rodi - Laci Jadwal")
    root.attributes("-topmost", True)
    W, H = 380, 640
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    # Kanan-bawah ala asisten LifeOS (40px dari kanan, 130px dari bawah).
    gx = max(0, sw - W - 40)
    gy = max(0, sh - min(H, sh - 80) - 130)
    root.geometry("%dx%d+%d+%d" % (W, min(H, sh - 80), gx, gy))
    root.configure(bg="#1b1e24")
    bootlog("start visible=%s ping=%s geo=%dx%d+%d+%d" % (start_visible, ping, W, H, gx, gy))

    BG, FG, ACC = "#1b1e24", "#e8eaf0", "#7aa2f7"
    state = {"visible": False, "rows": []}

    def style(w, **kw):
        bg = kw.pop("bg", BG)
        fg = kw.pop("fg", FG)
        w.configure(bg=bg, **kw)
        try:
            w.configure(fg=fg)
        except tk.TclError:
            pass  # Frame & co. tak punya -fg
        return w

    def show():
        root.deiconify()
        root.lift()
        state["visible"] = True

    def hide():
        root.withdraw()
        state["visible"] = False

    def toggle():
        root.after(0, show if not state["visible"] else hide)

    # -- kepala pixel ala LifeOS ------------------------------------------- #
    pix = style(tk.Frame(root))
    pix.pack(fill="x", padx=10, pady=(8, 0))
    try:
        img = tk.PhotoImage(file=str(RODI_DIR.parent / "desk" / "assets" / "cat.png"))
        f = max(1, img.width() // 56)
        if f > 1:
            img = img.subsample(f, f)
        state_img = {"img": img}  # tahan referensi agar tidak di-GC
        style(tk.Label(pix, image=img)).pack(side="left", padx=(0, 6))
    except Exception:
        pass
    head = style(tk.Label(pix, text="Laci Rodi",
                          font=("Comic Sans MS", 12, "bold"), fg=ACC))
    head.pack(side="left")
    style(tk.Label(pix, text="Ctrl+Alt+R buka/tutup",
                   font=("Segoe UI", 8))).pack(side="left", padx=(6, 0))
    info = style(tk.Label(root, text="", font=("Segoe UI", 8)))
    info.pack()

    box = style(tk.Frame(root))
    box.pack(fill="x", padx=10)

    def refresh():
        for r in state["rows"]:
            r["frame"].destroy()
        state["rows"] = []
        try:
            shifts = load_shifts()
        except Exception as exc:
            info.configure(text="shifts.json rusak: %s" % exc)
            return
        buka, selesai = queue_counts()
        info.configure(text="Antrean: %d buka, %d selesai" % (buka, selesai))
        for sh in shifts:
            fr = style(tk.Frame(box, highlightbackground="#333a45",
                                highlightthickness=1))
            fr.pack(fill="x", pady=3)
            top = style(tk.Frame(fr))
            top.pack(fill="x")
            style(tk.Label(top, text=sh["nama"], font=("Segoe UI", 9, "bold"),
                           width=10, anchor="w")).pack(side="left")
            aktif = tk.BooleanVar(value=bool(sh.get("aktif", True)))
            style(tk.Checkbutton(top, text="aktif", variable=aktif,
                                 selectcolor=BG, activebackground=BG)).pack(side="right")
            mid = style(tk.Frame(fr))
            mid.pack(fill="x")
            style(tk.Label(mid, text="mulai", font=("Segoe UI", 8))).pack(side="left")
            e_mulai = style(tk.Entry(mid, width=6, font=("Consolas", 9),
                                     bg="#262b33", insertbackground=FG))
            e_mulai.insert(0, sh["jam"])
            e_mulai.pack(side="left", padx=2)
            style(tk.Label(mid, text="s/d", font=("Segoe UI", 8))).pack(side="left")
            e_stop = style(tk.Entry(mid, width=6, font=("Consolas", 9),
                                    bg="#262b33", insertbackground=FG))
            e_stop.insert(0, stop_to_text(sh["berhentiJam"]))
            e_stop.pack(side="left", padx=2)
            style(tk.Label(mid, text="maks", font=("Segoe UI", 8))).pack(side="left")
            e_maks = style(tk.Entry(mid, width=3, font=("Consolas", 9),
                                    bg="#262b33", insertbackground=FG))
            e_maks.insert(0, str(sh["batasJam"]))
            e_maks.pack(side="left", padx=2)
            style(tk.Label(mid, text="jam", font=("Segoe UI", 8))).pack(side="left")

            def hapus(nama=sh["nama"]):
                if not messagebox.askyesno("Hapus", "Hapus shift '%s'?" % nama):
                    return
                shifts2 = [s for s in load_shifts() if s["nama"] != nama]
                save_shifts(shifts2)
                log("shift '%s' dihapus." % nama)
                refresh()

            style(tk.Button(mid, text="x", font=("Segoe UI", 8), fg="#f7768e",
                            command=hapus, width=2)).pack(side="right")
            state["rows"].append({"nama": sh["nama"], "task": sh["task"],
                                  "aktif": aktif, "mulai": e_mulai,
                                  "stop": e_stop, "maks": e_maks,
                                  "frame": fr})

    def simpan():
        baru = []
        for r in state["rows"]:
            mulai = r["mulai"].get().strip()
            stop = r["stop"].get().strip()
            try:
                maks = int(r["maks"].get().strip())
            except ValueError:
                maks = -1
            bh = stop_from_text(stop)
            if not valid_time(mulai):
                messagebox.showerror("Jam salah",
                                     "'%s': mulai harus HH:MM." % r["nama"])
                return
            if bh < 0:
                messagebox.showerror("Jam salah",
                                     "'%s': berhenti harus HH:00 (00:00 = tengah malam)." % r["nama"])
                return
            if not 1 <= maks <= 12:
                messagebox.showerror("Jam salah",
                                     "'%s': maks 1-12 jam." % r["nama"])
                return
            baru.append({"nama": r["nama"], "task": r["task"], "jam": mulai,
                         "batasJam": maks, "berhentiJam": bh,
                         "aktif": bool(r["aktif"].get())})
        save_shifts(baru)
        log("tersimpan %s." % dt.datetime.now().strftime("%H:%M:%S"))
        refresh()

    btns = style(tk.Frame(root))
    btns.pack(fill="x", padx=10, pady=4)

    def tombol(txt, cmd):
        return style(tk.Button(btns, text=txt, command=cmd, bg="#262b33",
                               activebackground="#333a45", padx=4))

    def async_run(*args):
        log("jalan: jam.ps1 %s ..." % " ".join(args))
        def kerja():
            rc, out = run_jam(*args, timeout=600)
            root.after(0, lambda: log("[rc=%d]\n%s" % (rc, out[-1500:])))
        threading.Thread(target=kerja, daemon=True).start()

    tombol("Simpan jam", simpan).pack(side="left")
    tombol("Terapkan", lambda: async_run("-Aksi", "pasang", "-Apply")).pack(side="left")
    tombol("Status", lambda: async_run()).pack(side="left")
    tombol("Jeda", lambda: async_run("-Aksi", "jeda")).pack(side="left")
    tombol("Lanjut", lambda: async_run("-Aksi", "lanjut")).pack(side="left")

    # -- tambah shift ------------------------------------------------------ #
    addf = style(tk.Frame(root))
    addf.pack(fill="x", padx=10, pady=2)
    style(tk.Label(addf, text="baru:", font=("Segoe UI", 8))).pack(side="left")
    e_nama = style(tk.Entry(addf, width=8, font=("Segoe UI", 9),
                            bg="#262b33", insertbackground=FG))
    e_nama.pack(side="left", padx=2)
    e_jam = style(tk.Entry(addf, width=6, font=("Consolas", 9),
                           bg="#262b33", insertbackground=FG))
    e_jam.insert(0, "12:00")
    e_jam.pack(side="left", padx=2)

    def tambah():
        nama = e_nama.get().strip()
        if not nama:
            messagebox.showerror("Kurang", "Isi nama shift dulu.")
            return
        rc, out = run_jam("-Aksi", "tambah", "-Nama", nama, "-Jam", e_jam.get().strip(),
                          "-BatasJam", "2", "-BerhentiJam", "14")
        log(out[-800:])
        refresh()

    tombol2 = style(tk.Button(addf, text="+", command=tambah, bg="#262b33",
                              activebackground="#333a45", width=3))
    tombol2.pack(side="left")

    # -- sekali jalan (tanpa terjadwal) -------------------------------------- #
    sekf = style(tk.Frame(root))
    sekf.pack(fill="x", padx=10, pady=2)
    style(tk.Label(sekf, text="sekali:", font=("Segoe UI", 8))).pack(side="left")
    e_dari = style(tk.Entry(sekf, width=6, font=("Consolas", 9),
                            bg="#262b33", insertbackground=FG))
    e_dari.insert(0, dt.datetime.now().strftime("%H:%M"))
    e_dari.pack(side="left", padx=2)
    style(tk.Label(sekf, text="s/d", font=("Segoe UI", 8))).pack(side="left")
    e_sampai = style(tk.Entry(sekf, width=6, font=("Consolas", 9),
                              bg="#262b33", insertbackground=FG))
    e_sampai.insert(0, "08:00")
    e_sampai.pack(side="left", padx=2)

    def sekali():
        sampai = e_sampai.get().strip()
        try:
            hh, mm = sampai.split(":")
            bh, bm = int(hh), int(mm)
        except ValueError:
            messagebox.showerror("Jam salah", "Sampai harus HH:MM.")
            return
        if not (0 <= bh <= 23 and bm == 0):
            messagebox.showerror("Jam salah",
                                 "Sampai harus pas jam (MM=00).")
            return
        async_run("-Aksi", "sekali", "-Jam", e_dari.get().strip(),
                  "-BerhentiJam", str(bh))

    style(tk.Button(sekf, text="Jalan", command=sekali, bg="#262b33",
                    activebackground="#333a45")).pack(side="left", padx=2)

    # -- catatan ----------------------------------------------------------- #
    style(tk.Label(root, text="CATATAN (tersimpan bertanggal)",
                   font=("Segoe UI", 9, "bold"), fg=ACC)).pack(pady=(6, 0))
    txt = style(tk.Text(root, height=5, font=("Segoe UI", 9),
                        bg="#262b33", insertbackground=FG))
    txt.pack(fill="x", padx=10)

    def simpan_catatan():
        isi = txt.get("1.0", "end").strip()
        if not isi:
            return
        stamp = append_note(isi)
        if stamp:
            txt.delete("1.0", "end")
            log("catatan %s tersimpan." % stamp)
            muat_catatan()

    style(tk.Button(root, text="Simpan catatan", command=simpan_catatan,
                    bg="#262b33", activebackground="#333a45",
                    fg=FG)).pack(pady=2)
    lihat = style(tk.Label(root, text="", font=("Segoe UI", 8),
                           justify="left", anchor="w"))
    lihat.pack(fill="x", padx=10)

    def muat_catatan():
        lihat.configure(text=recent_notes()[-600:])

    # -- log --------------------------------------------------------------- #
    logbox = style(tk.Text(root, height=8, font=("Consolas", 8),
                           bg="#14161b", insertbackground=FG, state="disabled"))
    logbox.pack(fill="both", expand=True, padx=10, pady=(4, 2))

    def log(msg):
        logbox.configure(state="normal")
        logbox.insert("end", msg.strip() + "\n")
        logbox.see("end")
        logbox.configure(state="disabled")

    bot = style(tk.Frame(root))
    bot.pack(fill="x", padx=10, pady=(0, 8))
    style(tk.Button(bot, text="Sembunyikan (Ctrl+Alt+R)", command=hide,
                    bg="#262b33", activebackground="#333a45",
                    fg=FG)).pack(side="left")
    style(tk.Button(bot, text="Keluar", command=root.destroy, bg="#262b33",
                    activebackground="#333a45", fg="#f7768e")).pack(side="right")

    def hotkey_gagal():
        bootlog("GAGAL daftar Ctrl+Alt+R (dipakai program lain?)")

    root.protocol("WM_DELETE_WINDOW", hide)
    refresh()
    muat_catatan()
    threading.Thread(target=hotkey_loop, args=(toggle, hotkey_gagal),
                     daemon=True).start()
    bootlog("hotkey thread jalan")
    if ping:
        print("PING-OK geo=%s" % root.geometry())
        root.after(2500, root.destroy)
    elif not start_visible:
        hide()
    root.mainloop()


def selftest():
    """Tes logika tanpa GUI (untuk verifikasi headless)."""
    assert valid_time("03:00") and valid_time("20:30")
    assert not valid_time("25:00") and not valid_time("tiga")
    assert stop_to_text(0) == "00:00" and stop_to_text(8) == "08:00"
    assert stop_from_text("08:00") == 8 and stop_from_text("00:00") == 0
    assert stop_from_text("08:30") == -1 and stop_from_text("xx") == -1
    assert isinstance(load_shifts(), list) and len(load_shifts()) >= 2
    b, s = queue_counts()
    assert isinstance(b, int) and isinstance(s, int)
    print("SELFTEST-OK shifts=%d antrean=%d/%d" % (len(load_shifts()), b, s))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        build_gui("--show" in sys.argv, "--ping" in sys.argv)
