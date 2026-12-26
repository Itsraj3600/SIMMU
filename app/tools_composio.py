#!/usr/bin/env python3
"""Optional Composio v3 MCP Bridge Hook for SIMMU.

If Kirat configures a COMPOSIO_API_KEY in Settings (stored in
`simmu_integrations` as `composio_api_key` or env `COMPOSIO_API_KEY`),
SIMMU automatically discovers his connected Composio OAuth accounts,
prioritizes core tools per toolkit, sanitizes JSON schemas for Gemini/Groq,
and executes tools using each account's real `connected_account_id` and `user_id`.
All write/send/delete actions are marked `guarded`.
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
_TOOLS_CACHE: dict[str, Any] = {
    "ts": 0.0,
    "key_len": 0,
    "tools": [],
    "accounts": [],
    "accounts_by_toolkit": {},
}

_WRITE_KEYWORDS = (
    "send", "delete", "create", "update", "post", "write", "remove",
    "trash", "move", "upload", "modify", "patch", "put", "reply", "forward",
    "archive", "star", "label", "cancel", "merge", "close", "push",
)

# High-priority core tools per connected toolkit (fetched before alphabetical tail)
PRIORITY_TOOLS_BY_TOOLKIT: dict[str, list[str]] = {
    "gmail": [
        "GMAIL_FETCH_EMAILS",
        "GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID",
        "GMAIL_LIST_THREADS",
        "GMAIL_CREATE_EMAIL_DRAFT",
        "GMAIL_SEND_EMAIL",
    ],
    "github": [
        "GITHUB_LIST_REPOSITORIES_FOR_THE_AUTHENTICATED_USER",
        "GITHUB_LIST_WORKFLOW_RUNS_FOR_A_REPOSITORY",
        "GITHUB_LIST_REPOSITORY_ISSUES",
        "GITHUB_GET_REPOSITORY_CONTENT",
        "GITHUB_GET_A_COMMIT",
        "GITHUB_SEARCH_REPOSITORIES",
        "GITHUB_LIST_PULL_REQUESTS",
    ],
    "googlecalendar": [
        "GOOGLECALENDAR_FIND_EVENT",
        "GOOGLECALENDAR_LIST_CALENDARS",
        "GOOGLECALENDAR_CREATE_EVENT",
        "GOOGLECALENDAR_DELETE_EVENT",
    ],
    "googledrive": [
        "GOOGLEDRIVE_FIND_FILE",
        "GOOGLEDRIVE_LIST_FILES",
        "GOOGLEDRIVE_GET_FILE_METADATA",
    ],
    "onedrive": [
        "ONEDRIVE_LIST_ITEMS",
        "ONEDRIVE_SEARCH_ITEMS",
    ],
}

# Maps SIMMU built-in module_id -> Composio toolkit slug(s)
MODULE_TO_COMPOSIO_TOOLKITS: dict[str, tuple[str, ...]] = {
    "gmail": ("gmail",),
    "github": ("github",),
    "google_calendar": ("googlecalendar", "google_calendar"),
    "google_drive": ("googledrive", "google_drive"),
    "microsoft_onedrive": ("onedrive", "microsoft_onedrive"),
}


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


def _sanitize_schema_node(node: Any) -> dict[str, Any]:
    """Strip JSON Schema fields unsupported by Gemini 2.5 Flash / Groq."""
    if not isinstance(node, dict):
        return {"type": "string"}
    # Handle anyOf / oneOf by picking first non-null branch
    for combo_key in ("anyOf", "oneOf"):
        if isinstance(node.get(combo_key), list) and node[combo_key]:
            for branch in node[combo_key]:
                if isinstance(branch, dict) and branch.get("type") != "null":
                    merged = dict(branch)
                    if node.get("description") and not merged.get("description"):
                        merged["description"] = node["description"]
                    return _sanitize_schema_node(merged)
    t = str(node.get("type") or "string").lower()
    if t not in ("object", "array", "string", "integer", "number", "boolean"):
        t = "string"
    out: dict[str, Any] = {"type": t}
    if node.get("description"):
        out["description"] = str(node["description"])[:200]
    if t == "object":
        raw_props = node.get("properties") if isinstance(node.get("properties"), dict) else {}
        clean_props = {k: _sanitize_schema_node(v) for k, v in raw_props.items() if isinstance(k, str)}
        out["properties"] = clean_props
        raw_req = node.get("required") if isinstance(node.get("required"), list) else []
        req = [r for r in raw_req if isinstance(r, str) and r in clean_props]
        if req:
            out["required"] = req
    elif t == "array":
        out["items"] = _sanitize_schema_node(node.get("items") or {"type": "string"})
    elif isinstance(node.get("enum"), list) and node["enum"]:
        enum_vals = [str(v) for v in node["enum"] if v is not None][:20]
        if enum_vals:
            out["enum"] = enum_vals
    return out


def _normalize_schema(raw_params: Any) -> dict[str, Any]:
    if isinstance(raw_params, dict):
        sanitized = _sanitize_schema_node(raw_params)
        if sanitized.get("type") == "object":
            sanitized.setdefault("properties", {})
            sanitized.setdefault("required", [])
            return sanitized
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
    """Return active connected Composio accounts with real id & user_id (never exposes API key)."""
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
            user_id = str(it.get("user_id") or it.get("entity_id") or "default").strip()
            accounts.append({
                "id": str(it.get("id") or ""),
                "user_id": user_id,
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


def get_connected_toolkits(conn: sqlite3.Connection | None = None) -> set[str]:
    """Return lowercase toolkit slugs that have at least one active connected Composio account."""
    if not is_configured(conn):
        return set()
    now = time.time()
    api_key = get_api_key(conn)
    if _TOOLS_CACHE["key_len"] == len(api_key) and (now - _TOOLS_CACHE["ts"]) < _CACHE_TTL_SEC:
        return set(_TOOLS_CACHE.get("accounts_by_toolkit", {}).keys())
    acct_res = list_connected_accounts(conn)
    if not acct_res.get("ok"):
        return set()
    return {a["toolkit"] for a in (acct_res.get("accounts") or []) if a.get("active") and a.get("toolkit")}


def _pick_prioritized_items(tk: str, items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    priority = PRIORITY_TOOLS_BY_TOOLKIT.get(tk, [])
    by_slug = {}
    ordered_rest = []
    for item in items:
        if not isinstance(item, dict) or item.get("is_deprecated"):
            continue
        slug = str(item.get("slug") or item.get("name") or "").strip()
        if not slug:
            continue
        by_slug[slug.upper()] = item
        ordered_rest.append(item)

    chosen: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p_slug in priority:
        hit = by_slug.get(p_slug.upper())
        if hit is not None:
            chosen.append(hit)
            seen.add(p_slug.upper())
    for item in ordered_rest:
        if len(chosen) >= limit:
            break
        slug = str(item.get("slug") or item.get("name") or "").strip().upper()
        if slug not in seen:
            chosen.append(item)
            seen.add(slug)
    return chosen[:limit]


def fetch_connected_tools(
    conn: sqlite3.Connection | None = None,
    *,
    force_refresh: bool = False,
    per_toolkit_limit: int = 10,
    max_total: int = 36,
) -> list[dict[str, Any]]:
    """Return normalized, prioritized SIMMU MCP tool definitions for Kirat's connected Composio apps."""
    api_key = get_api_key(conn)
    if not api_key:
        return []
    now = time.time()
    if not force_refresh and _TOOLS_CACHE["key_len"] == len(api_key) and (now - _TOOLS_CACHE["ts"]) < _CACHE_TTL_SEC:
        return list(_TOOLS_CACHE["tools"])

    acct_res = list_connected_accounts(conn)
    if not acct_res.get("ok"):
        return list(_TOOLS_CACHE["tools"]) if _TOOLS_CACHE["key_len"] == len(api_key) else []

    accounts_by_toolkit: dict[str, list[dict[str, Any]]] = {}
    for a in acct_res.get("accounts") or []:
        if a.get("active") and a.get("toolkit"):
            accounts_by_toolkit.setdefault(a["toolkit"], []).append(a)

    tools: list[dict[str, Any]] = []
    for tk in accounts_by_toolkit:
        if len(tools) >= max_total:
            break
        try:
            payload = _v3_get(api_key, "tools", {"toolkit_slug": tk, "limit": 100})
            raw_items = payload.get("items") if isinstance(payload, dict) else []
            items = _pick_prioritized_items(tk, raw_items, per_toolkit_limit)
            for item in items:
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

    _TOOLS_CACHE.update({
        "ts": now,
        "key_len": len(api_key),
        "tools": tools,
        "accounts": acct_res.get("accounts") or [],
        "accounts_by_toolkit": accounts_by_toolkit,
    })
    return tools


