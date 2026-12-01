<#
.SYNOPSIS
    jam.ps1 - program pengatur jam kerja Rodi.

.DESCRIPTION
    Satu pintu untuk semua soal jadwal: lihat status, tambah/hapus shift,
    pasang/copot scheduler Windows, jeda/lanjut, dan jalan manual.
    Konfigurasi tinggal di shifts.json (boleh disunting tangan).

    Contoh:
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi pasang
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi pasang -Apply
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi tambah -Nama Siang -Jam "12:00" -BatasJam 2 -BerhentiJam 14
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi hapus -Nama Siang
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi jalan
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi sekali -Jam "10:00" -BerhentiJam 12
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi otonom
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi jeda
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi lanjut
        powershell -ExecutionPolicy Bypass -File rodi\jam.ps1 -Aksi copot -Apply
#>
param(
    [string]$Aksi = "status",   # status|pasang|copot|tambah|hapus|jalan|sekali|otonom|antrean|jeda|lanjut
    [string]$Nama = "",
    [string]$Jam = "",
    [int]$BatasJam = 0,
    [int]$BerhentiJam = -1,     # 0 = sampai tengah malam; >0 = jam berhenti (mis. 8)
    [int]$MaxIter = 6,
    [switch]$Paksa,             # jalan di luar jam kerja
    [switch]$Apply              # pasang/copot scheduler betulan (tanpa ini = dry run)
)

$ErrorActionPreference = "Stop"
$RodiDir = $PSScriptRoot
$ShiftsFile = Join-Path $RodiDir "shifts.json"
$QueueFile = Join-Path $RodiDir "queue.md"
$RunsDir = Join-Path $RodiDir "runs"
$StopFile = Join-Path $RodiDir "STOP"
$RodiScript = Join-Path $RodiDir "rodi.ps1"

function Say($m) { Write-Host "  $m" }

function Get-Shifts() {
    if (-not (Test-Path $ShiftsFile)) {
        Write-Host "  shifts.json tidak ada."
        exit 1
    }
    $cfg = Get-Content $ShiftsFile -Raw -Encoding UTF8 | ConvertFrom-Json
    return @($cfg.shifts)
}

function Save-Shifts($shifts) {
    # Tanpa BOM: dibaca Python (json) dan PowerShell tanpa masalah.
    $json = @{ shifts = @($shifts) } | ConvertTo-Json -Depth 4
    [System.IO.File]::WriteAllText($ShiftsFile, $json, (New-Object System.Text.UTF8Encoding $false))
}

function Parse-Jam($s) {
    if ($s -notmatch '^([01]?\d|2[0-3]):([0-5]\d)$') { return -1 }
    return [int]$Matches[1] * 60 + [int]$Matches[2]
}

function Window-Menit($sh) {
    # Kembalikan @{ Mulai = menit; Akhir = menit } (Akhir 1440 bila berhentiJam 0).
    $mulai = Parse-Jam $sh.jam
    $akhir = if ([int]$sh.berhentiJam -eq 0) { 1440 } else { [int]$sh.berhentiJam * 60 }
    return @{ Mulai = $mulai; Akhir = $akhir }
}

function In-Window($sh, $nowMin) {
    $w = Window-Menit $sh
    return ($nowMin -ge $w.Mulai -and $nowMin -lt $w.Akhir)
}

function Stop-Extra($sh) {
    if ([int]$sh.berhentiJam -gt 0) { return " -StopHour $([int]$sh.berhentiJam)" }
    return ""
}

function Task-State($taskName) {
    try {
        $out = schtasks /Query /TN $taskName 2>&1 | Out-String
        $line = ($out -split "`r?`n" | Where-Object { $_ -match 'Ready|Running|Disabled' } | Select-Object -First 1)
        if ($line) {
            $parts = ($line -split '\s{2,}' | Where-Object { $_.Trim() })
            return @{ Ada = $true; Next = $parts[1].Trim(); Status = $parts[2].Trim() }
        }
        return @{ Ada = $true; Next = "?"; Status = "?" }
    } catch { return @{ Ada = $false; Next = "-"; Status = "-" } }
}

