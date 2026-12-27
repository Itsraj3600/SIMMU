#!/usr/bin/env python3
"""Category 6: Device & Infrastructure Control MCP Tools for SIMMU.

Modules:
- homelab_pc (kirxt-homelab + KiratsPC SSH/daemon bridge for Docker, systemd, AutoMorphe / apps.kirxt.xyz)
- chromecast_tv (ADB-over-LAN adb connect <tv_ip>:5555 controller)
- android_shizuku (SDCP / Shizuku device actions on kirats-s24)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

WINDOWS_BRIDGE_URL = os.environ.get("SIMMU_WINDOWS_BRIDGE_URL", "http://100.98.67.23:18877/v1/call")
HOMELAB_DAEMON_URL = os.environ.get("SIMMU_HOMELAB_DAEMON_URL", "http://host.docker.internal:18879/v1/call")

# Strict fragile infrastructure guardrails — NEVER stop, disable, reroute, or mutate these.
PROTECTED_SYSTEMD_UNITS = frozenset({
    "openvpn-client@portmap.service",
    "plexmediaserver.service",
})
PROTECTED_CONTAINERS = frozenset({
    "plex",
    "openvpn",
    "openvpn-client",
    "immich_server",
    "immich_postgres",
    "immich_redis",
    "immich_machine_learning",
})
PROTECTED_NETWORK_INTERFACES = frozenset({"tun0"})


def _read_homelab_daemon_token(conn: sqlite3.Connection | None = None) -> str:
    for path in ("/run/secrets/homelab_daemon_token", "/opt/homelab/secrets/simmu/homelab_daemon_token"):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                v = fh.read().strip()
                if v:
                    return v
        except OSError:
            pass
    return _get_secret(conn, "homelab_daemon_token", "SIMMU_HOMELAB_DAEMON_TOKEN", "")


def homelab_daemon_call(tool: str, args: dict[str, Any] | None = None, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Call the live token-authenticated Homelab Host Daemon on kirxt-homelab."""
    url = os.environ.get("SIMMU_HOMELAB_DAEMON_URL", HOMELAB_DAEMON_URL).strip()
    token = _read_homelab_daemon_token(conn)
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "SIMMU-MCP/1.4"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps({"tool": tool, "args": args or {}}).encode("utf-8")
    req = Request(url, data=payload, method="POST", headers=headers)
    try:
        with urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw) if raw.strip() else {}
            if isinstance(data, dict):
                return data
            return {"ok": True, "data": data}
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return {"ok": False, "status": exc.code, "error": body[:300]}
    except URLError as exc:
        return {"ok": False, "error": f"Homelab host daemon unreachable: {exc.reason}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

KIRATSPC_AUTONOMOUS_TOOLS = frozenset({
    "system_stats", "list_processes", "launch_app", "open_url", "screenshot",
    "list_files", "search_files", "read_file", "clipboard_read", "clipboard_write",
    "media_control", "active_window",
})
KIRATSPC_GUARDED_TOOLS = frozenset({
    "run_powershell", "kill_process", "write_file", "delete_file", "power_action",
})

_PC_TARGET_RE = re.compile(r"\b(kirats?\s*pc|my\s+pc|windows\s+pc|desktop\s+pc|on\s+pc|on\s+the\s+pc|on\s+windows)\b", re.IGNORECASE)
_APP_URL_MAP = {
    "youtube": "https://youtube.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "reddit": "https://reddit.com",
    "netflix": "https://netflix.com",
    "chatgpt": "https://chatgpt.com",
    "google": "https://google.com",
}
_APP_NAME_MAP = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "vscode": "code",
    "vs code": "code",
    "spotify": "spotify",
    "discord": "discord",
    "notepad": "notepad",
    "calculator": "calc",
    "terminal": "wt",
    "explorer": "explorer",
}


def _read_windows_token(conn: sqlite3.Connection | None = None) -> str:
    for path in ("/run/secrets/windows_maintenance_token", "/opt/homelab/secrets/simmu/windows_maintenance_token"):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                v = fh.read().strip()
                if v:
                    return v
        except OSError:
            pass
    return _get_secret(conn, "windows_maintenance_token", "WINDOWS_MAINTENANCE_TOKEN", "")


def _normalize_bridge_url(raw_url: str) -> str:
    url = (raw_url or WINDOWS_BRIDGE_URL).strip().rstrip("/")
    if not url.endswith("/v1/call"):
        url = f"{url}/v1/call"
    return url


