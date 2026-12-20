#!/usr/bin/env python3
"""Unified MCP Safety Core for S.I.M.M.U.

Provides:
- Central Human Override / Safe Mode / Lockdown & 3-tier SDCP permission gate
- Strict regex secret redaction for all tool outputs & logs
- Standardized verified response envelope { ok, verified, verification_detail, data, error, latency_ms }
- SQLite execution audit log (`mcp_audit_log`)
- Live device health snapshot (kirxt-homelab, KiratsPC, Galaxy S24)
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any
from urllib.request import urlopen

import sdcp_policy

HUMAN_OVERRIDE_DB = os.environ.get("HUMAN_OVERRIDE_DB_PATH", "/control/human_override.sqlite3")

SECRET_REDACT_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE),
    re.compile(r"\b(sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{20,}|nvapi-[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9]{16,})\b"),
    re.compile(r'("(?:password|passwd|secret|api_key|access_token|refresh_token|token)"\s*:\s*")([^"]+)(")', re.IGNORECASE),
)


def redact_text(value: str) -> str:
    text = value or ""
    text = SECRET_REDACT_PATTERNS[0].sub(r"\1[REDACTED]", text)
    text = SECRET_REDACT_PATTERNS[1].sub("[REDACTED_KEY]", text)
    text = SECRET_REDACT_PATTERNS[2].sub(r"\1[REDACTED]\3", text)
    return text


def redact_secrets(obj: Any) -> Any:
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if any(s in str(k).lower() for s in ("password", "secret", "token", "api_key", "private_key")):
                out[k] = "[REDACTED]"
            else:
                out[k] = redact_secrets(v)
        return out
    if isinstance(obj, list):
        return [redact_secrets(x) for x in obj]
    return obj


def initialize_audit(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS mcp_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            device TEXT NOT NULL,
            tool TEXT NOT NULL,
            redacted_args TEXT NOT NULL,
            tier TEXT NOT NULL,
            ok INTEGER NOT NULL,
            verified INTEGER NOT NULL,
            duration_ms INTEGER NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mcp_audit_ts ON mcp_audit_log(timestamp DESC)")
    conn.commit()


def is_human_override_locked(db_path: str | None = None) -> bool:
    path = db_path or HUMAN_OVERRIDE_DB
    if not path or not os.path.exists(path):
        return False
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        try:
            row = conn.execute("SELECT value FROM policy_state WHERE key = 'lockdown'").fetchone()
            if row and str(row[0]).strip().lower() in ("1", "true", "yes", "on"):
                return True
        finally:
            conn.close()
    except Exception:
        return False
    return False


def gate_tool_execution(
    tool_name: str,
    args: dict[str, Any] | None = None,
    *,
    is_mutating: bool = False,
    human_override_db: str | None = None,
) -> dict[str, Any]:
    """Central gate checked before EVERY tool call."""
    tier, reason = sdcp_policy.classify_tool_tier(tool_name, args or {})
    if is_mutating and is_human_override_locked(human_override_db):
        return {
            "allowed": False,
            "tier": "hard_restricted",
            "reason": "Blocked: Human Override Emergency Lockdown is active.",
        }
    if tier == "hard_restricted":
        return {"allowed": False, "tier": tier, "reason": reason}
    if tier == "guarded":
        return {"allowed": False, "requires_approval": True, "tier": tier, "reason": reason}
    return {"allowed": True, "tier": tier, "reason": reason}


def verified_response(
    *,
    ok: bool,
    verified: bool,
    verification_detail: str = "",
    data: Any = None,
    error: str = "",
    latency_ms: int = 0,
) -> dict[str, Any]:
    return {
        "ok": bool(ok),
        "verified": bool(verified),
        "verification_detail": redact_text(verification_detail),
        "data": redact_secrets(data),
        "error": redact_text(error),
        "latency_ms": int(latency_ms),
    }


def log_tool_execution(
    conn: sqlite3.Connection,
    *,
    device: str,
    tool: str,
    args: dict[str, Any] | None,
    tier: str,
    ok: bool,
    verified: bool,
    duration_ms: int,
) -> None:
    initialize_audit(conn)
    conn.execute(
        """
        INSERT INTO mcp_audit_log(timestamp, device, tool, redacted_args, tier, ok, verified, duration_ms)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            datetime.now(timezone.utc).isoformat(),
            device,
            tool,
            json.dumps(redact_secrets(args or {}), ensure_ascii=False)[:1000],
            tier,
            1 if ok else 0,
            1 if verified else 0,
            int(duration_ms),
        ),
    )
    conn.commit()


def get_device_health_snapshot() -> dict[str, Any]:
    pc_health = {"online": False, "detail": "unreachable"}
    try:
        with urlopen("http://100.98.67.23:18877/health", timeout=2) as resp:
            pc_health = {"online": resp.status == 200, "detail": json.loads(resp.read().decode("utf-8"))}
    except Exception as exc:
        pc_health = {"online": False, "detail": str(exc)}
    return {
        "kirxt_homelab": {"online": True, "lockdown": is_human_override_locked()},
        "kirats_pc": pc_health,
        "galaxy_s24": {"transport": "sdcp_heartbeat"},
    }
