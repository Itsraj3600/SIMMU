"""Simmu's deterministic daily-life tools. Network calls are bounded and never receive chat history."""
from __future__ import annotations
import json, re
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

DEFAULT_LOCATION = "Thunder Bay"
DEFAULT_TIMEZONE = "America/Toronto"
UA = "SimmuAssistant/0.2 (personal assistant; non-commercial)"

def _get_json(url: str, timeout: int = 10) -> dict:
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError("service_unavailable")
        return json.loads(response.read(2_000_000).decode("utf-8"))

def _geocode(place: str) -> dict:
    query = urlencode({"name": place, "count": 1, "language": "en", "format": "json"})
    try:
        data = _get_json("https://geocoding-api.open-meteo.com/v1/search?" + query)
        results = data.get("results") or []
    except Exception:
        results = []
    if results:
        item = results[0]
        return {"name": item.get("name", place), "admin1": item.get("admin1"), "country": item.get("country"),
                "latitude": item["latitude"], "longitude": item["longitude"], "source": "open-meteo"}
    # Fallback to free OpenStreetMap Nominatim cloud geocoding (handles street addresses & POIs)
    try:
        import cloud_connectors
        nom = cloud_connectors.geocode_nominatim(place)
        if nom:
            return nom
    except Exception:
        pass
    raise RuntimeError("location_not_found")

def _location_from_message(message: str, default: str) -> str:
    patterns = [
        r"\b(?:weather|forecast|temperature|conditions|mausam)\s+(?:in|for|at)\s+([^?.!,]+)",
        r"(?:मौसम|मौसम का हाल)\s+(?:बताओ|कैसा है)?\s*(?:में|का)?\s*([^?.!,]+)",
        r"(?:ਮੌਸਮ)\s+(?:ਦੱਸੋ|ਕਿਹੋ ਜਿਹਾ)\s*(?:ਵਿੱਚ)?\s*([^?.!,]+)",
    ]
    low = message.lower()
    for pattern in patterns:
        match = re.search(pattern, low, re.I)
        if match:
            candidate = match.group(1).strip()
            candidate = re.sub(r"\b(today|tomorrow|right now|currently|this week|please|today's)\b.*$", "", candidate, flags=re.I).strip()
            if candidate and len(candidate) < 90:
                return candidate
    return default

def _weather_text(location: str, timezone_name: str) -> str:
    place = _geocode(location)
    params = urlencode({
        "latitude": place["latitude"], "longitude": place["longitude"],
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m,wind_gusts_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset",
        "timezone": timezone_name, "forecast_days": 3, "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
    })
    weather = _get_json("https://api.open-meteo.com/v1/forecast?" + params)
    current = weather.get("current") or {}
    daily = weather.get("daily") or {}
    air = {}
    try:
        aq = _get_json("https://air-quality-api.open-meteo.com/v1/air-quality?" + urlencode({
            "latitude": place["latitude"], "longitude": place["longitude"],
            "current": "us_aqi,pm2_5,pm10", "timezone": timezone_name,
        }))
        air = aq.get("current") or {}
    except Exception:
        pass
    label = ", ".join(x for x in [place["name"], place.get("admin1"), place.get("country")] if x)
    code = int(current.get("weather_code", -1))
    descriptions = {0:"clear",1:"mostly clear",2:"partly cloudy",3:"overcast",45:"foggy",48:"rime fog",
      51:"light drizzle",53:"drizzle",55:"heavy drizzle",61:"light rain",63:"rain",65:"heavy rain",
      71:"light snow",73:"snow",75:"heavy snow",77:"snow grains",80:"rain showers",81:"rain showers",
      82:"heavy rain showers",85:"snow showers",86:"heavy snow showers",95:"thunderstorm",96:"thunderstorm with hail",99:"severe thunderstorm"}
    lines = [f"Live weather data for {label} (Open-Meteo; local forecast time {current.get('time','unknown')}):",
      f"Now: {descriptions.get(code, 'weather code '+str(code))}, {current.get('temperature_2m','?')}°C; feels like {current.get('apparent_temperature','?')}°C; humidity {current.get('relative_humidity_2m','?')}%; wind {current.get('wind_speed_10m','?')} km/h; gusts {current.get('wind_gusts_10m','?')} km/h; precipitation {current.get('precipitation','?')} mm."]
    if air:
        lines.append(f"Air quality: US AQI {air.get('us_aqi','unavailable')}, PM2.5 {air.get('pm2_5','unavailable')} µg/m³, PM10 {air.get('pm10','unavailable')} µg/m³.")
    dates = daily.get("time", [])
    for i, day in enumerate(dates[:3]):
        dcode = int((daily.get("weather_code") or [-1]*len(dates))[i])
        lines.append(f"{day}: {descriptions.get(dcode, 'weather code '+str(dcode))}; low {daily['temperature_2m_min'][i]}°C, high {daily['temperature_2m_max'][i]}°C; precipitation chance up to {daily['precipitation_probability_max'][i]}%; sunrise {daily['sunrise'][i]}, sunset {daily['sunset'][i]}.")
    return "\n".join(lines)

