#!/usr/bin/env python3
"""Technical & Defensive OSINT Tools for Simmu.

Includes:
- Phone number parsing/validation/carrier/region via `phonenumbers` (+ optional NumVerify API)
- DNS & email-auth (A, AAAA, MX, TXT, NS, SOA, CNAME, SPF, DMARC) via `dnspython`
- Certificate Transparency passive subdomain lookup via `crt.sh`
- IP / ASN / Prefix / RDAP attribution via public RDAP & BGPView APIs
- Wayback Machine historic snapshot lookup via archive.org CDX API
- File / image EXIF metadata extraction via `exiftool`
"""
from __future__ import annotations

import base64
import ipaddress
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

try:
    import phonenumbers
    from phonenumbers import carrier as pn_carrier
    from phonenumbers import geocoder as pn_geocoder
    from phonenumbers import timezone as pn_timezone
except Exception:
    phonenumbers = None  # type: ignore
    pn_carrier = None  # type: ignore
    pn_geocoder = None  # type: ignore
    pn_timezone = None  # type: ignore

try:
    import dns.resolver  # type: ignore
except Exception:
    dns = None  # type: ignore

USER_AGENT = "Simmu-Personal-AI/1.0"
NUMVERIFY_URL = "http://apilayer.net/api/validate"

# Regexes for natural-language OSINT intent routing in /v1/chat
OSINT_TRIGGER_RE = re.compile(
    r"\b("
    r"osint|recon|lookup|look\s+up|check\s+(?:this\s+)?(?:number|phone|domain|ip|dns|cert|certs|wayback)|"
    r"carrier|voip|numverify|dns\s+records?|mx\s+records?|dmarc|spf|crt\.?sh|subdomains?|"
    r"whois|rdap|asn|bgp|ip\s+(?:info|lookup|attribution)|wayback|archive\.org|exif"
    r")\b",
    re.IGNORECASE,
)

PHONE_RE = re.compile(
    r"(?:(?:\+|00)\d{1,3}[\s.\-]?)?(?:\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4})"
)
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
DOMAIN_RE = re.compile(
    r"\b(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+(?:com|net|org|ca|io|dev|app|co|gov|edu|info|biz|me|xyz|ai|uk|de|fr|au|in|gg|tv|sh)\b",
    re.IGNORECASE,
)

PHONE_TYPE_NAMES = {
    0: "FIXED_LINE",
    1: "MOBILE",
    2: "FIXED_LINE_OR_MOBILE",
    3: "TOLL_FREE",
    4: "PREMIUM_RATE",
    5: "SHARED_COST",
    6: "VOIP",
    7: "PERSONAL_NUMBER",
    8: "PAGER",
    9: "UAN",
    10: "VOICEMAIL",
    99: "UNKNOWN",
}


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


def get_numverify_key(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT secret_value FROM simmu_integrations WHERE key_name = 'numverify_api_key'"
    ).fetchone()
    return (row[0] or "").strip() if row else ""


def is_numverify_configured(conn: sqlite3.Connection) -> bool:
    return bool(get_numverify_key(conn))


def save_numverify_key(conn: sqlite3.Connection, api_key: str) -> dict[str, Any]:
    cleaned = (api_key or "").strip()
    if len(cleaned) < 12:
        raise ValueError("Please enter a valid NumVerify API key.")
    conn.execute(
        """
        INSERT INTO simmu_integrations (key_name, secret_value, updated_at)
        VALUES ('numverify_api_key', ?, ?)
        ON CONFLICT(key_name) DO UPDATE SET secret_value = excluded.secret_value, updated_at = excluded.updated_at
        """,
        (cleaned, time.time()),
    )
    conn.commit()
    return {"configured": True}


