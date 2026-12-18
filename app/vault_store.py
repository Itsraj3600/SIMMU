"""Opaque encrypted-record storage for Simmu's client-side encrypted Personal Vault.

The API stores ciphertext only. Encryption/decryption and biometric/key handling
belong on the trusted Android client; plaintext and vault keys must never reach
this service, its logs, or its language model.
"""
from __future__ import annotations

import base64
import re
import uuid
from datetime import datetime, timezone

ALGORITHM = "AES-256-GCM"
MAX_CIPHERTEXT_BYTES = 48 * 1024


def initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS vault_records (
        record_id TEXT PRIMARY KEY,
        ciphertext TEXT NOT NULL,
        nonce TEXT NOT NULL,
        algorithm TEXT NOT NULL CHECK(algorithm='AES-256-GCM'),
        key_version INTEGER NOT NULL CHECK(key_version >= 1),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_vault_records_updated ON vault_records(updated_at)")
    conn.commit()


def _b64_size(value: str, field: str, min_bytes: int, max_bytes: int) -> int:
    if not isinstance(value, str) or not value or len(value) > ((max_bytes + 2) // 3) * 4 + 4:
        raise ValueError("invalid_" + field)
    try:
        raw = base64.b64decode(value, validate=True)
    except Exception:
        raise ValueError("invalid_" + field) from None
    if len(raw) < min_bytes or len(raw) > max_bytes:
        raise ValueError("invalid_" + field)
    return len(raw)


def validate_record(payload):
    if not isinstance(payload, dict):
        raise ValueError("invalid_vault_record")
    record_id = payload.get("record_id")
    try:
        parsed = uuid.UUID(record_id)
        if str(parsed) != record_id.lower():
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise ValueError("invalid_record_id") from None
    if payload.get("algorithm") != ALGORITHM:
        raise ValueError("unsupported_vault_algorithm")
    key_version = payload.get("key_version")
    if isinstance(key_version, bool) or not isinstance(key_version, int) or not 1 <= key_version <= 100:
        raise ValueError("invalid_key_version")
    ciphertext = payload.get("ciphertext")
    _b64_size(ciphertext, "ciphertext", 17, MAX_CIPHERTEXT_BYTES)
    nonce = payload.get("nonce")
    _b64_size(nonce, "nonce", 12, 12)
    return {
        "record_id": record_id.lower(),
        "ciphertext": ciphertext,
        "nonce": nonce,
        "algorithm": ALGORITHM,
        "key_version": key_version,
    }


def put_record(conn, payload):
    item = validate_record(payload)
    now = datetime.now(timezone.utc).isoformat()
    conn.execute("""INSERT INTO vault_records
        (record_id,ciphertext,nonce,algorithm,key_version,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(record_id) DO UPDATE SET
          ciphertext=excluded.ciphertext, nonce=excluded.nonce,
          algorithm=excluded.algorithm, key_version=excluded.key_version,
          updated_at=excluded.updated_at""",
        (item["record_id"], item["ciphertext"], item["nonce"], item["algorithm"], item["key_version"], now, now))
    conn.commit()
    return {"record_id": item["record_id"], "algorithm": ALGORITHM,
            "key_version": item["key_version"], "created_or_updated": True,
            "updated_at": now}


def list_records(conn, limit=200):
    rows = conn.execute("SELECT record_id,ciphertext,nonce,algorithm,key_version,created_at,updated_at FROM vault_records ORDER BY updated_at DESC LIMIT ?",
                        (max(1, min(int(limit), 200)),)).fetchall()
    return [{"record_id": r[0], "ciphertext": r[1], "nonce": r[2],
             "algorithm": r[3], "key_version": r[4], "created_at": r[5],
             "updated_at": r[6]} for r in rows]
