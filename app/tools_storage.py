#!/usr/bin/env python3
"""Category 2: Cloud Storage & Self-Hosted Docs MCP Tools for SIMMU.

Modules:
- google_drive (Google Drive API v3)
- microsoft_onedrive (Microsoft Graph API OAuth2)
- paperless_ngx (Self-hosted Paperless-ngx REST API on kirxt-homelab)
- stirling_pdf (Self-hosted Stirling-PDF REST API on kirxt-homelab)
- immich (Self-hosted Immich API on kirxt-homelab)
"""
from __future__ import annotations

import json
import os
import sqlite3
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _get_secret(conn: sqlite3.Connection, key_name: str, env_var: str = "", default: str = "") -> str:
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
    return default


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
    data = json.dumps(body).encode("utf-8") if body is not None else None
    if data is not None:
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


# ---------------------------------------------------------------------------
# 1. Google Drive (Drive API v3)
# ---------------------------------------------------------------------------
def gdrive_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    token = ""
    try:
        import oauth_manager
        token = oauth_manager.get_access_token(conn, "google")
    except Exception:
        token = ""
    if not token:
        token = _get_secret(conn, "google_drive_oauth_token", "GOOGLE_DRIVE_OAUTH_TOKEN")
    if not token:
        return {"ok": False, "error": "Google Drive OAuth2 token not configured."}
    headers = {"Authorization": f"Bearer {token}"}
    if action in ("list", "search"):
        q = args.get("query", "trashed = false")
        params = urlencode({"q": q, "pageSize": int(args.get("limit", 15)), "fields": "files(id,name,mimeType,modifiedTime,size)"})
        return _http_json(f"https://www.googleapis.com/drive/v3/files?{params}", headers=headers)
    if action == "read":
        file_id = args.get("file_id", "")
        return _http_json(f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media", headers=headers)
    if action == "move":
        file_id = args.get("file_id", "")
        add_parents = args.get("folder_id", "")
        return _http_json(
            f"https://www.googleapis.com/drive/v3/files/{file_id}?addParents={add_parents}",
            method="PATCH",
            headers=headers,
            body={},
        )
    return {"ok": False, "error": f"Unsupported google_drive action: {action}"}


# ---------------------------------------------------------------------------
# 2. Microsoft OneDrive (Graph API)
# ---------------------------------------------------------------------------
def onedrive_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    token = ""
    try:
        import oauth_manager
        token = oauth_manager.get_access_token(conn, "microsoft")
    except Exception:
        token = ""
    if not token:
        token = _get_secret(conn, "onedrive_oauth_token", "ONEDRIVE_OAUTH_TOKEN")
    if not token:
        return {"ok": False, "error": "Microsoft OneDrive OAuth2 token not configured."}
    headers = {"Authorization": f"Bearer {token}"}
    if action == "list":
        return _http_json("https://graph.microsoft.com/v1.0/me/drive/root/children?$top=20", headers=headers)
    if action == "search":
        q = args.get("query", "")
        return _http_json(f"https://graph.microsoft.com/v1.0/me/drive/root/search(q='{q}')?$top=15", headers=headers)
    if action == "read":
        item_id = args.get("item_id", "")
        return _http_json(f"https://graph.microsoft.com/v1.0/me/drive/items/{item_id}/content", headers=headers)
    return {"ok": False, "error": f"Unsupported onedrive action: {action}"}


# ---------------------------------------------------------------------------
# 3. Paperless-ngx (Self-hosted on kirxt-homelab)
# ---------------------------------------------------------------------------
def paperless_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    token = _get_secret(conn, "paperless_api_token", "PAPERLESS_API_TOKEN") or _get_secret(conn, "paperless_token", "")
    if not token:
        return {"ok": False, "error": "Paperless-ngx API token not configured."}
    if action in ("search", "list"):
        params = urlencode({"query": args.get("query", ""), "page_size": int(args.get("limit", 10))})
        subpath = f"/api/documents/?{params}"
    elif action == "read_ocr":
        doc_id = int(args.get("document_id", 0))
        subpath = f"/api/documents/{doc_id}/"
    elif action == "list_tags":
        subpath = "/api/tags/"
    else:
        return {"ok": False, "error": f"Unsupported paperless action: {action}"}
    try:
        import tools_infra
        daemon_res = tools_infra.homelab_daemon_call("paperless_api", {"path": subpath, "token": token}, conn=conn)
        if daemon_res.get("ok"):
            return daemon_res
    except Exception:
        pass
    base_url = _get_secret(conn, "paperless_base_url", "PAPERLESS_URL", "http://127.0.0.1:8010").rstrip("/")
    return _http_json(f"{base_url}{subpath}", headers={"Authorization": f"Token {token}"})


# ---------------------------------------------------------------------------
# 6. Nextcloud (Native WebDAV / CalDAV on cloud.kirxt.xyz)
# ---------------------------------------------------------------------------
def nextcloud_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    import base64
    import xml.etree.ElementTree as ET

    base_url = (_get_secret(conn, "nextcloud_url", "NEXTCLOUD_URL") or "https://cloud.kirxt.xyz").rstrip("/")
    user = _get_secret(conn, "nextcloud_user", "NEXTCLOUD_USER")
    app_pw = _get_secret(conn, "nextcloud_app_password", "NEXTCLOUD_APP_PASSWORD")
    if not (user and app_pw):
        return {"ok": False, "error": "Nextcloud credentials not configured (save nextcloud_user + nextcloud_app_password)."}
    b64 = base64.b64encode(f"{user}:{app_pw}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {b64}", "User-Agent": "SIMMU-Nextcloud/1.4"}

    if action in ("list_files", "search_files"):
        rel_path = str(args.get("path") or "").lstrip("/")
        query = str(args.get("query") or "").strip().lower()
        dav_url = f"{base_url}/remote.php/dav/files/{user}/{rel_path}"
        req = Request(dav_url, method="PROPFIND", headers={**headers, "Depth": "1"})
        try:
            with urlopen(req, timeout=12) as resp:
                xml_body = resp.read().decode("utf-8", errors="replace")
            root = ET.fromstring(xml_body)
            items = []
            for resp_el in root.findall("{DAV:}response"):
                href_el = resp_el.find("{DAV:}href")
                if href_el is None or not href_el.text:
                    continue
                name = href_el.text.rstrip("/").split("/")[-1]
                if not name or name == user:
                    continue
                if query and query not in name.lower():
                    continue
                items.append({"name": name, "href": href_el.text})
            return {"ok": True, "url": base_url, "count": len(items), "items": items[:40]}
        except Exception as exc:
            return {"ok": False, "error": f"Nextcloud WebDAV error: {exc}"}

    if action == "calendar_events":
        cal_url = f"{base_url}/remote.php/dav/calendars/{user}/"
        req = Request(cal_url, method="PROPFIND", headers={**headers, "Depth": "1"})
        try:
            with urlopen(req, timeout=12) as resp:
                xml_body = resp.read().decode("utf-8", errors="replace")
            root = ET.fromstring(xml_body)
            cals = []
            for resp_el in root.findall("{DAV:}response"):
                href_el = resp_el.find("{DAV:}href")
                if href_el is not None and href_el.text:
                    cals.append(href_el.text)
            return {"ok": True, "url": base_url, "calendars": cals[:20]}
        except Exception as exc:
            return {"ok": False, "error": f"Nextcloud CalDAV error: {exc}"}

    return {"ok": False, "error": f"Unsupported nextcloud action: {action}"}


# ---------------------------------------------------------------------------
# 4. Stirling-PDF (Self-hosted on kirxt-homelab)
# ---------------------------------------------------------------------------
def stirling_pdf_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    base_url = _get_secret(conn, "stirling_pdf_url", "STIRLING_PDF_URL", "http://kirxt-homelab:8088").rstrip("/")
    if action == "status":
        return _http_json(f"{base_url}/api/v1/info/status")
    return {
        "ok": True,
        "endpoint": f"{base_url}/api/v1/general/{action}",
        "detail": f"Stirling-PDF ready for '{action}' operation at {base_url}.",
    }


# ---------------------------------------------------------------------------
# 5. Immich (Self-hosted on kirxt-homelab)
# ---------------------------------------------------------------------------
def immich_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    base_url = _get_secret(conn, "immich_base_url", "IMMICH_URL", "http://kirxt-homelab:2283").rstrip("/")
    api_key = _get_secret(conn, "immich_api_key", "IMMICH_API_KEY")
    if not api_key:
        return {"ok": False, "error": "Immich API key not configured."}
    headers = {"x-api-key": api_key}
    if action == "smart_search":
        return _http_json(
            f"{base_url}/api/search/smart",
            method="POST",
            headers=headers,
            body={"query": str(args.get("query", "")), "size": int(args.get("limit", 12))},
        )
    if action == "server_info":
        return _http_json(f"{base_url}/api/server/ping", headers=headers)
    return {"ok": False, "error": f"Unsupported immich action: {action}"}
