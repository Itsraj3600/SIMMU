#!/usr/bin/env python3
"""Category 1: Communication, Calendar & Productivity MCP Tools for SIMMU.

Modules:
- gmail (extends wajo_fo_mcp.py)
- google_calendar (OAuth2 Calendar API v3)
- google_contacts (Google People API)
- google_tasks_notes (Tasks API + local SQLite notes/reminders CRUD)
- telegram_bot (Telegram Bot HTTP API)
- discord_webhook (Discord HTTP POST embeds/alerts)
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _get_secret(conn: sqlite3.Connection, key_name: str, env_var: str = "") -> str:
    if conn is not None:
        try:
            row = conn.execute(
                "SELECT secret_value FROM simmu_integrations WHERE key_name = ?",
                (key_name,),
            ).fetchone()
            if row and (row[0] or "").strip():
                return row[0].strip()
        except sqlite3.Error:
            pass
    if env_var:
        val = os.environ.get(env_var, "").strip()
        if val:
            return val
    return ""


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    timeout: int = 12,
) -> dict[str, Any]:
    hdrs = {"Accept": "application/json", "User-Agent": "SIMMU-MCP/1.3"}
    if headers:
        hdrs.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = Request(url, data=data, method=method, headers=hdrs)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw.strip():
                return {"ok": True, "status": resp.status}
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {"text": raw[:4000]}
            return {"ok": True, "status": resp.status, "data": parsed}
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return {"ok": False, "status": exc.code, "error": err_body[:400]}
    except URLError as exc:
        return {"ok": False, "status": 0, "error": str(exc.reason)}
    except Exception as exc:
        return {"ok": False, "status": 0, "error": str(exc)}


def init_notes_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_local_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '',
            due_at TEXT DEFAULT NULL,
            completed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


# ---------------------------------------------------------------------------
# 1. Gmail (delegates to wajo_fo_mcp when configured)
# ---------------------------------------------------------------------------
def _gmail_imap_smtp_execute(
    email_addr: str,
    app_password: str,
    action: str,
    args: dict[str, Any],
) -> dict[str, Any]:
    """100% native Gmail IMAP (993) + SMTP (587) fallback using Gmail App Password."""
    import email
    import imaplib
    import smtplib
    from email.message import EmailMessage

    if action in ("list", "search"):
        q = str(args.get("query") or "").strip()
        max_results = max(1, min(int(args.get("max_results", 10)), 25))
        with imaplib.IMAP4_SSL("imap.gmail.com", 993) as imap:
            imap.login(email_addr, app_password)
            imap.select("INBOX", readonly=True)
            criteria = f'(TEXT "{q}")' if q else "ALL"
            typ, data = imap.search(None, criteria)
            if typ != "OK":
                return {"ok": False, "error": "IMAP search failed"}
            ids = (data[0] or b"").split()[-max_results:]
            messages = []
            for mid in reversed(ids):
                t2, msg_data = imap.fetch(mid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                if t2 != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                    continue
                hdr = email.message_from_bytes(msg_data[0][1])
                messages.append({
                    "id": mid.decode("ascii", errors="ignore"),
                    "from": str(hdr.get("From", "")),
                    "subject": str(hdr.get("Subject", "")),
                    "date": str(hdr.get("Date", "")),
                })
            return {"ok": True, "via": "imap", "count": len(messages), "messages": messages}

    if action == "read":
        msg_id = str(args.get("message_id") or "").strip()
        if not msg_id:
            return {"ok": False, "error": "message_id is required"}
        with imaplib.IMAP4_SSL("imap.gmail.com", 993) as imap:
            imap.login(email_addr, app_password)
            imap.select("INBOX", readonly=True)
            typ, msg_data = imap.fetch(msg_id.encode("ascii"), "(RFC822)")
            if typ != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                return {"ok": False, "error": f"Message {msg_id} not found"}
            msg = email.message_from_bytes(msg_data[0][1])
            body_txt = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain" and not part.get("Content-Disposition"):
                        payload = part.get_payload(decode=True)
                        if payload:
                            body_txt = payload.decode("utf-8", errors="replace")
                            break
            else:
                payload = msg.get_payload(decode=True)
                body_txt = payload.decode("utf-8", errors="replace") if payload else ""
            return {
                "ok": True,
                "via": "imap",
                "id": msg_id,
                "from": str(msg.get("From", "")),
                "subject": str(msg.get("Subject", "")),
                "date": str(msg.get("Date", "")),
                "body": body_txt[:4000],
            }

    if action == "draft":
        to_addr = str(args.get("to") or "").strip()
        subj = str(args.get("subject") or "").strip()
        body_txt = str(args.get("body") or "")
        msg = EmailMessage()
        msg["From"] = email_addr
        msg["To"] = to_addr
        msg["Subject"] = subj
        msg.set_content(body_txt)
        with imaplib.IMAP4_SSL("imap.gmail.com", 993) as imap:
            imap.login(email_addr, app_password)
            imap.append("[Gmail]/Drafts", "\\Draft", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
        return {"ok": True, "via": "imap", "status": "draft_saved", "to": to_addr, "subject": subj}

    if action == "send":
        to_addr = str(args.get("to") or "").strip()
        subj = str(args.get("subject") or "").strip()
        body_txt = str(args.get("body") or "")
        if not to_addr:
            return {"ok": False, "error": "to address is required"}
        msg = EmailMessage()
        msg["From"] = email_addr
        msg["To"] = to_addr
        msg["Subject"] = subj
        msg.set_content(body_txt)
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as smtp:
            smtp.starttls()
            smtp.login(email_addr, app_password)
            smtp.send_message(msg)
        return {"ok": True, "via": "smtp", "status": "sent", "to": to_addr, "subject": subj}

    return {"ok": False, "error": f"Unsupported Gmail IMAP/SMTP action: {action}"}


def _get_google_token(conn: sqlite3.Connection, legacy_key: str, legacy_env: str = "") -> str:
    try:
        import oauth_manager
        tok = oauth_manager.get_access_token(conn, "google")
        if tok:
            return tok
    except Exception:
        pass
    return _get_secret(conn, legacy_key, legacy_env)


def gmail_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        import wajo_fo_mcp
    except ImportError:
        wajo_fo_mcp = None
    token = _get_google_token(conn, "gmail_oauth_token", "GMAIL_OAUTH_TOKEN")
    if wajo_fo_mcp and hasattr(wajo_fo_mcp, "call_tool"):
        try:
            return {"ok": True, "result": wajo_fo_mcp.call_tool(f"gmail_{action}", args)}
        except Exception:
            pass
    if not token:
        email_addr = _get_secret(conn, "gmail_email", "GMAIL_EMAIL")
        app_pw = _get_secret(conn, "gmail_app_password", "GMAIL_APP_PASSWORD")
        if email_addr and app_pw:
            try:
                return _gmail_imap_smtp_execute(email_addr, app_pw, action, args)
            except Exception as exc:
                return {"ok": False, "error": f"Gmail IMAP/SMTP error: {exc}"}
        return {"ok": False, "error": "Gmail not configured. Connect Google OAuth or save gmail_email + gmail_app_password."}
    headers = {"Authorization": f"Bearer {token}"}
    if action in ("list", "search"):
        q = urlencode({"q": args.get("query", ""), "maxResults": int(args.get("max_results", 10))})
        return _http_json(f"https://gmail.googleapis.com/gmail/v1/users/me/messages?{q}", headers=headers)
    if action == "read":
        msg_id = args.get("message_id", "")
        return _http_json(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{msg_id}", headers=headers)
    if action == "draft":
        raw_msg = args.get("raw", "")
        return _http_json(
            "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
            method="POST",
            headers=headers,
            body={"message": {"raw": raw_msg}},
        )
    if action == "send":
        raw_msg = args.get("raw", "")
        return _http_json(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            method="POST",
            headers=headers,
            body={"raw": raw_msg},
        )
    return {"ok": False, "error": f"Unsupported gmail action: {action}"}


# ---------------------------------------------------------------------------
# 2. Google Calendar (Calendar API v3)
# ---------------------------------------------------------------------------
def calendar_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    token = _get_google_token(conn, "google_calendar_oauth_token", "GOOGLE_CALENDAR_OAUTH_TOKEN")
    if not token:
        return {"ok": False, "error": "Google Calendar OAuth2 token not configured."}
    headers = {"Authorization": f"Bearer {token}"}
    cal_id = args.get("calendar_id", "primary")
    if action == "list_events":
        params = {
            "maxResults": int(args.get("max_results", 15)),
            "singleEvents": "true",
            "orderBy": "startTime",
            "timeMin": args.get("time_min") or datetime.now(timezone.utc).isoformat(),
        }
        return _http_json(
            f"https://www.googleapis.com/calendar/v3/calendars/{cal_id}/events?{urlencode(params)}",
            headers=headers,
        )
    if action == "free_busy":
        body = {
            "timeMin": args.get("time_min") or datetime.now(timezone.utc).isoformat(),
            "timeMax": args.get("time_max") or datetime.now(timezone.utc).isoformat(),
            "items": [{"id": cal_id}],
        }
        return _http_json("https://www.googleapis.com/calendar/v3/freeBusy", method="POST", headers=headers, body=body)
    if action == "create_event":
        event = {
            "summary": args.get("summary", "Untitled Event"),
            "description": args.get("description", ""),
            "start": {"dateTime": args["start"]},
            "end": {"dateTime": args["end"]},
        }
        return _http_json(
            f"https://www.googleapis.com/calendar/v3/calendars/{cal_id}/events",
            method="POST",
            headers=headers,
            body=event,
        )
    if action == "delete_event":
        ev_id = args.get("event_id", "")
        return _http_json(
            f"https://www.googleapis.com/calendar/v3/calendars/{cal_id}/events/{ev_id}",
            method="DELETE",
            headers=headers,
        )
    return {"ok": False, "error": f"Unsupported calendar action: {action}"}


# ---------------------------------------------------------------------------
# 3. Google Contacts (People API)
# ---------------------------------------------------------------------------
def contacts_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    token = _get_google_token(conn, "google_contacts_oauth_token", "GOOGLE_CONTACTS_OAUTH_TOKEN")
    if not token:
        return {"ok": False, "error": "Google Contacts OAuth2 token not configured."}
    headers = {"Authorization": f"Bearer {token}"}
    if action == "search":
        q = urlencode({"query": args.get("query", ""), "readMask": "names,emailAddresses,phoneNumbers"})
        return _http_json(f"https://people.googleapis.com/v1/people:searchContacts?{q}", headers=headers)
    return {"ok": False, "error": f"Unsupported contacts action: {action}"}


# ---------------------------------------------------------------------------
# 4. Google Tasks & Local SQLite Notes/Reminders
# ---------------------------------------------------------------------------
def tasks_notes_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    init_notes_db(conn)
    now = datetime.now(timezone.utc).isoformat()
    if action == "list_notes":
        rows = conn.execute(
            "SELECT id, title, body, tags, due_at, completed, created_at, updated_at "
            "FROM simmu_local_notes ORDER BY updated_at DESC LIMIT ?",
            (int(args.get("limit", 50)),),
        ).fetchall()
        return {
            "ok": True,
            "notes": [
                {
                    "id": r[0], "title": r[1], "body": r[2], "tags": r[3],
                    "due_at": r[4], "completed": bool(r[5]),
                    "created_at": r[6], "updated_at": r[7],
                }
                for r in rows
            ],
        }
    if action == "create_note":
        title = str(args.get("title", "")).strip() or "Untitled Note"
        body = str(args.get("body", "")).strip()
        tags = str(args.get("tags", "")).strip()
        due_at = args.get("due_at")
        cur = conn.execute(
            "INSERT INTO simmu_local_notes(title, body, tags, due_at, completed, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, 0, ?, ?)",
            (title, body, tags, due_at, now, now),
        )
        conn.commit()
        return {"ok": True, "id": cur.lastrowid, "title": title, "created_at": now}
    if action == "complete_note":
        note_id = int(args.get("id", 0))
        conn.execute("UPDATE simmu_local_notes SET completed = 1, updated_at = ? WHERE id = ?", (now, note_id))
        conn.commit()
        return {"ok": True, "id": note_id, "completed": True}
    if action == "delete_note":
        note_id = int(args.get("id", 0))
        conn.execute("DELETE FROM simmu_local_notes WHERE id = ?", (note_id,))
        conn.commit()
        return {"ok": True, "id": note_id, "deleted": True}
    if action == "google_tasks_list":
        token = _get_google_token(conn, "google_tasks_oauth_token", "GOOGLE_TASKS_OAUTH_TOKEN")
        if not token:
            return {"ok": False, "error": "Google Tasks OAuth token not configured."}
        return _http_json(
            "https://tasks.googleapis.com/tasks/v1/lists/@default/tasks?maxResults=25",
            headers={"Authorization": f"Bearer {token}"},
        )
    if action == "google_tasks_create":
        token = _get_google_token(conn, "google_tasks_oauth_token", "GOOGLE_TASKS_OAUTH_TOKEN")
        if not token:
            return {"ok": False, "error": "Google Tasks OAuth token not configured."}
        body = {"title": str(args.get("title") or "Untitled Task")}
        if args.get("notes"):
            body["notes"] = str(args["notes"])
        if args.get("due"):
            body["due"] = str(args["due"])
        return _http_json(
            "https://tasks.googleapis.com/tasks/v1/lists/@default/tasks",
            method="POST",
            headers={"Authorization": f"Bearer {token}"},
            body=body,
        )
    if action == "google_tasks_complete":
        token = _get_google_token(conn, "google_tasks_oauth_token", "GOOGLE_TASKS_OAUTH_TOKEN")
        if not token:
            return {"ok": False, "error": "Google Tasks OAuth token not configured."}
        tid = str(args.get("task_id") or "").strip()
        if not tid:
            return {"ok": False, "error": "task_id is required"}
        return _http_json(
            f"https://tasks.googleapis.com/tasks/v1/lists/@default/tasks/{tid}",
            method="PATCH",
            headers={"Authorization": f"Bearer {token}"},
            body={"status": "completed"},
        )
    return {"ok": False, "error": f"Unsupported tasks_notes action: {action}"}


# ---------------------------------------------------------------------------
# 5. Telegram Bot HTTP API
# ---------------------------------------------------------------------------
def telegram_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    bot_token = _get_secret(conn, "telegram_bot_token", "TELEGRAM_BOT_TOKEN")
    if not bot_token:
        return {"ok": False, "error": "Telegram Bot token not configured."}
    base = f"https://api.telegram.org/bot{bot_token}"
    if action == "get_me":
        return _http_json(f"{base}/getMe")
    if action == "get_updates":
        offset = int(args.get("offset", 0))
        return _http_json(f"{base}/getUpdates?offset={offset}&limit=20")
    if action == "send_message":
        chat_id = args.get("chat_id") or _get_secret(conn, "telegram_default_chat_id", "TELEGRAM_CHAT_ID")
        if not chat_id:
            return {"ok": False, "error": "chat_id is required."}
        return _http_json(
            f"{base}/sendMessage",
            method="POST",
            body={"chat_id": chat_id, "text": str(args.get("text", ""))[:4000]},
        )
    return {"ok": False, "error": f"Unsupported telegram action: {action}"}


# ---------------------------------------------------------------------------
# 6. Discord Webhook
# ---------------------------------------------------------------------------
def discord_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    webhook_url = args.get("webhook_url") or _get_secret(conn, "discord_webhook_url", "DISCORD_WEBHOOK_URL")
    if not webhook_url:
        return {"ok": False, "error": "Discord webhook URL not configured."}
    if action == "send_alert":
        payload: dict[str, Any] = {"content": str(args.get("content", ""))[:2000]}
        if args.get("embed_title"):
            payload["embeds"] = [{
                "title": str(args["embed_title"])[:256],
                "description": str(args.get("embed_description", ""))[:2000],
                "color": int(args.get("color", 0x3B82F6)),
            }]
        return _http_json(webhook_url, method="POST", body=payload)
    return {"ok": False, "error": f"Unsupported discord action: {action}"}
