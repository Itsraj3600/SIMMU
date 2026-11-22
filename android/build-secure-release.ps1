$ErrorActionPreference = "Stop"

$project = Split-Path -Parent $MyInvocation.MyCommand.Path
$javaHome = "D:\Softwares\Temurin-17.0.21\jdk-17.0.21+9"
$androidHome = "D:\Softwares\AndroidStudioAdditionals"
$keyDirectory = Join-Path $env:USERPROFILE ".simmu-keys"
$keyStore = Join-Path $keyDirectory "simmu-release.p12"
$passwordFile = Join-Path $keyDirectory "store-password.dpapi"

if (!(Test-Path $keyStore) -or !(Test-Path $passwordFile)) {
    throw "The protected SIMMU release signing key is missing."
}

$env:JAVA_HOME = $javaHome
$env:ANDROID_HOME = $androidHome
$env:ANDROID_SDK_ROOT = $androidHome
$env:PATH = "$javaHome\bin;$env:PATH"

$encrypted = Get-Content $passwordFile -Raw
$securePassword = ConvertTo-SecureString $encrypted
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
try {
    $plainPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
}

$env:SIMMU_RELEASE_STORE_FILE = $keyStore
$env:SIMMU_RELEASE_STORE_PASSWORD = $plainPassword
$env:SIMMU_RELEASE_KEY_ALIAS = "simmu-release"
$env:SIMMU_RELEASE_KEY_PASSWORD = $plainPassword

try {
    Set-Location $project
    & .\gradlew.bat assembleRelease testDebugUnitTest lintDebug
    if ($LASTEXITCODE -ne 0) { throw "Gradle security build or checks failed." }

    $apk = Join-Path $project "app\build\outputs\apk\release\app-release.apk"
    if (!(Test-Path $apk)) { throw "Release APK was not produced." }

    $buildTools = Get-ChildItem "$androidHome\build-tools" -Directory |
        Sort-Object Name -Descending | Select-Object -First 1 -ExpandProperty FullName

    & "$buildTools\apksigner.bat" verify --verbose --print-certs $apk
    if ($LASTEXITCODE -ne 0) { throw "APK signature verification failed." }

    Write-Output "--- Release APK SHA-256 ---"
    Get-FileHash $apk -Algorithm SHA256 | Format-List
    Write-Output "--- Manifest permissions ---"
    & "$buildTools\aapt.exe" dump permissions $apk
    if ($LASTEXITCODE -ne 0) { throw "Could not inspect release manifest." }

    Write-Output "Release build completed. This APK has NOT been published or installed."
} finally {
    Remove-Item Env:SIMMU_RELEASE_STORE_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:SIMMU_RELEASE_KEY_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:SIMMU_RELEASE_STORE_FILE -ErrorAction SilentlyContinue
    Remove-Item Env:SIMMU_RELEASE_KEY_ALIAS -ErrorAction SilentlyContinue
    $plainPassword = $null
    $securePassword = $null
    [GC]::Collect()
}
