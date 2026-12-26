#!/usr/bin/env python3
"""Optional Composio v3 MCP Bridge Hook for SIMMU.

If Kirat configures a COMPOSIO_API_KEY in Settings (stored in
`simmu_integrations` as `composio_api_key` or env `COMPOSIO_API_KEY`),
SIMMU automatically discovers his connected Composio OAuth accounts and
imports their tools into the exact same SIMMU MCP function-calling loop
with zero core changes. All write/send/delete actions are marked `guarded`.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

COMPOSIO_BASE_URL = os.environ.get("COMPOSIO_BASE_URL", "https://backend.composio.dev/api/v3").rstrip("/")
_CACHE_TTL_SEC = 120.0
_TOOLS_CACHE: dict[str, Any] = {"ts": 0.0, "key_len": 0, "tools": [], "accounts": []}

_WRITE_KEYWORDS = (
    "send", "delete", "create", "update", "post", "write", "remove",
    "trash", "move", "upload", "modify", "patch", "put", "reply", "forward",
    "archive", "star", "label", "cancel", "merge", "close", "push",
)


def get_api_key(conn: sqlite3.Connection | None = None) -> str:
    if conn is not None:
        try:
            row = conn.execute(
                "SELECT secret_value FROM simmu_integrations WHERE key_name = 'composio_api_key'"
            ).fetchone()
            if row and (row[0] or "").strip():
                return row[0].strip()
        except sqlite3.Error:
            pass
    return os.environ.get("COMPOSIO_API_KEY", "").strip()


def is_configured(conn: sqlite3.Connection | None = None) -> bool:
    return bool(get_api_key(conn))


def is_write_action(slug: str, tags: list[str] | None = None) -> bool:
    low = (slug or "").lower()
    tag_str = " ".join(str(t).lower() for t in (tags or []))
    return any(w in low or w in tag_str for w in _WRITE_KEYWORDS)


def _normalize_schema(raw_params: Any) -> dict[str, Any]:
    if isinstance(raw_params, dict) and raw_params.get("type") == "object":
        return {
            "type": "object",
            "properties": raw_params.get("properties") or {},
            "required": raw_params.get("required") or [],
        }
    return {"type": "object", "properties": {}, "required": []}


def _v3_get(api_key: str, path: str, params: dict[str, Any] | None = None, timeout: int = 8) -> dict[str, Any]:
    qs = f"?{urlencode(params)}" if params else ""
    url = f"{COMPOSIO_BASE_URL}/{path.lstrip('/')}{qs}"
    req = Request(
        url,
        method="GET",
        headers={
            "x-api-key": api_key,
            "Accept": "application/json",
            "User-Agent": "SIMMU-MCP/1.4",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def list_connected_accounts(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Return active connected Composio accounts (never exposes the API key)."""
    api_key = get_api_key(conn)
    if not api_key:
        return {"ok": False, "configured": False, "accounts": [], "error": "COMPOSIO_API_KEY is not configured."}
    try:
        payload = _v3_get(api_key, "connected_accounts", {"limit": 50})
        items = payload.get("items") if isinstance(payload, dict) else []
        accounts = []
        for it in items:
            if not isinstance(it, dict):
                continue
            status = str(it.get("status") or "").upper()
            tk = it.get("toolkit")
            slug = (tk.get("slug") if isinstance(tk, dict) else str(tk or it.get("appName") or "")).strip().lower()
            accounts.append({
                "id": str(it.get("id") or ""),
                "toolkit": slug,
                "status": status,
                "active": status in ("ACTIVE", "CONNECTED", "INITIALIZED", ""),
            })
        return {"ok": True, "configured": True, "accounts": accounts}
    except HTTPError as exc:
        return {"ok": False, "configured": True, "accounts": [], "status": exc.code, "error": f"Composio HTTP {exc.code}"}
    except URLError as exc:
        return {"ok": False, "configured": True, "accounts": [], "error": f"Composio unreachable: {exc.reason}"}
    except Exception as exc:
        return {"ok": False, "configured": True, "accounts": [], "error": str(exc)}


