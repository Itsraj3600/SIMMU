#!/usr/bin/env python3
"""Wajo Fo Remote MCP Client (Streamable HTTP + OAuth 2.1 PKCE) & Live Task Step Tracker for Simmu."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
import uuid
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

WAJO_MCP_URL = "https://mcp.api.wajo.ai/fo"
WAJO_OAUTH_AUTH_URL = "https://mcp.api.wajo.ai/oauth/authorize"
WAJO_OAUTH_TOKEN_URL = "https://mcp.api.wajo.ai/oauth/token"
WAJO_OAUTH_REGISTER_URL = "https://mcp.api.wajo.ai/oauth/register"
SIMMU_CALLBACK_URL = "https://simmu.kirxt.xyz/v1/mcp/wajo-fo/callback"

# Live in-memory progress tracker for Antigravity-style step updates (keyed by request_id)
_PROGRESS_LOCK = threading.Lock()
_PROGRESS_STORE: dict[str, dict[str, Any]] = {}


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS wajo_fo_oauth (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            client_id TEXT DEFAULT '',
            access_token TEXT DEFAULT '',
            refresh_token TEXT DEFAULT '',
            expires_at REAL DEFAULT 0,
            code_verifier TEXT DEFAULT '',
            oauth_state TEXT DEFAULT '',
            tools_json TEXT DEFAULT '[]',
            connected_at REAL DEFAULT 0
        )
        """
    )
    conn.execute("INSERT OR IGNORE INTO wajo_fo_oauth (id) VALUES (1)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS wajo_fo_pending_actions (
            action_id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            mailbox TEXT DEFAULT '',
            recipient TEXT DEFAULT '',
            subject TEXT DEFAULT '',
            body TEXT DEFAULT '',
            summary TEXT NOT NULL,
            tool_name TEXT NOT NULL,
            tool_args_json TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at REAL NOT NULL
        )
        """
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Live Antigravity-style progress tracker
# ---------------------------------------------------------------------------

def _cleanup_old_progress() -> None:
    cutoff = time.time() - 600
    stale = [k for k, v in _PROGRESS_STORE.items() if v.get("updated_at", 0) < cutoff]
    for k in stale:
        _PROGRESS_STORE.pop(k, None)


def start_progress(request_id: str, initial_label: str = "Reading message…") -> None:
    if not request_id:
        return
    with _PROGRESS_LOCK:
        _cleanup_old_progress()
        _PROGRESS_STORE[request_id] = {
            "request_id": request_id,
            "active_status": initial_label,
            "steps": [{"title": initial_label.rstrip("…."), "status": "in_progress"}],
            "done": False,
            "updated_at": time.time(),
        }


def update_progress(request_id: str, active_status: str, new_step: str | None = None, mark_prev_done: bool = True) -> None:
    if not request_id:
        return
    with _PROGRESS_LOCK:
        entry = _PROGRESS_STORE.get(request_id)
        if not entry:
            entry = {"request_id": request_id, "active_status": active_status, "steps": [], "done": False}
            _PROGRESS_STORE[request_id] = entry
        steps = entry["steps"]
        if mark_prev_done:
            for s in steps:
                if s["status"] == "in_progress":
                    s["status"] = "done"
        if new_step:
            steps.append({"title": new_step, "status": "in_progress"})
        entry["active_status"] = active_status
        entry["updated_at"] = time.time()


def finish_progress(request_id: str, failed: bool = False) -> list[dict[str, str]]:
    if not request_id:
        return []
    with _PROGRESS_LOCK:
        entry = _PROGRESS_STORE.get(request_id)
        if not entry:
            return []
        for s in entry["steps"]:
            if s["status"] == "in_progress":
                s["status"] = "failed" if failed else "done"
        entry["done"] = True
        entry["active_status"] = "Failed" if failed else "Done"
        entry["updated_at"] = time.time()
        return [dict(s) for s in entry["steps"]]


def get_progress(request_id: str) -> dict[str, Any]:
    with _PROGRESS_LOCK:
        entry = _PROGRESS_STORE.get(request_id)
        if not entry:
            return {"request_id": request_id, "active_status": "Thinking…", "steps": [], "done": False}
        return {
            "request_id": request_id,
            "active_status": entry["active_status"],
            "steps": [dict(s) for s in entry["steps"]],
            "done": entry["done"],
        }


# ---------------------------------------------------------------------------
# OAuth 2.1 + PKCE + Dynamic Client Registration for Wajo Fo MCP
# ---------------------------------------------------------------------------

def _http_json(url: str, method: str = "POST", data: bytes | None = None, headers: dict[str, str] | None = None, timeout: int = 25) -> tuple[int, dict[str, str], str]:
    req = Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urlopen(req, timeout=timeout) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, resp.read().decode("utf-8", errors="replace")
    except HTTPError as err:
        body = err.read().decode("utf-8", errors="replace") if err.fp else str(err)
        resp_headers = {k.lower(): v for k, v in (err.headers.items() if err.headers else [])}
        return err.code, resp_headers, body


def _ensure_client_id(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT client_id FROM wajo_fo_oauth WHERE id = 1").fetchone()
    if row and row[0]:
        return row[0]
    payload = json.dumps({
        "client_name": "Simmu Personal AI",
        "redirect_uris": [SIMMU_CALLBACK_URL],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "scope": "mcp",
    }).encode("utf-8")
    status, _, body = _http_json(
        WAJO_OAUTH_REGISTER_URL,
        method="POST",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    if status not in (200, 201):
        raise RuntimeError(f"Wajo OAuth client registration failed (HTTP {status}): {body[:200]}")
    parsed = json.loads(body)
    client_id = parsed.get("client_id", "")
    if not client_id:
        raise RuntimeError("Wajo OAuth registration did not return client_id")
    conn.execute("UPDATE wajo_fo_oauth SET client_id = ? WHERE id = 1", (client_id,))
    conn.commit()
    return client_id


def create_auth_url(conn: sqlite3.Connection) -> str:
    client_id = _ensure_client_id(conn)
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(24)
    conn.execute(
        "UPDATE wajo_fo_oauth SET code_verifier = ?, oauth_state = ? WHERE id = 1",
        (verifier, state),
    )
    conn.commit()
    params = urlencode({
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": SIMMU_CALLBACK_URL,
        "scope": "mcp",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "resource": "https://mcp.api.wajo.ai/mcp",
    })
    return f"{WAJO_OAUTH_AUTH_URL}?{params}"


def handle_oauth_callback(conn: sqlite3.Connection, code: str, state: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT client_id, code_verifier, oauth_state FROM wajo_fo_oauth WHERE id = 1"
    ).fetchone()
    if not row or not row[2] or not secrets.compare_digest(row[2], state):
        raise ValueError("Invalid or expired OAuth state. Please tap Connect Wajo Fo again from Simmu.")
    client_id, verifier = row[0], row[1]
    form = urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": SIMMU_CALLBACK_URL,
        "client_id": client_id,
        "code_verifier": verifier,
        "resource": "https://mcp.api.wajo.ai/mcp",
    }).encode("utf-8")
    status, _, body = _http_json(
        WAJO_OAUTH_TOKEN_URL,
        method="POST",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
    )
    if status not in (200, 201):
        raise RuntimeError(f"Wajo token exchange failed (HTTP {status}): {body[:250]}")
    tok = json.loads(body)
    access_token = tok.get("access_token", "")
    refresh_token = tok.get("refresh_token", "")
    expires_in = float(tok.get("expires_in", 3600))
    if not access_token:
        raise RuntimeError("Wajo token response missing access_token")
    expires_at = time.time() + max(60.0, expires_in - 60.0)
    conn.execute(
        """
        UPDATE wajo_fo_oauth
        SET access_token = ?, refresh_token = ?, expires_at = ?, oauth_state = '', code_verifier = '', connected_at = ?
        WHERE id = 1
        """,
        (access_token, refresh_token, expires_at, time.time()),
    )
    conn.commit()
    tools = []
    try:
        tools = fetch_mcp_tools(conn)
    except Exception:
        pass
    return {"connected": True, "tool_count": len(tools)}


def disconnect(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        UPDATE wajo_fo_oauth
        SET access_token = '', refresh_token = '', expires_at = 0, oauth_state = '', code_verifier = '', tools_json = '[]', connected_at = 0
        WHERE id = 1
        """
    )
    conn.commit()


