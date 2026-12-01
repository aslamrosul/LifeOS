<#
.SYNOPSIS
    Rodi - jalankan antrean prompt (rodi/queue.md) lewat `opencode run` headless.

.DESCRIPTION
    Satu item antrean = satu sesi opencode non-interaktif di repo ini.
    Hasil disimpan ke rodi/runs/, item dicentang, dan dicatat via lifeos log.
    Setiap item jalan SAMPAI SELESAI tanpa batas waktu (boleh lewat jam
    berhenti; yang dibatasi hanya MULAI item baru). Berhenti sendiri saat:
    antrean habis / tujuan SELESAI, ada berkas rodi/STOP, batas iterasi
    tercapai, atau opencode gagal auth.

    Mode default OTONOM: tanpa antrean. AI baca tujuan.md + hasil putaran lalu,
    tulis prompt sendiri tiap putaran sampai STATUS: SELESAI.
    Pakai -Antrean untuk mode antrean queue.md (satu baris = satu sesi).

    Contoh:
        powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1 -DryRun
        powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1 -Once
        powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1 -Antrean
#>
param(
    [switch]$DryRun,          # hanya tampilkan rencana
    [switch]$Once,             # satu item saja lalu berhenti
    [switch]$Otonom,           # (kompat) paksa mode otonom; kini default
    [switch]$Antrean,          # paksa mode antrean queue.md
    [int]$MaxIter = 6,         # batas item per jalan
    [string]$Model = "opencode/muse-spark-1.3-contributor-free",
    [string]$Repo = "",         # kosong = parent folder rodi/
    [int]$StopHour = 0          # 0 = shift malam (berhenti 00:00); >0 = jam berhenti shift pagi (mis. 8)
)

$ErrorActionPreference = "Stop"
$RodiDir = $PSScriptRoot
if (-not $Repo) { $Repo = Split-Path -Parent $RodiDir }
$QueueFile = Join-Path $RodiDir "queue.md"
$RunsDir = Join-Path $RodiDir "runs"
$StopFile = Join-Path $RodiDir "STOP"

# Prompt destruktif: tidak dijalankan, ditandai SKIP-BAHAYA.
$Blocklist = @(
    'Remove-Item\s+.*C:\\', 'Format-[A-Z]\w*', 'DROP\s+TABLE',
    'rm\s+-rf\s+/', 'mkfs', ':heap:', 'Disable-ScheduledTask'
)

function Say($m) { Write-Host "  $m" }

function PastDeadline() {
    $h = (Get-Date).Hour
    if ($StopHour -gt 0) { return ($h -ge $StopHour) }  # shift pagi: berhenti saat jam berhenti tiba
    return ($h -ge 0 -and $h -lt 6)   # shift malam: lewat tengah malam -> berhenti
}

function Test-ShiftBolehJalan() {
    # Rem KEDUA terhadap "jadwal sudah dimatikan tapi tetap jalan".
    # Task Scheduler kadang masih menyimpan task lama (centang 'aktif' dilepas
    # atau shift dihapus tanpa -Aksi pasang -Apply). scheduler tak membaca
    # shifts.json, jadi dicek di sini sebelum satu putaran pun dimulai.
    $ShiftsFile = Join-Path $RodiDir "shifts.json"
    if (-not (Test-Path $ShiftsFile)) { return $true }
    try {
        $cfg = Get-Content $ShiftsFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $shifts = @($cfg.shifts)
    } catch { return $true }              # config rusak: jangan blok diam-diam
    if (-not $shifts) { return $true }
    if (-not @($shifts | Where-Object { $_.aktif })) {
        Say "Semua shift nonaktif di shifts.json - berhenti."
        return $false
    }
    $now = Get-Date
    $nowMin = $now.Hour * 60 + $now.Minute
    foreach ($sh in $shifts) {
        if ($sh.jam -notmatch '^([01]?\d|2[0-3]):([0-5]\d)$') { continue }
        $mulai = [int]$Matches[1] * 60 + [int]$Matches[2]
        $akhir = if ([int]$sh.berhentiJam -eq 0) { 1440 } else { [int]$sh.berhentiJam * 60 }
        if ($nowMin -ge $mulai -and $nowMin -lt $akhir) {
            if (-not $sh.aktif) {
                Say "Shift '$($sh.nama)' nonaktif tetapi task lama masih memanggil rodi - berhenti."
                Say "(jalankan rodi\jam.ps1 -Aksi pasang -Apply / tombol Terapkan untuk mencopot task)"
                return $false
            }
            return $true                   # jendela aktif: boleh jalan
        }
    }
    return $true                           # di luar semua jendela: biarkan
}

