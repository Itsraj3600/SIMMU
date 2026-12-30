#!/usr/bin/env python3
"""Multi-Account OAuth2 Manager for SIMMU (Google, Microsoft, GitHub).

Stores connected accounts and refresh tokens in SQLite (`oauth_accounts`)
and surfaces connected account counts to `mcp_registry.py`.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sqlite3
import time
import uuid
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GOOGLE_SCOPES = " ".join([
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/contacts.readonly",
    "https://www.googleapis.com/auth/tasks",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/colaboratory",
])

MICROSOFT_SCOPES = "Files.ReadWrite User.Read offline_access"
GITHUB_SCOPES = "repo read:user workflow"


def _secret(name: str, default: str = "", conn: sqlite3.Connection | None = None) -> str:
    if conn is not None:
        try:
            row = conn.execute(
                "SELECT secret_value FROM simmu_integrations WHERE key_name = ?",
                (name.lower(),),
            ).fetchone()
            if row and (row[0] or "").strip():
                return row[0].strip()
        except sqlite3.Error:
            pass
    env_val = os.environ.get(name.upper(), "").strip()
    if env_val:
        return env_val
    for base in ("/run/secrets", "/opt/homelab/secrets/simmu"):
        path = f"{base}/{name.lower()}"
        try:
            with open(path, "r", encoding="utf-8") as fh:
                v = fh.read().strip()
                if v:
                    return v
        except OSError:
            pass
    return default


def _obfuscate_token(token: str) -> str:
    """Lightweight keyed XOR + base64 at-rest protection using server key."""
    if not token:
        return ""
    key = hashlib.sha256(_secret("simmu_api_token", "simmu-local-vault-key").encode("utf-8")).digest()
    raw = token.encode("utf-8")
    xored = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
    return "enc1:" + base64.urlsafe_b64encode(xored).decode("ascii")


def _deobfuscate_token(stored: str) -> str:
    if not stored:
        return ""
    if not stored.startswith("enc1:"):
        return stored
    key = hashlib.sha256(_secret("simmu_api_token", "simmu-local-vault-key").encode("utf-8")).digest()
    raw = base64.urlsafe_b64decode(stored[5:].encode("ascii"))
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(raw)).decode("utf-8", errors="replace")


def initialize(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS oauth_accounts (
            account_id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            email_or_handle TEXT NOT NULL,
            display_name TEXT NOT NULL DEFAULT '',
            access_token TEXT NOT NULL DEFAULT '',
            refresh_token TEXT NOT NULL DEFAULT '',
            scopes TEXT NOT NULL DEFAULT '',
            expires_at REAL NOT NULL DEFAULT 0,
            created_at REAL NOT NULL DEFAULT 0,
            updated_at REAL NOT NULL DEFAULT 0,
            UNIQUE(provider, email_or_handle)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_oauth_accounts_provider ON oauth_accounts(provider)")
    conn.commit()


def _post_form(url: str, form: dict[str, str], headers: dict[str, str] | None = None) -> dict[str, Any]:
    hdrs = {"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded", "User-Agent": "SIMMU-OAuth/1.3"}
    if headers:
        hdrs.update(headers)
    req = Request(url, data=urlencode(form).encode("utf-8"), method="POST", headers=hdrs)
    try:
        with urlopen(req, timeout=15) as resp:
            return {"ok": True, "data": json.loads(resp.read().decode("utf-8"))}
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return {"ok": False, "error": f"HTTP {exc.code}: {body[:300]}"}
    except URLError as exc:
        return {"ok": False, "error": str(exc.reason)}


def _get_json(url: str, headers: dict[str, str]) -> dict[str, Any]:
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "SIMMU-OAuth/1.3", **headers})
    try:
        with urlopen(req, timeout=12) as resp:
            return {"ok": True, "data": json.loads(resp.read().decode("utf-8"))}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _base_callback_url() -> str:
    return _secret("simmu_public_base_url", "https://simmu.kirxt.xyz").rstrip("/")


# ---------------------------------------------------------------------------
# Google Multi-Account OAuth2
# ---------------------------------------------------------------------------
def _native_oauth_setup_guide(provider: str) -> dict[str, Any]:
    cb = f"{_base_callback_url()}/api/oauth/{provider}/callback"
    return {
        "ok": False,
        "provider": provider,
        "configured": False,
        "redirect_uri": cb,
        "error": (
            f"Native {provider.title()} OAuth client ID/secret not saved yet. "
            f"Create an OAuth client with Redirect URI `{cb}` and save `{provider}_oauth_client_id` "
            f"& `{provider}_oauth_client_secret` in SIMMU Connectors."
        ),
    }


def build_google_auth_url(state: str | None = None, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    client_id = _secret("google_oauth_client_id", conn=conn)
    if not client_id:
        return _native_oauth_setup_guide("google")
    redirect_uri = f"{_base_callback_url()}/api/oauth/google/callback"
    st = state or secrets.token_urlsafe(20)
    params = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "access_type": "offline",
        "prompt": "select_account consent",
        "include_granted_scopes": "true",
        "state": st,
    })
    return {
        "ok": bool(client_id),
        "provider": "google",
        "state": st,
        "auth_url": f"https://accounts.google.com/o/oauth2/v2/auth?{params}",
        "configured": bool(client_id),
    }


def exchange_google_code(conn: sqlite3.Connection, code: str) -> dict[str, Any]:
    initialize(conn)
    client_id = _secret("google_oauth_client_id")
    client_secret = _secret("google_oauth_client_secret")
    redirect_uri = f"{_base_callback_url()}/api/oauth/google/callback"
    tok = _post_form("https://oauth2.googleapis.com/token", {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    })
    if not tok.get("ok"):
        return tok
    data = tok["data"]
    access_token = data.get("access_token", "")
    refresh_token = data.get("refresh_token", "")
    expires_at = time.time() + float(data.get("expires_in", 3600))
    info = _get_json("https://www.googleapis.com/oauth2/v2/userinfo", {"Authorization": f"Bearer {access_token}"})
    email = (info.get("data") or {}).get("email") or f"google-user-{int(time.time())}"
    name = (info.get("data") or {}).get("name") or email
    return upsert_account(conn, "google", email, name, access_token, refresh_token, GOOGLE_SCOPES, expires_at)


# ---------------------------------------------------------------------------
# Microsoft Direct OAuth2 (OneDrive / Graph)
# ---------------------------------------------------------------------------
def build_microsoft_auth_url(state: str | None = None, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    client_id = _secret("microsoft_oauth_client_id", conn=conn)
    if not client_id:
        return _native_oauth_setup_guide("microsoft")
    redirect_uri = f"{_base_callback_url()}/api/oauth/microsoft/callback"
    st = state or secrets.token_urlsafe(20)
    params = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": MICROSOFT_SCOPES,
        "prompt": "select_account",
        "state": st,
    })
    return {
        "ok": bool(client_id),
        "provider": "microsoft",
        "state": st,
        "auth_url": f"https://login.microsoftonline.com/common/oauth2/v2.0/authorize?{params}",
        "configured": bool(client_id),
    }


def exchange_microsoft_code(conn: sqlite3.Connection, code: str) -> dict[str, Any]:
    initialize(conn)
    client_id = _secret("microsoft_oauth_client_id")
    client_secret = _secret("microsoft_oauth_client_secret")
    redirect_uri = f"{_base_callback_url()}/api/oauth/microsoft/callback"
    tok = _post_form("https://login.microsoftonline.com/common/oauth2/v2.0/token", {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "scope": MICROSOFT_SCOPES,
    })
    if not tok.get("ok"):
        return tok
    data = tok["data"]
    access_token = data.get("access_token", "")
    refresh_token = data.get("refresh_token", "")
    expires_at = time.time() + float(data.get("expires_in", 3600))
    info = _get_json("https://graph.microsoft.com/v1.0/me", {"Authorization": f"Bearer {access_token}"})
    me = info.get("data") or {}
    handle = me.get("mail") or me.get("userPrincipalName") or f"ms-user-{int(time.time())}"
    name = me.get("displayName") or handle
    return upsert_account(conn, "microsoft", handle, name, access_token, refresh_token, MICROSOFT_SCOPES, expires_at)


# ---------------------------------------------------------------------------
# GitHub Direct OAuth2
# ---------------------------------------------------------------------------
def build_github_auth_url(state: str | None = None, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    client_id = _secret("github_oauth_client_id", conn=conn)
    if not client_id:
        return _native_oauth_setup_guide("github")
    redirect_uri = f"{_base_callback_url()}/api/oauth/github/callback"
    st = state or secrets.token_urlsafe(20)
    params = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": GITHUB_SCOPES,
        "state": st,
    })
    return {
        "ok": bool(client_id),
        "provider": "github",
        "state": st,
        "auth_url": f"https://github.com/login/oauth/authorize?{params}",
        "configured": bool(client_id),
    }


def exchange_github_code(conn: sqlite3.Connection, code: str) -> dict[str, Any]:
    initialize(conn)
    client_id = _secret("github_oauth_client_id")
    client_secret = _secret("github_oauth_client_secret")
    redirect_uri = f"{_base_callback_url()}/api/oauth/github/callback"
    tok = _post_form("https://github.com/login/oauth/access_token", {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    })
    if not tok.get("ok"):
        return tok
    access_token = (tok.get("data") or {}).get("access_token", "")
    if not access_token:
        return {"ok": False, "error": "GitHub did not return an access_token."}
    info = _get_json("https://api.github.com/user", {"Authorization": f"Bearer {access_token}"})
    me = info.get("data") or {}
    handle = me.get("login") or f"gh-user-{int(time.time())}"
    name = me.get("name") or handle
    return upsert_account(conn, "github", handle, name, access_token, "", GITHUB_SCOPES, 0.0)


# ---------------------------------------------------------------------------
# Account CRUD & Provider Counts
# ---------------------------------------------------------------------------
def upsert_account(
    conn: sqlite3.Connection,
    provider: str,
    email_or_handle: str,
    display_name: str,
    access_token: str,
    refresh_token: str,
    scopes: str,
    expires_at: float,
) -> dict[str, Any]:
    initialize(conn)
    now = time.time()
    existing = conn.execute(
        "SELECT account_id, refresh_token FROM oauth_accounts WHERE provider = ? AND email_or_handle = ?",
        (provider, email_or_handle),
    ).fetchone()
    account_id = existing[0] if existing else str(uuid.uuid4())
    enc_access = _obfuscate_token(access_token)
    enc_refresh = _obfuscate_token(refresh_token) if refresh_token else (existing[1] if existing else "")
    conn.execute(
        """
        INSERT INTO oauth_accounts(account_id, provider, email_or_handle, display_name, access_token, refresh_token, scopes, expires_at, created_at, updated_at)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(provider, email_or_handle) DO UPDATE SET
            display_name = excluded.display_name,
            access_token = excluded.access_token,
            refresh_token = CASE WHEN excluded.refresh_token != '' THEN excluded.refresh_token ELSE oauth_accounts.refresh_token END,
            scopes = excluded.scopes,
            expires_at = excluded.expires_at,
            updated_at = excluded.updated_at
        """,
        (account_id, provider, email_or_handle, display_name, enc_access, enc_refresh, scopes, expires_at, now, now),
    )
    conn.commit()
    return {"ok": True, "account_id": account_id, "provider": provider, "email_or_handle": email_or_handle, "display_name": display_name}


def list_accounts(conn: sqlite3.Connection, provider: str | None = None) -> list[dict[str, Any]]:
    initialize(conn)
    if provider:
        rows = conn.execute(
            "SELECT account_id, provider, email_or_handle, display_name, scopes, created_at, updated_at FROM oauth_accounts WHERE provider = ? ORDER BY created_at ASC",
            (provider,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT account_id, provider, email_or_handle, display_name, scopes, created_at, updated_at FROM oauth_accounts ORDER BY provider, created_at ASC"
        ).fetchall()
    return [
        {
            "account_id": r[0],
            "provider": r[1],
            "email_or_handle": r[2],
            "display_name": r[3],
            "scopes": r[4],
            "created_at": r[5],
            "updated_at": r[6],
        }
        for r in rows
    ]


def delete_account(conn: sqlite3.Connection, account_id: str) -> bool:
    initialize(conn)
    cur = conn.execute("DELETE FROM oauth_accounts WHERE account_id = ?", (account_id,))
    conn.commit()
    return cur.rowcount > 0


def count_by_provider(conn: sqlite3.Connection) -> dict[str, int]:
    initialize(conn)
    rows = conn.execute("SELECT provider, COUNT(*) FROM oauth_accounts GROUP BY provider").fetchall()
    return {r[0]: int(r[1]) for r in rows}


def get_access_token(conn: sqlite3.Connection, provider: str = "google") -> str:
    """Return a valid OAuth2 access token for `provider`, auto-refreshing Google tokens when expired."""
    initialize(conn)
    row = conn.execute(
        "SELECT account_id, access_token, refresh_token, expires_at FROM oauth_accounts WHERE provider = ? ORDER BY updated_at DESC LIMIT 1",
        (provider,),
    ).fetchone()
    if not row:
        return ""
    account_id, enc_acc, enc_ref, expires_at = row
    access_token = _deobfuscate_token(enc_acc or "")
    refresh_token = _deobfuscate_token(enc_ref or "")
    now = time.time()
    if access_token and (not expires_at or now < float(expires_at) - 60):
        return access_token


def refresh_all_tokens(conn: sqlite3.Connection) -> dict[str, int]:
    """Proactively refresh all stored Google & Microsoft OAuth tokens so they stay permanently alive."""
    initialize(conn)
    rows = conn.execute(
        "SELECT account_id, provider, refresh_token FROM oauth_accounts WHERE provider IN ('google', 'microsoft') AND refresh_token != ''"
    ).fetchall()
    refreshed = 0
    failed = 0
    for account_id, provider, enc_refresh in rows:
        refresh_tok = _deobfuscate_token(enc_refresh)
        if not refresh_tok:
            continue
        if provider == "google":
            cid = _secret("google_oauth_client_id", conn=conn)
            csec = _secret("google_oauth_client_secret", conn=conn)
            if not (cid and csec):
                continue
            res = _post_form("https://oauth2.googleapis.com/token", {
                "client_id": cid,
                "client_secret": csec,
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
            })
        else:
            cid = _secret("microsoft_oauth_client_id", conn=conn)
            csec = _secret("microsoft_oauth_client_secret", conn=conn)
            if not (cid and csec):
                continue
            res = _post_form("https://login.microsoftonline.com/common/oauth2/v2.0/token", {
                "client_id": cid,
                "client_secret": csec,
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
                "scope": MICROSOFT_SCOPES,
            })
        if res.get("ok") and (res.get("data") or {}).get("access_token"):
            data = res["data"]
            new_access = _obfuscate_token(data["access_token"])
            new_refresh = _obfuscate_token(data["refresh_token"]) if data.get("refresh_token") else enc_refresh
            new_exp = time.time() + float(data.get("expires_in", 3600))
            conn.execute(
                "UPDATE oauth_accounts SET access_token = ?, refresh_token = ?, expires_at = ?, updated_at = ? WHERE account_id = ?",
                (new_access, new_refresh, new_exp, time.time(), account_id),
            )
            refreshed += 1
        else:
            failed += 1
    if refreshed:
        conn.commit()
    return {"checked": len(rows), "refreshed": refreshed, "failed": failed}


def start_token_refresher(db_connect, db_lock, interval_sec: int = 21600) -> None:
    """Start a background daemon thread that proactively refreshes OAuth tokens every 6 hours."""
    import threading

    def _loop() -> None:
        while True:
            time.sleep(max(60, int(interval_sec)))
            try:
                with db_lock:
                    conn = db_connect()
                    try:
                        refresh_all_tokens(conn)
                    finally:
                        conn.close()
            except Exception:
                pass

    t = threading.Thread(target=_loop, name="simmu-oauth-refresher", daemon=True)
    t.start()
    if provider == "google" and refresh_token:
        cid = _secret("google_oauth_client_id")
        csec = _secret("google_oauth_client_secret")
        if cid and csec:
            try:
                tok = _post_form("https://oauth2.googleapis.com/token", {
                    "client_id": cid,
                    "client_secret": csec,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                })
                new_acc = (tok.get("access_token") or "").strip()
                if new_acc:
                    new_exp = now + int(tok.get("expires_in", 3600))
                    conn.execute(
                        "UPDATE oauth_accounts SET access_token = ?, expires_at = ?, updated_at = ? WHERE account_id = ?",
                        (_obfuscate_token(new_acc), new_exp, now, account_id),
                    )
                    conn.commit()
                    return new_acc
            except Exception:
                pass
    return access_token


def refresh_all_tokens(conn: sqlite3.Connection) -> dict[str, int]:
    """Proactively refresh all stored Google & Microsoft OAuth tokens so they stay permanently alive."""
    initialize(conn)
    rows = conn.execute(
        "SELECT account_id, provider, refresh_token FROM oauth_accounts WHERE provider IN ('google', 'microsoft') AND refresh_token != ''"
    ).fetchall()
    refreshed = 0
    failed = 0
    for account_id, provider, enc_refresh in rows:
        refresh_tok = _deobfuscate_token(enc_refresh)
        if not refresh_tok:
            continue
        if provider == "google":
            cid = _secret("google_oauth_client_id", conn=conn)
            csec = _secret("google_oauth_client_secret", conn=conn)
            if not (cid and csec):
                continue
            res = _post_form("https://oauth2.googleapis.com/token", {
                "client_id": cid,
                "client_secret": csec,
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
            })
        else:
            cid = _secret("microsoft_oauth_client_id", conn=conn)
            csec = _secret("microsoft_oauth_client_secret", conn=conn)
            if not (cid and csec):
                continue
            res = _post_form("https://login.microsoftonline.com/common/oauth2/v2.0/token", {
                "client_id": cid,
                "client_secret": csec,
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
                "scope": MICROSOFT_SCOPES,
            })
        if res.get("ok") and (res.get("data") or {}).get("access_token"):
            data = res["data"]
            new_access = _obfuscate_token(data["access_token"])
            new_refresh = _obfuscate_token(data["refresh_token"]) if data.get("refresh_token") else enc_refresh
            new_exp = time.time() + float(data.get("expires_in", 3600))
            conn.execute(
                "UPDATE oauth_accounts SET access_token = ?, refresh_token = ?, expires_at = ?, updated_at = ? WHERE account_id = ?",
                (new_access, new_refresh, new_exp, time.time(), account_id),
            )
            refreshed += 1
        else:
            failed += 1
    if refreshed:
        conn.commit()
    return {"checked": len(rows), "refreshed": refreshed, "failed": failed}


def start_token_refresher(db_connect, db_lock, interval_sec: int = 21600) -> None:
    """Start a background daemon thread that proactively refreshes OAuth tokens every 6 hours."""
    import threading

    def _loop() -> None:
        while True:
            time.sleep(max(60, int(interval_sec)))
            try:
                with db_lock:
                    conn = db_connect()
                    try:
                        refresh_all_tokens(conn)
                    finally:
                        conn.close()
            except Exception:
                pass

    t = threading.Thread(target=_loop, name="simmu-oauth-refresher", daemon=True)
    t.start()
