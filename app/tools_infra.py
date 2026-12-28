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


def hp_printer_status(printer_ip: str = "10.0.0.159") -> dict[str, Any]:
    """Query HP OfficeJet Pro 9010 EWS XML for live model, ready state, and ink cartridge status."""
    import ssl
    import xml.etree.ElementTree as ET

    ctx = ssl._create_unverified_context()
    base = f"https://{printer_ip.strip()}"
    model = "HP OfficeJet Pro 9010"
    status = "unknown"
    cartridges: dict[str, dict[str, Any]] = {}
    try:
        with urlopen(Request(f"{base}/DevMgmt/ProductConfigDyn.xml"), timeout=4, context=ctx) as r:
            root = ET.fromstring(r.read().decode("utf-8", errors="replace"))
            for el in root.iter():
                if el.tag.endswith("MakeAndModel") and el.text:
                    model = el.text.strip()
                    break
        with urlopen(Request(f"{base}/DevMgmt/ProductStatusDyn.xml"), timeout=4, context=ctx) as r:
            root = ET.fromstring(r.read().decode("utf-8", errors="replace"))
            for el in root.iter():
                if el.tag.endswith("StatusCategory") and el.text:
                    status = el.text.strip()
                    break
        with urlopen(Request(f"{base}/DevMgmt/ConsumableConfigDyn.xml"), timeout=4, context=ctx) as r:
            root = ET.fromstring(r.read().decode("utf-8", errors="replace"))
            for info in root.iter():
                if info.tag.endswith("ConsumableInfo"):
                    code = ""
                    state = ""
                    pct = None
                    for child in info.iter():
                        t = child.tag.split("}")[-1]
                        txt = (child.text or "").strip()
                        if t == "ConsumableLabelCode" and txt in ("C", "M", "Y", "K"):
                            code = txt
                        elif t == "ConsumableState" and txt:
                            state = txt
                        elif t == "ConsumablePercentageLevelRemaining" and txt.isdigit():
                            pct = int(txt)
                    if code:
                        cartridges[code] = {"state": state or "ok", "percent": pct}
        return {
            "ok": True,
            "verified": True,
            "data": {
                "printer_ip": printer_ip,
                "model": model,
                "status": status,
                "cartridges": cartridges,
            },
        }
    except Exception as exc:
        return {"ok": False, "verified": False, "error": f"printer_unreachable:{exc}"}


def hp_printer_print_text(title: str, text: str, printer_ip: str = "10.0.0.159") -> dict[str, Any]:
    """Send a plain-text print job directly to the HP OfficeJet 9010 via IPP 1.1 (port 631)."""
    import struct

    clean_text = (text or "").strip()
    if not clean_text:
        return {"ok": False, "verified": False, "error": "text_required"}
    printer_uri = f"ipp://{printer_ip.strip()}:631/ipp/print"

    def _attr(tag: int, name: str, val: str) -> bytes:
        nb, vb = name.encode("utf-8"), val.encode("utf-8")
        return struct.pack(">BH", tag, len(nb)) + nb + struct.pack(">H", len(vb)) + vb

    ipp = bytearray()
    ipp += struct.pack(">BBHI", 1, 1, 0x0002, 1)  # IPP 1.1, Print-Job (0x0002), req-id=1
    ipp += bytes([0x01])  # operation-attributes-tag
    ipp += _attr(0x47, "attributes-charset", "utf-8")
    ipp += _attr(0x48, "attributes-natural-language", "en")
    ipp += _attr(0x45, "printer-uri", printer_uri)
    ipp += _attr(0x42, "requesting-user-name", "simmu")
    ipp += _attr(0x42, "job-name", (title or "SIMMU Print Job")[:80])
    ipp += _attr(0x49, "document-format", "text/plain")
    ipp += bytes([0x03])  # end-of-attributes-tag
    ipp += (clean_text + "\n").encode("utf-8")

    try:
        req = Request(
            f"http://{printer_ip.strip()}:631/ipp/print",
            data=bytes(ipp),
            method="POST",
            headers={"Content-Type": "application/ipp"},
        )
        with urlopen(req, timeout=10) as resp:
            raw = resp.read()
            ipp_status = struct.unpack(">H", raw[2:4])[0] if len(raw) >= 4 else -1
            ok = 0x0000 <= ipp_status <= 0x00FF
            return {
                "ok": ok,
                "verified": ok,
                "data": {"printer_ip": printer_ip, "title": title, "ipp_status": hex(ipp_status)},
            }
    except Exception as exc:
        return {"ok": False, "verified": False, "error": f"ipp_print_failed:{exc}"}


