# Changelog

Perubahan penting LifeOS. Format mengikuti
[Keep a Changelog](https://keepachangelog.com/id/1.1.0/); nomor versi sama
dengan `APP_VERSION` di `core/config.py`.

## [1.8.0] - 2026-12-01

### Ditambahkan

- **Aplikasi Native 5 Platform (`app/` — Android, iOS, macOS, Windows, Linux)**:
  - Aplikasi Flutter adaptif (`NavigationRail` untuk desktop/tablet dan `NavigationBar` untuk ponsel iOS/Android) dengan tema instrumen gelap & terang selaras dashboard web.
  - Fitur penuh: ringkasan Hari Ini + trigger scan, manajemen Tugas bahasa Indonesia, Catat Insight + Chat LifeOS + Pencarian Vault, Workspace (Agent AI, Repository Git, Sesi), serta klien **Bluey Companion 3D** via WebSocket.
  - Konfigurasi izin jaringan lokal untuk Android (`INTERNET`, `usesCleartextTraffic`), iOS (`NSLocalNetworkUsageDescription`, `NSAllowsLocalNetworking`), dan macOS (`com.apple.security.network.client`).
  - Lulus `flutter analyze --fatal-infos` dan suite unit + widget test (desktop 1280px & mobile 390px).
- **Mode LAN Pairing Aman & Dashboard PWA Mobile (`iOS` & `Android`)**:
  - `lifeos serve --lan` dan `lifeos mobile pair | status | rotate` dengan autentikasi Bearer token (`LIFEOS_API_TOKEN` di `~/.lifeos/secrets.json`), validasi private host anti DNS-rebinding (`core.compat.is_private_host`), header CORS, dan endpoint `/api/health` + `/api/mobile/info`.
  - Dashboard `web/` kini dapat dipasang sebagai PWA (`manifest.webmanifest`, `sw.js`, `icon.svg`, safe-area viewport, dan auto-capture `?token=`).
  - Suite lintas platform baru `tests/verify_mobile_api.py` (35 pemeriksaan).
- **Bluey Desktop Companion Lintas Platform (`desk/companion/`)**:
  - Pelacak mouse tanpa dependensi eksternal di **Windows** (Win32), **macOS** (CoreGraphics), dan **Linux** (X11 `libX11.so.6` + fallback `xdotool`).
  - Executor aplikasi & browser lintas OS, overlay aman lintas platform, peluncur `run_companion.sh`, CLI `lifeos companion`, serta penghapusan kredensial hardcoded.
  - Suite `tests/test_companion.py` terdaftar di `tests/run_all.py` (tag `any`, 20 uji).
- **CI 5 Platform & Dokumentasi**:
  - `.github/workflows/ci.yml` kini memverifikasi Python (Windows/Linux/macOS) dan build Flutter (Android APK, iOS `--no-codesign`, macOS, Windows, Linux).
  - `.github/workflows/release.yml` ikut membangun `lifeos-android.apk`.
  - Panduan lengkap di `docs/multi-platform.md`.

## [1.7.0] - 2026-10-06

### Diperbaiki

- **Shift Rodi yang sudah dicentang off tidak lagi jalan sendiri** (tiga lapis):
  - `jam.ps1 -Aksi pasang -Apply` kini **sinkron penuh**: task nonaktif dan
    task yatim (shift sudah dihapus dari `shifts.json`) **dicopot** dari Task
    Scheduler — dulu hanya dilewatkan, sehingga `LifeOS-Rodi` / `LifeOS-Rodi-Pagi`
    tetap `Ready` dan tetap jalan tiap hari.
  - Tombol **Terapkan** di laci menyimpan dulu isian laci (`Simpan jam`) sebelum
    memanggil `jam.ps1`. Dulu centang `aktif` boleh dilepas tanpa tersimpan,
    sehingga nilai lama yang dipasang.
  - `rodi.ps1` mengecek `shifts.json` sebelum mulai: semua shift nonaktif, atau
    jendela yang sedang berjalan nonaktif → berhenti. Rem kedua kalau task lama
    masih tersangkut.
  - Tombol `x` (hapus shift) ikut menyinkronkan scheduler, tidak meninggalkan
    task yatim. `jam.ps1 -Aksi status` memberi peringatan kalau masih ada task
    yang terpasang padahal shift-nya nonaktif.
- **`Ctrl+Alt+K` tidak lagi mati diam-diam setelah reboot**: autostart login
  dulu hanya menyalakan daemon, padahal `RegisterHotKey` dipegang proses asisten.
  `install.ps1 -AutoStart` kini memasang `Startup\LifeOS-Assistant.vbs`
  (batalkan dengan `-NoAssistant`), dan `lifeos doctor` punya baris
  `Asisten autostart`.
- **`lifeos doctor` tidak lagi menyesatkan di build exe**: `lifeos.exe` memang
  tidak membawa `desk/assistant.py` (Pillow/pystray dikecualikan), tapi doctor
  menyarankan `desk/start-assistant.vbs` yang tidak pernah ada di instalasi itu.
  Baris `Asisten desktop` / `Hotkey Ctrl+Alt+K` kini menyebut build exe apa
  adanya, dan halaman terakhir wizard setup ikut memberi tahu.
- **Dua daemon tak lagi hidup berdampingan**: `lifeos serve` kedua keluar
  sendiri (kunci `~/.lifeos/state/daemon.lock` + cek dashboard hidup). Peluncur
  lama memang menduplikasi (VBS Startup + scheduled task tiap logon/tiap 30
  menit) sehingga long-poll Telegram berebut `getUpdates` dan memuntahkan
  `409 Conflict` terus-menerus. Paksa dengan `lifeos serve --force`.

### Ditambahkan

- **`lifeos assistant start | stop | status`** — menyalakan/mematikan/mengecek
  asisten desktop tanpa menghafal path. `start` memakai `pythonw.exe` (tanpa
  jendela konsol), memeriksa prasyarat `tkinter` + Pillow, dan melapor apakah
  jendela `LifeOS Hotkey` sudah terdaftar. Keluaran proses →
  `~/.lifeos/logs/assistant.out`.
- `core.compat.pid_alive()` — cek proses hidup di Windows tanpa risiko
  membunuhnya (`os.kill(pid, 0)` di Windows justru = `TerminateProcess`).
- Build exe sadar diri: `core.compat.IS_FROZEN` dipakai `launcher_hint()` dan
  wizard supaya tidak menjanjikan kucing pada instalasi yang tak membawanya.

- **Pipeline konten LinkedIn semi-otomatis** (`lifeos linkedin`):
  - `analyze`/`scrape` — simpan **struktur** postingan lain (hook, paragraf,
    list, CTA); frasa tidak pernah disalin. `scrape` memakai Playwright secara
    malas (opsional) dan jatuh ke tempel manual saat kena login wall.
  - `ideas`/`seed` — bank ide berbasis bukti repo; `seed --dir` mengimpor
    50 ide + 10 post final dari laporan riset.
  - `draft` — draf dari ide lewat rantai model `notify/brain.py`.
  - `propose` — usulkan ~2 post/minggu (rotasi pilar) + tombol Telegram
    `li_ok:`/`li_no:` untuk approve/reject.
  - `schedule` → `publish` (isi clipboard + buka composer; **Anda** yang
    menekan publish) → `published` → `metrics`.
  - Metrik yang tidak diketik pengguna tetap `DATA NOT PUBLICLY AVAILABLE`.
- **Panel LinkedIn di dashboard** (`/api/linkedin` + tombol nav): antrean post,
  bank ide, pola struktur, jadwal, dan pencatatan metrik dari browser.
- Tabel `li_patterns`, `li_ideas`, `li_posts` di `core/db.py` (tanpa bump
  skema — `CREATE TABLE IF NOT EXISTS`).
- Suite baru `verify_linkedin.py` (lintas platform, ~45 cek).

## [1.6.1] - 2026-10-02

### Diperbaiki

- **`lifeos agents` tidak lagi menggantung saat index kosong**: pemindaian
  otomatis dibatasi ke tahap `agents` (dulu ikut `repos` yang bisa eating
  puluhan detik). Full scan tetap via `lifeos scan`.

## [1.6.0] - 2026-10-02

### Ditambahkan

- **Memories desktop ikut lengkap**: halaman itu sekarang menampilkan
  insight + log kerja + obrolan terakhir + tugas terbuka (cermin `/memori`),
  bukan cuma insight. Suite baru `verify_memories.py`.
- **Telegram bisa melihat semuanya dari HP**:
  - `/memori` — insight + log kerja + obrolan terakhir + tugas terbuka.
  - `/riwayat [tanggal]` — isi catatan harian (tanpa argmen = hari ini).
  - `/catatan <kata>` — cari di vault.
  - Ketiganya terdaftar di `/help` dan ditutup suite baru
    (`verify_telegram_memory.py`, 17 cek).

## [1.5.0] - 2026-10-02

### Ditambahkan

- **Satu percakapan, bukan tiga**: pesan dari desktop/dashboard kini juga
  **terkirim ke Telegram** (`brain._mirror_to_telegram`), dan pesan dari
  Telegram masuk feed desktop secara live. Percakapan yang sama mengikuti
  pengguna dari HP ke laptop tanpa restart.
- `verify_chatsync.py` +2 pemeriksaan untuk cermin dua arah.

## [1.4.1] - 2026-10-02

### Ditambahkan

- **Sinkron chat live**: desktop menampilkan obrolan baru dari
  Telegram/dashboard **selagi aplikasi terbuka** (ceking tiap ~3 detik,
  pesan milik desktop sendiri tidak didobel).
- **Jam asli pada riwayat** (label `Telegram` sebagai asal, bukan jam muat).
- **Halaman Riwayat** di desktop (`🗂 Riwayat`) dan dashboard
  (menu Riwayat + `GET /api/days`): daftar semua tanggal daily note, klik
  untuk membaca isinya — sumber yang sama dengan otak chat.
- 2 suite baru: `verify_riwayat.py`, `verify_chatsync.py` (352 cek hijau).

## [1.4.0] - 2026-10-02

### Diubah

- **Wizard setup: Obsidian jadi opsional + serba otomatis.** Langkah 2/5
  kini bertanya "Mau pakai Obsidian?" (Pakai disarankan / Lewati).
  Kalau YA: tombol Unduh Obsidian, Pilih folder, Buatkan otomatis, dan
  Buka folder vault — folder + struktur + contoh catatan dibuatkan
  wizard (Windows/macOS/Linux sama, mode teks + GUI sama). Kalau LEWATI:
  LifeOS jalan penuh memakai folder internal `~/.lifeos/vault`.
  `lifeos setup --check` ikut melapor mode Obsidian + status terpasang.

## [1.3.1] - 2026-10-02

### Diperbaiki

- **Wizard setup Langkah 2/5 Vault macet**: `lbl()` kirim `fg` ganda
  (`TypeError: multiple values for 'fg'`) sehingga `step["ent"]` tak
  tersimpan lalu `KeyError: 'ent'` tiap klik Lanjut. Kini pakai
  `setdefault` + `collect()` tahan kunci hilang. Perlu rebuild
  `lifeos.exe` / tarball agar paket unduhan ikut benar.

## [1.3.0] - 2026-10-02

### Ditambahkan

- **Satu riwayat chat untuk 3 permukaan**: desktop memuat 10 obrolan
  terakhir saat start (`channel="desktop"` tercatat benar), otak menyertakan
  konteks lintas-permukaan sebelum menjawab, dashboard bisa **membalas**
  (`POST /api/chat`, channel `dashboard`). Telegram–desktop–web akhirnya
  satu percakapan.

## [1.2.2] - 2026-10-02

### Ditambahkan

- **Tabel Obrolan di dashboard** (panel Aktivitas): 20 chat terakhir dari
  Telegram & asisten (`/api/activity?kind=chat`) — riwayat chat kini
  terlihat di ketiga permukaan.
- **Kartu karakter dipadatkan** (foto 200px, bukan persegi penuh).

## [1.2.1] - 2026-10-02

### Diubah

- **Unduhan langsung**: tombol landing mengarah ke
  `releases/latest/download/<file>` (klik = unduh, tanpa buka halaman).
  Nama tarball distabilkan (`lifeos-macos.tar.gz`, `lifeos-linux.tar.gz`
  — tanpa versi) agar link permanen; versi tetap di tag + source.

## [1.2.0] - 2026-10-02

### Ditambahkan

- **Wizard setup kesan pertama** (`lifeos setup`, Tk + fallback teks):
  Welcome Asya pixel -> Vault (milik mesin ini, tak bergabung ke siapa pun)
  -> Telegram (**default lewati**, tes koneksi bila setup) -> Tutorial 5
  halaman bertombol **Buka** (dashboard asli per halaman) + shortcut ->
  Selesai. Klik 2x pertama otomatis ke sini via `app.setup_done`.
- **EXE membawa tkinter** (wizard grafis ikut; Pillow/pystray tetap tidak).

## [1.1.1] - 2026-10-01

### Ditambahkan

- **File apa pun masuk vault**: Telegram terima dokumen (PDF/teks/audio/
  arsip, seleksi via allowlist `save_asset`); semua lampiran asisten desktop
  disalin ke `90_Assets` (gambar `![[..]]`, lainnya `[[..]]` + cuplikan teks).
- **Klik dua kali = jalan**: tanpa argumen, `lifeos(.exe)` langsung
  `serve --open`; `serve()` jatuh ke port bebas berikutnya bila sibuk +
  `allow_reuse_address = False` (satu instance satu port, jelas).
- **Launcher macOS/Linux**: `install/LifeOS.command` (klik 2× di Mac) +
  `install/LifeOS.desktop` (klik 2× di Linux; `install.sh --apply` pasang
  versi path-absolut ke menu aplikasi).
- **`.gitattributes`**: skrip POSIX selalu LF (shebang selamat) + bit
  eksekutif untuk `install.sh`, `build-dist.sh`, `LifeOS.command`.
- **README**: tabel klik-2× + prompt tempel-ke-AI untuk pasang via AI.
- **Landing**: reveal-on-scroll (IntersectionObserver), hover/fisik tombol,
  hero pas viewport, salinan dipangkas (sesuai skill design-taste-frontend).
- **Tes**: `verify_cli` +2 pemeriksaan `save_asset` (simpan & tolak).

## [1.1.0] - 2026-10-01

### Ditambahkan

- **Gambar masuk vault**: screenshot **Ctrl+V** + drag-&-drop di dashboard
  (`POST /api/upload` -> `90_Assets` + embed `![[...]]` otomatis), terima
  **foto Telegram** (unduh via `getFile`, caption jadi catatan), tempel gambar
  clipboard di asisten desktop (`Ctrl+V` via `ImageGrab`, lampiran gambar
  disalin ke vault saat kirim). Batas 8 MB/berkas, ekstensi allowlist.
- **Rilis 3 OS otomatis** (`.github/workflows/release.yml`, tiap tag `v*`):
  `lifeos.exe` (Windows, PyInstaller), tarball macOS + Linux
  (`install/build-dist.sh`), halaman Release terisi tabel pasang + checksum.
- **Landing page** (`landing/`, tema pixel Asya: kucing box-shadow
  berkedip, tanpa build step) + workflow `Landing Pages` (manual) ke GitHub
  Pages.
- **`SECURITY.md` / `CONTRIBUTING.md`**, tabel unduhan per OS di README.
- **Server tanpa reverse-DNS** (`LifeOSServer`): `server_bind` tidak lagi
  memanggil `socket.getfqdn()` sebelum `listen()` — startup tidak bisa
  digantung resolver rusak (terutama macOS).
- **Riwayat chat Telegram** utuh di tabel `activity` (`kind='chat'`,
  teks penuh Q/A) sehingga bisa ditarik dashboard/APK via `/api/activity`;
  daily note tetap cuplikan.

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
- **Lintas platform: Windows, Linux, macOS.** Seluruh panggilan API Windows
  dijaga agar aman di POSIX:
  - `core/compat.py` (baru) — satu pintu untuk `no_console`, `open_path`,
    `find_browser`, `running_pids` (CIM/PowerShell di Windows, `pgrep` di
    POSIX), `launcher_hint`, `temp_dir`.
  - `desk/uikit.screen_size()` — ukuran layar lewat `GetSystemMetrics` di
    Windows, `winfo_screenwidth()` di Linux/macOS (8 titik `GetSystemMetrics`
    diganti), `_scale()` memakai `GetDpiForSystem` hanya di Windows.
  - `modules/focus.py` (CTypes/wintypes) dinonaktifkan rapi di luar Windows;
    `lifeos doctor` menampilkan baris **Sistem operasi** dan status hotkey /
    launcher VBS yang masuk akal per OS.
  - `core/config.py`: path vault & `~/.lifeos` tidak lagi hardcode akun
    Windows (`D:\ObsidianVault` dipakai hanya bila ada; selain itu
    `~/ObsidianVault` dan `~/.lifeos`).
  - `agents/bridge.py` & `agents/registry.py`: templat BLOCK, path HOME/XDG,
    dan placeholder kini dihitung dari repo/OS masing-masing.
  - `desk/alarm.py`: bel alarm memakai `winsound` (Windows), `afplay`
    (macOS), `paplay`/`aplay` (Linux); TTS memakai SAPI, `say`, atau
    `espeak`/`spd-say`.
- **Pemasang Linux/macOS** `install/install.sh` — meniru `install.ps1`:
  shim `lifeos` ke `~/.local/bin`, daemon autostart (systemd --user /
  launchd), `--uninstall`, dan **dry run sebagai default**.
- **Peluncur asisten POSIX** `desk/start-assistant.sh` (`nohup`, log ke
  `~/.lifeos/logs/assistant.log`) + hotkey global `Ctrl+Alt+K` lewat
  `pynput` di luar Windows (tanpa pynput: asisten tetap jalan, hotkey mati).
- **`lifeos.exe`** — build PyInstaller onefile (~10 MB, CLI + daemon +
  dashboard + aset `web/`, tanpa tkinter/Pillow/pystray) lewat
  `install/build-exe.ps1`, diunggah sebagai aset GitHub Release.
- **GitHub Actions lintas platform**: job `portabel` di `ubuntu-latest` dan
  `macos-latest` (compileall, pyflakes, secret scan, `install.sh` dry run,
  smoke CLI + daemon HTTP 200, suite lintas platform) di samping job
  `verify` Windows yang utuh.
- **`tests/verify_cli.py`** — suite lintas platform baru (23 pemeriksaan,
  hanya CLI, tanpa Tk/Win32/display) dan tag platform `any` / `gui` /
  `win32` di `tests/run_all.py` (suite yang tak berlaku dicatat **LEWAT**,
  bukan gagal) + `tests/_state.display_ok()` untuk runner headless.
- **11 suite verifikasi** (340 pemeriksaan lokal / 343 mode CI) di `tests/`
  dengan `tests/run_all.py` (memulihkan `~/.lifeos` setelah jalan) dan
  `tests/secret_scan.py` (memastikan tak ada token/key yang masuk repo).
- **README** dirombak: badge, tabel dukungan sistem operasi, cara unduh dari
  GitHub Releases, dan mulai cepat per OS (EXE / Windows source /
  Linux+macOS).
- **`requirements.txt`**: Pillow + pystray (asisten desktop) + pyflakes (CI).
- **Dokumentasi**: `docs/asisten-desktop.md`, README (bagian Asisten desktop,
  perintah backup/restore, troubleshooting).

### Diperbaiki

- **`lifeos quick` dan `lifeos insights` selalu crash**
  (`AttributeError: 'Namespace' object has no attribute 'quick'`) — parser
  `quick` menunjuk ke `cmd_insights` yang membaca argumen tak pernah ada.
  Kini `quick` punya handler sendiri dan `cmd_insights` membaca
  `args.quick` dengan aman. (Ditemukan `tests/verify_cli.py`.)
- **`lifeos --json status` mengeluarkan teks, bukan JSON** — `cmd_status`
  kini menyiapkan datanya dulu lalu mencetak JSON sungguhan (`agents`,
  `repos`, `sessions`, `notes`, `tasks_open`, `disks`, `telegram`, `vault`,
  `home`); mode teks tidak berubah.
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