function Get-NextItem() {
    $lines = Get-Content $QueueFile -Encoding UTF8
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^- \[ \] (?!manual:)(.+)$') { return @{ Index = $i; Text = $Matches[1].Trim() } }
    }
    return $null
}

function Set-ItemState($index, $mark, $note) {
    $lines = Get-Content $QueueFile -Encoding UTF8
    $lines[$index] = "- [$mark] " + ($lines[$index] -replace '^- \[[ x!]\] ', '') + " ($note)"
    Set-Content $QueueFile $lines -Encoding UTF8
}

function Send-Tele($text) {
    try {
        Push-Location $Repo
        & python lifeos.py telegram send $text 2>&1 | Out-Null
        Pop-Location
    } catch { Say "! telegram gagal: $_" }
}

function Write-LifeosLog($title, $summary, $files) {
    try {
        Push-Location $Repo
        & python lifeos.py log --title $title --summary $summary --files $files --source rodi 2>&1 | Out-Null
        Pop-Location
    } catch { Say "! lifeos log gagal: $_" }
}

# ---------------- pralayar ----------------
$StopLabel = if ($StopHour -gt 0) { "{0:D2}:00" -f $StopHour } else { "00:00" }
Say "RODI - antrean opencode headless"
Say "Repo   : $Repo"
Say "Waktu  : $(Get-Date -Format 'HH:mm')"
if ((PastDeadline) -and (-not $DryRun)) { Say "Sudah lewat jam $StopLabel - berhenti."; exit 0 }
if (Test-Path $StopFile) { Say "Berkas STOP ada - berhenti."; exit 0 }
if (-not (Test-ShiftBolehJalan)) { exit 0 }
if (-not (Test-Path $QueueFile)) { Say "queue.md tidak ada - berhenti."; exit 1 }
try { opencode --version 2>&1 | Out-Null } catch { Say "opencode tidak di PATH - berhenti."; exit 1 }

$Suffix = " [Mode non-interaktif: jangan bertanya, ambil keputusan sendiri, " +
          "kerjakan sampai tuntas tanpa batas waktu, akhiri dengan ringkasan hasil.]"

