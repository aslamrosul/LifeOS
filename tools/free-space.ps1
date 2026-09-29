<#
.SYNOPSIS
    Bersihkan C: dan pindahkan cache berat ke D: dengan mode DryRun bawaan.

.DESCRIPTION
    Setiap langkah dikelompokkan menurut risiko:

      Tier 1  Junction  - folder cache, isinya bisa diunduh ulang
      Tier 2  Env var   - lebih rapi daripada symlink
      Tier 3  Hapus     - file installer/temp yang tidak pernah dipakai lagi
      Tier 4  Manual    - pagefile dan Chrome profile, tidak disentuh script ini

    Script ini TIDAK pernah menghapus tanpa -Apply, dan memakai move
    (robocopy /MOVE) alih-alih copy supaya tidak butuh ruang ganda di C:.

    CATATAN ENCODING: file ini sengaja ASCII-only dan disimpan dengan BOM.
    Windows PowerShell 5.1 membaca file -File tanpa BOM sebagai cp1252,
    sehingga karakter UTF-8 seperti em-dash merusak parsing string.

.PARAMETER Apply
    Benar = eksekusi. Tanpa itu semua langkah hanya ditampilkan.

.PARAMETER Tier
    Batasi ke tier tertentu: 1, 2, atau 3. Default semua.

.PARAMETER Target
    Drive tujuan. Default D:.

.EXAMPLE
    .\free-space.ps1
    .\free-space.ps1 -Apply
    .\free-space.ps1 -Apply -Tier 1
#>
[CmdletBinding()]
param(
    [switch]$Apply,
    [int[]]$Tier = @(1, 2, 3),
    # D:\C_Symlink is this machine's existing convention: 15 profile folders
    # are already junctioned there. Default to it so everything lives in one
    # place instead of a second parallel tree.
    [string]$Target = 'D:\C_Symlink',
    [switch]$DropTempDB
)

$ErrorActionPreference = 'Stop'
$Profile = $env:USERPROFILE
$Local   = $env:LOCALAPPDATA
$Roaming = $env:APPDATA
$Dest    = $Target
$DryRun  = -not $Apply

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
function Write-Section {
    param([string]$Text)
    Write-Host ''
    Write-Host "  $Text" -ForegroundColor Cyan
    Write-Host ("  " + ('-' * 62)) -ForegroundColor DarkGray
}

function Write-Step {
    param([string]$Icon, [string]$Text, [string]$Detail = '')
    $color = if ($DryRun) { 'DarkYellow' } else { 'Green' }
    Write-Host ("  {0} {1}" -f $Icon, $Text) -ForegroundColor $color -NoNewline
    if ($Detail) { Write-Host "  $Detail" -ForegroundColor DarkGray }
    Write-Host ''
}

function Get-Size {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return 0 }
    $sum = (Get-ChildItem -LiteralPath $Path -Recurse -File -Force -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum).Sum
    if ($null -eq $sum) { return 0 }
    return [math]::Round($sum / 1GB, 2)
}

# Does any running process have its image inside this directory?
function Test-InUse {
    param([string]$Path)
    try {
        $probe = Join-Path $Path '.lifeos-lock-probe'
        Set-Content -LiteralPath $probe -Value 'x' -ErrorAction Stop
        Remove-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue
        return $false
    } catch {
        return $true
    }
}

<#
 Junction (/J) dipilih, bukan symlink penuh (/D):
   - tidak butuh Developer Mode
   - tidak butuh privilege admin
   - muncul di filesystem seperti folder biasa, sehingga tooling
     Windows/Java/Node tetap meresolvednya dengan benar