def _get_valid_access_token(conn: sqlite3.Connection) -> str | None:
    row = conn.execute(
        "SELECT client_id, access_token, refresh_token, expires_at FROM wajo_fo_oauth WHERE id = 1"
    ).fetchone()
    if not row or not row[1]:
        return None
    client_id, access_token, refresh_token, expires_at = row
    if time.time() < float(expires_at or 0):
        return access_token
    if not refresh_token:
        return access_token
    form = urlencode({
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
        "resource": "https://mcp.api.wajo.ai/mcp",
    }).encode("utf-8")
    status, _, body = _http_json(
        WAJO_OAUTH_TOKEN_URL,
        method="POST",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
    )
    if status in (200, 201):
        tok = json.loads(body)
        new_access = tok.get("access_token", "")
        new_refresh = tok.get("refresh_token", refresh_token)
        expires_in = float(tok.get("expires_in", 3600))
        if new_access:
            conn.execute(
                "UPDATE wajo_fo_oauth SET access_token = ?, refresh_token = ?, expires_at = ? WHERE id = 1",
                (new_access, new_refresh, time.time() + max(60.0, expires_in - 60.0)),
            )
            conn.commit()
            return new_access
    return access_token


def get_status(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(
        "SELECT access_token, tools_json, connected_at FROM wajo_fo_oauth WHERE id = 1"
    ).fetchone()
    connected = bool(row and row[0])
    tools = []
    if row and row[1]:
        try:
            tools = json.loads(row[1])
        except Exception:
            tools = []
    return {
        "connected": connected,
        "tool_count": len(tools),
        "tools": [t.get("name", "") for t in tools if isinstance(t, dict) and t.get("name")],
        "connected_at": float(row[2] or 0) if row else 0,
        "endpoint": WAJO_MCP_URL,
    }


# ---------------------------------------------------------------------------
# Streamable HTTP MCP JSON-RPC 2.0 client
# ---------------------------------------------------------------------------

def _parse_mcp_response(content_type: str, body: str) -> dict[str, Any]:
    if "text/event-stream" in content_type.lower():
        last_obj: dict[str, Any] = {}
        for line in body.splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
                if raw and raw != "[DONE]":
                    try:
                        obj = json.loads(raw)
                        if isinstance(obj, dict):
                            last_obj = obj
                    except Exception:
                        pass
        return last_obj
    if not body.strip():
        return {}
    return json.loads(body)


def _mcp_rpc(token: str, method: str, params: dict[str, Any] | None = None, session_id: str | None = None, timeout: int = 180) -> tuple[dict[str, Any], str | None]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    payload = {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": method}
    if params is not None:
        payload["params"] = params
    status, resp_headers, body = _http_json(
        WAJO_MCP_URL,
        method="POST",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        timeout=timeout,
    )
    if status == 401:
        raise PermissionError("Wajo Fo session expired. Please reconnect Wajo Fo in Settings.")
    if status not in (200, 201, 202):
        raise RuntimeError(f"Wajo Fo MCP error (HTTP {status}): {body[:240]}")
    new_session = resp_headers.get("mcp-session-id") or session_id
    return _parse_mcp_response(resp_headers.get("content-type", ""), body), new_session


def _open_mcp_session(token: str) -> str | None:
    _, session_id = _mcp_rpc(
        token,
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "Simmu", "version": "0.9.5"},
        },
        timeout=30,
    )
    try:
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if session_id:
            headers["Mcp-Session-Id"] = session_id
        _http_json(
            WAJO_MCP_URL,
            method="POST",
            data=json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode("utf-8"),
            headers=headers,
            timeout=15,
        )
    except Exception:
        pass
    return session_id


