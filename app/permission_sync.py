"""4-level permission synchronization with strict 300-second Level 4 auto-expiry.

Master controller is kirats-s24 (Galaxy S24). Paired devices such as KiratsPC can read
current permission state and remaining Level 4 override time, while only kirats-s24
(or owner admin) can change the active permission level.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone

MASTER_DEVICE = "kirats-s24"
PC_DEVICE = "KiratsPC"
LEVEL4_TTL_SECONDS = 300
DEFAULT_LEVEL = 2

S24_ALIASES = frozenset({
    "kirats-s24",
    "kiratss24",
    "galaxy s24",
    "galaxy-s24",
    "galaxy-s24-primary",
    "s24",
})

PC_ALIASES = frozenset({
    "kiratspc",
    "kirats-pc",
    "kirats pc",
})

LEVEL_DEFINITIONS = {
    1: {
        "level": 1,
        "name": "Read-Only",
        "slug": "read_only",
        "description": "Observation, status, and workspace read operations only.",
        "allowed_commands": ["system.status", "workspace.list", "workspace.read"],
    },
    2: {
        "level": 2,
        "name": "Standard",
        "slug": "standard",
        "description": "Standard cross-device actions including phone calls and opening/closing apps.",
        "allowed_commands": [
            "system.status",
            "workspace.list",
            "workspace.read",
            "phone.call",
            "pc.open_app",
            "pc.close_app",
        ],
    },
    3: {
        "level": 3,
        "name": "Elevated System",
        "slug": "elevated_system",
        "description": "Elevated PC system actions including restart, shutdown, registry edits, and shell commands.",
        "allowed_commands": [
            "system.status",
            "workspace.list",
            "workspace.read",
            "phone.call",
            "pc.open_app",
            "pc.close_app",
            "pc.restart",
            "pc.shutdown",
            "pc.registry.set",
            "pc.shell",
        ],
    },
    4: {
        "level": 4,
        "name": "Max Override",
        "slug": "max_override",
        "description": "Temporary full override with strict 300-second (5-minute) auto-expiry reverting to the previous level.",
        "allowed_commands": [
            "system.status",
            "workspace.list",
            "workspace.read",
            "phone.call",
            "pc.open_app",
            "pc.close_app",
            "pc.restart",
            "pc.shutdown",
            "pc.registry.set",
            "pc.shell",
        ],
        "auto_revert_seconds": LEVEL4_TTL_SECONDS,
    },
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def canonical_device_name(name: str | None) -> str:
    raw = " ".join(str(name or "").split()).strip()
    if not raw:
        return ""
    lowered = raw.casefold()
    if lowered in S24_ALIASES:
        return MASTER_DEVICE
    if lowered in PC_ALIASES:
        return PC_DEVICE
    return raw


def is_friend_session(name: str | None) -> bool:
    return str(name or "").startswith("Friend Session:")


def is_master_device(name: str | None) -> bool:
    return not is_friend_session(name) and canonical_device_name(name) == MASTER_DEVICE


def is_pc_device(name: str | None) -> bool:
    return not is_friend_session(name) and canonical_device_name(name) == PC_DEVICE


def devices_match_identity(token_name: str | None, claimed_name: str | None) -> bool:
    if not token_name or not claimed_name:
        return False
    if token_name == claimed_name:
        return True
    if is_friend_session(token_name) or is_friend_session(claimed_name):
        return False
    return canonical_device_name(token_name) == canonical_device_name(claimed_name)


def initialize(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS simmu_permission_state (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            level INTEGER NOT NULL CHECK(level IN (1,2,3,4)),
            previous_level INTEGER NOT NULL CHECK(previous_level IN (1,2,3)),
            master_device TEXT NOT NULL DEFAULT 'kirats-s24',
            level4_expires_at TEXT,
            updated_at TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            reason TEXT
        )"""
    )
    stamp = utc_now().isoformat()
    conn.execute(
        """INSERT OR IGNORE INTO simmu_permission_state
           (singleton, level, previous_level, master_device, level4_expires_at, updated_at, updated_by, reason)
           VALUES (1, ?, ?, ?, NULL, ?, 'system:default', 'initial_default')""",
        (DEFAULT_LEVEL, DEFAULT_LEVEL, MASTER_DEVICE, stamp),
    )
    conn.commit()


def _audit(conn, actor: str, action: str, details: dict, stamp: str) -> None:
    try:
        conn.execute(
            "INSERT INTO simmu_audit(actor, action, details, created_at) VALUES(?,?,?,?)",
            (actor[:80], action, json.dumps(details, ensure_ascii=False), stamp),
        )
    except Exception:
        pass


