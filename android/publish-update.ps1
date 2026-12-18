param(
    [string]$Changelog = "Simmu update",
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $project

if (-not $SkipBuild) {
    & (Join-Path $project "build-secure-release.ps1")
    if ($LASTEXITCODE -ne 0) { throw "Release build failed." }
}

$apk = Join-Path $project "app\build\outputs\apk\release\app-release.apk"
if (!(Test-Path $apk)) { throw "Release APK not found at $apk" }

$gradle = Get-Content (Join-Path $project "app\build.gradle.kts") -Raw
$codeMatch = [regex]::Match($gradle, 'versionCode\s*=\s*(\d+)')
$nameMatch = [regex]::Match($gradle, 'versionName\s*=\s*"([^"]+)"')
if (-not $codeMatch.Success -or -not $nameMatch.Success) {
    throw "Could not parse versionCode/versionName from app/build.gradle.kts"
}
$versionCode = [int]$codeMatch.Groups[1].Value
$versionName = $nameMatch.Groups[1].Value
$apkFileName = "simmu-$versionName.apk"
$sha256 = (Get-FileHash $apk -Algorithm SHA256).Hash.ToLowerInvariant()

$stageDir = Join-Path $project "release-share\published"
New-Item -ItemType Directory -Force -Path $stageDir | Out-Null

$stagedApk = Join-Path $stageDir $apkFileName
Copy-Item -Force $apk $stagedApk

$manifestObj = [ordered]@{
    versionName = $versionName
    versionCode = $versionCode
    changelog   = $Changelog
    apkUrl      = "https://updates.kirxt.xyz/simmu/$apkFileName"
    sha256      = $sha256
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$manifestPath = Join-Path $stageDir "update.json"
[System.IO.File]::WriteAllText($manifestPath, ($manifestObj | ConvertTo-Json -Depth 4), $utf8NoBom)

# Obtainium-friendly HTML index with direct versioned APK link
$html = @"
<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Simmu Releases</title></head>
<body>
<h1>Simmu Android Releases</h1>
<p>Latest: <strong>v$versionName</strong> (build $versionCode)</p>
<ul>
  <li><a href="https://updates.kirxt.xyz/simmu/$apkFileName">$apkFileName</a></li>
</ul>
<p>SHA-256: <code>$sha256</code></p>
</body>
</html>
"@
$indexPath = Join-Path $stageDir "index.html"
[System.IO.File]::WriteAllText($indexPath, $html, $utf8NoBom)

Write-Host "Uploading $apkFileName, update.json, and index.html to homelab..."
& scp $stagedApk $manifestPath $indexPath "homelab:/opt/homelab/compose/updates/www/simmu/"
if ($LASTEXITCODE -ne 0) { throw "SCP upload to homelab failed." }

Write-Host "Verifying live HTTPS manifest at https://updates.kirxt.xyz/simmu/update.json ..."
$live = Invoke-RestMethod -Uri "https://updates.kirxt.xyz/simmu/update.json?t=$([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())" -Method Get
if ($live.sha256 -ne $sha256 -or $live.versionCode -ne $versionCode) {
    throw "Live manifest mismatch! Expected code=$versionCode sha=$sha256, got code=$($live.versionCode) sha=$($live.sha256)"
}
Write-Host "Published Simmu v$versionName (build $versionCode) successfully!"
Write-Host "In-app updater: https://updates.kirxt.xyz/simmu/update.json"
Write-Host "Obtainium URL:  https://updates.kirxt.xyz/simmu/"
