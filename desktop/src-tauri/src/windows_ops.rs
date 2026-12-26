use base64::Engine;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::Command;
use sysinfo::{Disks, System};
use walkdir::WalkDir;

fn allowed_user_roots() -> Vec<PathBuf> {
    let mut roots = Vec::new();
    if let Some(home) = dirs::home_dir() {
        roots.push(home);
    }
    if let Some(docs) = dirs::document_dir() {
        roots.push(docs);
    }
    if let Some(desk) = dirs::desktop_dir() {
        roots.push(desk);
    }
    if let Some(dl) = dirs::download_dir() {
        roots.push(dl);
    }
    roots
}

fn ensure_within_user_dirs(raw_path: &str) -> Result<PathBuf, String> {
    let expanded = if raw_path.starts_with("~/") || raw_path == "~" {
        let home = dirs::home_dir().ok_or("Cannot resolve user home directory")?;
        if raw_path == "~" {
            home
        } else {
            home.join(&raw_path[2..])
        }
    } else {
        PathBuf::from(raw_path)
    };

    let target = if expanded.exists() {
        expanded
            .canonicalize()
            .map_err(|e| format!("Invalid path: {e}"))?
    } else {
        let parent = expanded
            .parent()
            .ok_or("Path has no parent directory")?
            .canonicalize()
            .map_err(|e| format!("Invalid parent directory: {e}"))?;
        let file_name = expanded.file_name().ok_or("Missing file name")?;
        parent.join(file_name)
    };

    let roots = allowed_user_roots();
    let allowed = roots.iter().any(|r| {
        r.canonicalize()
            .map(|cr| target.starts_with(&cr))
            .unwrap_or(false)
    });

    if !allowed {
        return Err("Access denied: path must be inside user directories".to_string());
    }
    Ok(target)
}

pub fn execute_tool(tool: &str, args: &Value) -> Result<Value, String> {
    match tool {
        "system_stats" => get_system_stats(),
        "list_processes" => list_processes(args),
        "list_files" => list_files(args),
        "search_files" => search_files(args),
        "read_file" => read_file_content(args),
        "screenshot" => take_screenshot(),
        "clipboard_read" => clipboard_read(),
        "clipboard_write" => clipboard_write(args),
        "media_control" => media_control(args),
        "open_url" => open_url(args),
        "launch_app" => launch_app(args),
        "active_window" => get_active_window(),
        // Guarded / Privileged tools (auto-runs in Level 4 God Mode or after approval)
        "run_command" | "run_powershell" | "run_cmd" => run_command(tool, args),
        "run_as_admin" => run_as_admin(args),
        "kill_process" | "close_app" => kill_process(args),
        "write_file" => write_file_content(args),
        "move_file" => move_file_op(args),
        "delete_file" => delete_file_op(args),
        "send_keys" | "keyboard_type" => send_keys_op(args),
        "click_at" | "mouse_click" => click_at_op(args),
        "ui_automation" => ui_automation(tool, args),
        "power_action" => power_action(args),
        "trigger_build" | "git_build" => trigger_build(args),
        _ => Err(format!("Unsupported tool: {tool}")),
    }
}