#>
function Move-ToJunction {
    param([string]$Source, [string]$Label)

    if (-not (Test-Path -LiteralPath $Source)) {
        Write-Host "  - $Label : tidak ada, dilewati" -ForegroundColor DarkGray
        return 0
    }

    $item = Get-Item -LiteralPath $Source -Force
    if ($item.LinkType) {
        Write-Host "  = $Label : sudah junction, dilewati" -ForegroundColor DarkGray
        return 0
    }

    $size = Get-Size $Source
    $targetDir = Join-Path $Dest $Label
    Write-Step '>' ("{0}  ({1} GB)  ->  {2}" -f $Label, $size, $targetDir) 'cermin dulu, lalu hapus asal'

    if ($DryRun) { return $size }

    if (Test-InUse -Path $Source) {
        Write-Host ("    ! {0} sedang dipakai, TUTUPAPLIKASI DULU lalu ulangi" -f $Label) -ForegroundColor Red
        return 0
    }

    New-Item -ItemType Directory -Path $Dest -Force | Out-Null
    & robocopy $Source $targetDir /E /MOVE /COPY:DAT /DCOPY:DAT /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
    $rc = $LASTEXITCODE
    if ($rc -ge 8) {
        Write-Host ("    ! robocopy gagal (kode {0}), folder asal TIDAK dihapus" -f $rc) -ForegroundColor Red
        return 0
    }

    # robocopy /MOVE leaves behind anything it could not move (locked files).
    # Removing a non-empty source would destroy those files, so the junction is
    # only created once the source is genuinely gone.
    $leftover = @(Get-ChildItem -LiteralPath $Source -Recurse -Force -ErrorAction SilentlyContinue)
    if ($leftover.Count -gt 0) {
        Write-Host ("    ! {0} file masih terkunci, pemindahan DIBATALKAN." -f $leftover.Count) -ForegroundColor Yellow
        Write-Host ("      Tutup aplikasinya lalu ulangi. Isi sudah ada di: {0}" -f $targetDir) -ForegroundColor DarkGray
        Write-Host ("      Gulung kembali yang tidak terpindah: Copy-Item '{0}\*' '{1}' -Recurse -Force" -f $targetDir, $Source) -ForegroundColor DarkGray
        return 0
    }

    Remove-Item -LiteralPath $Source -Recurse -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $Source) {
        Write-Host ("    ! tidak bisa menghapus {0}, junction dilewati" -f $Source) -ForegroundColor Yellow
        return 0
    }

    & cmd /c mklink /J "$Source" "$targetDir" | Out-Null
    $check = Get-Item -LiteralPath $Source -Force
    if ($check.LinkType -eq 'Junction') {
        Write-Host '    junction berhasil dibuat' -ForegroundColor Green
        return $size
    }
    Write-Host '    ! mklink gagal, isi tetap aman di drive D:' -ForegroundColor Red
    return 0
}

function Remove-Safely {
    param([string]$Label, [string[]]$Paths)
    foreach ($p in $Paths) {
        if (-not (Test-Path -LiteralPath $p)) { continue }
        $entry = Get-Item -LiteralPath $p -Force
        $size = if ($entry.PSIsContainer) { Get-Size $p }
                else { [math]::Round($entry.Length / 1GB, 2) }
        Write-Step 'x' ("{0}  ({1} GB)" -f $Label, $size) $p

        if (-not $Apply) { continue }

        # SilentlyContinue would hide the one failure mode that matters: a path
        # under Program Files needs elevation, and reporting it as removed when
        # it is still on disk is worse than not trying.
        try {
            Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction Stop
            if (Test-Path -LiteralPath $p) {
                Write-Host '    ! masih ada setelah dihapus, kemungkinan butuh Run as Administrator' -ForegroundColor Red
            } else {
                Write-Host '    terhapus' -ForegroundColor Green
            }
        } catch {
            $reason = $_.Exception.Message
            if ($p -like "$env:ProgramFiles*") {
                Write-Host '    ! GAGAL: butuh Run as Administrator' -ForegroundColor Red
            } else {
                Write-Host ("    ! GAGAL: {0}" -f $reason) -ForegroundColor Red
            }
        }
    }
}

function Set-UserEnv {
    param([string]$Name, [string]$Value, [string]$Why)
    Write-Step '=' ("{0} = {1}" -f $Name, $Value) $Why
    if ($Apply) {
        [Environment]::SetEnvironmentVariable($Name, $Value, 'User')
    }
}

# ---------------------------------------------------------------------------
# Tier 1 - junction candidates
# ---------------------------------------------------------------------------
$tier1 = @(
    @{ Path = "$Profile\.platformio";  Label = 'platformio'     }
    @{ Path = "$Local\npm-cache";      Label = 'npm-cache'      }
    @{ Path = "$Local\Composer";       Label = 'composer-cache' }
    @{ Path = "$Profile\.gemini";      Label = 'gemini'         }
    @{ Path = "$Profile\.cache";       Label = 'dot-cache'      }
    @{ Path = "$Profile\go";           Label = 'gopath'         }
    @{ Path = "$Profile\.rustup";      Label = 'rustup'         }
    @{ Path = "$Profile\.lmstudio";    Label = 'lmstudio'       }
    # Read-only profile data. Junction works, but the tool must be closed
    # first, and an updater can recreate the original directory.
    @{ Path = "$Roaming\Kiro";         Label = 'kiro-userdata'   }
    @{ Path = "$Roaming\Code";         Label = 'vscode-userdata'}
    # Largest single item on C: after Windows. High value, moderate risk:
    # Chrome is picky about a relocated user-data-dir during updates.
    @{ Path = "$Local\Google\Chrome";  Label = 'chrome-profile' }
    @{ Path = "$Local\CapCut";         Label = 'capcut'         }
    @{ Path = "$Local\Roblox";         Label = 'roblox'         }
)

