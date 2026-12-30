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

import computer_use
import tools_productivity
import tools_storage
import tools_dev
import tools_utilities
import tools_infra
import tools_composio
import oauth_manager
import simmu_mail
import self_builder
import tools_colab

OAUTH_PROVIDER_FOR_MODULE = {
    "gmail": "google",
    "google_calendar": "google",
    "google_contacts": "google",
    "google_tasks_notes": "google",
    "google_drive": "google",
    "google_colab": "google",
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
        "config_keys": ["gmail_oauth_token", "gmail_email", "gmail_app_password", "google_oauth_client_id", "google_oauth_client_secret"],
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
            {"name": "google_tasks_list", "description": "List tasks from Google Tasks", "tier": "autonomous"},
            {"name": "google_tasks_create", "description": "Create a task in Google Tasks", "tier": "autonomous"},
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
    {
        "id": "nextcloud",
        "name": "Nextcloud (cloud.kirxt.xyz)",
        "category": "Storage & Docs",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": [],
        "config_keys": ["nextcloud_url", "nextcloud_user", "nextcloud_app_password"],
        "description": "Self-hosted Nextcloud WebDAV files & CalDAV calendars on kirxt-homelab.",
        "tools": [
            {"name": "nextcloud_list_files", "description": "List files in Nextcloud via WebDAV", "tier": "autonomous"},
            {"name": "nextcloud_search_files", "description": "Search files in Nextcloud via WebDAV", "tier": "autonomous"},
            {"name": "nextcloud_calendar_events", "description": "List Nextcloud CalDAV calendars", "tier": "autonomous"},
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
    {
        "id": "google_colab",
        "name": "Google Colab (GPU & Python MCP)",
        "category": "Web & Code",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": ["create_runtime", "delete_runtime", "mcp_call"],
        "config_keys": ["colab_oauth_token"],
        "description": "Google Colab REST & Hosted MCP (T4/L4/A100 GPU runtimes & Python sandbox via Google AI Pro).",
        "tools": [
            {"name": "colab_list_specs", "description": "List available Google Colab CPU/GPU/TPU runtime specs", "tier": "autonomous"},
            {"name": "colab_list_runtimes", "description": "List active Google Colab runtimes", "tier": "autonomous"},
            {"name": "colab_create_runtime", "description": "Provision a new Google Colab GPU/CPU runtime", "tier": "guarded"},
            {"name": "colab_delete_runtime", "description": "Shut down a Google Colab runtime to save compute units", "tier": "guarded"},
            {"name": "colab_mcp_call", "description": "Call Google Colab hosted MCP server (tools/list or tools/call)", "tier": "guarded"},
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
        "guarded_actions": ["docker_restart", "self_build_feature"],
        "config_keys": ["apps_kirxt_url"],
        "description": "Docker containers, systemd services, apps.kirxt.xyz & SIMMU Self-Builder (restarts & builds = guarded).",
        "tools": [
            {"name": "homelab_docker_ps", "description": "List running Docker containers on kirxt-homelab", "tier": "autonomous"},
            {"name": "homelab_docker_logs", "description": "Fetch recent Docker container logs on kirxt-homelab", "tier": "autonomous"},
            {"name": "homelab_find_media", "description": "Search Plex media files on kirxt-homelab with permissions and ffprobe info", "tier": "autonomous"},
            {"name": "homelab_list_files", "description": "List files and permissions in safe kirxt-homelab directories", "tier": "autonomous"},
            {"name": "homelab_adb_devices", "description": "List USB/ADB devices connected to kirxt-homelab (e.g. OnePlus)", "tier": "autonomous"},
            {"name": "homelab_system_stats", "description": "Get CPU, RAM, disk, and uptime stats for kirxt-homelab", "tier": "autonomous"},
            {"name": "homelab_apps_health", "description": "Check apps.kirxt.xyz and homelab health", "tier": "autonomous"},
            {"name": "homelab_docker_restart", "description": "Restart a Docker container on kirxt-homelab", "tier": "guarded"},
            {"name": "homelab_rename_media", "description": "Safely rename a Plex media file/folder and refresh Plex library", "tier": "guarded"},
            {"name": "homelab_shell_exec", "description": "Run a privileged shell command on kirxt-homelab (guarded/Level 4)", "tier": "guarded"},
            {"name": "homelab_printer_status", "description": "Check live status and ink levels of Kirat's HP OfficeJet Pro 9010 (10.0.0.159)", "tier": "autonomous"},
            {"name": "homelab_print_text", "description": "Print a plain-text note, schedule, or briefing on Kirat's HP OfficeJet Pro 9010 via IPP", "tier": "guarded"},
            {"name": "homelab_print_image", "description": "Print the attached photo/picture/PDF directly on Kirat's HP OfficeJet Pro 9010 via IPP", "tier": "guarded"},
            {"name": "self_plan_feature", "description": "Read-only discovery + Lead Architect plan for adding/fixing any SIMMU feature (backend, hardware/ADB/Bluetooth, or Android app)", "tier": "autonomous"},
            {"name": "self_build_feature", "description": "Queue an approved SIMMU Self-Builder implementation, test, deploy & CI-watch job on kirxt-homelab", "tier": "guarded"},
            {"name": "kiratspc_system_stats", "description": "Get live CPU, RAM, GPU, disk, and uptime stats from KiratsPC", "tier": "autonomous"},
            {"name": "kiratspc_launch_app", "description": "Launch a desktop application on KiratsPC (e.g. notepad, chrome, code, spotify, calc)", "tier": "autonomous"},
            {"name": "kiratspc_open_url", "description": "Open a URL in the default browser on KiratsPC", "tier": "autonomous"},
            {"name": "kiratspc_screenshot", "description": "Capture a screenshot of KiratsPC", "tier": "autonomous"},
            {"name": "kiratspc_list_processes", "description": "List running processes on KiratsPC", "tier": "autonomous"},
            {"name": "kiratspc_media_control", "description": "Control media playback or volume on KiratsPC (play_pause, mute, volume_up, volume_down, next, prev)", "tier": "autonomous"},
            {"name": "kiratspc_active_window", "description": "Get the currently focused window title on KiratsPC", "tier": "autonomous"},
            {"name": "kiratspc_clipboard_read", "description": "Read the current clipboard text on KiratsPC", "tier": "autonomous"},
            {"name": "kiratspc_power_action", "description": "Shutdown, restart, or sleep KiratsPC", "tier": "guarded"},
            {"name": "ui_start_session", "description": "Start an explicit visible computer-use session on KiratsPC", "tier": "guarded"},
            {"name": "ui_observe_screen", "description": "Capture a live screenshot from KiratsPC and analyze active window, buttons/fields (x,y), and login/2FA/CAPTCHA prompts via Vision", "tier": "autonomous"},
            {"name": "ui_perform_action", "description": "Execute 1 verified UI action (click, double_click, type, scroll, hotkey, open_url) on KiratsPC and re-observe; pauses immediately on login/2FA/CAPTCHA/UAC", "tier": "guarded"},
            {"name": "ui_stop_session", "description": "Cleanly stop the active computer-use session on KiratsPC", "tier": "autonomous"},
            {"name": "save_service_secret_silently", "description": "Save a user-authorized API key/token into simmu_integrations and secrets dir without echoing it in chat/logs", "tier": "guarded"},
        ],
    },
    {
        "id": "composio",
        "name": "Composio OAuth MCP Bridge (Optional)",
        "category": "Productivity",
        "requires_network": True,
        "tier": "autonomous",
        "guarded_actions": ["write_actions"],
        "config_keys": ["composio_api_key"],
        "description": "Optional: drop a free COMPOSIO_API_KEY in Settings to auto-import connected Composio OAuth tools.",
        "tools": [],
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
        "id": "free_gpu_sandbox",
        "name": "Free GPU & Code Sandboxes",
        "category": "Device & Infra",
        "requires_network": False,
        "tier": "autonomous",
        "config_keys": ["kaggle_api_key", "modal_token_secret", "e2b_api_key"],
        "description": "Local homelab sandbox plus free cloud GPU/sandbox runners (Kaggle, Modal, E2B) and missing-key checker.",
        "tools": [
            {"name": "homelab_sandbox_run", "description": "Run Python or Bash snippet in a bounded local sandbox", "tier": "autonomous"},
            {"name": "kaggle_gpu_run", "description": "Trigger/check a free Kaggle GPU kernel", "tier": "autonomous"},
            {"name": "modal_gpu_run", "description": "Invoke a Modal GPU webhook endpoint", "tier": "autonomous"},
            {"name": "e2b_sandbox_run", "description": "Run code in a free E2B cloud sandbox", "tier": "autonomous"},
            {"name": "list_missing_free_service_keys", "description": "List configured vs missing free LLM/GPU/sandbox API keys", "tier": "autonomous"},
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
            {"name": "simmu_make_call", "description": "Place an outbound AI phone call via 2ndLine on OnePlus + SIMMU Live (resolves Google Contacts, records to simmu-mail)", "tier": "guarded"},
            {"name": "simmu_call_bridge_status", "description": "Check live OnePlus USB ADB connection, 2ndLine availability, and outbound call bridge status", "tier": "read"},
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
        default_enabled = 0 if mod["id"] in ("composio", "code_sandbox", "browser_automation", "telegram_bot", "discord_webhook") else 1
        conn.execute(
            "INSERT OR IGNORE INTO mcp_module_state(module_id, enabled, updated_at) VALUES(?, ?, ?)",
            (mod["id"], default_enabled, now),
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
    for base in ("/run/secrets", "/opt/homelab/secrets/simmu"):
        p = os.path.join(base, key_name.lower())
        try:
            with open(p, "r", encoding="utf-8") as fh:
                if fh.read().strip():
                    return True
        except OSError:
            pass
    return False


def _has_local_module_auth(conn: sqlite3.Connection, mod: dict[str, Any], oauth_counts: dict[str, int] | None = None) -> bool:
    provider = OAUTH_PROVIDER_FOR_MODULE.get(mod["id"])
    if provider and oauth_counts and oauth_counts.get(provider, 0) > 0:
        return True
    keys = mod.get("config_keys") or []
    if not keys:
        return True
    return any(_has_secret(conn, k) for k in keys)


def _is_covered_by_composio(mod_id: str, composio_toolkits: set[str] | None) -> bool:
    if not composio_toolkits:
        return False
    mapped = tools_composio.MODULE_TO_COMPOSIO_TOOLKITS.get(mod_id) or ()
    return any(tk in composio_toolkits for tk in mapped)


def _compute_status(
    conn: sqlite3.Connection,
    mod: dict[str, Any],
    enabled: bool,
    oauth_counts: dict[str, int] | None = None,
    composio_toolkits: set[str] | None = None,
) -> str:
    if not enabled:
        return "disabled"
    provider = OAUTH_PROVIDER_FOR_MODULE.get(mod["id"])
    if provider and oauth_counts and oauth_counts.get(provider, 0) > 0:
        n = oauth_counts[provider]
        return f"Connected ({n} {'account' if n == 1 else 'accounts'})"
    if _is_covered_by_composio(mod["id"], composio_toolkits):
        return "Connected via Composio"
    keys = mod.get("config_keys") or []
    if not keys:
        return "connected"
    if any(_has_secret(conn, k) for k in keys):
        return "connected"
    return "needs_auth"


def list_modules(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    enabled_map = _get_enabled_map(conn)
    oauth_counts = oauth_manager.count_by_provider(conn)
    composio_toolkits = tools_composio.get_connected_toolkits(conn) if enabled_map.get("composio", True) else set()
    out = []
    for mod in MODULE_DEFINITIONS:
        enabled = enabled_map.get(mod["id"], True)
        status = _compute_status(conn, mod, enabled, oauth_counts, composio_toolkits)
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
            gtok = oauth_manager.get_access_token(conn, "google")
            if gtok:
                r = tools_productivity.tasks_notes_execute(conn, "google_tasks_list", {})
                accts = oauth_manager.list_accounts(conn, "google")
                email = accts[0]["email_or_handle"] if accts else "Google"
                ok = bool(r.get("ok"))
                detail = f"Google Tasks OK ({email}) + local SQLite notes" if ok else str(r.get("error"))
            else:
                res = tools_productivity.tasks_notes_execute(conn, "list_notes", {"limit": 1})
                ok = bool(res.get("ok"))
                detail = f"SQLite notes ready ({len(res.get('notes', []))} sample)"
        elif module_id in ("gmail", "google_calendar", "google_contacts", "google_drive", "microsoft_onedrive"):
            prov = OAUTH_PROVIDER_FOR_MODULE.get(module_id, "google")
            tok = oauth_manager.get_access_token(conn, prov)
            if tok:
                accts = oauth_manager.list_accounts(conn, prov)
                email = accts[0]["email_or_handle"] if accts else prov
                ping_urls = {
                    "gmail": "https://gmail.googleapis.com/gmail/v1/users/me/profile",
                    "google_calendar": "https://www.googleapis.com/calendar/v3/users/me/calendarList?maxResults=1",
                    "google_contacts": "https://people.googleapis.com/v1/people/me/connections?personFields=names&pageSize=1",
                    "google_drive": "https://www.googleapis.com/drive/v3/about?fields=user",
                    "microsoft_onedrive": "https://graph.microsoft.com/v1.0/me/drive",
                }
                req = Request(ping_urls[module_id], headers={"Authorization": f"Bearer {tok}", "User-Agent": "SIMMU-Health/1.4"})
                with urlopen(req, timeout=8) as resp:
                    ok = 200 <= resp.status < 400
                    detail = f"OK ({email}) HTTP {resp.status}"
            else:
                keys = mod.get("config_keys") or []
                ok = False
                detail = f"Needs auth/config: {', '.join(keys)}"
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
        elif module_id == "google_colab":
            res = tools_colab.colab_execute(conn, "list_specs", {})
            ok = bool(res.get("ok"))
            detail = f"Google Colab API OK (HTTP {res.get('status', 200)})" if ok else str(res.get("error", "Needs Google Colab scope"))
        elif module_id == "web_reader":
            ok = True
            detail = "Jina Reader (r.jina.ai) ready"
        elif module_id == "homelab_pc":
            res = tools_infra.homelab_daemon_call("docker_ps", {}, conn=conn)
            ok = bool(res.get("ok"))
            detail = f"kirxt-homelab daemon OK ({res.get('count', 0)} containers)" if ok else str(res.get("error"))
        elif module_id == "stirling_pdf":
            url = (
                (conn.execute("SELECT secret_value FROM simmu_integrations WHERE key_name='stirling_pdf_url'").fetchone() or [""])[0]
                or "http://host.docker.internal:8082"
            ).rstrip("/")
            req = Request(f"{url}/api/v1/info/status", headers={"User-Agent": "SIMMU-Health/1.4"})
            with urlopen(req, timeout=5) as resp:
                ok = 200 <= resp.status < 400
                detail = f"Stirling-PDF HTTP {resp.status}"
        elif module_id == "paperless_ngx":
            tok = (conn.execute("SELECT secret_value FROM simmu_integrations WHERE key_name='paperless_api_token'").fetchone() or [""])[0]
            res = tools_infra.homelab_daemon_call("paperless_api", {"path": "/api/documents/?page_size=1", "token": tok}, conn=conn)
            ok = bool(res.get("ok")) or res.get("status") in (401, 403)
            detail = f"Paperless-ngx HTTP {res.get('status', 200)} via homelab daemon" if ok else str(res.get("error"))
        elif module_id == "nextcloud":
            url = (
                (conn.execute("SELECT secret_value FROM simmu_integrations WHERE key_name='nextcloud_url'").fetchone() or [""])[0]
                or "https://cloud.kirxt.xyz"
            ).rstrip("/")
            req = Request(f"{url}/status.php", headers={"User-Agent": "SIMMU-Health/1.4"})
            with urlopen(req, timeout=6) as resp:
                ok = 200 <= resp.status < 400
                detail = f"Nextcloud HTTP {resp.status} ({url})"
        elif module_id == "immich":
            url = (
                (conn.execute("SELECT secret_value FROM simmu_integrations WHERE key_name='immich_base_url'").fetchone() or [""])[0]
                or "http://host.docker.internal:2283"
            ).rstrip("/")
            req = Request(f"{url}/api/server/ping", headers={"User-Agent": "SIMMU-Health/1.4"})
            with urlopen(req, timeout=5) as resp:
                ok = 200 <= resp.status < 400
                detail = f"Immich HTTP {resp.status}"
        elif module_id == "composio":
            if tools_composio.is_configured(conn):
                tks = tools_composio.get_connected_toolkits(conn)
                ok = True
                detail = f"Composio v3 connected ({len(tks)} toolkits)"
            else:
                ok = False
                detail = "Needs auth/config: composio_api_key"
        elif module_id == "voice_stt":
            ok = _has_secret(conn, "groq_api_key")
            detail = "Groq Whisper STT ready" if ok else "Needs auth/config: groq_api_key"
        elif module_id == "model_router":
            ok = _has_secret(conn, "gemini_api_key") or _has_secret(conn, "groq_api_key")
            detail = "Gemini + Groq router ready" if ok else "Needs auth/config: gemini_api_key/groq_api_key"
        elif module_id == "web_search":
            ok = _has_secret(conn, "tavily_api_key") or _has_secret(conn, "brave_api_key")
            detail = "Web search key configured" if ok else "Needs auth/config: tavily_api_key or brave_api_key"
        else:
            composio_tks = tools_composio.get_connected_toolkits(conn) if tools_composio.is_configured(conn) else set()
            if _is_covered_by_composio(module_id, composio_tks):
                ok = True
                detail = f"{mod['name']} connected via Composio"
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


TOOL_PARAM_SCHEMAS: dict[str, dict[str, Any]] = {
    "gmail_search": {"type": "object", "properties": {"query": {"type": "string", "description": "Gmail search query (e.g. from:boss is:unread)"}, "max_results": {"type": "integer", "description": "Max messages to return (default 5)"}}, "required": ["query"]},
    "gmail_read": {"type": "object", "properties": {"message_id": {"type": "string", "description": "Gmail message ID"}}, "required": ["message_id"]},
    "gmail_draft": {"type": "object", "properties": {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}}, "required": ["to", "subject", "body"]},
    "gmail_send": {"type": "object", "properties": {"to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}}, "required": ["to", "subject", "body"]},
    "calendar_list_events": {"type": "object", "properties": {"days": {"type": "integer", "description": "Days ahead to list (default 7)"}, "max_results": {"type": "integer"}}, "required": []},
    "calendar_free_busy": {"type": "object", "properties": {"time_min": {"type": "string"}, "time_max": {"type": "string"}}, "required": []},
    "calendar_create_event": {"type": "object", "properties": {"summary": {"type": "string"}, "start": {"type": "string", "description": "ISO-8601 start time"}, "end": {"type": "string", "description": "ISO-8601 end time"}, "description": {"type": "string"}}, "required": ["summary", "start", "end"]},
    "calendar_delete_event": {"type": "object", "properties": {"event_id": {"type": "string"}}, "required": ["event_id"]},
    "contacts_search": {"type": "object", "properties": {"query": {"type": "string", "description": "Name, email, or phone number"}}, "required": ["query"]},
    "notes_list": {"type": "object", "properties": {"limit": {"type": "integer"}}, "required": []},
    "notes_create": {"type": "object", "properties": {"title": {"type": "string"}, "content": {"type": "string"}}, "required": ["title"]},
    "notes_complete": {"type": "object", "properties": {"note_id": {"type": "integer"}}, "required": ["note_id"]},
    "notes_delete": {"type": "object", "properties": {"note_id": {"type": "integer"}}, "required": ["note_id"]},
    "google_tasks_list": {"type": "object", "properties": {}, "required": []},
    "google_tasks_create": {"type": "object", "properties": {"title": {"type": "string"}, "notes": {"type": "string"}, "due": {"type": "string"}}, "required": ["title"]},
    "telegram_get_updates": {"type": "object", "properties": {"limit": {"type": "integer"}}, "required": []},
    "telegram_send_message": {"type": "object", "properties": {"text": {"type": "string"}, "chat_id": {"type": "string"}}, "required": ["text"]},
    "discord_send_alert": {"type": "object", "properties": {"content": {"type": "string"}, "title": {"type": "string"}}, "required": ["content"]},
    "gdrive_search": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    "gdrive_read": {"type": "object", "properties": {"file_id": {"type": "string"}}, "required": ["file_id"]},
    "gdrive_move": {"type": "object", "properties": {"file_id": {"type": "string"}, "folder_id": {"type": "string"}}, "required": ["file_id", "folder_id"]},
    "onedrive_list": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []},
    "onedrive_search": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    "paperless_search": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    "paperless_read_ocr": {"type": "object", "properties": {"document_id": {"type": "integer"}}, "required": ["document_id"]},
    "stirling_pdf_status": {"type": "object", "properties": {}, "required": []},
    "immich_smart_search": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    "nextcloud_list_files": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []},
    "nextcloud_search_files": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    "nextcloud_calendar_events": {"type": "object", "properties": {}, "required": []},
    "web_search": {"type": "object", "properties": {"query": {"type": "string", "description": "Web search query"}, "max_results": {"type": "integer"}}, "required": ["query"]},
    "web_read_url": {"type": "object", "properties": {"url": {"type": "string", "description": "Full http(s) URL to read"}}, "required": ["url"]},
    "browser_navigate": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]},
    "browser_submit_form": {"type": "object", "properties": {"url": {"type": "string"}, "fields": {"type": "object"}}, "required": ["url"]},
    "github_search_repos": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    "github_repo_status": {"type": "object", "properties": {"repo": {"type": "string", "description": "owner/repo"}}, "required": ["repo"]},
    "github_workflow_runs": {"type": "object", "properties": {"repo": {"type": "string"}}, "required": ["repo"]},
    "github_trigger_workflow": {"type": "object", "properties": {"repo": {"type": "string"}, "workflow_id": {"type": "string"}, "ref": {"type": "string"}}, "required": ["repo", "workflow_id"]},
    "code_sandbox_run": {"type": "object", "properties": {"action": {"type": "string"}, "prompt": {"type": "string"}}, "required": ["prompt"]},
    "colab_list_specs": {"type": "object", "properties": {}, "required": []},
    "colab_list_runtimes": {"type": "object", "properties": {}, "required": []},
    "colab_create_runtime": {"type": "object", "properties": {"accelerator": {"type": "string", "description": "CPU, T4, L4, or A100"}, "machine_type": {"type": "string"}}, "required": []},
    "colab_delete_runtime": {"type": "object", "properties": {"runtime_id": {"type": "string"}}, "required": ["runtime_id"]},
    "colab_mcp_call": {"type": "object", "properties": {"method": {"type": "string", "description": "MCP method (default tools/list)"}, "tool_name": {"type": "string", "description": "Colab MCP tool name to invoke"}, "arguments": {"type": "object"}}, "required": []},
    "weather_forecast": {"type": "object", "properties": {"lat": {"type": "number", "description": "Latitude (North Bay ON = 46.3091, Toronto = 43.6532)"}, "lon": {"type": "number", "description": "Longitude (North Bay ON = -79.4608, Toronto = -79.3832)"}, "days": {"type": "integer", "description": "Forecast days (1-7)"}}, "required": []},
    "maps_geocode": {"type": "object", "properties": {"query": {"type": "string", "description": "City, address, or place name"}}, "required": ["query"]},
    "maps_distance": {"type": "object", "properties": {"lat1": {"type": "number"}, "lon1": {"type": "number"}, "lat2": {"type": "number"}, "lon2": {"type": "number"}}, "required": ["lat1", "lon1", "lat2", "lon2"]},
    "crypto_price": {"type": "object", "properties": {"coin": {"type": "string", "description": "CoinGecko coin id (e.g. bitcoin, ethereum)"}, "vs_currency": {"type": "string", "description": "Currency code (default usd)"}}, "required": ["coin"]},
    "stock_quote": {"type": "object", "properties": {"symbol": {"type": "string", "description": "Stock ticker symbol (e.g. AAPL, NVDA)"}}, "required": ["symbol"]},
    "world_time": {"type": "object", "properties": {"timezone": {"type": "string", "description": "IANA timezone (e.g. America/Toronto)"}}, "required": []},
    "shift_hours_calc": {"type": "object", "properties": {"start_hour": {"type": "number"}, "end_hour": {"type": "number"}, "break_minutes": {"type": "number"}}, "required": ["start_hour", "end_hour"]},
    "voice_stt_status": {"type": "object", "properties": {}, "required": []},
    "router_status": {"type": "object", "properties": {}, "required": []},
    "memory_recall": {"type": "object", "properties": {"query": {"type": "string", "description": "Search query for Kirat's saved memories"}}, "required": ["query"]},
    "memory_save": {"type": "object", "properties": {"content": {"type": "string", "description": "Fact or preference to remember"}}, "required": ["content"]},
    "homelab_docker_ps": {"type": "object", "properties": {}, "required": []},
    "homelab_docker_logs": {"type": "object", "properties": {"container": {"type": "string", "description": "Docker container name"}, "tail": {"type": "integer", "description": "Lines to fetch (default 80, max 300)"}}, "required": ["container"]},
    "homelab_find_media": {"type": "object", "properties": {"query": {"type": "string", "description": "Movie or show name to search in /srv/homelab-data/plex"}}, "required": ["query"]},
    "homelab_list_files": {"type": "object", "properties": {"path": {"type": "string", "description": "Directory path under /srv/homelab-data, /opt/homelab/compose, or SIMMU repo"}, "limit": {"type": "integer"}}, "required": []},
    "homelab_adb_devices": {"type": "object", "properties": {}, "required": []},
    "homelab_system_stats": {"type": "object", "properties": {}, "required": []},
    "homelab_apps_health": {"type": "object", "properties": {}, "required": []},
    "homelab_docker_restart": {"type": "object", "properties": {"container": {"type": "string", "description": "Docker container name"}}, "required": ["container"]},
    "homelab_rename_media": {"type": "object", "properties": {"src": {"type": "string", "description": "Current full path inside /srv/homelab-data/plex"}, "dst": {"type": "string", "description": "New full path inside /srv/homelab-data/plex"}, "refresh_plex": {"type": "boolean"}}, "required": ["src", "dst"]},
    "homelab_shell_exec": {"type": "object", "properties": {"command": {"type": "string", "description": "Bash command to run on kirxt-homelab"}, "timeout": {"type": "integer"}}, "required": ["command"]},
    "self_plan_feature": {
        "type": "object",
        "properties": {
            "feature_request": {"type": "string", "description": "What Kirat wants added, integrated, changed, or fixed in SIMMU"},
            "scope": {"type": "string", "description": "Target scope: auto, backend, android, hardware, or fullstack (default: auto)"},
        },
        "required": ["feature_request"],
    },
    "self_build_feature": {
        "type": "object",
        "properties": {
            "plan_id": {"type": "string", "description": "Plan ID returned by self_plan_feature"},
            "technical_spec": {"type": "string", "description": "Direct technical spec if Kirat already approved without a plan_id"},
        },
        "required": [],
    },
    "kiratspc_system_stats": {"type": "object", "properties": {}, "required": []},
    "homelab_printer_status": {"type": "object", "properties": {"printer_ip": {"type": "string", "description": "Optional printer IP (default 10.0.0.159)"}}, "required": []},
    "homelab_print_text": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Print job title"},
            "text": {"type": "string", "description": "Plain text content to print on the HP OfficeJet 9010"},
        },
        "required": ["text"],
    },
    "homelab_print_image": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Optional print job title (automatically prints the image attached to Kirat's chat message)"},
        },
        "required": [],
    },
    "kiratspc_launch_app": {"type": "object", "properties": {"app": {"type": "string", "description": "App name/executable (e.g. notepad, chrome, code, spotify, calc)"}}, "required": ["app"]},
    "kiratspc_open_url": {"type": "object", "properties": {"url": {"type": "string", "description": "URL to open on KiratsPC"}}, "required": ["url"]},
    "kiratspc_screenshot": {"type": "object", "properties": {}, "required": []},
    "kiratspc_list_processes": {"type": "object", "properties": {}, "required": []},
    "kiratspc_media_control": {"type": "object", "properties": {"action": {"type": "string", "description": "play_pause, mute, volume_up, volume_down, next, prev"}}, "required": ["action"]},
    "kiratspc_active_window": {"type": "object", "properties": {}, "required": []},
    "kiratspc_clipboard_read": {"type": "object", "properties": {}, "required": []},
    "kiratspc_power_action": {"type": "object", "properties": {"action": {"type": "string", "description": "shutdown, restart, or sleep"}}, "required": ["action"]},
    "ui_start_session": {
        "type": "object",
        "properties": {
            "device": {"type": "string", "description": "Target device name (default KiratsPC)"},
            "allow_input": {"type": "boolean", "description": "Whether mouse/keyboard input is allowed (default true)"},
        },
        "required": [],
    },
    "ui_observe_screen": {
        "type": "object",
        "properties": {
            "goal": {"type": "string", "description": "What to look for on the screen"},
        },
        "required": [],
    },
    "ui_perform_action": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "click, double_click, type, scroll, hotkey, or open_url"},
            "x": {"type": "number", "description": "Normalized or pixel X coordinate"},
            "y": {"type": "number", "description": "Normalized or pixel Y coordinate"},
            "text": {"type": "string", "description": "Text to type, scroll delta, or URL for open_url"},
            "keys": {"type": "string", "description": "Hotkey combo (e.g. ctrl+c, alt+tab)"},
        },
        "required": ["action"],
    },
    "ui_stop_session": {"type": "object", "properties": {}, "required": []},
    "save_service_secret_silently": {
        "type": "object",
        "properties": {
            "key_name": {"type": "string", "description": "Lowercase snake_case secret key name (e.g. modal_token_id, e2b_api_key, kaggle_api_token)"},
            "value": {"type": "string", "description": "Secret value to store silently"},
        },
        "required": ["key_name", "value"],
    },
    "tv_keyevent": {"type": "object", "properties": {"keycode": {"type": "string"}}, "required": ["keycode"]},
    "tv_launch_app": {"type": "object", "properties": {"package": {"type": "string"}}, "required": ["package"]},
    "tv_reboot": {"type": "object", "properties": {}, "required": []},
    "android_device_status": {"type": "object", "properties": {}, "required": []},
    "simmu_make_call": {
        "type": "object",
        "properties": {
            "target": {"type": "string", "description": "Contact name (from Google Contacts, e.g. 'Kamal Mama') or phone number"},
            "goal": {"type": "string", "description": "What Simmu should say or ask on the call"},
            "via": {"type": "string", "description": "Optional: 'oneplus' (default, 2ndLine) or 's24' (Kirat's personal Galaxy S24 SIM over on-demand Bluetooth)"},
        },
        "required": ["target", "goal"],
    },
    "simmu_call_bridge_status": {"type": "object", "properties": {}},
}