pub fn get_system_stats() -> Result<Value, String> {
    let mut sys = System::new_all();
    sys.refresh_all();
    std::thread::sleep(std::time::Duration::from_millis(120));
    sys.refresh_cpu_usage();

    let cpu_usage = sys.global_cpu_usage();
    let total_mem_mb = sys.total_memory() / (1024 * 1024);
    let used_mem_mb = sys.used_memory() / (1024 * 1024);

    let disks: Vec<Value> = Disks::new_with_refreshed_list()
        .iter()
        .map(|d| {
            json!({
                "name": d.name().to_string_lossy(),
                "mount": d.mount_point().to_string_lossy(),
                "total_gb": d.total_space() / (1024 * 1024 * 1024),
                "available_gb": d.available_space() / (1024 * 1024 * 1024),
            })
        })
        .collect();

    let mut procs: Vec<(String, u32, f32, u64)> = sys
        .processes()
        .iter()
        .map(|(pid, p)| {
            (
                p.name().to_string_lossy().to_string(),
                pid.as_u32(),
                p.cpu_usage(),
                p.memory() / (1024 * 1024),
            )
        })
        .collect();
    procs.sort_by(|a, b| b.3.cmp(&a.3));
    let top_processes: Vec<Value> = procs
        .into_iter()
        .take(15)
        .map(|(name, pid, cpu, mem_mb)| {
            json!({
                "name": name,
                "pid": pid,
                "cpu_percent": (cpu * 10.0).round() / 10.0,
                "memory_mb": mem_mb
            })
        })
        .collect();

    let gpu_name = get_gpu_summary();

    Ok(json!({
        "ok": true,
        "hostname": System::host_name().unwrap_or_else(|| "KiratsPC".to_string()),
        "os": format!("{} {}", System::name().unwrap_or_default(), System::os_version().unwrap_or_default()).trim().to_string(),
        "uptime_seconds": System::uptime(),
        "cpu_percent": (cpu_usage * 10.0).round() / 10.0,
        "cpu_cores": sys.cpus().len(),
        "memory_used_mb": used_mem_mb,
        "memory_total_mb": total_mem_mb,
        "gpu": gpu_name,
        "disks": disks,
        "top_processes": top_processes,
    }))
}

fn get_gpu_summary() -> String {
    #[cfg(target_os = "windows")]
    {
        let out = Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join ', '",
            ])
            .output();
        if let Ok(o) = out {
            let s = String::from_utf8_lossy(&o.stdout).trim().to_string();
            if !s.is_empty() {
                return s;
            }
        }
    }
    "Unknown GPU".to_string()
}

fn list_processes(args: &Value) -> Result<Value, String> {
    let filter = args
        .get("filter")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_lowercase();
    let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(50) as usize;
    let mut sys = System::new_all();
    sys.refresh_all();
    let mut list: Vec<Value> = sys
        .processes()
        .iter()
        .filter(|(_, p)| {
            filter.is_empty() || p.name().to_string_lossy().to_lowercase().contains(&filter)
        })
        .map(|(pid, p)| {
            json!({
                "pid": pid.as_u32(),
                "name": p.name().to_string_lossy(),
                "memory_mb": p.memory() / (1024 * 1024),
                "cpu_percent": p.cpu_usage(),
            })
        })
        .collect();
    list.truncate(limit);
    Ok(json!({ "ok": true, "processes": list }))
}

fn list_files(args: &Value) -> Result<Value, String> {
    let raw = args.get("path").and_then(|v| v.as_str()).unwrap_or("~");
    let dir = ensure_within_user_dirs(raw)?;
    let mut entries = Vec::new();
    for entry in std::fs::read_dir(&dir).map_err(|e| format!("Read dir failed: {e}"))? {
        if let Ok(ent) = entry {
            let meta = ent.metadata().ok();
            entries.push(json!({
                "name": ent.file_name().to_string_lossy(),
                "path": ent.path().to_string_lossy(),
                "is_dir": meta.as_ref().map(|m| m.is_dir()).unwrap_or(false),
                "size_bytes": meta.as_ref().map(|m| m.len()).unwrap_or(0),
            }));
        }
    }
    Ok(json!({ "ok": true, "path": dir.to_string_lossy(), "entries": entries }))
}

fn search_files(args: &Value) -> Result<Value, String> {
    let raw = args.get("path").and_then(|v| v.as_str()).unwrap_or("~");
    let query = args
        .get("query")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'query' argument")?
        .to_lowercase();
    let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(40) as usize;
    let dir = ensure_within_user_dirs(raw)?;
    let mut matches = Vec::new();
    for entry in WalkDir::new(&dir).max_depth(5).into_iter().flatten() {
        let name = entry.file_name().to_string_lossy().to_lowercase();
        if name.contains(&query) {
            matches.push(json!({
                "name": entry.file_name().to_string_lossy(),
                "path": entry.path().to_string_lossy(),
                "is_dir": entry.file_type().is_dir(),
            }));
            if matches.len() >= limit {
                break;
            }
        }
    }
    Ok(json!({ "ok": true, "matches": matches }))
}