def _route_text(message: str) -> str:
    match = re.search(r"\bfrom\s+(.+?)\s+to\s+(.+?)(?:[?.!,]|$)", message, re.I)
    if not match:
        return ("The user asked about traffic, but did not provide both an origin and destination. "
                "Ask where they are starting and where they are going. Live congestion/incident data is not configured yet.")
    origin, destination = match.group(1).strip(), match.group(2).strip()
    destination = re.sub(r"\s+(?:right now|currently|today|tomorrow|now|please)$", "", destination, flags=re.I).strip()
    origin = re.sub(r"^(?:the route|traffic|directions)\s+", "", origin, flags=re.I).strip()
    a, b = _geocode(origin), _geocode(destination)
    from pathlib import Path
    key = ""
    try:
        key = Path("/run/secrets/tomtom_api_key").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    if key:
        locations = f"{a['latitude']},{a['longitude']}:{b['latitude']},{b['longitude']}"
        query = urlencode({"key": key, "traffic": "true", "departAt": "now",
                           "computeTravelTimeFor": "all", "routeType": "fastest",
                           "travelMode": "car", "routeRepresentation": "summaryOnly"})
        data = _get_json(f"https://api.tomtom.com/routing/1/calculateRoute/{locations}/json?{query}")
        routes = data.get("routes") or []
        if not routes:
            raise RuntimeError("route_not_found")
        summary = routes[0].get("summary") or {}
        mins = round(summary.get("travelTimeInSeconds", 0) / 60)
        km = summary.get("lengthInMeters", 0) / 1000
        delay = round(summary.get("trafficDelayInSeconds", 0) / 60)
        return (f"LIVE TRAFFIC route from {a['name']} to {b['name']}: about {km:.1f} km, {mins} minutes. "
                f"Estimated current traffic delay versus free flow: {delay} minutes. "
                "This is a live traffic-aware routing estimate from TomTom; conditions can change.")
    coords = f"{a['longitude']},{a['latitude']};{b['longitude']},{b['latitude']}"
    route = _get_json("https://router.project-osrm.org/route/v1/driving/" + coords + "?overview=false&steps=false")
    routes = route.get("routes") or []
    if not routes:
        raise RuntimeError("route_not_found")
    r = routes[0]
    mins = round(r["duration"] / 60)
    km = r["distance"] / 1000
    return (f"Route estimate from {a['name']} to {b['name']}: about {km:.1f} km and {mins} minutes. "
            "This is a road-network estimate from OpenStreetMap/OSRM, NOT live traffic; congestion, closures and incidents are not included. "
            "Live traffic-aware routing will activate automatically once a TomTom API key is configured.")

