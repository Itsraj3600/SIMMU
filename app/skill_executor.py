"""Allowlisted, auditable tool execution for Simmu; mutations require exact owner approval."""
from __future__ import annotations

import json
import re
import os
import sqlite3
import hashlib
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from datetime import datetime, timezone

TOOL_CATALOG = [
    {"id": "system.status", "name": "System status", "description": "Show Simmu service, provider, memory, approval and skill counts.", "risk": "read_only", "args": {}},
    {"id": "skills.list", "name": "List skills", "description": "List registered skills, optionally filtered by department.", "risk": "read_only", "args": {"department": "optional department id or name"}},
    {"id": "skills.search", "name": "Search skills", "description": "Search the skill catalog by name or department.", "risk": "read_only", "args": {"query": "required string"}},
    {"id": "approvals.pending", "name": "Pending approvals", "description": "List actions awaiting the user's approval; does not execute them.", "risk": "read_only", "args": {}},
    {"id": "memory.search", "name": "Search saved memories", "description": "Search explicitly saved long-term memory facts.", "risk": "read_only", "args": {"query": "required string"}},
    {"id": "desktop.linux.status", "name": "Homelab Desktop status", "description": "Check the homelab Desktop Commander MCP child connection.", "risk": "read_only", "args": {}},
    {"id": "desktop.linux.read", "name": "Read homelab project file", "description": "Read a file under the Simmu homelab project root; path traversal and symlinks are blocked.", "risk": "read_only", "args": {"path": "required relative path", "offset": "optional line offset", "length": "optional line count"}},
    {"id": "desktop.linux.list", "name": "List homelab project files", "description": "List files under the Simmu homelab project root; path traversal and symlinks are blocked.", "risk": "read_only", "args": {"path": "optional relative path", "depth": "optional depth 1-3"}},
    {"id": "desktop.windows.status", "name": "Windows Desktop status", "description": "Check the Windows PC Desktop Commander MCP child over the private Tailscale network.", "risk": "read_only", "args": {}},
    {"id": "desktop.windows.read", "name": "Read Windows Simmu project file", "description": "Read a file under D:\\Projects\\Android-Studio\\Simmu-Android only; path traversal and symlinks are blocked.", "risk": "read_only", "args": {"path": "required relative path", "offset": "optional line offset", "length": "optional line count"}},
    {"id": "desktop.windows.list", "name": "List Windows Simmu project files", "description": "List files under D:\\Projects\\Android-Studio\\Simmu-Android only; path traversal and symlinks are blocked.", "risk": "read_only", "args": {"path": "optional relative path", "depth": "optional depth 1-3"}},
    {"id": "maintenance.status", "name": "Simmu maintenance status", "description": "Check the native Simmu maintenance agent and its restricted capabilities.", "risk": "read_only", "args": {}},
    {"id": "maintenance.read", "name": "Read Simmu source file", "description": "Read source and tests inside the Simmu app/tests directories.", "risk": "read_only", "args": {"path": "relative app/ or tests/ file path"}},
    {"id": "maintenance.test", "name": "Run Simmu tests", "description": "Run fixed Python compilation and unit-test commands; no arbitrary shell input.", "risk": "read_only", "args": {}},
    {"id": "maintenance.patch", "name": "Patch Simmu source", "description": "Apply one exact-context source patch after matching owner approval; automatic timestamped backup and Python syntax check.", "risk": "owner_approval_required", "args": {"approval_id": "approved maintenance.patch approval", "path": "relative app/ source path only", "old_text": "exact current text", "new_text": "replacement text"}},
    {"id": "maintenance.release", "name": "Test, build and deploy Simmu API", "description": "Run the fixed test suite, build simmu-api and deploy it after matching owner approval. No arbitrary shell input.", "risk": "owner_approval_required", "args": {"approval_id": "approved maintenance.release approval"}},
    {"id": "windows.maintenance.status", "name": "Windows Android maintenance status", "description": "Check the restricted native Windows project worker.", "risk": "read_only", "args": {}},
    {"id": "windows.maintenance.read", "name": "Read Android project source", "description": "Read allowlisted Simmu Android source files only.", "risk": "read_only", "args": {"path": "relative app/src or app/build.gradle.kts path"}},
    {"id": "windows.maintenance.patch", "name": "Patch Android project source", "description": "Apply exact-context patch with automatic backup after matching owner approval or during an active temporary autonomy lease.", "risk": "owner_approval_required", "args": {"approval_id": "optional approved windows.maintenance.patch approval", "path": "relative source path", "old_text": "exact current text", "new_text": "replacement text"}},
    {"id": "windows.maintenance.build", "name": "Test and build Simmu Android APK", "description": "Run fixed Gradle unit tests and assembleDebug; returns APK size and SHA-256.", "risk": "owner_approval_required", "args": {"approval_id": "optional approved windows.maintenance.build approval"}},
]
TOOL_BY_ID = {item["id"]: item for item in TOOL_CATALOG}