def _parse_iso(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _format_state(row, now_dt: datetime) -> dict:
    level, previous_level, master_device, expires_at, updated_at, updated_by, reason = row
    level_def = LEVEL_DEFINITIONS[level]
    remaining = 0
    active_l4 = False
    expires_out = None
    if level == 4 and expires_at:
        exp_dt = _parse_iso(expires_at)
        if exp_dt is not None and exp_dt > now_dt:
            active_l4 = True
            expires_out = exp_dt.isoformat()
            remaining = min(LEVEL4_TTL_SECONDS, max(0, int(math.ceil((exp_dt - now_dt).total_seconds()))))
    return {
        "level": level,
        "permission_level": level,
        "level_name": level_def["name"],
        "level_slug": level_def["slug"],
        "level_description": level_def["description"],
        "previous_level": previous_level,
        "master_device": master_device,
        "level4_active": active_l4,
        "level4_expires_at": expires_out,
        "level4_remaining_seconds": remaining,
        "level4_ttl_seconds": LEVEL4_TTL_SECONDS,
        "allowed_commands": list(level_def["allowed_commands"]),
        "levels": {str(k): dict(v) for k, v in LEVEL_DEFINITIONS.items()},
        "updated_at": updated_at,
        "updated_by": updated_by,
        "reason": reason,
    }


def get_state(conn, *, now: datetime | None = None) -> dict:
    initialize(conn)
    now_dt = now if now is not None else utc_now()
    row = conn.execute(
        """SELECT level, previous_level, master_device, level4_expires_at,
                  updated_at, updated_by, reason
           FROM simmu_permission_state WHERE singleton=1"""
    ).fetchone()
    if row is None:
        initialize(conn)
        row = conn.execute(
            """SELECT level, previous_level, master_device, level4_expires_at,
                      updated_at, updated_by, reason
               FROM simmu_permission_state WHERE singleton=1"""
        ).fetchone()
    level, previous_level, master_device, expires_at, updated_at, updated_by, reason = row
    if level == 4:
        exp_dt = _parse_iso(expires_at)
        if exp_dt is None or exp_dt <= now_dt:
            reverted = previous_level if previous_level in (1, 2, 3) else DEFAULT_LEVEL
            stamp = now_dt.isoformat()
            conn.execute(
                """UPDATE simmu_permission_state
                   SET level=?, previous_level=?, level4_expires_at=NULL,
                       updated_at=?, updated_by='system:level4_auto_revert',
                       reason='level4_expired'
                   WHERE singleton=1 AND level=4""",
                (reverted, reverted, stamp),
            )
            _audit(
                conn,
                "system:level4_auto_revert",
                "permission_level4_expired",
                {"reverted_to": reverted, "expired_at": expires_at},
                stamp,
            )
            conn.commit()
            row = conn.execute(
                """SELECT level, previous_level, master_device, level4_expires_at,
                          updated_at, updated_by, reason
                   FROM simmu_permission_state WHERE singleton=1"""
            ).fetchone()
    return _format_state(row, now_dt)


def set_level(
    conn,
    level: int,
    *,
    actor: str,
    reason: str | None = None,
    ttl_seconds: int | None = None,
    now: datetime | None = None,
) -> dict:
    if type(level) is not int or level not in LEVEL_DEFINITIONS:
        raise ValueError("invalid_permission_level")
    if ttl_seconds is not None:
        if type(ttl_seconds) is not int or ttl_seconds <= 0 or ttl_seconds > LEVEL4_TTL_SECONDS:
            raise ValueError("level4_ttl_must_be_1_to_300_seconds")
    if reason is not None:
        if not isinstance(reason, str) or len(reason) > 200 or any(ord(c) < 32 for c in reason):
            raise ValueError("invalid_reason")
        clean_reason = reason.strip() or None
    else:
        clean_reason = None

    now_dt = now if now is not None else utc_now()
    current = get_state(conn, now=now_dt)
    stamp = now_dt.isoformat()

    if level == 4:
        prev = current["previous_level"] if current["level"] == 4 else current["level"]
        if prev not in (1, 2, 3):
            prev = DEFAULT_LEVEL
        effective_ttl = LEVEL4_TTL_SECONDS if ttl_seconds is None else ttl_seconds
        expires_at = (now_dt + timedelta(seconds=effective_ttl)).isoformat()
    else:
        prev = level
        expires_at = None

    conn.execute(
        """UPDATE simmu_permission_state
           SET level=?, previous_level=?, level4_expires_at=?,
               updated_at=?, updated_by=?, reason=?
           WHERE singleton=1""",
        (level, prev, expires_at, stamp, (actor or MASTER_DEVICE)[:80], clean_reason),
    )
    _audit(
        conn,
        actor or MASTER_DEVICE,
        "permission_level_updated",
        {
            "from_level": current["level"],
            "to_level": level,
            "previous_level": prev,
            "level4_expires_at": expires_at,
            "reason": clean_reason,
        },
        stamp,
    )
    conn.commit()
    return get_state(conn, now=now_dt)
