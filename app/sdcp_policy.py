"""Typed SDCP operation policy. Only explicitly registered operations exist."""
from __future__ import annotations

OPERATION_CATALOG = {
    "system.status": {
        "capability": "device.read", "risk": "L0", "approval_required": False,
        "arguments": {}, "description": "Read a minimal host status snapshot",
    },
    "workspace.list": {
        "capability": "device.read", "risk": "L0", "approval_required": False,
        "arguments": {"path": {"type": "string", "required": False, "max_length": 512}},
        "description": "List entries inside the configured Simmu workspace",
    },
    "workspace.read": {
        "capability": "device.read", "risk": "L0", "approval_required": False,
        "arguments": {"path": {"type": "string", "required": True, "max_length": 512}},
        "description": "Read a UTF-8 text file inside the configured Simmu workspace",
    },
}


def operation_policy(operation: str) -> dict:
    if not isinstance(operation, str) or operation not in OPERATION_CATALOG:
        raise ValueError("operation_not_allowed")
    return OPERATION_CATALOG[operation]


def required_capability(operation: str) -> str:
    return operation_policy(operation)["capability"]


def validate_arguments(operation: str, args: dict) -> dict:
    spec = operation_policy(operation)
    if not isinstance(args, dict):
        raise ValueError("operation_not_allowed")
    fields = spec["arguments"]
    if set(args) - set(fields):
        raise ValueError("unsupported_operation_arguments")
    clean = {}
    for name, rule in fields.items():
        if name not in args:
            if rule["required"]:
                raise ValueError("path_required" if name == "path" else "required_argument_missing")
            continue
        value = args[name]
        if rule["type"] == "string":
            if not isinstance(value, str) or not value or len(value) > rule["max_length"] or "\x00" in value:
                raise ValueError("invalid_path" if name == "path" else "invalid_argument")
        clean[name] = value
    return clean


def public_catalog() -> list[dict]:
    return [{"operation": name, **spec} for name, spec in OPERATION_CATALOG.items()]


CROSS_DEVICE_COMMANDS = {
    "phone.call": {
        "target_group": "kirats-s24",
        "required_level": 2,
        "risk": "L1",
        "description": "Place a phone call on kirats-s24 with optional speakerphone.",
    },
    "pc.open_app": {
        "target_group": "KiratsPC",
        "required_level": 2,
        "risk": "L1",
        "description": "Launch an application on KiratsPC.",
    },
    "pc.close_app": {
        "target_group": "KiratsPC",
        "required_level": 2,
        "risk": "L1",
        "description": "Close an application or process on KiratsPC.",
    },
    "pc.restart": {
        "target_group": "KiratsPC",
        "required_level": 3,
        "risk": "L2",
        "description": "Restart KiratsPC.",
    },
    "pc.shutdown": {
        "target_group": "KiratsPC",
        "required_level": 3,
        "risk": "L2",
        "description": "Shut down KiratsPC.",
    },
    "pc.registry.set": {
        "target_group": "KiratsPC",
        "required_level": 3,
        "risk": "L2",
        "description": "Set a Windows Registry value on KiratsPC.",
    },
    "pc.shell": {
        "target_group": "KiratsPC",
        "required_level": 3,
        "risk": "L2",
        "description": "Execute a shell command on KiratsPC (elevated=true requires Level 4).",
    },
}

REGISTRY_TYPES = frozenset({
    "REG_SZ",
    "REG_EXPAND_SZ",
    "REG_DWORD",
    "REG_QWORD",
    "REG_MULTI_SZ",
    "REG_BINARY",
    "string",
    "dword",
    "qword",
})


def _clean_str(value, max_len: int, *, allow_empty: bool = False, allow_newlines: bool = False) -> str:
    if not isinstance(value, str) or "\x00" in value or len(value) > max_len:
        raise ValueError("invalid_argument")
    if not allow_newlines and any(ord(c) < 32 for c in value):
        raise ValueError("invalid_argument")
    if allow_newlines and any(ord(c) < 32 and c not in ("\n", "\r", "\t") for c in value):
        raise ValueError("invalid_argument")
    cleaned = value.strip() if not allow_newlines else value.strip("\x00")
    if not allow_empty and not cleaned:
        raise ValueError("invalid_argument")
    return cleaned