def fetch_connected_tools(
    conn: sqlite3.Connection | None = None,
    *,
    force_refresh: bool = False,
    per_toolkit_limit: int = 12,
    max_total: int = 36,
) -> list[dict[str, Any]]:
    """Return normalized SIMMU MCP tool definitions for Kirat's connected Composio apps."""
    api_key = get_api_key(conn)
    if not api_key:
        return []
    now = time.time()
    if not force_refresh and _TOOLS_CACHE["key_len"] == len(api_key) and (now - _TOOLS_CACHE["ts"]) < _CACHE_TTL_SEC:
        return list(_TOOLS_CACHE["tools"])

    acct_res = list_connected_accounts(conn)
    if not acct_res.get("ok"):
        return list(_TOOLS_CACHE["tools"]) if _TOOLS_CACHE["key_len"] == len(api_key) else []

    active_toolkits: list[str] = []
    for a in acct_res.get("accounts") or []:
        if a.get("active") and a.get("toolkit") and a["toolkit"] not in active_toolkits:
            active_toolkits.append(a["toolkit"])

    tools: list[dict[str, Any]] = []
    for tk in active_toolkits:
        if len(tools) >= max_total:
            break
        try:
            payload = _v3_get(api_key, "tools", {"toolkit_slug": tk, "limit": int(per_toolkit_limit)})
            items = payload.get("items") if isinstance(payload, dict) else []
            for item in items:
                if not isinstance(item, dict) or item.get("is_deprecated"):
                    continue
                slug = str(item.get("slug") or item.get("name") or "").strip()
                if not slug:
                    continue
                safe_name = "composio_" + slug.lower().replace("-", "_").replace(" ", "_")
                desc = str(item.get("description") or item.get("name") or f"Composio {tk} tool {slug}")[:240]
                tags = item.get("tags") if isinstance(item.get("tags"), list) else []
                guarded = is_write_action(slug, tags)
                tools.append({
                    "module_id": "composio",
                    "toolkit": tk,
                    "name": safe_name,
                    "composio_slug": slug,
                    "description": f"[Composio:{tk}] {desc}",
                    "parameters": _normalize_schema(item.get("input_parameters") or item.get("parameters")),
                    "tier": "guarded" if guarded else "autonomous",
                    "requires_network": True,
                })
                if len(tools) >= max_total:
                    break
        except Exception:
            continue

    _TOOLS_CACHE.update({"ts": now, "key_len": len(api_key), "tools": tools, "accounts": acct_res.get("accounts") or []})
    return tools


def execute_tool(conn: sqlite3.Connection | None, tool_name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute a Composio v3 tool via POST /api/v3/tools/execute/{slug}."""
    api_key = get_api_key(conn)
    if not api_key:
        return {"ok": False, "error": "COMPOSIO_API_KEY is not configured."}
    slug = tool_name.removeprefix("composio_").upper()
    url = f"{COMPOSIO_BASE_URL}/tools/execute/{slug}"
    body = json.dumps({"arguments": args or {}, "user_id": "default"}).encode("utf-8")
    req = Request(
        url,
        data=body,
        method="POST",
        headers={
            "x-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "SIMMU-MCP/1.4",
        },
    )
    try:
        with urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw) if raw.strip() else {}
            ok = bool(data.get("successful", True)) if isinstance(data, dict) else True
            return {"ok": ok, "tool": tool_name, "data": data, "error": "" if ok else str(data.get("error", "Composio tool failed"))}
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return {"ok": False, "tool": tool_name, "status": exc.code, "error": err_body[:400]}
    except URLError as exc:
        return {"ok": False, "tool": tool_name, "error": f"Composio unreachable: {exc.reason}"}
    except Exception as exc:
        return {"ok": False, "tool": tool_name, "error": str(exc)}
