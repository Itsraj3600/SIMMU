"""SQLite-backed, expiring SDCP command queue (poll + heartbeat delivery)."""
from __future__ import annotations
import json, sqlite3, uuid
import permission_sync
import sdcp_policy
from datetime import datetime, timezone, timedelta

ALLOWED = {name: set(spec["arguments"]) for name, spec in sdcp_policy.OPERATION_CATALOG.items()}

TTL_SECONDS = 45
CROSS_DEVICE_TTL_SECONDS = 300

def now():
    return datetime.now(timezone.utc)

def initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS sdcp_commands (
      command_id TEXT PRIMARY KEY, device_id TEXT NOT NULL, operation TEXT NOT NULL,
      args_json TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
      expires_at TEXT NOT NULL, claimed_at TEXT, completed_at TEXT,
      result_json TEXT, error_code TEXT,
      target_device TEXT, source_device TEXT, delivered_at TEXT,
      delivery_mode TEXT NOT NULL DEFAULT 'poll', required_level INTEGER NOT NULL DEFAULT 1
    )""")
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(sdcp_commands)").fetchall()}
    migrations = (
        ("target_device", "ALTER TABLE sdcp_commands ADD COLUMN target_device TEXT"),
        ("source_device", "ALTER TABLE sdcp_commands ADD COLUMN source_device TEXT"),
        ("delivered_at", "ALTER TABLE sdcp_commands ADD COLUMN delivered_at TEXT"),
        ("delivery_mode", "ALTER TABLE sdcp_commands ADD COLUMN delivery_mode TEXT NOT NULL DEFAULT 'poll'"),
        ("required_level", "ALTER TABLE sdcp_commands ADD COLUMN required_level INTEGER NOT NULL DEFAULT 1"),
    )
    for col, ddl in migrations:
        if col not in existing_cols:
            conn.execute(ddl)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sdcp_commands_device_status ON sdcp_commands(device_id,status,created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sdcp_commands_target_status ON sdcp_commands(target_device,status,created_at)")
    conn.commit()

def validate(operation, args):
    return sdcp_policy.validate_arguments(operation, args)

def enqueue(conn, device_id, operation, args):
    args = validate(operation, args)
    stamp = now()
    command_id = str(uuid.uuid4())
    expires = stamp + timedelta(seconds=TTL_SECONDS)
    conn.execute("""INSERT INTO sdcp_commands
      (command_id,device_id,operation,args_json,status,created_at,expires_at,delivery_mode,required_level)
      VALUES(?,?,?,?,'pending',?,?,'poll',1)""",
      (command_id,device_id,operation,json.dumps(args),stamp.isoformat(),expires.isoformat()))
    conn.commit()
    return {"command_id":command_id,"device_id":device_id,"operation":operation,
            "status":"pending","expires_at":expires.isoformat()}

def enqueue_command(
    conn,
    *,
    device_id: str,
    target_device: str,
    source_device: str,
    command: str,
    args: dict | None = None,
    ttl_seconds: int = CROSS_DEVICE_TTL_SECONDS,
    delivery_mode: str = "heartbeat",
):
    if type(ttl_seconds) is not int or not 15 <= ttl_seconds <= 600:
        raise ValueError("invalid_ttl_seconds")
    if delivery_mode not in ("heartbeat", "poll"):
        raise ValueError("invalid_delivery_mode")
    clean_args, required_level, expected_target = sdcp_policy.validate_cross_device_command(command, args)
    canonical_target = permission_sync.canonical_device_name(target_device)
    if not canonical_target:
        raise ValueError("target_device_required")
    if expected_target is not None and canonical_target != expected_target:
        raise ValueError("command_target_mismatch")
    stamp = now()
    command_id = str(uuid.uuid4())
    expires = stamp + timedelta(seconds=ttl_seconds)
    conn.execute(
        """INSERT INTO sdcp_commands
           (command_id, device_id, operation, args_json, status, created_at, expires_at,
            target_device, source_device, delivery_mode, required_level)
           VALUES(?,?,?,?,'pending',?,?,?,?,?,?)""",
        (
            command_id,
            device_id,
            command.strip(),
            json.dumps(clean_args, ensure_ascii=False),
            stamp.isoformat(),
            expires.isoformat(),
            canonical_target,
            source_device,
            delivery_mode,
            required_level,
        ),
    )
    conn.commit()
    return {
        "command_id": command_id,
        "device_id": device_id,
        "target_device": canonical_target,
        "source_device": source_device,
        "command": command.strip(),
        "operation": command.strip(),
        "args": clean_args,
        "required_level": required_level,
        "status": "pending",
        "created_at": stamp.isoformat(),
        "expires_at": expires.isoformat(),
    }

def deliver_pending_for_heartbeat(conn, device_id: str, device_name: str, limit: int = 20) -> list[dict]:
    """Return unexpired pending heartbeat-queued commands for this device and mark them delivered."""
    stamp = now()
    stamp_iso = stamp.isoformat()
    canonical_target = permission_sync.canonical_device_name(device_name)
    conn.execute(
        """UPDATE sdcp_commands SET status='expired'
           WHERE status='pending' AND expires_at<=?
             AND (device_id=? OR lower(COALESCE(target_device,''))=lower(?))""",
        (stamp_iso, device_id, canonical_target),
    )
    rows = conn.execute(
        """SELECT command_id, operation, args_json, source_device, target_device,
                  created_at, expires_at, required_level
           FROM sdcp_commands
           WHERE status='pending' AND delivery_mode='heartbeat' AND expires_at>?
             AND (device_id=? OR lower(COALESCE(target_device,''))=lower(?))
           ORDER BY created_at ASC LIMIT ?""",
        (stamp_iso, device_id, canonical_target, max(1, min(int(limit), 50))),
    ).fetchall()
    delivered = []
    for row in rows:
        changed = conn.execute(
            """UPDATE sdcp_commands
               SET status='delivered', delivered_at=?, claimed_at=COALESCE(claimed_at, ?), device_id=?
               WHERE command_id=? AND status='pending'""",
            (stamp_iso, stamp_iso, device_id, row[0]),
        ).rowcount
        if changed:
            delivered.append({
                "command_id": row[0],
                "command": row[1],
                "operation": row[1],
                "args": json.loads(row[2]),
                "source_device": row[3],
                "target_device": row[4] or canonical_target,
                "status": "delivered",
                "created_at": row[5],
                "delivered_at": stamp_iso,
                "expires_at": row[6],
                "required_level": row[7],
            })
    conn.commit()
    return delivered

def claim_next(conn, device_id, device_name: str | None = None):
    stamp = now()
    canonical_target = permission_sync.canonical_device_name(device_name) if device_name else ""
    if canonical_target:
        conn.execute(
            """UPDATE sdcp_commands SET status='expired'
               WHERE status='pending' AND expires_at<?
                 AND (device_id=? OR lower(COALESCE(target_device,''))=lower(?))""",
            (stamp.isoformat(), device_id, canonical_target),
        )
        row = conn.execute(
            """SELECT command_id,operation,args_json,expires_at,source_device,target_device FROM sdcp_commands
               WHERE status='pending' AND expires_at>?
                 AND (device_id=? OR lower(COALESCE(target_device,''))=lower(?))
               ORDER BY created_at LIMIT 1""",
            (stamp.isoformat(), device_id, canonical_target),
        ).fetchone()
    else:
        conn.execute("UPDATE sdcp_commands SET status='expired' WHERE device_id=? AND status='pending' AND expires_at<?",
                     (device_id,stamp.isoformat()))
        row = conn.execute("""SELECT command_id,operation,args_json,expires_at,source_device,target_device FROM sdcp_commands
          WHERE device_id=? AND status='pending' AND expires_at>? ORDER BY created_at LIMIT 1""",
          (device_id,stamp.isoformat())).fetchone()
    if not row:
        conn.commit()
        return None
    changed = conn.execute("""UPDATE sdcp_commands SET status='claimed',claimed_at=?,device_id=?
      WHERE command_id=? AND status='pending'""",(stamp.isoformat(),device_id,row[0])).rowcount
    conn.commit()
    if not changed:
        return None
    item = {"command_id":row[0],"operation":row[1],"command":row[1],"args":json.loads(row[2]),"expires_at":row[3]}
    if row[4]:
        item["source_device"] = row[4]
    if row[5]:
        item["target_device"] = row[5]
    return item

def complete(conn, device_id, command_id, result=None, error_code=None, *, device_name: str | None = None):
    if (result is None) == (error_code is None):
        raise ValueError("invalid_command_result")
    encoded = json.dumps(result,ensure_ascii=False) if result is not None else None
    if encoded and len(encoded.encode("utf-8")) > 70000:
        raise ValueError("result_too_large")
    row = conn.execute(
        "SELECT status,result_json,error_code,device_id,target_device FROM sdcp_commands WHERE command_id=?",
        (command_id,),
    ).fetchone()
    if not row:
        raise ValueError("command_not_claimed")
    matches_device = bool(device_id and row[3] == device_id)
    if not matches_device and device_name and row[4]:
        matches_device = permission_sync.canonical_device_name(device_name) == permission_sync.canonical_device_name(row[4])
    if not matches_device:
        raise ValueError("command_not_claimed")
    final_status = "failed" if error_code else "completed"
    if row[0] in ("completed", "failed"):
        # Compare JSON values, not key serialization order, after a lost HTTP response.
        stored_result = json.loads(row[1]) if row[1] is not None else None
        if row[0] == final_status and stored_result == result and row[2] == error_code:
            return {"command_id":command_id,"status":row[0],"already_completed":True}
        raise ValueError("command_already_completed")
    if row[0] not in ("claimed", "delivered"):
        raise ValueError("command_not_claimed")
    # A command is claimable/deliverable only while unexpired. Once claimed or delivered,
    # let its agent deliver the result after expiry so temporary network loss cannot discard it.
    conn.execute("""UPDATE sdcp_commands SET status=?,completed_at=?,result_json=?,error_code=?
      WHERE command_id=? AND status IN ('claimed','delivered')""",
      (final_status,now().isoformat(),encoded,error_code,command_id))
    conn.commit()
    return {"command_id":command_id,"status":final_status}

def get_command(conn, command_id: str) -> dict | None:
    row = conn.execute(
        """SELECT command_id, device_id, operation, args_json, status, created_at,
                  expires_at, claimed_at, delivered_at, completed_at, result_json,
                  error_code, target_device, source_device, required_level
           FROM sdcp_commands WHERE command_id=?""",
        (command_id,),
    ).fetchone()
    if not row:
        return None
    return {
        "command_id": row[0],
        "device_id": row[1],
        "command": row[2],
        "operation": row[2],
        "args": json.loads(row[3]),
        "status": row[4],
        "created_at": row[5],
        "expires_at": row[6],
        "claimed_at": row[7],
        "delivered_at": row[8],
        "completed_at": row[9],
        "result": json.loads(row[10]) if row[10] else None,
        "error_code": row[11],
        "target_device": row[12],
        "source_device": row[13],
        "required_level": row[14],
    }

def list_commands(conn, *, target_device: str | None = None, status: str | None = None, limit: int = 50) -> list[dict]:
    stamp_iso = now().isoformat()
    conn.execute("UPDATE sdcp_commands SET status='expired' WHERE status='pending' AND expires_at<=?", (stamp_iso,))
    conn.commit()
    clauses = []
    params = []
    if target_device:
        canon = permission_sync.canonical_device_name(target_device)
        clauses.append("(device_id=? OR lower(COALESCE(target_device,''))=lower(?))")
        params.extend([target_device, canon])
    if status:
        clauses.append("status=?")
        params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(max(1, min(int(limit), 100)))
    rows = conn.execute(
        f"""SELECT command_id, device_id, operation, args_json, status, created_at,
                   expires_at, claimed_at, delivered_at, completed_at, result_json,
                   error_code, target_device, source_device, required_level
            FROM sdcp_commands{where} ORDER BY created_at DESC LIMIT ?""",
        tuple(params),
    ).fetchall()
    return [
        {
            "command_id": r[0],
            "device_id": r[1],
            "command": r[2],
            "operation": r[2],
            "args": json.loads(r[3]),
            "status": r[4],
            "created_at": r[5],
            "expires_at": r[6],
            "claimed_at": r[7],
            "delivered_at": r[8],
            "completed_at": r[9],
            "result": json.loads(r[10]) if r[10] else None,
            "error_code": r[11],
            "target_device": r[12],
            "source_device": r[13],
            "required_level": r[14],
        }
        for r in rows
    ]
