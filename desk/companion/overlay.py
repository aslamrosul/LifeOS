"""Overlay Virtual Pointer & Cinematic Blue Particles (Windows, macOS, Linux).

Menampilkan kursor virtual milik Bluey, partikel kosmik biru bercahaya,
gelombang kejut (pulse rings), balon kata, dan animasi pergerakan mouse halus.
Berjalan sebagai proses mandiri transparan via UDP (port 8136).
"""

import json
import math
import random
import socket
import sys
import time
import tkinter as tk
from typing import List, Optional

OVERLAY_PORT = 8136

PARTICLE_COLORS = ["#38bdf8", "#60a5fa", "#93c5fd", "#2563eb", "#06b6d4", "#ffffff"]
UI_FONT = "Segoe UI" if sys.platform == "win32" else ("SF Pro Text" if sys.platform == "darwin" else "DejaVu Sans")


class BlueParticle:
    """Partikel biru bercahaya yang melayang dan berpendar."""

    def __init__(self, x: float, y: float, vx: Optional[float] = None, vy: Optional[float] = None, color: Optional[str] = None):
        self.x = x
        self.y = y
        angle = random.uniform(0, math.pi * 2)
        speed = random.uniform(1.5, 5.0)
        self.vx = vx if vx is not None else math.cos(angle) * speed
        self.vy = vy if vy is not None else math.sin(angle) * speed - 0.5
        self.size = random.uniform(3.0, 7.0)
        self.life = 1.0
        self.decay = random.uniform(0.035, 0.075)
        self.color = color or random.choice(PARTICLE_COLORS)

    def update(self) -> bool:
        self.x += self.vx
        self.y += self.vy
        self.vx *= 0.94
        self.vy *= 0.94
        self.life -= self.decay
        self.size *= 0.96
        return self.life > 0 and self.size > 0.5


class PulseRing:
    """Gelombang kejut melingkar biru yang meluas saat kursor berinteraksi."""

    def __init__(self, x: float, y: float, max_r: float = 65.0, color: str = "#38bdf8"):
        self.x = x
        self.y = y
        self.r = 8.0
        self.max_r = max_r
        self.growth = 3.5
        self.color = color
        self.width = 3.0

    def update(self) -> bool:
        self.r += self.growth
        progress = self.r / self.max_r
        self.width = max(1.0, 3.0 * (1.0 - progress))
        return self.r < self.max_r


