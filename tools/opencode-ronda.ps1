# opencode-ronda.ps1 — Pengendali headless opencode + hook akhir sesi LifeOS.
# BUKAN klik/ketik GUI (rapuh kena fokus jendela/resolusi/UAC).
# Cara kerja: opencode run "prompt" -> lifeos log -> Telegram.
#
# Cara pakai:
#   .\opencode-ronda.ps1 -Prompt "cek task overdue dan ringkas" -WorkDir "D:\01_Development\LifeOS"
#   .\opencode-ronda.ps1 -PromptFile ".\prompt-ronda.txt" -WorkDir "D:\KULIAH\Semester 7\01_Sarastya_Magang\erp-wrh-bas" -DryRun
#
# Scheduler (admin, sekali saja):
#   schtasks /Create /TN LifeOS-Opencode-Ronda /TR "powershell -NoProfile -ExecutionPolicy Bypass -File `"D:\01_Development\LifeOS\tools\opencode-ronda.ps1`" -PromptFile `"D:\01_Development\LifeOS\tools\prompt-ronda.txt`"" /SC DAILY /ST 21:00 /F
param(
  [string]$Prompt = "",
  [string]$PromptFile = "",
  [string]$WorkDir = "D:\01_Development\LifeOS",
  [string]$Model = "opencode/muse-spark-1.3-contributor-free",
  [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$LifeOS = Split-Path $PSScriptRoot -Parent
$LifePy = Join-Path $LifeOS "lifeos.py"

if ($PromptFile -ne "" -and (Test-Path $PromptFile)) {
  $Prompt = Get-Content -Path $PromptFile -Raw -Encoding UTF8
}
$Prompt = ($Prompt | Out-String).Trim()
if ([string]::IsNullOrWhiteSpace($Prompt)) {
  Write-Error "Prompt kosong. Isi -Prompt atau -PromptFile."
  exit 2
}
if ($Prompt.Length -gt 4000) { $Prompt = $Prompt.Substring(0, 4000) }
if (-not (Test-Path $WorkDir)) {
  Write-Error "WorkDir tidak ada: $WorkDir"
  exit 2
}

# 1. Snapshot task sebelum jalan (read-only, untuk ringkasan akhir).
$Sebelum = python $LifePy tasks 2>&1 | Out-String

# 2. Jalankan opencode headless. SENGAJA tanpa --auto (berbahaya untuk rodi).
$OpArgs = @("run", $Prompt, "--dir", $WorkDir)
if ($Model -ne "") { $OpArgs += @("--model", $Model) }
Write-Output "== opencode $($OpArgs -join ' ') =="
if ($DryRun) {
  Write-Output "[DryRun] opencode tidak dijalankan. Prompt $($Prompt.Length) karakter."
  exit 0
}
& opencode @OpArgs
$ExitCode = $LASTEXITCODE

# 3. Hook akhir sesi: log ke LifeOS (tanpa secrets).
$Ringkasan = "exit=$ExitCode. Task sebelum: $($Sebelum -replace '\s+',' ')"
if ($Ringkasan.Length -gt 800) { $Ringkasan = $Ringkasan.Substring(0, 800) }
python $LifePy log --title "Ronda opencode otomatis" --summary $Ringkasan --prompt $Prompt --source opencode 2>&1 | Out-String | Write-Output

# 4. Kirim chat ke Telegram via LifeOS (sudah terkonfigurasi). Fallback ke toast lokal.
$Pesan = "Ronda opencode selesai (exit=$ExitCode). Prompt: $($Prompt.Substring(0, [Math]::Min(300, $Prompt.Length)))"
try {
  python $LifePy telegram send $Pesan 2>&1 | Out-String | Write-Output
} catch {
  & (Join-Path $LifeOS "notify\toast.ps1") -Title "LifeOS - Ronda opencode" -Message "Selesai exit=$ExitCode" 2>&1 | Out-String | Write-Output
}

exit $ExitCode