function Queue-Counts() {
    $buka = 0; $selesai = 0; $gagal = 0
    if (Test-Path $QueueFile) {
        foreach ($ln in (Get-Content $QueueFile -Encoding UTF8)) {
            if ($ln -match '^- \[ \] (?!manual:)') { $buka++ }
            elseif ($ln -match '^- \[x\]') { $selesai++ }
            elseif ($ln -match '^- \[(!|SKIP-BAHAYA)\]') { $gagal++ }
        }
    }
    return @{ Buka = $buka; Selesai = $selesai; Gagal = $gagal }
}

function Get-InstalledRodiTasks() {
    # Task Rodi yang benar-benar terpasang di Task Scheduler (prefix LifeOS-Rodi).
    # Dipakai Sync-Tasks untuk MENCOPOT task yang sudah tak berhak jalan —
    # tanpa ini, mencentang 'aktif' = off tidak pernah mematikan scheduler.
    try {
        return @(Get-ScheduledTask -TaskName "LifeOS-Rodi*" -ErrorAction SilentlyContinue |
                 ForEach-Object { ($_.TaskName -split '\\')[-1] })
    } catch { return @() }
}

function Show-Status() {
    $shifts = Get-Shifts
    $now = Get-Date
    $nowMin = $now.Hour * 60 + $now.Minute
    Say "JAM KERJA RODI - $($now.ToString('HH:mm'))"
    Say ""
    foreach ($sh in $shifts) {
        $st = Task-State $sh.task
        $diDalam = if (In-Window $sh $nowMin) { "YA" } else { "-" }
        $stopTxt = if ([int]$sh.berhentiJam -eq 0) { "00:00" } else { "{0:D2}:00" -f [int]$sh.berhentiJam }
        $sched = if ($st.Ada) { "$($st.Status), berikut $($st.Next)" } else { "BELUM TERPASANG" }
        $maksTxt = if ([int]$sh.batasJam -le 0) { "tanpa batas" } else { "maks $([int]$sh.batasJam) jam" }
        $mode = if ($sh.otonom) { "otonom" } else { "antrean" }
        Say ("[{0}] {1} mulai {2} s/d {3} ({4}, {5}) aktif={6} diJam={7} sched={8}" -f `
            $sh.nama, $sh.task, $sh.jam, $stopTxt, $maksTxt, $mode, $sh.aktif, $diDalam, $sched)
    }
    # Peringatan tumpang tindih (perkiraan, asumsi shift sehari).
    for ($a = 0; $a -lt $shifts.Count; $a++) {
        for ($b = $a + 1; $b -lt $shifts.Count; $b++) {
            $wa = Window-Menit $shifts[$a]; $wb = Window-Menit $shifts[$b]
            if ($shifts[$a].aktif -and $shifts[$b].aktif -and $wa.Mulai -lt $wb.Akhir -and $wb.Mulai -lt $wa.Akhir) {
                Say ("! PERINGATAN: shift {0} dan {1} tumpang tindih." -f $shifts[$a].nama, $shifts[$b].nama)
            }
        }
    }
    # Task yatim: masih terpasang padahal shift-nya nonaktif atau sudah dihapus.
    # Ini penyebab "sudah kucentang off tapi jadwalnya tetap jalan".
    $harusAktif = @($shifts | Where-Object { $_.aktif } | ForEach-Object { $_.task })
    foreach ($n in (Get-InstalledRodiTasks | Sort-Object -Unique)) {
        if ($harusAktif -notcontains $n) {
            Say "! PERINGATAN: task '$n' masih TERPASANG tapi shift-nya nonaktif/hapus."
            Say "             Jalankan '-Aksi pasang -Apply' (tombol Terapkan) untuk mencopotnya."
        }
    }
    # Shift berikut.
    $best = $null; $bestIn = 99999
    foreach ($sh in $shifts) {
        if (-not $sh.aktif) { continue }
        $mulai = Parse-Jam $sh.jam
        $selisih = $mulai - $nowMin
        if ($selisih -lt 0) { $selisih += 1440 }
        if ($selisih -lt $bestIn) { $bestIn = $selisih; $best = $sh }
    }
    if ($best) {
        $kapan = if ($bestIn -eq 0) { "sekarang" } else { "dlm {0} mnt" -f $bestIn }
        Say ("Shift berikut: {0} ({1}) {2}" -f $best.nama, $best.jam, $kapan)
    }
    $q = Queue-Counts
    Say ("Antrean: {0} buka, {1} selesai, {2} gagal/skip" -f $q.Buka, $q.Selesai, $q.Gagal)
    if (Test-Path $StopFile) { Say "Status: JEDA (berkas STOP ada). Pakai -Aksi lanjut." }
    if (Test-Path $RunsDir) {
        $runs = Get-ChildItem $RunsDir -Filter "*.log" | Sort-Object LastWriteTime -Descending | Select-Object -First 3
        foreach ($r in $runs) { Say ("Log: {0} ({1})" -f $r.Name, $r.LastWriteTime.ToString("dd/MM HH:mm")) }
    }
}

function Sync-Tasks($copot) {
    $shifts = Get-Shifts
    # Daftar task yang BENAR-BENAR ada di Task Scheduler sekarang.
    $terpasang = Get-InstalledRodiTasks
    if ($copot) {
        $names = @($shifts | ForEach-Object { $_.task }) +
                 @("LifeOS-Rodi", "LifeOS-Rodi-Pagi") + @($terpasang)
        $names = $names | Where-Object { $_ } | Sort-Object -Unique
        foreach ($n in $names) {
            if (-not $Apply) { Say "- akan mencopot task '$n' (tambah -Apply)" }
            else {
                Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
                Say "+ task '$n' dicopot."
            }
        }
        return
    }
    $harus = @()
    foreach ($sh in $shifts) {
        if (-not $sh.aktif) { Say "- lewati $($sh.nama) (nonaktif)"; continue }
        $harus += $sh.task
        $mode = if ($sh.otonom) { "otonom" } else { "antrean" }
        $maksTxt = if ([int]$sh.batasJam -le 0) { "tanpa batas" } else { "maks $([int]$sh.batasJam) jam" }
        $extra = (Stop-Extra $sh)
        if ($sh.otonom) { $extra += " -Otonom" }
        if (-not $Apply) {
            Say ("- akan pasang {0} harian {1} {2} {3}{4} (tambah -Apply)" -f $sh.task, $sh.jam, $maksTxt, $mode, $extra)
            continue
        }
        $arg = "-WindowStyle Hidden -ExecutionPolicy Bypass -File `"$RodiScript`"$extra"
        $act = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arg
        $trg = New-ScheduledTaskTrigger -Daily -At $sh.jam
        $limit = if ([int]$sh.batasJam -le 0) { [TimeSpan]::Zero } else { New-TimeSpan -Hours ([int]$sh.batasJam) }
        $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -ExecutionTimeLimit $limit `
            -StartWhenAvailable
        Register-ScheduledTask -TaskName $sh.task -Action $act -Trigger $trg `
            -Settings $set -Description "LifeOS Rodi: antrean opencode headless" -Force | Out-Null
        Say ("+ task '{0}' terpasang (harian {1})." -f $sh.task, $sh.jam)
    }

    # --- sinkron: copot task yang tak lagi berhak jalan ---------------------
    # Tanpa bagian ini, men-offkan centang 'aktif' atau menghapus shift hanya
    # melewatkan pemasangan — task lama tetap Ready di Task Scheduler dan
    # tetap jalan tiap harinya (perilaku lama yang membingungkan user).
    $kandidat = @($terpasang) + @($shifts | ForEach-Object { $_.task }) +
                @("LifeOS-Rodi", "LifeOS-Rodi-Pagi")
    foreach ($n in ($kandidat | Where-Object { $_ } | Sort-Object -Unique)) {
        if ($harus -contains $n) { continue }
        if (-not $Apply) {
            Say "- akan copot task '$n' (shift nonaktif/dihapus) (tambah -Apply)"
            continue
        }
        Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
        Say "- task '$n' dicopot (tak ada di daftar shift aktif)."
    }
}

function Add-Shift() {
    if (-not $Nama) { Say "Isi -Nama."; exit 2 }
    if ((Parse-Jam $Jam) -lt 0) { Say "Jam '$Jam' salah. Format HH:mm (mis. 03:00)."; exit 2 }
    if ($BatasJam -lt 0 -or $BatasJam -gt 12) { Say "BatasJam 0-12 (0 = tanpa batas)."; exit 2 }
    if ($BerhentiJam -lt 0 -or $BerhentiJam -gt 23) { Say "BerhentiJam 0-23 (0 = sampai tengah malam)."; exit 2 }
    $shifts = Get-Shifts
    if ($shifts | Where-Object { $_.nama -eq $Nama }) { Say "Shift '$Nama' sudah ada."; exit 2 }
    $task = "LifeOS-Rodi-$Nama"
    $shifts += [pscustomobject]@{ nama = $Nama; task = $task; jam = $Jam; batasJam = $BatasJam; berhentiJam = $BerhentiJam; aktif = $true; otonom = $true }
    Save-Shifts $shifts
    Say "+ shift '$Nama' tersimpan (task $task). Jalankan '-Aksi pasang -Apply' untuk pasang scheduler."
}

function Remove-Shift() {
    if (-not $Nama) { Say "Isi -Nama."; exit 2 }
    $shifts = Get-Shifts
    $sisa = @($shifts | Where-Object { $_.nama -ne $Nama })
    if ($sisa.Count -eq $shifts.Count) { Say "Shift '$Nama' tidak ada."; exit 2 }
    Save-Shifts $sisa
    Say "- shift '$Nama' dihapus dari config. Tekan 'Terapkan' di laci (-Aksi pasang -Apply) untuk mencopot task scheduler-nya."
}

function Launch-Rodi($stopHour, $maxIter, $extra) {
    if (-not $extra) { $extra = @() }
    $args = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $RodiScript, "-MaxIter", "$maxIter")
    if ([int]$stopHour -gt 0) { $args += @("-StopHour", "$([int]$stopHour)") }
    $args += $extra
    & powershell @args
}

