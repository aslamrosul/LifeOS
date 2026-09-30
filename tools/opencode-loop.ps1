# opencode-loop.ps1 — Loop rodi: tulis prompt kontekstual -> opencode run -> hook akhir sesi -> ulang.
# Aman: tanpa --auto, tanpa edit otomatis. Setiap putaran baca tasks terbaru + jawaban sebelumnya.
# Cara pakai:
#   .\opencode-loop.ps1 -MaxIter 3 -WorkDir "D:\01_Development\LifeOS"
#   .\opencode-loop.ps1 -MaxIter 6 -DryRun
param(
  [int]$MaxIter = 3,
  [string]$WorkDir = "D:\01_Development\LifeOS",
  [string]$PromptFile = "",
  [string]$Model = "opencode/muse-spark-1.3-contributor-free",
  [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$LifeOS = Split-Path $PSScriptRoot -Parent
$LifePy = Join-Path $LifeOS "lifeos.py"
if ($PromptFile -eq "") { $PromptFile = Join-Path $PSScriptRoot "prompt-ronda.txt" }
$BasePrompt = Get-Content -Path $PromptFile -Raw -Encoding UTF8
$Ronda = Join-Path $PSScriptRoot "opencode-ronda.ps1"
$PrevAnswer = "(putaran pertama, belum ada jawaban sebelumnya)"
$StopAt = (Get-Date).Date.AddDays(1)  # batas 00:00

for ($i = 1; $i -le $MaxIter; $i++) {
  if ((Get-Date) -ge $StopAt) { Write-Output "Batas 00:00 tercapai, berhenti."; break }
  $Tasks = python $LifePy tasks 2>&1 | Out-String
  $Prompt = "$BasePrompt`n`nKONTEKS PUTARAN ${i}/${MaxIter}:`nTASKS:`n$Tasks`n`nJAWABAN PUTARAN SEBELUMNYA:`n$PrevAnswer`n`nTugasmu putaran ini: lanjutkan dari jawaban sebelumnya, JANGAN ulangi yang sudah selesai."
  if ($Prompt.Length -gt 6000) { $Prompt = $Prompt.Substring(0, 6000) }
  Write-Output "`n===== PUTARAN $i/$MaxIter ====="
  if ($DryRun) {
    Write-Output "[DryRun] prompt $($Prompt.Length) karakter, opencode tidak dijalankan."
    $PrevAnswer = "(dry-run, tidak ada jawaban)"
    continue
  }
  # Tulis prompt putaran ke file temp agar opencode-ronda bisa pakai -PromptFile.
  $Tmp = Join-Path ([System.IO.Path]::GetTempPath()) "opencode-ronda-$i.txt"
  $Prompt | Set-Content -Path $Tmp -Encoding UTF8
  & $Ronda -PromptFile $Tmp -WorkDir $WorkDir -Model $Model
  $code = $LASTEXITCODE
  Remove-Item $Tmp -ErrorAction SilentlyContinue
  # Ambil jawaban terakhir dari sesi opencode untuk konteks putaran berikut.
  try {
    $Sess = opencode session list --format json 2>&1 | Out-String
    $PrevAnswer = "exit=$code. Sesi terbaru: $($Sess.Substring(0, [Math]::Min(1500, $Sess.Length)))"
  } catch {
    $PrevAnswer = "exit=$code. (gagal baca session list)"
  }
  if ($code -ne 0) { Write-Output "opencode exit=$code, lanjut putaran berikut." }
  Start-Sleep -Seconds 5
}
Write-Output "`nLoop selesai."