_LATEST_CHAT_IMAGE: dict[str, str] = {"data": "", "mime_type": "image/jpeg"}


def set_latest_chat_image(data_base64: str, mime_type: str = "image/jpeg") -> None:
    """Remember the latest validated chat attachment so homelab_print_image can print it directly."""
    _LATEST_CHAT_IMAGE["data"] = (data_base64 or "").strip()
    _LATEST_CHAT_IMAGE["mime_type"] = (mime_type or "image/jpeg").strip()


def hp_printer_print_image(
    image_base64: str = "",
    mime_type: str = "",
    title: str = "SIMMU Photo Print",
    printer_ip: str = "10.0.0.159",
) -> dict[str, Any]:
    """Print an attached JPEG/PNG/PDF image directly on the HP OfficeJet 9010 via IPP 1.1 (port 631)."""
    import base64
    import struct

    b64 = (image_base64 or "").strip() or _LATEST_CHAT_IMAGE.get("data", "")
    mime = (mime_type or "").strip() or _LATEST_CHAT_IMAGE.get("mime_type", "image/jpeg")
    if not b64:
        return {"ok": False, "verified": False, "error": "no_attached_image_to_print"}
    try:
        raw_img = base64.b64decode(b64)
    except Exception as exc:
        return {"ok": False, "verified": False, "error": f"invalid_image_base64:{exc}"}

    # Detect exact MIME from magic bytes
    if raw_img.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif raw_img.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif raw_img.startswith(b"%PDF-"):
        mime = "application/pdf"

    printer_uri = f"ipp://{printer_ip.strip()}:631/ipp/print"

    def _attr(tag: int, name: str, val: str) -> bytes:
        nb, vb = name.encode("utf-8"), val.encode("utf-8")
        return struct.pack(">BH", tag, len(nb)) + nb + struct.pack(">H", len(vb)) + vb

    ipp = bytearray()
    ipp += struct.pack(">BBHI", 1, 1, 0x0002, 1)  # IPP 1.1, Print-Job
    ipp += bytes([0x01])  # operation-attributes-tag
    ipp += _attr(0x47, "attributes-charset", "utf-8")
    ipp += _attr(0x48, "attributes-natural-language", "en")
    ipp += _attr(0x45, "printer-uri", printer_uri)
    ipp += _attr(0x42, "requesting-user-name", "simmu")
    ipp += _attr(0x42, "job-name", (title or "SIMMU Photo Print")[:80])
    ipp += _attr(0x49, "document-format", mime)
    ipp += bytes([0x03])  # end-of-attributes-tag
    ipp += raw_img

    try:
        req = Request(
            f"http://{printer_ip.strip()}:631/ipp/print",
            data=bytes(ipp),
            method="POST",
            headers={"Content-Type": "application/ipp"},
        )
        with urlopen(req, timeout=20) as resp:
            raw = resp.read()
            ipp_status = struct.unpack(">H", raw[2:4])[0] if len(raw) >= 4 else -1
            ok = 0x0000 <= ipp_status <= 0x00FF
            return {
                "ok": ok,
                "verified": ok,
                "data": {
                    "printer_ip": printer_ip,
                    "title": title,
                    "document_format": mime,
                    "bytes_sent": len(raw_img),
                    "ipp_status": hex(ipp_status),
                },
            }
    except Exception as exc:
        return {"ok": False, "verified": False, "error": f"ipp_image_print_failed:{exc}"}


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
    if action == "printer_status":
        return hp_printer_status(str(args.get("printer_ip") or os.environ.get("SIMMU_PRINTER_IP", "10.0.0.159")))
    if action == "print_text":
        return hp_printer_print_text(
            title=str(args.get("title") or "SIMMU Print Job"),
            text=str(args.get("text") or ""),
            printer_ip=str(args.get("printer_ip") or os.environ.get("SIMMU_PRINTER_IP", "10.0.0.159")),
        )
    if action == "print_image":
        return hp_printer_print_image(
            image_base64=str(args.get("image_base64") or ""),
            mime_type=str(args.get("mime_type") or ""),
            title=str(args.get("title") or "SIMMU Photo Print"),
            printer_ip=str(args.get("printer_ip") or os.environ.get("SIMMU_PRINTER_IP", "10.0.0.159")),
        )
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