def _skills():
    from self_management import get_skill_registry
    registry = get_skill_registry()
    return registry.get("departments", [])


def list_tools():
    return {"tools": TOOL_CATALOG, "execution_policy": {
        "mode": "allowlist_only",
        "read_only_tools_execute_immediately": True,
        "write_or_external_actions": "exact_owner_approval_required",
        "shell_execution": "fixed_allowlisted_commands_only",
    }}


def search_skill_catalog(query: str, department: str | None = None, allow_empty: bool = False):
    query = (query or "").strip().casefold()
    department = (department or "").strip().casefold()
    if len(query) < 2 and not department and not allow_empty:
        raise ValueError("query_must_be_at_least_2_characters")
    matches = []
    for dept in _skills():
        if department and department not in (dept.get("id", "").casefold(), dept.get("name", "").casefold()):
            continue
        for skill in dept.get("skills", []):
            name = skill.get("name", "")
            if not query or query in name.casefold() or query in dept.get("name", "").casefold():
                matches.append({"id": skill.get("id"), "name": name, "status": skill.get("status"), "department": dept.get("name"), "department_id": dept.get("id")})
    return matches[:200]


def _desktop_bridge_call(platform: str, tool: str | None = None, args=None):
    """Call only the read-only bridge endpoints; credentials never enter logs or results."""
    if platform == "linux":
        base = os.environ.get("SIMMU_DESKTOP_BRIDGE_URL", "http://host.docker.internal:18876").rstrip("/")
        headers = {"Authorization": "Bearer " + Path("/run/secrets/desktop_bridge_token").read_text(encoding="utf-8").strip()}
    elif platform == "windows":
        base = os.environ.get("SIMMU_WINDOWS_BRIDGE_URL", "http://100.98.67.23:18877").rstrip("/")
        headers = {}
    else:
        raise ValueError("desktop_platform_not_allowed")
    endpoint = "/healthz" if tool is None else "/v1/call"
    payload = None if tool is None else json.dumps({"name": tool, "arguments": args or {}}).encode("utf-8")
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = Request(base + endpoint, data=payload, headers=headers, method="GET" if payload is None else "POST")
    try:
        with urlopen(request, timeout=10) as response:
            data = json.loads(response.read(75000).decode("utf-8"))
    except HTTPError as exc:
        return {"ok": False, "error": f"desktop_bridge_http_{exc.code}"}
    except Exception:
        return {"ok": False, "error": "desktop_bridge_unavailable"}
    return data if isinstance(data, dict) else {"ok": False, "error": "invalid_bridge_response"}


def _maintenance_call(endpoint: str, payload=None):
    base = os.environ.get("SIMMU_MAINTENANCE_URL", "http://host.docker.internal:18878").rstrip("/")
    token = Path("/run/secrets/maintenance_agent_token").read_text(encoding="utf-8").strip()
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Authorization": "Bearer " + token}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = Request(base + endpoint, data=data, headers=headers, method="GET" if data is None else "POST")
    try:
        with urlopen(request, timeout=300 if endpoint in ("/v1/test", "/v1/release") else 15) as response:
            result = json.loads(response.read(180000).decode("utf-8"))
    except HTTPError as exc:
        try: detail = json.loads(exc.read(12000).decode("utf-8"))
        except Exception: detail = {"error": f"maintenance_http_{exc.code}"}
        return {"ok": False, **detail}
    except Exception:
        return {"ok": False, "error": "maintenance_agent_unavailable"}
    return result if isinstance(result, dict) else {"ok": False, "error": "invalid_maintenance_response"}