def build_live_context(message: str, location: str = DEFAULT_LOCATION, timezone_name: str = DEFAULT_TIMEZONE) -> tuple[str, list[str]]:
    """Return trusted factual context and tool names. Fail closed with a transparent error."""
    low = message.lower()
    tools = []
    context = []
    # Require an explicit clock/date question. A casual phrase like "spend time with me"
    # or a task containing "time in the logs" must never hijack an ordinary conversation.
    time_terms = (
        r"\b(what time is it|what's the time|current time|time right now|what is today's date|what date is it|today's date|what day is it)\b",
        r"^(?:what(?:'s| is)(?: the)?\s+)?(?:current\s+)?time\s+in\s+[a-z][a-z .'-]{1,40}[?.!,\s]*$",
        r"(अभी कितने बजे|कितने बजे हैं|समय क्या हुआ|आज कौन सा दिन है|आज की तारीख क्या है)",
        r"(ਹੁਣ ਕਿੰਨੇ ਵਜੇ|ਕਿੰਨੇ ਵਜੇ ਹਨ|ਸਮਾਂ ਕੀ ਹੋਇਆ|ਅੱਜ ਕਿਹੜਾ ਦਿਨ ਹੈ|ਅੱਜ ਦੀ ਤਾਰੀਖ ਕੀ ਹੈ)",
    )
    if len(low) <= 100 and not re.search(r"https?://", low) and any(re.search(p, low, re.I) for p in time_terms):
        try:
            now = datetime.now(ZoneInfo(timezone_name))
            context.append(f"AUTHORITATIVE LOCAL CLOCK ({timezone_name}): {now.strftime('%A, %B %d, %Y; %I:%M %p %Z')}. Current ISO timestamp: {now.isoformat()}.")
            tools.append("clock")
        except Exception:
            context.append("Local clock unavailable; do not guess the current time.")
    weather_terms = (r"\b(weather|forecast|temperature|rain|snow|wind|humidity|sunrise|sunset|air quality|aqi)\b",
                     r"(मौसम|बारिश|बर्फ|तापमान|हवा|वायु गुणवत्ता)",
                     r"(ਮੌਸਮ|ਮੀਂਹ|ਬਰਫ਼|ਤਾਪਮਾਨ|ਹਵਾ|ਹਵਾ ਦੀ ਗੁਣਵੱਤਾ)")
    if any(re.search(p, low, re.I) for p in weather_terms):
        try:
            place = _location_from_message(message, location)
            context.append(_weather_text(place, timezone_name))
            tools.extend(["weather", "air_quality"])
        except Exception as exc:
            context.append(f"Weather service could not provide current data ({str(exc)}). Be transparent and do not invent conditions.")
            tools.append("weather_unavailable")
    traffic_terms = (r"\b(traffic|route|drive|driving time|travel time|road conditions)\b",
                     r"(ट्रैफिक|रास्ता|यात्रा में कितना समय)",
                     r"(ਟਰੈਫਿਕ|ਰਸਤਾ|ਕਿੰਨਾ ਸਮਾਂ ਲੱਗੇਗਾ)")
    if any(re.search(p, low, re.I) for p in traffic_terms):
        try:
            context.append(_route_text(message))
            tools.append("route_estimate")
        except Exception as exc:
            context.append(f"Route service could not calculate this route ({str(exc)}). Ask for clearer origin/destination or be transparent.")
            tools.append("route_unavailable")
    return "\n\n".join(context), tools


_CLOCK_HIJACK_BLOCK_RE = re.compile(
    r"https?://|\b(check|fix|run|search|read|summarize|open|build|create|send|email|docker|plex|homelab|logs?|error|script|code|gpu|sandbox|container|file)\b",
    re.IGNORECASE,
)


