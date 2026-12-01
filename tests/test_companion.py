"""Unit and Integration Tests for Bluey Desktop Companion (Cross-Platform)."""

import base64
import json
import os
import socket
import sys
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from desk.companion.cloudflare_ai import get_cloudflare_reply
from desk.companion.mouse_tracker import MouseTracker
from desk.companion.screen_vision import analyze_vision, capture_around_cursor, image_to_base64
from desk.companion.server import CompanionServer, WebSocketFrame


class TestMouseTracker(unittest.TestCase):
    def test_initialization(self):
        tracker = MouseTracker(fps=20)
        self.assertGreater(tracker.screen_width, 0)
        self.assertGreater(tracker.screen_height, 0)
        self.assertIn(tracker.platform, ("Windows", "macOS", "Linux", sys.platform))

    def test_normalization(self):
        tracker = MouseTracker()
        norm_x, norm_y = tracker.get_normalized_position()
        self.assertGreaterEqual(norm_x, 0)
        self.assertLessEqual(norm_x, 1000)
        self.assertGreaterEqual(norm_y, 0)
        self.assertLessEqual(norm_y, 1000)

    def test_start_and_stop(self):
        tracker = MouseTracker(fps=30)
        events = []

        def callback(nx, ny, rx, ry):
            events.append((nx, ny))

        tracker.start(callback)
        time.sleep(0.1)
        tracker.stop()
        self.assertFalse(tracker._running)


class TestScreenVision(unittest.TestCase):
    def test_capture_and_crop(self):
        img = capture_around_cursor(200, 200, box_size=150)
        self.assertIsNotNone(img)
        self.assertEqual(img.size, (150, 150))
        img.close()

    def test_base64_encoding(self):
        img = capture_around_cursor(100, 100, box_size=100)
        b64 = image_to_base64(img)
        img.close()
        self.assertIsInstance(b64, str)
        self.assertGreater(len(b64), 100)
        decoded = base64.b64decode(b64)
        self.assertGreater(len(decoded), 0)

    def test_base64_encoding_rgba_macos(self):
        from PIL import Image
        rgba = Image.new("RGBA", (64, 64), (10, 20, 30, 128))
        b64 = image_to_base64(rgba, format="JPEG")
        rgba.close()
        self.assertGreater(len(base64.b64decode(b64)), 0)

    def test_analyze_vision_fallback_without_key(self):
        img = capture_around_cursor(100, 100, box_size=100)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False):
            with mock.patch("desk.companion.screen_vision._load_env_file"):
                res = analyze_vision(img, "Tes pertanyaan")
        self.assertIsInstance(res, str)
        self.assertGreater(len(res), 5)


class TestCloudflareFallback(unittest.TestCase):
    def test_returns_none_without_credentials(self):
        with mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "", "CLOUDFLARE_API_TOKEN": ""}, clear=False):
            self.assertIsNone(get_cloudflare_reply("halo"))


class TestWebSocketFrame(unittest.TestCase):
    def test_encode_and_decode(self):
        test_msg = "Halo Bluey!"
        encoded = WebSocketFrame.encode(test_msg)
        self.assertGreater(len(encoded), len(test_msg))

        mask = b"\x12\x34\x56\x78"
        raw_payload = test_msg.encode("utf-8")
        masked_payload = bytes(b ^ mask[i % 4] for i, b in enumerate(raw_payload))
        client_frame = bytes([0x81, 0x80 | len(raw_payload)]) + mask + masked_payload

        decoded_text, opcode, remaining = WebSocketFrame.decode(client_frame)
        self.assertEqual(opcode, 0x1)
        self.assertEqual(decoded_text, test_msg)
        self.assertEqual(len(remaining), 0)


class TestCompanionServerIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = 8139
        cls.server = CompanionServer(host="127.0.0.1", port=cls.port, enable_overlay=False)
        cls.server.start()
        time.sleep(0.25)

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()
        time.sleep(0.15)

    def test_static_files_served(self):
        url = f"http://127.0.0.1:{self.port}/"
        with urllib.request.urlopen(url, timeout=3) as resp:
            content = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("Bluey", content)
            self.assertIn("bluey-canvas", content)
            self.assertIn("manifest.webmanifest", content)

    def test_manifest_served(self):
        url = f"http://127.0.0.1:{self.port}/manifest.webmanifest"
        with urllib.request.urlopen(url, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 200)
            self.assertEqual(data["short_name"], "Bluey")

    def test_api_status_and_cors(self):
        url = f"http://127.0.0.1:{self.port}/api/status"
        with urllib.request.urlopen(url, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
            self.assertEqual(data["status"], "online")
            self.assertIn("platform", data)
            self.assertIn("mouse", data)

    def test_cors_options_preflight(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/ask", method="OPTIONS")
        with urllib.request.urlopen(req, timeout=3) as resp:
            self.assertEqual(resp.status, 204)
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")

    def test_api_ask(self):
        url = f"http://127.0.0.1:{self.port}/api/ask"
        req = urllib.request.Request(
            url,
            data=json.dumps({"query": "Halo Bluey"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 200)
            self.assertIn("reply", data)
            self.assertIn("Halo", data["reply"])

    def test_websocket_handshake(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect(("127.0.0.1", self.port))

        key = base64.b64encode(b"0123456789abcdef").decode("utf-8")
        handshake = (
            f"GET /ws HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{self.port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        s.sendall(handshake.encode("utf-8"))

        resp = s.recv(1024).decode("utf-8", errors="replace")
        self.assertIn("101 Switching Protocols", resp)
        self.assertIn("Sec-WebSocket-Accept", resp)

        time.sleep(0.1)
        data = s.recv(1024)
        self.assertGreater(len(data), 0)
        s.close()


class TestExecutor(unittest.TestCase):
    @mock.patch("desk.companion.executor.physically_glide_and_click")
    @mock.patch("desk.companion.executor.launch_url", return_value=True)
    def test_youtube_action(self, mock_launch, mock_glide):
        from desk.companion.executor import execute_desktop_action
        executed, reply = execute_desktop_action("buka youtube")
        self.assertTrue(executed)
        self.assertIn("YouTube", reply)
        mock_launch.assert_called_once_with("https://www.youtube.com")
        mock_glide.assert_called_once()

    @mock.patch("desk.companion.executor.physically_glide_and_click")
    @mock.patch("desk.companion.executor.launch_url", return_value=True)
    def test_youtube_search_action(self, mock_launch, mock_glide):
        from desk.companion.executor import execute_desktop_action
        executed, reply = execute_desktop_action("putar lofi hip hop di youtube")
        self.assertTrue(executed)
        self.assertIn("lofi hip hop", reply)
        self.assertIn("search_query=", mock_launch.call_args[0][0])

    @mock.patch("desk.companion.executor.physically_glide_and_click")
    @mock.patch("desk.companion.executor.launch_url", return_value=True)
    def test_google_search_action(self, mock_launch, mock_glide):
        from desk.companion.executor import execute_desktop_action
        executed, reply = execute_desktop_action("cari tutorial python di google")
        self.assertTrue(executed)
        self.assertIn("tutorial python", reply)
        self.assertIn("google.com/search", mock_launch.call_args[0][0])

    @mock.patch("desk.companion.executor.physically_glide_and_click")
    @mock.patch("desk.companion.executor._launch_system_app", return_value=(True, "Editor teks dibuka!"))
    def test_system_app_action(self, mock_app, mock_glide):
        from desk.companion.executor import execute_desktop_action
        executed, reply = execute_desktop_action("buka notepad")
        self.assertTrue(executed)
        mock_app.assert_called_once_with("notepad")

    @mock.patch("desk.companion.executor.physically_glide_and_click")
    def test_center_cursor_action(self, mock_glide):
        from desk.companion.executor import execute_desktop_action
        executed, reply = execute_desktop_action("gerak ke tengah layar")
        self.assertTrue(executed)
        self.assertIn("tengah", reply)
        mock_glide.assert_called_once()

    def test_non_action_fallback(self):
        from desk.companion.executor import execute_desktop_action
        executed, reply = execute_desktop_action("cuaca hari ini gimana?")
        self.assertFalse(executed)
        self.assertEqual(reply, "")


if __name__ == "__main__":
    unittest.main()
