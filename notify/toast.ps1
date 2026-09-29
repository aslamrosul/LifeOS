# toast.ps1 - Notifikasi toast Windows 10/11 TANPA modul tambahan (WinRT murni).
# Cara pakai: .\toast.ps1 -Title "Judul" -Message "Isi pesan"
param(
    [string]$Title = "LifeOS",
    [string]$Message = "Halo dari LifeOS"
)

# Escape karakter XML agar judul/pesan aman masuk template toast.
$JudulAman = [System.Security.SecurityElement]::Escape($Title)
$PesanAman = [System.Security.SecurityElement]::Escape($Message)

$XmlToast = @"
<toast>
  <visual>
    <binding template="ToastText02">
      <text id="1">$JudulAman</text>
      <text id="2">$PesanAman</text>
    </binding>
  </visual>
</toast>
"@

# Muat tipe WinRT (out-of-the-box di Windows 10/11, tanpa install apa pun).
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null

$XmlDoc = New-Object Windows.Data.Xml.Dom.XmlDocument
$XmlDoc.LoadXml($XmlToast)

# AppId powershell.exe agar toast tampil tanpa perlu AppID terdaftar.
$AppId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
$Notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($AppId)
$Notifikasi = New-Object Windows.UI.Notifications.ToastNotification $XmlDoc
$Notifier.Show($Notifikasi)
