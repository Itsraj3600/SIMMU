#!/usr/bin/env python3
"""simmu-mail: Call recordings, transcripts, and metadata inbox for S.I.M.M.U."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import oauth_manager

MAIL_AUDIO_DIR = Path(os.environ.get("SIMMU_MAIL_DIR", "/data/simmu_mail"))
OUTBOUND_QUEUE_PATH = MAIL_AUDIO_DIR / "outbound_queue.json"
BRIDGE_STATUS_PATH = MAIL_AUDIO_DIR / "bridge_status.json"
CALL_CONTROL_PATH = MAIL_AUDIO_DIR / "call_control.json"
CONTACTS_CACHE_PATH = MAIL_AUDIO_DIR / "contacts_cache.json"


def _normalize_phone(raw: str) -> str:
    s = (raw or "").strip()
    dig = re.sub(r"\D", "", s)
    if len(dig) < 7:
        return ""
    if s.startswith("+"):
        return f"+{dig}"
    return f"+1{dig}" if len(dig) == 10 else f"+{dig}"


def import_vcf_contacts(vcf_text: str) -> tuple[int, int]:
    """Parse a VCF (vCard) file and merge contacts into contacts_cache.json.
    Returns (added_count, total_count).
    """
    existing: list[dict[str, str]] = []
    if CONTACTS_CACHE_PATH.exists():
        try:
            existing = json.loads(CONTACTS_CACHE_PATH.read_text(encoding="utf-8"))
            if not isinstance(existing, list):
                existing = []
        except Exception:
            existing = []
    seen = {(str(c.get("name", "")).lower(), re.sub(r"\D", "", str(c.get("number", "")))[-10:]) for c in existing if isinstance(c, dict)}
    added = 0
    # Unfold folded vCard lines (CRLF/LF followed by space or tab)
    unfolded = re.sub(r"\r?\n[ \t]", "", vcf_text or "")
    for block in re.split(r"BEGIN:VCARD", unfolded, flags=re.IGNORECASE):
        if "END:VCARD" not in block.upper():
            continue
        m_fn = re.search(r"(?im)^(?:[^:\n]*\.)?FN[^:]*:(.+)$", block)
        name = m_fn.group(1).strip() if m_fn else ""
        if not name:
            m_n = re.search(r"(?im)^(?:[^:\n]*\.)?N[^:]*:(.+)$", block)
            if m_n:
                parts = [p.strip() for p in m_n.group(1).split(";") if p.strip()]
                name = " ".join(reversed(parts[:2])) if len(parts) >= 2 else " ".join(parts)
        for m_tel in re.finditer(r"(?im)^(?:[^:\n]*\.)?TEL[^:]*:(.+)$", block):
            num = m_tel.group(1).strip()
            dig = re.sub(r"\D", "", num)[-10:]
            if name and len(dig) >= 7 and (name.lower(), dig) not in seen:
                seen.add((name.lower(), dig))
                existing.append({"name": name, "number": num})
                added += 1
    MAIL_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    CONTACTS_CACHE_PATH.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    return added, len(existing)


def search_local_contacts(query: str, limit: int = 10) -> list[dict[str, str]]:
    """Search contacts_cache.json by name or phone digits; returns list of {name, number}."""
    q = (query or "").strip().lower()
    q_digits = re.sub(r"\D", "", q)
    if not CONTACTS_CACHE_PATH.exists():
        return []
    try:
        contacts = json.loads(CONTACTS_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(contacts, list):
        return []
    if not q:
        return [{"name": str(c.get("name") or ""), "number": str(c.get("number") or "")} for c in contacts[:limit] if isinstance(c, dict)]
    tokens = [t for t in re.split(r"\s+", q) if t]
    exact: list[dict[str, str]] = []
    partial: list[dict[str, str]] = []
    for c in contacts:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or "")
        num = str(c.get("number") or "")
        low = name.lower()
        num_dig = re.sub(r"\D", "", num)
        if q in low or (len(q_digits) >= 4 and q_digits in num_dig):
            exact.append({"name": name, "number": num})
        elif tokens and all(t in low for t in tokens):
            partial.append({"name": name, "number": num})
    return (exact + partial)[:limit]


def _lookup_local_contact(query: str) -> tuple[str, str]:
    """Search contacts_cache.json by substring or token match."""
    q = (query or "").strip().lower()
    if not q or not CONTACTS_CACHE_PATH.exists():
        return "", ""
    tokens = [t for t in re.split(r"\s+", q) if t]
    try:
        contacts = json.loads(CONTACTS_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return "", ""
    if not isinstance(contacts, list):
        return "", ""
    # 1) Exact substring match
    for c in contacts:
        name = str(c.get("name") or "")
        if q in name.lower():
            num = _normalize_phone(str(c.get("number") or ""))
            if num:
                return num, name
    # 2) All-tokens match
    if tokens:
        for c in contacts:
            name = str(c.get("name") or "")
            low = name.lower()
            if all(t in low for t in tokens):
                num = _normalize_phone(str(c.get("number") or ""))
                if num:
                    return num, name
    return "", ""


def get_call_mode() -> dict[str, Any]:
    """Read live call-bridge active state and control mode (simmu | human_only | hangup)."""
    if not CALL_CONTROL_PATH.exists():
        return {"ok": True, "active": False, "mode": "simmu", "device": "", "caller": ""}
    try:
        data = json.loads(CALL_CONTROL_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {"ok": True, **data}
    except Exception:
        pass
    return {"ok": True, "active": False, "mode": "simmu", "device": "", "caller": ""}


def set_call_mode(
    mode: str,
    *,
    active: bool | None = None,
    device: str | None = None,
    caller: str | None = None,
    mute_simmu: bool | None = None,
) -> dict[str, Any]:
    """Update live call-bridge mode (simmu | companion | human_only | handoff | hangup) shared with host bridge."""
    clean_mode = (mode or "simmu").strip().lower()
    if clean_mode not in ("simmu", "human_only", "companion", "handoff", "hangup"):
        return {"ok": False, "error": "invalid_mode"}
    cur = get_call_mode()
    cur.pop("ok", None)
    cur["mode"] = clean_mode
    if active is not None:
        cur["active"] = bool(active)
    if device is not None:
        cur["device"] = device
    if caller is not None:
        cur["caller"] = caller
    if mute_simmu is not None:
        cur["mute_simmu"] = bool(mute_simmu)
    cur["updated_at"] = time.time()
    MAIL_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    CALL_CONTROL_PATH.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, **cur}


def initialize(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_mail (
            id TEXT PRIMARY KEY,
            caller_name TEXT NOT NULL DEFAULT 'Unknown',
            caller_number TEXT NOT NULL DEFAULT '',
            relation TEXT NOT NULL DEFAULT '',
            language TEXT NOT NULL DEFAULT 'English',
            started_at REAL NOT NULL,
            ended_at REAL NOT NULL,
            duration_sec INTEGER NOT NULL DEFAULT 0,
            transcript TEXT NOT NULL DEFAULT '',
            recording_file TEXT NOT NULL DEFAULT '',
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_simmu_mail_started ON simmu_mail(started_at DESC)")
    conn.commit()


def create_entry(
    conn: sqlite3.Connection,
    *,
    caller_name: str = "Unknown",
    caller_number: str = "",
    relation: str = "",
    language: str = "English",
    started_at: float | None = None,
    ended_at: float | None = None,
    duration_sec: int = 0,
    transcript: str = "",
    recording_file: str = "",
) -> dict[str, Any]:
    initialize(conn)
    now = time.time()
    entry_id = str(uuid.uuid4())
    s_ts = float(started_at or now)
    e_ts = float(ended_at or now)
    dur = int(duration_sec if duration_sec else max(0, round(e_ts - s_ts)))
    safe_file = Path(recording_file).name if recording_file else ""
    conn.execute(
        """
        INSERT INTO simmu_mail(
            id, caller_name, caller_number, relation, language,
            started_at, ended_at, duration_sec, transcript, recording_file, is_read, created_at
        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (entry_id, caller_name or "Unknown", caller_number or "", relation or "", language or "English",
         s_ts, e_ts, dur, transcript or "", safe_file, now),
    )
    conn.commit()
    return get_entry(conn, entry_id) or {"id": entry_id}


