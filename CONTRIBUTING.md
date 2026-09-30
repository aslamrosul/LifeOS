# Berkontribusi

Terima kasih sudah mau ikut membangun LifeOS. Aturannya pendek:

## Alur

1. Fork → branch (`fitur/...` atau `fix/...`) → pull request ke `main`.
2. CI harus hijau: kompilasi, pyflakes, secret scan, dan suite `tests/run_all.py`.
3. Satu PR = satu perubahan. Tulis *kenapa*, bukan cuma *apa*.

## Aturan kode

- **Python stdlib saja** untuk inti (CLI, daemon, dashboard, Telegram).
  Dependensi baru (mis. Pillow/pystray) hanya untuk asisten desktop dan wajib
  dicatat di `requirements.txt` + README.
- Tanpa panggilan OS mentah di luar `core/compat.py` — semua cabang
  Windows/Linux/macOS lewat modul itu.
- Setiap penulisan note pakai tulis-atomik (`*_atomic_write` di
  `core/vault.py`).
- Secret tidak pernah di-log, di-print, atau masuk fixture tes. Jalankan
  `python tests/secret_scan.py` sebelum push.
- Uji baru masuk `tests/verify_*.py` dan didaftarkan di `tests/run_all.py`
  dengan tag platform yang benar (`any` / `gui` / `win32`).

## Rilis

Rilis = tag `v*` (mis. `v1.1.0`): naikkan `APP_VERSION` di `core/config.py`,
catat di `CHANGELOG.md`, lalu `git tag v1.1.0 && git push origin main v1.1.0`.
Workflow `Rilis` membangun EXE Windows + tarball macOS/Linux otomatis.
