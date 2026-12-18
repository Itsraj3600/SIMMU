#!/usr/bin/env python3
"""Simmu Power Suite: Dynamic Tone, Scheduled Routines & Shift Prep, Homelab Watchdog, Safe Python Sandbox, Audit Feed."""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import uuid
from datetime import datetime
from typing import Any
from urllib.request import Request, urlopen

try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None  # type: ignore

LOCAL_TZ = ZoneInfo("America/Toronto") if ZoneInfo else None

TECH_TONE_RE = re.compile(
    r"\b(docker|container|python|kotlin|gradle|adb|ssh|linux|nginx|cloudflare|tailscale|sqlite|api|json|error|exception|bug|stacktrace|script|code|compile|build|server|homelab|plex|immich|mcp)\b",
    re.IGNORECASE,
)
SHIFT_TONE_RE = re.compile(
    r"\b(route|parcel|parcels|dragonfly|sequence|shift|driving|north bay|delivery|deliveries|stop|stops|weather|traffic|prep my shift|morning briefing)\b",
    re.IGNORECASE,
)
SHIFT_PREP_CMD_RE = re.compile(
    r"\b(prep\s+my\s+shift|shift\s+prep|morning\s+briefing|daily\s+briefing|morning\s+digest)\b",
    re.IGNORECASE,
)
SANDBOX_CMD_RE = re.compile(
    r"\b(run\s+python|calculate\s+with\s+python|python\s+calc|compute\s+this|parse\s+this\s+csv|sandbox\s+run)\b",
    re.IGNORECASE,
)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_routines (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            cron_hhmm TEXT NOT NULL,
            kind TEXT NOT NULL,
            prompt TEXT DEFAULT '',
            enabled INTEGER DEFAULT 1,
            last_run_date TEXT DEFAULT '',
            created_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_proactive_alerts (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            severity TEXT DEFAULT 'info',
            dismissed INTEGER DEFAULT 0,
            created_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_audit_log (
            id TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            summary TEXT NOT NULL,
            status TEXT DEFAULT 'ok',
            created_at REAL NOT NULL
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
    # Seed default Morning Shift Prep routine (07:30 North Bay time) if empty
    count = conn.execute("SELECT COUNT(*) FROM simmu_routines").fetchone()[0]
    if count == 0:
        conn.execute(
            """
            INSERT INTO simmu_routines (id, name, cron_hhmm, kind, prompt, enabled, last_run_date, created_at)
            VALUES ('morning-shift-prep', 'Morning Shift Prep (North Bay)', '07:30', 'shift_prep', '', 1, '', ?)
            """,
            (time.time(),),
        )
    conn.commit()


def log_audit(conn: sqlite3.Connection, category: str, summary: str, status: str = "ok") -> None:
    try:
        conn.execute(
            "INSERT INTO simmu_audit_log (id, category, summary, status, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), category[:40], summary[:300], status[:24], time.time()),
        )
        conn.commit()
    except Exception:
        pass


def list_audit(conn: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, category, summary, status, created_at FROM simmu_audit_log ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [
        {"id": r[0], "category": r[1], "summary": r[2], "status": r[3], "created_at": float(r[4])}
        for r in rows
    ]


def push_alert(conn: sqlite3.Connection, source: str, title: str, body: str, severity: str = "info") -> dict[str, Any]:
    alert_id = str(uuid.uuid4())
    now = time.time()
    conn.execute(
        "INSERT INTO simmu_proactive_alerts (id, source, title, body, severity, dismissed, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
        (alert_id, source[:60], title[:120], body[:2000], severity[:16], now),
    )
    conn.commit()
    return {"id": alert_id, "source": source, "title": title, "body": body, "severity": severity, "created_at": now}


def list_alerts(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, source, title, body, severity, created_at FROM simmu_proactive_alerts WHERE dismissed = 0 ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [
        {"id": r[0], "source": r[1], "title": r[2], "body": r[3], "severity": r[4], "created_at": float(r[5])}
        for r in rows
    ]


def dismiss_alert(conn: sqlite3.Connection, alert_id: str) -> bool:
    cur = conn.execute("UPDATE simmu_proactive_alerts SET dismissed = 1 WHERE id = ?", (alert_id,))
    conn.commit()
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# 1. Dynamic Persona & Tone Switching
# ---------------------------------------------------------------------------

def detect_tone_directive(message: str) -> tuple[str, str]:
    msg = message or ""
    if TECH_TONE_RE.search(msg):
        return (
            "technical",
            "DYNAMIC TONE (TECHNICAL MODE): Kirat is asking a technical/coding/homelab question. "
            "Be sharp, precise, structured, and concise—skip fluff and emojis, give exact commands/steps.",
        )
    if SHIFT_TONE_RE.search(msg):
        return (
            "shift",
            "DYNAMIC TONE (ON-THE-MOVE / SHIFT MODE): Kirat is likely on a delivery route or prepping his shift. "
            "Keep the answer ultra-clear, punchy, and easy to glance at or listen to in under 15 seconds.",
        )
    return (
        "casual",
        "DYNAMIC TONE (COMPANION MODE): Warm, natural, conversational tone matching Kirat's language (Punjabi/English).",
    )


# ---------------------------------------------------------------------------
# 2. Shift Prep & Weather / Disk Watchdog
# ---------------------------------------------------------------------------

def fetch_north_bay_weather() -> str:
    try:
        req = Request(
            "https://wttr.in/North+Bay,Ontario?format=%C+%t+(feels+%f),+wind+%w,+precip+%p",
            headers={"User-Agent": "curl/8.0"},
        )
        with urlopen(req, timeout=8) as resp:
            txt = resp.read().decode("utf-8", errors="replace").strip()
            return txt if txt and len(txt) < 180 else "Weather temporarily unavailable"
    except Exception:
        return "Weather temporarily unavailable"


def check_disk_health() -> tuple[bool, str]:
    try:
        usage = shutil.disk_usage("/data")
        used_pct = int(round((usage.used / max(usage.total, 1)) * 100))
        free_gb = round(usage.free / (1024 ** 3), 1)
        healthy = used_pct < 90
        return healthy, f"Homelab /data disk: {used_pct}% used ({free_gb} GB free)"
    except Exception:
        return True, "Homelab storage online"


def build_shift_prep_briefing(conn: sqlite3.Connection, wajo_fo_mod: Any = None) -> str:
    now_local = datetime.now(LOCAL_TZ) if LOCAL_TZ else datetime.now()
    date_str = now_local.strftime("%A, %b %d · %I:%M %p")
    weather = fetch_north_bay_weather()
    disk_ok, disk_line = check_disk_health()
    fo_note = ""
    if wajo_fo_mod is not None:
        try:
            st = wajo_fo_mod.get_status(conn)
            if st.get("connected"):
                fo_note = "Wajo Fo MCP is connected (say 'check my unread emails' anytime to scan both Gmail inboxes)."
            else:
                fo_note = "Wajo Fo MCP is not connected."
        except Exception:
            pass
    parts = [
        f"Shift Prep — {date_str}",
        f"• North Bay Weather: {weather}",
        f"• Homelab: {'Healthy' if disk_ok else 'WARNING'} — {disk_line}",
    ]
    if fo_note:
        parts.append(f"• Assistant & Inbox: {fo_note}")
    briefing = "\n".join(parts)
    log_audit(conn, "routine", "Generated Morning Shift Prep briefing")
    return briefing


def is_shift_prep_intent(message: str) -> bool:
    return bool(SHIFT_PREP_CMD_RE.search(message or ""))


# ---------------------------------------------------------------------------
# 3. Sandboxed Python Execution (for calculations, CSV/JSON parsing, math)
# ---------------------------------------------------------------------------

def is_sandbox_intent(message: str) -> bool:
    return bool(SANDBOX_CMD_RE.search(message or ""))


def run_python_sandbox(code: str, timeout_sec: int = 8) -> dict[str, Any]:
    cleaned = (code or "").strip()
    if not cleaned:
        return {"ok": False, "output": "No code provided."}
    blocked = ("os.system", "subprocess", "socket", "urllib", "http.client", "shutil.rmtree", "/etc/", "/run/secrets", "/data/")
    lower = cleaned.lower()
    if any(b in lower for b in blocked):
        return {"ok": False, "output": "Blocked by sandbox safety policy (network/system/secret access is disabled)."}
    with tempfile.TemporaryDirectory(prefix="simmu_sbx_") as tmpdir:
        script_path = os.path.join(tmpdir, "run.py")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(cleaned)
        try:
            proc = subprocess.run(
                ["python3", "-I", script_path],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
            )
            out = (proc.stdout or "").strip()
            err = (proc.stderr or "").strip()
            combined = "\n".join([x for x in (out, err) if x])[:4000]
            return {"ok": proc.returncode == 0, "output": combined or "(no output)"}
        except subprocess.TimeoutExpired:
            return {"ok": False, "output": f"Timed out after {timeout_sec}s."}
        except Exception as exc:
            return {"ok": False, "output": str(exc)}


# ---------------------------------------------------------------------------
# 4. Background Scheduler & Homelab Watchdog Thread
# ---------------------------------------------------------------------------

_BG_STARTED = False


def start_background_workers(db_connect_fn: Any, db_lock: threading.Lock, wajo_fo_mod: Any = None) -> None:
    global _BG_STARTED
    if _BG_STARTED:
        return
    _BG_STARTED = True

    def _loop() -> None:
        last_watchdog = 0.0
        while True:
            try:
                now_local = datetime.now(LOCAL_TZ) if LOCAL_TZ else datetime.now()
                hhmm = now_local.strftime("%H:%M")
                today = now_local.strftime("%Y-%m-%d")

                # 1) Scheduled routines check
                with db_lock:
                    conn = db_connect_fn()
                    try:
                        rows = conn.execute(
                            "SELECT id, name, cron_hhmm, kind, last_run_date FROM simmu_routines WHERE enabled = 1"
                        ).fetchall()
                        for r_id, r_name, r_hhmm, r_kind, r_last in rows:
                            if r_hhmm == hhmm and r_last != today:
                                conn.execute("UPDATE simmu_routines SET last_run_date = ? WHERE id = ?", (today, r_id))
                                conn.commit()
                                if r_kind == "shift_prep":
                                    brief = build_shift_prep_briefing(conn, wajo_fo_mod)
                                    push_alert(conn, "Scheduled Routine", r_name, brief, severity="info")
                    finally:
                        conn.close()

                # 2) Homelab disk watchdog every 30 minutes
                if time.time() - last_watchdog > 1800:
                    last_watchdog = time.time()
                    disk_ok, disk_line = check_disk_health()
                    if not disk_ok:
                        with db_lock:
                            conn = db_connect_fn()
                            try:
                                push_alert(conn, "Homelab Watchdog", "Low Disk Space Warning", disk_line, severity="warning")
                                log_audit(conn, "watchdog", disk_line, status="warning")
                            finally:
                                conn.close()
            except Exception:
                pass
            time.sleep(50)

    t = threading.Thread(target=_loop, name="simmu-power-scheduler", daemon=True)
    t.start()


# ---------------------------------------------------------------------------
# 5. Home / Away Presence & Smart Call Routing (S24 Native Dialer vs Wajo Fo)
# ---------------------------------------------------------------------------

PRESENCE_HOME_RE = re.compile(
    r"^\s*(?:hey\s+simmu[,!\s]+|simmu[,!\s]+)?("
    r"i(?:'m|\s+am)\s+(?:at\s+)?home(?:\s+now)?|"
    r"(?:just\s+)?(?:got|reached|arrived|back)\s+(?:at\s+)?home(?:\s+now)?|"
    r"(?:set|switch(?:\s+to)?|turn\s+on|enable)\s+home\s+mode|"
    r"home\s+mode(?:\s+on)?"
    r")\s*[.!?]*\s*$",
    re.IGNORECASE,
)

PRESENCE_AWAY_RE = re.compile(
    r"^\s*(?:hey\s+simmu[,!\s]+|simmu[,!\s]+)?("
    r"i(?:'m|\s+am)\s+(?:going\s+out|heading\s+out|leaving(?:\s+home)?|out(?:\s+now)?|away(?:\s+now)?|not\s+(?:at\s+)?home)|"
    r"(?:going|heading)\s+out(?:\s+now)?|"
    r"leaving\s+home(?:\s+now)?|"
    r"(?:set|switch(?:\s+to)?|turn\s+on|enable)\s+(?:away|out)\s+mode|"
    r"(?:away|out)\s+mode(?:\s+on)?"
    r")\s*[.!?]*\s*$",
    re.IGNORECASE,
)

EXPLICIT_HOME_RE = re.compile(
    r"\b(?:home\s+mode|use\s+home|s24\s*dialer|my\s+s24|on\s+s24|from\s+my\s+phone|my\s+sim|direct\s+dial|native\s+dialer|speakerphone)\b",
    re.IGNORECASE,
)
EXPLICIT_FO_RE = re.compile(r"\b(?:use|via|with|through|using|ask)\s+(?:wajo\s+)?fo\b", re.IGNORECASE)
CALL_META_RE = re.compile(
    r"\b(call\s+recording|last\s+call|call\s+transcript|fo\s+history|asked\s+(?:her|simmu)\s+to\s+call|"
    r"when\s+i\s+ask\s+simmu\s+to\s+call|build\s+an?\s+update|direct\s+call\s+feature|receive\s+calls?)\b",
    re.IGNORECASE,
)
S24_CONTACT_RE = re.compile(r"\[S24 Contact:\s*([^=\]]+)=\s*([^\]]+)\]")
NATURAL_CALL_RE = re.compile(
    r"^\s*(?:hey\s+simmu[,!\s]+|simmu[,!\s]+)?(?:please\s+|can\s+you\s+|could\s+you\s+)?"
    r"(?:call|dial|phone|ring|make\s+a\s+call\s+to|place\s+a\s+call\s+to)\s+(.+)$",
    re.IGNORECASE,
)
PHONE_TARGET_RE = re.compile(r"(?:\+?\d[\d\s().\-]{6,}\d)")


def get_presence_mode(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT secret_value FROM simmu_integrations WHERE key_name = 'presence_mode'"
    ).fetchone()
    val = (row[0] or "").strip().lower() if row else ""
    return "home" if val == "home" else "away"


def set_presence_mode(conn: sqlite3.Connection, mode: str) -> dict[str, Any]:
    cleaned = (mode or "").strip().lower()
    if cleaned not in ("home", "away"):
        raise ValueError("presence_mode must be 'home' or 'away'")
    now = time.time()
    conn.execute(
        """
        INSERT INTO simmu_integrations (key_name, secret_value, updated_at)
        VALUES ('presence_mode', ?, ?)
        ON CONFLICT(key_name) DO UPDATE SET secret_value = excluded.secret_value, updated_at = excluded.updated_at
        """,
        (cleaned, now),
    )
    conn.commit()
    log_audit(conn, "presence", f"Presence set to {cleaned} ({'S24 dialer' if cleaned == 'home' else 'Wajo Fo'})")
    return {
        "mode": cleaned,
        "call_route": "s24_native_dialer" if cleaned == "home" else "wajo_fo",
        "updated_at": now,
    }


def detect_presence_update(message: str) -> str | None:
    text = (message or "").strip()
    if not text or len(text) > 120:
        return None
    if PRESENCE_HOME_RE.match(text):
        return "home"
    if PRESENCE_AWAY_RE.match(text):
        return "away"
    return None


def extract_natural_call_target(message: str) -> dict[str, Any] | None:
    """Return {'target': ..., 'display': ..., 'explicit_fo': bool} if message asks to call someone."""
    text = (message or "").strip()
    if not text or text.startswith("/") or CALL_META_RE.search(text):
        return None

    explicit_fo = bool(EXPLICIT_FO_RE.search(text))
    explicit_home = bool(EXPLICIT_HOME_RE.search(text))
    # Strip any injected [S24 Contact: ...] tag when matching the spoken request
    contact_match = S24_CONTACT_RE.search(text)
    clean_text = S24_CONTACT_RE.sub("", text).strip()

    m = NATURAL_CALL_RE.match(clean_text)
    if not m:
        return None

    raw_tail = m.group(1).strip()
    call_goal = clean_text[:500] if len(raw_tail.split()) > 3 else ""
    # Strip trailing instructions like "and ask him...", "to tell her...", "on speaker"
    target_phrase = re.split(
        r"\b(?:and\s+(?:ask|tell|say|check|confirm|talk|speak|let)|to\s+(?:ask|tell|say|check|confirm|book)|"
        r"about\b|in\s+(?:punjabi|english|hindi)\b|on\s+speaker(?:phone)?\b|using\s+fo\b|via\s+fo\b)",
        raw_tail,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0].strip(" .,!?;:")
    target_phrase = re.sub(r"^(?:my|the)\s+", "", target_phrase, flags=re.IGNORECASE).strip()

    if contact_match:
        c_name = contact_match.group(1).strip()
        c_num = contact_match.group(2).strip()
        return {
            "target": c_num,
            "display": f"{c_name} ({c_num})",
            "explicit_fo": explicit_fo,
            "explicit_home": explicit_home,
            "goal": call_goal,
            "speak": bool(call_goal),
        }

    phone_m = PHONE_TARGET_RE.search(raw_tail)
    if phone_m:
        num = phone_m.group(0).strip()
        return {
            "target": num,
            "display": num,
            "explicit_fo": explicit_fo,
            "explicit_home": explicit_home,
            "goal": call_goal,
            "speak": bool(call_goal),
        }

    if target_phrase and len(target_phrase) <= 80:
        return {
            "target": target_phrase,
            "display": target_phrase,
            "explicit_fo": explicit_fo,
            "explicit_home": explicit_home,
            "goal": call_goal,
            "speak": bool(call_goal),
        }
    return None
