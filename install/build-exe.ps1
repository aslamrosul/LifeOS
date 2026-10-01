<#
.SYNOPSIS
    Build lifeos.exe (Windows) dengan PyInstaller untuk GitHub Release.

.DESCRIPTION
    Menghasilkan dist\lifeos.exe — satu berkas yang sudah dikemas, untuk
    pengguna Windows yang TANPA Python terpasang:

        lifeos.exe --version | doctor | status | note | task | serve ...

    Yang ikut terkemas: seluruh inti (core/, modules/, agents/, notify/,
    capture/) + aset dashboard (web/) + **tkinter untuk wizard setup**
    (`lifeos setup` grafis saat pertama klik 2x). Pillow dan pystray sengaja
    DIKECUALIKAN — hanya asisten desktop yang membutuhkannya, dan asisten
    tetap dijalankan dari source lewat install.ps1 (lebih ringan begini).

    Prasyarat : Python 3.10+ dan pyinstaller (pip install pyinstaller).
    Keluaran  : dist\lifeos.exe + dist\SHA256SUMS.txt

    Contoh:
        powershell -ExecutionPolicy Bypass -File install\build-exe.ps1
#>
param(
    [switch]$SkipTest          # lewati smoke test (dipakai CI yang tak punya Tk)
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host ""
Write-Host "   LIFEOS EXE BUILDER" -ForegroundColor Cyan
Write-Host "  ============================================================"
Write-Host "   Root   : $Root"

python -m PyInstaller --version
if ($LASTEXITCODE -ne 0) {
    Write-Host "   ! pyinstaller belum terpasang -> pip install pyinstaller"
    python -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

# --onefile : satu berkas, mudah diunduh dari halaman Release.
# --clean   : bersihkan cache analisis supaya hasilnya deterministik.
# --windowed TIDAK dipakai: lifeos.exe adalah CLI (butuh stdout).
# tkinter SENGAJA diikutkan: wizard `lifeos setup` grafis untuk klik 2x
# pertama. Pillow/pystray/pynput tetap dikecualikan (hanya asisten desktop).
python -m PyInstaller --noconfirm --clean --onefile `
    --name lifeos `
    --add-data "web;web" `
    --add-data "dashboard;dashboard" `
    --exclude-module PIL `
    --exclude-module pystray `
    --exclude-module pynput `
    lifeos.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$exe = Join-Path $Root "dist\lifeos.exe"
if (-not (Test-Path $exe)) {
    Write-Host "   ! $exe tidak ditemukan setelah build" -ForegroundColor Red
    exit 1
}
$mb = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host "   + $exe  ($mb MB)"

# ---- smoke test: EXE benar-benar jalan tanpa instalasi Python -------------
if (-not $SkipTest) {
    Write-Host ""
    Write-Host "   Smoke test EXE"
    & $exe --version
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $exe doctor
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# ---- checksum untuk halaman Release ---------------------------------------
$hash = (Get-FileHash -Algorithm SHA256 $exe).Hash.ToLower()
$sums = Join-Path $Root "dist\SHA256SUMS.txt"
Set-Content -Path $sums -Value "$hash *lifeos.exe" -Encoding ascii
Write-Host ""
Write-Host "   + $sums"
Write-Host "   + sha256 $hash"
Write-Host ""
exit 0
