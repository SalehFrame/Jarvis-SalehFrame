# Jarvis online installer:
#   powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/SalehFrame/Jarvis-SalehFrame/main/get.ps1 | iex"
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'
$repo = 'SalehFrame/Jarvis-SalehFrame'
$dir = $env:JARVIS_DIR
if (-not $dir) {
    $dir = Join-Path $env:LOCALAPPDATA 'Jarvis'
    if ($dir -match '[^\x00-\x7F]') { $dir = 'C:\Jarvis' }
}
Write-Host "Installing Jarvis into $dir"
New-Item -ItemType Directory -Force $dir | Out-Null
$headers = @{ 'User-Agent' = 'Jarvis-Installer' }
$url = $null; $sha = $null
try {
    $rel = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers $headers
    $asset = $rel.assets | Where-Object { $_.name -eq 'jarvis-windows.zip' } | Select-Object -First 1
    $url = $asset.browser_download_url
    if ($asset.digest -like 'sha256:*') { $sha = $asset.digest.Substring(7) }
    else {
        $f = $rel.assets | Where-Object { $_.name -eq 'jarvis-windows.zip.sha256' } | Select-Object -First 1
        if ($f) { $sha = ((Invoke-RestMethod $f.browser_download_url -Headers $headers) -split '\s+')[0] }
    }
} catch { Write-Host 'No release found; using the main branch instead.' }
if (-not $url) { $url = "https://github.com/$repo/archive/refs/heads/main.zip"; $sha = $null }

$zip = Join-Path $env:TEMP 'jarvis-windows.zip'
Remove-Item $zip -ErrorAction SilentlyContinue
Write-Host "Downloading $url"
if (Get-Command curl.exe -ErrorAction SilentlyContinue) { & curl.exe -L -f --retry 5 --retry-delay 3 -o $zip $url; if ($LASTEXITCODE -ne 0) { throw 'download failed (check the address and that the release or branch exists)' } }
else { Invoke-WebRequest $url -OutFile $zip -UseBasicParsing }
if ($sha) {
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha.ToUpper()) { throw 'Checksum mismatch. Nothing was installed.' }
    Write-Host 'Checksum verified.'
} else { Write-Host 'Warning: no checksum available for this download.' -ForegroundColor Yellow }

$tmp = Join-Path $env:TEMP 'jarvis-extract'
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive -Path $zip -DestinationPath $tmp -Force
$src = $tmp
$top = @(Get-ChildItem $tmp)
if ($top.Count -eq 1 -and $top[0].PSIsContainer) { $src = $top[0].FullName }
Copy-Item "$src\*" $dir -Recurse -Force
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dir 'setup.ps1')
