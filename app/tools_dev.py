#!/usr/bin/env python3
"""Category 3: Real-Time Web, Browser Automation, GitHub & Code Sandbox MCP Tools.

Modules:
- web_search (Tavily primary -> Brave Search API free tier automatic fallback)
- web_reader (Jina Reader primary -> Firecrawl free tier fallback)
- browser_automation (Playwright headless daemon bridge on kirxt-homelab)
- github (GitHub REST API)
- code_sandbox (OpenHands / Aider bridge on kirxt-homelab)
"""
from __future__ import annotations

import json
import os
import sqlite3
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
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
    timeout: int = 15,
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
                parsed = {"text": raw[:8000]}
            return {"ok": True, "status": resp.status, "data": parsed}
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return {"ok": False, "status": exc.code, "error": err_body[:400]}
    except URLError as exc:
        return {"ok": False, "status": 0, "error": str(exc.reason)}
    except Exception as exc:
        return {"ok": False, "status": 0, "error": str(exc)}


# ---------------------------------------------------------------------------
# 1. Web Search Fallback Chain: Tavily -> Brave Search API
# ---------------------------------------------------------------------------
def web_search_execute(conn: sqlite3.Connection, query: str, max_results: int = 5) -> dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "query is required"}
    tavily_key = _get_secret(conn, "tavily_api_key", "TAVILY_API_KEY")
    if tavily_key:
        res = _http_json(
            "https://api.tavily.com/search",
            method="POST",
            body={"api_key": tavily_key, "query": q, "search_depth": "basic", "max_results": max_results},
        )
        if res.get("ok"):
            return {"ok": True, "provider": "tavily", "results": res["data"].get("results", [])}
    brave_key = _get_secret(conn, "brave_api_key", "BRAVE_API_KEY")
    if brave_key:
        params = urlencode({"q": q, "count": max_results})
        res = _http_json(
            f"https://api.search.brave.com/res/v1/web/search?{params}",
            headers={"X-Subscription-Token": brave_key},
        )
        if res.get("ok"):
            web_results = (res["data"].get("web") or {}).get("results", [])
            return {"ok": True, "provider": "brave", "results": web_results}
    return {"ok": False, "error": "Neither Tavily nor Brave Search API key is configured."}


# ---------------------------------------------------------------------------
# 2. Web Reader Fallback Chain: Jina Reader -> Firecrawl
# ---------------------------------------------------------------------------
def web_reader_execute(conn: sqlite3.Connection, url: str) -> dict[str, Any]:
    target = (url or "").strip()
    if not target.startswith(("http://", "https://")):
        return {"ok": False, "error": "Valid http/https URL is required."}
    jina_url = f"https://r.jina.ai/{target}"
    res = _http_json(jina_url, headers={"Accept": "text/plain"})
    if res.get("ok"):
        text = res["data"].get("text", "") if isinstance(res.get("data"), dict) else str(res.get("data", ""))
        return {"ok": True, "provider": "jina_reader", "url": target, "markdown": text[:12000]}
    firecrawl_key = _get_secret(conn, "firecrawl_api_key", "FIRECRAWL_API_KEY")
    if firecrawl_key:
        fc = _http_json(
            "https://api.firecrawl.dev/v1/scrape",
            method="POST",
            headers={"Authorization": f"Bearer {firecrawl_key}"},
            body={"url": target, "formats": ["markdown"]},
        )
        if fc.get("ok"):
            md = ((fc.get("data") or {}).get("data") or {}).get("markdown", "")
            return {"ok": True, "provider": "firecrawl", "url": target, "markdown": md[:12000]}
    return {"ok": False, "error": res.get("error", "Web reader failed.")}


# ---------------------------------------------------------------------------
# 3. Browser Automation (Playwright headless daemon bridge on kirxt-homelab)
# ---------------------------------------------------------------------------
def browser_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    bridge_url = _get_secret(conn, "playwright_bridge_url", "PLAYWRIGHT_BRIDGE_URL", "http://kirxt-homelab:3100").rstrip("/")
    return _http_json(f"{bridge_url}/action", method="POST", body={"action": action, "args": args})


# ---------------------------------------------------------------------------
# 4. GitHub REST API
# ---------------------------------------------------------------------------
def github_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    token = _get_secret(conn, "github_token", "GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if action == "search_repos":
        q = quote(str(args.get("query", "")))
        return _http_json(f"https://api.github.com/search/repositories?q={q}&per_page=10", headers=headers)
    if action == "repo_status":
        repo = args.get("repo", "Itsraj3600/SIMMU")
        return _http_json(f"https://api.github.com/repos/{repo}", headers=headers)
    if action == "list_issues":
        repo = args.get("repo", "Itsraj3600/SIMMU")
        return _http_json(f"https://api.github.com/repos/{repo}/issues?per_page=15", headers=headers)
    if action == "workflow_runs":
        repo = args.get("repo", "Itsraj3600/SIMMU")
        return _http_json(f"https://api.github.com/repos/{repo}/actions/runs?per_page=10", headers=headers)
    if action == "trigger_workflow":
        repo = args.get("repo", "Itsraj3600/SIMMU")
        workflow_id = args.get("workflow_id", "")
        ref = args.get("ref", "main")
        return _http_json(
            f"https://api.github.com/repos/{repo}/actions/workflows/{workflow_id}/dispatches",
            method="POST",
            headers=headers,
            body={"ref": ref, "inputs": args.get("inputs", {})},
        )
    return {"ok": False, "error": f"Unsupported github action: {action}"}


# ---------------------------------------------------------------------------
# 5. Code Sandbox / Repo Agent (OpenHands or Aider bridge on kirxt-homelab)
# ---------------------------------------------------------------------------
def code_sandbox_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    bridge_url = _get_secret(conn, "code_sandbox_url", "CODE_SANDBOX_URL", "http://kirxt-homelab:3200").rstrip("/")
    return _http_json(f"{bridge_url}/execute", method="POST", body={"action": action, "args": args})
