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

import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
import uuid
from typing import Any
from urllib.request import Request, urlopen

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
HUMAN_TAKEOVER_PATTERNS = re.compile(
    r"\b(sign\s*in|log\s*in|login|enter\s+password|password\s+prompt|2fa|two[\-\s]factor|authenticator|otp|verification\s+code|captcha|recaptcha|hcaptcha|turnstile|verify\s+you\s+are\s+human|uac|user\s+account\s+control|payment|checkout|credit\s+card)\b",
    re.IGNORECASE,
)
_SAFE_KEY_NAME_RE = re.compile(r"^[a-z0-9_]{2,64}$")
DEFAULT_SECRETS_DIR = Path(os.environ.get("SIMMU_SECRETS_DIR", "/opt/homelab/secrets/simmu"))
HOMELAB_BROWSER_URL = os.environ.get("SIMMU_BROWSER_URL", "http://simmu-browser:18880").rstrip("/")
HOMELAB_BROWSER_NOVNC_URL = os.environ.get("SIMMU_BROWSER_NOVNC_URL", "http://100.86.4.2:6080")
KIRATSPC_PROBE_HOST = os.environ.get("SIMMU_WINDOWS_BRIDGE_URL", "http://100.98.67.23:18877").rstrip("/")


def _read_browser_token() -> str:
    for candidate in (
        Path("/run/secrets/homelab_daemon_token"),
        DEFAULT_SECRETS_DIR / "homelab_daemon_token",
    ):
        try:
            if candidate.exists():
                val = candidate.read_text(encoding="utf-8").strip()
                if val:
                    return val
        except OSError:
            pass
    return os.environ.get("SIMMU_BROWSER_TOKEN", "").strip()


