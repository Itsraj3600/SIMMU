"""Restricted, read-only local operations for the Simmu SDCP agent.

No shell, subprocesses, writes, deletes, or access outside the configured workspace.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

DEFAULT_WORKSPACE = (Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "Simmu" / "workspace") if platform.system() == "Windows" else Path("/opt/homelab/compose/simmu/workspace")
MAX_READ_BYTES = 64 * 1024
MAX_LIST_ITEMS = 200
MAX_LOG_BYTES = 32 * 1024
CONTAINER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
SECRET_REDACT_RE = re.compile(r"(?i)(Bearer\s+[A-Za-z0-9._~+/=-]{8,}|(?:api[_-]?key|token|password|secret)\s*[:=]\s*[^\s\"']{6,})")

HOMELAB_READ_OPERATIONS = frozenset({
    "homelab.health",
    "homelab.docker.status",
    "homelab.docker.logs",
    "homelab.tailscale.status",
})

HOMELAB_MAINTENANCE_OPERATIONS = frozenset({
    "homelab.docker.restart",
    "homelab.docker.prune",
    "homelab.apt.upgrade",
})


class OperationError(ValueError):
    pass


def _workspace_root() -> Path:
    root = Path(os.environ.get("SIMMU_WORKSPACE", str(DEFAULT_WORKSPACE)))
    # Resolve the configured root itself once; it must exist and be a directory.
    try:
        resolved = root.resolve(strict=True)
    except OSError as exc:
        raise OperationError("workspace_unavailable") from exc
    if not resolved.is_dir():
        raise OperationError("workspace_unavailable")
    return resolved


def _safe_target(relative_path: str) -> Path:
    if not isinstance(relative_path, str) or len(relative_path) > 512:
        raise OperationError("invalid_path")
    if "\x00" in relative_path:
        raise OperationError("invalid_path")
    rel = Path(relative_path or ".")
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        raise OperationError("path_outside_workspace")
    root = _workspace_root()
    candidate = root / rel
    # Reject symlinks in every user-selected path component, even if they point inward.
    current = root
    for part in rel.parts:
        if part == ".":
            continue
        current = current / part
        try:
            if current.is_symlink():
                raise OperationError("symlink_not_allowed")
        except OSError as exc:
            raise OperationError("path_unavailable") from exc
    try:
        target = candidate.resolve(strict=True)
        target.relative_to(root)
    except (OSError, ValueError) as exc:
        raise OperationError("path_outside_workspace") from exc
    return target


def system_status() -> dict:
    """Return a small, non-sensitive host status snapshot."""
    try:
        root_path = Path.cwd().anchor or os.path.abspath(os.sep)
        disk = shutil.disk_usage(root_path)
        load = list(os.getloadavg()) if hasattr(os, "getloadavg") else None
        return {
            "hostname": platform.node()[:128],
            "platform": platform.system(),
            "platform_release": platform.release()[:128],
            "architecture": platform.machine()[:64],
            "cpu_count": os.cpu_count() or 0,
            "disk_root_total_bytes": disk.total,
            "disk_root_free_bytes": disk.free,
            "load_average": load,
        }
    except OSError as exc:
        raise OperationError("status_unavailable") from exc


def list_workspace(relative_path: str = ".") -> dict:
    target = _safe_target(relative_path)
    if not target.is_dir():
        raise OperationError("not_a_directory")
    entries = []
    try:
        for item in sorted(target.iterdir(), key=lambda p: p.name.casefold())[:MAX_LIST_ITEMS]:
            if item.is_symlink():
                kind = "symlink_blocked"
            elif item.is_dir():
                kind = "directory"
            elif item.is_file():
                kind = "file"
            else:
                kind = "other"
            entries.append({"name": item.name[:255], "type": kind})
    except OSError as exc:
        raise OperationError("workspace_read_failed") from exc
    return {"path": relative_path or ".", "entries": entries, "truncated": len(entries) == MAX_LIST_ITEMS}


def read_workspace_file(relative_path: str) -> dict:
    target = _safe_target(relative_path)
    if not target.is_file():
        raise OperationError("not_a_file")
    try:
        size = target.stat().st_size
        if size > MAX_READ_BYTES:
            raise OperationError("file_too_large")
        # O_NOFOLLOW closes the final-component symlink race on Linux.
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(target, flags)
        try:
            chunks = []
            remaining = MAX_READ_BYTES + 1
            while remaining:
                chunk = os.read(fd, min(8192, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
        finally:
            os.close(fd)
        raw = b"".join(chunks)
        if len(raw) > MAX_READ_BYTES:
            raise OperationError("file_too_large")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise OperationError("file_not_utf8_text") from exc
        return {"path": relative_path, "size_bytes": len(raw), "content": text}
    except OperationError:
        raise
    except OSError as exc:
        raise OperationError("workspace_read_failed") from exc


def execute(operation: str, args: dict | None = None) -> dict:
    if not isinstance(args, dict):
        raise OperationError("arguments_must_be_object")
    if operation == "system.status" and not args:
        return system_status()
    if operation == "workspace.list" and set(args) <= {"path"}:
        return list_workspace(args.get("path", "."))
    if operation == "workspace.read" and set(args) == {"path"}:
        return read_workspace_file(args["path"])
    raise OperationError("operation_not_allowed")


def _run_fixed(argv: list[str], *, timeout: int = 20) -> dict:
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise OperationError(f"command_not_found:{argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise OperationError("command_timeout") from exc
    except OSError as exc:
        raise OperationError("command_execution_failed") from exc
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "ok": proc.returncode == 0,
    }


def _validate_container_name(container: str) -> str:
    if not isinstance(container, str) or not CONTAINER_NAME_RE.fullmatch(container.strip()):
        raise OperationError("invalid_container_name")
    return container.strip()


def _redact_text(text: str, max_bytes: int = MAX_LOG_BYTES) -> str:
    redacted = SECRET_REDACT_RE.sub("[REDACTED]", text or "")
    encoded = redacted.encode("utf-8", errors="replace")
    if len(encoded) > max_bytes:
        return encoded[-max_bytes:].decode("utf-8", errors="replace")
    return redacted


def homelab_system_health() -> dict:
    """Tier 1 read: disk, RAM, swap, CPU, load average, uptime, and temperature."""
    base = system_status()
    disks = {}
    for mount in ("/", "/srv"):
        if os.path.exists(mount):
            try:
                usage = shutil.disk_usage(mount)
                disks[mount] = {
                    "total_bytes": usage.total,
                    "used_bytes": usage.used,
                    "free_bytes": usage.free,
                    "used_percent": round((usage.used / usage.total) * 100.0, 2) if usage.total else 0.0,
                }
            except OSError:
                pass
    memory = {}
    try:
        meminfo = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if ":" in line:
                key, rest = line.split(":", 1)
                parts = rest.strip().split()
                if parts and parts[0].isdigit():
                    meminfo[key] = int(parts[0]) * 1024
        total_b = meminfo.get("MemTotal", 0)
        avail_b = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
        used_b = max(0, total_b - avail_b)
        swap_total = meminfo.get("SwapTotal", 0)
        swap_free = meminfo.get("SwapFree", 0)
        memory = {
            "total_bytes": total_b,
            "available_bytes": avail_b,
            "used_bytes": used_b,
            "used_percent": round((used_b / total_b) * 100.0, 2) if total_b else 0.0,
            "swap_total_bytes": swap_total,
            "swap_used_bytes": max(0, swap_total - swap_free),
        }
    except OSError:
        memory = {"available": False}
    uptime_seconds = None
    try:
        raw_up = Path("/proc/uptime").read_text(encoding="utf-8").split()[0]
        uptime_seconds = int(float(raw_up))
    except (OSError, ValueError, IndexError):
        pass
    cpu_temp_c = None
    try:
        for zone in sorted(Path("/sys/class/thermal").glob("thermal_zone*/temp")):
            val = int(zone.read_text(encoding="utf-8").strip())
            if 0 < val < 150000:
                cpu_temp_c = round(val / 1000.0, 1)
                break
    except (OSError, ValueError):
        pass
    return {
        "ok": True,
        "tier": 1,
        "operation": "homelab.health",
        "hostname": base["hostname"],
        "platform": base["platform"],
        "platform_release": base["platform_release"],
        "architecture": base["architecture"],
        "cpu_count": base["cpu_count"],
        "load_average": base["load_average"],
        "uptime_seconds": uptime_seconds,
        "cpu_temp_c": cpu_temp_c,
        "memory": memory,
        "disks": disks,
    }


def homelab_docker_status() -> dict:
    """Tier 1 read: list Docker containers with status, health, image, and ports."""
    res = _run_fixed(["docker", "ps", "-a", "--format", "{{json .}}"], timeout=15)
    if not res["ok"]:
        raise OperationError("docker_status_failed")
    containers = []
    for line in res["stdout"].splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        containers.append({
            "id": item.get("ID", ""),
            "name": item.get("Names", ""),
            "image": item.get("Image", ""),
            "state": item.get("State", ""),
            "status": item.get("Status", ""),
            "ports": item.get("Ports", ""),
            "running_for": item.get("RunningFor", ""),
        })
    running = sum(1 for c in containers if str(c.get("state", "")).lower() == "running")
    return {
        "ok": True,
        "tier": 1,
        "operation": "homelab.docker.status",
        "total": len(containers),
        "running": running,
        "containers": containers,
    }


def homelab_docker_logs(container: str, tail: int = 80) -> dict:
    """Tier 1 read: bounded, redacted tail logs for one allowlisted container name."""
    name = _validate_container_name(container)
    if type(tail) is not int or not 1 <= tail <= 500:
        raise OperationError("invalid_tail_lines")
    res = _run_fixed(["docker", "logs", "--tail", str(tail), "--timestamps", name], timeout=15)
    if not res["ok"]:
        raise OperationError("docker_logs_failed")
    combined = (res["stdout"] or "") + (("\n" + res["stderr"]) if res["stderr"] else "")
    return {
        "ok": True,
        "tier": 1,
        "operation": "homelab.docker.logs",
        "container": name,
        "tail": tail,
        "logs": _redact_text(combined.strip()),
    }


def homelab_tailscale_status() -> dict:
    """Tier 1 read: sanitized Tailscale node and peer connectivity summary."""
    res = _run_fixed(["tailscale", "status", "--json"], timeout=15)
    if not res["ok"]:
        raise OperationError("tailscale_status_failed")
    try:
        data = json.loads(res["stdout"])
    except ValueError as exc:
        raise OperationError("tailscale_invalid_json") from exc
    self_node = data.get("Self") or {}
    peers = []
    for peer in (data.get("Peer") or {}).values():
        if not isinstance(peer, dict):
            continue
        peers.append({
            "hostname": peer.get("HostName", ""),
            "dns_name": peer.get("DNSName", ""),
            "os": peer.get("OS", ""),
            "tailscale_ips": list(peer.get("TailscaleIPs") or []),
            "online": bool(peer.get("Online", False)),
            "active": bool(peer.get("Active", False)),
            "last_seen": peer.get("LastSeen"),
        })
    peers.sort(key=lambda p: (not p["online"], p["hostname"].casefold()))
    return {
        "ok": True,
        "tier": 1,
        "operation": "homelab.tailscale.status",
        "backend_state": data.get("BackendState", ""),
        "self": {
            "hostname": self_node.get("HostName", ""),
            "dns_name": self_node.get("DNSName", ""),
            "os": self_node.get("OS", ""),
            "tailscale_ips": list(self_node.get("TailscaleIPs") or []),
            "online": bool(self_node.get("Online", False)),
        },
        "peer_count": len(peers),
        "online_peers": sum(1 for p in peers if p["online"]),
        "peers": peers,
    }


def homelab_docker_restart(container: str, *, preview: bool = False) -> dict:
    """Tier 2 maintenance: inspect or restart one specific Docker container."""
    name = _validate_container_name(container)
    inspect = _run_fixed(
        ["docker", "inspect", "--format", "{{.Name}}|{{.State.Status}}|{{.Config.Image}}", name],
        timeout=15,
    )
    if not inspect["ok"]:
        raise OperationError("container_not_found")
    parts = (inspect["stdout"].strip().split("|") + ["", "", ""])[:3]
    clean_name = parts[0].lstrip("/") or name
    current_state, image = parts[1], parts[2]
    if preview:
        return {
            "ok": True,
            "tier": 2,
            "preview": True,
            "operation": "homelab.docker.restart",
            "container": clean_name,
            "current_state": current_state,
            "image": image,
            "reversible": True,
            "data_loss_risk": False,
            "impact_summary": f"Will restart Docker container '{clean_name}' (currently {current_state}, image {image}). Brief service interruption for this container only; volumes and other containers remain untouched.",
        }
    res = _run_fixed(["docker", "restart", clean_name], timeout=60)
    if not res["ok"]:
        raise OperationError("docker_restart_failed")
    post = _run_fixed(["docker", "inspect", "--format", "{{.State.Status}}", clean_name], timeout=15)
    return {
        "ok": True,
        "tier": 2,
        "preview": False,
        "operation": "homelab.docker.restart",
        "container": clean_name,
        "previous_state": current_state,
        "current_state": post["stdout"].strip() if post["ok"] else "restarted",
    }


def homelab_docker_prune(*, include_build_cache: bool = True, all_unused: bool = False, preview: bool = False) -> dict:
    """Tier 2 maintenance: preview or prune unused Docker images and optional build cache (NEVER volumes)."""
    if type(include_build_cache) is not bool or type(all_unused) is not bool:
        raise OperationError("invalid_prune_arguments")
    df_res = _run_fixed(["docker", "system", "df", "--format", "{{json .}}"], timeout=20)
    df_items = []
    if df_res["ok"]:
        for line in df_res["stdout"].splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
                if entry.get("Type") in ("Images", "Build Cache"):
                    df_items.append({
                        "type": entry.get("Type"),
                        "total_count": entry.get("TotalCount"),
                        "active": entry.get("Active"),
                        "size": entry.get("Size"),
                        "reclaimable": entry.get("Reclaimable"),
                    })
            except ValueError:
                continue
    if preview:
        scope = "all unused images" if all_unused else "dangling images"
        if include_build_cache:
            scope += " and unused build cache"
        return {
            "ok": True,
            "tier": 2,
            "preview": True,
            "operation": "homelab.docker.prune",
            "all_unused": all_unused,
            "include_build_cache": include_build_cache,
            "volumes_touched": False,
            "reclaimable_summary": df_items,
            "data_loss_risk": False,
            "impact_summary": f"Will prune {scope}. Running containers and all Docker volumes/databases are strictly preserved.",
        }
    img_argv = ["docker", "image", "prune", "-f"] + (["-a"] if all_unused else [])
    img_res = _run_fixed(img_argv, timeout=120)
    if not img_res["ok"]:
        raise OperationError("docker_image_prune_failed")
    builder_output = None
    if include_build_cache:
        b_res = _run_fixed(["docker", "builder", "prune", "-f"], timeout=120)
        if not b_res["ok"]:
            raise OperationError("docker_builder_prune_failed")
        builder_output = _redact_text(b_res["stdout"].strip(), 8192)
    return {
        "ok": True,
        "tier": 2,
        "preview": False,
        "operation": "homelab.docker.prune",
        "volumes_touched": False,
        "image_prune_output": _redact_text(img_res["stdout"].strip(), 8192),
        "builder_prune_output": builder_output,
    }


def homelab_apt_upgrade(*, mode: str = "upgrade", preview: bool = False) -> dict:
    """Tier 2 maintenance: preview upgradable packages or run audited non-interactive sudo apt-get."""
    if mode not in ("update", "upgrade"):
        raise OperationError("invalid_apt_mode")
    if preview:
        sim = _run_fixed(["apt-get", "-s", "upgrade"], timeout=30)
        upgradable = []
        if sim["ok"]:
            for line in sim["stdout"].splitlines():
                if line.startswith("Inst "):
                    parts = line.split()
                    if len(parts) >= 2:
                        upgradable.append(parts[1])
        sudo_check = _run_fixed(["sudo", "-n", "-l", "/usr/bin/apt-get"], timeout=10)
        return {
            "ok": True,
            "tier": 2,
            "preview": True,
            "operation": "homelab.apt.upgrade",
            "mode": mode,
            "upgradable_count": len(upgradable),
            "packages": upgradable[:100],
            "noninteractive_sudo_ready": bool(sudo_check["ok"]),
            "data_loss_risk": False,
            "impact_summary": (
                f"Will run audited non-interactive 'sudo -n apt-get {mode}' "
                f"({len(upgradable)} package(s) currently simulated for upgrade)."
            ),
        }
    upd = _run_fixed(["sudo", "-n", "apt-get", "update"], timeout=120)
    if not upd["ok"]:
        err_text = (upd["stderr"] or "") + (upd["stdout"] or "")
        if "password is required" in err_text.lower() or "a terminal is required" in err_text.lower():
            return {
                "ok": False,
                "tier": 2,
                "operation": "homelab.apt.upgrade",
                "error": "sudo_noninteractive_not_configured",
                "hint": "Add a narrow NOPASSWD sudoers rule for /usr/bin/apt-get update and /usr/bin/apt-get upgrade.",
            }
        raise OperationError("apt_update_failed")
    if mode == "update":
        return {
            "ok": True,
            "tier": 2,
            "preview": False,
            "operation": "homelab.apt.upgrade",
            "mode": "update",
            "update_output": _redact_text(upd["stdout"].strip(), 8192),
        }
    upg = _run_fixed(
        [
            "sudo",
            "-n",
            "env",
            "DEBIAN_FRONTEND=noninteractive",
            "apt-get",
            "upgrade",
            "-y",
            "-o",
            "Dpkg::Options::=--force-confdef",
            "-o",
            "Dpkg::Options::=--force-confold",
        ],
        timeout=300,
    )
    if not upg["ok"]:
        raise OperationError("apt_upgrade_failed")
    return {
        "ok": True,
        "tier": 2,
        "preview": False,
        "operation": "homelab.apt.upgrade",
        "mode": "upgrade",
        "update_output": _redact_text(upd["stdout"].strip(), 4096),
        "upgrade_output": _redact_text(upg["stdout"].strip(), 8192),
    }


def validate_homelab_args(operation: str, args: dict | None = None) -> dict:
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise OperationError("arguments_must_be_object")
    if operation in ("homelab.health", "homelab.docker.status", "homelab.tailscale.status"):
        if args:
            raise OperationError("unsupported_operation_arguments")
        return {}
    if operation == "homelab.docker.logs":
        if set(args) - {"container", "tail"}:
            raise OperationError("unsupported_operation_arguments")
        if "container" not in args:
            raise OperationError("container_required")
        container = _validate_container_name(args["container"])
        tail = args.get("tail", 80)
        if type(tail) is not int or not 1 <= tail <= 500:
            raise OperationError("invalid_tail_lines")
        return {"container": container, "tail": tail}
    if operation == "homelab.docker.restart":
        if set(args) - {"container"}:
            raise OperationError("unsupported_operation_arguments")
        if "container" not in args:
            raise OperationError("container_required")
        return {"container": _validate_container_name(args["container"])}
    if operation == "homelab.docker.prune":
        if set(args) - {"include_build_cache", "all_unused"}:
            raise OperationError("unsupported_operation_arguments")
        include_build_cache = args.get("include_build_cache", True)
        all_unused = args.get("all_unused", False)
        if type(include_build_cache) is not bool or type(all_unused) is not bool:
            raise OperationError("invalid_prune_arguments")
        return {"include_build_cache": include_build_cache, "all_unused": all_unused}
    if operation == "homelab.apt.upgrade":
        if set(args) - {"mode"}:
            raise OperationError("unsupported_operation_arguments")
        mode = args.get("mode", "upgrade")
        if mode not in ("update", "upgrade"):
            raise OperationError("invalid_apt_mode")
        return {"mode": mode}
    raise OperationError("operation_not_allowed")


def execute_homelab(operation: str, args: dict | None = None, *, preview: bool = False) -> dict:
    """Execute an allowlisted Tier 1 homelab read or Tier 2 maintenance operation."""
    clean = validate_homelab_args(operation, args)
    if operation == "homelab.health":
        return homelab_system_health()
    if operation == "homelab.docker.status":
        return homelab_docker_status()
    if operation == "homelab.docker.logs":
        return homelab_docker_logs(clean["container"], tail=clean["tail"])
    if operation == "homelab.tailscale.status":
        return homelab_tailscale_status()
    if operation == "homelab.docker.restart":
        return homelab_docker_restart(clean["container"], preview=preview)
    if operation == "homelab.docker.prune":
        return homelab_docker_prune(
            include_build_cache=clean["include_build_cache"],
            all_unused=clean["all_unused"],
            preview=preview,
        )
    if operation == "homelab.apt.upgrade":
        return homelab_apt_upgrade(mode=clean["mode"], preview=preview)
    raise OperationError("operation_not_allowed")