def _windows_maintenance_call(endpoint: str, payload=None):
    base = os.environ.get("SIMMU_WINDOWS_BRIDGE_URL", "http://100.98.67.23:18877").rstrip("/")
    token = Path("/run/secrets/windows_maintenance_token").read_text(encoding="utf-8").strip()
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Authorization": "Bearer " + token}
    if data is not None: headers["Content-Type"] = "application/json"
    request = Request(base + endpoint, data=data, headers=headers, method="GET" if data is None else "POST")
    try:
        with urlopen(request, timeout=300 if endpoint == "/v1/maintenance/build" else 20) as response:
            result = json.loads(response.read(180000).decode("utf-8"))
    except HTTPError as exc:
        try: detail = json.loads(exc.read(12000).decode("utf-8"))
        except Exception: detail = {"error": f"windows_maintenance_http_{exc.code}"}
        return {"ok": False, **detail}
    except Exception:
        return {"ok": False, "error": "windows_maintenance_unavailable"}
    return result if isinstance(result, dict) else {"ok": False, "error": "invalid_windows_maintenance_response"}


def _temporary_maintenance_lease_active():
    """Return true only while the owner dashboard's five-minute lease is valid."""
    db = os.environ.get("HUMAN_OVERRIDE_DB_PATH", "/control/human_override.sqlite3")
    try:
        uri = Path(db).resolve().as_uri() + "?mode=ro"
        c = sqlite3.connect(uri, uri=True, timeout=0.25)
        try:
            row = c.execute("SELECT value FROM settings WHERE key='autonomy_expires_at'").fetchone()
            expiry = json.loads(row[0]) if row else None
            return bool(expiry and datetime.fromisoformat(expiry) > datetime.now(timezone.utc))
        finally: c.close()
    except Exception:
        return False

def _require_maintenance_approval(conn, approval_id, action_type, expected_details=None):
    # Emergency Lockdown and Safe Mode are hard gates: neither autonomy nor an
    # earlier approval can override them. Missing/unreadable policy fails closed.
    db = os.environ.get("HUMAN_OVERRIDE_DB_PATH", "/control/human_override.sqlite3")
    try:
        uri = Path(db).resolve().as_uri() + "?mode=ro"
        control = sqlite3.connect(uri, uri=True, timeout=0.5)
        try:
            rows = dict(control.execute(
                "SELECT key,value FROM settings WHERE key IN ('lockdown','safe_mode')"
            ))
        finally:
            control.close()
        if "lockdown" not in rows:
            raise ValueError("human_override_policy_unavailable")
        if json.loads(rows["lockdown"]):
            raise ValueError("emergency_lockdown")
        if json.loads(rows.get("safe_mode", "true")):
            raise ValueError("safe_mode_read_only")
    except ValueError:
        raise
    except Exception:
        raise ValueError("human_override_policy_unavailable")
    if _temporary_maintenance_lease_active():
        return True
    if type(approval_id) is not int or approval_id <= 0:
        raise ValueError("approved_maintenance_approval_id_required")
    row = conn.execute("SELECT action_type,details,status FROM simmu_approvals WHERE id=?", (approval_id,)).fetchone()
    if not row or row[0] != action_type or row[2] != "approved":
        raise ValueError("matching_owner_approval_required")
    details = json.loads(row[1])
    if expected_details is not None and details != expected_details:
        raise ValueError("approval_scope_does_not_match_operation")
    return True


