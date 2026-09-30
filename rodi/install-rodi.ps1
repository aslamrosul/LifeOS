<#
.SYNOPSIS
    Kompatibilitas: teruskan ke jam.ps1 (pengatur jam kerja Rodi).

.DESCRIPTION
    Dulu file ini mendaftarkan scheduler sendiri; sekarang satu pintu lewat
    jam.ps1 + shifts.json supaya tidak ada dua logika pendaftaran.
    Parameter lama tetap bisa dipakai.

    Contoh:
        powershell -ExecutionPolicy Bypass -File rodi\install-rodi.ps1
        powershell -ExecutionPolicy Bypass -File rodi\install-rodi.ps1 -Apply
        powershell -ExecutionPolicy Bypass -File rodi\install-rodi.ps1 -Uninstall -Apply
#>
param(
    [switch]$Apply,
    [switch]$Uninstall,
    [string]$Time = "20:30",
    [string]$MorningTime = "03:00"
)

$ErrorActionPreference = "Stop"
$RodiDir = $PSScriptRoot
$JamScript = Join-Path $RodiDir "jam.ps1"
$ShiftsFile = Join-Path $RodiDir "shifts.json"

$args = @()
if ($Apply) { $args += "-Apply" }

if ($Uninstall) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $JamScript -Aksi copot @args
    exit $LASTEXITCODE
}

# Selaraskan jam kustom ke shifts.json bila parameter diisi eksplisit.
if ($PSBoundParameters.ContainsKey("Time") -or $PSBoundParameters.ContainsKey("MorningTime")) {
    $cfg = Get-Content $ShiftsFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($PSBoundParameters.ContainsKey("Time")) {
        ($cfg.shifts | Where-Object { $_.nama -eq "Malam" }).jam = $Time
    }
    if ($PSBoundParameters.ContainsKey("MorningTime")) {
        ($cfg.shifts | Where-Object { $_.nama -eq "Pagi" }).jam = $MorningTime
    }
    $cfg | ConvertTo-Json -Depth 4 | Set-Content $ShiftsFile -Encoding UTF8
    Write-Host "  ~ shifts.json diselaraskan."
}

& powershell -NoProfile -ExecutionPolicy Bypass -File $JamScript -Aksi pasang @args
exit $LASTEXITCODE