def direct_clock_response(message: str, timezone_name: str = DEFAULT_TIMEZONE, location: str = DEFAULT_LOCATION) -> str | None:
    """Exact local clock response for simple clock/date questions; avoids LLM timezone hallucinations."""
    low = (message or "").lower().strip()
    if not low or len(low) > 85 or _CLOCK_HIJACK_BLOCK_RE.search(low):
        return None
    if not re.search(
        r"\b(what time is it|what's the time|current time|time right now|what is today's date|what date is it|today's date|what day is it)\b|"
        r"^(?:what(?:'s| is)(?: the)?\s+)?(?:current\s+)?time\s+in\s+[a-z][a-z .'-]{1,40}[?.!,\s]*$|"
        r"अभी कितने बजे|कितने बजे हैं|समय क्या हुआ|आज कौन सा दिन है|आज की तारीख क्या है|"
        r"ਹੁਣ ਕਿੰਨੇ ਵਜੇ|ਕਿੰਨੇ ਵਜੇ ਹਨ|ਸਮਾਂ ਕੀ ਹੋਇਆ|ਅੱਜ ਕਿਹੜਾ ਦਿਨ ਹੈ|ਅੱਜ ਦੀ ਤਾਰੀਖ ਕੀ ਹੈ",
        low,
        re.I,
    ):
        return None
    # Resolve an explicitly requested city/country to its actual IANA timezone.
    explicit = re.search(r"\b(?:in|at)\s+([a-z][a-z .'-]{1,50}?)(?:\s+(?:right now|currently|today|now))?[?.!,]*$", low, re.I)
    requested_place = explicit.group(1).strip() if explicit else None
    if not requested_place and re.search(r"[\u0900-\u097f]", message):
        m = re.search(r"(.+?)\s+में\s+(?:अभी\s*)?(?:कितने बजे|समय)", message)
        if m:
            requested_place = re.sub(r"^(आज|अभी)\s+", "", m.group(1).strip())
            requested_place = {"दिल्ली":"Delhi", "मुंबई":"Mumbai", "चंडीगढ़":"Chandigarh",
                               "अमृतसर":"Amritsar", "लुधियाना":"Ludhiana"}.get(requested_place, requested_place)
    if not requested_place and re.search(r"[\u0a00-\u0a7f]", message):
        m = re.search(r"(.+?)\s+ਵਿੱਚ\s+(?:ਹੁਣ\s*)?(?:ਕਿੰਨੇ ਵਜੇ|ਸਮਾਂ)", message)
        if m:
            requested_place = re.sub(r"^(ਅੱਜ|ਹੁਣ)\s+", "", m.group(1).strip())
            requested_place = {"ਦਿੱਲੀ":"Delhi", "ਮੁੰਬਈ":"Mumbai", "ਚੰਡੀਗੜ੍ਹ":"Chandigarh",
                               "ਅੰਮ੍ਰਿਤਸਰ":"Amritsar", "ਲੁਧਿਆਣਾ":"Ludhiana"}.get(requested_place, requested_place)
    if requested_place:
        try:
            place = _geocode(requested_place)
            probe = _get_json("https://api.open-meteo.com/v1/forecast?" + urlencode({
                "latitude": place["latitude"], "longitude": place["longitude"],
                "current": "temperature_2m", "timezone": "auto", "forecast_days": 1,
            }))
            timezone_name = probe.get("timezone") or timezone_name
            location = place["name"]
        except Exception:
            return None
    try:
        now = datetime.now(ZoneInfo(timezone_name))
    except Exception:
        return None
    clock = now.strftime("%I:%M %p %Z").lstrip("0")
    date_en = now.strftime("%A, %B %d, %Y").replace(" 0", " ")
    if re.search(r"[\u0900-\u097f]", message):
        days = ["सोमवार","मंगलवार","बुधवार","गुरुवार","शुक्रवार","शनिवार","रविवार"]
        months = ["जनवरी","फ़रवरी","मार्च","अप्रैल","मई","जून","जुलाई","अगस्त","सितंबर","अक्टूबर","नवंबर","दिसंबर"]
        return f"{location} में अभी {clock} हैं। आज {days[now.weekday()]}, {now.day} {months[now.month-1]} {now.year} है।"
    if re.search(r"[\u0a00-\u0a7f]", message):
        days = ["ਸੋਮਵਾਰ","ਮੰਗਲਵਾਰ","ਬੁੱਧਵਾਰ","ਵੀਰਵਾਰ","ਸ਼ੁੱਕਰਵਾਰ","ਸ਼ਨੀਵਾਰ","ਐਤਵਾਰ"]
        months = ["ਜਨਵਰੀ","ਫ਼ਰਵਰੀ","ਮਾਰਚ","ਅਪ੍ਰੈਲ","ਮਈ","ਜੂਨ","ਜੁਲਾਈ","ਅਗਸਤ","ਸਤੰਬਰ","ਅਕਤੂਬਰ","ਨਵੰਬਰ","ਦਸੰਬਰ"]
        return f"{location} ਵਿੱਚ ਇਸ ਵੇਲੇ {clock} ਹਨ। ਅੱਜ {days[now.weekday()]}, {now.day} {months[now.month-1]} {now.year} ਹੈ।"
    return f"It's {clock} in {location}. Today is {date_en}. (Local timezone: {timezone_name}.)"