def execute_tool(conn, tool_id: str, args=None, providers=None):
    """Execute registered tools; write/deploy operations require exact owner approvals. Never evaluates supplied shell input."""
    if not isinstance(tool_id, str) or tool_id not in TOOL_BY_ID:
        raise ValueError("tool_not_allowed")
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ValueError("tool_args_must_be_object")
    allowed_args = {
        "system.status": set(),
        "skills.list": {"department"},
        "skills.search": {"query"},
        "approvals.pending": set(),
        "memory.search": {"query"},
        "desktop.linux.status": set(),
        "desktop.linux.read": {"path", "offset", "length"},
        "desktop.linux.list": {"path", "depth"},
        "desktop.windows.status": set(),
        "desktop.windows.read": {"path", "offset", "length"},
        "desktop.windows.list": {"path", "depth"},
        "maintenance.status": set(),
        "maintenance.read": {"path"},
        "maintenance.test": set(),
        "maintenance.patch": {"approval_id", "path", "old_text", "new_text"},
        "maintenance.release": {"approval_id"},
        "windows.maintenance.status": set(),
        "windows.maintenance.read": {"path"},
        "windows.maintenance.patch": {"approval_id", "path", "old_text", "new_text"},
        "windows.maintenance.build": {"approval_id"},
    }[tool_id]
    if set(args) - allowed_args:
        raise ValueError("unsupported_tool_argument")
    if tool_id == "system.status":
        from self_management import build_self_profile
        profile = build_self_profile(conn, providers or [])
        return {"status": "ok", "runtime": profile["runtime"]}
    if tool_id == "skills.list":
        department = args.get("department")
        if department is not None and not isinstance(department, str):
            raise ValueError("department_must_be_string")
        return {"skills": search_skill_catalog("", department, allow_empty=True)}
    if tool_id == "skills.search":
        query = args.get("query")
        if not isinstance(query, str) or len(query.strip()) > 100:
            raise ValueError("query_required_or_too_long")
        return {"skills": search_skill_catalog(query)}
    if tool_id == "approvals.pending":
        from self_management import list_approvals
        return {"approvals": list_approvals(conn, status="pending")}
    if tool_id == "memory.search":
        from memory_manager import search_memories
        query = args.get("query")
        if not isinstance(query, str) or not 2 <= len(query.strip()) <= 100:
            raise ValueError("query_required_or_too_long")
        return {"memories": search_memories(conn, query.strip(), limit=8)}
    if tool_id == "maintenance.status":
        return _maintenance_call("/v1/status")
    if tool_id == "maintenance.read":
        path = args.get("path")
        if not isinstance(path, str) or not 1 <= len(path) <= 300:
            raise ValueError("invalid_project_path")
        return _maintenance_call("/v1/read", {"path": path})
    if tool_id == "maintenance.test":
        return _maintenance_call("/v1/test", {})
    if tool_id == "maintenance.patch":
        path, old_text, new_text = args.get("path"), args.get("old_text"), args.get("new_text")
        if not isinstance(path, str) or not isinstance(old_text, str) or not isinstance(new_text, str):
            raise ValueError("invalid_maintenance_patch")
        expected = {"path": path, "old_text_sha256": hashlib.sha256(old_text.encode()).hexdigest(),
                    "new_text_sha256": hashlib.sha256(new_text.encode()).hexdigest()}
        _require_maintenance_approval(conn, args.get("approval_id"), "maintenance.patch", expected)
        return _maintenance_call("/v1/patch", {"path": path, "old_text": old_text, "new_text": new_text})
    if tool_id == "maintenance.release":
        _require_maintenance_approval(conn, args.get("approval_id"), "maintenance.release",
                                      {"operation": "release", "scope": "simmu-api"})
        return _maintenance_call("/v1/release", {})
    if tool_id == "windows.maintenance.status":
        return _windows_maintenance_call("/v1/maintenance/status")
    if tool_id == "windows.maintenance.read":
        path = args.get("path")
        if not isinstance(path, str) or not 1 <= len(path) <= 300: raise ValueError("invalid_project_path")
        return _windows_maintenance_call("/v1/maintenance/read", {"path": path})
    if tool_id == "windows.maintenance.patch":
        path, old_text, new_text = args.get("path"), args.get("old_text"), args.get("new_text")
        if not isinstance(path, str) or not isinstance(old_text, str) or not isinstance(new_text, str): raise ValueError("invalid_windows_patch")
        expected = {"path": path, "old_text_sha256": hashlib.sha256(old_text.encode()).hexdigest(), "new_text_sha256": hashlib.sha256(new_text.encode()).hexdigest()}
        _require_maintenance_approval(conn, args.get("approval_id"), "windows.maintenance.patch", expected)
        return _windows_maintenance_call("/v1/maintenance/patch", {"path": path, "old_text": old_text, "new_text": new_text})
    if tool_id == "windows.maintenance.build":
        _require_maintenance_approval(conn, args.get("approval_id"), "windows.maintenance.build", {"operation": "build", "scope": "android-project"})
        return _windows_maintenance_call("/v1/maintenance/build", {})
    if tool_id in {"desktop.linux.status", "desktop.windows.status"}:
        return _desktop_bridge_call("linux" if ".linux." in tool_id else "windows")
    if tool_id in {"desktop.linux.read", "desktop.windows.read"}:
        path = args.get("path")
        offset = args.get("offset", 0)
        length = args.get("length", 200)
        if not isinstance(path, str) or not 1 <= len(path) <= 512:
            raise ValueError("invalid_path")
        if type(offset) is not int or offset < 0 or type(length) is not int or not 1 <= length <= 500:
            raise ValueError("invalid_range")
        return _desktop_bridge_call("linux" if ".linux." in tool_id else "windows",
                                    "read_file", {"path": path, "offset": offset, "length": length})
    if tool_id in {"desktop.linux.list", "desktop.windows.list"}:
        path = args.get("path", ".")
        depth = args.get("depth", 2)
        if not isinstance(path, str) or not 1 <= len(path) <= 512:
            raise ValueError("invalid_path")
        if type(depth) is not int or not 1 <= depth <= 3:
            raise ValueError("invalid_depth")
        return _desktop_bridge_call("linux" if ".linux." in tool_id else "windows",
                                    "list_directory", {"path": path, "depth": depth})
    raise ValueError("tool_not_allowed")