$done = 0
$goal = ""
$prevTail = "(putaran pertama)"
if ($Antrean) { $Otonom = $false } else { $Otonom = $true }  # default otonom
if ($Otonom) {
    $goalFile = Join-Path $RodiDir "tujuan.md"
    if (-not (Test-Path $goalFile)) { Say "tujuan.md tidak ada - berhenti."; exit 1 }
    $goal = (Get-Content $goalFile -Raw -Encoding UTF8).Trim()
    if (-not $goal) { Say "tujuan.md kosong - berhenti."; exit 1 }
    Say "Mode OTONOM: AI tulis prompt sendiri dari tujuan.md."
}
if ($DryRun) {
    if ($Otonom) {
        Say "Mode OTONOM (default): prompt dari tujuan.md + hasil lalu."
        Say ("Tujuan: {0}..." -f $goal.Substring(0, [Math]::Min(90, $goal.Length)))
        Say "Dry run: tidak menjalankan opencode."
        exit 0
    }
    $lines = Get-Content $QueueFile -Encoding UTF8
    $n = 0
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^- \[ \] (?!manual:)(.+)$') {
            $n++
            Say "Item ${n}: $($Matches[1].Trim().Substring(0, [Math]::Min(90, $Matches[1].Trim().Length)))... (akan jalan)"
        }
    }
    Say "Dry run: $n item antrean, tidak menjalankan opencode."
    exit 0
}
while ($done -lt $MaxIter) {
    if (PastDeadline) { Say "Melewati jam $StopLabel - tidak mulai item baru (item berjalan diselesaikan dulu)."; break }
    if (Test-Path $StopFile) { Say "Berkas STOP muncul - berhenti."; break }

    $item = $null
    if ($Otonom) {
        $prompt = $goal + "`n`nHASIL PUTARAN SEBELUMNYA:`n$prevTail`n`n" +
            "Tutup jawabanmu dengan tepat satu baris 'STATUS: SELESAI' bila tujuan tercapai, atau 'STATUS: LANJUT' bila belum."
        Say "Otonom putaran $($done + 1): prompt dari tujuan.md + hasil lalu..."
    } else {
        $item = Get-NextItem
        if (-not $item) { Say "Antrean habis ($done item jalan)."; break }
        $prompt = $item.Text
        Say "Item $($done + 1): $($prompt.Substring(0, [Math]::Min(90, $prompt.Length)))..."
    }

    foreach ($pat in $Blocklist) {
        if ($prompt -match $pat) {
            Say "! cocok blocklist ($pat) -> SKIP-BAHAYA."
            if ($item) { Set-ItemState $item.Index "SKIP-BAHAYA" (Get-Date -Format 'HH:mm') }
            $prompt = $null; break
        }
    }
    if (-not $prompt) { $done++; continue }

    if ($DryRun) { Say "(dry run)"; $done++; continue }

    New-Item -ItemType Directory -Force $RunsDir | Out-Null
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $logFile = Join-Path $RunsDir "$stamp.log"
    $full = $prompt + $Suffix

    $job = Start-Job -ScriptBlock {
        param($repo, $full, $model, $stamp)
        Set-Location $repo
        $args = @("run", "--dir", $repo, "--title", "rodi-$stamp") +
                $(if ($model) { @("-m", $model) } else { @() }) + @($full)
        & opencode @args 2>&1
    } -ArgumentList $Repo, $full, $Model, $stamp

    Say "jalan sampai selesai (tanpa batas waktu, boleh lewat jam $StopLabel)..."
    Wait-Job $job | Out-Null
    $out = Receive-Job $job
    Remove-Job $job | Out-Null
    if ($out -match '(?i)not logged in|unauthorized|auth.*(failed|required)|401') {
        $out | Out-File $logFile -Encoding UTF8
        if ($item) { Set-ItemState $item.Index "!" "auth-gagal $(Get-Date -Format 'HH:mm')" }
        Say "! opencode gagal auth - berhenti + lapor Telegram."
        Send-Tele "Rodi berhenti: opencode butuh login ulang. Log: runs/$(Split-Path $logFile -Leaf)"
        break
    }
    $out | Out-File $logFile -Encoding UTF8
    $full | Out-File ($logFile -replace '\.log$', '.prompt.txt') -Encoding UTF8
    if ($item) { Set-ItemState $item.Index "x" "selesai $(Get-Date -Format 'HH:mm')" }
    $tail = (($out | Out-String) -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 5) -join " "
    $prevTail = $tail
    if ($Otonom -and ($out -match '(?m)^STATUS:\s*SELESAI')) {
        Write-LifeosLog "Rodi: tujuan SELESAI" $tail.Substring(0, [Math]::Min(400, $tail.Length)) "rodi/tujuan.md"
        Say "Tujuan SELESAI."
        $done++
        break
    }
    Write-LifeosLog "Rodi: item selesai" $tail.Substring(0, [Math]::Min(400, $tail.Length)) "rodi/queue.md"
    Say "+ log: runs/$(Split-Path $logFile -Leaf)"

    $done++
    if ($Once) { break }
    Start-Sleep -Seconds 5
}

Say "Rodi selesai: $done item, $(Get-Date -Format 'HH:mm')."
if ($done -gt 0 -and -not $DryRun) {
    if ($Otonom) { Send-Tele "Rodi selesai: $done putaran otonom jalan. Cek runs/ + lifeos log --source rodi." }
    else { Send-Tele "Rodi selesai: $done item antrean jalan. Cek runs/ + lifeos log --source rodi." }
}
exit 0