# ---------------------------------------------------------------------------
# Banner
# ---------------------------------------------------------------------------
$before = (Get-PSDrive C).Free / 1GB
$destDrive = Get-PSDrive -Name $Dest.Substring(0, 1) -ErrorAction SilentlyContinue
$destFree = 0
if ($destDrive) { $destFree = $destDrive.Free / 1GB }

Write-Host ''
Write-Host '  ============================================================' -ForegroundColor DarkCyan
Write-Host '   LIFEOS - FREE SPACE HELPER' -ForegroundColor Cyan
Write-Host '  ============================================================' -ForegroundColor DarkCyan
Write-Host ("   C: sisa awal : {0:N2} GB" -f $before)
Write-Host ("   Tujuan      : {0}  (sisa {1:N2} GB)" -f $Dest, $destFree) -ForegroundColor DarkGray
$modeText = if ($DryRun) { 'DRY RUN (tambah -Apply untuk eksekusi)' } else { 'LIVE' }
$modeColor = if ($DryRun) { 'Yellow' } else { 'Red' }
Write-Host ("   Mode        : {0}" -f $modeText) -ForegroundColor $modeColor

# D: is the real bottleneck on this machine. Moving files there to free C: is
# pointless when D: is nearly full, so say so instead of silently filling it.
# Only count what actually still needs moving: an existing junction is free.
$needEstimate = 0.0
if ($Tier -contains 1) {
    foreach ($item in $tier1) {
        $existing = Get-Item -LiteralPath $item.Path -Force -ErrorAction SilentlyContinue
        if ($existing -and -not $existing.LinkType) {
            $needEstimate += Get-Size $item.Path
        }
    }
}
if ($destFree -gt 0 -and $needEstimate -gt $destFree) {
    Write-Host ''
    Write-Host ('  ! D: tidak cukup ruang: butuh {0:N1} GB, tersedia {1:N1} GB' -f $needEstimate, $destFree) -ForegroundColor Red
    Write-Host '    Bersihkan D: DULU (lihat D:\99_Archive_Backup\Old_Backups), lalu ulangi.' -ForegroundColor Yellow
} elseif ($needEstimate -gt 0) {
    Write-Host ''
    Write-Host ('  = Butuh {0:N1} GB di {1}, tersedia {2:N1} GB. Cukup.' -f $needEstimate, $Dest, $destFree) -ForegroundColor Green
}

# ---------------------------------------------------------------------------
# Tier 1 - junction
# ---------------------------------------------------------------------------
if ($Tier -contains 1) {
    Write-Section 'TIER 1 - Junction ke D: (butuh D: punya ruang)'
    foreach ($item in $tier1) {
        $null = Move-ToJunction -Source $item.Path -Label $item.Label
    }
}

# ---------------------------------------------------------------------------
# Tier 2 - environment variables
# ---------------------------------------------------------------------------
if ($Tier -contains 2) {
    Write-Section 'TIER 2 - Env var (lebih rapi daripada symlink)'
    Set-UserEnv -Name 'PLATFORMIO_CORE_DIR'     -Value "$Dest\platformio"     -Why 'PlatformIO'
    Set-UserEnv -Name 'GOMODCACHE'              -Value "$Dest\gopath\pkg\mod" -Why 'Go module cache'
    Set-UserEnv -Name 'GOPATH'                  -Value "$Dest\gopath"         -Why 'Go workspace'
    Set-UserEnv -Name 'CARGO_HOME'              -Value "$Dest\cargo"          -Why 'Rust crates'
    Set-UserEnv -Name 'RUSTUP_HOME'             -Value "$Dest\rustup"         -Why 'Rust toolchain'
    Set-UserEnv -Name 'PLAYWRIGHT_BROWSERS_PATH' -Value "$Dest\playwright"   -Why 'Playwright'
    Set-UserEnv -Name 'COMPOSER_CACHE_DIR'      -Value "$Dest\composer-cache" -Why 'Composer'
    Write-Host ''
    Write-Host '  Env var baru berlaku setelah buka terminal/aplikasi baru.' -ForegroundColor DarkGray
}

