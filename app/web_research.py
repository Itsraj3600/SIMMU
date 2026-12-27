#!/usr/bin/env python3
"""Free Web Research for Simmu: Jina Reader (r.jina.ai) + Tavily Search API."""
from __future__ import annotations

import json
import re
import sqlite3
import time
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
JINA_READER_PREFIX = "https://r.jina.ai/"

URL_PATTERN = re.compile(r"https?://[^\s\"'<>)]+", re.IGNORECASE)
WEB_SEARCH_PATTERN = re.compile(
    r"\b("
    r"search\s+(?:the\s+web|online|google|for)|look\s+up|find\s+(?:out|me|the\s+latest)|"
    r"latest\s+news|news\s+(?:about|on|today)|what(?:'s|\s+is)\s+the\s+(?:latest|price|cost|score|weather|news|release|update)|"
    r"current\s+(?:price|rate|news|status|version|weather)|who\s+won|stock\s+price|exchange\s+rate|"
    r"compare\s+.+\s+vs\s+|best\s+.+\s+(?:2025|2026|in\s+canada|near\s+me)|how\s+much\s+(?:does|is)\s+"
    r")\b",
    re.IGNORECASE,
)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_integrations (
            key_name TEXT PRIMARY KEY,
            secret_value TEXT DEFAULT '',
            updated_at REAL DEFAULT 0
        )
        """
    )
    conn.commit()


def get_tavily_key(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT secret_value FROM simmu_integrations WHERE key_name = 'tavily_api_key'"
    ).fetchone()
    return (row[0] or "").strip() if row else ""


def is_tavily_configured(conn: sqlite3.Connection) -> bool:
    return bool(get_tavily_key(conn))


def verify_and_save_tavily_key(conn: sqlite3.Connection, api_key: str) -> dict[str, Any]:
    cleaned = (api_key or "").strip()
    if len(cleaned) < 12:
        raise ValueError("Please enter a valid Tavily API key.")
    # Live verification call
    payload = json.dumps({
        "api_key": cleaned,
        "query": "test",
        "search_depth": "basic",
        "max_results": 1,
    }).encode("utf-8")
    req = Request(
        TAVILY_SEARCH_URL,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urlopen(req, timeout=15) as resp:
            if resp.status not in (200, 201):
                raise ValueError(f"Tavily rejected key (HTTP {resp.status}).")
    except HTTPError as err:
        body = err.read().decode("utf-8", errors="replace") if err.fp else str(err)
        if err.code in (401, 403):
            raise ValueError("Invalid Tavily API key. Please check and paste again.")
        raise ValueError(f"Tavily verification failed (HTTP {err.code}): {body[:160]}")

    conn.execute(
        """
        INSERT INTO simmu_integrations (key_name, secret_value, updated_at)
        VALUES ('tavily_api_key', ?, ?)
        ON CONFLICT(key_name) DO UPDATE SET secret_value = excluded.secret_value, updated_at = excluded.updated_at
        """,
        (cleaned, time.time()),
    )
    conn.commit()
    return {"configured": True, "verified": True}


def extract_urls(message: str) -> list[str]:
    seen: list[str] = []
    for u in URL_PATTERN.findall(message or ""):
        cleaned = u.rstrip(".,;:!?)]}")
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
        if len(seen) >= 3:
            break
    return seen


def needs_tavily_search(message: str) -> bool:
    return bool(WEB_SEARCH_PATTERN.search(message or ""))


def _strip_html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fetch_jina_markdown(url: str, max_chars: int = 7000, api_key: str = "") -> str:
    cleaned_url = (url or "").strip()
    if not cleaned_url:
        return ""
    if not re.match(r"^https?://", cleaned_url, re.IGNORECASE):
        cleaned_url = "https://" + cleaned_url
    target = JINA_READER_PREFIX + cleaned_url
    headers = {
        "Accept": "text/markdown, text/plain;q=0.9",
        "User-Agent": "Simmu-Personal-AI/2.0",
        "X-Return-Format": "markdown",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    last_exc: Exception | None = None
    for attempt in range(2):
        req = Request(target, method="GET", headers=headers)
        try:
            with urlopen(req, timeout=22) as resp:
                raw = resp.read().decode("utf-8", errors="replace").strip()
                if raw:
                    return raw[:max_chars]
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                time.sleep(0.3)
    # Fallback to direct HTTP fetch so webpages are never silently skipped
    try:
        req = Request(cleaned_url, method="GET", headers={"User-Agent": "Simmu-Personal-AI/2.0"})
        with urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return _strip_html_to_text(body)[:max_chars]
    except Exception:
        if last_exc is not None:
            raise last_exc
        return ""


def web_fetch_url(url: str, max_chars: int = 7000, api_key: str = "") -> dict[str, Any]:
    """Fetch a URL via Jina Reader with automatic direct-HTTP fallback."""
    try:
        content = fetch_jina_markdown(url, max_chars=max_chars, api_key=api_key)
        return {"ok": bool(content), "url": url, "source": "jina_reader", "content": content}
    except Exception as exc:
        return {"ok": False, "url": url, "error": str(exc)}


def tavily_search(conn: sqlite3.Connection, query: str, max_results: int = 5) -> str:
    api_key = get_tavily_key(conn)
    if not api_key:
        return ""
    payload = json.dumps({
        "api_key": api_key,
        "query": query[:400],
        "search_depth": "basic",
        "include_answer": True,
        "max_results": max_results,
    }).encode("utf-8")
    req = Request(
        TAVILY_SEARCH_URL,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    parts = []
    if data.get("answer"):
        parts.append("Quick Answer: " + str(data["answer"]).strip())
    for item in (data.get("results") or [])[:max_results]:
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        content = str(item.get("content") or "").strip()[:500]
        parts.append(f"- {title} ({url})\n  {content}")
    return "\n".join(parts)[:6500]
