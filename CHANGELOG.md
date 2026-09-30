# Changelog

Perubahan penting LifeOS. Format mengikuti
[Keep a Changelog](https://keepachangelog.com/id/1.1.0/); nomor versi sama
dengan `APP_VERSION` di `core/config.py`.

## [1.0.0] - 2026-09-30

Rilis pertama. Sebelum tanggal ini riwayat perubahan belum diarsipkan di sini —
detailnya ada di `git log`.

### Ditambahkan

- **Asisten desktop** (`desk/`): overlay kucing transparan di atas semua jendela
  (selalu topmost), skin `kucing` / `komik` / `aplikasi`, chat dengan otak
  jawaban yang sama seperti Telegram & dashboard, integrasi fokus live.
- **Ukuran**: satu faktor `kscale` untuk seluruh asisten — preset
  **100% / 66% / 33%** (tombol 📐), seret grip untuk bebas (clamp `0,33`–`2,2`),
  klik ganda grip = reset. Tersimpan di `~/.lifeos/kscale.txt`.
- **Layar pilih karakter** (Iron Cat / Bunny): digambar 100% oleh kode canvas
  (panel, pita judul, kartu + podium, piringan nama, panah, tombol Choose),
  hanya memakai `cat.png` & `bunny.png`, ikut otomatis saat ukuran overlay
  berubah, di-clamp supaya selalu muat layar.
- **Kustom tema**: preset Bunny, wallpaper sidebar, foto profil, idle GIF,
  bubble sapaan & kartu motivasi (warna/teks) — semuanya di `theme.json`.
- **Hotkey global `Ctrl+Alt+K`** — toggle: tekan saat sembunyi = tampilkan,
  tekan saat tampil = sembunyikan (edge-triggered, tahan tombol tidak nembak)
  + ikon tray (Buka LifeOS, Overlay kucing, Keluar).
- **`lifeos backup` / `lifeos restore`** — cadangkan `~/.lifeos` (DB lewat API
  backup SQLite, WAL/SHM dibersihkan) ke zip; `secrets.json` hanya ikut kalau
  `--with-secrets`; restore menolak selama daemon hidup dan membuat cadangan
  pengaman lebih dulu. Implementasi di `core/backup.py`.
- **`lifeos --version`**.
- **4 pemeriksaan `lifeos doctor` baru**: `Daemon (dashboard)`,
  `Asisten desktop` (PID), `Hotkey Ctrl+Alt+K` (jendela "LifeOS Hotkey" — hanya
  ada kalau `RegisterHotKey` sukses), `Launcher VBS` (deteksi BOM).
- **Log crash asisten** `~/.lifeos/logs/assistant.log` (rotasi 512 KB): merekam
  exception di `__main__` dan di callback Tk (`report_callback_exception`) —
  penyebab paling sering jendela hilang tanpa bekas karena berjalan tanpa
  console.
- **10 suite verifikasi** (317 pemeriksaan lokal / 320 mode CI) di `tests/`
  dengan `tests/run_all.py` (memulihkan `~/.lifeos` setelah jalan) dan
  `tests/secret_scan.py` (memastikan tak ada token/key yang masuk repo).
- **GitHub Actions** `.github/workflows/ci.yml`: kompilasi semua `.py`,
  pyflakes, pemindai rahasia, seluruh suite di runner Windows.
- **`requirements.txt`**: Pillow + pystray (asisten desktop) + pyflakes (CI).
- **Dokumentasi**: `docs/asisten-desktop.md`, README (bagian Asisten desktop,
  perintah backup/restore, troubleshooting).

### Diperbaiki

- **Dialog Windows Script Host `800A0408` (Invalid character) tiap login** —
  `install/install.ps1` menulis `lifeos-daemon.vbs` dengan BOM
  (`New-Object System.Text.UTF8Encoding $true`). Kini ditulis **tanpa BOM**,
  dan BOM dibersihkan dari berkas yang sudah terlanjur ada.
- **`lifeos sessions` tanpa `--agent` selalu crash** — dua bug berlapis:
  typo `for rec in rec` (nama tak terdefinisi), lalu `SessionRecord` dipakai
  seolah dict (`.get()`); kini dikonversi lewat `to_row()`.
- Tombol `−` / `✕` kembali berfungsi di skin kucing (kucing hanya
  menyembunyikan — proses tetap hidup agar bisa dipanggil lagi via tray /
  Ctrl+Alt+K).
- Otak jawaban mengambil konteks fokus yang sedang live; menu Bunny terbaca;
  bubble chat tidak lagi menembus toolbar.
- Preset Bunny memakai latar warna polos (sebelumnya tembus).
- 5 temuan pyflakes dibersihkan (f-string tanpa placeholder, impor mati,
  variabel mati).
- **Suite yang dijalankan langsung tidak lagi menimpa state pengguna.**
  `python tests/verify_cs_scale.py` (tanpa runner) dulu menulis
  `kscale.txt`/`skin.txt`/`theme.json` dan tidak pernah mengembalikannya —
  preset ukuran 66% pernah hilang diam-diam menjadi 33%. Kini tiap suite
  memanggil jaring pengaman `tests/_state.py`: snapshot saat mulai,
  pemulihan otomatis saat proses keluar (sukses maupun gagal).

### Diubah

- `desk/assistant.py` **dipecah murni secara struktural** 3.311 → 2.370 baris
  menjadi `uikit.py`, `theme.py`, `charselect.py`, `hotkey.py`, `tray.py`
  (mixin + impor datar) — perilaku tidak berubah, diverifikasi ulang seluruh
  suite (317 lokal / 320 mode CI). `THEME` kini dimutasi di tempat, bukan
  di-rebind, supaya seluruh modul
  melihat objek yang sama.
- Uji dibuat **tidak lagi bergantung mesin**: ukuran layar pilih karakter
  dihitung dari rumus clamp (runner 1024×768), cek fokus/snippet dilewati bila
  tak ada data aktivitas, kunci API disediakan semu, stdout dipaksa UTF-8
  (cp1252 membuat print emoji crash di Actions).

### Keamanan & CI

- Pemindaian rahasia jadi langkah CI, dijalankan juga lokal.
- Gerbang **pyflakes** (`desk`, `lifeos.py`, `core/backup.py`, `tests`)
  menangkap nama tak terdefinisi — risiko utama pemekaran berkas semacam ini.