def audit_tool_call(conn, tool_id: str, actor: str = "paired_device"):
    # Do not log arguments, search terms, or returned personal data.
    conn.execute(
        "INSERT INTO simmu_audit(actor,action,details,created_at) VALUES(?,?,?,?)",
        (actor, "skill_executed", json.dumps({"tool_id": tool_id}), datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()


def parse_safe_tool_command(message: str):
    """Small deterministic command surface; ambiguous natural language stays with the LLM."""
    raw_text = " ".join(message.split()).strip(" .!?")
    text = raw_text.casefold()
    if re.fullmatch(r"(?:check|show|get) (?:simmu )?(?:system )?status", text) or text in {"simmu status", "system status"}:
        return "system.status", {}
    if text in {"show my skills", "list my skills", "list available skills", "what skills do you have"}:
        return "skills.list", {}
    match = re.fullmatch(r"(?:search|find) (?:my )?skills (?:for|about) (.{2,100})", text)
    if match:
        return "skills.search", {"query": match.group(1)}
    if text in {"show pending approvals", "list pending approvals", "any pending approvals"}:
        return "approvals.pending", {}
    match = re.fullmatch(r"(?:search|find) my memories (?:for|about) (.{2,100})", text)
    if match:
        return "memory.search", {"query": match.group(1)}
    if text in {"check homelab desktop status", "check linux desktop status", "check homelab desktop commander"}:
        return "desktop.linux.status", {}
    if text in {"check windows desktop status", "check pc desktop status", "check windows desktop commander"}:
        return "desktop.windows.status", {}
    match = re.fullmatch(r"read homelab project file (.{1,512})", raw_text, flags=re.IGNORECASE)
    if match:
        return "desktop.linux.read", {"path": match.group(1)}
    match = re.fullmatch(r"read windows simmu project file (.{1,512})", raw_text, flags=re.IGNORECASE)
    if match:
        return "desktop.windows.read", {"path": match.group(1)}
    if text in {"list homelab project files", "list simmu homelab files"}:
        return "desktop.linux.list", {}
    if text in {"list windows simmu project files", "list simmu android project files"}:
        return "desktop.windows.list", {}
    if text in {"check simmu maintenance status", "check native maintenance status"}:
        return "maintenance.status", {}
    if text in {"run simmu maintenance tests", "test simmu source", "run simmu self tests"}:
        return "maintenance.test", {}
    match = re.fullmatch(r"read simmu source file (.{1,300})", raw_text, flags=re.IGNORECASE)
    if match:
        return "maintenance.read", {"path": match.group(1)}
    if text in {"check windows android maintenance status", "check simmu android worker status"}:
        return "windows.maintenance.status", {}
    if text in {"build simmu android apk", "build android debug apk", "test and build simmu android"}:
        return "windows.maintenance.build", {}
    match = re.fullmatch(r"read android project source (.{1,300})", raw_text, flags=re.IGNORECASE)
    if match:
        return "windows.maintenance.read", {"path": match.group(1)}
    return None