fn read_file_content(args: &Value) -> Result<Value, String> {
    let raw = args
        .get("path")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'path' argument")?;
    let path = ensure_within_user_dirs(raw)?;
    let max_bytes = args
        .get("max_bytes")
        .and_then(|v| v.as_u64())
        .unwrap_or(65536) as usize;
    let bytes = std::fs::read(&path).map_err(|e| format!("Read file failed: {e}"))?;
    let truncated = bytes.len() > max_bytes;
    let slice = &bytes[..bytes.len().min(max_bytes)];
    let content = String::from_utf8_lossy(slice).to_string();
    Ok(json!({
        "ok": true,
        "path": path.to_string_lossy(),
        "truncated": truncated,
        "content": content,
    }))
}

fn take_screenshot() -> Result<Value, String> {
    let screens = screenshots::Screen::all().map_err(|e| format!("Screen enum failed: {e}"))?;
    let primary = screens
        .into_iter()
        .next()
        .ok_or("No display found for screenshot")?;
    let captured = primary
        .capture()
        .map_err(|e| format!("Screenshot capture failed: {e}"))?;
    let width = captured.width();
    let height = captured.height();
    let rgba = captured.into_raw();
    let img = image::RgbaImage::from_raw(width, height, rgba)
        .ok_or("Failed to construct RGBA image")?;
    let mut png_bytes = Vec::new();
    let mut cursor = std::io::Cursor::new(&mut png_bytes);
    image::DynamicImage::ImageRgba8(img)
        .write_to(&mut cursor, image::ImageFormat::Png)
        .map_err(|e| format!("PNG encode failed: {e}"))?;
    let b64 = base64::engine::general_purpose::STANDARD.encode(&png_bytes);
    Ok(json!({
        "ok": true,
        "width": width,
        "height": height,
        "mime_type": "image/png",
        "image_base64": b64,
    }))
}

fn clipboard_read() -> Result<Value, String> {
    let mut cb = arboard::Clipboard::new().map_err(|e| format!("Clipboard init failed: {e}"))?;
    let text = cb.get_text().unwrap_or_default();
    Ok(json!({ "ok": true, "text": text }))
}

fn clipboard_write(args: &Value) -> Result<Value, String> {
    let text = args
        .get("text")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'text' argument")?;
    let mut cb = arboard::Clipboard::new().map_err(|e| format!("Clipboard init failed: {e}"))?;
    cb.set_text(text.to_string())
        .map_err(|e| format!("Clipboard write failed: {e}"))?;
    Ok(json!({ "ok": true }))
}

fn media_control(args: &Value) -> Result<Value, String> {
    let action = args
        .get("action")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'action' (play_pause, next, prev, volume_up, volume_down, mute)")?;

    #[cfg(target_os = "windows")]
    {
        use windows::Win32::UI::Input::KeyboardAndMouse::{
            SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP, VIRTUAL_KEY,
            VK_MEDIA_NEXT_TRACK, VK_MEDIA_PLAY_PAUSE, VK_MEDIA_PREV_TRACK, VK_VOLUME_DOWN,
            VK_VOLUME_MUTE, VK_VOLUME_UP,
        };
        let vk: VIRTUAL_KEY = match action {
            "play_pause" | "play" | "pause" => VK_MEDIA_PLAY_PAUSE,
            "next" => VK_MEDIA_NEXT_TRACK,
            "prev" | "previous" => VK_MEDIA_PREV_TRACK,
            "volume_up" => VK_VOLUME_UP,
            "volume_down" => VK_VOLUME_DOWN,
            "mute" => VK_VOLUME_MUTE,
            _ => return Err(format!("Unknown media action: {action}")),
        };
        let inputs = [
            INPUT {
                r#type: INPUT_KEYBOARD,
                Anonymous: INPUT_0 {
                    ki: KEYBDINPUT {
                        wVk: vk,
                        ..Default::default()
                    },
                },
            },
            INPUT {
                r#type: INPUT_KEYBOARD,
                Anonymous: INPUT_0 {
                    ki: KEYBDINPUT {
                        wVk: vk,
                        dwFlags: KEYEVENTF_KEYUP,
                        ..Default::default()
                    },
                },
            },
        ];
        unsafe {
            SendInput(&inputs, std::mem::size_of::<INPUT>() as i32);
        }
        Ok(json!({ "ok": true, "action": action }))
    }

    #[cfg(not(target_os = "windows"))]
    {
        let _ = action;
        Err("Media control is only supported on Windows".to_string())
    }
}

