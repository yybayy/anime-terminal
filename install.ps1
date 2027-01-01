$ErrorActionPreference = "Stop"

$InstallDir = Join-Path $env:LOCALAPPDATA "anime-terminal"
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$ExePath = Join-Path $InstallDir "anime.exe"

Write-Host "Fetching latest release info from GitHub..."
$Release = Invoke-RestMethod -Uri "https://api.github.com/repos/yybayy/anime-terminal/releases/latest" -Headers @{ "Accept" = "application/vnd.github+json" }
$Asset = $Release.assets | Where-Object { $_.name -eq "anime.exe" } | Select-Object -First 1

if ($Asset) {
    Write-Host "Downloading $($Asset.browser_download_url)..."
    Invoke-WebRequest -Uri $Asset.browser_download_url -OutFile $ExePath
    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if ($UserPath -notlike "*$InstallDir*") {
        [Environment]::SetEnvironmentVariable("Path", "$UserPath;$InstallDir", "User")
        Write-Host "Added $InstallDir to your user PATH. Restart your terminal."
    }
    Write-Host "Installed! Run: anime"
} elseif (Get-Command pipx -ErrorAction SilentlyContinue) {
    pipx install --force "git+https://github.com/yybayy/anime-terminal.git"
    Write-Host "Installed via pipx! Run: anime"
} else {
    Write-Error "No anime.exe release asset found and pipx is not installed."
}
