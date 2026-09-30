# -*- coding: utf-8 -*-
"""Layar pilih karakter (gaya game) — mixin milik Assistant.

Digambar 100% oleh kode canvas Tk: panel membulat, sorot, bintang, pita judul,
kartu + podium batu-emas, piringan nama, panah, tombol Choose. Gambar yang
dipakai HANYA cat.png (Iron Cat) & bunny.png — choose-character.png tidak
dipakai lagi.

Interaksi tetap hit-test kotak piksel supaya deterministik walau sudut jendela
pakai color-key transparan. Ukuran layar = desain x kscale, jadi selalu ikut
preset ukuran overlay (100% / 66% / 33%).
"""
import ctypes
import tkinter as tk

from theme import THEME
from uikit import ASSETS, K_MIN_SCALE, KEY, SCALE


class CharSelectMixin:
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