function Run-Now() {
    $shifts = Get-Shifts
    $now = Get-Date
    $nowMin = $now.Hour * 60 + $now.Minute
    $sh = $null
    if ($Nama) { $sh = $shifts | Where-Object { $_.nama -eq $Nama } | Select-Object -First 1 }
    else { $sh = $shifts | Where-Object { $_.aktif -and (In-Window $_ $nowMin) } | Select-Object -First 1 }
    if (-not $sh) {
        if (-not $Paksa) { Say "Di luar jam kerja. Pakai -Nama, atau -Paksa untuk tetap jalan."; exit 1 }
        $sh = $shifts | Where-Object { $_.aktif } | Select-Object -First 1
        Say "! -Paksa: pakai shift $($sh.nama)."
    }
    Say ("Jalan shift {0} (StopHour {1})..." -f $sh.nama, $sh.berhentiJam)
    $extra = @()
    if ($sh.otonom) { $extra += "-Otonom" }
    Launch-Rodi $sh.berhentiJam $MaxIter $extra
}

function Run-Antrean() {
    # Mode antrean manual (queue.md), sekali jalan.
    $shifts = Get-Shifts
    $now = Get-Date
    $nowMin = $now.Hour * 60 + $now.Minute
    $sh = $null
    if ($Nama) { $sh = $shifts | Where-Object { $_.nama -eq $Nama } | Select-Object -First 1 }
    else { $sh = $shifts | Where-Object { $_.aktif -and (In-Window $_ $nowMin) } | Select-Object -First 1 }
    if (-not $sh) {
        if (-not $Paksa) { Say "Di luar jam kerja. Pakai -Nama, atau -Paksa untuk tetap jalan."; exit 1 }
        $sh = $shifts | Where-Object { $_.aktif } | Select-Object -First 1
        Say "! -Paksa: pakai shift $($sh.nama)."
    }
    Say ("Antrean shift {0} (StopHour {1})..." -f $sh.nama, $sh.berhentiJam)
    Launch-Rodi $sh.berhentiJam $MaxIter @("-Antrean")
}