def _resolve_account_for_slug(conn: sqlite3.Connection | None, slug: str, requested_account_id: str = "") -> dict[str, Any] | None:
    tk_prefix = slug.split("_", 1)[0].lower() if "_" in slug else ""
    by_tk = _TOOLS_CACHE.get("accounts_by_toolkit") or {}
    if not by_tk:
        acct_res = list_connected_accounts(conn)
        if acct_res.get("ok"):
            for a in acct_res.get("accounts") or []:
                if a.get("active") and a.get("toolkit"):
                    by_tk.setdefault(a["toolkit"], []).append(a)
    candidates = by_tk.get(tk_prefix) or []
    if requested_account_id:
        for c in candidates:
            if c.get("id") == requested_account_id:
                return c
    return candidates[0] if candidates else None


def execute_tool(conn: sqlite3.Connection | None, tool_name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute a Composio v3 tool via POST /api/v3/tools/execute/{slug} using real account ID & user_id."""
    api_key = get_api_key(conn)
    if not api_key:
        return {"ok": False, "error": "COMPOSIO_API_KEY is not configured."}
    slug = tool_name.removeprefix("composio_").upper()
    clean_args = dict(args or {})
    req_acct_id = str(clean_args.pop("connected_account_id", "") or "").strip()
    acct = _resolve_account_for_slug(conn, slug, req_acct_id)

    exec_payload: dict[str, Any] = {"arguments": clean_args}
    if acct:
        if acct.get("id"):
            exec_payload["connected_account_id"] = acct["id"]
        exec_payload["user_id"] = acct.get("user_id") or "default"
    else:
        exec_payload["user_id"] = "default"

    url = f"{COMPOSIO_BASE_URL}/tools/execute/{slug}"
    req = Request(
        url,
        data=json.dumps(exec_payload).encode("utf-8"),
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
