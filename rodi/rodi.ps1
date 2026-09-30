<#
.SYNOPSIS
    Rodi - jalankan antrean prompt (rodi/queue.md) lewat `opencode run` headless.

.DESCRIPTION
    Satu item antrean = satu sesi opencode non-interaktif di repo ini.
    Hasil disimpan ke rodi/runs/, item dicentang, dan dicatat via lifeos log.
    Berhenti sendiri saat: antrean habis, jam >= 00:00, ada berkas rodi/STOP,
    batas iterasi tercapai, atau opencode gagal auth.

    Contoh:
        powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1 -DryRun
        powershell -ExecutionPolicy Bypass -File rodi\rodi.ps1 -Once
#>
param(
    [switch]$DryRun,          # hanya tampilkan rencana
    [switch]$Once,             # satu item saja lalu berhenti
    [int]$MaxIter = 6,         # batas item per jalan
    [int]$TimeoutSec = 600,    # batas waktu per item (10 menit)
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
if (PastDeadline) { Say "Sudah lewat jam $StopLabel - berhenti."; exit 0 }
if (Test-Path $StopFile) { Say "Berkas STOP ada - berhenti."; exit 0 }
if (-not (Test-Path $QueueFile)) { Say "queue.md tidak ada - berhenti."; exit 1 }
try { opencode --version 2>&1 | Out-Null } catch { Say "opencode tidak di PATH - berhenti."; exit 1 }

$Suffix = " [Mode non-interaktif: jangan bertanya, ambil keputusan sendiri, " +
          "selesaikan dalam $TimeoutSec detik, akhiri dengan ringkasan hasil.]"

$done = 0
if ($DryRun) {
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
    if (PastDeadline) { Say "Melewati jam $StopLabel - berhenti."; break }
    if (Test-Path $StopFile) { Say "Berkas STOP muncul - berhenti."; break }

    $item = Get-NextItem
    if (-not $item) { Say "Antrean habis ($done item jalan)."; break }

    $prompt = $item.Text
    Say "Item $($done + 1): $($prompt.Substring(0, [Math]::Min(90, $prompt.Length)))..."

    foreach ($pat in $Blocklist) {
        if ($prompt -match $pat) {
            Say "! cocok blocklist ($pat) -> SKIP-BAHAYA."
            if (-not $DryRun) { Set-ItemState $item.Index "SKIP-BAHAYA" (Get-Date -Format 'HH:mm') }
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

    $finished = Wait-Job $job -Timeout $TimeoutSec
    if (-not $finished) {
        Stop-Job $job | Out-Null
        $out = "TIMEOUT ${TimeoutSec}s - dihentikan paksa."
        Set-ItemState $item.Index "!" "timeout $(Get-Date -Format 'HH:mm')"
    } else {
        $out = Receive-Job $job
        Remove-Job $job | Out-Null
        if ($out -match '(?i)not logged in|unauthorized|auth.*(failed|required)|401') {
            $out | Out-File $logFile -Encoding UTF8
            Set-ItemState $item.Index "!" "auth-gagal $(Get-Date -Format 'HH:mm')"
            Say "! opencode gagal auth - berhenti + lapor Telegram."
            Send-Tele "Rodi berhenti: opencode butuh login ulang. Log: runs/$(Split-Path $logFile -Leaf)"
            break
        }
        $out | Out-File $logFile -Encoding UTF8
        Set-ItemState $item.Index "x" "selesai $(Get-Date -Format 'HH:mm')"
    }
    $tail = (($out | Out-String) -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 5) -join " "
    Write-LifeosLog "Rodi: item selesai" $tail.Substring(0, [Math]::Min(400, $tail.Length)) "rodi/queue.md"
    Say "+ log: runs/$(Split-Path $logFile -Leaf)"

    $done++
    if ($Once) { break }
    Start-Sleep -Seconds 5
}

Say "Rodi selesai: $done item, $(Get-Date -Format 'HH:mm')."
if ($done -gt 0 -and -not $DryRun) {
    Send-Tele "Rodi selesai: $done item antrean jalan. Cek runs/ + lifeos log --source rodi."
}
exit 0
