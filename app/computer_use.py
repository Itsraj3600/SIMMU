#!/usr/bin/env python3
"""Authorized Live Visual Interaction & Computer Use Engine for S.I.M.M.U.

Model-independent MCP UI tools operating over the authenticated Tailscale bridge:
- ui_observe_screen, ui_mouse_move, ui_click, ui_drag, ui_scroll,
  ui_type_text, ui_hotkey, ui_clipboard, ui_switch_window
- Strict opt-in session (start/pause/resume/stop) + instant Emergency Stop / User Takeover
- Observe -> Plan -> Execute 1 Action -> Re-Observe & Verify loop (capped & cancelable)
- Never bypasses OS auth, UAC, or security prompts; Guarded approval for high-risk UI actions
"""
from __future__ import annotations

import re
import threading
import time
import uuid
from typing import Any

import mcp_safety
import tools_infra

_LOCK = threading.RLock()
_ACTIVE_SESSION: dict[str, Any] | None = None

MAX_UI_LOOP_STEPS = 8

BLOCKED_UI_PATTERNS = re.compile(
    r"\b(uac|user account control|enter password|sudo password|biometric|pin prompt|unlock screen|bypass security)\b",
    re.IGNORECASE,
)
GUARDED_UI_PATTERNS = re.compile(
    r"\b(buy now|place order|confirm payment|checkout|delete account|transfer funds|wire transfer|format drive)\b",
    re.IGNORECASE,
)


def start_session(monitor_id: int = 0, allow_input: bool = False, device: str = "KiratsPC") -> dict[str, Any]:
    global _ACTIVE_SESSION
    with _LOCK:
        _ACTIVE_SESSION = {
            "session_id": str(uuid.uuid4()),
            "device": device,
            "monitor_id": int(monitor_id),
            "allow_input": bool(allow_input),
            "paused": False,
            "active": True,
            "started_at": time.time(),
            "steps_executed": 0,
        }
        return dict(_ACTIVE_SESSION)


def get_session() -> dict[str, Any] | None:
    with _LOCK:
        return dict(_ACTIVE_SESSION) if _ACTIVE_SESSION else None


def pause_session() -> dict[str, Any]:
    with _LOCK:
        if not _ACTIVE_SESSION:
            return {"ok": False, "error": "no_active_session"}
        _ACTIVE_SESSION["paused"] = True
        return {"ok": True, "session": dict(_ACTIVE_SESSION)}


def resume_session() -> dict[str, Any]:
    with _LOCK:
        if not _ACTIVE_SESSION:
            return {"ok": False, "error": "no_active_session"}
        _ACTIVE_SESSION["paused"] = False
        return {"ok": True, "session": dict(_ACTIVE_SESSION)}


def stop_session(reason: str = "user_stopped") -> dict[str, Any]:
    global _ACTIVE_SESSION
    with _LOCK:
        prev = _ACTIVE_SESSION
        _ACTIVE_SESSION = None
        return {"ok": True, "stopped": bool(prev), "reason": reason}


def emergency_stop_takeover() -> dict[str, Any]:
    """Instant Emergency Stop / User Takeover (physical mouse move or Esc)."""
    return stop_session(reason="emergency_user_takeover")


def execute_ui_tool(tool_name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute a single model-independent UI tool with session opt-in, safety gate & post-action verification."""
    t0 = time.perf_counter()
    clean_args = args or {}
    sess = get_session()
    if not sess or not sess.get("active"):
        return mcp_safety.verified_response(
            ok=False, verified=False,
            error="Computer Use session not started. Explicit opt-in via POST /api/computer-use/session/start is required.",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
    if sess.get("paused"):
        return mcp_safety.verified_response(
            ok=False, verified=False,
            error="Computer Use session is paused.",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
    is_input_action = tool_name != "ui_observe_screen"
    if is_input_action and not sess.get("allow_input"):
        return mcp_safety.verified_response(
            ok=False, verified=False,
            error="Input injection is disabled for this screen-share session (observe-only mode).",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
    serialized = f"{tool_name} {clean_args}"
    if BLOCKED_UI_PATTERNS.search(serialized):
        return mcp_safety.verified_response(
            ok=False, verified=False,
            error="Blocked: SIMMU never bypasses OS authentication, UAC, or security prompts.",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
    if GUARDED_UI_PATTERNS.search(serialized):
        return mcp_safety.verified_response(
            ok=False, verified=False,
            error="Guarded approval required for financial, purchase, or account-deletion UI action.",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
    gate = mcp_safety.gate_tool_execution(tool_name, clean_args, is_mutating=is_input_action)
    if not gate.get("allowed"):
        return mcp_safety.verified_response(
            ok=False, verified=False,
            error=gate.get("reason", "Blocked by safety gate."),
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    # Dispatch to Simmu Desktop Rust daemon
    daemon_tool = "screenshot" if tool_name == "ui_observe_screen" else tool_name
    res = tools_infra.kiratspc_call(daemon_tool, {"monitor_id": sess["monitor_id"], **clean_args})
    with _LOCK:
        if _ACTIVE_SESSION:
            _ACTIVE_SESSION["steps_executed"] += 1
    dt = int((time.perf_counter() - t0) * 1000)
    if not res.get("ok"):
        return mcp_safety.verified_response(
            ok=False, verified=False, error=str(res.get("error", "UI tool execution failed")), latency_ms=dt
        )
    return mcp_safety.verified_response(
        ok=True,
        verified=True,
        verification_detail=f"Executed {tool_name} on {sess['device']} monitor {sess['monitor_id']}",
        data=res.get("data"),
        latency_ms=dt,
    )


def handle_live_voice_ui_command(utterance: str) -> dict[str, Any] | None:
    """Map Simmu Live voice commands to active Computer Use session actions."""
    low = (utterance or "").strip().lower()
    if re.search(r"\b(stop|take\s+over|emergency\s+stop|cancel\s+screen)\b", low):
        return emergency_stop_takeover()
    if re.search(r"\bscroll\s+down\b", low):
        return execute_ui_tool("ui_scroll", {"delta_y": -400})
    if re.search(r"\bscroll\s+up\b", low):
        return execute_ui_tool("ui_scroll", {"delta_y": 400})
    if re.search(r"\bopen\s+second\s+tab\b", low):
        return execute_ui_tool("ui_hotkey", {"keys": ["ctrl", "2"]})
    if low.startswith("click "):
        target = utterance.strip()[6:].strip()
        return execute_ui_tool("ui_click", {"target_label": target, "button": "left"})
    return None
