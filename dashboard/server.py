#!/usr/bin/env python3
"""server.py — Dashboard LifeOS: http.server stdlib di 127.0.0.1:8130.

Endpoint:
    /             -> index.html (file statis di folder yang sama)
    /api/stats    -> JSON: insight, inbox, logbook bulan berjalan, 7 daily note terakhir

Cara pakai: python server.py   (lalu buka http://127.0.0.1:8130)
Berhenti: Ctrl+C.
"""

import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json

HOST = "127.0.0.1"
PORT = 8130

BASE_DIR = Path(__file__).resolve().parent
VAULT = Path(r"D:\ObsidianVault")
DIR_INBOX = VAULT / "00_Inbox"
DIR_DAILY = VAULT / "10_Daily"
DIR_LOGBOOK = VAULT / "40_Logbook"
DIR_INSIGHT = VAULT / "50_Insights"


def daftar_md(folder):
    """Daftar file .md dalam folder (tanpa rekursi), [] bila folder hilang."""
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if p.suffix == ".md"), key=lambda p: p.name)


def hitung_item(path):
    """Jumlah baris item ('- ...') dalam satu file markdown."""
    try:
        return sum(1 for baris in path.read_text(encoding="utf-8").splitlines()
                   if baris.lstrip().startswith("- "))
    except OSError:
        return 0


def kumpulkan_stat():
    kini = datetime.date.today()
    prefix_bulan = kini.strftime("%Y-%m")

    insight = daftar_md(DIR_INSIGHT)
    inbox = daftar_md(DIR_INBOX)
    logbook_bulan = [p.name for p in daftar_md(DIR_LOGBOOK)
                     if p.name.startswith(prefix_bulan)]

    daily = daftar_md(DIR_DAILY)[-7:][::-1]  # 7 terbaru, urutan menurun
    return {
        "insights": len(insight),
        "inbox_belum_diproses": len(inbox),
        "logbook": {
            "bulan": prefix_bulan,
            "ada": len(logbook_bulan) > 0,
            "berkas": logbook_bulan,
        },
        "daily_terakhir": [
            {"tanggal": p.stem, "jumlah_item": hitung_item(p)} for p in daily
        ],
        "diperbarui": datetime.datetime.now().isoformat(timespec="seconds"),
    }


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == "/api/stats":
            body = json.dumps(kumpulkan_stat(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()

    def log_message(self, fmt, *args):  # log ringkas ke stdout
        print("LifeOS: " + fmt % args)


def main():
    handler = partial(Handler, directory=str(BASE_DIR))
    with ThreadingHTTPServer((HOST, PORT), handler) as httpd:
        print("Dashboard LifeOS: http://{}:{}  (Ctrl+C untuk berhenti)".format(HOST, PORT))
        httpd.serve_forever()


if __name__ == "__main__":
    main()