class DesktopOverlayApp:
    """Window overlay transparan lintas platform (Windows/macOS/Linux)."""

    def __init__(self, port: int = OVERLAY_PORT):
        self.port = port
        self.root: Optional[tk.Tk] = None
        self.canvas: Optional[tk.Canvas] = None
        self.sock: Optional[socket.socket] = None

        self.cur_x = -100.0
        self.cur_y = -100.0
        self.target_x = -100.0
        self.target_y = -100.0
        self.bubble_text = ""
        self.is_pointing = False
        self.hide_time = 0.0

        self.anim_start_time = 0.0
        self.anim_duration = 0.0
        self.anim_from_x = 0.0
        self.anim_from_y = 0.0
        self.anim_to_x = 0.0
        self.anim_to_y = 0.0
        self.is_animating = False
        self.physically_move = False

        self.particles: List[BlueParticle] = []
        self.rings: List[PulseRing] = []

    def start(self) -> None:
        """Memulai window overlay dan socket listener di main thread."""
        self.root = tk.Tk()
        self.root.title("Bluey Desktop Overlay")

        self.root.tk.call("wm", "overrideredirect", self.root._w, True)
        self.root.attributes("-topmost", True)

        trans_color = "#010203"
        if sys.platform == "win32":
            self.root.configure(bg=trans_color)
            self.root.attributes("-transparentcolor", trans_color)
        elif sys.platform == "darwin":
            try:
                self.root.attributes("-transparent", True)
                trans_color = "systemTransparent"
                self.root.configure(bg=trans_color)
            except Exception:
                self.root.configure(bg=trans_color)
                self.root.attributes("-alpha", 0.85)
        else:
            self.root.configure(bg=trans_color)
            try:
                self.root.attributes("-alpha", 0.85)
            except Exception:
                pass

        w = self.root.winfo_screenwidth()
        h = self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+0+0")

        self.canvas = tk.Canvas(self.root, bg=trans_color, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        if sys.platform == "win32":
            try:
                import ctypes
                self.root.update()
                hwnd = ctypes.windll.user32.FindWindowW(None, "Bluey Desktop Overlay")
                if hwnd:
                    GWL_EXSTYLE = -20
                    WS_EX_TRANSPARENT = 0x00000020
                    WS_EX_LAYERED = 0x00080000
                    ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                    ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_TRANSPARENT | WS_EX_LAYERED)
            except Exception as e:
                print(f"[Overlay] Click-through setup notice: {e}")

        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.bind(("127.0.0.1", self.port))
            self.sock.setblocking(False)
        except Exception as e:
            print(f"[Overlay] Socket bind warning: {e}")

        self._poll_socket()
        self._update_render()
        self.root.mainloop()

    def _poll_socket(self) -> None:
        if self.sock:
            try:
                while True:
                    data, _ = self.sock.recvfrom(4096)
                    cmd = json.loads(data.decode("utf-8"))
                    action = cmd.get("action", "point")

                    if action == "move":
                        self.anim_from_x = float(cmd.get("from_x", self.cur_x))
                        self.anim_from_y = float(cmd.get("from_y", self.cur_y))
                        self.anim_to_x = float(cmd.get("to_x", cmd.get("x", 500)))
                        self.anim_to_y = float(cmd.get("to_y", cmd.get("y", 500)))
                        self.anim_duration = max(0.2, float(cmd.get("duration", 0.6)))
                        self.anim_start_time = time.time()
                        self.is_animating = True
                        self.physically_move = bool(cmd.get("physically_move", True))
                        self.bubble_text = cmd.get("text", "")
                        self.is_pointing = True
                        self.hide_time = time.time() + self.anim_duration + float(cmd.get("hold", 3.0))
                        self._spawn_burst(self.anim_from_x, self.anim_from_y, count=10)

                    elif action == "burst":
                        bx = float(cmd.get("x", self.cur_x))
                        by = float(cmd.get("y", self.cur_y))
                        count = int(cmd.get("count", 25))
                        self._spawn_burst(bx, by, count=count)
                        if cmd.get("text"):
                            self.cur_x = bx
                            self.cur_y = by
                            self.bubble_text = cmd.get("text", "")
                            self.is_pointing = True
                            self.hide_time = time.time() + float(cmd.get("duration", 3.0))

                    else:
                        self.cur_x = float(cmd.get("x", -100))
                        self.cur_y = float(cmd.get("y", -100))
                        self.bubble_text = cmd.get("text", "")
                        duration = float(cmd.get("duration", 3.5))
                        self.is_pointing = True
                        self.is_animating = False
                        self.hide_time = time.time() + duration
                        self._spawn_burst(self.cur_x, self.cur_y, count=18)

            except (BlockingIOError, socket.error):
                pass
            except Exception as e:
                print(f"[Overlay] Error parsing command: {e}")

        if self.root:
            self.root.after(25, self._poll_socket)

    def _spawn_burst(self, x: float, y: float, count: int = 15) -> None:
        if x < 0 or y < 0:
            return
        for _ in range(count):
            self.particles.append(BlueParticle(x, y))
        self.rings.append(PulseRing(x, y, max_r=55.0))
        self.rings.append(PulseRing(x, y, max_r=75.0, color="#60a5fa"))

    def _update_render(self) -> None:
        if not self.root or not self.canvas:
            return

        self.canvas.delete("all")
        now = time.time()

        if self.is_animating:
            t = (now - self.anim_start_time) / self.anim_duration
            if t >= 1.0:
                t = 1.0
                self.is_animating = False
                self.cur_x = self.anim_to_x
                self.cur_y = self.anim_to_y
                self._spawn_burst(self.cur_x, self.cur_y, count=22)
            else:
                ease = 1.0 - math.pow(1.0 - t, 3)
                self.cur_x = self.anim_from_x + (self.anim_to_x - self.anim_from_x) * ease
                self.cur_y = self.anim_from_y + (self.anim_to_y - self.anim_from_y) * ease
                for _ in range(3):
                    self.particles.append(BlueParticle(self.cur_x, self.cur_y))

            if self.physically_move and sys.platform == "win32":
                try:
                    import ctypes
                    ctypes.windll.user32.SetCursorPos(int(self.cur_x), int(self.cur_y))
                except Exception:
                    pass

        new_rings = []
        for r in self.rings:
            if r.update():
                self.canvas.create_oval(
                    r.x - r.r, r.y - r.r, r.x + r.r, r.y + r.r,
                    outline=r.color, width=max(1, int(r.width))
                )
                new_rings.append(r)
        self.rings = new_rings

        new_particles = []
        for p in self.particles:
            if p.update():
                sz = p.size
                self.canvas.create_oval(
                    p.x - sz, p.y - sz, p.x + sz, p.y + sz,
                    fill=p.color, outline=""
                )
                new_particles.append(p)
        self.particles = new_particles

        if self.is_pointing and now > self.hide_time and not self.is_animating:
            self.is_pointing = False
            self.bubble_text = ""

        if (self.is_pointing or self.is_animating) and self.cur_x >= 0 and self.cur_y >= 0:
            x, y = self.cur_x, self.cur_y

            self.canvas.create_oval(x - 26, y - 26, x + 26, y + 26, outline="#38bdf8", width=1)
            self.canvas.create_oval(x - 16, y - 16, x + 16, y + 16, outline="#60a5fa", width=2)

            arrow = [
                x, y,
                x, y + 25,
                x + 7, y + 19,
                x + 13, y + 31,
                x + 18, y + 29,
                x + 12, y + 17,
                x + 20, y + 17,
            ]
            shadow = [c + 2 for c in arrow]
            self.canvas.create_polygon(shadow, fill="#020617", outline="")
            self.canvas.create_polygon(arrow, fill="#2563eb", outline="#38bdf8", width=2)
            self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#ffffff", outline="")

            tag_x, tag_y = x + 24, y + 12
            self.canvas.create_rectangle(
                tag_x, tag_y, tag_x + 64, tag_y + 19,
                fill="#0f172a", outline="#38bdf8", width=1
            )
            self.canvas.create_text(
                tag_x + 32, tag_y + 9,
                text="Bluey", fill="#93c5fd",
                font=(UI_FONT, 8, "bold")
            )

            if self.bubble_text:
                sw = self.root.winfo_screenwidth()
                bx = min(sw - 320, max(25, x + 30))
                by = max(35, y - 65)
                padding = 12
                text_len = len(self.bubble_text)
                bw = min(360, max(150, text_len * 9 + padding * 2))
                bh = 48 + (text_len // 32) * 18
                self.canvas.create_rectangle(bx, by, bx + bw, by + bh, fill="#0f172a", outline="#38bdf8", width=2)
                self.canvas.create_text(
                    bx + padding, by + padding,
                    text=self.bubble_text, fill="#f8fafc",
                    font=(UI_FONT, 10, "bold"),
                    anchor="nw", width=bw - padding * 2
                )

        self.root.after(20, self._update_render)


def send_overlay_point(x: int, y: int, text: str = "", duration: float = 3.5, port: int = OVERLAY_PORT) -> None:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        payload = json.dumps({"action": "point", "x": x, "y": y, "text": text, "duration": duration}).encode("utf-8")
        s.sendto(payload, ("127.0.0.1", port))
        s.close()
    except Exception:
        pass


def send_overlay_move(
    from_x: int,
    from_y: int,
    to_x: int,
    to_y: int,
    duration: float = 0.6,
    text: str = "",
    physically_move: bool = False,
    port: int = OVERLAY_PORT,
) -> None:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        payload = json.dumps({
            "action": "move",
            "from_x": from_x,
            "from_y": from_y,
            "to_x": to_x,
            "to_y": to_y,
            "duration": duration,
            "text": text,
            "physically_move": physically_move,
        }).encode("utf-8")
        s.sendto(payload, ("127.0.0.1", port))
        s.close()
    except Exception:
        pass


def send_overlay_burst(x: int, y: int, count: int = 25, text: str = "", port: int = OVERLAY_PORT) -> None:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        payload = json.dumps({"action": "burst", "x": x, "y": y, "count": count, "text": text}).encode("utf-8")
        s.sendto(payload, ("127.0.0.1", port))
        s.close()
    except Exception:
        pass


if __name__ == "__main__":
    app = DesktopOverlayApp()
    app.start()