def normalize_transcript(raw: str) -> str:
    """Merge consecutive word-by-word lines from the same speaker into clean turns."""
    merged: list[str] = []
    for line in (raw or "").splitlines():
        s = line.strip()
        if not s:
            continue
        speaker = None
        body = s
        for sp in ("Simmu", "Caller"):
            if s.startswith(f"{sp}:"):
                speaker = sp
                body = s[len(sp) + 1:].strip()
                break
        if speaker and merged and merged[-1].startswith(f"{speaker}: "):
            if body:
                sep = "" if body[0] in ".,!?;:'\"-)" else " "
                merged[-1] = f"{merged[-1]}{sep}{body}"
        elif speaker:
            merged.append(f"{speaker}: {body}")
        else:
            merged.append(s)
    return "\n".join(merged)


def _row_to_dict(row: tuple[Any, ...]) -> dict[str, Any]:
    entry_id = row[0]
    rec_file = row[9] or ""
    return {
        "id": entry_id,
        "caller_name": row[1],
        "caller_number": row[2],
        "relation": row[3],
        "language": row[4],
        "started_at": row[5],
        "ended_at": row[6],
        "duration_sec": int(row[7] or 0),
        "transcript": normalize_transcript(row[8] or ""),
        "recording_file": rec_file,
        "recording_url": f"/api/simmu-mail/{entry_id}/audio" if rec_file else "",
        "is_read": bool(row[10]),
        "created_at": row[11],
    }


