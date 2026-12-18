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
from datetime import datetime, timedelta, timezone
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