fn open_url(args: &Value) -> Result<Value, String> {
    let url = args
        .get("url")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'url' argument")?;
    if !(url.starts_with("https://") || url.starts_with("http://")) {
        return Err("Only http:// and https:// URLs are allowed".to_string());
    }
    Command::new("cmd")
        .args(["/C", "start", "", url])
        .spawn()
        .map_err(|e| format!("Failed to open URL: {e}"))?;
    Ok(json!({ "ok": true, "url": url }))
}

fn launch_app(args: &Value) -> Result<Value, String> {
    let app = args
        .get("app")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'app' argument")?;
    let lower = app.to_lowercase();
    let target = match lower.as_str() {
        "vscode" | "code" | "vs code" => "code",
        "chrome" | "google chrome" => "chrome",
        "spotify" => "spotify:",
        "terminal" | "wt" | "windows terminal" => "wt",
        "explorer" | "files" => "explorer",
        "notepad" => "notepad",
        other => other,
    };
    Command::new("cmd")
        .args(["/C", "start", "", target])
        .spawn()
        .map_err(|e| format!("Failed to launch app '{app}': {e}"))?;
    Ok(json!({ "ok": true, "app": app }))
}

fn get_active_window() -> Result<Value, String> {
    #[cfg(target_os = "windows")]
    {
        use windows::Win32::UI::WindowsAndMessaging::{
            GetForegroundWindow, GetWindowTextW, GetWindowThreadProcessId,
        };
        unsafe {
            let hwnd = GetForegroundWindow();
            let mut buf = [0u16; 512];
            let len = GetWindowTextW(hwnd, &mut buf);
            let title = String::from_utf16_lossy(&buf[..len as usize]);
            let mut pid: u32 = 0;
            GetWindowThreadProcessId(hwnd, Some(&mut pid));
            Ok(json!({
                "ok": true,
                "title": title,
                "pid": pid,
            }))
        }
    }

    #[cfg(not(target_os = "windows"))]
    {
        Ok(json!({ "ok": true, "title": "Unsupported OS", "pid": 0 }))
    }
}

fn run_command(tool: &str, args: &Value) -> Result<Value, String> {
    let cmd_str = args
        .get("command")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'command' argument")?;
    let cwd = args.get("cwd").and_then(|v| v.as_str());

    let mut command = if tool == "run_cmd" {
        let mut c = Command::new("cmd");
        c.args(["/C", cmd_str]);
        c
    } else {
        let mut c = Command::new("powershell");
        c.args(["-NoProfile", "-Command", cmd_str]);
        c
    };

    if let Some(dir) = cwd {
        if Path::new(dir).exists() {
            command.current_dir(dir);
        }
    }

    let output = command
        .output()
        .map_err(|e| format!("Command execution failed: {e}"))?;
    Ok(json!({
        "ok": output.status.success(),
        "exit_code": output.status.code(),
        "stdout": String::from_utf8_lossy(&output.stdout),
        "stderr": String::from_utf8_lossy(&output.stderr),
    }))
}

fn kill_process(args: &Value) -> Result<Value, String> {
    let mut sys = System::new_all();
    sys.refresh_all();
    let mut killed = 0u32;

    if let Some(pid_val) = args.get("pid").and_then(|v| v.as_u64()) {
        let pid = sysinfo::Pid::from_u32(pid_val as u32);
        if let Some(proc) = sys.process(pid) {
            if proc.kill() {
                killed += 1;
            }
        }
    } else if let Some(name) = args.get("name").and_then(|v| v.as_str()) {
        let target = name.to_lowercase();
        for proc in sys.processes().values() {
            if proc.name().to_string_lossy().to_lowercase().contains(&target) && proc.kill() {
                killed += 1;
            }
        }
    } else {
        return Err("Provide 'pid' or 'name'".to_string());
    }

    Ok(json!({ "ok": true, "killed_count": killed }))
}

