#!/usr/bin/env python3
"""Category 4: Data, Utilities & Local Context MCP Tools for SIMMU.

Modules:
- weather (Open-Meteo API — zero API key)
- maps_geo (OpenStreetMap Nominatim + Haversine distance)
- finance_crypto (Alpha Vantage free tier + CoinGecko free API)
- time_scheduling (WorldTimeAPI + local timezone/shift-hours math)
- voice_stt (Groq Whisper + local Whisper fallback)
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REGISTERED_HOMELAB_SERVICES: list[dict[str, Any]] = [
    {
        "name": "SIMMU API",
        "type": "http",
        "url": "http://127.0.0.1:8088/health",
        "interval": 60,
        "maxretries": 3,
    },
    {
        "name": "Homepage Dashboard",
        "type": "http",
        "url": "http://127.0.0.1:3000",
        "interval": 60,
        "maxretries": 3,
    },
    {
        "name": "Plex Media Server (Direct LAN)",
        "type": "port",
        "hostname": "127.0.0.1",
        "port": 32400,
        "interval": 60,
        "maxretries": 3,
    },
    {
        "name": "Immich Photo Server",
        "type": "http",
        "url": "http://127.0.0.1:2283/api/server/ping",
        "interval": 60,
        "maxretries": 3,
    },
    {
        "name": "Uptime Kuma",
        "type": "http",
        "url": "http://127.0.0.1:3001",
        "interval": 60,
        "maxretries": 3,
    },
    {
        "name": "AdGuard Home",
        "type": "http",
        "url": "http://127.0.0.1:8080",
        "interval": 60,
        "maxretries": 3,
    },
]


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
        return os.environ.get(env_var, "").strip()
    return ""


def _http_json(url: str, *, headers: dict[str, str] | None = None, timeout: int = 10) -> dict[str, Any]:
    hdrs = {"Accept": "application/json", "User-Agent": "SIMMU-MCP/1.3 (https://apps.kirxt.xyz)"}
    if headers:
        hdrs.update(headers)
    req = Request(url, headers=hdrs)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return {"ok": True, "status": resp.status, "data": json.loads(raw) if raw.strip() else {}}
    except HTTPError as exc:
        return {"ok": False, "status": exc.code, "error": str(exc)}
    except URLError as exc:
        return {"ok": False, "status": 0, "error": str(exc.reason)}
    except Exception as exc:
        return {"ok": False, "status": 0, "error": str(exc)}


# ---------------------------------------------------------------------------
# 1. Weather (Open-Meteo — zero API key)
# ---------------------------------------------------------------------------
def weather_execute(lat: float = 43.6532, lon: float = -79.3832, days: int = 3) -> dict[str, Any]:
    params = urlencode({
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "forecast_days": max(1, min(int(days), 7)),
        "timezone": "auto",
    })
    return _http_json(f"https://api.open-meteo.com/v1/forecast?{params}")


# ---------------------------------------------------------------------------
# 2. Maps / Geolocation (Nominatim + Haversine)
# ---------------------------------------------------------------------------
def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return round(2 * r * math.asin(math.sqrt(a)), 3)


def maps_geo_execute(action: str, args: dict[str, Any]) -> dict[str, Any]:
    if action == "geocode":
        params = urlencode({"q": args.get("query", ""), "format": "json", "limit": 5})
        return _http_json(f"https://nominatim.openstreetmap.org/search?{params}")
    if action == "reverse":
        params = urlencode({"lat": args.get("lat", 0), "lon": args.get("lon", 0), "format": "json"})
        return _http_json(f"https://nominatim.openstreetmap.org/reverse?{params}")
    if action == "distance":
        km = haversine_km(
            float(args["lat1"]), float(args["lon1"]),
            float(args["lat2"]), float(args["lon2"]),
        )
        return {"ok": True, "distance_km": km, "distance_miles": round(km * 0.621371, 3)}
    return {"ok": False, "error": f"Unsupported maps_geo action: {action}"}


# ---------------------------------------------------------------------------
# 3. Finance / Crypto (Alpha Vantage + CoinGecko)
# ---------------------------------------------------------------------------
def finance_crypto_execute(conn: sqlite3.Connection, action: str, args: dict[str, Any]) -> dict[str, Any]:
    if action == "crypto_price":
        coin = str(args.get("coin", "bitcoin")).lower().strip()
        vs = str(args.get("vs_currency", "usd")).lower().strip()
        params = urlencode({"ids": coin, "vs_currencies": vs, "include_24hr_change": "true"})
        return _http_json(f"https://api.coingecko.com/api/v3/simple/price?{params}")
    if action == "stock_quote":
        key = _get_secret(conn, "alpha_vantage_api_key", "ALPHA_VANTAGE_API_KEY")
        if not key:
            return {"ok": False, "error": "Alpha Vantage API key not configured."}
        symbol = str(args.get("symbol", "AAPL")).upper().strip()
        params = urlencode({"function": "GLOBAL_QUOTE", "symbol": symbol, "apikey": key})
        return _http_json(f"https://www.alphavantage.co/query?{params}")
    return {"ok": False, "error": f"Unsupported finance_crypto action: {action}"}


# ---------------------------------------------------------------------------
# 4. Time & Scheduling (WorldTimeAPI + local shift-hours math)
# ---------------------------------------------------------------------------
def time_scheduling_execute(action: str, args: dict[str, Any]) -> dict[str, Any]:
    if action == "world_time":
        tz = str(args.get("timezone", "America/Toronto")).strip()
        res = _http_json(f"https://worldtimeapi.org/api/timezone/{tz}", timeout=6)
        if res.get("ok"):
            return res
        return {"ok": True, "fallback": True, "utc_now": datetime.now(timezone.utc).isoformat(), "requested_tz": tz}
    if action == "shift_hours":
        start_h = float(args.get("start_hour", 9.0))
        end_h = float(args.get("end_hour", 17.0))
        break_min = float(args.get("break_minutes", 30.0))
        duration = (end_h - start_h) % 24.0
        net_hours = round(max(0.0, duration - break_min / 60.0), 2)
        return {"ok": True, "gross_hours": round(duration, 2), "net_hours": net_hours, "break_minutes": break_min}
    return {"ok": False, "error": f"Unsupported time_scheduling action: {action}"}


# ---------------------------------------------------------------------------
# 5. Uptime Kuma Programmatic Monitor Provisioning (HTTP & TCP)
# ---------------------------------------------------------------------------
def build_uptime_kuma_monitor_payload(service: dict[str, Any]) -> dict[str, Any]:
    """Build a normalized Uptime Kuma HTTP or TCP ('port') monitor payload."""
    name = str(service.get("name", "")).strip()
    if not name:
        raise ValueError("Monitor service 'name' is required.")
    monitor_type = str(service.get("type", "http")).strip().lower()
    if monitor_type in ("tcp", "port"):
        hostname = str(service.get("hostname", "")).strip()
        port = int(service.get("port", 0))
        if not hostname or port <= 0 or port > 65535:
            raise ValueError(f"TCP monitor '{name}' requires valid hostname and port (1-65535).")
        return {
            "type": "port",
            "name": name,
            "hostname": hostname,
            "port": port,
            "interval": int(service.get("interval", 60)),
            "retryInterval": int(service.get("retry_interval", 60)),
            "maxretries": int(service.get("maxretries", 3)),
            "active": bool(service.get("active", True)),
        }
    if monitor_type == "http":
        url = str(service.get("url", "")).strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"HTTP monitor '{name}' requires a valid http(s) URL.")
        return {
            "type": "http",
            "name": name,
            "url": url,
            "method": str(service.get("method", "GET")).upper(),
            "interval": int(service.get("interval", 60)),
            "retryInterval": int(service.get("retry_interval", 60)),
            "maxretries": int(service.get("maxretries", 3)),
            "accepted_statuscodes": list(service.get("accepted_statuscodes", ["200-299"])),
            "active": bool(service.get("active", True)),
        }
    raise ValueError(f"Unsupported Uptime Kuma monitor type: {monitor_type}")


def _http_post_json(
    url: str,
    payload: dict[str, Any],
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 10,
) -> dict[str, Any]:
    hdrs = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "SIMMU-MCP/1.4",
    }
    if headers:
        hdrs.update(headers)
    data = json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, method="POST", headers=hdrs)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return {"ok": 200 <= resp.status < 300, "status": resp.status, "data": json.loads(raw) if raw.strip() else {}}
    except HTTPError as exc:
        return {"ok": False, "status": exc.code, "error": str(exc)}
    except URLError as exc:
        return {"ok": False, "status": 0, "error": str(exc.reason)}
    except Exception as exc:
        return {"ok": False, "status": 0, "error": str(exc)}


def provision_uptime_kuma_monitors(
    conn: sqlite3.Connection | None = None,
    *,
    services: list[dict[str, Any]] | None = None,
    base_url: str = "",
    api_key: str = "",
    dry_run: bool = False,
    http_post: Callable[[str, dict[str, Any], dict[str, str]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Programmatically provision Uptime Kuma HTTP/TCP monitors for registered homelab services."""
    resolved_url = (
        base_url
        or _get_secret(conn, "uptime_kuma_url", "UPTIME_KUMA_URL")
        or "http://127.0.0.1:3001"
    ).rstrip("/")
    resolved_key = api_key or _get_secret(conn, "uptime_kuma_api_key", "UPTIME_KUMA_API_KEY")
    target_services = list(services) if services is not None else list(REGISTERED_HOMELAB_SERVICES)

    headers: dict[str, str] = {}
    if resolved_key:
        headers["Authorization"] = f"Bearer {resolved_key}"

    endpoint = f"{resolved_url}/api/monitors"
    provisioned: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []

    for svc in target_services:
        try:
            payload = build_uptime_kuma_monitor_payload(svc)
        except ValueError as exc:
            failed.append({"service": svc.get("name", "unknown"), "error": str(exc)})
            continue

        if dry_run:
            provisioned.append({"name": payload["name"], "type": payload["type"], "payload": payload, "dry_run": True})
            continue

        if http_post is not None:
            res = http_post(endpoint, payload, headers)
        else:
            res = _http_post_json(endpoint, payload, headers=headers)

        if res.get("ok"):
            provisioned.append({"name": payload["name"], "type": payload["type"], "response": res})
        else:
            failed.append({"name": payload["name"], "type": payload["type"], "error": res.get("error", "API error")})

    return {
        "ok": len(failed) == 0,
        "endpoint": endpoint,
        "dry_run": dry_run,
        "provisioned_count": len(provisioned),
        "failed_count": len(failed),
        "provisioned": provisioned,
        "failed": failed,
    }


def uptime_kuma_execute(conn: sqlite3.Connection | None, action: str, args: dict[str, Any]) -> dict[str, Any]:
    if action == "list_registered_services":
        return {"ok": True, "services": list(REGISTERED_HOMELAB_SERVICES)}
    if action == "provision_monitors":
        return provision_uptime_kuma_monitors(
            conn=conn,
            services=args.get("services"),
            base_url=str(args.get("base_url", "")),
            api_key=str(args.get("api_key", "")),
            dry_run=bool(args.get("dry_run", False)),
        )
    return {"ok": False, "error": f"Unsupported uptime_kuma action: {action}"}
