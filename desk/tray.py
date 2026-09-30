# -*- coding: utf-8 -*-
"""Ikon tray pystray — mixin milik Assistant.

Pystray opsional: kalau belum terpasang, asisten tetap jalan dan hotkey
Ctrl+Alt+K tetap berfungsi.
"""
import threading


class TrayMixin:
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
