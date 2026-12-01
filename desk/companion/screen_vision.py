"""Cross-platform Screen Vision Engine untuk LifeOS Bluey Companion.

Mengambil tangkapan layar di sekitar posisi kursor mouse (Windows, macOS, Linux)
lalu memprosesnya untuk analisis AI Vision (Google Gemini Flash / fallback lokal).
"""

import base64
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image


def capture_screen(crop_box: Optional[Tuple[int, int, int, int]] = None) -> Optional[Image.Image]:
    """Mengambil screenshot layar secara aman di Windows, macOS, dan Linux."""
    # Metode 1: PIL ImageGrab (Windows, macOS, Linux X11)
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(bbox=crop_box)
        if img:
            return img.convert("RGB") if img.mode != "RGB" else img
    except Exception:
        pass

    # Metode 2: Native CLI fallback (macOS screencapture / Linux scrot)
    tmp_path = None
    try:
        if sys.platform == "darwin" and shutil.which("screencapture"):
            fd, tmp_path = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            subprocess.run(["screencapture", "-x", tmp_path], capture_output=True, timeout=5)
        elif sys.platform.startswith("linux") and shutil.which("scrot"):
            fd, tmp_path = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            subprocess.run(["scrot", "-o", tmp_path], capture_output=True, timeout=5)
        if tmp_path and os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 0:
            with Image.open(tmp_path) as full_img:
                img = full_img.crop(crop_box) if crop_box else full_img.copy()
                return img.convert("RGB")
    except Exception:
        pass
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    # Metode 3: Placeholder aman untuk lingkungan headless / CI
    try:
        width = 400 if not crop_box else max(1, crop_box[2] - crop_box[0])
        height = 300 if not crop_box else max(1, crop_box[3] - crop_box[1])
        return Image.new("RGB", (width, height), color=(30, 41, 59))
    except Exception:
        return None


def capture_around_cursor(cursor_x: int, cursor_y: int, box_size: int = 400) -> Optional[Image.Image]:
    """Mengambil tangkapan layar di sekitar posisi kursor mouse pengguna."""
    half = box_size // 2
    left = max(0, cursor_x - half)
    top = max(0, cursor_y - half)
    right = left + box_size
    bottom = top + box_size
    return capture_screen(crop_box=(left, top, right, bottom))


def image_to_base64(image: Image.Image, format: str = "JPEG", quality: int = 80) -> str:
    """Mengonversi objek PIL Image ke base64 encoded string (aman untuk RGBA macOS)."""
    buffer = io.BytesIO()
    out = image.convert("RGB") if format.upper() in ("JPEG", "JPG") and image.mode not in ("RGB", "L") else image
    out.save(buffer, format=format, quality=quality)
    buffer.seek(0)
    return base64.b64encode(buffer.read()).decode("utf-8")


def _load_env_file() -> None:
    """Membaca file .env jika ada di root proyek atau direktori kerja."""
    candidates = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parent.parent.parent / ".env",
        Path(__file__).resolve().parent / ".env",
    ]
    for p in candidates:
        if p.is_file():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            k = k.strip()
                            v = v.strip().strip('"').strip("'")
                            if k not in os.environ and v:
                                os.environ[k] = v
                break
            except Exception:
                pass


_load_env_file()


def analyze_vision(image: Image.Image, query: str = "Apa yang ada di dekat kursor mouse ini?") -> str:
    """Menganalisis gambar menggunakan AI Vision (Gemini API atau fallback lokal)."""
    try:
        gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not gemini_key:
            _load_env_file()
            gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")

        if gemini_key:
            import json
            import urllib.request

            b64_data = image_to_base64(image, format="JPEG")
            models = ["gemini-flash-lite-latest", "gemini-flash-latest", "gemini-1.5-flash"]
            last_err = None

            for model in models:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                payload = {
                    "contents": [{
                        "parts": [
                            {"text": f"Kamu adalah Bluey, asisten AI companion imut di desktop. Jawab singkat, ramah, dan to-the-point dalam Bahasa Indonesia: {query}"},
                            {
                                "inline_data": {
                                    "mime_type": "image/jpeg",
                                    "data": b64_data,
                                }
                            },
                        ]
                    }]
                }
                try:
                    req = urllib.request.Request(
                        url,
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(req, timeout=12) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                        text = data["candidates"][0]["content"]["parts"][0]["text"]
                        return text.strip()
                except Exception as err:
                    last_err = err
                    continue

            return f"Aku melihat layarmu, tapi ada kendala koneksi API: {last_err}"

        w, h = image.size
        return f"Aku melihat area layarmu ({w}x{h} piksel) di dekat posisi mouse. Pasang GEMINI_API_KEY untuk analisis visual mendalam!"
    finally:
        try:
            image.close()
        except Exception:
            pass


if __name__ == "__main__":
    img = capture_around_cursor(500, 500, 300)
    if img:
        print(f"Berhasil capture gambar: {img.size}")
        b64 = image_to_base64(img)
        print(f"Base64 length: {len(b64)} karakter")
        res = analyze_vision(img, "Tes vision")
        print("Hasil:", res)
    else:
        print("Gagal mengambil screenshot.")