def get_status(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    return {
        "phonenumbers": phonenumbers is not None,
        "numverify_configured": is_numverify_configured(conn) if conn is not None else False,
        "dnspython": dns is not None,
        "crtsh": True,
        "ip_rdap": True,
        "wayback_cdx": True,
        "exiftool": shutil.which("exiftool") is not None,
    }


def _http_get_json(url: str, timeout: int = 12) -> Any:
    req = Request(
        url,
        method="GET",
        headers={
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def lookup_phone(
    number_str: str,
    default_region: str = "CA",
    numverify_key: str = "",
) -> dict[str, Any]:
    cleaned = (number_str or "").strip()
    if not cleaned:
        return {"ok": False, "error": "Empty phone number."}
    if phonenumbers is None:
        return {"ok": False, "error": "phonenumbers library is not installed."}

    try:
        parsed = phonenumbers.parse(cleaned, default_region)
    except Exception as exc:
        return {"ok": False, "input": cleaned, "error": f"Parse failed: {exc}"}

    is_possible = phonenumbers.is_possible_number(parsed)
    is_valid = phonenumbers.is_valid_number(parsed)
    num_type_code = int(phonenumbers.number_type(parsed))
    region_code = phonenumbers.region_code_for_number(parsed) or ""
    e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    intl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    natl = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.NATIONAL)

    carrier_name = ""
    location_desc = ""
    timezones: list[str] = []
    try:
        carrier_name = pn_carrier.name_for_number(parsed, "en") or ""
    except Exception:
        pass
    try:
        location_desc = pn_geocoder.description_for_number(parsed, "en") or ""
    except Exception:
        pass
    try:
        timezones = list(pn_timezone.time_zones_for_number(parsed) or [])
    except Exception:
        pass

    result: dict[str, Any] = {
        "ok": True,
        "input": cleaned,
        "e164": e164,
        "international": intl,
        "national": natl,
        "country_code": parsed.country_code,
        "region_code": region_code,
        "possible": is_possible,
        "valid": is_valid,
        "number_type": PHONE_TYPE_NAMES.get(num_type_code, "UNKNOWN"),
        "location": location_desc,
        "carrier": carrier_name,
        "timezones": timezones,
    }

    if numverify_key:
        try:
            nv_params = urlencode({"access_key": numverify_key, "number": e164.lstrip("+")})
            nv_data = _http_get_json(f"{NUMVERIFY_URL}?{nv_params}", timeout=10)
            if isinstance(nv_data, dict) and not nv_data.get("error"):
                result["numverify"] = {
                    "valid": nv_data.get("valid"),
                    "country_name": nv_data.get("country_name"),
                    "location": nv_data.get("location"),
                    "carrier": nv_data.get("carrier"),
                    "line_type": nv_data.get("line_type"),
                }
            elif isinstance(nv_data, dict) and nv_data.get("error"):
                result["numverify_error"] = nv_data["error"].get("info") or str(nv_data["error"])
        except Exception as exc:
            result["numverify_error"] = str(exc)

    return result


def lookup_dns(domain: str) -> dict[str, Any]:
    host = (domain or "").strip().lower().rstrip(".")
    host = re.sub(r"^https?://", "", host).split("/")[0].split(":")[0]
    if not host or "." not in host:
        return {"ok": False, "error": "Invalid domain name."}
    if dns is None:
        return {"ok": False, "error": "dnspython library is not installed."}

    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5.0
    resolver.timeout = 3.0

    records: dict[str, list[str]] = {}
    for rtype in ("A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA"):
        try:
            answers = resolver.resolve(host, rtype)
            vals = [str(rdata).strip() for rdata in answers][:15]
            if vals:
                records[rtype] = vals
        except Exception:
            continue

    # Check DMARC TXT record
    dmarc: list[str] = []
    try:
        answers = resolver.resolve(f"_dmarc.{host}", "TXT")
        dmarc = [str(rdata).strip() for rdata in answers][:5]
    except Exception:
        pass

    spf = [t for t in records.get("TXT", []) if "v=spf1" in t.lower()]
    return {
        "ok": True,
        "domain": host,
        "records": records,
        "spf": spf,
        "dmarc": dmarc,
    }


def lookup_crtsh(domain: str, limit: int = 40) -> dict[str, Any]:
    host = (domain or "").strip().lower().rstrip(".")
    host = re.sub(r"^https?://", "", host).split("/")[0].split(":")[0]
    if not host or "." not in host:
        return {"ok": False, "error": "Invalid domain name."}

    url = f"https://crt.sh/?q={quote('%.' + host)}&output=json"
    try:
        data = _http_get_json(url, timeout=15)
    except Exception as exc:
        return {"ok": False, "domain": host, "error": f"crt.sh query failed: {exc}"}

    if not isinstance(data, list):
        return {"ok": True, "domain": host, "subdomains": [], "cert_count": 0}

    names: set[str] = set()
    for row in data:
        if not isinstance(row, dict):
            continue
        nv = str(row.get("name_value") or "")
        for part in nv.splitlines():
            p = part.strip().lower().lstrip("*.")
            if p and p.endswith(host):
                names.add(p)

    sorted_names = sorted(names)[:limit]
    return {
        "ok": True,
        "domain": host,
        "cert_count": len(data),
        "unique_subdomains_total": len(names),
        "subdomains": sorted_names,
    }


def lookup_ip(ip_str: str) -> dict[str, Any]:
    cleaned = (ip_str or "").strip()
    try:
        ip_obj = ipaddress.ip_address(cleaned)
    except ValueError:
        return {"ok": False, "error": f"Invalid IP address: {cleaned}"}

    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_reserved:
        return {
            "ok": True,
            "ip": cleaned,
            "version": ip_obj.version,
            "scope": "private/local",
            "note": "Private, loopback, or reserved IP address — no public ASN/RDAP record.",
        }

    info: dict[str, Any] = {
        "ok": True,
        "ip": cleaned,
        "version": ip_obj.version,
        "scope": "public",
    }

    # Primary: BGPView public API (ASN, prefixes, PTR)
    try:
        bgp = _http_get_json(f"https://api.bgpview.io/ip/{quote(cleaned)}", timeout=10)
        if isinstance(bgp, dict) and bgp.get("status") == "ok" and isinstance(bgp.get("data"), dict):
            d = bgp["data"]
            prefixes = []
            for p in (d.get("prefixes") or [])[:5]:
                asn_obj = p.get("asn") or {}
                prefixes.append({
                    "prefix": p.get("prefix"),
                    "asn": asn_obj.get("asn"),
                    "asn_name": asn_obj.get("name"),
                    "description": asn_obj.get("description") or p.get("description"),
                    "country_code": asn_obj.get("country_code") or p.get("country_code"),
                })
            info["ptr_record"] = d.get("ptr_record")
            info["rir_allocation"] = (d.get("rir_allocation") or {}).get("rir_name")
            info["prefixes"] = prefixes
            return info
    except Exception as exc:
        info["bgpview_note"] = str(exc)

    # Fallback: RDAP via rdap.org
    try:
        rdap = _http_get_json(f"https://rdap.org/ip/{quote(cleaned)}", timeout=10)
        if isinstance(rdap, dict):
            info["rdap_name"] = rdap.get("name")
            info["handle"] = rdap.get("handle")
            info["country"] = rdap.get("country")
            info["start_address"] = rdap.get("startAddress")
            info["end_address"] = rdap.get("endAddress")
            info["type"] = rdap.get("type")
    except Exception as exc:
        info["rdap_error"] = str(exc)

    return info


def lookup_wayback(target_url: str, limit: int = 10) -> dict[str, Any]:
    cleaned = (target_url or "").strip()
    if not cleaned:
        return {"ok": False, "error": "Empty URL or domain."}

    params = urlencode({
        "url": cleaned,
        "output": "json",
        "fl": "timestamp,original,statuscode,mimetype",
        "collapse": "digest",
        "limit": str(max(1, min(limit, 25))),
    })
    url = f"https://web.archive.org/cdx/search/cdx?{params}"
    try:
        data = _http_get_json(url, timeout=12)
    except Exception as exc:
        return {"ok": False, "target": cleaned, "error": f"Wayback CDX failed: {exc}"}

    if not isinstance(data, list) or len(data) <= 1:
        return {"ok": True, "target": cleaned, "snapshots": []}

    header = data[0]
    snapshots = []
    for row in data[1:]:
        if isinstance(row, list) and len(row) >= 4:
            ts, orig, status, mime = row[0], row[1], row[2], row[3]
            snapshots.append({
                "timestamp": ts,
                "original": orig,
                "status": status,
                "mimetype": mime,
                "archive_url": f"https://web.archive.org/web/{ts}/{orig}",
            })
    return {"ok": True, "target": cleaned, "snapshots": snapshots}


def inspect_exif_bytes(file_bytes: bytes, filename: str = "upload.bin") -> dict[str, Any]:
    exiftool_bin = shutil.which("exiftool")
    if not exiftool_bin:
        return {"ok": False, "error": "exiftool is not installed in this container."}
    if not file_bytes:
        return {"ok": False, "error": "Empty file payload."}
    if len(file_bytes) > 10 * 1024 * 1024:
        return {"ok": False, "error": "File exceeds 10 MB limit."}

    safe_ext = re.sub(r"[^a-zA-Z0-9.]", "", os.path.splitext(filename)[1])[:10]
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(prefix="simmu_exif_", suffix=safe_ext, dir="/tmp", delete=False) as tf:
            tf.write(file_bytes)
            tmp_path = tf.name
        proc = subprocess.run(
            [exiftool_bin, "-j", "-n", tmp_path],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or proc.stdout or "exiftool failed").strip()[:300]}
        parsed = json.loads(proc.stdout or "[]")
        meta = parsed[0] if isinstance(parsed, list) and parsed else {}
        # Strip internal temp path fields
        for k in ("SourceFile", "Directory", "FileName"):
            meta.pop(k, None)
        return {"ok": True, "filename": filename, "metadata": meta}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except Exception:
                pass


def inspect_exif_base64(content_b64: str, filename: str = "upload.bin") -> dict[str, Any]:
    try:
        raw = base64.b64decode(content_b64, validate=True)
    except Exception as exc:
        return {"ok": False, "error": f"Invalid base64 payload: {exc}"}
    return inspect_exif_bytes(raw, filename=filename)


def maybe_run_chat_osint(
    message: str,
    numverify_key: str = "",
) -> tuple[list[str], str]:
    """Detect explicit OSINT requests in chat and return (tools_used, formatted_context)."""
    msg = (message or "").strip()
    if not msg or not OSINT_TRIGGER_RE.search(msg):
        return [], ""

    lower = msg.lower()
    tools_used: list[str] = []
    blocks: list[str] = []

    # 1) Phone number lookup
    phones = PHONE_RE.findall(msg)
    if phones:
        for p in phones[:2]:
            res = lookup_phone(p, default_region="CA", numverify_key=numverify_key)
            if res.get("ok"):
                tools_used.append("osint_phone")
                blocks.append(f"PHONE OSINT ({p}):\n{json.dumps(res, indent=2)}")

    # 2) IP / ASN lookup
    ips = IPV4_RE.findall(msg)
    if ips:
        for ip in ips[:2]:
            res = lookup_ip(ip)
            if res.get("ok"):
                tools_used.append("osint_ip")
                blocks.append(f"IP/ASN OSINT ({ip}):\n{json.dumps(res, indent=2)}")

    # 3) Domain DNS / crt.sh / Wayback lookup
    domains = []
    for d in DOMAIN_RE.findall(msg):
        dl = d.lower()
        if dl not in domains and dl not in ("archive.org", "crt.sh"):
            domains.append(dl)

    if domains:
        target_domain = domains[0]
        if any(k in lower for k in ("dns", "mx", "spf", "dmarc", "records", "domain", "osint", "recon", "lookup")):
            res = lookup_dns(target_domain)
            if res.get("ok"):
                tools_used.append("osint_dns")
                blocks.append(f"DNS OSINT ({target_domain}):\n{json.dumps(res, indent=2)}")
        if any(k in lower for k in ("crt.sh", "crtsh", "cert", "subdomain", "osint", "recon")):
            res = lookup_crtsh(target_domain, limit=25)
            if res.get("ok"):
                tools_used.append("osint_crtsh")
                blocks.append(f"CRT.SH SUBDOMAINS ({target_domain}):\n{json.dumps(res, indent=2)}")
        if any(k in lower for k in ("wayback", "archive.org", "snapshot", "historic")):
            res = lookup_wayback(target_domain, limit=8)
            if res.get("ok"):
                tools_used.append("osint_wayback")
                blocks.append(f"WAYBACK MACHINE ({target_domain}):\n{json.dumps(res, indent=2)}")

    return list(dict.fromkeys(tools_used)), "\n\n".join(blocks)
