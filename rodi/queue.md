# Antrean Rodi — satu baris `- [ ]` = satu sesi `opencode run`.
#
# Aturan: tulis prompt yang sudah disetujui. Rodi mengambil dari atas.
#   - [ ]  belum jalan          - [x]  selesai
#   - [!]  gagal/timeout        - [SKIP-BAHAYA]  ditolak blocklist
# Baris `manual:` dilewati (untuk manusia, bukan rodi).

- [x] Ronda: baca `python lifeos.py tasks --status open`, untuk tiap tugas lewat jatuh tempo kirim 1 pesan ringkas via `python lifeos.py telegram send`, lalu catat dengan `python lifeos.py log --source rodi`. Jangan tandai done tanpa bukti selesai. (selesai 21:01)
- [x] Review 3 file dirty (core/server.py, notify/brain.py, notify/telegram.py): baca diff `git diff`, pastikan tak ada bug/regressi, jalankan `python tests/run_all.py`, laporkan hasil. Jangan commit. (selesai 21:13)
- [ ] manual: rilis GitHub + landing Asya (dikerjakan sesi interaktif, bukan rodi).