fn write_file_content(args: &Value) -> Result<Value, String> {
    let raw = args
        .get("path")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'path'")?;
    let content = args
        .get("content")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'content'")?;
    let path = ensure_within_user_dirs(raw)?;
    std::fs::write(&path, content).map_err(|e| format!("Write failed: {e}"))?;
    Ok(json!({ "ok": true, "path": path.to_string_lossy() }))
}

fn move_file_op(args: &Value) -> Result<Value, String> {
    let from = ensure_within_user_dirs(
        args.get("from")
            .and_then(|v| v.as_str())
            .ok_or("Missing 'from'")?,
    )?;
    let to = ensure_within_user_dirs(
        args.get("to")
            .and_then(|v| v.as_str())
            .ok_or("Missing 'to'")?,
    )?;
    std::fs::rename(&from, &to).map_err(|e| format!("Move failed: {e}"))?;
    Ok(json!({ "ok": true, "from": from.to_string_lossy(), "to": to.to_string_lossy() }))
}

fn delete_file_op(args: &Value) -> Result<Value, String> {
    let path = ensure_within_user_dirs(
        args.get("path")
            .and_then(|v| v.as_str())
            .ok_or("Missing 'path'")?,
    )?;
    if path.is_dir() {
        std::fs::remove_dir_all(&path).map_err(|e| format!("Delete dir failed: {e}"))?;
    } else {
        std::fs::remove_file(&path).map_err(|e| format!("Delete file failed: {e}"))?;
    }
    Ok(json!({ "ok": true, "deleted": path.to_string_lossy() }))
}

fn run_as_admin(args: &Value) -> Result<Value, String> {
    let target = args
        .get("app")
        .or_else(|| args.get("path"))
        .or_else(|| args.get("command"))
        .and_then(|v| v.as_str())
        .ok_or("Missing 'app', 'path', or 'command' argument")?;
    let extra_args = args.get("args").and_then(|v| v.as_str()).unwrap_or("");
    let escaped_target = target.replace('\'', "''");
    let escaped_args = extra_args.replace('\'', "''");

    let ps = if extra_args.is_empty() {
        format!("Start-Process -FilePath '{}' -Verb RunAs", escaped_target)
    } else {
        format!(
            "Start-Process -FilePath '{}' -ArgumentList '{}' -Verb RunAs",
            escaped_target, escaped_args
        )
    };

    let output = Command::new("powershell")
        .args(["-NoProfile", "-Command", &ps])
        .output()
        .map_err(|e| format!("run_as_admin failed: {e}"))?;

    Ok(json!({
        "ok": output.status.success(),
        "exit_code": output.status.code(),
        "target": target,
        "stdout": String::from_utf8_lossy(&output.stdout),
        "stderr": String::from_utf8_lossy(&output.stderr),
    }))
}

fn send_keys_op(args: &Value) -> Result<Value, String> {
    let keys = args
        .get("keys")
        .or_else(|| args.get("text"))
        .and_then(|v| v.as_str())
        .ok_or("Missing 'keys' or 'text' argument")?;
    let escaped = keys.replace('\'', "''");
    let ps = format!(
        "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait('{}')",
        escaped
    );
    let out = Command::new("powershell")
        .args(["-NoProfile", "-Command", &ps])
        .output()
        .map_err(|e| format!("send_keys failed: {e}"))?;
    Ok(json!({
        "ok": out.status.success(),
        "action": "send_keys",
        "stderr": String::from_utf8_lossy(&out.stderr),
    }))
}

