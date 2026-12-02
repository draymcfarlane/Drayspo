# Adds "Drayspo Studio" shortcuts (with its icon) to your Desktop and Start menu.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$shell = New-Object -ComObject WScript.Shell
$places = @([Environment]::GetFolderPath("Desktop"), (Join-Path ([Environment]::GetFolderPath("Programs")) ""))
foreach ($dir in $places) {
  $lnk = $shell.CreateShortcut((Join-Path $dir "Drayspo Studio.lnk"))
  $lnk.TargetPath = Join-Path $here "start-studio.bat"
  $lnk.WorkingDirectory = $here
  $lnk.IconLocation = (Join-Path $here "studio.ico") + ",0"
  $lnk.WindowStyle = 7   # the brief setup window starts minimised
  $lnk.Description = "Edit and publish drayspo.com"
  $lnk.Save()
  Write-Host "Added shortcut: $dir\Drayspo Studio.lnk"
}
