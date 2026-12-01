# Asisten desktop (`desk/`)

Overlay kecil di atas layar: jendela transparan berbentuk kucing/bunny yang
bisa diajak ngobrol, plus jendela gaya aplikasi dengan sidebar. Jawabannya
datang dari model yang dipilih (otak yang sama dengan Telegram & dashboard).

```
kucing (overlay)  ── tampil di atas semua jendela, selalu topmost
komik             ── versi kecil bergaya panel komik
aplikasi          ── jendela lebar: sidebar + chat, gaya aplikasi
```

Syarat: `Pillow` + `pystray` (satu-satunya bagian LifeOS yang tidak stdlib):

```powershell
python -m pip install -r requirements.txt
```

---

## Menjalankan

> Build exe (`lifeos.exe`) **tidak membawa asisten ini** — Pillow/pystray dan
> folder `desk/` dikecualikan saat build (lihat `install/build-exe.ps1`), jadi
> `Ctrl+Alt+K` mustahil ada di sana. Asisten hanya ada di instalasi source.

```powershell
# cara resmi — satu perintah, sekalian lapor hotkeynya
lifeos assistant start
lifeos assistant status         # proses + jendela "LifeOS Hotkey"
lifeos assistant stop

# alternatif tanpa jendela konsol
wscript "D:\01_Development\LifeOS\desk\start-assistant.vbs"

# atau langsung, dengan pilihan skin & ukuran jendela
python desk\assistant.py --skin kucing
python desk\assistant.py 900x620
```

Linux / macOS (peluncur `nohup`, log ke `~/.lifeos/logs/assistant.log`):

```bash
sh desk/start-assistant.sh
LIFEOS_PYTHON=/usr/bin/python3.12 sh desk/start-assistant.sh   # pilih interpreter
python3 desk/assistant.py --skin kucing                        # langsung, di terminal
```

Prasyarat asisten di luar Windows: `Pillow`, `pystray`, `tkinter`
(`sudo apt install python3-tk python3-pil`), dan `pynput` bila ingin hotkey
global. Tanpa pynput asisten tetap hidup — hanya bukanya lewat tray.

Autostart login: **daemon** (dashboard + pengingat + Telegram) lewat scheduled
task `LifeOS` + `%APPDATA%\...\Startup\LifeOS.vbs`; **asisten desktop** lewat
`%APPDATA%\...\Startup\LifeOS-Assistant.vbs` — keduanya dipasang oleh
`install/install.ps1 -Apply -AutoStart` (asisten dibatalkan dengan
`-NoAssistant`). Tanpa peluncur asisten itu, `Ctrl+Alt+K` mati setelah reboot
karena `RegisterHotKey` dipegang proses asisten, bukan daemon. Di Linux/macOS
asisten tetap manual (`lifeos assistant start` / `sh desk/start-assistant.sh`).

Selesai pakai **menu tray → Keluar**. `✕` dan `–` di jendela hanya
*menyembunyikan*; proses tetap hidup supaya bisa dipanggil lagi lewat ikon tray
atau `Ctrl+Alt+K`.

---

## Tombol di layar

| Tombol | Fungsi |
|---|---|
| `✕`, `–` | sembunyikan (proses tetap hidup) |
| `⛶` | buka penuh / kembalikan kecil |
| `🎨` | ganti skin (kucing ↔ komik) |
| `📐` | menu ukuran **100% / 66% / 33%** |
| `🎭` | layar pilih karakter |
| `📱` | buka Telegram (skin komik) |
| grip ▨ kanan-bawah | seret = ubah ukuran (tersimpan), klik ganda = reset 100% |
| `Ctrl+Alt+K` | global: **toggle** — tekan saat sembunyi = tampilkan, tekan saat tampil = sembunyikan |

Di skin **aplikasi**, pemilih karakter ada di sidebar: **🎮 Pilih Karakter**.

### Ukuran

Ukuran overlay mengikuti satu faktor tunggal, `kscale`, tersimpan di
`~/.lifeos/kscale.txt`:

- preset `📐`: 100% → 0,901 (layar sempit ikut mengecil), 66%, 33%
- seret grip: bebas, di-clamp `0,33`–`2,2`
- klik ganda grip: reset 100%
- layar pilih karakter ikut faktor yang sama (`desain × kscale`), jadi
  karakter tidak pernah lebih besar dari layar

---

## Skin

Tiga skin, pilih lewat `--skin`, tombol `🎨`, atau `~/.lifeos/skin.txt`:

