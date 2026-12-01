<#
.SYNOPSIS
    Pasang LifeOS: scheduled task, autostart saat login, dan PATH.

.DESCRIPTION
    Tiga bagian, semuanya opsional lewat parameter:

      -Tasks       Daftarkan scheduled task (sinkronisasi berkala + pengingat)
      -AutoStart   Jalankan LifeOS diam-diam saat login (VBS, tanpa jendela)
                   -> juga memasang peluncur ASISTEN DESKTOP (kucing) supaya
                      Ctrl+Alt+K tetap hidup setelah reboot. Pakai -NoAssistant
                      bila tak mau kucing muncul saat login.
      -Path        Tambah folder LifeOS ke user PATH agar `lifeos` bisa dipanggil
      -Uninstall   Copot semua yang dipasang di atas

    Tidak ada yang diunduh, tidak ada modul yang dipasang. LifeOS memakai
    Python stdlib saja.

    Berkas .ps1 ini ASCII-only + BOM karena Windows PowerShell 5.1 membaca
    berkas -File tanpa BOM sebagai cp1252, dan karakter UTF-8 merusak parsing.

.EXAMPLE
    .\install.ps1                     dry-run, tampilkan saja
    .\install.ps1 -Apply -Tasks -AutoStart -Path
    .\install.ps1 -Apply -Uninstall