def fetch_mcp_tools(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    token = _get_valid_access_token(conn)
    if not token:
        return []
    session_id = _open_mcp_session(token)
    resp, _ = _mcp_rpc(token, "tools/list", {}, session_id=session_id, timeout=30)
    tools = (resp.get("result") or {}).get("tools") or []
    conn.execute("UPDATE wajo_fo_oauth SET tools_json = ? WHERE id = 1", (json.dumps(tools),))
    conn.commit()
    return tools


def call_mcp_tool(
    conn: sqlite3.Connection,
    tool_name: str,
    arguments: dict[str, Any],
    timeout: int = 240,
    on_progress: Any = None,
    progress_token: str | None = None,
) -> str:
    token = _get_valid_access_token(conn)
    if not token:
        raise PermissionError("Wajo Fo is not connected yet. Open Settings -> Wajo Fo Agent to connect.")
    session_id = _open_mcp_session(token)
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    params: dict[str, Any] = {"name": tool_name, "arguments": arguments}
    if progress_token:
        params["_meta"] = {"progressToken": progress_token}
    payload = {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "tools/call", "params": params}
    req = Request(WAJO_MCP_URL, data=json.dumps(payload).encode("utf-8"), method="POST")
    for k, v in headers.items():
        req.add_header(k, v)

    final_resp: dict[str, Any] = {}
    try:
        with urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/event-stream" in ctype:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        continue
                    try:
                        obj = json.loads(data_str)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    method = obj.get("method", "")
                    if method in ("notifications/progress", "notifications/message"):
                        p = obj.get("params") or {}
                        msg = (
                            p.get("message")
                            or (p.get("data") if isinstance(p.get("data"), str) else None)
                            or (p.get("data", {}).get("message") if isinstance(p.get("data"), dict) else None)
                        )
                        if msg and on_progress:
                            try:
                                on_progress(str(msg).strip()[:140])
                            except Exception:
                                pass
                    elif "result" in obj or "error" in obj:
                        final_resp = obj
            else:
                raw_body = resp.read().decode("utf-8", errors="replace")
                final_resp = json.loads(raw_body) if raw_body.strip() else {}
    except HTTPError as err:
        body = err.read().decode("utf-8", errors="replace") if err.fp else str(err)
        if err.code == 401:
            raise PermissionError("Wajo Fo session expired. Please reconnect Wajo Fo in Settings.")
        raise RuntimeError(f"Wajo Fo MCP error (HTTP {err.code}): {body[:240]}")

    if "error" in final_resp:
        err = final_resp["error"]
        raise RuntimeError(err.get("message", str(err)) if isinstance(err, dict) else str(err))
    result = final_resp.get("result") or {}
    content = result.get("content")
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
        if parts:
            return "\n".join(parts)
    return json.dumps(result, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Intent detection + confirmation-gated email/action workflow
# ---------------------------------------------------------------------------

FO_INTENT_PATTERN = re.compile(
    r"\b("
    r"kijiji|facebook\s+marketplace|marketplace|shop\s+for|buy\s+me|order\s+me|browse\s+online|browse\s+the\s+web|find\s+deals|"
    r"check\s+(?:my\s+)?(?:inbox|emails?|gmail|mail)|clear\s+(?:random|spam|junk|promotional)?\s*emails?|"
    r"clean\s+(?:my\s+)?(?:inbox|emails?|mail)|unread\s+emails?|unreplied\s+emails?|"
    r"send\s+(?:an?\s+)?email|reply\s+to\s+(?:the\s+)?email|draft\s+(?:an?\s+)?email|email\s+my\s+boss|"
    r"cloud\s+storage|google\s+drive|dropbox|onedrive|"
    r"book\s+(?:a|an|me)|make\s+a\s+reservation|use\s+fo|us\s+fo|ask\s+fo|wajo\s+fo|with\s+fo|via\s+fo|"
    r"call\s+.+\b(?:ask|tell|talk|speak|punjabi|english|hindi|check|confirm|book|introduce|and|to|for|about)\b|"
    r"make\s+a\s+call|place\s+a\s+call|call\s+recording|last\s+call\s+transcript|fo\s+history"
    r")\b",
    re.IGNORECASE,
)

EMAIL_SEND_PATTERN = re.compile(
    r"\b(send\s+(?:an?\s+)?email|reply\s+to\s+(?:the\s+)?email|email\s+to|write\s+(?:an?\s+)?email\s+to)\b",
    re.IGNORECASE,
)

FO_CALL_PATTERN = re.compile(
    r"\b(make\s+a\s+call|place\s+a\s+call|(?:use|us|ask)\s+fo\b.*\bcall\b|"
    r"call\s+(?:my\s+|the\s+)?[^\n]{2,60}?\b(?:ask|tell|talk|speak|punjabi|english|hindi|check|confirm|book|introduce|and|to|for|about)\b)\b",
    re.IGNORECASE,
)

KIRAT_MAILBOXES = ("itsraj3600@gmail.com", "rajkiratsingh555@gmail.com")


def needs_wajo_fo(message: str) -> bool:
    return bool(FO_INTENT_PATTERN.search(message or ""))


def is_send_email_intent(message: str) -> bool:
    return bool(EMAIL_SEND_PATTERN.search(message or ""))


def is_fo_call_intent(message: str) -> bool:
    msg = (message or "").lower()
    if any(k in msg for k in ("asked her to call", "asked simmu to call", "when i ask simmu to call", "build an update", "build a update", "should automatically check")):
        return False
    return bool(FO_CALL_PATTERN.search(message or ""))


def fetch_latest_fo_transcript_and_recording(conn: sqlite3.Connection) -> str:
    """Fetch the most recent Fo conversation snippet to surface any post-call recording URL or transcript."""
    try:
        raw_list = call_mcp_tool(conn, "list_fo_conversations", {}, timeout=25)
        parsed = json.loads(raw_list) if raw_list.strip().startswith("{") or raw_list.strip().startswith("[") else None
        conv_id = None
        if isinstance(parsed, dict):
            convs = parsed.get("conversations") or parsed.get("items") or []
            if isinstance(convs, list) and convs and isinstance(convs[0], dict):
                conv_id = convs[0].get("id") or convs[0].get("conversationId")
        elif isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
            conv_id = parsed[0].get("id") or parsed[0].get("conversationId")
        if not conv_id:
            return ""
        raw_conv = call_mcp_tool(conn, "get_fo_conversation", {"conversationId": str(conv_id)}, timeout=25)
        urls = re.findall(r"https?://[^\s\"'<>)]+", raw_conv)
        rec_urls = [u for u in urls if any(k in u.lower() for k in ("record", "audio", ".mp3", ".wav", ".m4a", "call", "wajo"))]
        out_parts = []
        if rec_urls:
            out_parts.append("Call Recording: " + rec_urls[-1])
        if raw_conv:
            out_parts.append("Recent Fo Call Log:\n" + raw_conv[-2200:])
        return "\n\n".join(out_parts)
    except Exception:
        return ""


def create_pending_action(
    conn: sqlite3.Connection,
    conversation_id: str,
    kind: str,
    title: str,
    summary: str,
    tool_name: str,
    tool_args: dict[str, Any],
    mailbox: str = "",
    recipient: str = "",
    subject: str = "",
    body: str = "",
) -> dict[str, Any]:
    action_id = str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO wajo_fo_pending_actions
        (action_id, conversation_id, kind, title, mailbox, recipient, subject, body, summary, tool_name, tool_args_json, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
        """,
        (
            action_id, conversation_id, kind, title, mailbox, recipient, subject, body,
            summary, tool_name, json.dumps(tool_args), time.time(),
        ),
    )
    conn.commit()
    return {
        "action_id": action_id,
        "kind": kind,
        "title": title,
        "mailbox": mailbox,
        "recipient": recipient,
        "subject": subject,
        "body": body,
        "summary": summary,
    }


def ask_fo_with_live_progress(
    conn: sqlite3.Connection,
    message: str,
    request_id: str = "",
    max_wait_seconds: int = 210,
) -> str:
    """Call Wajo Fo's ask_fo and automatically poll get_fo_reply while streaming Fo's live progress lines."""
    if request_id:
        update_progress(request_id, "Sending task to Wajo Fo…", "Sent task to Wajo Fo")
    raw = call_mcp_tool(
        conn,
        "ask_fo",
        {"message": message},
        timeout=60,
        progress_token=request_id or None,
        on_progress=(lambda m: update_progress(request_id, m, m)) if request_id else None,
    )
    deadline = time.time() + max_wait_seconds
    last_progress = ""
    while True:
        parsed = None
        try:
            parsed = json.loads(raw)
        except Exception:
            return raw
        if not isinstance(parsed, dict):
            return raw
        status = str(parsed.get("status") or "").lower()
        reply = parsed.get("reply") or parsed.get("message") or parsed.get("text")
        progress_line = str(parsed.get("progress") or "").strip()
        conv_id = parsed.get("conversationId") or parsed.get("conversation_id")

        if status == "working":
            if progress_line and progress_line != last_progress:
                last_progress = progress_line
                if request_id:
                    update_progress(request_id, progress_line, progress_line)
            if time.time() >= deadline:
                return progress_line or "Wajo Fo is still working on this in the background."
            poll_args: dict[str, Any] = {"waitSeconds": 12}
            if conv_id:
                poll_args["conversationId"] = conv_id
            raw = call_mcp_tool(
                conn,
                "get_fo_reply",
                poll_args,
                timeout=30,
                progress_token=request_id or None,
                on_progress=(lambda m: update_progress(request_id, m, m)) if request_id else None,
            )
            continue

        if reply:
            return str(reply)
        return raw


def resolve_pending_action(
    conn: sqlite3.Connection,
    action_id: str,
    approve: bool,
    edited_mailbox: str | None = None,
    edited_subject: str | None = None,
    edited_body: str | None = None,
    request_id: str = "",
) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT kind, title, mailbox, recipient, subject, body, summary, tool_name, tool_args_json, status
        FROM wajo_fo_pending_actions WHERE action_id = ?
        """,
        (action_id,),
    ).fetchone()
    if not row:
        raise ValueError("Pending action not found.")
    kind, title, mailbox, recipient, subject, body, summary, tool_name, tool_args_json, status = row
    if status != "pending":
        raise ValueError(f"Action already {status}.")
    if not approve:
        conn.execute("UPDATE wajo_fo_pending_actions SET status = 'cancelled' WHERE action_id = ?", (action_id,))
        conn.commit()
        return {"status": "cancelled", "message": f"Cancelled: {title}"}

    final_mailbox = edited_mailbox if edited_mailbox is not None else mailbox
    final_subject = edited_subject if edited_subject is not None else subject
    final_body = edited_body if edited_body is not None else body
    args = json.loads(tool_args_json)

    if kind == "antigravity":
        import antigravity_orchestrator
        import simmu_power_suite
        target_machine = "kirats_pc" if (final_mailbox or "").lower() in ("kirats_pc", "kiratspc") else "homelab"
        job = antigravity_orchestrator.create_job(
            conn,
            target=target_machine,
            title=final_subject or title,
            prompt=final_body or summary,
            status="queued",
        )
        simmu_power_suite.log_audit(conn, "antigravity", f"Queued job {job['job_id'][:8]} for {target_machine}: {final_subject[:80]}")
        conn.execute("UPDATE wajo_fo_pending_actions SET status = 'executed' WHERE action_id = ?", (action_id,))
        conn.commit()
        if request_id:
            finish_progress(request_id)
        label = "KiratsPC Antigravity" if target_machine == "kirats_pc" else "Homelab Antigravity"
        return {
            "status": "executed",
            "message": f"Dispatched to {label} (Job #{job['job_id'][:8]}). I'll post a Proactive Alert card here as soon as Antigravity finishes!",
        }

    if request_id:
        start_progress(request_id, "Preparing call script…" if kind == "call" else "Sending email via Wajo Fo…")

    # Inject updated email/call details into the Fo tool prompt/args
    if "prompt" in args or "task" in args or "message" in args or "query" in args:
        key = next((k for k in ("message", "prompt", "task", "query") if k in args), "message")
        if kind == "email":
            args[key] = (
                f"Send this confirmed email now.\n"
                f"From mailbox: {final_mailbox or 'itsraj3600@gmail.com'}\n"
                f"To: {recipient}\n"
                f"Subject: {final_subject}\n"
                f"Body:\n{final_body}"
            )
        elif kind == "call":
            lang = final_mailbox or "English"
            args[key] = (
                f"Place a phone call right now on behalf of Kirat.\n"
                f"Who to call: {recipient}\n"
                f"Spoken language: {lang} (CRITICAL: speak naturally in {lang} like a real warm human — NO robotic phrasing, use natural conversational pauses and polite tone).\n"
                f"IVR / AI AGENT DETECTION RULE (CRITICAL): Listen carefully first until the other side finishes speaking. "
                f"Check if the call is answered by an automated IVR phone menu or another AI bot reciting menu options. "
                f"If it is an automated menu/IVR, DO NOT blurt out the order or script while it recites options—follow the menu prompt (press the right keypad option or ask for a live representative / order-taking agent) first, wait for confirmation that a human or actual order-taking agent is listening, and ONLY THEN speak clearly and naturally.\n"
                f"Goal: {final_subject}\n"
                f"Natural script / talking points:\n{final_body}\n\n"
                f"After the call finishes, return a clear summary, full transcript of what was said, and the call recording link."
            )
        else:
            args[key] = f"Execute this confirmed action now: {final_body or summary}"
    else:
        if final_mailbox:
            args["mailbox"] = final_mailbox
        if final_subject:
            args["subject"] = final_subject
        if final_body:
            args["body"] = final_body

    if tool_name == "ask_fo":
        key = next((k for k in ("message", "prompt", "task", "query") if k in args), "message")
        if kind == "call" and request_id:
            update_progress(request_id, "Placing live call via Wajo Fo…", "Placing live call via Wajo Fo")
        result_text = ask_fo_with_live_progress(conn, str(args.get(key) or summary), request_id=request_id)
        if kind == "call":
            if request_id:
                update_progress(request_id, "Fetching call recording & transcript…", "Fetching call recording & transcript")
            if "http" not in result_text.lower():
                extra = fetch_latest_fo_transcript_and_recording(conn)
                if extra:
                    result_text = result_text + "\n\n" + extra
    else:
        result_text = call_mcp_tool(conn, tool_name, args, timeout=240)
    if request_id:
        finish_progress(request_id)
    conn.execute("UPDATE wajo_fo_pending_actions SET status = 'executed' WHERE action_id = ?", (action_id,))
    conn.commit()
    return {"status": "executed", "message": result_text}


def pick_primary_fo_tool(tools: list[dict[str, Any]]) -> tuple[str, str]:
    """Return (tool_name, primary_arg_name) for the best general/task tool exposed by Wajo Fo MCP."""
    if not tools:
        return ("fo", "task")
    for preferred in ("ask_fo", "run_task", "create_task", "send_message", "fo", "delegate"):
        for t in tools:
            name = (t.get("name") or "").strip()
            if name.lower() == preferred or preferred in name.lower():
                props = ((t.get("inputSchema") or {}).get("properties") or {})
                arg_key = next((k for k in ("task", "prompt", "message", "instruction", "query", "input") if k in props), None)
                if not arg_key and props:
                    arg_key = next(iter(props.keys()))
                return (name, arg_key or "task")
    first = tools[0]
    props = ((first.get("inputSchema") or {}).get("properties") or {})
    arg_key = next(iter(props.keys()), "task")
    return (first.get("name") or "fo", arg_key)
