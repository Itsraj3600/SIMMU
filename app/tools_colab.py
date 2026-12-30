#!/usr/bin/env python3
"""Google Colab REST & Hosted MCP Integration for S.I.M.M.U.

Uses Kirat's native Google OAuth2 token (`oauth_manager.get_access_token(conn, "google")`)
with scope `https://www.googleapis.com/auth/colaboratory` to talk directly to:
- REST API: https://colaboratory.googleapis.com/v1beta
- Hosted MCP: https://colaboratory.googleapis.com/mcp
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

COLAB_REST_BASE = "https://colaboratory.googleapis.com/v1beta"
COLAB_MCP_URL = "https://colaboratory.googleapis.com/mcp"


def _get_token(conn: sqlite3.Connection) -> str:
    try:
        import oauth_manager
        tok = oauth_manager.get_access_token(conn, "google")
        if tok:
            return tok
    except Exception:
        pass
    try:
        row = conn.execute(
            "SELECT secret_value FROM simmu_integrations WHERE key_name = 'colab_oauth_token'"
        ).fetchone()
        if row and (row[0] or "").strip():
            return row[0].strip()
    except sqlite3.Error:
        pass
    return ""


def _http_json(
    url: str,
    *,
    method: str = "GET",
    token: str,
    body: dict[str, Any] | None = None,
    timeout: int = 20,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "SIMMU-Colab-MCP/1.4",
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data, method=method, headers=headers)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw.strip():
                return {"ok": True, "status": resp.status}
            try:
                return {"ok": True, "status": resp.status, "data": json.loads(raw)}
            except json.JSONDecodeError:
                return {"ok": True, "status": resp.status, "text": raw[:4000]}
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        hint = ""
        if exc.code in (401, 403):
            hint = " Re-connect Google in SIMMU Connectors to grant the new Google Colab scope."
        return {"ok": False, "status": exc.code, "error": f"{err_body[:400]}{hint}"}
    except URLError as exc:
        return {"ok": False, "status": 0, "error": str(exc.reason)}
    except Exception as exc:
        return {"ok": False, "status": 0, "error": str(exc)}


def colab_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    token = _get_token(conn)
    if not token:
        return {
            "ok": False,
            "error": "Google OAuth token not configured. Connect Google in SIMMU Connectors.",
        }

    if action == "list_specs":
        return _http_json(f"{COLAB_REST_BASE}/runtimespecs", token=token)

    if action == "list_runtimes":
        return _http_json(f"{COLAB_REST_BASE}/runtimes", token=token)

    if action == "create_runtime":
        accel = str(args.get("accelerator") or "T4").strip().upper()
        payload: dict[str, Any] = {}
        if accel and accel != "CPU":
            payload["accelerator"] = accel
        if args.get("machine_type"):
            payload["machineType"] = str(args["machine_type"])
        return _http_json(f"{COLAB_REST_BASE}/runtimes", method="POST", token=token, body=payload, timeout=30)

    if action == "delete_runtime":
        rid = str(args.get("runtime_id") or "").strip()
        if not rid:
            return {"ok": False, "error": "runtime_id is required"}
        return _http_json(f"{COLAB_REST_BASE}/runtimes/{rid}", method="DELETE", token=token)

    if action == "mcp_call":
        mcp_method = str(args.get("method") or "tools/list").strip()
        tool_name = str(args.get("tool_name") or "").strip()
        tool_args = args.get("arguments") if isinstance(args.get("arguments"), dict) else {}
        if tool_name:
            rpc_body = {
                "jsonrpc": "2.0",
                "id": uuid.uuid4().hex[:8],
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": tool_args},
            }
        else:
            rpc_body = {
                "jsonrpc": "2.0",
                "id": uuid.uuid4().hex[:8],
                "method": mcp_method,
                "params": tool_args,
            }
        return _http_json(COLAB_MCP_URL, method="POST", token=token, body=rpc_body, timeout=35)

    return {"ok": False, "error": f"Unsupported google_colab action: {action}"}