#>
[CmdletBinding()]
param(
    [switch]$Apply,
    [switch]$Tasks,
    [switch]$AutoStart,
    [switch]$Path,
    [switch]$NoAssistant,   # -AutoStart TANPA asisten desktop (kucing)
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'
$Root      = Split-Path -Parent $PSScriptRoot
$LifeosPy  = Join-Path $Root 'lifeos.py'
$AssistantPy = Join-Path $Root 'desk\assistant.py'
$TaskName  = 'LifeOS'
$Startup   = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
$Vbs       = Join-Path $Root 'lifeos-daemon.vbs'
$VbsAsst   = Join-Path $Root 'lifeos-assistant.vbs'
$DryRun    = -not $Apply

if (-not $Uninstall -and -not ($Tasks -or $AutoStart -or $Path)) {
    # Default: everything, still as a dry run.
    $Tasks = $true; $AutoStart = $true; $Path = $true
}

function Say  { param([string]$Text)  Write-Host "  $Text" -ForegroundColor Cyan }
function Ok   { param([string]$Text)  Write-Host ("  + " + $Text) -ForegroundColor Green }
function Warn { param([string]$Text)  Write-Host ("  ! " + $Text) -ForegroundColor Yellow }
function Skip { param([string]$Text)  Write-Host ("  = " + $Text) -ForegroundColor DarkGray }

function PythonExe {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    return ''
}

Write-Host ''
Write-Host '  ============================================================' -ForegroundColor DarkCyan
Write-Host '   LIFEOS INSTALLER' -ForegroundColor Cyan
Write-Host '  ============================================================' -ForegroundColor DarkCyan
Write-Host ("   Root : {0}" -f $Root)
$pyExe = PythonExe
Write-Host ("   Python: {0}" -f $(if ($pyExe) { $pyExe } else { 'TIDAK DITEMUKAN' }))
$mode = if ($DryRun) { 'DRY RUN (tambah -Apply)' } else { 'LIVE' }
$col  = if ($DryRun) { 'Yellow' } else { 'Red' }
Write-Host ("   Mode : {0}" -f $mode) -ForegroundColor $col

if (-not $pyExe) {
    Warn 'Python tidak ada di PATH. Pasang Python 3.10+ lalu ulangi.'
    exit 1
}
if (-not (Test-Path -LiteralPath $LifeosPy)) {
    Warn "lifeos.py tidak ditemukan di $LifeosPy"
    exit 1
}

# ---------------------------------------------------------------------------
# Uninstall
# ---------------------------------------------------------------------------
if ($Uninstall) {
    Say 'Mencopot LifeOS'

    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($existing) {
        if ($DryRun) { Skip "scheduled task '$TaskName' akan dihapus" }
        else {
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
            Ok "scheduled task '$TaskName' dihapus"
        }
    } else { Skip "tidak ada scheduled task '$TaskName'" }

    foreach ($name in @('LifeOS.vbs', 'LifeOS-Assistant.vbs')) {
        $vbsLink = Join-Path $Startup $name
        if (Test-Path -LiteralPath $vbsLink) {
            if ($DryRun) { Skip "autostart $name akan dihapus" }
            else {
                Remove-Item -LiteralPath $vbsLink -Force
                Ok "autostart $name dihapus"
            }
        } else { Skip "tidak ada autostart $name" }
    }
    if (Test-Path -LiteralPath $VbsAsst) {
        if ($DryRun) { Skip "launcher $VbsAsst akan dihapus" }
        else { Remove-Item -LiteralPath $VbsAsst -Force; Ok 'launcher asisten dihapus' }
    }

    if ($DryRun) {
        Skip "Path user akan dibersihkan dari '$Root'"
    } else {
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if ($userPath) {
            $cleaned = ($userPath -split ';' | Where-Object { $_ -and $_.Trim() -ne $Root.Trim() }) -join ';'
            [Environment]::SetEnvironmentVariable('Path', $cleaned, 'User')
            Ok 'Path user dibersihkan'
        }
    }
    Write-Host ''
    exit 0
}

# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
if ($Tasks) {
    Say 'Scheduled task'

    $vbsBody = @"
' Generated by LifeOS installer. Starts the daemon with no console window.
' VBScript is used instead of a shortcut because wscript.exe is present on every
' Windows install and cannot be removed by a casual "disable startup" click.
Set shell = CreateObject("WScript.Shell")
cmd = """$pyExe"" ""$LifeosPy"" serve --no-scan"
shell.Run cmd, 0, False
"@

    if ($DryRun) {
        Skip "akan menulis $Vbs"
    } else {
        # WAJIB tanpa BOM: wscript/cscript meng-compile VBS sebagai ANSI, dan
        # BOM (EF BB BF) terbaca sebagai "Invalid character" 800A0408 di
        # Line 1 Char 1 — dialog Windows Script Host muncul tiap login.
        [System.IO.File]::WriteAllText($Vbs, $vbsBody,
            (New-Object System.Text.UTF8Encoding $false))
        Ok "daemon launcher ditulis: $Vbs"
    }

    # One task, triggered two ways: at logon and every 30 minutes. The daemon
    # itself is idempotent, so a duplicate start is a no-op.
    $atLogon  = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $periodic = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
                -RepetitionInterval (New-TimeSpan -Minutes 30)

    $action = New-ScheduledTaskAction -Execute $pyExe `
             -Argument ('"' + $LifeosPy + '" serve --no-scan') `
             -WorkingDirectory $Root

    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -StartWhenAvailable -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit ([TimeSpan]::Zero)

    if ($DryRun) {
        Skip "akan daftar scheduled task '$TaskName' (at logon + tiap 30 menit)"
    } else {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
        Register-ScheduledTask -TaskName $TaskName `
            -Action $action -Trigger @($atLogon, $periodic) `
            -Settings $settings -Description 'LifeOS daemon: dashboard, pengingat, Telegram' `
            -Force | Out-Null
        Ok "scheduled task '$TaskName' terdaftar"
    }
}

# ---------------------------------------------------------------------------
# Autostart
# ---------------------------------------------------------------------------
if ($AutoStart) {
    Say 'Autostart saat login'
    $link = Join-Path $Startup 'LifeOS.vbs'
    if ($DryRun) {
        Skip "akan menulis $link"
    } else {
        if (-not (Test-Path -LiteralPath $Vbs)) {
            Warn "launcher $Vbs belum ada, jalankan -Tasks dulu"
        } else {
            Copy-Item -LiteralPath $Vbs -Destination $link -Force
            Ok "autostart: $link"
        }
    }

    # -- asisten desktop (kucing) -------------------------------------------
    # Tanpa baris ini autostart HANYA menyalakan daemon: proses yang memegang
    # RegisterHotKey(Ctrl+Alt+K) tak pernah hidup lagi setelah reboot, jadi
    # hotkey terasa "mati" padahal LifeOS sudah jalan.
    if ($NoAssistant) {
        Skip 'asisten desktop tak dipasang (-NoAssistant)'
    } elseif (-not (Test-Path -LiteralPath $AssistantPy)) {
        Warn "$AssistantPy tidak ada - asisten tak dipasang"
    } else {
        $asstBody = @"
' Generated by LifeOS installer. Starts the desktop assistant with no console window.
Set shell = CreateObject("WScript.Shell")
cmd = """$pyExe"" ""$AssistantPy"""
shell.Run cmd, 0, False
"@
        $linkAsst = Join-Path $Startup 'LifeOS-Assistant.vbs'
        if ($DryRun) {
            Skip "akan menulis $VbsAsst + $linkAsst"
        } else {
            # WAJIB tanpa BOM (lihat catatan di atas): WSH membaca VBS sebagai ANSI.
            [System.IO.File]::WriteAllText($VbsAsst, $asstBody,
                (New-Object System.Text.UTF8Encoding $false))
            Ok "launcher asisten ditulis: $VbsAsst"
            # Prasyarat asisten: tkinter + Pillow. Kalau belum ada, kucing
            # gagal diam-diam tiap login - lebih baik kasih tahu sekarang.
            $dep = ''
            try { $dep = (& $pyExe -c 'import tkinter, PIL' 2>&1 | Out-String) } catch { $dep = "$_" }
            if ($LASTEXITCODE -ne 0) {
                Warn 'tkinter/Pillow belum ada - kucing tak bisa nyala saat login'
                Warn 'jalankan: python -m pip install -r requirements.txt'
            }
            Copy-Item -LiteralPath $VbsAsst -Destination $linkAsst -Force
            Ok "autostart asisten: $linkAsst"
        }
    }
}

# ---------------------------------------------------------------------------
# PATH
# ---------------------------------------------------------------------------
if ($Path) {
    Say 'PATH'
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $parts = @()
    if ($userPath) { $parts = $userPath -split ';' | Where-Object { $_ } }
    if ($parts -contains $Root) {
        Skip 'sudah ada di user PATH'
    } elseif ($DryRun) {
        Skip "akan menambah '$Root' ke user PATH"
    } else {
        $parts += $Root
        [Environment]::SetEnvironmentVariable('Path', ($parts -join ';'), 'User')
        Ok 'user PATH diperbarui (terminal baru diperlukan)'
    }
}

# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------
Say 'Health check'
if ($DryRun) {
    Skip 'akan menjalankan lifeos doctor'
} else {
    & $pyExe $LifeosPy doctor
}

Write-Host ''
if ($DryRun) {
    Write-Host '  Belum ada yang berubah. Jalankan ulang dengan -Apply.' -ForegroundColor Yellow
} else {
    Write-Host '  Selesai. LifeOS akan aktif setelah login berikutnya,' -ForegroundColor Green
    Write-Host '  atau jalankan sekarang:  lifeos serve --open' -ForegroundColor Green
}
Write-Host ''
exit 0
