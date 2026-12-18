#!/usr/bin/env python3
"""Category 6: Device & Infrastructure Control MCP Tools for SIMMU.

Modules:
- homelab_pc (kirxt-homelab + KiratsPC SSH/daemon bridge for Docker, systemd, AutoMorphe / apps.kirxt.xyz)
- chromecast_tv (ADB-over-LAN adb connect <tv_ip>:5555 controller)
- android_shizuku (SDCP / Shizuku device actions on kirats-s24)
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen


def _get_secret(conn: sqlite3.Connection, key_name: str, env_var: str = "", default: str = "") -> str:
    if conn is not None:
        try:
            row = conn.execute(
                "SELECT secret_value FROM simmu_integrations WHERE key_name = ?",
                (key_name,),
            ).fetchone()
            if row and (row[0] or "").strip():
                return row[0].strip()
        except sqlite3.Error:
            pass
    if env_var:
        val = os.environ.get(env_var, "").strip()
        if val:
            return val
    return default


def _run_cmd(cmd: list[str], timeout: int = 10) -> dict[str, Any]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "")[:4000],
            "stderr": (proc.stderr or "")[:1000],
        }
    except FileNotFoundError:
        return {"ok": False, "error": f"Binary not found: {cmd[0]}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Command timed out after {timeout}s"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 1. Homelab & PC (kirxt-homelab + KiratsPC)
# ---------------------------------------------------------------------------
def homelab_pc_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    if action == "docker_ps":
        if not shutil.which("docker"):
            return {"ok": False, "error": "docker CLI not available on host"}
        return _run_cmd(["docker", "ps", "--format", "{{.Names}}\t{{.Status}}\t{{.Ports}}"])
    if action == "systemd_status":
        unit = str(args.get("unit", "")).strip()
        if not unit:
            return {"ok": False, "error": "unit is required"}
        return _run_cmd(["systemctl", "is-active", unit])
    if action == "apps_health":
        url = str(args.get("url") or _get_secret(conn, "apps_kirxt_url", "APPS_KIRXT_URL", "https://apps.kirxt.xyz"))
        try:
            req = Request(url, headers={"User-Agent": "SIMMU-MCP/1.3"})
            with urlopen(req, timeout=8) as resp:
                return {"ok": 200 <= resp.status < 400, "url": url, "status": resp.status}
        except URLError as exc:
            return {"ok": False, "url": url, "error": str(exc.reason)}
        except Exception as exc:
            return {"ok": False, "url": url, "error": str(exc)}
    if action == "docker_restart":
        container = str(args.get("container", "")).strip()
        if not container:
            return {"ok": False, "error": "container is required"}
        return _run_cmd(["docker", "restart", container], timeout=20)
    return {"ok": False, "error": f"Unsupported homelab_pc action: {action}"}


# ---------------------------------------------------------------------------
# 2. Chromecast / Android TV (ADB-over-LAN)
# ---------------------------------------------------------------------------
TV_KEYEVENTS = {
    "play_pause": "85",
    "volume_up": "24",
    "volume_down": "25",
    "mute": "164",
    "home": "3",
    "back": "4",
    "dpad_up": "19",
    "dpad_down": "20",
    "dpad_left": "21",
    "dpad_right": "22",
    "dpad_center": "23",
    "power": "26",
}


def chromecast_tv_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    tv_ip = str(args.get("tv_ip") or _get_secret(conn, "chromecast_tv_ip", "CHROMECAST_TV_IP")).strip()
    if not tv_ip:
        return {"ok": False, "error": "TV IP not configured (chromecast_tv_ip)."}
    if not shutil.which("adb"):
        return {"ok": False, "error": "adb binary not installed on host."}
    target = tv_ip if ":" in tv_ip else f"{tv_ip}:5555"
    _run_cmd(["adb", "connect", target], timeout=6)
    if action == "keyevent":
        key = TV_KEYEVENTS.get(str(args.get("key", "")).lower(), str(args.get("key", "")))
        return _run_cmd(["adb", "-s", target, "shell", "input", "keyevent", key])
    if action == "launch_app":
        pkg = str(args.get("package", "")).strip()
        if not pkg:
            return {"ok": False, "error": "package is required"}
        return _run_cmd(["adb", "-s", target, "shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"])
    if action == "cast_url":
        url = str(args.get("url", "")).strip()
        if not url:
            return {"ok": False, "error": "url is required"}
        return _run_cmd(["adb", "-s", target, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", url])
    if action == "reboot":
        return _run_cmd(["adb", "-s", target, "reboot"])
    return {"ok": False, "error": f"Unsupported chromecast_tv action: {action}"}