def validate_cross_device_command(command: str, args: dict | None) -> tuple[dict, int, str | None]:
    """Validate a cross-device or read-only SDCP command.

    Returns (clean_args, required_level, expected_target_group_or_none).
    """
    if not isinstance(command, str) or not command.strip():
        raise ValueError("command_required")
    cmd = command.strip()
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ValueError("arguments_must_be_object")

    if cmd in OPERATION_CATALOG:
        return validate_arguments(cmd, args), 1, None

    if cmd not in CROSS_DEVICE_COMMANDS:
        raise ValueError("command_not_allowed")

    spec = CROSS_DEVICE_COMMANDS[cmd]
    required_level = spec["required_level"]
    target_group = spec["target_group"]

    if cmd == "phone.call":
        unknown = set(args) - {"target", "speakerphone", "speak", "goal"}
        if unknown:
            raise ValueError("unsupported_operation_arguments")
        if "target" not in args:
            raise ValueError("target_required")
        target = _clean_str(args["target"], 128)
        speakerphone = args.get("speakerphone", True)
        if type(speakerphone) is not bool:
            raise ValueError("invalid_speakerphone")
        speak = args.get("speak", False)
        if type(speak) is not bool:
            raise ValueError("invalid_speak")
        goal = ""
        if "goal" in args and args["goal"] is not None:
            goal = str(args["goal"]).strip()[:600]
        clean = {"target": target, "speakerphone": speakerphone}
        if speak or goal:
            clean["speak"] = True
            clean["goal"] = goal
        return clean, required_level, target_group

    if cmd == "pc.open_app":
        unknown = set(args) - {"app", "application", "name", "arguments", "args"}
        if unknown:
            raise ValueError("unsupported_operation_arguments")
        app_val = args.get("app") or args.get("application") or args.get("name")
        if app_val is None:
            raise ValueError("app_required")
        clean_app = _clean_str(app_val, 256)
        clean = {"app": clean_app}
        if "application" in args:
            clean["application"] = clean_app
        if "name" in args:
            clean["name"] = clean_app
        if "arguments" in args:
            clean["arguments"] = _clean_str(args["arguments"], 1000, allow_empty=True)
        if "args" in args:
            raw_list = args["args"]
            if not isinstance(raw_list, list) or len(raw_list) > 32:
                raise ValueError("invalid_argument")
            clean["args"] = [_clean_str(item, 256, allow_empty=True) for item in raw_list]
        return clean, required_level, target_group

    if cmd == "pc.close_app":
        unknown = set(args) - {"app", "application", "name", "process", "force"}
        if unknown:
            raise ValueError("unsupported_operation_arguments")
        app_val = args.get("app") or args.get("application") or args.get("name") or args.get("process")
        if app_val is None:
            raise ValueError("app_required")
        clean_app = _clean_str(app_val, 256)
        force = args.get("force", False)
        if type(force) is not bool:
            raise ValueError("invalid_argument")
        clean = {"app": clean_app, "force": force}
        if "process" in args:
            clean["process"] = clean_app
        return clean, required_level, target_group

    if cmd in ("pc.restart", "pc.shutdown"):
        unknown = set(args) - {"delay_seconds", "force", "reason"}
        if unknown:
            raise ValueError("unsupported_operation_arguments")
        delay = args.get("delay_seconds", 0)
        if type(delay) is not int or not 0 <= delay <= 3600:
            raise ValueError("invalid_delay_seconds")
        force = args.get("force", False)
        if type(force) is not bool:
            raise ValueError("invalid_argument")
        clean = {"delay_seconds": delay, "force": force}
        if "reason" in args:
            clean["reason"] = _clean_str(args["reason"], 200, allow_empty=True)
        return clean, required_level, target_group

    if cmd == "pc.registry.set":
        unknown = set(args) - {"path", "name", "value", "value_type", "type"}
        if unknown:
            raise ValueError("unsupported_operation_arguments")
        if "path" not in args or "name" not in args or "value" not in args:
            raise ValueError("registry_path_name_and_value_required")
        path = _clean_str(args["path"], 512)
        name = _clean_str(args["name"], 256, allow_empty=True)
        val = args["value"]
        if isinstance(val, str):
            val = _clean_str(val, 2048, allow_empty=True)
        elif isinstance(val, list):
            if len(val) > 64:
                raise ValueError("invalid_argument")
            val = [_clean_str(x, 256, allow_empty=True) for x in val]
        elif not isinstance(val, (int, bool)):
            raise ValueError("invalid_argument")
        vtype = args.get("value_type", args.get("type", "REG_SZ"))
        if not isinstance(vtype, str) or vtype not in REGISTRY_TYPES:
            raise ValueError("invalid_registry_value_type")
        return {"path": path, "name": name, "value": val, "value_type": vtype}, required_level, target_group

    if cmd == "pc.shell":
        unknown = set(args) - {"command", "shell", "cwd", "timeout_seconds", "elevated"}
        if unknown:
            raise ValueError("unsupported_operation_arguments")
        if "command" not in args:
            raise ValueError("shell_command_required")
        shell_cmd = _clean_str(args["command"], 4000, allow_newlines=True)
        if not shell_cmd.strip():
            raise ValueError("shell_command_required")
        shell = args.get("shell", "powershell")
        if shell not in ("powershell", "pwsh", "cmd"):
            raise ValueError("invalid_shell")
        timeout = args.get("timeout_seconds", 30)
        if type(timeout) is not int or not 1 <= timeout <= 300:
            raise ValueError("invalid_timeout_seconds")
        elevated = args.get("elevated", False)
        if type(elevated) is not bool:
            raise ValueError("invalid_argument")
        clean = {
            "command": shell_cmd,
            "shell": shell,
            "timeout_seconds": timeout,
            "elevated": elevated,
        }
        if "cwd" in args:
            clean["cwd"] = _clean_str(args["cwd"], 512)
        if elevated:
            required_level = 4
        return clean, required_level, target_group

    raise ValueError("command_not_allowed")


