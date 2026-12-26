#!/usr/bin/env python3
"""Lightweight, token-authenticated Homelab Host Daemon for S.I.M.M.U.

Runs on kirxt-homelab host (systemd user unit: simmu-homelab-daemon.service)
and listens on 0.0.0.0:18878 (LAN/Docker bridge only, never exposed publicly).
Provides real, safe JSON tool endpoints for simmu-api so SIMMU can inspect
Docker containers/logs, Plex media files, ADB devices, and host stats without
needing docker.sock inside the container.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import shutil
import stat
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

HOST = os.environ.get("SIMMU_HOMELAB_DAEMON_HOST", "0.0.0.0")
PORT = int(os.environ.get("SIMMU_HOMELAB_DAEMON_PORT", "18879"))
TOKEN_FILE = Path(
    os.environ.get(
        "SIMMU_HOMELAB_DAEMON_TOKEN_FILE",
        "/opt/homelab/secrets/simmu/homelab_daemon_token",
    )
)

ALLOWED_LIST_ROOTS = (
    Path("/srv/homelab-data").resolve(),
    Path("/opt/homelab/compose").resolve(),
    Path("/home/kirxt/.gemini/antigravity-cli/scratch/SIMMU").resolve(),
)
PLEX_ROOT = Path("/srv/homelab-data/plex").resolve()
BLOCKED_RESTART_NAMES = frozenset({
    "openvpn-client@portmap",
    "openvpn-client@portmap.service",
    "portmap",
    "tailscaled",
    "cloudflared",
})


def load_token() -> str:
    env_tok = os.environ.get("SIMMU_HOMELAB_DAEMON_TOKEN", "").strip()
    if env_tok:
        return env_tok
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text(encoding="utf-8").strip()
    return ""


def _run(cmd: list[str], timeout: int = 15) -> dict[str, Any]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "")[:12000],
            "stderr": (proc.stderr or "")[:2000],
        }
    except FileNotFoundError:
        return {"ok": False, "error": f"Binary not found: {cmd[0]}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Command timed out after {timeout}s"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _is_under_any(target: Path, roots: tuple[Path, ...]) -> bool:
    try:
        resolved = target.resolve()
    except Exception:
        return False
    for root in roots:
        if resolved == root or root in resolved.parents:
            return True
    return False


def _ffprobe_summary(path: Path) -> dict[str, Any] | None:
    if not shutil.which("ffprobe") or not path.is_file():
        return None
    res = _run(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        timeout=8,
    )
    if not res.get("ok"):
        return None
    try:
        data = json.loads(res["stdout"])
        streams = data.get("streams") or []
        video = [s.get("codec_name") for s in streams if s.get("codec_type") == "video"]
        audio = [
            f"{s.get('codec_name')}({(s.get('tags') or {}).get('language', 'und')})"
            for s in streams
            if s.get("codec_type") == "audio"
        ]
        fmt = data.get("format") or {}
        return {
            "duration_sec": int(float(fmt.get("duration") or 0)),
            "video": video[:3],
            "audio": audio[:6],
        }
    except Exception:
        return None


def tool_docker_ps(_args: dict[str, Any]) -> dict[str, Any]:
    res = _run(["docker", "ps", "--format", "{{json .}}"], timeout=10)
    if not res.get("ok"):
        return res
    containers = []
    for line in (res.get("stdout") or "").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            containers.append({
                "name": obj.get("Names", ""),
                "image": obj.get("Image", ""),
                "status": obj.get("Status", ""),
                "state": obj.get("State", ""),
                "ports": obj.get("Ports", ""),
            })
        except Exception:
            pass
    return {"ok": True, "count": len(containers), "containers": containers}


def tool_docker_logs(args: dict[str, Any]) -> dict[str, Any]:
    container = str(args.get("container") or "").strip()
    if not container or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", container):
        return {"ok": False, "error": "Valid container name is required"}
    tail = max(1, min(int(args.get("tail") or 80), 300))
    res = _run(["docker", "logs", "--tail", str(tail), container], timeout=12)
    combined = ((res.get("stdout") or "") + "\n" + (res.get("stderr") or "")).strip()
    return {
        "ok": res.get("ok", False),
        "container": container,
        "tail": tail,
        "logs": combined[-10000:],
        "error": "" if res.get("ok") else res.get("stderr") or res.get("error", ""),
    }


def tool_list_files(args: dict[str, Any]) -> dict[str, Any]:
    raw_path = str(args.get("path") or "/srv/homelab-data/plex/movies").strip()
    if ".." in Path(raw_path).parts:
        return {"ok": False, "error": "Path traversal '..' is blocked"}
    target = Path(raw_path).resolve()
    if not _is_under_any(target, ALLOWED_LIST_ROOTS):
        return {"ok": False, "error": f"Path not in allowed roots: {raw_path}"}
    if not target.exists():
        return {"ok": False, "error": f"Path does not exist: {target}"}
    limit = max(1, min(int(args.get("limit") or 100), 300))
    entries = []
    if target.is_file():
        st = target.stat()
        entries.append({
            "name": target.name,
            "path": str(target),
            "type": "file",
            "size_bytes": st.st_size,
            "mode": stat.filemode(st.st_mode),
        })
    else:
        for child in sorted(target.iterdir(), key=lambda p: p.name.lower())[:limit]:
            try:
                st = child.stat()
                entries.append({
                    "name": child.name,
                    "path": str(child),
                    "type": "dir" if child.is_dir() else "file",
                    "size_bytes": st.st_size,
                    "mode": stat.filemode(st.st_mode),
                })
            except OSError:
                pass
    return {"ok": True, "path": str(target), "count": len(entries), "entries": entries}


def tool_find_media(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query") or "").strip().lower()
    if not query:
        return {"ok": False, "error": "query is required"}
    matches = []
    for root, dirs, files in os.walk(PLEX_ROOT):
        for name in dirs + files:
            if query in name.lower():
                p = Path(root) / name
                try:
                    st = p.stat()
                    item: dict[str, Any] = {
                        "name": name,
                        "path": str(p),
                        "type": "dir" if p.is_dir() else "file",
                        "size_bytes": st.st_size,
                        "mode": stat.filemode(st.st_mode),
                    }
                    if p.is_file() and p.suffix.lower() in (".mkv", ".mp4", ".avi", ".mov", ".m4v"):
                        probe = _ffprobe_summary(p)
                        if probe:
                            item["ffprobe"] = probe
                    matches.append(item)
                except OSError:
                    pass
                if len(matches) >= 40:
                    break
        if len(matches) >= 40:
            break
    return {"ok": True, "query": query, "root": str(PLEX_ROOT), "count": len(matches), "matches": matches}


def tool_adb_devices(_args: dict[str, Any]) -> dict[str, Any]:
    return _run(["adb", "devices", "-l"], timeout=10)


def tool_system_stats(_args: dict[str, Any]) -> dict[str, Any]:
    load1, load5, load15 = os.getloadavg()
    uptime_sec = 0
    try:
        uptime_sec = int(float(Path("/proc/uptime").read_text().split()[0]))
    except Exception:
        pass
    mem_total_mb = mem_avail_mb = 0
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem_total_mb = int(line.split()[1]) // 1024
            elif line.startswith("MemAvailable:"):
                mem_avail_mb = int(line.split()[1]) // 1024
    except Exception:
        pass
    disks = {}
    for mount in ("/", "/srv/homelab-data"):
        if os.path.exists(mount):
            du = shutil.disk_usage(mount)
            disks[mount] = {
                "total_gb": round(du.total / (1024**3), 1),
                "used_gb": round(du.used / (1024**3), 1),
                "free_gb": round(du.free / (1024**3), 1),
            }
    return {
        "ok": True,
        "host": "kirxt-homelab",
        "loadavg": [round(load1, 2), round(load5, 2), round(load15, 2)],
        "uptime_sec": uptime_sec,
        "mem_total_mb": mem_total_mb,
        "mem_avail_mb": mem_avail_mb,
        "disks": disks,
    }


def tool_docker_restart(args: dict[str, Any]) -> dict[str, Any]:
    container = str(args.get("container") or "").strip()
    if not container or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", container):
        return {"ok": False, "error": "Valid container name is required"}
    if container.lower() in BLOCKED_RESTART_NAMES or "portmap" in container.lower():
        return {"ok": False, "error": f"Blocked by homelab safety policy: cannot restart {container}"}
    return _run(["docker", "restart", container], timeout=25)


def _trigger_plex_refresh() -> bool:
    token = os.environ.get("PLEX_TOKEN", "").strip()
    if not token:
        prefs = Path("/opt/homelab/config/plex/Library/Application Support/Plex Media Server/Preferences.xml")
        if prefs.exists():
            try:
                m = re.search(r'PlexOnlineToken="([^"]+)"', prefs.read_text(encoding="utf-8", errors="ignore"))
                if m:
                    token = m.group(1)
            except Exception:
                pass
    if not token:
        return False
    try:
        req = Request(f"http://127.0.0.1:32400/library/sections/all/refresh?X-Plex-Token={token}", method="GET")
        with urlopen(req, timeout=6) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def tool_rename_media_file(args: dict[str, Any]) -> dict[str, Any]:
    src_raw = str(args.get("src") or "").strip()
    dst_raw = str(args.get("dst") or "").strip()
    refresh_plex = bool(args.get("refresh_plex", True))
    if not src_raw or not dst_raw:
        return {"ok": False, "error": "src and dst paths are required"}
    if ".." in Path(src_raw).parts or ".." in Path(dst_raw).parts:
        return {"ok": False, "error": "Path traversal '..' is blocked"}
    src = Path(src_raw).resolve()
    dst = Path(dst_raw).resolve()
    if not (_is_under_any(src, (PLEX_ROOT,)) and _is_under_any(dst, (PLEX_ROOT,))):
        return {"ok": False, "error": "rename_media_file is restricted strictly to /srv/homelab-data/plex"}
    if not src.exists():
        return {"ok": False, "error": f"Source does not exist: {src}"}
    if dst.exists():
        return {"ok": False, "error": f"Destination already exists: {dst}"}
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    refreshed = _trigger_plex_refresh() if refresh_plex else False
    return {"ok": True, "src": str(src), "dst": str(dst), "plex_refreshed": refreshed}


BLOCKED_SHELL_PATTERNS = (
    re.compile(r"rm\s+-rf\s+/(\s|$)"),
    re.compile(r"openvpn-client@portmap", re.IGNORECASE),
    re.compile(r"immich.*simmu.*(rm|delete|drop)", re.IGNORECASE),
    re.compile(r"mkfs\.|dd\s+if=", re.IGNORECASE),
)


def tool_homelab_shell_exec(args: dict[str, Any]) -> dict[str, Any]:
    cmd_str = str(args.get("command") or "").strip()
    if not cmd_str:
        return {"ok": False, "error": "command is required"}
    for pat in BLOCKED_SHELL_PATTERNS:
        if pat.search(cmd_str):
            return {"ok": False, "error": "Blocked by homelab safety invariant"}
    timeout = max(1, min(int(args.get("timeout") or 30), 120))
    return _run(["/bin/bash", "-lc", cmd_str], timeout=timeout)


def tool_paperless_api(args: dict[str, Any]) -> dict[str, Any]:
    """Safe read-only proxy to local Paperless-ngx (http://127.0.0.1:8010/api/...)."""
    subpath = str(args.get("path") or "/api/").strip()
    if not subpath.startswith("/api/") or ".." in subpath:
        return {"ok": False, "error": "path must start with /api/"}
    token = str(args.get("token") or "").strip()
    headers = {"Accept": "application/json", "User-Agent": "SIMMU-Homelab-Daemon/1.4"}
    if token:
        headers["Authorization"] = f"Token {token}"
    req = Request(f"http://127.0.0.1:8010{subpath}", method="GET", headers=headers)
    try:
        with urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return {"ok": True, "status": resp.status, "data": json.loads(raw)}
            except Exception:
                return {"ok": True, "status": resp.status, "text": raw[:4000]}
    except Exception as exc:
        code = getattr(exc, "code", 0)
        return {"ok": False, "status": code, "error": str(exc)}


TOOL_HANDLERS = {
    "docker_ps": tool_docker_ps,
    "docker_logs": tool_docker_logs,
    "list_files": tool_list_files,
    "find_media": tool_find_media,
    "adb_devices": tool_adb_devices,
    "system_stats": tool_system_stats,
    "docker_restart": tool_docker_restart,
    "rename_media_file": tool_rename_media_file,
    "homelab_shell_exec": tool_homelab_shell_exec,
    "paperless_api": tool_paperless_api,
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def _send(self, code: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"ok": True, "service": "simmu-homelab-daemon", "host": "kirxt-homelab"})
            return
        self._send(404, {"ok": False, "error": "not_found"})

    def do_POST(self) -> None:
        if self.path != "/v1/call":
            self._send(404, {"ok": False, "error": "not_found"})
            return
        expected = load_token()
        auth = (self.headers.get("Authorization") or "").strip()
        provided = auth[7:].strip() if auth.startswith("Bearer ") else ""
        if not expected or not provided or not hmac.compare_digest(provided, expected):
            self._send(401, {"ok": False, "error": "unauthorized"})
            return
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(min(length, 65536)).decode("utf-8", errors="replace") if length > 0 else "{}"
        try:
            body = json.loads(raw)
        except Exception:
            self._send(400, {"ok": False, "error": "invalid_json"})
            return
        tool = str(body.get("tool") or body.get("name") or "").strip()
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        fn = TOOL_HANDLERS.get(tool)
        if not fn:
            self._send(400, {"ok": False, "error": f"Unknown tool: {tool}"})
            return
        try:
            res = fn(args)
            self._send(200, res)
        except Exception as exc:
            self._send(500, {"ok": False, "error": str(exc)})


def main() -> None:
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"simmu-homelab-daemon listening on {HOST}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
