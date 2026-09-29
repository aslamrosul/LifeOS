# register-tasks.ps1 - Daftarkan 2 scheduled task LifeOS via schtasks (idempoten).
#   (a) LifeOS-Logbook : tiap tgl 25 jam 09:00 -> remind-logbook.ps1
#   (b) LifeOS-Insight : tiap hari jam 21:00 -> toast nudge review inbox
# Task lama dengan nama sama dihapus dulu bila ada, jadi aman dijalankan ulang.
# Cara pakai: buka PowerShell sebagai Administrator, lalu .\register-tasks.ps1

$DirNotify = $PSScriptRoot
$PSExe = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"

# --- (a) Task LOGBOOK bulanan ---
$NamaLogbook = 'LifeOS-Logbook'
$PerintahLogbook = "$PSExe -NoProfile -ExecutionPolicy Bypass -File `"$DirNotify\remind-logbook.ps1`""
schtasks /Delete /TN $NamaLogbook /F 2>$null
schtasks /Create /TN $NamaLogbook /TR $PerintahLogbook /SC MONTHLY /D 25 /ST 09:00 /F

# --- (b) Task INSIGHT harian ---
$NamaInsight = 'LifeOS-Insight'
$PerintahInsight = "$PSExe -NoProfile -ExecutionPolicy Bypass -File `"$DirNotify\nudge-insight.ps1`""
schtasks /Delete /TN $NamaInsight /F 2>$null
schtasks /Create /TN $NamaInsight /TR $PerintahInsight /SC DAILY /ST 21:00 /F

Write-Output 'Selesai. Cek dengan: schtasks /Query /TN LifeOS-Logbook & schtasks /Query /TN LifeOS-Insight'
