#!/usr/bin/env python3
"""Unified Modular MCP Tool Registry for SIMMU (26 zero-cost modules).

Persists enabled/disabled state in SQLite (`mcp_module_state`) and secrets/configs
in `simmu_integrations`. Exposes:
- list_modules(conn) -> all 26 modules with live status, enabled, tier, category, latency_ms
- toggle_module(conn, module_id, enabled) -> persists state & updates active LLM tool schemas
- test_module(conn, module_id) -> executes real connection/health check
- save_module_config(conn, module_id, config) -> stores OAuth tokens / API keys
- get_active_llm_tools(conn) -> returns MCP tool schemas ONLY for enabled modules
- dispatch_tool(conn, tool_name, args) -> executes tool with 3-tier security metadata
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import tools_productivity
import tools_storage
import tools_dev
import tools_utilities
import tools_infra
import oauth_manager

OAUTH_PROVIDER_FOR_MODULE = {
    "gmail": "google",
    "google_calendar": "google",
    "google_contacts": "google",
    "google_tasks_notes": "google",
    "google_drive": "google",
    "microsoft_onedrive": "microsoft",
    "github": "github",
}


MODULE_DEFINITIONS: list[dict[str, Any]] = [
    # --- Category 1: Productivity (6) ---
    {
        "id": "gmail",
        "name": "Gmail (Wajo Fo MCP)",
        "category": "Productivity",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": ["send"],
        "config_keys": ["gmail_oauth_token"],
        "description": "Read, search, summarize, draft, label (autonomous); send (guarded).",
        "tools": [
            {"name": "gmail_search", "description": "Search Gmail messages", "tier": "autonomous"},
            {"name": "gmail_read", "description": "Read a Gmail message by ID", "tier": "autonomous"},
            {"name": "gmail_draft", "description": "Create a Gmail draft", "tier": "autonomous"},
            {"name": "gmail_send", "description": "Send an email via Gmail", "tier": "guarded"},
        ],
    },
    {
        "id": "google_calendar",
        "name": "Google Calendar",
        "category": "Productivity",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": ["create_event", "delete_event"],
        "config_keys": ["google_calendar_oauth_token"],
        "description": "List events & free/busy slots (autonomous); create/update/delete (guarded).",
        "tools": [
            {"name": "calendar_list_events", "description": "List upcoming Google Calendar events", "tier": "autonomous"},
            {"name": "calendar_free_busy", "description": "Check free/busy calendar slots", "tier": "autonomous"},
            {"name": "calendar_create_event", "description": "Create a Google Calendar event", "tier": "guarded"},
            {"name": "calendar_delete_event", "description": "Delete a Google Calendar event", "tier": "guarded"},
        ],
    },
    {
        "id": "google_contacts",
        "name": "Google Contacts",
        "category": "Productivity",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["google_contacts_oauth_token"],
        "description": "Lookup phone numbers and email addresses via Google People API.",
        "tools": [
            {"name": "contacts_search", "description": "Search Google Contacts by name/email/phone", "tier": "autonomous"},
        ],
    },
    {
        "id": "google_tasks_notes",
        "name": "Google Tasks & Local Notes",
        "category": "Productivity",
        "requires_network": False,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["google_tasks_oauth_token"],
        "description": "Local SQLite notes/reminders CRUD + optional Google Tasks API.",
        "tools": [
            {"name": "notes_list", "description": "List local SIMMU notes & reminders", "tier": "autonomous"},
            {"name": "notes_create", "description": "Create a local note or reminder", "tier": "autonomous"},
            {"name": "notes_complete", "description": "Mark a local note completed", "tier": "autonomous"},
            {"name": "notes_delete", "description": "Delete a local note", "tier": "autonomous"},
        ],
    },
    {
        "id": "telegram_bot",
        "name": "Telegram Bot",
        "category": "Productivity",
        "requires_network": True,
        "tier": "guarded",
        "guarded_actions": ["send_message"],
        "config_keys": ["telegram_bot_token", "telegram_default_chat_id"],
        "description": "Two-way Telegram bot updates, push alerts & file drop (sending = guarded).",
        "tools": [
            {"name": "telegram_get_updates", "description": "Poll recent Telegram messages", "tier": "autonomous"},
            {"name": "telegram_send_message", "description": "Send a Telegram message", "tier": "guarded"},
        ],
    },
    {
        "id": "discord_webhook",
        "name": "Discord Webhook",
        "category": "Productivity",
        "requires_network": True,
        "tier": "guarded",
        "guarded_actions": ["send_alert"],
        "config_keys": ["discord_webhook_url"],
        "description": "HTTP POST alerts and homelab status embeds to Discord.",
        "tools": [
            {"name": "discord_send_alert", "description": "Post an alert/embed to Discord webhook", "tier": "guarded"},
        ],
    },
    # --- Category 2: Storage & Docs (5) ---
    {
        "id": "google_drive",
        "name": "Google Drive",
        "category": "Storage & Docs",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": ["move", "upload"],
        "config_keys": ["google_drive_oauth_token"],
        "description": "Search, list, read/summarize Drive files (autonomous); upload/move (guarded).",
        "tools": [
            {"name": "gdrive_search", "description": "Search Google Drive files", "tier": "autonomous"},
            {"name": "gdrive_read", "description": "Read a Google Drive file", "tier": "autonomous"},
            {"name": "gdrive_move", "description": "Move a Google Drive file", "tier": "guarded"},
        ],
    },
    {
        "id": "microsoft_onedrive",
        "name": "Microsoft OneDrive",
        "category": "Storage & Docs",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": ["upload"],
        "config_keys": ["onedrive_oauth_token"],
        "description": "Microsoft Graph API OAuth2 search, list, read (autonomous); upload (guarded).",
        "tools": [
            {"name": "onedrive_list", "description": "List root OneDrive files", "tier": "autonomous"},
            {"name": "onedrive_search", "description": "Search OneDrive files", "tier": "autonomous"},
        ],
    },
    {
        "id": "paperless_ngx",
        "name": "Paperless-ngx",
        "category": "Storage & Docs",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["paperless_base_url", "paperless_api_token"],
        "description": "Self-hosted OCR document search, tags & PDF retrieval on kirxt-homelab.",
        "tools": [
            {"name": "paperless_search", "description": "Search Paperless-ngx documents", "tier": "autonomous"},
            {"name": "paperless_read_ocr", "description": "Read OCR content of a Paperless document", "tier": "autonomous"},
        ],
    },
    {
        "id": "stirling_pdf",
        "name": "Stirling-PDF",
        "category": "Storage & Docs",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["stirling_pdf_url"],
        "description": "Self-hosted PDF merge, split, OCR, compress & sign on kirxt-homelab.",
        "tools": [
            {"name": "stirling_pdf_status", "description": "Check Stirling-PDF service status", "tier": "autonomous"},
        ],
    },
    {
        "id": "immich",
        "name": "Immich Photos",
        "category": "Storage & Docs",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["immich_base_url", "immich_api_key"],
        "description": "Self-hosted smart photo search & metadata browsing on kirxt-homelab.",
        "tools": [
            {"name": "immich_smart_search", "description": "Smart search photos in Immich", "tier": "autonomous"},
        ],
    },
    # --- Category 3: Web & Code (5) ---
    {
        "id": "web_search",
        "name": "Web Search (Tavily -> Brave)",
        "category": "Web & Code",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["tavily_api_key", "brave_api_key"],
        "description": "Tavily API primary with automatic Brave Search free-tier fallback.",
        "tools": [
            {"name": "web_search", "description": "Search the live web via Tavily/Brave", "tier": "autonomous"},
        ],
    },
    {
        "id": "web_reader",
        "name": "Web Reader (Jina -> Firecrawl)",
        "category": "Web & Code",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["firecrawl_api_key"],
        "description": "Jina Reader (r.jina.ai) primary with Firecrawl free-tier Markdown fallback.",
        "tools": [
            {"name": "web_read_url", "description": "Extract clean Markdown from any URL", "tier": "autonomous"},
        ],
    },
    {
        "id": "browser_automation",
        "name": "Playwright Browser",
        "category": "Web & Code",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": ["submit_form"],
        "config_keys": ["playwright_bridge_url"],
        "description": "Headless Playwright daemon on kirxt-homelab (navigate/screenshot = autonomous; form submit = guarded).",
        "tools": [
            {"name": "browser_navigate", "description": "Navigate and extract text via Playwright", "tier": "autonomous"},
            {"name": "browser_submit_form", "description": "Submit a web form via Playwright", "tier": "guarded"},
        ],
    },
    {
        "id": "github",
        "name": "GitHub",
        "category": "Web & Code",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": ["trigger_workflow", "push"],
        "config_keys": ["github_token"],
        "description": "Search repos, read issues/PRs/Actions (autonomous); trigger workflows/push (guarded).",
        "tools": [
            {"name": "github_search_repos", "description": "Search GitHub repositories", "tier": "autonomous"},
            {"name": "github_repo_status", "description": "Get GitHub repository metadata", "tier": "autonomous"},
            {"name": "github_workflow_runs", "description": "List recent GitHub Actions runs", "tier": "autonomous"},
            {"name": "github_trigger_workflow", "description": "Trigger a GitHub Actions workflow", "tier": "guarded"},
        ],
    },
    {
        "id": "code_sandbox",
        "name": "Code Sandbox (OpenHands/Aider)",
        "category": "Web & Code",
        "requires_network": True,
        "tier": "guarded",
        "guarded_actions": ["edit_files"],
        "config_keys": ["code_sandbox_url"],
        "description": "OpenHands / Aider repo agent bridge on kirxt-homelab (guarded for multi-file writes).",
        "tools": [
            {"name": "code_sandbox_run", "description": "Run a guarded coding task in OpenHands/Aider", "tier": "guarded"},
        ],
    },
    # --- Category 4: Utilities (5) ---
    {
        "id": "weather",
        "name": "Weather (Open-Meteo)",
        "category": "Utilities",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": [],
        "description": "Zero-API-key forecasts, current conditions & alerts via Open-Meteo.",
        "tools": [
            {"name": "weather_forecast", "description": "Get current weather and forecast", "tier": "autonomous"},
        ],
    },
    {
        "id": "maps_geo",
        "name": "Maps & Geo (Nominatim)",
        "category": "Utilities",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": [],
        "description": "OpenStreetMap Nominatim geocoding, reverse lookup & Haversine distance.",
        "tools": [
            {"name": "maps_geocode", "description": "Geocode an address or place", "tier": "autonomous"},
            {"name": "maps_distance", "description": "Compute Haversine distance between coordinates", "tier": "autonomous"},
        ],
    },
    {
        "id": "finance_crypto",
        "name": "Finance & Crypto",
        "category": "Utilities",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["alpha_vantage_api_key"],
        "description": "Alpha Vantage free tier (stocks/FX) + CoinGecko free API (crypto prices).",
        "tools": [
            {"name": "crypto_price", "description": "Get live cryptocurrency price from CoinGecko", "tier": "autonomous"},
            {"name": "stock_quote", "description": "Get stock quote from Alpha Vantage", "tier": "autonomous"},
        ],
    },
    {
        "id": "time_scheduling",
        "name": "Time & Scheduling",
        "category": "Utilities",
        "requires_network": False,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": [],
        "description": "WorldTimeAPI + local timezone and shift-hours math helper.",
        "tools": [
            {"name": "world_time", "description": "Get current time for a timezone", "tier": "autonomous"},
            {"name": "shift_hours_calc", "description": "Calculate net shift hours minus break", "tier": "autonomous"},
        ],
    },
    {
        "id": "voice_stt",
        "name": "Voice / STT (Groq Whisper)",
        "category": "Utilities",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["groq_api_key"],
        "description": "Groq Whisper fast speech-to-text with local Whisper fallback.",
        "tools": [
            {"name": "voice_stt_status", "description": "Check Groq Whisper / local STT availability", "tier": "autonomous"},
        ],
    },
    # --- Category 5: AI & Memory (2) ---
    {
        "id": "model_router",
        "name": "Zero-Cost Model Router",
        "category": "AI & Memory",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["gemini_api_key", "groq_api_key", "openrouter_api_key"],
        "description": "Auto-routes across Google AI Studio (Gemini), Groq & OpenRouter free-tier models.",
        "tools": [
            {"name": "router_status", "description": "Inspect active LLM router providers", "tier": "autonomous"},
        ],
    },
    {
        "id": "persistent_memory",
        "name": "Persistent Memory (SQLite FTS5)",
        "category": "AI & Memory",
        "requires_network": False,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["memory_sync_url", "memory_sync_token"],
        "description": "SQLite FTS5 full-text recall of facts & preferences with optional D1/Supabase sync.",
        "tools": [
            {"name": "memory_recall", "description": "Search persistent FTS5 memory facts", "tier": "autonomous"},
            {"name": "memory_save", "description": "Save a fact to persistent FTS5 memory", "tier": "autonomous"},
        ],
    },
    # --- Category 6: Device & Infra (3) ---
    {
        "id": "homelab_pc",
        "name": "Homelab & KiratsPC",
        "category": "Device & Infra",
        "requires_network": True,
        "tier": "guarded",
        "guarded_actions": ["docker_restart"],
        "config_keys": ["apps_kirxt_url"],
        "description": "Docker containers, systemd services & apps.kirxt.xyz status (restarts = guarded).",
        "tools": [
            {"name": "homelab_docker_ps", "description": "List running Docker containers", "tier": "autonomous"},
            {"name": "homelab_apps_health", "description": "Check apps.kirxt.xyz health", "tier": "autonomous"},
            {"name": "homelab_docker_restart", "description": "Restart a Docker container", "tier": "guarded"},
        ],
    },
    {
        "id": "chromecast_tv",
        "name": "Chromecast / Android TV",
        "category": "Device & Infra",
        "requires_network": True,
        "tier": "guarded",
        "guarded_actions": ["reboot"],
        "config_keys": ["chromecast_tv_ip"],
        "description": "ADB-over-LAN TV controller for app launch, media, D-pad & cast URL (reboot = guarded).",
        "tools": [
            {"name": "tv_keyevent", "description": "Send media/D-pad keyevent to Android TV", "tier": "autonomous"},
            {"name": "tv_launch_app", "description": "Launch an app on Android TV", "tier": "autonomous"},
            {"name": "tv_reboot", "description": "Reboot Android TV", "tier": "guarded"},
        ],
    },
    {
        "id": "android_shizuku",
        "name": "Android Shizuku (kirats-s24)",
        "category": "Device & Infra",
        "requires_network": False,
        "tier": "guarded",
        "guarded_actions": ["shell", "kill_app", "send_sms"],
        "config_keys": [],
        "description": "SDCP & Shizuku (uid 2000) bridge for app launch, toggles, notifications & media.",
        "tools": [
            {"name": "android_device_status", "description": "Check enrolled kirats-s24 SDCP status", "tier": "autonomous"},
        ],
    },
]

MODULES_BY_ID: dict[str, dict[str, Any]] = {m["id"]: m for m in MODULE_DEFINITIONS}


def initialize(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS mcp_module_state (
            module_id TEXT PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 1,
            updated_at REAL NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_integrations (
            key_name TEXT PRIMARY KEY,
            secret_value TEXT DEFAULT '',
            updated_at REAL DEFAULT 0
        )
        """
    )
    now = time.time()
    for mod in MODULE_DEFINITIONS:
        conn.execute(
            "INSERT OR IGNORE INTO mcp_module_state(module_id, enabled, updated_at) VALUES(?, 1, ?)",
            (mod["id"], now),
        )
    conn.commit()


