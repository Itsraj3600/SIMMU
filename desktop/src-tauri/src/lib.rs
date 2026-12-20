mod credentials;
mod daemon;
mod security;
mod windows_ops;

use daemon::{DaemonState, DaemonStatus, DAEMON_PORT};
use security::PendingApproval;
use serde_json::Value;
use std::collections::HashMap;
use std::sync::Arc;
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Manager, State, WindowEvent,
};
use tauri_plugin_autostart::MacosLauncher;
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
use tokio::sync::RwLock;

#[tauri::command]
fn get_device_token() -> Result<Option<String>, String> {
    credentials::get_device_token()
}

#[tauri::command]
fn set_device_token(token: String) -> Result<(), String> {
    credentials::set_device_token(&token)
}

#[tauri::command]
fn delete_device_token() -> Result<(), String> {
    credentials::delete_device_token()
}

#[tauri::command]
fn has_maintenance_token() -> Result<bool, String> {
    Ok(credentials::get_maintenance_token()?.is_some())
}

#[tauri::command]
fn set_maintenance_token(token: String) -> Result<(), String> {
    credentials::set_maintenance_token(&token)
}

#[tauri::command]
async fn get_daemon_status(state: State<'_, DaemonState>) -> Result<DaemonStatus, String> {
    let bound = state.bound_addresses.read().await.clone();
    let ts_ip = state.tailscale_ip.read().await.clone();
    let pending = state
        .approvals
        .read()
        .await
        .values()
        .filter(|a| matches!(a.status, security::ApprovalStatus::Pending))
        .count();
    Ok(DaemonStatus {
        running: !bound.is_empty(),
        bound_addresses: bound,
        tailscale_ip: ts_ip,
        port: DAEMON_PORT,
        token_configured: credentials::get_maintenance_token()?.is_some(),
        pending_approvals: pending,
    })
}

#[tauri::command]
async fn list_local_approvals(
    state: State<'_, DaemonState>,
) -> Result<Vec<PendingApproval>, String> {
    Ok(state.approvals.read().await.values().cloned().collect())
}

#[tauri::command]
async fn resolve_local_approval(
    state: State<'_, DaemonState>,
    id: String,
    approve: bool,
) -> Result<PendingApproval, String> {
    daemon::resolve_approval(&state, &id, approve).await
}

#[tauri::command]
async fn get_local_system_stats() -> Result<Value, String> {
    tokio::task::spawn_blocking(windows_ops::get_system_stats)
        .await
        .map_err(|e| format!("Task join error: {e}"))?
}

fn toggle_main_window(app: &tauri::AppHandle) {
    if let Some(win) = app.get_webview_window("main") {
        let visible = win.is_visible().unwrap_or(false);
        if visible {
            let _ = win.hide();
        } else {
            let _ = win.show();
            let _ = win.unminimize();
            let _ = win.set_focus();
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_autostart::init(
            MacosLauncher::LaunchAgent,
            Some(vec!["--minimized"]),
        ))
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, shortcut, event| {
                    if event.state() == ShortcutState::Pressed
                        && shortcut.matches(Modifiers::ALT, Code::Space)
                    {
                        toggle_main_window(app);
                    }
                })
                .build(),
        )
        .setup(|app| {
            let daemon_state = DaemonState {
                app: app.handle().clone(),
                approvals: Arc::new(RwLock::new(HashMap::new())),
                bound_addresses: Arc::new(RwLock::new(Vec::new())),
                tailscale_ip: Arc::new(RwLock::new(None)),
            };
            daemon::spawn_daemon(daemon_state.clone());
            app.manage(daemon_state);

            // Register global hotkey Alt+Space
            let alt_space = Shortcut::new(Some(Modifiers::ALT), Code::Space);
            let _ = app.global_shortcut().register(alt_space);

            // System tray
            let show_i = MenuItem::with_id(app, "show", "Show / Hide Simmu (Alt+Space)", true, None::<&str>)?;
            let quit_i = MenuItem::with_id(app, "quit", "Quit Simmu Desktop", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show_i, &quit_i])?;

            let _tray = TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("Simmu Desktop — Tailscale PC Control Active")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => toggle_main_window(app),
                    "quit" => app.exit(0),
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        toggle_main_window(tray.app_handle());
                    }
                })
                .build(app)?;

            // Minimize to tray on close so the PC agent stays online 24/7
            if let Some(win) = app.get_webview_window("main") {
                let win_clone = win.clone();
                win.on_window_event(move |event| {
                    if let WindowEvent::CloseRequested { api, .. } = event {
                        api.prevent_close();
                        let _ = win_clone.hide();
                    }
                });
            }

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_device_token,
            set_device_token,
            delete_device_token,
            has_maintenance_token,
            set_maintenance_token,
            get_daemon_status,
            list_local_approvals,
            resolve_local_approval,
            get_local_system_stats,
        ])
        .run(tauri::generate_context!())
        .expect("error while running Simmu Desktop");
}
