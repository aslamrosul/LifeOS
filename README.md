# LifeOS — Agent OS

[![CI](https://github.com/aslamrosul/LifeOS/actions/workflows/ci.yml/badge.svg)](https://github.com/aslamrosul/LifeOS/actions/workflows/ci.yml)
[![Rilis](https://img.shields.io/github/v/release/aslamrosul/LifeOS?label=rilis)](https://github.com/aslamrosul/LifeOS/releases/latest)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS%20%7C%20Android%20%7C%20iOS-blue)](#dukungan-sistem-operasi)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/downloads/)
[![Flutter](https://img.shields.io/badge/flutter-5%20platforms-02569B)](app/)

Satu lapisan yang menyatukan **semua agent AI di laptop ini**: opencode, Cline,
Antigravity, WorkBuddy, Claude, Codex, Gemini, Grok, Copilot, Kiro, Qoder, ZCode,
n8n, Hermes, Pinokio, VS Code, dan JetBrains — ditambah repo git, logbook
magang, insight, pengingat, dan vault Obsidian.

Inti (CLI, daemon, dashboard, Telegram) **nol dependensi** — Python stdlib
saja, sekitar **25 MB RAM**. Hanya asisten desktop (`desk/assistant.py`) yang
butuh dua paket: `Pillow` + `pystray` — pasang dengan
`python -m pip install -r requirements.txt`.

```
┌──────────────────────────────────────────────────────────────┐
│  Telegram  ◀── two-way, jalan di HP, tanpa install apa pun   │
├──────────────────────────────────────────────────────────────┤
│  lifeos CLI            satu perintah untuk semua             │
├──────────────────────────────────────────────────────────────┤
│  Dashboard  http://127.0.0.1:8130                           │
├──────────────────────────────────────────────────────────────┤
│  24 agent  ·  70 repo  ·  250+ sesi  ·  vault Obsidian      │
└──────────────────────────────────────────────────────────────┘
```

---

## Unduh (rilis)

Buka **[Releases](https://github.com/aslamrosul/LifeOS/releases/latest)**, lalu
ambil yang kamu butuhkan:

| Berkas | Untuk siapa | Isi |
|---|---|---|
| `lifeos.exe` | Windows **tanpa** Python | CLI + daemon + dashboard dalam 1 berkas (~10 MB) — **tanpa kucing** |
| `lifeos-macos.tar.gz` | macOS (Python 3.10+ sistem) | snapshot source + dashboard, via `install/install.sh` |
| `lifeos-linux.tar.gz` | Linux (Python 3.10+ sistem) | snapshot source + dashboard, via `install/install.sh` |
| `SHA256SUMS*.txt` | semua | checksum untuk memastikan unduhan tidak rusak/berubah |
| `Source code` (zip/tar.gz) | semua | otomatis dibuat GitHub dari tag rilis |

> **Yang mau kucing (asisten desktop) di Windows:** `lifeos.exe` tidak
> membawanya — Pillow/pystray dan `desk/` sengaja dikecualikan supaya exe
> tetap kecil, dan `Ctrl+Alt+K` butuh proses asisten. Ambil **`Source code
> (zip)`**, lalu `install\install.ps1 -Apply -Tasks -AutoStart`. Kalau sudah
> terlanjur cuma punya exe, `lifeos doctor` baris `Asisten desktop`
> menjelaskannya apa adanya.

Halaman muka: [`landing/`](landing/) (tema pixel Asya) — deploy ke GitHub
Pages sekali klik via Actions > "Landing Pages".

Verifikasi sebelum dipakai:

```powershell
# Windows
(Get-FileHash .\lifeos.exe -Algorithm SHA256).Hash.ToLower()
Get-Content .\SHA256SUMS.txt
```

```bash
# Linux / macOS
sha256sum -c SHA256SUMS.txt
```

---

## Dukungan sistem operasi

| Kemampuan | Windows 10/11 | Linux | macOS | Android | iOS |
|---|---|---|---|---|---|
| CLI `lifeos …` + Daemon | ✅ | ✅ | ✅ | via Host LAN | via Host LAN |
| Dashboard Web & PWA | ✅ | ✅ | ✅ | ✅ Chrome PWA | ✅ Safari PWA |
| Aplikasi Native (`app/`) | ✅ Flutter | ✅ Flutter | ✅ Flutter | ✅ Flutter APK | ✅ Flutter iOS |
| Bluey Companion (WebSocket) | ✅ Win32 + Overlay | ✅ X11 / xdotool | ✅ CoreGraphics | ✅ App & PWA | ✅ App & PWA |
| Pemasang Host | `install/install.ps1` | `install/install.sh` | `install/install.sh` | `lifeos mobile pair` | `lifeos mobile pair` |
| Asisten desktop (overlay) | ✅ diuji penuh | 🔶 lintas platform | 🔶 lintas platform | – | – |
| Hotkey global `Ctrl+Alt+K` | ✅ `RegisterHotKey` | ⚠️ `pynput` (X11) | ⚠️ `pynput` + Accessibility | – | – |
| CI otomatis tiap push | Python + Flutter | Python + Flutter | Python + Flutter | Flutter APK | Flutter iOS |

Panduan lengkap konektivitas & build 5 platform: [`docs/multi-platform.md`](docs/multi-platform.md).

```bash
# Mulai akses LAN aman ber-token untuk iOS, Android, dan perangkat lain:
lifeos mobile pair          # tampilkan URL LAN + API token (disimpan di ~/.lifeos/secrets.json)
lifeos serve --lan          # jalankan daemon mode LAN ber-token
lifeos companion            # (opsional) jalankan server Bluey WebSocket port 8135
```

Legenda: ✅ diuji penuh · 🔶 kodenya lintas platform, diuji lewat CI pada
tingkat CLI (butuh mesin Linux/macOS untuk uji GUI) · ⚠️ tergantung izin atau
pustaka opsional — kalau tidak ada, LifeOS tetap jalan, hanya hotkey global
yang mati (buka asisten dari tray).

Kode OS berpusat di satu berkas: [`core/compat.py`](core/compat.py)
(`no_console`, `open_path`, `find_browser`, `running_pids`, `launcher_hint`)
dan [`desk/uikit.py::screen_size`](desk/uikit.py) — tidak ada lagi pemanggilan
`ctypes.windll` yang tak terjaga.

---

## Mulai cepat

### 0. Klik dua kali (paling gampang, tanpa perintah)

| Kamu pakai | Klik 2× | Yang terjadi |
|---|---|---|
| Windows | `lifeos.exe` | dashboard terbuka di browser (port 8130, atau berikutnya bila sibuk) |
| macOS | `LifeOS.command` di dalam tarball | Terminal terbuka → dashboard terbuka di browser |
| Linux | `LifeOS.desktop` di dalam tarball | dashboard terbuka di browser |

Catatan sekali saja: macOS dari unduhan internet kadang ditolak Gatekeeper —
klik kanan > Open, atau `xattr -d com.apple.quarantine LifeOS.command`.
Linux (Nautilus): klik kanan > "Allow Launching" sekali.

Klik pertama membuka **wizard setup**: Obsidian **boleh dilewati**
(default disarankan pakai — kalau YA, LifeOS yang buatkan semuanya:
folder vault + struktur + contoh catatan, di Windows/macOS/Linux sama;
kalau LEWATI, dipakai folder internal otomatis), Telegram **boleh
dilewati** (default; aplikasi penuh tanpanya), lalu tutorial yang tiap
barisnya bisa diklik **Buka** untuk melihat dashboard aslinya. Ulangi
kapan pun via `lifeos setup` (tambah `--terminal` bila tanpa layar).

### 0b. Tempel prompt ini ke AI (opencode / Claude / dst.)

```
Pasang LifeOS dari https://github.com/aslamrosul/LifeOS di laptop ini (Windows/Linux/macOS).
Langkah: clone (atau pakai folder bila sudah ada), jalankan pemasang resmi
(Windows: install/install.ps1 -Apply; Linux/macOS: sh install/install.sh --apply),
lalu verifikasi berurutan: lifeos --version, lifeos doctor (semua OK),
lifeos scan, dan lifeos serve --no-scan + cek HTTP 200 ke http://127.0.0.1:8130/.
Laporkan tiap langkah; jangan lanjut bila ada yang gagal. Jangan menyentuh
secrets.json dan jangan commit apa pun.
```

### A. Windows — tanpa Python (EXE)

1. Unduh `lifeos.exe` dari halaman [Releases](https://github.com/aslamrosul/LifeOS/releases/latest).
2. Jalankan dari folder mana pun:

```powershell
.\lifeos.exe --version
.\lifeos.exe doctor               # health check
.\lifeos.exe status               # ringkasan hari
.\lifeos.exe serve --open         # daemon + dashboard
```

EXE membawa seluruh inti (CLI, daemon, dashboard, Telegram) **tanpa** instalasi
Python. Asisten desktop tetap butuh source + Python (poin B).

### B. Windows — instalasi penuh (Python 3.10+)

```powershell
git clone https://github.com/aslamrosul/LifeOS.git
cd LifeOS

python -m pip install -r requirements.txt          # Pillow + pystray (asisten)
powershell -ExecutionPolicy Bypass -File install\install.ps1 -Apply
python lifeos.py scan                              # deteksi agent + repo
python lifeos.py serve --open                      # dashboard
wscript desk\start-assistant.vbs                   # overlay kucing
```

`install.ps1 -Apply` memasang tiga hal sekaligus: scheduled task (daemon +
sinkronisasi tiap 30 menit), autostart saat login, dan `lifeos` ke user PATH.
Tanpa `-Apply` script hanya menampilkan rencana (dry run).

### C. Linux & macOS

```bash
git clone https://github.com/aslamrosul/LifeOS.git
cd LifeOS

sh install/install.sh              # dry run — tampilkan rencana dulu
sh install/install.sh --apply      # shim `lifeos` di ~/.local/bin + daemon login

lifeos doctor
lifeos scan
lifeos serve --open                # dashboard
```

Asisten desktop (opsional):

```bash
python3 -m pip install -r requirements.txt   # Pillow, pystray
pip install pynput                           # hotkey global Ctrl+Alt+K
sh desk/start-assistant.sh                   # latar belakang, log ~/.lifeos/logs
```

Catatan platform:

- **Linux**: butuh `python3-tk` (`sudo apt install python3-tk python3-pil`).
  Di Wayland hotkey global sering ditolak — asisten tetap terbuka dari tray.
- **macOS**: berikan izin *Accessibility* ke Terminal/Python supaya `pynput`
  boleh membaca tombol.
- Pemasang tidak memasang paket apa pun; semua dependensi dipasang sendiri
  lewat `pip` bila kamu mau asisten desktop.

---

## CLI

```powershell
# Melihat keadaan
lifeos status                 # ringkasan hari ini
lifeos doctor                 # health check
lifeos assistant start        # nyalakan kucing (pemilik Ctrl+Alt+K)
lifeos assistant status       # proses + hotkey aktif apa tidak
lifeos assistant stop         # matikan kucing
lifeos agents                 # 24 agent AI terpasang
lifeos agents --all           # termasuk yang belum dipakai
lifeos sessions               # sesi terbaru semua agent
lifeos sessions opencode      # cuma satu agent
lifeos repos                  # repo yang terakhir disentuh
lifeos digest                 # rekap harian

# Mencatat (ini yang dipanggil semua agent AI)
lifeos log --title "Fix login" --summary "..." --files "a.py,b.py"
lifeos note "ide dari YouTube" --tag ai --tag ide
lifeos quick "https://youtu.be/xxxx"

# Pengingat — paham bahasa Indonesia
lifeos task "Print logbook" --when "besok jam 9"
lifeos task "Minta TTD" --when "setiap tanggal 25 jam 10"
lifeos task "Diskusi progres" --when "tiap minggu Senin jam 10"
lifeos tasks                  # daftar
lifeos done 1                 # tandai nomor 1 selesai

# Logbook magang
lifeos logbook                # status bulan ini
lifeos logbook plan           # pasang seluruh rantai pengingat
lifeos pdf --nama "..." --nim "..." --print
lifeos wa ttd --pembimbing "..." --copy

# Misc
lifeos search "logbook"
lifeos bridge                 # pasang aturan LifeOS ke semua agent
lifeos bridge status          # agent mana yang sudah terpasang
lifeos --version              # versi aplikasi

# Pipeline LinkedIn (semi-otomatis — Anda yang menekan publish)
lifeos linkedin status        # antrean post + bank ide
lifeos linkedin ideas         # ide berbasis bukti repo
lifeos linkedin propose       # usulkan 2 post minggu ini + tombol Telegram
lifeos linkedin approve 3     # setujui (atau tombol ✅ di Telegram)
lifeos linkedin schedule 3 "selasa jam 9"
lifeos linkedin publish 3     # salin ke clipboard + buka composer
lifeos linkedin metrics 3 --impressions 1200 --reactions 40

# Cadangan data (~/.lifeos: DB, tema, skin, ukuran — rahasia tidak ikut)
lifeos backup                 # zip ke ~/.lifeos-backups
lifeos restore "<zip>" --yes  # pulihkan; daemon harus mati (--force bila perlu)
```

`--json` tersedia di hampir semua perintah untuk dipakai agent lain.

---

## Yang dikerjakan LifeOS

### 1. Deteksi agent AI

Katalog 24 entri di `agents/registry.py`, tiap entri tahu di mana letak config,
data, dan riwayat sesinya. Deteksi murni filesystem + `PATH` — **tidak pernah
menjalankan agent-nya**, jadi memindai tidak punya efek samping.

Tiga mode pembacaan riwayat, dipilih per agent:

| Tipe | Contoh agent | Cara baca |
|---|---|---|
| `sqlite` | opencode (DB 1.5 GB), codex | `mode=ro`, kolom JSON di-parse |
| `jsonl` | claude | dikelompokkan per sesi |
| `files` | cline, codex, workbuddy | judul & `cwd` disimpulkan dari nama file |

Ditambah `discover_candidates()` yang memindai dotfolder di profil dan folder
install di **C: dan D:** — agent yang dipasang setelah katalog ditulis tetap
ditemukan dan ditandai "ditemukan otomatis".

### 2. Repo git

`modules/repos.py` — penemuan breadth-first dengan batas kedalaman 6. Angka ini
dipilih dari pengukuran: DFS tanpa batas memakan **65 detik** di laptop ini,
depth 4 hanya 0,2 detik tapi melewatkan 20 proyek nyata di `Environments\laragon`,
depth 6 menemukan semuanya dalam 3,7 detik.

### 3. Logbook magang

Siklus bulanan penuh:

```
H-10  isi logbook          H+0  kirim PDF + minta TTD
H-2   print               H+1  follow-up
                         H+3  follow-up
                         H+7  follow-up
```

`lifeos logbook plan` membuat seluruh rantai itu sebagai tugas berulang.
PDF dibuat dengan Chrome/Edge headless (sudah terpasang, nol dependensi) —
A4, kolom paraf pembimbing, siap cetak. Ada 5 template WhatsApp terisi otomatis
dengan nama, NIM, dan bulan yang benar.

### 4. Insight

Empat pintu masuk, satu tujuan: CLI, dashboard (`Ctrl+Enter`), Telegram
(`/note`), dan `lifeos quick`. Tag dan sumber (YouTube, X, GitHub, …) ditebak
otomatis. Ada streak harian dan grafik distribusi tag.

### 5. Telegram (two-way)

Bukan cuma kirim — juga **menerima perintah**:

```
/status  /agents  /sessions  /repos  /disks
/note <teks>        /task <teks>        /tasks  /done <n>
/logbook            /pdf                /wa <tema>
/insights           /digest             /scan
```

Long-polling, stdlib `urllib`, `offset` disimpan supaya restart tidak
memutar ulang riwayat. Hanya chat yang terdaftar yang dilayani.

Setup: `lifeos telegram setup --token <TOKEN> --chat <ID>`

### 6. Pengingat

Bahasa Indonesia, RRULE subset (`FREQ=DAILY|WEEKLY|MONTHLY|YEARLY`,
`INTERVAL`, `BYMONTHDAY`, `BYDAY`, `BYHOUR`, `BYMINUTE`).

```
setiap tanggal 25 jam 10   → FREQ=MONTHLY;BYMONTHDAY=25;BYHOUR=10
besok pagi                → sekali, besok 08:00
tiap minggu Senin         → FREQ=WEEKLY;BYDAY=MO
```

### 7. Asisten desktop

Overlay kucing transparan di atas semua jendela (skin `kucing` / `komik` /
`aplikasi`), ukuran mengikuti satu faktor `kscale` — preset **100% / 66% / 33%**
lewat tombol 📐, seret grip untuk bebas. Ada tray, hotkey global `Ctrl+Alt+K` (toggle:
tampil ↔ sembunyi),
dan layar pilih karakter (Iron Cat / Bunny) yang digambar penuh oleh kode.
Panduan lengkap: [`docs/asisten-desktop.md`](docs/asisten-desktop.md).

```powershell
lifeos assistant start        # nyalakan kucing; hotkey Ctrl+Alt+K ikut hidup
lifeos assistant status       # proses + apakah jendela "LifeOS Hotkey" ada
lifeos assistant stop         # matikan (menu tray -> Keluar juga boleh)
```

`Ctrl+Alt+K` dipegang **oleh proses asisten** (`RegisterHotKey`) — kalau
asistennya tidak jalan, tak ada yang mendengar tombolnya. `install.ps1 -AutoStart`
memasang peluncur asisten di Startup supaya kucing nyala lagi setiap login
(batal dengan `-NoAssistant`).

### 8. Pipeline konten LinkedIn (semi-otomatis)

Siklus mingguan yang **Anda** yang menekan tombol publish:

```
analyze/scrape → ideas/seed → draft → propose → approve → schedule → publish → metrics
 (pola struktur)  (bank bukti)  (LLM)   (Telegram)  (Anda)    (bahasa    (clipboard  (angka
                                                        Indonesia)  + composer)  Anda ketik)
```

- **Struktur, bukan frasa.** `analyze`/`scrape` hanya menyimpan hook type,
  jumlah paragraf, list bernomor, dan CTA — kalimat postingan orang tidak
  pernah masuk ke draf. `scrape` memakai Playwright secara malas (opsional,
  inti tetap nol dependensi) dan jatuh ke **tempel manual** saat LinkedIn
  menampilkan login wall.
- **Bukti, bukan karangan.** Bank ide diimpor dari laporan riset
  (`lifeos linkedin seed --dir …`: 50 ide + 10 post final), tiap ide bawa
  `evidence` dari repo aslinya.
- **`propose` memilih untuk Anda**: ~2 post per minggu dengan rotasi pilar,
  lalu mengirim tombol Telegram `li_ok:`/`li_no:` — setujui atau tolak dari HP.
- **Publish tetap di tangan Anda.** `publish` hanya mengisi clipboard dan
  membuka composer; tidak ada kode yang menekan tombol publish.
- **Metrik jujur.** Angka yang tidak Anda ketik tetap
  `DATA NOT PUBLICLY AVAILABLE` — bukan nik, bukan angka tebakan.

CLI: `lifeos linkedin status` (ringkasan), dashboard: tombol **LinkedIn**.
Suite: `tests/verify_linkedin.py` (lintas platform).

---

## Agent bridge

Satu blok instruksi kanonik, di-*generate* ke setiap agent global:

| Agent | Berkas |
|---|---|
| OpenCode | `~/.config/opencode/AGENTS.md` |
| Cline | `~/.cline/AGENTS.md` + `.clinerules` |
| Claude | `~/.claude/CLAUDE.md` |
| Codex | `~/.codex/AGENTS.md` |
| WorkBuddy | `~/.workbuddy-ai/AGENTS.md` |
| Antigravity | `~/.antigravity/AGENTS.md` |
| gstack | `~/.gstack/AGENTS.md` |

Idempoten, hanya menambahkan (isi lama user utuh), backup `.lifeos-bak` dibuat
sekali. Copot dengan `lifeos bridge remove`.

---

## Struktur

```
LifeOS/
├── lifeos.py              CLI
├── core/
│   ├── config.py          path & konfigurasi, secret handling
│   ├── compat.py          jembatan OS: no_console / open_path / running_pids
│   ├── log.py             logging + redaksi secret otomatis
│   ├── db.py              index SQLite (WAL, thread-safe)
│   ├── vault.py           Obsidian: baca/tulis/cari, atomic write
│   ├── frontmatter.py     parser YAML subset (round-trip safe)
│   ├── sync.py            orkestrasi scan 4 tahap
│   ├── backup.py          cadangan & pemulihan ~/.lifeos (zip)
│   └── server.py          HTTP API + static, loopback-only
├── agents/
│   ├── registry.py        katalog 24 agent
│   ├── detect.py          probe filesystem
│   ├── sessions.py        pembaca riwayat per tipe storage
│   └── bridge.py          pemasangan aturan ke semua agent
├── modules/
│   ├── repos.py           discovery + inspeksi git
│   ├── tasks.py           tugas, RRULE, bahasa Indonesia
│   ├── logbook.py         siklus bulanan + PDF + template WA
│   ├── insights.py        capture & kurasi
│   ├── digest.py          rekap harian
│   └── linkedin.py        pipeline konten LinkedIn (semi-otomatis)
├── notify/
│   └── telegram.py        bot two-way
├── web/                   dashboard (tanpa build, tanpa CDN)
├── desk/                   asisten desktop — assistant.py + uikit/theme/charselect/hotkey/tray
│   ├── start-assistant.vbs   peluncur Windows (tanpa konsol)
│   └── start-assistant.sh     peluncur Linux/macOS (nohup)
├── tests/                  suite verifikasi + pemindai rahasia (CI)
│   ├── verify_cli.py        suite lintas platform (tanpa Tk & Win32)
│   ├── verify_linkedin.py   pipeline LinkedIn (tanpa Tk & Win32)
│   └── run_all.py           runner: tag platform any/gui/win32
├── docs/asisten-desktop.md panduan asisten desktop
├── requirements.txt        Pillow + pystray (asisten) · pyflakes (gerbang CI)
├── tools/
│   └── free-space.ps1     pembersihan C: (junction + cache)
└── install/
    ├── install.ps1        Windows: scheduled task + autostart + PATH
    ├── install.sh         Linux/macOS: shim `lifeos` + daemon systemd/launchd
    └── build-exe.ps1      build lifeos.exe (PyInstaller) untuk Release
```

---

## Prinsip

**Vault adalah sumber kebenaran.** SQLite hanya index. Kalau index hilang,
`lifeos scan` membangunnya ulang; tidak ada data unik di sana.

**Tidak ada yang menghapus diam-diam.** Semua penulisan note pakai
`*_atomic_write` (tulis `.tmp`, lalu `replace`) supaya crash tidak memotong note
yang sedang dibaca Obsidian.

**Secret tidak pernah sampai ke log atau vault.** `core/log.py` menyaring pola
token Telegram, OpenAI, GitHub, AWS, Google, dan JWT di setiap baris — ke file
log, ke vault, dan ke respons API.

**Gagal satu bagian tidak menjatuhkan yang lain.** Tiap tahap scan, tiap
pembacaan agent, dan tiap rute API punya guard sendiri.

**Beratak Karel.** RAM laptop ini pernah tinggal 0,3 GB. Karena itu LifeOS
tidak menambah proses apa pun yang berjalan terus-menerus; daemon hanya hidup
saat dipakai, dan pemindaian penuh butuh ~21 detik.

---

## Perintah pemeliharaan

```powershell
lifeos scan                 # pindai ulang
lifeos scan --deep          # + status git & ahead/behind (lebih lambat)
python -m modules.logbook   # demo siklus logbook
python -m agents.detect     # ringkasan deteksi agent
python -m agents.bridge     # preview jembatan
.\tools\free-space.ps1      # dry-run pembersihan disk
```

---

## Pengujian

**Enam belas suite verifikasi** (**441 pemeriksaan** lokal) menutup asisten
desktop, skin & tema, layar
pilih karakter (termasuk preset ukuran 100/66/33), jendela/input, otak jawaban,
hotkey, backup/restore, sampai **`verify_cli.py` dan `verify_linkedin.py` —
suite lintas platform yang
hanya memakai CLI** (tanpa Tk, tanpa Win32, tanpa display). Runner-nya
memulihkan `~/.lifeos` (skin/kscale/tema) seperti semula — aman dijalankan
kapan pun.

Tiap suite diberi tag platform di `tests/run_all.py`:

| Tag | Arti | Contoh |
|---|---|---|
| `any` | jalan di Windows, Linux, macOS | `verify_cli`, `verify_backup`, `verify_linkedin` |
| `gui` | butuh Tk + display nyata | `verify_theme`, `verify_ui`, `verify_round3` |
| `win32` | butuh API Windows | `verify_hotkey`, `verify_cs_scale`, `verify_charselect` |

Suite yang tidak berlaku dicatat **LEWAT** (bukan gagal), jadi
`run_all.py` tetap bisa dipakai di runner Linux/macOS.

```bash
python tests/run_all.py            # semua suite
python tests/run_all.py --ci       # mode CI: screenshot dilewati
python tests/run_all.py --only verify_theme
python tests/run_all.py --list     # daftar suite + kebutuhannya
python tests/secret_scan.py        # tak ada token/key yang mau masuk repo
```

Catatan: suite `verify_hotkey` butuh asisten desktop **tidak berjalan**
(Ctrl+Alt+K hanya boleh dipegang satu proses) — runner mendeteksi dan
melewatkannya sendiri dengan peringatan.

Tiap push ke `main` dijalankan oleh GitHub Actions
(`.github/workflows/ci.yml`) di **tiga runner**:

| Job | Runner | Isi |
|---|---|---|
| `verify` | `windows-latest` | kompilasi, pyflakes, pemindai rahasia, **seluruh suite** |
| `portabel` | `ubuntu-latest` | compileall, pyflakes, secret scan, `install.sh` dry run, smoke CLI + daemon (HTTP 200), suite lintas platform |
| `portabel` | `macos-latest` | sama persis dengan Ubuntu |

Pyflakes adalah gerbang kualitas: ia menangkap nama tak terdefinisi/typo yang
tak terlihat oleh kompilasi.

---

## Troubleshooting

| Gejala | Penyebab & solusi |
|---|---|
| `lifeos` tidak dikenali (Windows) | Terminal baru diperlukan setelah `install.ps1 -Apply -Path` |
| `lifeos: command not found` (Linux/macOS) | `~/.local/bin` belum di PATH — buka shell baru atau `export PATH="$HOME/.local/bin:$PATH"` |
| EXE membuka dashboard tapi asisten tidak ada | `lifeos.exe` hanya membawa inti CLI + dashboard; asisten desktop (kucing) butuh source + Python (bagian B). `lifeos doctor` baris `Asisten desktop` menyebut ini apa adanya |
| Dashboard tidak terbuka | Port 8130 dipakai proses lain — `lifeos serve --port 8140`. Satu daemon per mesin: `serve` kedua keluar sendiri (pakai `--force` bila benar-benar perlu dua) |
| Telegram diam | `lifeos telegram test`; pastikan chat sudah `/start` ke bot |
| Deteksi agent kurang | `lifeos scan`; katalog ada di `agents/registry.py` |
| Log agent tidak masuk vault | `lifeos bridge status` untuk melihat agent mana yang terpasang |
| Dialog Windows Script Host tiap login (`800A0408` / Invalid character) | BOM di berkas peluncur VBS — `lifeos doctor` cek baris `Launcher VBS`, lalu jalankan ulang `install/install.ps1 -Tasks` |
| Asisten desktop tidak muncul (Windows) | `lifeos assistant start` (atau `wscript desk\start-assistant.vbs`); traceback di `~/.lifeos/logs/assistant.log`, keluaran di `~/.lifeos/logs/assistant.out` |
| Asisten desktop tidak muncul (Linux/macOS) | `lifeos assistant start` atau `sh desk/start-assistant.sh`; log di `~/.lifeos/logs/assistant.log`. Kurang paket: `python3-tk`, `Pillow`, `pystray` |
| `Ctrl+Alt+K` tidak bereaksi (Windows) | `lifeos assistant status` harus `proses ... PID` **dan** `hotkey ... jendela hotkey aktif`. Asisten mati = tak ada yang memegang hotkeynya; `lifeos doctor` baris `Asisten autostart` harus `OK` supaya tetap hidup setelah reboot |
| `Ctrl+Alt+K` tidak bereaksi (Linux/macOS) | `pip install pynput`; di macOS beri izin Accessibility; di Wayland hotkey global memang sering ditolak — pakai tray |
| Shift Rodi sudah dicentang off tapi tetap jalan | Tekan **Terapkan** (menyimpan + menyinkronkan scheduler: task nonaktif/dihapus ikut DICOPOT), atau `powershell -File rodi\jam.ps1 -Aksi pasang -Apply`. `rodi.ps1` juga punya rem: ia berhenti kalau `shifts.json` bilang shift yang jendelanya sedang berjalan sudah nonaktif |
| `tkinter` tidak ditemukan (Linux) | `sudo apt install python3-tk` (Debian/Ubuntu) atau `sudo dnf install python3-tkinter` (Fedora) |
| Daemon tidak jalan tiap login (Linux/macOS) | `systemctl --user status lifeos` / `launchctl print gui/$UID/com.lifeos.daemon`; ulangi `sh install/install.sh --apply` |
| Data asisten mau dipindah/dipulihkan | `lifeos backup`, lalu `lifeos restore "<zip>" --yes` (daemon harus mati) |
