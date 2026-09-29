#!/usr/bin/env python3
"""send-telegram.py — Kirim pesan via Bot API Telegram, stdlib saja (urllib).

Cara pakai:
    $env:TELEGRAM_BOT_TOKEN = "123456:ABC..."   # token dari @BotFather
    $env:TELEGRAM_CHAT_ID = "123456789"         # chat id tujuan
    python send-telegram.py "pesan yang mau dikirim"

Token & chat ID dibaca dari environment, TIDAK di-hardcode.
Bila env belum diset: cetak instruksi dan keluar dengan kode 0 (bukan error).
"""

import json
import os
import sys
import urllib.request


def kirim_pesan(token, chat_id, pesan, timeout=20):
    """Kirim pesan teks, kembalikan (status_http, hasil_json)."""
    url = "https://api.telegram.org/bot{}/sendMessage".format(token)
    data = json.dumps({"chat_id": chat_id, "text": pesan}).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def main(argv):
    if len(argv) < 2 or not argv[1].strip():
        print('Cara pakai: python send-telegram.py "isi pesan"')
        return 2
    pesan = argv[1]

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID belum diset — mode instruksi:")
        print("1. Buat bot via @BotFather di Telegram, salin tokennya.")
        print("2. Kirim satu pesan ke bot itu, lalu buka di browser:")
        print("   https://api.telegram.org/bot<TOKEN>/getUpdates")
        print("   catat angka 'chat' -> 'id' sebagai chat ID.")
        print("3. Di PowerShell, set environment lalu kirim:")
        print('   $env:TELEGRAM_BOT_TOKEN = "token-dari-botfather"')
        print('   $env:TELEGRAM_CHAT_ID = "chat-id-kamu"')
        print('   python send-telegram.py "halo dari LifeOS"')
        return 0

    try:
        status, hasil = kirim_pesan(token, chat_id, pesan)
    except Exception as exc:  # mis. tidak ada internet / token salah
        print("Gagal mengirim: {}".format(exc))
        return 1
    if hasil.get("ok"):
        print("Terkirim (message_id={}).".format(hasil["result"]["message_id"]))
        return 0
    print("API Telegram menolak (http={}): {}".format(status, hasil))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