def list_entries(conn: sqlite3.Connection, limit: int = 50) -> dict[str, Any]:
    initialize(conn)
    rows = conn.execute(
        """
        SELECT id, caller_name, caller_number, relation, language,
               started_at, ended_at, duration_sec, transcript, recording_file, is_read, created_at
        FROM simmu_mail
        ORDER BY started_at DESC
        LIMIT ?
        """,
        (int(limit),),
    ).fetchall()
    items = [_row_to_dict(r) for r in rows]
    unread = sum(1 for x in items if not x["is_read"])
    return {"items": items, "count": len(items), "unread_count": unread}


def get_entry(conn: sqlite3.Connection, entry_id: str) -> dict[str, Any] | None:
    initialize(conn)
    row = conn.execute(
        """
        SELECT id, caller_name, caller_number, relation, language,
               started_at, ended_at, duration_sec, transcript, recording_file, is_read, created_at
        FROM simmu_mail
        WHERE id = ?
        """,
        (entry_id,),
    ).fetchone()
    return _row_to_dict(row) if row else None


def get_audio_path(conn: sqlite3.Connection, entry_id: str) -> Path | None:
    entry = get_entry(conn, entry_id)
    if not entry or not entry.get("recording_file"):
        return None
    p = (MAIL_AUDIO_DIR / Path(entry["recording_file"]).name).resolve()
    if not str(p).startswith(str(MAIL_AUDIO_DIR.resolve())):
        return None
    return p if p.exists() else None


def delete_entry(conn: sqlite3.Connection, entry_id: str) -> bool:
    initialize(conn)
    audio_p = get_audio_path(conn, entry_id)
    cur = conn.execute("DELETE FROM simmu_mail WHERE id = ?", (entry_id,))
    conn.commit()
    if audio_p and audio_p.exists():
        try:
            audio_p.unlink()
        except OSError:
            pass
    return cur.rowcount > 0


def resolve_phone_number(conn: sqlite3.Connection, target: str) -> tuple[str, str]:
    """Resolve a contact name or raw phone number via connected Google Contacts.
    Returns (e164_or_digits_number, display_name).
    """
    raw = (target or "").strip()
    digits = re.sub(r"\D", "", raw)
    if len(digits) >= 10:
        num = f"+{digits}" if raw.startswith("+") else (f"+1{digits}" if len(digits) == 10 else f"+{digits}")
        return num, raw
    tok = oauth_manager.get_access_token(conn, "google")
    if tok:
        try:
            url = "https://people.googleapis.com/v1/people:searchContacts?" + urlencode({"query": raw, "readMask": "names,phoneNumbers"})
            req = Request(url, headers={"Authorization": f"Bearer {tok}"})
            data = json.loads(urlopen(req, timeout=6).read().decode("utf-8"))
            for r in (data.get("results") or []):
                p = r.get("person") or {}
                phones = p.get("phoneNumbers") or []
                names = p.get("names") or []
                if phones and phones[0].get("value"):
                    p_val = str(phones[0]["value"]).strip()
                    p_dig = re.sub(r"\D", "", p_val)
                    num = f"+{p_dig}" if p_val.startswith("+") else (f"+1{p_dig}" if len(p_dig) == 10 else f"+{p_dig}")
                    disp = str(names[0].get("displayName", raw)) if names else raw
                    return num, disp
        except Exception:
            pass
    local_num, local_name = _lookup_local_contact(raw)
    if local_num:
        return local_num, local_name
    return "", raw


