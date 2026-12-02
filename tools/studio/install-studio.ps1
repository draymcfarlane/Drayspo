# Installs the latest Drayspo Studio from GitHub Releases into %LOCALAPPDATA%\Programs\Drayspo Studio
# and points the Desktop and Start menu shortcuts at DrayspoStudio.exe. Run it again any time to reinstall.
# After the first install, Studio updates itself (UPDATE NOW), so you won't normally need this.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$repo = "draymcfarlane/Drayspo"
if (-not $env:LOCALAPPDATA) { Write-Host "LOCALAPPDATA isn't set, so there's nowhere safe to install."; exit 1 }
$dest = Join-Path $env:LOCALAPPDATA "Programs\Drayspo Studio"
$report = Join-Path $env:TEMP "install-report.txt"
Set-Content -Path $report -Value ""
function Say($m) { Write-Host $m; Add-Content -Path $report -Value $m }

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $headers = @{ "User-Agent" = "DrayspoStudio-installer"; "Accept" = "application/vnd.github+json" }
    $releases = Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases?per_page=30" -Headers $headers
    $pick = $null
    foreach ($r in $releases) {
        if ($r.draft -or $r.prerelease -or -not $r.tag_name.StartsWith("studio-v")) { continue }
        $v = $r.tag_name.Substring(8)
        $zip = $r.assets | Where-Object { $_.name -eq "DrayspoStudio-$v-win64.zip" }
        $sha = $r.assets | Where-Object { $_.name -eq "DrayspoStudio-$v-win64.zip.sha256" }
        if ($zip -and $sha -and (-not $pick -or [version]$v -gt [version]$pick.v)) {
            $pick = @{ v = $v; zip = $zip.browser_download_url; sha = $sha.browser_download_url }
        }
    }
    if (-not $pick) { throw "No Studio release with a Windows build is on GitHub yet." }
    if (Get-Process -Name "DrayspoStudio" -ErrorAction SilentlyContinue) { throw "Close Drayspo Studio first, then run this again." }

    Say "Downloading Drayspo Studio v$($pick.v)..."
    $tmp = Join-Path $env:TEMP "DrayspoStudio-install"
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path $tmp | Out-Null
    $zipPath = Join-Path $tmp "studio.zip"
    $shaPath = Join-Path $tmp "studio.zip.sha256"
    Invoke-WebRequest -Uri $pick.zip -OutFile $zipPath -UseBasicParsing
    Invoke-WebRequest -Uri $pick.sha -OutFile $shaPath -UseBasicParsing
    $expected = ((Get-Content $shaPath -Raw).Trim() -split "\s+")[0].ToLower()
    $actual = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.ToLower()
    if ($expected -ne $actual) { throw "The download didn't match its checksum, so nothing was installed. Try again." }

    Expand-Archive -Path $zipPath -DestinationPath (Join-Path $tmp "x") -Force
    $exeFound = Get-ChildItem (Join-Path $tmp "x") -Recurse -Filter "DrayspoStudio.exe" | Select-Object -First 1
    if (-not $exeFound) { throw "The download doesn't contain DrayspoStudio.exe." }

    New-Item -ItemType Directory -Path $dest -Force | Out-Null
    Get-ChildItem $dest -Force | Where-Object { $_.Name -ne "_previous" } | Remove-Item -Recurse -Force
    Copy-Item -Path (Join-Path $exeFound.DirectoryName "*") -Destination $dest -Recurse -Force
    @{ version = $pick.v; installedAt = (Get-Date).ToString("s") } | ConvertTo-Json | Set-Content (Join-Path $dest "install.json")
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue

    $exe = Join-Path $dest "DrayspoStudio.exe"
    $shell = New-Object -ComObject WScript.Shell
    foreach ($dir in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
        $lnk = $shell.CreateShortcut((Join-Path $dir "Drayspo Studio.lnk"))
        $lnk.TargetPath = $exe
        $lnk.WorkingDirectory = $dest
        $lnk.IconLocation = "$exe,0"
        $lnk.Description = "Edit and publish drayspo.com"
        $lnk.Save()
    }
    Say "Installed Drayspo Studio v$($pick.v) in $dest"
    Say "Shortcuts: Desktop and Start menu > Drayspo Studio"
} catch {
    Say "Install failed: $($_.Exception.Message)"
    exit 1
}