| Skin | Catatan |
|---|---|
| `kucing` | overlay transparan (color-key), Iron Cat idle GIF |
| `komik` | versi kecil, panel komik, tombol bar atas |
| `aplikasi` | sidebar krem + panel chat gelap, halaman Settings |

---

## Tema & karakter

Preset: **Iron Cat** (oren) dan **Bunny** (pink) — keduanya tersimpan di
`~/.lifeos/theme.json`. Pemilih karakter (`🎭` / 🎮 Pilih Karakter) = layar
gaya game yang **memilih karakter = memasang temanya**, digambar 100% oleh kode
canvas Tk dan hanya memakai `cat.png` + `bunny.png` (tiap perubahan ukuran
jendela menggambar ulang otomatis).

Yang bisa dikustom dari halaman **Settings** (skin aplikasi):

- warna aksen (tulisan oranye / warna judul)
- wallpaper sidebar (gambar sendiri, atau polos)
- foto profil, idle GIF overlay
- teks sapaan + kartu "Motivasi Hari Ini"

Semua tersimpan di `theme.json`, dipakai ulang pada login berikutnya.

### Model jawaban

Menu `☰` (atau baris Model di Settings) memilih model; pilihannya tersimpan di
`~/.lifeos/model.txt`. Daftar model gratis ditarik ke `~/.lifeos/freemodels.json`.

---

## Struktur modul

Pemekaran 2026-09-30: `assistant.py` 3.311 baris dipecah murni **secara
struktural** (kode dipindah apa adanya), perilaku tidak berubah.

| Berkas | Isi |
|---|---|
| `assistant.py` (~2.370) | inti: `class Assistant` — overlay kucing/komik, sidebar aplikasi, chat, IPC, settings, `log_crash`, `__main__` |
| `uikit.py` | konstan bersama: path, skala DPI, geometri, warna statis, state skin/ukuran, helper warna |
| `theme.py` | data tema (`THEME`, `DEFAULT_THEME`, `BUNNY`, `THEME_FILE`) — `THEME` dimutasi di tempat, tidak pernah di-rebind |
| `charselect.py` | `CharSelectMixin`: layar pilih karakter (`CS_*`, `_cs_*`) |
| `hotkey.py` | `HotkeyMixin`: `RegisterHotKey` + fallback polling + `_combo_pressed` |
| `tray.py` | `TrayMixin`: ikon tray pystray |
| `alarm.py`, `ringtone.py` | alarm & nada dering |
| `start-assistant.vbs` | peluncur tanpa konsol |

Modul di `desk/` diimpor sebagai paket datar (`from uikit import ...`) karena
`desk/` bukan package — `sys.path` memuat folder `desk/`.

---

## Hotkey & tray

- **Utama**: `RegisterHotKey` di thread sendiri (`Ctrl+Alt+K`, `MOD_NOREPEAT`)
  — nol CPU, WM_HOTKEY dikirim ke jendela tak terlihat berjudul
  **"LifeOS Hotkey"** (kelas `LifeOSHotkeyWnd`).
- **Cadangan**: kalau kombinasi sudah terpegang proses lain, jatuh ke polling
  tiap 50 ms lewat `GetAsyncKeyState`.
- **Perilaku**: satu tekan saat asisten tersembunyi = **tampilkan**
  (deiconify + topmost + lift); satu tekan saat sedang tampil =
  **sembunyikan** — toggle, edge-triggered (tahan tombol tidak nembak).
- **Tray**: `pystray` opsional — kalau tidak terpasang, asisten tetap jalan
  dan hotkey tetap berfungsi. Menunya cuma **Buka LifeOS** (klik ganda),
  **Overlay kucing**, dan **Keluar**; menyembunyikan hanya lewat `✕` / `–`
  di jendela atau `Ctrl+Alt+K`. Menu tray sengaja **bukan** toggle —
  "Buka LifeOS" harus selalu memanggil, bukan malah menyembunyikan.
- **Linux / macOS**: `RegisterHotKey` tidak ada di sana, jadi thread hotkey
  memakai `pynput` (`GlobalHotKeys` `<ctrl>+<alt>+k`). Tanpa `pynput`, atau
  kalau sistem menolak (Wayland; macOS tanpa izin Accessibility), thread
  berakhir dengan pesan di log dan asisten **tetap jalan** — buka dari tray.
  Uji `RegisterHotKey` (`tests/verify_hotkey.py`) otomatis dilewati di luar
  Windows.

