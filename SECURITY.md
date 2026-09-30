# Keamanan

LifeOS menyimpan token bot Telegram dan kunci API di `~/.lifeos/secrets.json`
(bukan di repo). Kalau kamu menemukan celah keamanan, **jangan buka issue
publik** — kirim lewat [Security Advisory](../../security/advisories/new)
repo ini.

## Yang dijamin

- Secret tidak pernah masuk log, vault, atau respons API (`core/log.py`
  menyaring pola token Telegram/OpenAI/GitHub/AWS/Google/JWT di setiap baris).
- `tests/secret_scan.py` + job CI menolak commit yang mengandung pola secret.
- Dashboard hanya bind loopback (`127.0.0.1`) dan menolak header `Host`
  non-lokal (anti DNS-rebinding).
- Restore menolak berjalan selama daemon hidup dan selalu membuat cadangan
  pengaman lebih dulu.

## Melapor

Sertakan: versi (`lifeos --version`), OS, langkah reproduksi, dan dampak.
Kami targetkan respons awal **≤ 72 jam** dan perbaikan **≤ 14 hari** untuk
isu berdampak tinggi.
