"""Suite: perintah Telegram /memori, /riwayat, /catatan (riwayatvault).

Menutup permintaan 2 Okt: "memory & task kok belum ada banyak... di tele dan
aplikasi desktop" — user harus bisa melihat semua yang tersimpan dari HP.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from notify.telegram import TelegramBot

FAILS = PASS = 0


def ck(name, cond, info=""):
    global PASS, FAILS
    if cond:
        PASS += 1
        print("OK   " + name + ("" if info == "" else f"   [{str(info)[:60]}]"))
    else:
        FAILS += 1
        print("FAIL " + name + ("" if info == "" else f"   [{str(info)[:60]}]"))


b = TelegramBot.__new__(TelegramBot)
b.chat_id = "1"
b._handlers = {}
b._register_handlers()

for cmd in ("/memori", "/riwayat", "/catatan"):
    ck(f"perintah {cmd} terdaftar", cmd in b._handlers)

mem = b._cmd_memori("")
ck("/memori menampilkan insight", "Insight" in mem)
ck("/memori menampilkan log kerja", "Log kerja" in mem)
ck("/memori menampilkan obrolan", "Obrolan terakhir" in mem)
ck("/memori menampilkan tugas", "Tugas terbuka" in mem)
ck("/memori menyebut lokasi vault", "Vault:" in mem)

r_today = b._cmd_riwayat("")
ck("/riwayat tanpa argumen menampilkan hari ini",
   r_today.startswith("📅") and "📅 *2026-" in r_today, r_today[:50])
ck("/riwayat isi catatan tidak kosong", len(r_today) > 100, len(r_today))

r_list = b._cmd_riwayat("bukan-tanggal")
ck("/riwayat input ngawur memberi daftar", "Riwayat harian" in r_list)
r_missing = b._cmd_riwayat("1999-01-01")
ck("/riwayat tanggal tak ada = pesan jelas", "Tidak ada catatan" in r_missing)

c = b._cmd_catatan("wiki")
ck("/catatan mencari di vault", "Hasil" in c or "Tak ada" in c, c[:40])
ck("/catatan tanpa argumen = format", "Format" in b._cmd_catatan(""))

help_text = b._cmd_help("")
ck("/help menyebut /memori", "/memori" in help_text)
ck("/help menyebut /riwayat", "/riwayat" in help_text)
ck("/help menyebut /catatan", "/catatan" in help_text)

print(f"\n{PASS} PASS / {FAILS} FAIL (total {PASS + FAILS})")
sys.exit(1 if FAILS else 0)