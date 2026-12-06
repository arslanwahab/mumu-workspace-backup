$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$dest = Join-Path $env:LOCALAPPDATA "google-qr-sms-helper"
$zip  = Join-Path $env:TEMP "google-qr-sms-helper.zip"
$tmp  = Join-Path $env:TEMP "google-qr-sms-helper-extract"
$url  = "https://github.com/havenicec/google-qr-sms-helper/archive/refs/heads/main.zip"

Write-Host "Downloading the current extension source..."
Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing

if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
if (Test-Path $tmp)  { Remove-Item $tmp -Recurse -Force }
Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force
$src = Get-ChildItem $tmp -Directory | Select-Object -First 1
if (-not $src) { throw "Extraction failed" }
Move-Item $src.FullName $dest

if (-not (Test-Path (Join-Path $dest "manifest.json"))) {
    throw "manifest.json is missing; extraction failed"
}
Write-Host ""
Write-Host "Extension files are here:"
Write-Host "  $dest"
Write-Host ""

Invoke-Item $dest

$paths = @()
if ($env:ProgramFiles) { $paths += Join-Path $env:ProgramFiles "Google\Chrome\Application\chrome.exe" }
if (${env:ProgramFiles(x86)}) { $paths += Join-Path ${env:ProgramFiles(x86)} "Google\Chrome\Application\chrome.exe" }
if ($env:LOCALAPPDATA) { $paths += Join-Path $env:LOCALAPPDATA "Google\Chrome\Application\chrome.exe" }
$chrome = $paths | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($chrome) {
    Start-Process -FilePath $chrome -ArgumentList "chrome://extensions/"
    Start-Sleep -Seconds 2
    Start-Process -FilePath $chrome -ArgumentList "https://console.cloud.google.com/"
} else {
    Write-Host "Chrome was not found in the standard install paths."
    Write-Host "Open chrome://extensions/ manually."
}

Write-Host "In Chrome:"
Write-Host "  1. Turn on Developer mode."
Write-Host "  2. Click Load unpacked."
Write-Host "  3. Select: $dest"
Write-Host "  4. In Cloud Console: Cloud Shell [>_] -> Verify -> blue downgrade button."
