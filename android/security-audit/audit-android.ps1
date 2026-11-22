$ErrorActionPreference = 'Stop'
$Project = 'D:\Projects\Android-Studio\Simmu-Android'
$Source = Join-Path $Project 'app\src\main'
Write-Output '=== SOURCE RISK SCAN ==='
$Patterns = @('AccessibilityService','NotificationListenerService','REQUEST_INSTALL_PACKAGES','usesCleartextTraffic="true"','http://','WebView','DexClassLoader','PathClassLoader','Runtime\.getRuntime','ProcessBuilder','addJavascriptInterface','setJavaScriptEnabled','READ_SMS','READ_CALL_LOG','SYSTEM_ALERT_WINDOW','MANAGE_EXTERNAL_STORAGE','QUERY_ALL_PACKAGES')
Get-ChildItem $Source -Recurse -File | Select-String -Pattern $Patterns | ForEach-Object { '{0}:{1}: {2}' -f $_.Path,$_.LineNumber,$_.Line.Trim() }
Write-Output '=== RELEASE DEPENDENCIES ==='
Set-Location $Project
& .\gradlew.bat :app:dependencies --configuration releaseRuntimeClasspath --console=plain | Select-String 'androidx|kotlin|com\.|io\.|org\.' | Select-Object -First 100
Write-Output '=== APK HASH / PERMISSIONS / SIGNATURE ==='
$Apk = Get-ChildItem (Join-Path $Project 'app\build\outputs\apk\release\*.apk') | Select-Object -First 1
if ($null -eq $Apk) { throw 'Release APK not found' }
Get-FileHash $Apk.FullName -Algorithm SHA256
$Sdk = 'C:\Users\Kirat\AppData\Local\Android\Sdk'
$Aapt = Join-Path $Sdk 'build-tools\35.0.0\aapt.exe'
$Signer = Join-Path $Sdk 'build-tools\35.0.0\apksigner.bat'
& $Aapt dump permissions $Apk.FullName
& $Signer verify --verbose --print-certs $Apk.FullName | Select-String 'Verified using|Signer #1 certificate SHA-256'