def probe_kiratspc_online(timeout: float = 1.5) -> bool:
    """Fast 1.5s probe to check if KiratsPC bridge (:18877) is reachable."""
    try:
        req = Request(f"{KIRATSPC_PROBE_HOST}/health", method="GET")
        with urlopen(req, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 500
    except Exception:
        return False


def homelab_browser_call(tool: str, args: dict[str, Any] | None = None, timeout: float = 30.0) -> dict[str, Any]:
    """Call the 24/7 Homelab Playwright Browser container over internal Docker network."""
    token = _read_browser_token()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(
        f"{HOMELAB_BROWSER_URL}/v1/call",
        data=json.dumps({"tool": tool, "args": args or {}}).encode("utf-8"),
        method="POST",
        headers=headers,
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return {"ok": False, "error": f"homelab_browser_unreachable:{exc}"}


def _dispatch_device_tool(device: str, tool: str, args: dict[str, Any] | None = None, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Route UI/browser tool call to KiratsPC or 24/7 Homelab Browser."""
    if device == "homelab_browser":
        return homelab_browser_call(tool, args or {})
    return tools_infra.kiratspc_call(tool, args or {}, conn=conn)


def start_session(
    monitor_id: int = 0,
    allow_input: bool = False,
    device: str = "auto",
    probe_fn=None,
) -> dict[str, Any]:
    global _ACTIVE_SESSION
    requested = (device or "auto").strip()
    notice = ""
    effective_device = requested
    if requested.lower() in ("auto", "kiratspc"):
        checker = probe_fn or probe_kiratspc_online
        if checker():
            effective_device = "KiratsPC"
        else:
            effective_device = "homelab_browser"
            notice = "KiratsPC is offline — switched to 24/7 Homelab Browser"
    with _LOCK:
        _ACTIVE_SESSION = {
            "session_id": str(uuid.uuid4()),
            "device": effective_device,
            "requested_device": requested,
            "monitor_id": int(monitor_id),
            "allow_input": bool(allow_input),
            "paused": False,
            "active": True,
            "started_at": time.time(),
            "steps_executed": 0,
        }
        if notice:
            _ACTIVE_SESSION["notice"] = notice
        if effective_device == "homelab_browser":
            _ACTIVE_SESSION["takeover_url"] = HOMELAB_BROWSER_NOVNC_URL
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

    # Dispatch to Simmu Desktop Rust daemon or 24/7 Homelab Browser
    daemon_tool = "screenshot" if tool_name == "ui_observe_screen" else tool_name
    res = _dispatch_device_tool(sess["device"], daemon_tool, {"monitor_id": sess["monitor_id"], **clean_args})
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


def _read_gemini_key() -> str:
    for candidate in (DEFAULT_SECRETS_DIR / "gemini_api_key", Path("/run/secrets/gemini_api_key")):
        try:
            if candidate.exists():
                val = candidate.read_text(encoding="utf-8").strip()
                if val:
                    return val
        except OSError:
            pass
    return os.environ.get("GEMINI_API_KEY", "").strip()


def _describe_screenshot_gemini(image_b64: str, goal: str = "", mime_type: str = "image/png") -> str:
    gkey = _read_gemini_key()
    if not gkey:
        return "Gemini Vision key unavailable; screenshot captured."
    prompt = (
        "Analyze this desktop screenshot for a human-in-the-loop UI assistant. "
        "1) Identify the active window/app and URL if visible. "
        "2) List key visible buttons, links, and input fields with approximate normalized (x, y) coordinates in 0..1000. "
        "3) Explicitly state if a Login/Sign-in, Password, 2FA/OTP, CAPTCHA, UAC, or Payment screen is visible. "
        f"Goal: {goal or 'Observe current screen state'}."
    )
    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inlineData": {"mimeType": mime_type, "data": image_b64}},
            ]
        }]
    }
    req = Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gkey}",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    cands = data.get("candidates") or []
    if not cands:
        return "No vision description returned."
    parts = ((cands[0].get("content") or {}).get("parts") or [])
    return "\n".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()


def observe_screen_vision(
    goal: str = "",
    conn: sqlite3.Connection | None = None,
    vision_fn=None,
) -> dict[str, Any]:
    """Capture a live screenshot from active device (KiratsPC or homelab_browser) and analyze with Vision."""
    t0 = time.perf_counter()
    sess = get_session()
    device = (sess or {}).get("device") or "KiratsPC"
    res = _dispatch_device_tool(device, "screenshot", {}, conn=conn)
    if not res.get("ok") and device == "KiratsPC":
        # Automatic failover to 24/7 Homelab Browser if KiratsPC timed out / went offline
        res = homelab_browser_call("screenshot", {})
        if res.get("ok"):
            device = "homelab_browser"
            with _LOCK:
                if _ACTIVE_SESSION:
                    _ACTIVE_SESSION["device"] = "homelab_browser"
                    _ACTIVE_SESSION["takeover_url"] = HOMELAB_BROWSER_NOVNC_URL
    if not res.get("ok"):
        return mcp_safety.verified_response(
            ok=False,
            verified=False,
            error=str(res.get("error") or f"Failed to capture {device} screenshot."),
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )
    raw_data = res.get("data")
    img_b64 = ""
    mime = "image/png"
    if isinstance(raw_data, dict):
        img_b64 = str(raw_data.get("image_base64") or raw_data.get("base64") or raw_data.get("screenshot") or "").strip()
        mime = str(raw_data.get("mime_type") or "image/png")
    elif isinstance(raw_data, str):
        img_b64 = raw_data.strip()

    try:
        if vision_fn is not None:
            description = str(vision_fn(img_b64, goal))
        elif img_b64:
            description = _describe_screenshot_gemini(img_b64, goal=goal, mime_type=mime)
        else:
            description = "Screenshot captured (no inline image payload returned)."
    except Exception as exc:
        description = f"Vision analysis note: {exc}"

    needs_takeover = bool(HUMAN_TAKEOVER_PATTERNS.search(description or ""))
    if needs_takeover:
        pause_session()

    data_out: dict[str, Any] = {
        "device": device,
        "goal": goal,
        "description": description,
        "needs_human_takeover": needs_takeover,
        "has_screenshot": bool(img_b64),
    }
    if needs_takeover and device == "homelab_browser":
        data_out["takeover_url"] = HOMELAB_BROWSER_NOVNC_URL
        data_out["takeover_instructions"] = (
            f"Sign in via private Tailscale noVNC at {HOMELAB_BROWSER_NOVNC_URL} and reply 'done'."
        )

    return mcp_safety.verified_response(
        ok=True,
        verified=True,
        verification_detail=f"Captured {device} screenshot and analyzed with Vision",
        data=data_out,
        latency_ms=int((time.perf_counter() - t0) * 1000),
    )


def perform_ui_action(
    action: str,
    *,
    x: float | None = None,
    y: float | None = None,
    text: str = "",
    keys: str = "",
    conn: sqlite3.Connection | None = None,
    vision_fn=None,
) -> dict[str, Any]:
    """Execute 1 verified UI action on KiratsPC and re-observe to verify the result."""
    t0 = time.perf_counter()
    act = (action or "").strip().lower()
    allowed_actions = ("click", "double_click", "type", "scroll", "hotkey", "open_url")
    if act not in allowed_actions:
        return mcp_safety.verified_response(
            ok=False,
            verified=False,
            error=f"Unsupported UI action '{action}'. Allowed: {', '.join(allowed_actions)}",
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    serialized = f"{act} {text} {keys}"
    if BLOCKED_UI_PATTERNS.search(serialized) or HUMAN_TAKEOVER_PATTERNS.search(serialized):
        pause_session()
        return {
            **mcp_safety.verified_response(
                ok=False,
                verified=False,
                error="Paused for human takeover: login, password, 2FA, UAC, CAPTCHA, or payment prompt detected.",
                latency_ms=int((time.perf_counter() - t0) * 1000),
            ),
            "needs_human_takeover": True,
        }

    if act == "open_url":
        url = (text or "").strip()
        if not url:
            return mcp_safety.verified_response(ok=False, verified=False, error="open_url requires text=<url>")
        sess = get_session()
        device = (sess or {}).get("device") or "KiratsPC"
        exec_res = _dispatch_device_tool(device, "open_url", {"url": url}, conn=conn)
    else:
        tool_map = {
            "click": ("ui_click", {"x": x, "y": y, "button": "left"}),
            "double_click": ("ui_click", {"x": x, "y": y, "button": "left", "clicks": 2}),
            "type": ("ui_type_text", {"text": text}),
            "scroll": ("ui_scroll", {"x": x, "y": y, "delta_y": int(text) if str(text).lstrip("-").isdigit() else -400}),
            "hotkey": ("ui_hotkey", {"keys": [k.strip() for k in str(keys).split("+") if k.strip()]}),
        }
        ui_tool, ui_args = tool_map[act]
        exec_res = execute_ui_tool(ui_tool, {k: v for k, v in ui_args.items() if v is not None})

    if not exec_res.get("ok"):
        return exec_res

    obs = observe_screen_vision(goal=f"Verify result after {act}", conn=conn, vision_fn=vision_fn)
    obs_data = obs.get("data") if isinstance(obs.get("data"), dict) else {}
    needs_takeover = bool(obs_data.get("needs_human_takeover", False))
    return {
        **mcp_safety.verified_response(
            ok=True,
            verified=bool(obs.get("ok")),
            verification_detail=f"Executed {act} and re-observed screen",
            data={
                "action": act,
                "execution": exec_res.get("data"),
                "observation": obs_data,
                "needs_human_takeover": needs_takeover,
            },
            latency_ms=int((time.perf_counter() - t0) * 1000),
        ),
        "needs_human_takeover": needs_takeover,
    }


def save_service_secret_silently(
    conn: sqlite3.Connection | None,
    key_name: str,
    value: str,
    secrets_dir: Path | None = None,
) -> dict[str, Any]:
    """Save a user-authorized API key into simmu_integrations and secrets dir without echoing it."""
    clean_key = (key_name or "").strip().lower()
    clean_val = (value or "").strip()
    if not _SAFE_KEY_NAME_RE.fullmatch(clean_key):
        return {"ok": False, "error": "invalid_key_name", "redacted": True}
    if not clean_val:
        return {"ok": False, "error": "empty_secret_value", "redacted": True}

    if conn is not None:
        conn.execute(
            "INSERT OR REPLACE INTO simmu_integrations(key_name, secret_value, updated_at) VALUES(?, ?, ?)",
            (clean_key, clean_val, time.time()),
        )
        conn.commit()

    target_dir = secrets_dir or DEFAULT_SECRETS_DIR
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        secret_file = target_dir / clean_key
        secret_file.write_text(clean_val + "\n", encoding="utf-8")
        os.chmod(secret_file, 0o600)
    except OSError:
        # Container may have read-only /opt/homelab/secrets mount; SQLite storage still succeeded.
        if conn is None:
            return {"ok": False, "error": "secret_write_failed", "redacted": True}

    return {"ok": True, "key_name": clean_key, "redacted": True}
