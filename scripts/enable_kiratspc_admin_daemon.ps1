<#
.SYNOPSIS
Registers the Simmu Windows PC Daemon as an elevated Scheduled Task ("Run with highest privileges")
on KiratsPC so Level 3/4 admin apps and PowerShell commands can run without UAC prompts.

.EXAMPLE
Run from an elevated PowerShell prompt on KiratsPC:
  .\enable_kiratspc_admin_daemon.ps1 -DaemonExe "C:\Users\Kirat\.gemini\antigravity\scratch\Simmu-PC\target\release\simmu-pc-daemon.exe"
#>
param(
    [string]$TaskName = "SimmuPcAdminDaemon",
    [string]$DaemonExe = "C:\Users\Kirat\.gemini\antigravity\scratch\Simmu-PC\target\release\simmu-pc-daemon.exe"
)

if (-not (Test-Path $DaemonExe)) {
    Write-Error "Daemon executable not found at: $DaemonExe"
    exit 1
}

$Action = New-ScheduledTaskAction -Execute $DaemonExe
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName
Write-Host "Registered and started elevated task '$TaskName' ($DaemonExe)." -ForegroundColor Green