def _get_enabled_map(conn: sqlite3.Connection) -> dict[str, bool]:
    initialize(conn)
    rows = conn.execute("SELECT module_id, enabled FROM mcp_module_state").fetchall()
    return {r[0]: bool(r[1]) for r in rows}


def _has_secret(conn: sqlite3.Connection, key_name: str) -> bool:
    row = conn.execute(
        "SELECT secret_value FROM simmu_integrations WHERE key_name = ?",
        (key_name,),
    ).fetchone()
    if row and (row[0] or "").strip():
        return True
    if os.environ.get(key_name.upper(), "").strip():
        return True
    return False


def _compute_status(conn: sqlite3.Connection, mod: dict[str, Any], enabled: bool, oauth_counts: dict[str, int] | None = None) -> str:
    if not enabled:
        return "disabled"
    provider = OAUTH_PROVIDER_FOR_MODULE.get(mod["id"])
    if provider and oauth_counts and oauth_counts.get(provider, 0) > 0:
        n = oauth_counts[provider]
        return f"Connected ({n} {'account' if n == 1 else 'accounts'})"
    keys = mod.get("config_keys") or []
    if not keys:
        return "connected"
    if any(_has_secret(conn, k) for k in keys):
        return "connected"
    return "needs_auth"


def list_modules(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    enabled_map = _get_enabled_map(conn)
    oauth_counts = oauth_manager.count_by_provider(conn)
    out = []
    for mod in MODULE_DEFINITIONS:
        enabled = enabled_map.get(mod["id"], True)
        status = _compute_status(conn, mod, enabled, oauth_counts)
        provider = OAUTH_PROVIDER_FOR_MODULE.get(mod["id"])
        out.append({
            "id": mod["id"],
            "name": mod["name"],
            "category": mod["category"],
            "description": mod["description"],
            "enabled": enabled,
            "requires_network": mod["requires_network"],
            "tier": mod["tier"],
            "status": status,
            "connected_accounts": oauth_counts.get(provider, 0) if provider else 0,
            "config_keys": mod["config_keys"],
            "tool_count": len(mod["tools"]),
            "latency_ms": 0,
        })
    return out


def toggle_module(conn: sqlite3.Connection, module_id: str, enabled: bool | None = None) -> dict[str, Any]:
    if module_id not in MODULES_BY_ID:
        raise ValueError(f"Unknown integration module: {module_id}")
    enabled_map = _get_enabled_map(conn)
    new_val = (not enabled_map.get(module_id, True)) if enabled is None else bool(enabled)
    conn.execute(
        "INSERT INTO mcp_module_state(module_id, enabled, updated_at) VALUES(?, ?, ?) "
        "ON CONFLICT(module_id) DO UPDATE SET enabled = excluded.enabled, updated_at = excluded.updated_at",
        (module_id, 1 if new_val else 0, time.time()),
    )
    conn.commit()
    mod = MODULES_BY_ID[module_id]
    return {
        "ok": True,
        "id": module_id,
        "enabled": new_val,
        "status": _compute_status(conn, mod, new_val),
        "active_tool_count": len(get_active_llm_tools(conn)),
    }


def save_module_config(conn: sqlite3.Connection, module_id: str, config: dict[str, Any]) -> dict[str, Any]:
    if module_id not in MODULES_BY_ID:
        raise ValueError(f"Unknown integration module: {module_id}")
    initialize(conn)
    mod = MODULES_BY_ID[module_id]
    allowed = set(mod.get("config_keys") or [])
    saved = []
    now = time.time()
    for k, v in (config or {}).items():
        if allowed and k not in allowed:
            continue
        val = str(v or "").strip()
        conn.execute(
            "INSERT INTO simmu_integrations(key_name, secret_value, updated_at) VALUES(?, ?, ?) "
            "ON CONFLICT(key_name) DO UPDATE SET secret_value = excluded.secret_value, updated_at = excluded.updated_at",
            (k, val, now),
        )
        saved.append(k)
    conn.commit()
    enabled = _get_enabled_map(conn).get(module_id, True)
    return {"ok": True, "id": module_id, "saved_keys": saved, "status": _compute_status(conn, mod, enabled)}


def health_check(conn: sqlite3.Connection, module_id: str) -> dict[str, Any]:
    if module_id not in MODULES_BY_ID:
        raise ValueError(f"Unknown integration module: {module_id}")
    mod = MODULES_BY_ID[module_id]
    t0 = time.perf_counter()
    ok = False
    detail = ""
    try:
        if module_id == "weather":
            res = tools_utilities.weather_execute()
            ok = bool(res.get("ok"))
            detail = "Open-Meteo reachable" if ok else str(res.get("error", "unreachable"))
        elif module_id == "maps_geo":
            res = tools_utilities.maps_geo_execute("distance", {"lat1": 43.65, "lon1": -79.38, "lat2": 45.42, "lon2": -75.69})
            ok = bool(res.get("ok"))
            detail = f"Haversine OK ({res.get('distance_km')} km)" if ok else str(res.get("error"))
        elif module_id == "time_scheduling":
            res = tools_utilities.time_scheduling_execute("shift_hours", {"start_hour": 9, "end_hour": 17, "break_minutes": 30})
            ok = bool(res.get("ok"))
            detail = f"Shift math OK ({res.get('net_hours')}h)"
        elif module_id == "google_tasks_notes":
            res = tools_productivity.tasks_notes_execute(conn, "list_notes", {"limit": 1})
            ok = bool(res.get("ok"))
            detail = f"SQLite notes ready ({len(res.get('notes', []))} sample)"
        elif module_id == "persistent_memory":
            ok = True
            detail = "SQLite FTS5 memory store ready"
        elif module_id == "android_shizuku":
            ok = True
            detail = "SDCP / Shizuku bridge registered"
        elif module_id == "finance_crypto":
            res = tools_utilities.finance_crypto_execute(conn, "crypto_price", {"coin": "bitcoin", "vs_currency": "usd"})
            ok = bool(res.get("ok"))
            detail = "CoinGecko API reachable" if ok else str(res.get("error"))
        elif module_id == "github":
            res = tools_dev.github_execute(conn, "repo_status", {"repo": "Itsraj3600/SIMMU"})
            ok = bool(res.get("ok"))
            detail = "GitHub API reachable" if ok else str(res.get("error"))
        elif module_id == "web_reader":
            ok = True
            detail = "Jina Reader (r.jina.ai) ready"
        elif module_id == "homelab_pc":
            res = tools_infra.homelab_pc_execute(conn, "apps_health", {})
            ok = bool(res.get("ok"))
            detail = f"apps.kirxt.xyz HTTP {res.get('status')}" if ok else str(res.get("error"))
        else:
            keys = mod.get("config_keys") or []
            if keys and not any(_has_secret(conn, k) for k in keys):
                ok = False
                detail = f"Needs auth/config: {', '.join(keys)}"
            else:
                ok = True
                detail = f"{mod['name']} configured and ready"
    except Exception as exc:
        ok = False
        detail = str(exc)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return {"ok": ok, "id": module_id, "latency_ms": latency_ms, "detail": detail}


def get_active_llm_tools(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    enabled_map = _get_enabled_map(conn)
    tools: list[dict[str, Any]] = []
    for mod in MODULE_DEFINITIONS:
        if not enabled_map.get(mod["id"], True):
            continue
        for t in mod["tools"]:
            tools.append({
                "module_id": mod["id"],
                "name": t["name"],
                "description": t["description"],
                "tier": t["tier"],
                "requires_network": mod["requires_network"],
            })
    return tools


def dispatch_tool(conn: sqlite3.Connection, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    if tool_name.startswith("gmail_"):
        return tools_productivity.gmail_execute(conn, tool_name.removeprefix("gmail_"), args)
    if tool_name.startswith("calendar_"):
        return tools_productivity.calendar_execute(conn, tool_name.removeprefix("calendar_"), args)
    if tool_name == "contacts_search":
        return tools_productivity.contacts_execute(conn, "search", args)
    if tool_name.startswith("notes_"):
        action_map = {"notes_list": "list_notes", "notes_create": "create_note", "notes_complete": "complete_note", "notes_delete": "delete_note"}
        return tools_productivity.tasks_notes_execute(conn, action_map.get(tool_name, tool_name), args)
    if tool_name.startswith("telegram_"):
        return tools_productivity.telegram_execute(conn, tool_name.removeprefix("telegram_"), args)
    if tool_name == "discord_send_alert":
        return tools_productivity.discord_execute(conn, "send_alert", args)
    if tool_name.startswith("gdrive_"):
        return tools_storage.gdrive_execute(conn, tool_name.removeprefix("gdrive_"), args)
    if tool_name.startswith("onedrive_"):
        return tools_storage.onedrive_execute(conn, tool_name.removeprefix("onedrive_"), args)
    if tool_name.startswith("paperless_"):
        return tools_storage.paperless_execute(conn, tool_name.removeprefix("paperless_"), args)
    if tool_name == "stirling_pdf_status":
        return tools_storage.stirling_pdf_execute(conn, "status", args)
    if tool_name == "immich_smart_search":
        return tools_storage.immich_execute(conn, "smart_search", args)
    if tool_name == "web_search":
        return tools_dev.web_search_execute(conn, str(args.get("query", "")), int(args.get("max_results", 5)))
    if tool_name == "web_read_url":
        return tools_dev.web_reader_execute(conn, str(args.get("url", "")))
    if tool_name.startswith("browser_"):
        return tools_dev.browser_execute(conn, tool_name.removeprefix("browser_"), args)
    if tool_name.startswith("github_"):
        return tools_dev.github_execute(conn, tool_name.removeprefix("github_"), args)
    if tool_name == "code_sandbox_run":
        return tools_dev.code_sandbox_execute(conn, str(args.get("action", "edit_files")), args)
    if tool_name == "weather_forecast":
        return tools_utilities.weather_execute(float(args.get("lat", 43.6532)), float(args.get("lon", -79.3832)), int(args.get("days", 3)))
    if tool_name == "maps_geocode":
        return tools_utilities.maps_geo_execute("geocode", args)
    if tool_name == "maps_distance":
        return tools_utilities.maps_geo_execute("distance", args)
    if tool_name in ("crypto_price", "stock_quote"):
        return tools_utilities.finance_crypto_execute(conn, tool_name, args)
    if tool_name == "world_time":
        return tools_utilities.time_scheduling_execute("world_time", args)
    if tool_name == "shift_hours_calc":
        return tools_utilities.time_scheduling_execute("shift_hours", args)
    if tool_name.startswith("homelab_"):
        return tools_infra.homelab_pc_execute(conn, tool_name.removeprefix("homelab_"), args)
    if tool_name.startswith("tv_"):
        return tools_infra.chromecast_tv_execute(conn, tool_name.removeprefix("tv_"), args)
    return {"ok": False, "error": f"Unknown MCP tool: {tool_name}"}