function Run-Otonom() {
    # AI tulis prompt sendiri dari tujuan.md. Tanpa antrean, tanpa manusia.
    $shifts = Get-Shifts
    $now = Get-Date
    $nowMin = $now.Hour * 60 + $now.Minute
    $sh = $null
    if ($Nama) { $sh = $shifts | Where-Object { $_.nama -eq $Nama } | Select-Object -First 1 }
    else { $sh = $shifts | Where-Object { $_.aktif -and (In-Window $_ $nowMin) } | Select-Object -First 1 }
    if (-not $sh) {
        if (-not $Paksa) { Say "Di luar jam kerja. Pakai -Nama, atau -Paksa untuk tetap jalan."; exit 1 }
        $sh = $shifts | Where-Object { $_.aktif } | Select-Object -First 1
        Say "! -Paksa: pakai shift $($sh.nama)."
    }
    Say ("Otonom shift {0} (StopHour {1})..." -f $sh.nama, $sh.berhentiJam)
    Launch-Rodi $sh.berhentiJam $MaxIter @("-Otonom")
}

function Run-Sekali() {
    # Jalan SATU KALI dalam jendela jam, tanpa menyentuh scheduler.
    if ((Parse-Jam $Jam) -lt 0) { Say "Isi -Jam HH:MM (mis. 10:00)."; exit 2 }
    if ($BerhentiJam -lt 0 -or $BerhentiJam -gt 23) { Say "Isi -BerhentiJam 0-23."; exit 2 }
    $now = Get-Date
    $nowMin = $now.Hour * 60 + $now.Minute
    $mulai = Parse-Jam $Jam
    $akhir = if ($BerhentiJam -eq 0) { 1440 } else { $BerhentiJam * 60 }
    $stopTxt = if ($BerhentiJam -eq 0) { "00:00" } else { "{0:D2}:00" -f $BerhentiJam }
    $diDalam = ($nowMin -ge $mulai -and $nowMin -lt $akhir)
    if (-not $diDalam -and -not $Paksa) {
        if ($nowMin -lt $mulai) { Say ("Belum masuk jendela (kurang {0} mnt). Pakai -Paksa untuk tetap jalan." -f ($mulai - $nowMin)) }
        else { Say "Jendela sudah lewat. Pakai -Paksa untuk tetap jalan." }
        exit 1
    }
    Say ("Sekali: jendela {0} s/d {1}, berhenti {2}..." -f $Jam, $stopTxt, $stopTxt)
    Launch-Rodi $BerhentiJam $MaxIter
}

switch ($Aksi.ToLower()) {
    "status" { Show-Status }
    "pasang" { Sync-Tasks $false }
    "copot"  { Sync-Tasks $true }
    "tambah" { Add-Shift }
    "hapus"  { Remove-Shift }
    "jalan"  { Run-Now }
    "sekali" { Run-Sekali }
    "otonom" { Run-Otonom }
    "antrean" { Run-Antrean }
    "jeda"   { New-Item -ItemType File -Force $StopFile | Out-Null; Say "+ jeda: berkas STOP dibuat." }
    "lanjut" { Remove-Item $StopFile -Force -ErrorAction SilentlyContinue; Say "+ lanjut: berkas STOP dihapus." }
    default  { Say "Aksi '$Aksi' tidak dikenal: status|pasang|copot|tambah|hapus|jalan|sekali|otonom|antrean|jeda|lanjut."; exit 2 }
}
