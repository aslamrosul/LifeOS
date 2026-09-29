# remind-logbook.ps1 - Dijalankan Task Scheduler tiap tgl 25: toast + checklist di daily note.
# Idempoten: baris checklist hanya ditambahkan bila belum ada di file hari ini.

$VaultDaily = 'D:\ObsidianVault\10_Daily'
$ToastScript = Join-Path $PSScriptRoot 'toast.ps1'

$NamaBulan = @('Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember')
$Kini = Get-Date
$BulanTahun = "$($NamaBulan[$Kini.Month - 1]) $($Kini.Year)"

$Judul = 'LifeOS - Logbook bulanan'
$Pesan = "Logbook bulan $BulanTahun siap? Print + minta TTD pembimbing"

# 1. Kirim toast pengingat.
& $ToastScript -Title $Judul -Message $Pesan

# 2. Append 1 baris checklist ke daily note hari ini.
$Tanggal = $Kini.ToString('yyyy-MM-dd')
$FileHarian = Join-Path $VaultDaily "$Tanggal.md"
$BarisTugas = "- [ ] Logbook bulan $BulanTahun siap? Print + minta TTD pembimbing"

if (-not (Test-Path $FileHarian)) {
    "# $Tanggal`r`n" | Set-Content -Path $FileHarian -Encoding UTF8
}

$Isi = Get-Content -Path $FileHarian -Raw -Encoding UTF8
if ($Isi -notmatch [regex]::Escape($BarisTugas)) {
    Add-Content -Path $FileHarian -Value $BarisTugas -Encoding UTF8
    Write-Output "Checklist logbook ditambahkan ke $FileHarian"
} else {
    Write-Output "Checklist logbook sudah ada di $FileHarian (dilewati)"
}