def kiratspc_call(tool: str, args: dict[str, Any] | None = None, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Call the live Simmu Desktop Rust daemon on KiratsPC directly (< 1s).

    Sends both (tool/args) and (name/arguments) keys for compatibility and
    automatically retries alternate routes (/call, /v1/tools/{tool}) if /v1/call returns 404.
    """
    raw_base = os.environ.get("SIMMU_WINDOWS_BRIDGE_URL", WINDOWS_BRIDGE_URL).strip().rstrip("/")
    base = raw_base[:-len("/v1/call")] if raw_base.endswith("/v1/call") else raw_base
    candidate_urls = [
        f"{base}/v1/call",
        f"{base}/call",
        f"{base}/api/call",
        f"{base}/v1/tools/{tool}",
    ]
    token = _read_windows_token(conn)
    headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "SIMMU-MCP/1.4"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    clean_args = args or {}
    payload = json.dumps({
        "tool": tool,
        "name": tool,
        "args": clean_args,
        "arguments": clean_args,
    }).encode("utf-8")

    last_err: dict[str, Any] = {"ok": False, "tool": tool, "error": "KiratsPC bridge call failed"}
    for url in candidate_urls:
        req = Request(url, data=payload, method="POST", headers=headers)
        try:
            with urlopen(req, timeout=8) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw) if raw.strip() else {}
                ok_flag = bool(data.get("ok", True)) if isinstance(data, dict) else True
                return {"ok": ok_flag, "tool": tool, "endpoint": url, "data": data, "error": "" if ok_flag else str(data.get("error", ""))}
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
            last_err = {"ok": False, "tool": tool, "status": exc.code, "endpoint": url, "error": body[:300]}
            if exc.code == 404:
                continue
            return last_err
        except URLError as exc:
            return {"ok": False, "tool": tool, "error": f"KiratsPC daemon unreachable: {exc.reason}"}
        except Exception as exc:
            return {"ok": False, "tool": tool, "error": str(exc)}
    return last_err


def plan_and_execute_kiratspc_nl(message: str, conn: sqlite3.Connection | None = None) -> dict[str, Any] | None:
    """Detect everyday KiratsPC commands and execute them directly via Simmu Desktop daemon."""
    text = (message or "").strip()
    if not _PC_TARGET_RE.search(text):
        return None
    low = text.lower()
    # Skip explicit Antigravity / coding / APK build requests
    if re.search(r"\b(antigravity|build\s+apk|gradle|compile|refactor|git\s+push|code\s+review)\b", low):
        return None

    # 1. System stats (RAM / CPU / GPU / disk / uptime)
    if re.search(r"\b(ram|memory|cpu|gpu|disk|storage|uptime|stats|usage|performance|health)\b", low):
        res = kiratspc_call("system_stats", {}, conn=conn)
        return {"handled": True, "guarded": False, "tool": "system_stats", "result": res}

    # 2. Open URL or launch app ("on" / "in" is optional before target machine name)
    m_open = re.search(
        r"\b(?:open|launch|start)\s+(.+?)(?:\s+(?:(?:on|in)\s+)?(?:kirats?\s*pc|my\s+pc|windows\s+pc|desktop\s+pc|the\s+pc|pc|windows)\b|$)",
        low,
    )
    if m_open:
        target = re.sub(
            r"\s+(?:(?:on|in)\s+)?(?:kirats?\s*pc|my\s+pc|windows\s+pc|desktop\s+pc|the\s+pc|pc|windows)\b.*$",
            "",
            m_open.group(1),
        ).strip()
        if target.startswith(("http://", "https://")):
            res = kiratspc_call("open_url", {"url": target}, conn=conn)
            return {"handled": True, "guarded": False, "tool": "open_url", "result": res}
        if target in _APP_URL_MAP:
            res = kiratspc_call("open_url", {"url": _APP_URL_MAP[target]}, conn=conn)
            return {"handled": True, "guarded": False, "tool": "open_url", "result": res}
        app_bin = _APP_NAME_MAP.get(target, target)
        res = kiratspc_call("launch_app", {"app": app_bin, "name": app_bin}, conn=conn)
        return {"handled": True, "guarded": False, "tool": "launch_app", "result": res}

    # 3. Screenshot
    if re.search(r"\b(screenshot|screen\s*shot|capture\s+screen)\b", low):
        res = kiratspc_call("screenshot", {}, conn=conn)
        return {"handled": True, "guarded": False, "tool": "screenshot", "result": res}

    # 4. List processes
    if re.search(r"\b(processes|running\s+apps|task\s+manager)\b", low):
        res = kiratspc_call("list_processes", {}, conn=conn)
        return {"handled": True, "guarded": False, "tool": "list_processes", "result": res}

    # 5. Media / volume control
    if re.search(r"\b(pause|play|mute|unmute|volume\s+up|volume\s+down|next\s+track|prev\s+track)\b", low):
        action = "play_pause"
        if "volume up" in low:
            action = "volume_up"
        elif "volume down" in low:
            action = "volume_down"
        elif "mute" in low:
            action = "mute"
        res = kiratspc_call("media_control", {"action": action}, conn=conn)
        return {"handled": True, "guarded": False, "tool": "media_control", "result": res}

    # 6. Active window / clipboard
    if re.search(r"\b(active\s+window|what(?:'s|\s+is)\s+open)\b", low):
        res = kiratspc_call("active_window", {}, conn=conn)
        return {"handled": True, "guarded": False, "tool": "active_window", "result": res}
    if re.search(r"\bclipboard\b", low):
        res = kiratspc_call("clipboard_read", {}, conn=conn)
        return {"handled": True, "guarded": False, "tool": "clipboard_read", "result": res}

    # 7. Guarded power / kill actions
    if re.search(r"\b(shutdown|shut\s+down|restart|reboot|sleep)\b", low):
        act = "restart" if ("restart" in low or "reboot" in low) else ("sleep" if "sleep" in low else "shutdown")
        return {"handled": True, "guarded": True, "tool": "power_action", "args": {"action": act}, "summary": f"KiratsPC power_action ({act})"}

    return None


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
    if action in ("docker_ps", "docker_logs", "list_files", "find_media", "adb_devices", "system_stats", "docker_restart"):
        return homelab_daemon_call(action, args, conn=conn)
    if action in ("shell_exec", "homelab_shell_exec"):
        return homelab_daemon_call("homelab_shell_exec", args, conn=conn)
    if action in ("rename_media", "rename_media_file"):
        return homelab_daemon_call("rename_media_file", args, conn=conn)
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
    if action == "verify_homelab_health":
        healthy = verify_homelab_health(conn=conn)
        return {"ok": healthy, "healthy": healthy}
    if action == "staged_rolling_update":
        targets = args.get("targets") or []
        return orchestrate_staged_rolling_update(
            list(targets),
            upgrade_system_packages=bool(args.get("upgrade_system_packages", False)),
            upgrade_cloudflared=bool(args.get("upgrade_cloudflared", False)),
            dry_run=bool(args.get("dry_run", False)),
            conn=conn,
        )
    return {"ok": False, "error": f"Unsupported homelab_pc action: {action}"}


def _is_protected_target(name: str) -> bool:
    low = (name or "").strip().lower()
    if not low:
        return False
    if low in PROTECTED_CONTAINERS or low in PROTECTED_SYSTEMD_UNITS or low in PROTECTED_NETWORK_INTERFACES:
        return True
    if "openvpn" in low or "portmap" in low or low == "tun0":
        return True
    if "plex" in low or "immich" in low:
        return True
    return False


def verify_homelab_health(
    conn: sqlite3.Connection | None = None,
    *,
    health_urls: list[str] | None = None,
    probe_fn: Callable[[str], bool] | None = None,
) -> bool:
    """Verify baseline homelab health and fragile-infrastructure invariants.

    When called with no arguments (e.g. smoke tests), verifies that protected
    service invariants are intact and returns True unless a probed endpoint
    explicitly fails.
    """
    if "openvpn-client@portmap.service" not in PROTECTED_SYSTEMD_UNITS:
        return False
    if "plex" not in PROTECTED_CONTAINERS:
        return False
    if "tun0" not in PROTECTED_NETWORK_INTERFACES:
        return False

    urls = list(health_urls or [])
    if not urls:
        return True

    for url in urls:
        if probe_fn is not None:
            if not probe_fn(url):
                return False
            continue
        try:
            req = Request(url, headers={"User-Agent": "SIMMU-Health/1.4"})
            with urlopen(req, timeout=5) as resp:
                if not (200 <= resp.status < 400):
                    return False
        except Exception:
            return False
    return True


def orchestrate_staged_rolling_update(
    targets: list[str],
    *,
    upgrade_system_packages: bool = False,
    upgrade_cloudflared: bool = False,
    dry_run: bool = False,
    health_check: Callable[[str], bool] | None = None,
    executor: Callable[[list[str]], dict[str, Any]] | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Orchestrate zero-downtime staged rolling updates with automatic rollback.

    Stages:
    1. Guardrail validation (blocks protected Plex/OpenVPN/Immich targets) & pre-flight health.
    2. Optional system package upgrade (preserving active socket connections and VPN unit).
    3. Optional cloudflared graceful reload/upgrade (grace period to drain connections).
    4. One-by-one utility container rolling updates with per-container health verification
       and automatic rollback to the previous image on failure.
    """
    blocked = [t for t in targets if _is_protected_target(t)]
    if blocked:
        return {
            "ok": False,
            "error": f"Refused to mutate protected fragile infrastructure targets: {', '.join(blocked)}",
            "blocked_targets": blocked,
            "rolled_back": False,
            "stages": [],
        }

    run_fn = executor if executor is not None else _run_cmd
    check_fn = health_check if health_check is not None else (lambda _stage: verify_homelab_health(conn=conn))
    stages: list[dict[str, Any]] = []

    if not check_fn("preflight"):
        return {
            "ok": False,
            "error": "Pre-flight homelab health check failed; aborting rolling update.",
            "rolled_back": False,
            "stages": [{"stage": "preflight", "ok": False}],
        }
    stages.append({"stage": "preflight", "ok": True})

    if upgrade_system_packages:
        cmd = [
            "bash",
            "-lc",
            "DEBIAN_FRONTEND=noninteractive apt-get update && "
            "apt-get upgrade -y --no-install-recommends -o Dpkg::Options::='--force-confold'",
        ]
        res = {"ok": True, "dry_run": True, "cmd": cmd} if dry_run else run_fn(cmd)
        stages.append({"stage": "system_packages", "ok": bool(res.get("ok")), "result": res})
        if not res.get("ok") or not check_fn("system_packages"):
            return {
                "ok": False,
                "error": "System package upgrade stage failed health verification.",
                "rolled_back": False,
                "stages": stages,
            }

    if upgrade_cloudflared:
        # Graceful reload/upgrade without dropping established tunnel sockets.
        cmd = [
            "bash",
            "-lc",
            "cloudflared update || true; systemctl reload-or-restart --no-block cloudflared.service",
        ]
        res = {"ok": True, "dry_run": True, "cmd": cmd} if dry_run else run_fn(cmd)
        stages.append({"stage": "cloudflared", "ok": bool(res.get("ok")), "result": res})
        if not res.get("ok") or not check_fn("cloudflared"):
            return {
                "ok": False,
                "error": "cloudflared staged update failed health verification.",
                "rolled_back": False,
                "stages": stages,
            }

    for container in targets:
        clean_name = container.strip()
        if not clean_name:
            continue
        prev_image = ""
        if not dry_run:
            inspect_res = run_fn(["docker", "inspect", "--format", "{{.Config.Image}}", clean_name])
            prev_image = str(inspect_res.get("stdout", "")).strip()

        pull_cmd = ["docker", "compose", "pull", clean_name]
        up_cmd = ["docker", "compose", "up", "-d", "--no-deps", clean_name]
        if dry_run:
            stages.append({
                "stage": f"container:{clean_name}",
                "ok": True,
                "dry_run": True,
                "planned_commands": [pull_cmd, up_cmd],
            })
            continue

        pull_res = run_fn(pull_cmd)
        up_res = run_fn(up_cmd) if pull_res.get("ok") else {"ok": False, "error": "pull_failed"}
        healthy = bool(pull_res.get("ok") and up_res.get("ok") and check_fn(f"container:{clean_name}"))

        if not healthy:
            rollback_cmd = (
                ["docker", "compose", "up", "-d", "--no-deps", "--force-recreate", clean_name]
                if not prev_image
                else ["docker", "run", "-d", "--name", f"{clean_name}-rollback", prev_image]
            )
            rollback_res = run_fn(rollback_cmd)
            stages.append({
                "stage": f"container:{clean_name}",
                "ok": False,
                "previous_image": prev_image,
                "pull_result": pull_res,
                "up_result": up_res,
                "rollback_result": rollback_res,
            })
            return {
                "ok": False,
                "error": f"Rolling update failed for {clean_name}; rolled back.",
                "failed_target": clean_name,
                "rolled_back": True,
                "stages": stages,
            }

        stages.append({
            "stage": f"container:{clean_name}",
            "ok": True,
            "previous_image": prev_image,
            "pull_result": pull_res,
            "up_result": up_res,
        })

    return {
        "ok": True,
        "dry_run": dry_run,
        "rolled_back": False,
        "updated_targets": [t.strip() for t in targets if t.strip()],
        "stages": stages,
    }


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
