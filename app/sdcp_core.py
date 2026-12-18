"""SDCP v0.1 core: device registry, heartbeat, policy classification and audit.

This first release is deliberately inventory-only. It does not execute commands.
"""
from __future__ import annotations
import json, sqlite3, uuid
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS sdcp_devices (
 device_id TEXT PRIMARY KEY, name TEXT NOT NULL, platform TEXT NOT NULL,
 agent_version TEXT NOT NULL, trust_mode TEXT NOT NULL CHECK(trust_mode IN ('owner','friend')),
 enrolled_at TEXT NOT NULL, last_seen TEXT NOT NULL, status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sdcp_retired_devices (
 device_id TEXT PRIMARY KEY, retired_at TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sdcp_heartbeats (
 id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT NOT NULL,
 observed_at TEXT NOT NULL, inventory_json TEXT NOT NULL,
 FOREIGN KEY(device_id) REFERENCES sdcp_devices(device_id)
);
CREATE TABLE IF NOT EXISTS sdcp_capabilities (
 device_id TEXT NOT NULL, capability TEXT NOT NULL, mode TEXT NOT NULL,
 PRIMARY KEY(device_id, capability),
 FOREIGN KEY(device_id) REFERENCES sdcp_devices(device_id)
);
CREATE TABLE IF NOT EXISTS sdcp_device_roles (
 device_id TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('primary','secondary')),
 updated_at TEXT NOT NULL,
 FOREIGN KEY(device_id) REFERENCES sdcp_devices(device_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_sdcp_single_primary
 ON sdcp_device_roles(role) WHERE role='primary';
CREATE TABLE IF NOT EXISTS sdcp_actions (
 action_id TEXT PRIMARY KEY, device_id TEXT NOT NULL, actor TEXT NOT NULL,
 operation TEXT NOT NULL, risk TEXT NOT NULL, summary TEXT NOT NULL,
 impact_json TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
 decided_at TEXT, decision_by TEXT,
 FOREIGN KEY(device_id) REFERENCES sdcp_devices(device_id)
);
CREATE TABLE IF NOT EXISTS sdcp_audit (
 id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL, event TEXT NOT NULL,
 device_id TEXT, details_json TEXT NOT NULL, created_at TEXT NOT NULL
);
"""

def now():
    return datetime.now(timezone.utc).isoformat()

def initialize(conn):
    conn.executescript(SCHEMA)
    conn.commit()

def classify_risk(operation: str, impact: dict | None = None) -> str:
    op = (operation or "").strip().lower()
    impact = impact if isinstance(impact, dict) else {}
    if impact.get("irreversible") or impact.get("data_loss") or impact.get("boot_or_firmware"):
        return "L3"
    if any(x in op for x in ("format", "partition", "factory_reset", "wipe", "delete_user_data",
                              "remove_os", "bootloader", "firmware_flash", "disable_security",
                              "delete_backup", "destroy_volume")):
        return "L3"
    if impact.get("elevated") or impact.get("system_wide") or impact.get("hard_to_reverse"):
        return "L2"
    if any(x in op for x in ("registry", "service", "firewall", "driver", "network_config",
                              "software_install", "software_remove", "system_update", "debloat",
                              "modify_config", "shell_write")):
        return "L2"
    if any(x in op for x in ("volume", "media", "open_app", "brightness", "screenshot",
                              "read_inventory", "read_logs", "process_list", "health_check")):
        return "L0" if op.startswith(("read_", "process_list", "health_check")) else "L1"
    return "L2"

def heartbeat(conn, *, device_id, name, platform, agent_version, inventory, capabilities=None, trust_mode="owner"):
    try: uuid.UUID(str(device_id))
    except (ValueError, TypeError): raise ValueError("invalid_device_id")
    retired = conn.execute("SELECT 1 FROM sdcp_retired_devices WHERE device_id=?", (device_id,)).fetchone()
    if retired:
        raise ValueError("device_retired_reenrollment_required")
    if not all(isinstance(x, str) and 1 <= len(x.strip()) <= 100 for x in (name, platform, agent_version)):
        raise ValueError("invalid_device_metadata")
    if trust_mode not in ("owner", "friend"): raise ValueError("invalid_trust_mode")
    if not isinstance(inventory, dict): raise ValueError("inventory_must_be_object")
    # Inventory is intentionally allowlisted and size-bounded.
    allowed = {"hostname", "os", "os_version", "architecture", "cpu_count", "memory_total_mb",
               "agent_mode", "adb_available", "python_version", "android_manufacturer",
               "android_model", "android_sdk", "connection_type", "battery_level",
               "battery_status", "battery_health", "battery_temperature_tenths_c",
               "battery_voltage_mv", "storage_total_mb", "storage_used_mb", "storage_free_mb",
               "installed_app_count"}
    clean = {k: v for k, v in inventory.items() if k in allowed and isinstance(v, (str, int, float, bool, type(None)))}
    if len(json.dumps(clean)) > 4096: raise ValueError("inventory_too_large")
    stamp = now()
    conn.execute("""INSERT INTO sdcp_devices(device_id,name,platform,agent_version,trust_mode,enrolled_at,last_seen,status)
      VALUES(?,?,?,?,?,?,?,'online') ON CONFLICT(device_id) DO UPDATE SET
      name=excluded.name,platform=excluded.platform,agent_version=excluded.agent_version,
      last_seen=excluded.last_seen,status='online'""",
      (device_id, name.strip(), platform.strip(), agent_version.strip(), trust_mode, stamp, stamp))
    # The first enrolled Android handset becomes primary by default. Later phones
    # remain secondary until the owner explicitly promotes one through the admin API.
    if platform.strip().lower() == "android":
        primary = conn.execute("SELECT device_id FROM sdcp_device_roles WHERE role='primary' LIMIT 1").fetchone()
        if not primary:
            conn.execute("INSERT OR IGNORE INTO sdcp_device_roles(device_id,role,updated_at) VALUES(?,'primary',?)",
                         (device_id, stamp))
    conn.execute("INSERT INTO sdcp_heartbeats(device_id,observed_at,inventory_json) VALUES(?,?,?)",
                 (device_id, stamp, json.dumps(clean, sort_keys=True)))
    for cap in (capabilities or []):
        if isinstance(cap, str) and 1 <= len(cap) <= 64:
            conn.execute("""INSERT INTO sdcp_capabilities(device_id,capability,mode) VALUES(?,?,'observe')
             ON CONFLICT(device_id,capability) DO UPDATE SET mode='observe'""", (device_id, cap))
    conn.execute("INSERT INTO sdcp_audit(actor,event,device_id,details_json,created_at) VALUES(?,?,?,?,?)",
                 ("device_agent", "heartbeat", device_id, json.dumps({"trust_mode": trust_mode}), stamp))
    conn.commit()
    return {"device_id": device_id, "status": "online", "last_seen": stamp, "mode": "observe_only"}

def expire_stale_devices(conn, stale_after_seconds: int = 600):
    """Mark missed-heartbeat devices offline after a 10-minute grace period."""
    if not isinstance(stale_after_seconds, int) or stale_after_seconds < 60:
        raise ValueError("invalid_stale_after_seconds")
    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=stale_after_seconds)).isoformat()
    rows = conn.execute(
        "SELECT device_id FROM sdcp_devices WHERE status='online' AND last_seen < ?",
        (cutoff,),
    ).fetchall()
    if not rows:
        return 0
    stamp = now()
    for (device_id,) in rows:
        conn.execute("UPDATE sdcp_devices SET status='offline' WHERE device_id=? AND status='online'", (device_id,))
        conn.execute(
            "INSERT INTO sdcp_audit(actor,event,device_id,details_json,created_at) VALUES(?,?,?,?,?)",
            ("system", "heartbeat_timeout", device_id,
             json.dumps({"stale_after_seconds": stale_after_seconds}), stamp),
        )
    conn.commit()
    return len(rows)


def list_devices(conn):
    expire_stale_devices(conn)
    rows = conn.execute("""SELECT d.device_id,d.name,d.platform,d.agent_version,d.trust_mode,d.last_seen,d.status,
      h.inventory_json,COALESCE(r.role,'secondary') FROM sdcp_devices d LEFT JOIN sdcp_heartbeats h
      ON h.id=(SELECT MAX(h2.id) FROM sdcp_heartbeats h2 WHERE h2.device_id=d.device_id)
      LEFT JOIN sdcp_device_roles r ON r.device_id=d.device_id
      ORDER BY CASE WHEN r.role='primary' THEN 0 ELSE 1 END,d.name""").fetchall()
    return [{"device_id":r[0],"name":r[1],"platform":r[2],"agent_version":r[3],
      "trust_mode":r[4],"last_seen":r[5],"status":r[6],"inventory":json.loads(r[7] or "{}"),
      "role":r[8],"is_primary":r[8]=="primary","execution_mode":"read_only_commands"} for r in rows]

def set_primary_device(conn, device_id):
    try: uuid.UUID(str(device_id))
    except (ValueError, TypeError): raise ValueError("invalid_device_id")
    exists = conn.execute("SELECT 1 FROM sdcp_devices WHERE device_id=?", (device_id,)).fetchone()
    if not exists: raise ValueError("device_not_enrolled")
    stamp = now()
    conn.execute("DELETE FROM sdcp_device_roles WHERE role='primary'")
    conn.execute("""INSERT INTO sdcp_device_roles(device_id,role,updated_at) VALUES(?,'primary',?)
      ON CONFLICT(device_id) DO UPDATE SET role='primary',updated_at=excluded.updated_at""", (device_id,stamp))
    conn.commit()
    return {"device_id":device_id,"role":"primary","updated_at":stamp}

def request_action(conn, *, device_id, actor, operation, summary, impact):
    exists = conn.execute("SELECT 1 FROM sdcp_devices WHERE device_id=?", (device_id,)).fetchone()
    if not exists: raise ValueError("device_not_enrolled")
    if not all(isinstance(x,str) and x.strip() for x in (actor, operation, summary)):
        raise ValueError("invalid_action_request")
    if not isinstance(impact,dict): raise ValueError("impact_must_be_object")
    risk = classify_risk(operation, impact)
    action_id = str(uuid.uuid4()); stamp = now()
    conn.execute("""INSERT INTO sdcp_actions(action_id,device_id,actor,operation,risk,summary,impact_json,status,created_at)
      VALUES(?,?,?,?,?,?,?,'pending',?)""",
      (action_id,device_id,actor,operation,risk,summary[:500],json.dumps(impact)[:4000],stamp))
    conn.execute("INSERT INTO sdcp_audit(actor,event,device_id,details_json,created_at) VALUES(?,?,?,?,?)",
      (actor,"action_proposed",device_id,json.dumps({"action_id":action_id,"operation":operation,"risk":risk}),stamp))
    conn.commit()
    return {"action_id":action_id,"risk":risk,"status":"pending","execution":"not_available_in_v0_1"}

def list_actions(conn, status="pending"):
    rows=conn.execute("SELECT action_id,device_id,actor,operation,risk,summary,impact_json,status,created_at FROM sdcp_actions WHERE status=? ORDER BY created_at DESC LIMIT 100",(status,)).fetchall()
    return [{"action_id":r[0],"device_id":r[1],"actor":r[2],"operation":r[3],"risk":r[4],
      "summary":r[5],"impact":json.loads(r[6]),"status":r[7],"created_at":r[8]} for r in rows]

def decide_action(conn, action_id, decision, decision_by):
    if decision not in ("approved","rejected"): raise ValueError("invalid_decision")
    if not isinstance(decision_by,str) or not decision_by.strip(): raise ValueError("decision_by_required")
    row=conn.execute("SELECT status,risk FROM sdcp_actions WHERE action_id=?",(action_id,)).fetchone()
    if not row: raise ValueError("action_not_found")
    if row[0] != "pending": raise ValueError("action_already_decided")
    stamp=now()
    conn.execute("UPDATE sdcp_actions SET status=?,decided_at=?,decision_by=? WHERE action_id=? AND status='pending'",
      (decision,stamp,decision_by.strip()[:80],action_id))
    conn.execute("INSERT INTO sdcp_audit(actor,event,details_json,created_at) VALUES(?,?,?,?)",
      (decision_by,"action_decided",json.dumps({"action_id":action_id,"decision":decision,"risk":row[1]}),stamp))
    conn.commit()
    # Approval is only a recorded decision. No command execution in v0.1.
    return {"action_id":action_id,"status":decision,"execution":"not_available_in_v0_1"}

def close_session(conn, device_id, *, revoke_token=False, token_hash=None):
    row=conn.execute("SELECT 1 FROM sdcp_devices WHERE device_id=?",(device_id,)).fetchone()
    if not row: raise ValueError("device_not_enrolled")
    conn.execute("UPDATE sdcp_devices SET status='offline' WHERE device_id=?",(device_id,))
    if revoke_token and token_hash:
        conn.execute("UPDATE device_tokens SET revoked=1 WHERE token_hash=?",(token_hash,))
    stamp=now()
    conn.execute("INSERT INTO sdcp_audit(actor,event,device_id,details_json,created_at) VALUES(?,?,?,?,?)",
      ("device_agent","session_closed",device_id,json.dumps({"credential_revoked":bool(revoke_token)}),stamp))
    conn.commit()
    return {"device_id":device_id,"status":"offline","credential_revoked":bool(revoke_token)}