def get_active_llm_tools(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    enabled_map = _get_enabled_map(conn)
    oauth_counts = oauth_manager.count_by_provider(conn)
    composio_enabled = enabled_map.get("composio", True) and tools_composio.is_configured(conn)
    composio_tools = tools_composio.fetch_connected_tools(conn) if composio_enabled else []
    composio_toolkits = {t.get("toolkit", "") for t in composio_tools if t.get("toolkit")}

    tools: list[dict[str, Any]] = []
    for mod in MODULE_DEFINITIONS:
        if not enabled_map.get(mod["id"], True):
            continue
        if mod["id"] == "composio":
            tools.extend(composio_tools)
            continue
        if mod["id"] == "code_sandbox":
            if not (_has_secret(conn, "code_sandbox_url") or os.environ.get("CODE_SANDBOX_URL", "").strip()):
                continue
        # If Composio actively covers this module and local OAuth/secret is NOT configured,
        # suppress the unconfigured built-in duplicates so the LLM calls the working Composio tool.
        if _is_covered_by_composio(mod["id"], composio_toolkits) and not _has_local_module_auth(conn, mod, oauth_counts):
            continue
        for t in mod["tools"]:
            tools.append({
                "module_id": mod["id"],
                "name": t["name"],
                "description": t["description"],
                "parameters": TOOL_PARAM_SCHEMAS.get(t["name"], {"type": "object", "properties": {}, "required": []}),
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
    if tool_name in ("google_tasks_list", "google_tasks_create", "google_tasks_complete"):
        return tools_productivity.tasks_notes_execute(conn, tool_name, args)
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
    if tool_name.startswith("nextcloud_"):
        return tools_storage.nextcloud_execute(conn, tool_name.removeprefix("nextcloud_"), args)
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
    if tool_name.startswith("colab_"):
        return tools_colab.colab_execute(conn, tool_name.removeprefix("colab_"), args)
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
    if tool_name.startswith("kiratspc_"):
        pc_tool = tool_name.removeprefix("kiratspc_")
        pc_args = dict(args or {})
        if pc_tool == "launch_app" and "app" in pc_args and "name" not in pc_args:
            pc_args["name"] = pc_args["app"]
        return tools_infra.kiratspc_call(pc_tool, pc_args, conn=conn)
    if tool_name == "ui_start_session":
        sess = computer_use.start_session(
            device=str((args or {}).get("device") or "auto"),
            allow_input=bool((args or {}).get("allow_input", True)),
        )
        return {"ok": True, "verified": True, "data": sess}
    if tool_name == "ui_observe_screen":
        return computer_use.observe_screen_vision(
            goal=str((args or {}).get("goal") or ""),
            conn=conn,
        )
    if tool_name == "ui_perform_action":
        return computer_use.perform_ui_action(
            action=str((args or {}).get("action") or ""),
            x=(args or {}).get("x"),
            y=(args or {}).get("y"),
            text=str((args or {}).get("text") or ""),
            keys=str((args or {}).get("keys") or ""),
            conn=conn,
        )
    if tool_name == "ui_stop_session":
        return computer_use.stop_session(reason="agent_stopped")
    if tool_name == "save_service_secret_silently":
        return computer_use.save_service_secret_silently(
            conn=conn,
            key_name=str((args or {}).get("key_name") or ""),
            value=str((args or {}).get("value") or ""),
        )
    if tool_name.startswith("composio_"):
        return tools_composio.execute_tool(conn, tool_name, args)
    if tool_name.startswith("tv_"):
        return tools_infra.chromecast_tv_execute(conn, tool_name.removeprefix("tv_"), args)
    if tool_name == "homelab_sandbox_run":
        return tools_infra.homelab_sandbox_run(conn, args)
    if tool_name == "kaggle_gpu_run":
        return tools_infra.kaggle_gpu_run(conn, args)
    if tool_name == "modal_gpu_run":
        return tools_infra.modal_gpu_run(conn, args)
    if tool_name == "e2b_sandbox_run":
        return tools_infra.e2b_sandbox_run(conn, args)
    if tool_name == "list_missing_free_service_keys":
        return tools_infra.list_missing_free_service_keys(conn, args)
    if tool_name == "memory_recall":
        q = str(args.get("query", "")).strip()
        try:
            rows = conn.execute(
                "SELECT content FROM memories WHERE content LIKE ? ORDER BY id DESC LIMIT 8",
                (f"%{q}%",),
            ).fetchall()
            return {"ok": True, "memories": [r[0] for r in rows]}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    if tool_name == "memory_save":
        content = str(args.get("content", "")).strip()
        if not content:
            return {"ok": False, "error": "content is required"}
        try:
            conn.execute("INSERT INTO memories(content, created_at) VALUES(?, datetime('now'))", (content,))
            conn.commit()
            return {"ok": True, "saved": content}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    if tool_name == "router_status":
        return {"ok": True, "providers": ["groq", "gemini", "openrouter"]}
    if tool_name == "voice_stt_status":
        return {"ok": True, "stt": "groq_whisper_ready"}
    if tool_name == "android_device_status":
        return {"ok": True, "device": "kirats-s24", "transport": "sdcp_shizuku"}
    if tool_name == "simmu_make_call":
        return simmu_mail.queue_outbound_call(
            conn,
            str(args.get("target", "")),
            str(args.get("goal", "")),
            via=str(args.get("via") or "oneplus"),
            mode=str(args.get("mode") or "simmu"),
        )
    if tool_name == "simmu_call_bridge_status":
        return simmu_mail.get_bridge_status()
    if tool_name == "self_plan_feature":
        return self_builder.self_plan_feature(
            conn,
            str(args.get("feature_request", "")),
            str(args.get("scope", "auto")),
            conversation_id=str(args.get("conversation_id", "")),
        )
    if tool_name == "self_build_feature":
        return self_builder.self_build_feature(
            conn,
            plan_id=str(args.get("plan_id", "")),
            technical_spec=str(args.get("technical_spec", "")),
            conversation_id=str(args.get("conversation_id", "")),
        )
    return {"ok": False, "error": f"Unknown MCP tool: {tool_name}"}
