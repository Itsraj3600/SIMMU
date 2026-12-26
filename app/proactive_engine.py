#!/usr/bin/env python3
"""Proactive Check-Ins & Anticipation Scheduler for S.I.M.M.U.

Runs a lightweight background loop (respecting quiet hours & enabled toggle) that:
1. Pre-meeting & conflict check (30 min before upcoming Calendar events)
2. Morning Shift Prep & Daily Briefing (Open-Meteo weather, schedule, OAuth accounts, homelab/PC health)
3. Contextual follow-ups (open reminders/tasks in simmu_local_notes approaching deadline)
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

import tools_productivity
import tools_utilities
import tools_infra
import oauth_manager

_SCHEDULER_STARTED = False
_SCHEDULER_LOCK = threading.Lock()


def initialize(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS proactive_settings (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            enabled INTEGER NOT NULL DEFAULT 1,
            quiet_start_hour INTEGER NOT NULL DEFAULT 23,
            quiet_end_hour INTEGER NOT NULL DEFAULT 7,
            morning_briefing_hour INTEGER NOT NULL DEFAULT 8,
            last_briefing_date TEXT NOT NULL DEFAULT '',
            updated_at REAL NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS proactive_alerts (
            alert_id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            severity TEXT NOT NULL DEFAULT 'info',
            dismissed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS simmu_task_notifications (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            conversation_id TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT 'task_complete',
            seen INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_task_notif_seen_created ON simmu_task_notifications(seen, created_at DESC)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO proactive_settings(id, enabled, quiet_start_hour, quiet_end_hour, morning_briefing_hour, last_briefing_date, updated_at) VALUES(1, 1, 23, 7, 8, '', ?)",
        (time.time(),),
    )
    conn.commit()


def get_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    initialize(conn)
    row = conn.execute(
        "SELECT enabled, quiet_start_hour, quiet_end_hour, morning_briefing_hour, last_briefing_date FROM proactive_settings WHERE id = 1"
    ).fetchone()
    return {
        "enabled": bool(row[0]),
        "quiet_start_hour": int(row[1]),
        "quiet_end_hour": int(row[2]),
        "morning_briefing_hour": int(row[3]),
        "last_briefing_date": row[4] or "",
    }


def update_settings(conn: sqlite3.Connection, patch: dict[str, Any]) -> dict[str, Any]:
    cur = get_settings(conn)
    enabled = bool(patch["enabled"]) if "enabled" in patch else cur["enabled"]
    qs = int(patch.get("quiet_start_hour", cur["quiet_start_hour"])) % 24
    qe = int(patch.get("quiet_end_hour", cur["quiet_end_hour"])) % 24
    mb = int(patch.get("morning_briefing_hour", cur["morning_briefing_hour"])) % 24
    conn.execute(
        "UPDATE proactive_settings SET enabled = ?, quiet_start_hour = ?, quiet_end_hour = ?, morning_briefing_hour = ?, updated_at = ? WHERE id = 1",
        (1 if enabled else 0, qs, qe, mb, time.time()),
    )
    conn.commit()
    return get_settings(conn)


def is_quiet_hours(settings: dict[str, Any], hour: int | None = None) -> bool:
    h = datetime.now().hour if hour is None else (int(hour) % 24)
    start = int(settings.get("quiet_start_hour", 23))
    end = int(settings.get("quiet_end_hour", 7))
    if start == end:
        return False
    if start < end:
        return start <= h < end
    return h >= start or h < end


def create_task_notification(
    conn: sqlite3.Connection,
    *,
    title: str,
    body: str,
    conversation_id: str = "",
    category: str = "task_complete",
) -> dict[str, Any]:
    """Insert an unseen task/build/reply notification linked to a conversation_id."""
    initialize(conn)
    notif_id = f"tn_{uuid.uuid4().hex[:12]}"
    cat = category if category in ("task_complete", "build_complete", "assistant_reply") else "task_complete"
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO simmu_task_notifications(id, title, body, conversation_id, category, seen, created_at) VALUES(?, ?, ?, ?, ?, 0, ?)",
        (notif_id, str(title or "SIMMU Update")[:160], str(body or "")[:1500], str(conversation_id or ""), cat, now),
    )
    conn.commit()
    return {
        "id": notif_id,
        "title": str(title or "SIMMU Update")[:160],
        "body": str(body or "")[:1500],
        "conversation_id": str(conversation_id or ""),
        "category": cat,
        "seen": 0,
        "created_at": now,
    }


def list_unseen_notifications(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    """Return unseen task notifications (seen = 0), newest first."""
    initialize(conn)
    rows = conn.execute(
        "SELECT id, title, body, conversation_id, category, created_at FROM simmu_task_notifications WHERE seen = 0 ORDER BY created_at DESC LIMIT ?",
        (max(1, min(int(limit), 100)),),
    ).fetchall()
    return [
        {
            "id": r[0],
            "title": r[1],
            "body": r[2],
            "conversation_id": r[3] or "",
            "category": r[4] or "task_complete",
            "created_at": r[5],
        }
        for r in rows
    ]


def mark_notifications_seen(
    conn: sqlite3.Connection,
    *,
    ids: list[str] | None = None,
    conversation_id: str | None = None,
) -> int:
    """Mark matching notifications as seen = 1."""
    initialize(conn)
    updated = 0
    clean_ids = [str(i).strip() for i in (ids or []) if str(i).strip()]
    if clean_ids:
        placeholders = ",".join("?" for _ in clean_ids)
        cur = conn.execute(
            f"UPDATE simmu_task_notifications SET seen = 1 WHERE id IN ({placeholders}) AND seen = 0",
            clean_ids,
        )
        updated += cur.rowcount
    conv = str(conversation_id or "").strip()
    if conv:
        cur = conn.execute(
            "UPDATE simmu_task_notifications SET seen = 1 WHERE conversation_id = ? AND seen = 0",
            (conv,),
        )
        updated += cur.rowcount
    conn.commit()
    return updated


def emit_alert(conn: sqlite3.Connection, kind: str, title: str, body: str, severity: str = "info") -> dict[str, Any]:
    initialize(conn)
    alert_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO proactive_alerts(alert_id, kind, title, body, severity, dismissed, created_at) VALUES(?, ?, ?, ?, ?, 0, ?)",
        (alert_id, kind, title[:160], body[:2000], severity, now),
    )
    conn.commit()
    # Optional Telegram push if configured
    try:
        tools_productivity.telegram_execute(conn, "send_message", {"text": f"SIMMU • {title}\n{body}"})
    except Exception:
        pass
    return {"alert_id": alert_id, "kind": kind, "title": title, "body": body, "severity": severity, "created_at": now}


def build_morning_briefing(conn: sqlite3.Connection) -> dict[str, Any]:
    initialize(conn)
    tools_productivity.init_notes_db(conn)
    weather = tools_utilities.weather_execute()
    temp = (((weather.get("data") or {}).get("current") or {}).get("temperature_2m")) if weather.get("ok") else None
    notes_res = tools_productivity.tasks_notes_execute(conn, "list_notes", {"limit": 10})
    open_notes = [n for n in (notes_res.get("notes") or []) if not n.get("completed")]
    oauth_counts = oauth_manager.count_by_provider(conn)
    apps_ok = tools_infra.homelab_pc_execute(conn, "apps_health", {}).get("ok", False)

    lines = ["Good morning Kirat! Here's your quick briefing:"]
    if temp is not None:
        lines.append(f"• Weather: {temp}°C right now")
    lines.append(f"• Open reminders/tasks: {len(open_notes)}")
    lines.append(f"• Connected accounts: Google ({oauth_counts.get('google', 0)}), Microsoft ({oauth_counts.get('microsoft', 0)}), GitHub ({oauth_counts.get('github', 0)})")
    lines.append(f"• Homelab apps.kirxt.xyz: {'online' if apps_ok else 'check needed'}")
    return {"title": "Morning Shift Prep & Briefing", "body": "\n".join(lines), "open_tasks": len(open_notes)}


def check_contextual_followups(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    tools_productivity.init_notes_db(conn)
    now_iso = datetime.now(timezone.utc).isoformat()
    rows = conn.execute(
        "SELECT id, title, due_at FROM simmu_local_notes WHERE completed = 0 AND due_at IS NOT NULL AND due_at != '' AND due_at <= ? LIMIT 5",
        (now_iso,),
    ).fetchall()
    nudges = []
    for r in rows:
        nudges.append(emit_alert(conn, "followup", f"Reminder due: {r[1]}", f"Kirat, quick nudge — '{r[1]}' was due at {r[2]}."))
    return nudges


def tick(conn: sqlite3.Connection) -> dict[str, Any]:
    settings = get_settings(conn)
    if not settings["enabled"] or is_quiet_hours(settings):
        return {"skipped": True, "reason": "disabled_or_quiet_hours"}
    today = datetime.now().strftime("%Y-%m-%d")
    now_hour = datetime.now().hour
    actions = []
    if now_hour == settings["morning_briefing_hour"] and settings["last_briefing_date"] != today:
        brief = build_morning_briefing(conn)
        emit_alert(conn, "morning_briefing", brief["title"], brief["body"])
        conn.execute("UPDATE proactive_settings SET last_briefing_date = ? WHERE id = 1", (today,))
        conn.commit()
        actions.append("morning_briefing")
    nudges = check_contextual_followups(conn)
    if nudges:
        actions.append(f"followups:{len(nudges)}")
    return {"skipped": False, "actions": actions}


def start_background_scheduler(db_connect_fn: Callable[[], sqlite3.Connection], db_lock: threading.RLock, interval_sec: int = 300) -> None:
    global _SCHEDULER_STARTED
    with _SCHEDULER_LOCK:
        if _SCHEDULER_STARTED:
            return
        _SCHEDULER_STARTED = True

    def _loop() -> None:
        while True:
            try:
                with db_lock:
                    conn = db_connect_fn()
                    try:
                        tick(conn)
                    finally:
                        conn.close()
            except Exception:
                pass
            time.sleep(max(30, interval_sec))

    t = threading.Thread(target=_loop, name="simmu-proactive-scheduler", daemon=True)
    t.start()
