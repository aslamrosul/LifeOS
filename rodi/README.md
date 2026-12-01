# Rodi — autopilot antrean opencode

Rodi menjalankan prompt yang **sudah kamu setujui** di `queue.md` lewat
`opencode run` (headless, tanpa klik GUI), satu per satu, lalu mencatat
hasilnya ke LifeOS. Dua Scheduled Task: `LifeOS-Rodi` tiap 20:30
(berhenti 00:00) dan `LifeOS-Rodi-Pagi` tiap 03:00 (berhenti 08:00).

```
queue.md  (kamu tulis/centang, satu baris = satu sesi opencode)
   |
rodi.ps1  (ambil baris [ ] pertama -> opencode run -> simpan runs/ ->
           centang [x] -> lifeos log -> lanjut baris berikut)
```

## Pakai

```powershell
# Lihat rencana tanpa menjalankan apa pun
powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1 -DryRun

# Sekali jalan (satu item antrean) — untuk tes
powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1 -Once

# Jalan penuh = mode OTONOM (default): AI tulis prompt sendiri dari tujuan.md.
# (item berjalan boleh lewat jam berhenti; item baru tidak dimulai)
powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1

# Mode antrean(queue.md) bila perlu perintah manual:
powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1 -Antrean
```

## Atur jam kerja

```powershell
# Lihat status: shift, scheduler, antrean, log terakhir
powershell -ExecutionPolicy Bypass -File rodi\jam.ps1

# Tambah shift baru lalu pasang scheduler
powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi tambah -Nama Siang -Jam "12:00" -BatasJam 2 -BerhentiJam 14
powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi pasang -Apply

# Jalan manual sekarang / jeda / lanjut
powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi jalan
powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi jeda
powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi lanjut
```

Konfigurasi: `rodi/shifts.json`. `install-rodi.ps1` hanya teruskan ke `jam.ps1`.

`-Aksi pasang -Apply` (tombol **Terapkan** di laci) = **sinkron penuh**, bukan
cuma tambah: shift `aktif` dipasang, shift nonaktif **dicopot** dari Task
Scheduler, dan task yatim (shift yang sudah dihapus dari `shifts.json`) ikut
dibersihkan. Mencentang `aktif` / melepasnya tidak mematikan apa pun sampai
perintah ini dijalankan — dan `rodi.ps1` sendiri ikut mengecek `shifts.json`
sebelum jalan, sebagai rem kedua.

## Laci UI (drawer)

Jendela kecil di tepi kanan layar: ubah jam shift, tekan tombol,
tulis catatan. Buka kapan saja dengan **Ctrl+Alt+R**.

```powershell
python rodi\drawer.py --show   # langsung terlihat
python rodi\drawer.py          # mulai tersembunyi, panggil via Ctrl+Alt+R
```

Atau klik 2x `rodi\drawer.vbs` (tanpa jendela console).
Isi laci: daftar shift (jam mulai/berhenti/maks + centang aktif +
tombol Simpan jam), tombol Terapkan (simpan + sinkron scheduler),
Status/Jeda/Lanjut, tambah shift baru,
kotak catatan bertanggal (tersimpan di `rodi/catatan.md`), dan kotak log.
Baris "sekali": jalan satu kali dalam jendela jam tanpa masuk scheduler
(`jam.ps1 -Aksi sekali -Jam "10:00" -BerhentiJam 12`).

## Berhenti darurat

Buat berkas `rodi\STOP` (isi bebas) — loop berhenti di akhir item berjalan.
Hapus lagi untuk melanjutkan. Atau copot scheduler:

```powershell
powershell -ExecutionPolicy Bypass -File rodi\install-rodi.ps1 -Uninstall -Apply
```

## Aturan keras (jangan dilonggarkan diam-diam)

1. Prompt dari `queue.md` yang sudah disetujui — atau mode `-Otonom` yang baca
   `tujuan.md` lalu AI tulis prompt sendiri tiap putaran (tanpa manusia).
   Rodi tidak pernah mengarang di luar dua sumber itu.
2. Berhenti otomatis: tidak mulai item baru lewat jam berhenti shift
   (item yang sedang berjalan diselesaikan dulu, boleh lewat jam),
   berkas `STOP` ada, antrean habis / STATUS: SELESAI,
   6 item tercapai, atau opencode gagal auth (lapor via Telegram).
3. Tiap item jalan SAMPAI SELESAI tanpa batas waktu. Scheduler juga tanpa
   batas eksekusi (`batasJam: 0`). Rem darurat: berkas `STOP`.
4. Prompt yang cocok blocklist destruktif (`Remove-Item C:\`, `Format-`,
   `DROP TABLE`, `rm -rf /`…) ditandai `[SKIP-BAHAYA]`, tidak dijalankan.
5. Hasil tiap item: `runs/<waktu>.log` + `lifeos log --source rodi`.