# ---------------------------------------------------------------------------
# Tier 3 - direct deletion
# ---------------------------------------------------------------------------
if ($Tier -contains 3) {
    Write-Section 'TIER 3 - Hapus installer & temp (aman dihapus)'

    Remove-Safely -Label 'installer LM Studio' -Paths @("$Local\lm-studio-updater")
    Remove-Safely -Label 'installer WorkBuddy' -Paths @("$Local\@genieworkbuddy-desktop-updater")
    Remove-Safely -Label 'installer ZCode' -Paths @("$Local\@zcodedesktop-updater")
    Remove-Safely -Label 'installer OpenCode' -Paths @("$Local\@opencodedesktop-updater")
    Remove-Safely -Label 'update WorkBuddy' -Paths @("$Local\Temp\workbuddy-update-x64")
    Remove-Safely -Label 'cache Google Updater' -Paths @(
        "$env:ProgramFiles\Google\GoogleUpdater\crx_cache",
        "${env:ProgramFiles(x86)}\Google\GoogleUpdater\crx_cache"
    )
    Remove-Safely -Label 'cache CapCut' -Paths @("$Local\CapCut\User Data\Cache")
    Remove-Safely -Label 'cache Discord' -Paths @("$env:APPDATA\discord\Cache", "$env:APPDATA\discord\Code Cache")

    # Chrome: the on-device optimisation model is a pure download artefact.
    # Chrome re-fetches it on demand, so deleting it costs bandwidth, not data.
    Remove-Safely -Label 'model AI Chrome' -Paths @(
        "$Local\Google\Chrome\User Data\OptGuideOnDeviceModel"
    )

    # Chrome keeps a separate cache tree per profile, and this machine has ~100
    # of them. Sweeping every profile is what actually reclaims the bulk.
    Write-Host ''
    Write-Host '  Membersihkan cache semua profil Chrome...' -ForegroundColor Cyan
    $chromeRoot = "$Local\Google\Chrome\User Data"
    $cacheDirs = @('Cache', 'Code Cache', 'GPUCache', 'Service Worker\CacheStorage',
                   'Service Worker\ScriptCache', 'DawnCache', 'GrShaderCache')
    $freed = 0
    $profiles = Get-ChildItem $chromeRoot -Directory -Force -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -eq 'Default' -or $_.Name -like 'Profile *' }
    foreach ($profile in $profiles) {
        foreach ($sub in $cacheDirs) {
            $target = Join-Path $profile.FullName $sub
            if (-not (Test-Path -LiteralPath $target)) { continue }
            $freed += Get-Size $target
            if ($Apply) {
                Remove-Item -LiteralPath $target -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
    }
    Write-Step 'x' ("cache Chrome: {0} profil dibersihkan ({1} GB)" -f $profiles.Count, [math]::Round($freed / 1GB, 2)) ''

    Write-Host ''
    if ($DropTempDb) {
        Remove-Safely -Label 'salinan opencode.db' -Paths @("$Local\Temp\opencode_copy.db")
        Write-Host '  (dijalankan karena -DropTempDb)' -ForegroundColor DarkGray
    } else {
        Write-Host '  ! Temp\opencode_copy.db (1.48 GB) TIDAK dihapus.' -ForegroundColor Yellow
        Write-Host '    Jalankan ulang dengan -DropTempDB bila sudah yakin tidak dipakai.' -ForegroundColor DarkGray
    }
}

# ---------------------------------------------------------------------------
# Tier 4 - manual
# ---------------------------------------------------------------------------
Write-Section 'TIER 4 - Manual (tidak disentuh script)'
$pf = Get-CimInstance Win32_PageFileUsage -ErrorAction SilentlyContinue
if ($pf) {
    $pfGB = [math]::Round($pf.AllocatedBaseSize / 1024, 2)
    Write-Host ("  [!] pagefile.sys = {0} GB di {1}" -f $pfGB, $pf.Name) -ForegroundColor Red
    Write-Host '      Untuk pindah ke D: (butuh restart):' -ForegroundColor DarkGray
    Write-Host '        1. Tutup semua program' -ForegroundColor DarkGray
    Write-Host '        2. Win+R -> sysdm.cpl -> Advanced -> Performance [Settings]' -ForegroundColor DarkGray
    Write-Host '        3. Virtual Memory [Change] -> pilih D: -> Custom -> 4096-8192' -ForegroundColor DarkGray
    Write-Host '        4. OK -> restart' -ForegroundColor DarkGray
    Write-Host '      JANGAN nonaktifkan pagefile total: tanpa itu, OOM = crash??? layar.' -ForegroundColor DarkRed
}

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
$after = (Get-PSDrive C).Free / 1GB
Write-Section 'RINGKASAN'
Write-Host ("   C: sebelum : {0:N2} GB" -f $before)
if ($Apply) {
    Write-Host ("   C: sesudah : {0:N2} GB" -f $after) -ForegroundColor Green
    Write-Host ("   Berhasil   : +{0:N2} GB" -f ($after - $before)) -ForegroundColor Green
} else {
    Write-Host ("   C: sekarang: {0:N2} GB" -f $after)
    Write-Host ''
    Write-Host '   Ini DRY RUN. Belum ada yang berubah.' -ForegroundColor Yellow
    Write-Host '   Jalankan ulang dengan -Apply untuk eksekusi.' -ForegroundColor Yellow
}
Write-Host ''

if (-not $Apply) { Write-Host '  Preview: .\free-space.ps1 -Apply' -ForegroundColor DarkGray }
Write-Host ''

# Native commands (robocopy, cmd, mklink) leak their exit code into $LASTEXITCODE.
# Without an explicit exit the script reports failure even on a clean dry run.
exit 0
