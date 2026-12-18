$log = Join-Path $env:LOCALAPPDATA 'KIRXT\Simmu\wake-diagnostic.txt'
"START $(Get-Date -Format o)" | Set-Content -Encoding UTF8 $log
try {
  . "$env:LOCALAPPDATA\KIRXT\Simmu\wake_listener.ps1"
} catch {
  ("ERROR " + $_.Exception.ToString()) | Add-Content -Encoding UTF8 $log
  [Console]::Error.WriteLine($_.Exception.ToString())
}