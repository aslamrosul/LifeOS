# LifeOS — Agent OS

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

## Mulai cepat

```powershell
cd D:\01_Development\LifeOS

python lifeos.py doctor      # cek kesehatan
python lifeos.py scan        # pindai semua agent + repo + vault
python lifeos.py serve --open # dashboard
```

Sudah terpasang autostart (scheduled task `LifeOS` + startup VBS). Tidak perlu
jalankan manual lagi setelah login berikutnya.

---

## CLI

```powershell
# Melihat keadaan
lifeos status                 # ringkasan hari ini
lifeos doctor                 # health check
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
│   └── digest.py          rekap harian
├── notify/
│   └── telegram.py        bot two-way
├── web/                   dashboard (tanpa build, tanpa CDN)
├── desk/                   asisten desktop — assistant.py + uikit/theme/charselect/hotkey/tray
├── tests/                  suite verifikasi + pemindai rahasia (CI)
├── docs/asisten-desktop.md panduan asisten desktop
├── requirements.txt        Pillow + pystray (asisten) · pyflakes (gerbang CI)
├── tools/
│   └── free-space.ps1     pembersihan C: (junction + cache)
└── install/install.ps1    autostart + scheduled task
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

Sepuluh suite verifikasi (**317 pemeriksaan** lokal, **320 di CI**) menutup
asisten desktop, skin & tema, layar pilih karakter (termasuk preset ukuran
100/66/33), jendela/input, otak jawaban, hotkey, sampai backup/restore.
Runner-nya memulihkan `~/.lifeos` (skin/kscale/tema) seperti semula — aman
dijalankan kapan pun.

```powershell
python tests/run_all.py            # semua suite
python tests/run_all.py --ci       # mode CI: screenshot dilewati
python tests/run_all.py --only verify_theme
python tests/run_all.py --list
python tests/secret_scan.py        # tak ada token/key yang mau masuk repo
```

Catatan: suite `verify_hotkey` butuh asisten desktop **tidak berjalan**
(Ctrl+Alt+K hanya boleh dipegang satu proses) — runner mendeteksi dan
melewatkannya sendiri dengan peringatan.

Tiap push ke `main` dijalankan pula oleh GitHub Actions
(`.github/workflows/ci.yml`): kompilasi semua `.py`, **pyflakes** (menangkap
nama tak terdefinisi/typo yang tak terlihat oleh kompilasi), pemindai rahasia,
lalu seluruh suite di runner Windows.

---

## Troubleshooting

| Gejala | Penyebab & solusi |
|---|---|
| `lifeos` tidak dikenali | Terminal baru diperlukan setelah `install.ps1 -Apply -Path` |
| Dashboard tidak terbuka | Port 8130 dipakai proses lain — `lifeos serve --port 8140` |
| Telegram diam | `lifeos telegram test`; pastikan chat sudah `/start` ke bot |
| Deteksi agent kurang | `lifeos scan`; katalog ada di `agents/registry.py` |
| Log agent tidak masuk vault | `lifeos bridge status` untuk melihat agent mana yang terpasang |
| Dialog Windows Script Host tiap login (`800A0408` / Invalid character) | BOM di berkas peluncur VBS — `lifeos doctor` cek baris `Launcher VBS`, lalu jalankan ulang `install/install.ps1 -Tasks` |
| Asisten desktop tidak muncul | `wscript desk\start-assistant.vbs`; traceback disimpan di `~/.lifeos/logs/assistant.log` |
| `Ctrl+Alt+K` tidak bereaksi | `lifeos doctor` → baris `Hotkey Ctrl+Alt+K` harus `ada` |
| Data asisten mau dipindah/dipulihkan | `lifeos backup`, lalu `lifeos restore "<zip>" --yes` (daemon harus mati) |
