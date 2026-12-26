use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::Value;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SecurityTier {
    Autonomous,
    Guarded,
    HardRestricted,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ApprovalStatus {
    Pending,
    Approved,
    Denied,
    Executed,
    Failed,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PendingApproval {
    pub id: String,
    pub tool: String,
    pub arguments: Value,
    pub summary: String,
    pub peer_ip: String,
    pub created_at: DateTime<Utc>,
    pub status: ApprovalStatus,
    pub result: Option<Value>,
}

const HARD_RESTRICTED_PATTERNS: &[&str] = &[
    // Credential dumping
    "mimikatz",
    "sekurlsa",
    "lsass",
    "procdump",
    "comsvcs.dll",
    "minidump",
    "reg save hklm\\sam",
    "reg save hklm\\system",
    "reg save hklm\\security",
    "ntds.dit",
    "vssadmin create shadow",
    "vaultcmd",
    "cmdkey /list",
    // Registry security tampering
    "control\\lsa",
    "disableantispyware",
    "disableantivirus",
    "policies\\microsoft\\windows defender",
    "enablelua",
    // Disk formatting / destruction
    "diskpart",
    "clear-disk",
    "format-volume",
    "format c:",
    "format d:",
    "cipher /w",
    // Disabling Windows Defender / Firewall
    "disablerealtimemonitoring",
    "disablebehaviormonitoring",
    "disableioavprotection",
    "set-mppreference",
    "add-mppreference -exclusion",
    "netsh advfirewall set allprofiles state off",
    "set-netfirewallprofile -enabled false",
    "stop-service windefend",
    "sc stop windefend",
    "sc config windefend start= disabled",
];

pub fn contains_hard_restricted_content(text: &str) -> Option<&'static str> {
    let lower = text.to_lowercase();
    for pattern in HARD_RESTRICTED_PATTERNS {
        if lower.contains(pattern) {
            return Some(pattern);
        }
    }
    None
}

pub fn classify_tool(tool: &str, args: &Value) -> (SecurityTier, Option<String>) {
    let serialized = serde_json::to_string(args).unwrap_or_default();
    if let Some(matched) = contains_hard_restricted_content(tool)
        .or_else(|| contains_hard_restricted_content(&serialized))
    {
        return (
            SecurityTier::HardRestricted,
            Some(format!(
                "Blocked by Hard-Restricted security policy (matched '{}')",
                matched
            )),
        );
    }

    match tool {
        // Autonomous (instant)
        "system_stats"
        | "list_processes"
        | "list_files"
        | "search_files"
        | "read_file"
        | "screenshot"
        | "clipboard_read"
        | "clipboard_write"
        | "media_control"
        | "open_url"
        | "launch_app"
        | "active_window" => (SecurityTier::Autonomous, None),

        // Guarded / Privileged (auto-runs in Level 4 God Mode, otherwise requires inline Approve card)
        "run_command"
        | "run_powershell"
        | "run_cmd"
        | "run_as_admin"
        | "kill_process"
        | "close_app"
        | "write_file"
        | "move_file"
        | "delete_file"
        | "ui_automation"
        | "mouse_click"
        | "click_at"
        | "keyboard_type"
        | "send_keys"
        | "power_action"
        | "trigger_build"
        | "git_build" => (SecurityTier::Guarded, None),

        // Hard-Restricted by default for explicit dangerous tool names
        "dump_credentials"
        | "tamper_registry"
        | "format_disk"
        | "disable_defender"
        | "disable_firewall" => (
            SecurityTier::HardRestricted,
            Some("Tool is permanently blocked by Hard-Restricted security policy".to_string()),
        ),

        // Unknown tools default to Guarded
        _ => (SecurityTier::Guarded, None),
    }
}

pub fn summarize_action(tool: &str, args: &Value) -> String {
    match tool {
        "run_command" | "run_powershell" | "run_cmd" => {
            let cmd = args
                .get("command")
                .and_then(|v| v.as_str())
                .unwrap_or("<command>");
            format!("Run command: {}", cmd)
        }
        "kill_process" | "close_app" => {
            let target = args
                .get("name")
                .or_else(|| args.get("pid"))
                .map(|v| v.to_string())
                .unwrap_or_else(|| "<process>".to_string());
            format!("Close/kill process: {}", target)
        }
        "write_file" | "move_file" | "delete_file" => {
            let path = args
                .get("path")
                .and_then(|v| v.as_str())
                .unwrap_or("<path>");
            format!("{}: {}", tool, path)
        }
        "run_as_admin" => {
            let target = args
                .get("app")
                .or_else(|| args.get("command"))
                .or_else(|| args.get("path"))
                .and_then(|v| v.as_str())
                .unwrap_or("<elevated_target>");
            format!("Run as Administrator: {}", target)
        }
        "send_keys" | "keyboard_type" => {
            let text = args.get("keys").or_else(|| args.get("text")).and_then(|v| v.as_str()).unwrap_or("");
            format!("Send keys: {}", text)
        }
        "click_at" | "mouse_click" => {
            let x = args.get("x").and_then(|v| v.as_i64()).unwrap_or(0);
            let y = args.get("y").and_then(|v| v.as_i64()).unwrap_or(0);
            format!("Click screen at ({}, {})", x, y)
        }
        "power_action" => {
            let action = args
                .get("action")
                .and_then(|v| v.as_str())
                .unwrap_or("lock");
            format!("PC power action: {}", action)
        }
        "trigger_build" | "git_build" => {
            let repo = args
                .get("cwd")
                .and_then(|v| v.as_str())
                .unwrap_or("<workspace>");
            format!("Trigger build in {}", repo)
        }
        _ => format!("Execute guarded tool '{}'", tool),
    }
}