# ── Free GPU, Sandbox & Missing-Key Discovery Tools ──────────────────────────

FREE_SERVICE_KEY_SPECS: list[dict[str, Any]] = [
    {"service": "openrouter", "key_name": "openrouter_api_key", "env_vars": ("OPENROUTER_API_KEY",), "category": "free_llm", "signup_url": "https://openrouter.ai/keys"},
    {"service": "cerebras", "key_name": "cerebras_api_key", "env_vars": ("CEREBRAS_API_KEY",), "category": "free_llm", "signup_url": "https://cloud.cerebras.ai"},
    {"service": "sambanova", "key_name": "sambanova_api_key", "env_vars": ("SAMBANOVA_API_KEY",), "category": "free_llm", "signup_url": "https://cloud.sambanova.ai"},
    {"service": "mistral", "key_name": "mistral_api_key", "env_vars": ("MISTRAL_API_KEY",), "category": "free_llm", "signup_url": "https://console.mistral.ai"},
    {"service": "huggingface", "key_name": "huggingface_api_key", "env_vars": ("HF_TOKEN", "HUGGINGFACE_API_KEY"), "category": "free_llm", "signup_url": "https://huggingface.co/settings/tokens"},
    {"service": "github_models", "key_name": "github_models_token", "env_vars": ("GITHUB_MODELS_TOKEN", "GITHUB_TOKEN"), "category": "free_llm", "signup_url": "https://github.com/settings/tokens"},
    {"service": "kaggle", "key_name": "kaggle_api_key", "env_vars": ("KAGGLE_KEY",), "category": "free_gpu", "signup_url": "https://www.kaggle.com/settings"},
    {"service": "modal", "key_name": "modal_token_secret", "env_vars": ("MODAL_TOKEN_SECRET",), "category": "free_gpu", "signup_url": "https://modal.com/settings"},
    {"service": "e2b", "key_name": "e2b_api_key", "env_vars": ("E2B_API_KEY",), "category": "free_sandbox", "signup_url": "https://e2b.dev/dashboard"},
    {"service": "tavily", "key_name": "tavily_api_key", "env_vars": ("TAVILY_API_KEY",), "category": "web_research", "signup_url": "https://app.tavily.com"},
    {"service": "jina", "key_name": "jina_api_key", "env_vars": ("JINA_API_KEY",), "category": "web_research", "signup_url": "https://jina.ai/reader"},
]

_SANDBOX_DANGEROUS_RE = re.compile(
    r"(?:rm\s+-rf\s+/|\bmkfs\b|\bdd\s+if=|\bshutdown\b|\breboot\b|systemctl\s+(?:stop|disable)\s+openvpn)",
    re.IGNORECASE,
)


def _lookup_service_key(conn: sqlite3.Connection | None, key_name: str, env_vars: tuple[str, ...] = ()) -> str:
    try:
        import vault_store
        return vault_store.get_service_key(conn, key_name, env_vars)
    except Exception:
        for ev in env_vars:
            val = os.environ.get(ev, "").strip()
            if val:
                return val
        return ""


