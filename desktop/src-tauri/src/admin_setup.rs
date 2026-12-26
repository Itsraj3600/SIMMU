use serde::Serialize;
use std::process::Command;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x08000000;

pub const ADMIN_TASK_NAME: &str = "SimmuDesktopAdminDaemon";
pub const FIREWALL_RULE_NAME: &str = "SimmuDesktopDaemon18877";
pub const HOMELAB_TAILSCALE_IP: &str = "100.86.4.2";

#[derive(Debug, Clone, Serialize)]
pub struct AdminSetupStatus {
    pub is_elevated: bool,
    pub task_installed: bool,
    pub firewall_configured: bool,
    pub detail: String,
}

fn run_ps(script: &str) -> Result<(bool, String, String), String> {
    let mut cmd = Command::new("powershell");
    cmd.args(["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script]);
    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);
    let out = cmd.output().map_err(|e| format!("PowerShell error: {e}"))?;
    Ok((
        out.status.success(),
        String::from_utf8_lossy(&out.stdout).trim().to_string(),
        String::from_utf8_lossy(&out.stderr).trim().to_string(),
    ))
}

pub fn check_admin_setup() -> AdminSetupStatus {
    let script = format!(
        r#"
$elev = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$task = (Get-ScheduledTask -TaskName '{}' -ErrorAction SilentlyContinue) -ne $null
$fw = (Get-NetFirewallRule -DisplayName '{}' -ErrorAction SilentlyContinue) -ne $null
Write-Output "$elev|$task|$fw"
"#,
        ADMIN_TASK_NAME, FIREWALL_RULE_NAME
    );

    match run_ps(&script) {
        Ok((_, stdout, _)) => {
            let parts: Vec<&str> = stdout.split('|').collect();
            let is_elevated = parts.first().map(|s| s.eq_ignore_ascii_case("true")).unwrap_or(false);
            let task_installed = parts.get(1).map(|s| s.eq_ignore_ascii_case("true")).unwrap_or(false);
            let firewall_configured = parts.get(2).map(|s| s.eq_ignore_ascii_case("true")).unwrap_or(false);
            AdminSetupStatus {
                is_elevated,
                task_installed,
                firewall_configured,
                detail: if task_installed && firewall_configured {
                    "Elevated Scheduled Task & Homelab Firewall active".to_string()
                } else {
                    "Click 'Install Admin Daemon & Firewall' to configure elevated auto-start".to_string()
                },
            }
        }
        Err(e) => AdminSetupStatus {
            is_elevated: false,
            task_installed: false,
            firewall_configured: false,
            detail: e,
        },
    }
}

pub fn install_admin_task_and_firewall() -> Result<AdminSetupStatus, String> {
    let exe_path = std::env::current_exe()
        .map_err(|e| format!("Cannot locate current exe: {e}"))?
        .to_string_lossy()
        .to_string();
    let escaped_exe = exe_path.replace('\'', "''");

    let inner_script = format!(
        r#"
$action = New-ScheduledTaskAction -Execute '{}' -Argument '--minimized'
$trigger = New-ScheduledTaskTrigger -AtLogOn
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Days 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName '{}' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null

Remove-NetFirewallRule -DisplayName '{}' -ErrorAction SilentlyContinue | Out-Null
New-NetFirewallRule -DisplayName '{}' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 18877 -RemoteAddress '{}' -Profile Any | Out-Null
"#,
        escaped_exe, ADMIN_TASK_NAME, FIREWALL_RULE_NAME, FIREWALL_RULE_NAME, HOMELAB_TAILSCALE_IP
    );

    // Try running directly first (succeeds silently if already elevated)
    let (ok, _, err) = run_ps(&inner_script)?;
    if !ok {
        // Trigger UAC elevation prompt to install task & firewall rule
        let encoded = base64::Engine::encode(
            &base64::engine::general_purpose::STANDARD,
            inner_script
                .encode_utf16()
                .flat_map(|u| u.to_le_bytes())
                .collect::<Vec<u8>>(),
        );
        let elevate_script = format!(
            "Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{}'",
            encoded
        );
        let (elev_ok, _, elev_err) = run_ps(&elevate_script)?;
        if !elev_ok {
            return Err(format!("Elevation failed: {} / {}", err, elev_err));
        }
    }

    Ok(check_admin_setup())
}

pub fn show_windows_toast(title: &str, body: &str) -> Result<(), String> {
    let safe_title = title.replace('\'', "''").replace('<', "").replace('>', "");
    let safe_body = body.replace('\'', "''").replace('<', "").replace('>', "");

    let script = format!(
        r#"
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>{}</text><text>{}</text></binding></visual></toast>")
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Simmu Desktop')
$notifier.Show($toast)
"#,
        safe_title, safe_body
    );

    let _ = run_ps(&script)?;
    Ok(())
}