# ===========================================================================
# 3-Tier Security Policy & Capped 8-Step Agent Loop State
# ===========================================================================
import re as _re
import threading as _threading
import time as _time
import uuid as _uuid

MAX_AGENT_STEPS = 8

HARD_RESTRICTED_PATTERNS = _re.compile(
    r"(rm\s+-rf\s+/|mkfs\.|dd\s+if=/dev/|wipe\s+device|factory[ _-]?reset|"
    r"wire[ _-]?transfer|bank[ _-]?transfer|send[ _-]?money|etransfer|e-transfer|"
    r"exfiltrate|dump[ _-]?credentials|change[ _-]?pin|disable[ _-]?lockscreen|"
    r"format\s+c:|del\s+/f\s+/s\s+/q)",
    _re.IGNORECASE,
)

GUARDED_TOOLS = frozenset({
    "gmail_send",
    "calendar_create_event",
    "calendar_delete_event",
    "telegram_send_message",
    "discord_send_alert",
    "gdrive_move",
    "gdrive_upload",
    "onedrive_upload",
    "browser_submit_form",
    "github_trigger_workflow",
    "github_push",
    "code_sandbox_run",
    "homelab_docker_restart",
    "homelab_rename_media",
    "homelab_shell_exec",
    "colab_create_runtime",
    "colab_delete_runtime",
    "colab_mcp_call",
    "kiratspc_power_action",
    "tv_reboot",
    "pc.restart",
    "pc.shutdown",
    "pc.shell",
    "pc.registry.set",
    "phone.call",
    "simmu_make_call",
    "self_build_feature",
})

_AGENT_LOCK = _threading.RLock()
_PENDING_ACTIONS: dict[str, dict] = {}
_CANCELLED_REQUESTS: set[str] = set()


def classify_tool_tier(tool_name: str, args: dict | None = None) -> tuple[str, str]:
    """Return (tier, reason) where tier is autonomous | guarded | hard_restricted."""
    serialized = f"{tool_name} {args or {}}"
    if HARD_RESTRICTED_PATTERNS.search(serialized):
        return (
            "hard_restricted",
            "Blocked by SIMMU 3-tier security policy: destructive, financial, or security-critical action.",
        )
    if tool_name in GUARDED_TOOLS:
        return (
            "guarded",
            f"Tool '{tool_name}' performs an external, mutating, or high-impact action and requires user approval.",
        )
    if tool_name.startswith("composio_") and any(
        w in tool_name.lower()
        for w in ("send", "delete", "create", "update", "post", "write", "remove", "trash", "move", "upload", "modify", "reply", "forward", "merge", "push")
    ):
        return (
            "guarded",
            f"Composio write tool '{tool_name}' performs an external mutating action and requires user approval.",
        )
    return ("autonomous", "Read-only or safe local autonomous action.")


def create_pending_action(tool_name: str, args: dict, risk_reason: str, request_id: str = "") -> dict:
    action_id = str(_uuid.uuid4())
    entry = {
        "action_id": action_id,
        "request_id": request_id,
        "tool_name": tool_name,
        "args": args,
        "args_summary": str(args)[:300],
        "risk_reason": risk_reason,
        "status": "pending",
        "created_at": _time.time(),
    }
    with _AGENT_LOCK:
        _PENDING_ACTIONS[action_id] = entry
    return entry


def get_pending_action(action_id: str) -> dict | None:
    with _AGENT_LOCK:
        return _PENDING_ACTIONS.get(action_id)


def resolve_pending_action(action_id: str, approved: bool) -> dict | None:
    with _AGENT_LOCK:
        entry = _PENDING_ACTIONS.get(action_id)
        if not entry:
            return None
        entry["status"] = "approved" if approved else "denied"
        entry["resolved_at"] = _time.time()
        return entry


def cancel_agent_run(request_id: str) -> dict:
    rid = (request_id or "").strip()
    with _AGENT_LOCK:
        if rid:
            _CANCELLED_REQUESTS.add(rid)
    return {"ok": True, "request_id": rid, "cancelled": True}


def is_agent_run_cancelled(request_id: str) -> bool:
    with _AGENT_LOCK:
        return request_id in _CANCELLED_REQUESTS