---

## Diagnosa

```powershell
python lifeos.py doctor
```

Pemeriksaan yang menyentuh asisten:

| Item | Arti |
|---|---|
| `Daemon (dashboard)` | `GET http://127.0.0.1:8130/` dijawab |
| `Asisten desktop` | PID proses `assistant.py` (WMI); kalau mati, catatannya menyebut cara menyalakan (`lifeos assistant start`) |
| `Asisten autostart` | `Startup\LifeOS-Assistant.vbs` ada & bebas BOM — tanpa ini kucing tak nyala lagi setelah reboot |
| `Hotkey Ctrl+Alt+K` | jendela "LifeOS Hotkey" ada — jendela hanya dibuat kalau `RegisterHotKey` **sukses**, jadi ini bukti terdaftar tanpa perlu menekan tombolnya |
| `Launcher VBS` | `lifeos-daemon.vbs`, `lifeos-assistant.vbs` & pasangan di Startup bebas BOM |

### Log crash

Asisten hampir selalu dibuka tanpa console, jadi traceback yang dicetak ke
`stderr` lenyap tak terlihat. Semua fatal ditulis ke:

```
~/.lifeos/logs/assistant.log      (rotasi 512 KB → assistant.log.old)
```

Yang dicatat: exception di `__main__`, **dan** exception di dalam callback Tk
(`report_callback_exception`) — penyebab paling sering jendela tiba-tiba hilang.

### VBS: "Invalid character / 800A0408"

BOM (`EF BB BF`) di depan `.vbs` membuat WSH gagal kompil di Line 1 Char 1 —
dialog Windows Script Host muncul tiap login. Penyebabnya penulisan
`UTF8Encoding $true` di installer; kini `install.ps1` menulis **tanpa BOM**
(`UTF8Encoding $false`) dan `doctor` memeriksanya. Kalau muncul lagi:

```powershell
# hapus BOM pada peluncur daemon + asisten (repo dan Startup)
foreach ($f in "$pwd\lifeos-daemon.vbs", "$pwd\lifeos-assistant.vbs",
  "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\LifeOS.vbs",
  "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\LifeOS-Assistant.vbs") {
  if (Test-Path $f) {
    $b = [IO.File]::ReadAllBytes($f)
    if ($b[0] -eq 0xEF) { [IO.File]::WriteAllBytes($f, $b[3..($b.Length-1)]) }
  }
}
```

---

## Cadangan data asisten

Semua state asisten hidup di `~/.lifeos` (skin, ukuran, tema, model, DB, log):

```powershell
python lifeos.py backup                      # zip; rahasia TIDAK ikut
python lifeos.py backup --with-secrets       # ikut secrets.json (hati-hati)
python lifeos.py restore "<zip>" --yes       # daemon harus mati
python lifeos.py restore "<zip>" --yes --force
```

- DB disalin lewat API backup SQLite (konsisten walau daemon menulis), WAL/SHM
  tidak ikut dan dibuang saat dipulihkan.
- `restore` menolak selama daemon hidup (port 8130) — menimpa DB yang sedang
  dipakai = korupsi.
- Sebelum menimpa, state sekarang otomatis dicadangkan lebih dulu.
- `logs/` ikut diarsipkan tapi tidak pernah ditulis balik.

---

## Verifikasi

```powershell
python tests/run_all.py              # 10 suite, 317 pemeriksaan
python tests/run_all.py --ci         # mode CI: screenshot dilewati (320 cek)
python -m pyflakes desk lifeos.py core/backup.py tests   # gerbang CI
```

Suite yang menyentuh asisten desktop: `verify_ui`, `verify_theme`,
`verify_charselect`, `verify_cs_scale`, `verify_scroll`, `verify_win`,
`verify_round3`, `verify_hotkey`, `verify_backup`.

`verify_hotkey` butuh asisten **tidak berjalan** (hotkey hanya boleh dipegang
satu proses) — runner mendeteksi dan melewatkannya sendiri.

Jaring pengaman state: `run_all.py` menyimpan lalu memulihkan
`theme.json` / `skin.txt` / `kscale.txt` / `model.txt`. Untuk suite yang
dijalankan **langsung** (`python tests/verify_theme.py`), modul
`tests/_state.py` memulihkannya sendiri saat proses keluar — preset ukuran
Anda tidak bisa lagi tertimpa diam-diam oleh uji.
