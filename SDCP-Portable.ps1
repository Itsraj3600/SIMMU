# SDCP Portable Friend Support
$ErrorActionPreference = "Stop"
Write-Host "SDCP Portable - temporary, owner-authorized support session"
$server = Read-Host "Simmu SDCP server URL (provided by the device owner)"
$code = Read-Host "One-time pairing code from the device owner"
$name = Read-Host "Exact device label supplied by the owner (e.g. Friend Session: Alex-PC)"
$consent = Read-Host "I own this device or have its owner's explicit permission. Type YES"
if ($consent -ne "YES") { throw "Owner consent was not confirmed. No connection was made." }
$python = Get-Command py -ErrorAction SilentlyContinue
if ($python) { $launcher = "py" } else {
  $python = Get-Command python -ErrorAction SilentlyContinue
  if (-not $python) { throw "Python 3 is required. No software was installed." }
  $launcher = "python"
}
& $launcher .\sdcp_agent.py --server $server --pairing-code $code --name $name --portable --owner-consent --trust-mode friend --interval 60
