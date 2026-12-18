"""Simmu Windows endpoint: fixed allowlisted local PC operations; no shell execution."""
from __future__ import annotations

import os
import platform
import re
import shutil
import time
from pathlib import Path

import psutil

APPROVED_COMMANDS = {
    "pc status", "computer status", "system status on this pc",
    "show disk space", "pc disk space",
    "show running processes", "list running processes", "pc processes",
    "show installed apps", "list installed apps", "pc installed apps",
    "pc help",
}

# Low-risk open actions are deliberately exact-match only. No arbitrary paths or shell strings.
APP_ACTIONS = {
    "open calculator": ("Calculator", "calc.exe"),
    "open notepad": ("Notepad", "notepad.exe"),
    "open file explorer": ("File Explorer", "explorer.exe"),
    "open task manager": ("Task Manager", "taskmgr.exe"),
    "open settings": ("Windows Settings", "ms-settings:"),
    "open sound settings": ("Sound Settings", "ms-settings:sound"),
    "open display settings": ("Display Settings", "ms-settings:display"),
    "open bluetooth settings": ("Bluetooth Settings", "ms-settings:bluetooth"),
    "open wifi settings": ("Wi-Fi Settings", "ms-settings:network-wifi"),
    "open chrome": ("Google Chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    "open visual studio code": ("Visual Studio Code", r"D:\Softwares\Microsoft VS Code\Code.exe"),
    "open vscode": ("Visual Studio Code", r"D:\Softwares\Microsoft VS Code\Code.exe"),
    "open xojo": ("Xojo IDE", r"D:\Softwares\Xojo 2026r3.1\Xojo.exe"),
}

FOLDER_ACTIONS = {
    "open downloads": ("Downloads", Path.home() / "Downloads"),
    "open downloads folder": ("Downloads", Path.home() / "Downloads"),
    "open documents": ("Documents", Path.home() / "Documents"),
    "open documents folder": ("Documents", Path.home() / "Documents"),
    "open desktop": ("Desktop", Path.home() / "Desktop"),
    "open desktop folder": ("Desktop", Path.home() / "Desktop"),
    "open projects": ("Projects", Path("D:/Projects")),
    "open simmu project": ("Simmu project", Path.home() / "Documents" / "KIRXT" / "Simmu-Desktop"),
}


def _bytes(value: int) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    amount = float(value)
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            return f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{amount:.1f} TB"


def system_status() -> str:
    vm = psutil.virtual_memory()
    cpu = psutil.cpu_percent(interval=0.35)
    boot = time.strftime("%Y-%m-%d %H:%M", time.localtime(psutil.boot_time()))
    lines = [
        f"PC: {platform.node()}",
        f"OS: {platform.system()} {platform.release()} ({platform.version()})",
        f"CPU load: {cpu:.0f}%",
        f"Memory: {_bytes(vm.used)} used / {_bytes(vm.total)} total ({vm.percent:.0f}%)",
        f"Booted: {boot}",
    ]
    for part in psutil.disk_partitions(all=False):
        if not part.mountpoint or part.fstype == "":
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
            lines.append(f"Drive {part.device}: {_bytes(usage.free)} free / {_bytes(usage.total)} total ({usage.percent}% used)")
        except (PermissionError, OSError):
            continue
    return "\n".join(lines)


def disk_space() -> str:
    lines = []
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if os.path.exists(root):
            try:
                usage = shutil.disk_usage(root)
                lines.append(f"{root} — {_bytes(usage.free)} free / {_bytes(usage.total)} total")
            except OSError:
                pass
    return "\n".join(lines) if lines else "No local drives could be read."


def running_processes(limit: int = 15) -> str:
    rows = []
    for proc in psutil.process_iter(["name", "pid", "memory_info"]):
        try:
            info = proc.info
            rows.append((info.get("memory_info").rss if info.get("memory_info") else 0,
                         info.get("name") or "Unknown", info.get("pid")))
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    rows.sort(reverse=True)
    return "\n".join(f"{name} (PID {pid}) — {_bytes(mem)} RAM" for mem, name, pid in rows[:limit]) or "No process data available."


def installed_apps(limit: int = 25) -> str:
    # Read the standard Windows uninstall registry keys; never execute installers or commands.
    try:
        import winreg
    except ImportError:
        return "Installed-app inventory is available only on Windows."
    locations = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    names = set()
    for hive, path in locations:
        try:
            with winreg.OpenKey(hive, path) as key:
                count = winreg.QueryInfoKey(key)[0]
                for index in range(count):
                    try:
                        sub = winreg.EnumKey(key, index)
                        with winreg.OpenKey(key, sub) as item:
                            name, _ = winreg.QueryValueEx(item, "DisplayName")
                        if isinstance(name, str) and name.strip():
                            names.add(name.strip())
                    except (OSError, ValueError):
                        continue
        except OSError:
            continue
    chosen = sorted(names, key=str.casefold)[:limit]
    suffix = f"\nShowing {len(chosen)} of {len(names)} apps." if len(names) > limit else ""
    return "\n".join(chosen) + suffix if chosen else "No installed-app entries were readable."


def is_supported_command(message: str) -> bool:
    command = " ".join(re.sub(r"\s+", " ", message.casefold()).strip().split())
    return command in APPROVED_COMMANDS


def is_supported_action(message: str) -> bool:
    command = " ".join(re.sub(r"\s+", " ", message.casefold()).strip().split())
    return command in APP_ACTIONS or command in FOLDER_ACTIONS


def execute_safe_action(message: str) -> str | None:
    """Open only explicitly allowlisted apps and folders; never accepts a path or shell command."""
    command = " ".join(re.sub(r"\s+", " ", message.casefold()).strip().split())
    if command in APP_ACTIONS:
        label, target = APP_ACTIONS[command]
    elif command in FOLDER_ACTIONS:
        label, target = FOLDER_ACTIONS[command]
        if not target.exists():
            return f"I couldn't find the {label} folder on this PC."
        target = str(target)
    else:
        return None
    if not hasattr(os, "startfile"):
        return "Opening local Windows apps is available only on Windows."
    try:
        os.startfile(str(target))
    except OSError as exc:
        return f"I couldn't open {label}: {type(exc).__name__}."
    return f"Opening {label}."


def handle_command(message: str) -> str | None:
    command = " ".join(re.sub(r"\s+", " ", message.casefold()).strip().split())
    if command not in APPROVED_COMMANDS:
        return None
    if command in {"pc status", "computer status", "system status on this pc"}:
        return system_status()
    if command in {"show disk space", "pc disk space"}:
        return disk_space()
    if command in {"show running processes", "list running processes", "pc processes"}:
        return running_processes()
    if command in {"show installed apps", "list installed apps", "pc installed apps"}:
        return installed_apps()
    if command == "pc help":
        return ("Read-only PC commands: pc status; show disk space; show running processes; show installed apps. "
                "Safe local open actions: open calculator; open notepad; open file explorer; open task manager; "
                "open settings; open Chrome; open VS Code; open Downloads/Documents/Desktop/Projects; open Xojo or the Simmu project. "
                "No shell commands, file edits, deletes, or system changes are available.")
    return None