def get_bridge_status(stale_after_sec: float = 45.0) -> dict[str, Any]:
    """Return live OnePlus USB ADB + 2ndLine call-bridge status from the host heartbeat."""
    pending_calls = 0
    if OUTBOUND_QUEUE_PATH.exists():
        try:
            q = json.loads(OUTBOUND_QUEUE_PATH.read_text(encoding="utf-8"))
            if isinstance(q, list):
                pending_calls = len(q)
        except Exception:
            pending_calls = 0

    if not BRIDGE_STATUS_PATH.exists():
        return {
            "ok": True,
            "bridge_online": False,
            "adb_connected": False,
            "secondline_installed": False,
            "pending_calls": pending_calls,
            "reason": "bridge_status_not_found",
        }
    try:
        data = json.loads(BRIDGE_STATUS_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    updated_at = float(data.get("updated_at") or 0.0)
    age_sec = max(0.0, time.time() - updated_at) if updated_at else 999999.0
    bridge_online = age_sec <= stale_after_sec
    return {
        "ok": True,
        "bridge_online": bridge_online,
        "adb_connected": bool(data.get("adb_connected")) if bridge_online else False,
        "device_serial": str(data.get("device_serial") or ""),
        "device_model": str(data.get("device_model") or ""),
        "device_codename": str(data.get("device_codename") or ""),
        "secondline_package": str(data.get("secondline_package") or "com.enflick.android.tn2ndLine"),
        "secondline_installed": bool(data.get("secondline_installed")) if bridge_online else False,
        "bt_mac": str(data.get("bt_mac") or ""),
        "updated_at": updated_at,
        "age_sec": round(age_sec, 1),
        "pending_calls": pending_calls,
    }


def queue_outbound_call(conn: sqlite3.Connection, target: str, goal: str, via: str = "oneplus", mode: str = "simmu") -> dict[str, Any]:
    """Queue an outbound call via OnePlus 2ndLine ('oneplus') or Galaxy S24 personal SIM ('s24')."""
    number, contact_name = resolve_phone_number(conn, target)
    if not number:
        return {"ok": False, "error": f"Could not find a phone number for '{target}' in Google Contacts or local contacts cache."}
    via_clean = "s24" if str(via or "").strip().lower() in ("s24", "personal", "sim", "phone", "galaxy") else "oneplus"
    mode_clean = "companion" if "companion" in str(mode or "").lower() or "companion" in str(goal or "").lower() else "simmu"
    MAIL_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    jobs: list[dict[str, Any]] = []
    if OUTBOUND_QUEUE_PATH.exists():
        try:
            jobs = json.loads(OUTBOUND_QUEUE_PATH.read_text(encoding="utf-8"))
            if not isinstance(jobs, list):
                jobs = []
        except Exception:
            jobs = []
    job = {
        "job_id": str(uuid.uuid4()),
        "number": number,
        "contact_name": contact_name,
        "goal": (goal or "Check in on Kirat's behalf").strip(),
        "via": via_clean,
        "mode": mode_clean,
        "created_at": time.time(),
    }
    jobs.append(job)
    OUTBOUND_QUEUE_PATH.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    if via_clean == "s24":
        set_call_mode(mode_clean, active=True, device="s24", caller=contact_name)
    status = get_bridge_status()
    if via_clean == "s24":
        note = (
            f"Call job QUEUED for Galaxy S24 ({mode_clean} mode) to {contact_name} ({number}). "
            "The call has NOT started or completed yet. The homelab bridge is connecting Bluetooth to Kirat's S24 "
            "and waiting up to 45s for the call to be dialed on the S24. Tell Kirat truthfully that Bluetooth is "
            "connecting and to dial/start the call on S24 — do NOT claim the call already happened or that you already spoke to them."
        )
    else:
        note = (
            f"Call job QUEUED for OnePlus 2ndLine ({mode_clean} mode) to {contact_name} ({number}). "
            "The call has NOT been answered or completed yet — do NOT claim you already spoke to them."
        )
    return {
        "ok": True,
        "queued": True,
        "call_started": False,
        "via": via_clean,
        "mode": mode_clean,
        "job": job,
        "bridge_status": status,
        "note": note,
    }