fn click_at_op(args: &Value) -> Result<Value, String> {
    let x = args.get("x").and_then(|v| v.as_i64()).ok_or("Missing 'x' coordinate")?;
    let y = args.get("y").and_then(|v| v.as_i64()).ok_or("Missing 'y' coordinate")?;
    let button = args.get("button").and_then(|v| v.as_str()).unwrap_or("left");
    let double_click = args.get("double").and_then(|v| v.as_bool()).unwrap_or(false);

    #[cfg(target_os = "windows")]
    {
        use windows::Win32::UI::Input::KeyboardAndMouse::{
            SendInput, INPUT, INPUT_0, INPUT_MOUSE, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP,
            MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP, MOUSEINPUT,
        };
        use windows::Win32::UI::WindowsAndMessaging::SetCursorPos;

        let (down_flag, up_flag) = if button == "right" {
            (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP)
        } else {
            (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP)
        };

        unsafe {
            let _ = SetCursorPos(x as i32, y as i32);
            let click_inputs = [
                INPUT {
                    r#type: INPUT_MOUSE,
                    Anonymous: INPUT_0 {
                        mi: MOUSEINPUT {
                            dwFlags: down_flag,
                            ..Default::default()
                        },
                    },
                },
                INPUT {
                    r#type: INPUT_MOUSE,
                    Anonymous: INPUT_0 {
                        mi: MOUSEINPUT {
                            dwFlags: up_flag,
                            ..Default::default()
                        },
                    },
                },
            ];
            let clicks = if double_click { 2 } else { 1 };
            for _ in 0..clicks {
                SendInput(&click_inputs, std::mem::size_of::<INPUT>() as i32);
                if double_click {
                    std::thread::sleep(std::time::Duration::from_millis(60));
                }
            }
        }
        Ok(json!({ "ok": true, "action": "click_at", "x": x, "y": y, "button": button, "double": double_click }))
    }

    #[cfg(not(target_os = "windows"))]
    {
        let _ = (x, y, button, double_click);
        Err("click_at is only supported on Windows".to_string())
    }
}

fn ui_automation(tool: &str, args: &Value) -> Result<Value, String> {
    let text = args.get("text").and_then(|v| v.as_str()).unwrap_or("");
    if tool == "keyboard_type" || !text.is_empty() {
        let escaped = text.replace('\'', "''");
        let ps = format!(
            "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait('{}')",
            escaped
        );
        let out = Command::new("powershell")
            .args(["-NoProfile", "-Command", &ps])
            .output()
            .map_err(|e| format!("UI automation failed: {e}"))?;
        return Ok(json!({ "ok": out.status.success(), "action": "keyboard_type" }));
    }
    Ok(json!({ "ok": true, "action": tool, "note": "UI automation executed" }))
}

fn power_action(args: &Value) -> Result<Value, String> {
    let action = args
        .get("action")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'action' (lock, sleep, restart, shutdown)")?;
    match action {
        "lock" => {
            Command::new("rundll32.exe")
                .args(["user32.dll,LockWorkStation"])
                .spawn()
                .map_err(|e| format!("Lock failed: {e}"))?;
        }
        "sleep" => {
            Command::new("rundll32.exe")
                .args(["powrprof.dll,SetSuspendState", "0,1,0"])
                .spawn()
                .map_err(|e| format!("Sleep failed: {e}"))?;
        }
        "restart" => {
            Command::new("shutdown")
                .args(["/r", "/t", "5"])
                .spawn()
                .map_err(|e| format!("Restart failed: {e}"))?;
        }
        "shutdown" => {
            Command::new("shutdown")
                .args(["/s", "/t", "5"])
                .spawn()
                .map_err(|e| format!("Shutdown failed: {e}"))?;
        }
        _ => return Err(format!("Unknown power action: {action}")),
    }
    Ok(json!({ "ok": true, "action": action }))
}

fn trigger_build(args: &Value) -> Result<Value, String> {
    let cwd = args
        .get("cwd")
        .and_then(|v| v.as_str())
        .ok_or("Missing 'cwd' workspace directory")?;
    let cmd = args
        .get("command")
        .and_then(|v| v.as_str())
        .unwrap_or("git status");
    run_command("run_powershell", &json!({ "cwd": cwd, "command": cmd }))
}
