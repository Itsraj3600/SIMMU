mod admin_setup;
mod credentials;
mod daemon;
mod security;
mod wake_word;
mod windows_ops;

use admin_setup::AdminSetupStatus;
use daemon::{DaemonState, DaemonStatus, DAEMON_PORT};
use security::PendingApproval;
use serde_json::Value;
use std::collections::HashMap;
use std::sync::Arc;
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Emitter, Manager, State, WindowEvent,
};
use tauri_plugin_autostart::MacosLauncher;
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
use tokio::sync::RwLock;
use wake_word::{WakeWordManager, WakeWordStatus};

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
    let perm_level = *state.permission_level.read().await;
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
        permission_level: perm_level,
    })
}

#[tauri::command]
async fn set_permission_level(
    state: State<'_, DaemonState>,
    level: u8,
) -> Result<u8, String> {
    let clamped = level.clamp(1, 4);
    *state.permission_level.write().await = clamped;
    Ok(clamped)
}

#[tauri::command]
async fn get_permission_level(state: State<'_, DaemonState>) -> Result<u8, String> {
    Ok(*state.permission_level.read().await)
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

#[tauri::command]
fn get_wake_word_status(wake: State<'_, WakeWordManager>) -> WakeWordStatus {
    wake.status()
}

#[tauri::command]
fn toggle_wake_word(
    app: tauri::AppHandle,
    wake: State<'_, WakeWordManager>,
) -> WakeWordStatus {
    wake.toggle(app)
}

#[tauri::command]
fn set_wake_word_enabled(
    app: tauri::AppHandle,
    wake: State<'_, WakeWordManager>,
    enabled: bool,
) -> WakeWordStatus {
    if enabled {
        wake.start(app)
    } else {
        wake.stop(&app)
    }
}

#[tauri::command]
async fn check_admin_setup() -> AdminSetupStatus {
    tokio::task::spawn_blocking(admin_setup::check_admin_setup)
        .await
        .unwrap_or_else(|_| AdminSetupStatus {
            is_elevated: false,
            task_installed: false,
            firewall_configured: false,
            detail: "Check failed".to_string(),
        })
}

#[tauri::command]
async fn install_admin_task_and_firewall() -> Result<AdminSetupStatus, String> {
    tokio::task::spawn_blocking(admin_setup::install_admin_task_and_firewall)
        .await
        .map_err(|e| format!("Task join error: {e}"))?
}

#[tauri::command]
async fn show_windows_toast(title: String, body: String) -> Result<(), String> {
    tokio::task::spawn_blocking(move || admin_setup::show_windows_toast(&title, &body))
        .await
        .map_err(|e| format!("Toast join error: {e}"))?
}

#[tauri::command]
fn restore_and_focus_window(app: tauri::AppHandle) {
    show_main_window(&app);
}

#[tauri::command]
fn is_window_visible(app: tauri::AppHandle) -> bool {
    app.get_webview_window("main")
        .and_then(|w| w.is_visible().ok())
        .unwrap_or(false)
}

fn show_main_window(app: &tauri::AppHandle) {
    if let Some(win) = app.get_webview_window("main") {
        let _ = win.show();
        let _ = win.unminimize();
        let _ = win.set_focus();
    }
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
    let start_minimized = std::env::args().any(|a| a == "--minimized");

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
        .setup(move |app| {
            let daemon_state = DaemonState {
                app: app.handle().clone(),
                approvals: Arc::new(RwLock::new(HashMap::new())),
                bound_addresses: Arc::new(RwLock::new(Vec::new())),
                tailscale_ip: Arc::new(RwLock::new(None)),
                permission_level: Arc::new(RwLock::new(2)),
            };
            daemon::spawn_daemon(daemon_state.clone());
            app.manage(daemon_state);

            // Start local sherpa-onnx wake word listener ("Hi Simmu") in background
            let wake_mgr = WakeWordManager::new();
            wake_mgr.start(app.handle().clone());
            app.manage(wake_mgr.clone());

            // Register global hotkey Alt+Space
            let alt_space = Shortcut::new(Some(Modifiers::ALT), Code::Space);
            let _ = app.global_shortcut().register(alt_space);

            // System tray menu: Open Simmu, Start Simmu Live, Toggle Wake Word, Quit
            let open_i = MenuItem::with_id(app, "open", "Open Simmu", true, None::<&str>)?;
            let live_i = MenuItem::with_id(app, "live", "Start Simmu Live", true, None::<&str>)?;
            let wake_i = MenuItem::with_id(app, "wake", "Toggle Wake Word", true, None::<&str>)?;
            let quit_i = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open_i, &live_i, &wake_i, &quit_i])?;

            let wake_for_menu = wake_mgr.clone();
            let _tray = TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("Simmu 2.0 Desktop — PC Control Daemon (:18877) & Wake Word")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "open" => show_main_window(app),
                    "live" => {
                        show_main_window(app);
                        let _ = app.emit("simmu://start-live", true);
                    }
                    "wake" => {
                        wake_for_menu.toggle(app.clone());
                    }
                    "quit" => {
                        wake_for_menu.stop(app);
                        app.exit(0);
                    }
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

            // Minimize to tray on close so the :18877 daemon & Wake Word stay alive 24/7
            if let Some(win) = app.get_webview_window("main") {
                if start_minimized {
                    let _ = win.hide();
                }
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
            set_permission_level,
            get_permission_level,
            list_local_approvals,
            resolve_local_approval,
            get_local_system_stats,
            get_wake_word_status,
            toggle_wake_word,
            set_wake_word_enabled,
            check_admin_setup,
            install_admin_task_and_firewall,
            show_windows_toast,
            restore_and_focus_window,
            is_window_visible,
        ])
        .run(tauri::generate_context!())
        .expect("error while running Simmu Desktop");
}
