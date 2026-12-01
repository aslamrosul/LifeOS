"""Server Daemon Utama untuk LifeOS Bluey Companion (Lintas Platform).

Menjalankan HTTP Static Server dan WebSocket RFC 6455 murni (tanpa paket eksternal)
untuk menghubungkan iOS, Android, macOS, Linux, dan Windows secara real-time.
"""

import base64
import hashlib
import json
import os
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from typing import List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from desk.companion.cloudflare_ai import get_cloudflare_reply
from desk.companion.executor import execute_desktop_action, set_broadcast_callback
from desk.companion.mouse_tracker import MouseTracker
from desk.companion.overlay import send_overlay_burst, send_overlay_point
from desk.companion.screen_vision import analyze_vision, capture_around_cursor

WEB_DIR = Path(__file__).resolve().parent / "web"
WS_MAGIC_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class WebSocketFrame:
    """Encoder dan Decoder RFC 6455 Frame."""

    @staticmethod
    def decode(data: bytes) -> Tuple[Optional[str], int, bytes]:
        if len(data) < 2:
            return None, 0, data

        b1, b2 = data[0], data[1]
        opcode = b1 & 0x0F
        masked = (b2 & 0x80) != 0
        payload_len = b2 & 0x7F

        idx = 2
        if payload_len == 126:
            if len(data) < 4:
                return None, 0, data
            payload_len = struct.unpack("!H", data[2:4])[0]
            idx = 4
        elif payload_len == 127:
            if len(data) < 10:
                return None, 0, data
            payload_len = struct.unpack("!Q", data[2:10])[0]
            idx = 10

        mask_key = None
        if masked:
            if len(data) < idx + 4:
                return None, 0, data
            mask_key = data[idx:idx + 4]
            idx += 4

        if len(data) < idx + payload_len:
            return None, 0, data

        payload = data[idx:idx + payload_len]
        remaining = data[idx + payload_len:]

        if masked and mask_key:
            payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))

        if opcode == 0x1:
            return payload.decode("utf-8", errors="replace"), opcode, remaining
        if opcode == 0x8:
            return "", opcode, remaining

        return None, opcode, remaining

    @staticmethod
    def encode(text: str) -> bytes:
        payload = text.encode("utf-8")
        length = len(payload)
        header = bytearray([0x81])

        if length <= 125:
            header.append(length)
        elif length <= 65535:
            header.append(126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", length))

        return bytes(header) + payload


class CompanionHandler(SimpleHTTPRequestHandler):
    """Handler HTTP, CORS, dan upgrade WebSocket."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        if self.path == "/ws" and self.headers.get("Upgrade", "").lower() == "websocket":
            self.handle_websocket()
            return

        if self.path == "/api/status":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            raw_pos = self.server.mouse_tracker.get_raw_position()
            norm_pos = self.server.mouse_tracker.get_normalized_position()
            res = {
                "status": "online",
                "platform": self.server.mouse_tracker.platform,
                "os": sys.platform,
                "clients": len(self.server.ws_clients),
                "screen": [self.server.mouse_tracker.screen_width, self.server.mouse_tracker.screen_height],
                "mouse": {"raw": raw_pos, "norm": norm_pos},
            }
            self.wfile.write(json.dumps(res).encode("utf-8"))
            return

        return super().do_GET()

    def do_POST(self):
        if self.path in ("/api/ask", "/api/action"):
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8", errors="replace")
            try:
                data = json.loads(body)
                query = data.get("query") or data.get("command", "")
                reply = self.server.process_user_query(query)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"reply": reply, "status": "ok"}).encode("utf-8"))
                return
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return

        if self.path == "/api/set_key":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8", errors="replace")
            try:
                data = json.loads(body)
                api_key = data.get("key", "").strip()
                if api_key:
                    os.environ["GEMINI_API_KEY"] = api_key
                    env_file = ROOT_DIR / ".env"
                    existing_lines = []
                    if env_file.exists():
                        try:
                            with open(env_file, "r", encoding="utf-8") as f:
                                existing_lines = [ln for ln in f.readlines() if not ln.startswith("GEMINI_API_KEY=")]
                        except Exception:
                            pass
                    existing_lines.append(f"GEMINI_API_KEY={api_key}\n")
                    with open(env_file, "w", encoding="utf-8") as f:
                        f.writelines(existing_lines)

                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"status": "ok", "message": "GEMINI_API_KEY berhasil disimpan!"}).encode("utf-8"))
                    return
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": "API key tidak boleh kosong"}).encode("utf-8"))
                return
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return

        self.send_response(404)
        self.end_headers()

    def handle_websocket(self) -> None:
        sec_key = self.headers.get("Sec-WebSocket-Key")
        if not sec_key:
            self.send_error(400, "Missing Sec-WebSocket-Key")
            return

        accept_raw = sec_key.strip().encode("utf-8") + WS_MAGIC_GUID
        accept_key = base64.b64encode(hashlib.sha1(accept_raw).digest()).decode("utf-8")

        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept_key)
        self.end_headers()

        client_sock = self.request
        client_sock.setblocking(True)
        try:
            client_sock.settimeout(45.0)
            client_sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except Exception:
            pass
        self.server.add_ws_client(client_sock)

        buffer = b""
        try:
            while self.server.is_running:
                chunk = client_sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk

                while buffer:
                    text, opcode, remaining = WebSocketFrame.decode(buffer)
                    if opcode == 0x8:
                        try:
                            client_sock.sendall(bytes([0x88, 0x00]))
                        except Exception:
                            pass
                        return
                    elif opcode == 0x9:
                        buffer = remaining
                        try:
                            client_sock.sendall(bytes([0x8A, 0x00]))
                        except Exception:
                            pass
                    elif text is not None:
                        buffer = remaining
                        self.server.handle_client_message(client_sock, text)
                    else:
                        if remaining != buffer:
                            buffer = remaining
                        else:
                            break
        except Exception:
            pass
        finally:
            self.server.remove_ws_client(client_sock)

    def log_message(self, format, *args) -> None:
        pass


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


class CompanionServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 8135, enable_overlay: bool = (sys.platform == "win32")):
        self.host = host
        self.port = port
        self.enable_overlay = enable_overlay
        self.overlay_proc: Optional[subprocess.Popen] = None
        self.is_running = False
        self.ws_clients: Set[socket.socket] = set()
        self._lock = threading.Lock()

        self.mouse_tracker = MouseTracker(fps=60, deadzone=2)
        self.httpd: Optional[ThreadedTCPServer] = None

    def start(self) -> None:
        self.is_running = True
        set_broadcast_callback(self.broadcast)
        self.mouse_tracker.start(self._on_mouse_move)

        if self.enable_overlay:
            try:
                overlay_script = Path(__file__).resolve().parent / "overlay.py"
                self.overlay_proc = subprocess.Popen([sys.executable, str(overlay_script)])
            except Exception as e:
                print(f"[CompanionServer] Gagal menjalankan overlay: {e}")

        self.httpd = ThreadedTCPServer((self.host, self.port), CompanionHandler)
        self.httpd.server = self
        self.httpd.mouse_tracker = self.mouse_tracker
        self.httpd.ws_clients = self.ws_clients
        self.httpd.is_running = self.is_running
        self.httpd.process_user_query = self.process_user_query
        self.httpd.add_ws_client = self.add_ws_client
        self.httpd.remove_ws_client = self.remove_ws_client
        self.httpd.handle_client_message = self.handle_client_message

        server_thread = threading.Thread(target=self.httpd.serve_forever, name="CompanionHTTP", daemon=True)
        server_thread.start()
        self._print_banner()

    def stop(self) -> None:
        self.is_running = False
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
        self.mouse_tracker.stop()
        if self.overlay_proc:
            try:
                self.overlay_proc.terminate()
            except Exception:
                pass
            self.overlay_proc = None

        with self._lock:
            for sock in list(self.ws_clients):
                try:
                    sock.close()
                except Exception:
                    pass
            self.ws_clients.clear()

    def add_ws_client(self, sock: socket.socket) -> None:
        with self._lock:
            self.ws_clients.add(sock)
        norm_x, norm_y = self.mouse_tracker.get_normalized_position()
        self.send_to_client(sock, {"type": "mouse", "x": norm_x, "y": norm_y})
        self.send_to_client(sock, {"type": "chirp", "sound": "listen"})

    def remove_ws_client(self, sock: socket.socket) -> None:
        with self._lock:
            self.ws_clients.discard(sock)

    def send_to_client(self, sock: socket.socket, data: dict) -> None:
        try:
            frame = WebSocketFrame.encode(json.dumps(data))
            sock.sendall(frame)
        except Exception:
            self.remove_ws_client(sock)

    def broadcast(self, data: dict) -> None:
        frame = WebSocketFrame.encode(json.dumps(data))
        with self._lock:
            clients = list(self.ws_clients)

        dead = []
        for sock in clients:
            try:
                sock.sendall(frame)
            except Exception:
                dead.append(sock)
                try:
                    sock.close()
                except Exception:
                    pass

        if dead:
            with self._lock:
                for d in dead:
                    self.ws_clients.discard(d)

    def _on_mouse_move(self, norm_x: int, norm_y: int, raw_x: int, raw_y: int) -> None:
        if self.ws_clients:
            self.broadcast({"type": "mouse", "x": norm_x, "y": norm_y})

    def handle_client_message(self, sock: socket.socket, message: str) -> None:
        try:
            data = json.loads(message)
            msg_type = data.get("type")

            if msg_type == "ask":
                query = data.get("query", "")

                def async_ask():
                    reply = self.process_user_query(query)
                    self.broadcast({"type": "speech", "text": reply})

                threading.Thread(target=async_ask, daemon=True).start()
            elif msg_type == "chirp":
                self.broadcast({"type": "chirp", "sound": data.get("sound", "chirp")})
        except Exception as e:
            print(f"[CompanionServer] Error handling message: {e}")

    def process_user_query(self, query: str) -> str:
        raw_x, raw_y = self.mouse_tracker.get_raw_position()

        executed, reply = execute_desktop_action(query, (raw_x, raw_y))
        if executed:
            return reply

        query_lower = query.lower()

        vision_triggers = [
            "what's this", "whats this", "what is this",
            "apa ini", "lihat ini", "lihat layar", "cek layar",
            "baca layar", "ada apa di layar", "di dekat kursor",
            "periksa layar", "foto layar", "tangkapan layar",
        ]
        if any(k in query_lower for k in vision_triggers):
            img = capture_around_cursor(raw_x, raw_y, box_size=400)
            answer = "Aku mencoba melihat layarmu..."
            if img:
                answer = analyze_vision(img, query)
            send_overlay_point(raw_x, raw_y, text=answer, duration=4.0)
            return answer

        if any(w in query_lower for w in ["halo", "hello", "hai", "pagi", "siang", "malam"]):
            send_overlay_burst(raw_x, raw_y, count=18, text="Halo! Senang menemanimu!")
            return "Halo! Aku Bluey, senang menemanimu bekerja. Ada yang bisa kubantu?"
        if any(w in query_lower for w in ["bisa apa", "fitur", "kamu siapa"]):
            return "Aku asisten mejamu! Aku bisa membuka YouTube, memutar lagu, mencari di Google, membuka aplikasi, atau melihat isi layarmu."

        gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if gemini_key:
            try:
                import urllib.request

                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent?key={gemini_key}"
                prompt = (
                    "Kamu adalah Bluey, karakter AI desktop companion imut dan cerdas yang tinggal di bawah monitor. "
                    "Jawab pertanyaan pengguna secara ramah, singkat (1-2 kalimat), dan lucu dalam Bahasa Indonesia: "
                    + query
                )
                payload = {"contents": [{"parts": [{"text": prompt}]}]}
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    send_overlay_burst(raw_x, raw_y, count=15, text=text[:65])
                    return text
            except Exception as e:
                print(f"[Gemini Ask] Notice: {e}")

        cf_reply = get_cloudflare_reply(query)
        if cf_reply:
            send_overlay_burst(raw_x, raw_y, count=15, text=cf_reply[:65])
            return cf_reply

        return f"Aku mendengarmu: '{query}'. Mau aku carikan info di Google atau putarkan lagu di YouTube?"

    def _print_banner(self) -> None:
        ips = self._get_local_ips()
        banner = [
            "\n" + "=" * 65,
            f"  [+] BLUEY DESKTOP COMPANION AKTIF ({self.mouse_tracker.platform})",
            "=" * 65,
            f"  * Komputer Lokal:  http://localhost:{self.port}",
        ]
        for ip in ips:
            banner.append(f"  * Buka dari HP:    http://{ip}:{self.port}")
        banner.extend([
            "-" * 65,
            "  >> Buka link di iOS Safari, Android Chrome, atau aplikasi LifeOS.",
            "=" * 65 + "\n",
        ])
        for line in banner:
            try:
                print(line)
            except Exception:
                pass

    def _get_local_ips(self) -> List[str]:
        ips = []
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(("8.8.8.8", 80))
                primary = s.getsockname()[0]
                if primary and not primary.startswith("127."):
                    ips.append(primary)
            finally:
                s.close()
        except Exception:
            pass
        if ips:
            return ips
        try:
            hostname = socket.gethostname()
            for ip in socket.gethostbyname_ex(hostname)[2]:
                if not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
        return ips or ["127.0.0.1"]


if __name__ == "__main__":
    has_overlay = (sys.platform == "win32" or "--overlay" in sys.argv) and "--no-overlay" not in sys.argv
    server = CompanionServer(port=8135, enable_overlay=has_overlay)
    server.start()
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\nMenghentikan server...")
        server.stop()
        print("Server dihentikan.")