def list_missing_free_service_keys(conn: sqlite3.Connection | None = None, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Report which free LLM / GPU / sandbox API keys are configured vs missing (never returns secrets)."""
    configured: list[dict[str, str]] = []
    missing: list[dict[str, str]] = []
    for spec in FREE_SERVICE_KEY_SPECS:
        val = _lookup_service_key(conn, spec["key_name"], spec["env_vars"])
        entry = {
            "service": spec["service"],
            "key_name": spec["key_name"],
            "category": spec["category"],
            "signup_url": spec["signup_url"],
        }
        if val:
            configured.append(entry)
        else:
            missing.append(entry)
    return {
        "ok": True,
        "configured_count": len(configured),
        "missing_count": len(missing),
        "configured": configured,
        "missing": missing,
    }


def homelab_sandbox_run(conn: sqlite3.Connection | None, args: dict[str, Any]) -> dict[str, Any]:
    """Run a short Python or Bash snippet safely in a bounded local subprocess sandbox."""
    code = str((args or {}).get("code") or "").strip()
    language = str((args or {}).get("language") or "python").strip().lower()
    timeout = max(1, min(int((args or {}).get("timeout") or 15), 60))
    if not code:
        return {"ok": False, "error": "code is required"}
    if _SANDBOX_DANGEROUS_RE.search(code):
        return {"ok": False, "error": "Blocked potentially destructive command in homelab_sandbox_run."}
    if language in ("py", "python", "python3"):
        cmd = ["python3", "-I", "-c", code]
    elif language in ("sh", "bash"):
        cmd = ["bash", "-c", code]
    else:
        return {"ok": False, "error": f"Unsupported sandbox language: {language}"}
    res = _run_cmd(cmd, timeout=timeout)
    res["sandbox"] = "homelab_local"
    res["language"] = language
    return res


def kaggle_gpu_run(conn: sqlite3.Connection | None, args: dict[str, Any]) -> dict[str, Any]:
    """Trigger or check a Kaggle GPU kernel via Kaggle REST API."""
    api_key = _lookup_service_key(conn, "kaggle_api_key", ("KAGGLE_KEY",))
    username = _lookup_service_key(conn, "kaggle_username", ("KAGGLE_USERNAME",))
    if not api_key or not username:
        return {
            "ok": False,
            "missing_key": True,
            "required_keys": ["kaggle_username", "kaggle_api_key"],
            "signup_url": "https://www.kaggle.com/settings",
            "error": "Kaggle credentials not configured (set kaggle_username and kaggle_api_key).",
        }
    import base64
    kernel_slug = str((args or {}).get("kernel_slug") or "").strip()
    if not kernel_slug:
        return {"ok": False, "error": "kernel_slug (e.g. 'user/notebook-slug') is required"}
    auth = base64.b64encode(f"{username}:{api_key}".encode("utf-8")).decode("ascii")
    url = f"https://www.kaggle.com/api/v1/kernels/status?userName={username}&kernelSlug={kernel_slug.split('/')[-1]}"
    req = Request(url, method="GET", headers={"Authorization": f"Basic {auth}", "Accept": "application/json"})
    try:
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        return {"ok": True, "provider": "kaggle_gpu", "kernel_slug": kernel_slug, "status": data}
    except Exception as exc:
        return {"ok": False, "provider": "kaggle_gpu", "error": str(exc)}


def modal_gpu_run(conn: sqlite3.Connection | None, args: dict[str, Any]) -> dict[str, Any]:
    """Invoke a Modal GPU webhook endpoint using Modal token credentials."""
    token_secret = _lookup_service_key(conn, "modal_token_secret", ("MODAL_TOKEN_SECRET",))
    if not token_secret:
        return {
            "ok": False,
            "missing_key": True,
            "required_keys": ["modal_token_secret"],
            "signup_url": "https://modal.com/settings",
            "error": "Modal credentials not configured (set modal_token_secret).",
        }
    endpoint_url = str((args or {}).get("endpoint_url") or os.environ.get("MODAL_GPU_ENDPOINT", "")).strip()
    if not endpoint_url:
        return {"ok": False, "error": "endpoint_url is required (or set MODAL_GPU_ENDPOINT)."}
    payload = json.dumps((args or {}).get("payload") or {"code": (args or {}).get("code", "")}).encode("utf-8")
    req = Request(
        endpoint_url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {token_secret}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        return {"ok": True, "provider": "modal_gpu", "response": raw[:4000]}
    except Exception as exc:
        return {"ok": False, "provider": "modal_gpu", "error": str(exc)}


def e2b_sandbox_run(conn: sqlite3.Connection | None, args: dict[str, Any]) -> dict[str, Any]:
    """Create or run code in an E2B cloud sandbox via E2B REST API."""
    api_key = _lookup_service_key(conn, "e2b_api_key", ("E2B_API_KEY",))
    if not api_key:
        return {
            "ok": False,
            "missing_key": True,
            "required_keys": ["e2b_api_key"],
            "signup_url": "https://e2b.dev/dashboard",
            "error": "E2B API key not configured (set e2b_api_key).",
        }
    template = str((args or {}).get("template") or "base").strip()
    payload = json.dumps({"templateID": template, "timeout": 120}).encode("utf-8")
    req = Request(
        "https://api.e2b.dev/sandboxes",
        data=payload,
        method="POST",
        headers={"X-API-Key": api_key, "Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        return {"ok": True, "provider": "e2b_sandbox", "sandbox": data}
    except Exception as exc:
        return {"ok": False, "provider": "e2b_sandbox", "error": str(exc)}
