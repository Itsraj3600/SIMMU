"""Explicit, privacy-conscious long-term memory for Simmu.

Only facts the user explicitly asks Simmu to remember are stored. Sensitive credentials
and identity numbers are rejected. Conversation history remains the short-term memory.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

SENSITIVE = re.compile(
    r"\b(password|passcode|pin code|api[ _-]?key|access token|refresh token|secret|"
    r"social insurance number|\bsin\b|credit card|cvv|ssn|security question)\b",
    re.I,
)
STOP_WORDS = {
    "about", "that", "this", "with", "from", "have", "has", "had", "the",
    "and", "for", "you", "your", "what", "when", "where", "which", "who",
    "remember", "know", "tell", "show", "please", "simmu", "my", "me", "is",
    "are", "was", "were", "do", "does", "did", "can", "could", "would",
    "how", "i", "it", "to", "on", "at", "in", "of", "or", "not", "be",
    "as", "so", "then", "there", "here", "like", "also", "just", "very",
}


def _tokens(value: str):
    """Split on Unicode boundaries while retaining Indic combining marks."""
    out, current = [], []
    for char in (value or "").lower():
        category = unicodedata.category(char)
        if category[0] in ("L", "M", "N"):
            current.append(char)
        elif current:
            token = "".join(current)
            if len(token) >= 2:
                out.append(token)
            current = []
    if current:
        token = "".join(current)
        if len(token) >= 2:
            out.append(token)
    return out


def initialize(conn):
    conn.execute(
        """CREATE TABLE IF NOT EXISTS memory_facts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL UNIQUE COLLATE NOCASE,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'explicit_user_request'
        )"""
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_memory_facts_updated ON memory_facts(updated_at DESC)"
    )
    try:
        conn.execute(
            """CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                content,
                source,
                content='memory_facts',
                content_rowid='id'
            )"""
        )
        conn.execute(
            """CREATE TRIGGER IF NOT EXISTS memories_fts_ai AFTER INSERT ON memory_facts BEGIN
                INSERT INTO memories_fts(rowid, content, source) VALUES (new.id, new.content, new.source);
            END"""
        )
        conn.execute(
            """CREATE TRIGGER IF NOT EXISTS memories_fts_ad AFTER DELETE ON memory_facts BEGIN
                INSERT INTO memories_fts(memories_fts, rowid, content, source) VALUES ('delete', old.id, old.content, old.source);
            END"""
        )
        conn.execute(
            """CREATE TRIGGER IF NOT EXISTS memories_fts_au AFTER UPDATE ON memory_facts BEGIN
                INSERT INTO memories_fts(memories_fts, rowid, content, source) VALUES ('delete', old.id, old.content, old.source);
                INSERT INTO memories_fts(rowid, content, source) VALUES (new.id, new.content, new.source);
            END"""
        )
        conn.execute("INSERT INTO memories_fts(memories_fts) VALUES('rebuild')")
    except Exception:
        pass
    conn.commit()


def _audit(conn, action: str, memory_id: int):
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO simmu_audit(actor,action,details,created_at) VALUES(?,?,?,?)",
        ("paired_device", action, '{"memory_id": %d}' % memory_id, now),
    )


def save_memory(conn, content: str):
    if not isinstance(content, str):
        raise ValueError("memory_content_must_be_text")
    content = " ".join(content.split()).strip()
    if len(content) < 3 or len(content) > 500:
        raise ValueError("memory_must_be_3_to_500_characters")
    if SENSITIVE.search(content):
        raise ValueError("sensitive_memory_not_saved")
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """INSERT INTO memory_facts(content,created_at,updated_at,source)
           VALUES(?,?,?,'explicit_user_request')
           ON CONFLICT(content) DO UPDATE SET updated_at=excluded.updated_at""",
        (content, now, now),
    )
    row = conn.execute(
        "SELECT id,content,created_at,updated_at FROM memory_facts WHERE content=?",
        (content,),
    ).fetchone()
    _audit(conn, "memory_saved", row[0])
    conn.commit()
    return _row(row)


def search_memories(conn, query: str = "", limit: int = 8):
    capped = max(1, min(int(limit), 50))
    q = (query or "").strip()
    if not q:
        rows = conn.execute(
            "SELECT id,content,created_at,updated_at FROM memory_facts ORDER BY updated_at DESC LIMIT ?",
            (capped,),
        ).fetchall()
        return [_row(row) for row in rows]
    terms = [token for token in _tokens(q) if token not in STOP_WORDS]
    if not terms:
        return []
    # Try SQLite FTS5 first for fast ranked full-text recall
    try:
        fts_query = " OR ".join(f'"{t.replace(chr(34), "")}"*' for t in terms[:8])
        fts_rows = conn.execute(
            """SELECT m.id, m.content, m.created_at, m.updated_at
               FROM memories_fts f
               JOIN memory_facts m ON m.id = f.rowid
               WHERE memories_fts MATCH ?
               ORDER BY bm25(memories_fts), m.updated_at DESC
               LIMIT ?""",
            (fts_query, capped),
        ).fetchall()
        if fts_rows:
            return [_row(r) for r in fts_rows]
    except Exception:
        pass
    rows = conn.execute(
        "SELECT id,content,created_at,updated_at FROM memory_facts ORDER BY updated_at DESC"
    ).fetchall()
    term_set = set(terms)
    scored = []
    for row in rows:
        content_terms = set(_tokens(row[1]))
        score = len(term_set & content_terms)
        if score:
            scored.append((score, row))
    scored.sort(key=lambda item: (item[0], item[1][3]), reverse=True)
    return [_row(row) for _, row in scored[:capped]]


def delete_memory_by_id(conn, memory_id: int) -> bool:
    cur = conn.execute("DELETE FROM memory_facts WHERE id = ?", (int(memory_id),))
    conn.commit()
    return cur.rowcount > 0


def update_memory_by_id(conn, memory_id: int, content: str):
    if not isinstance(content, str):
        raise ValueError("memory_content_must_be_text")
    cleaned = " ".join(content.split()).strip()
    if len(cleaned) < 3 or len(cleaned) > 500:
        raise ValueError("memory_must_be_3_to_500_characters")
    if SENSITIVE.search(cleaned):
        raise ValueError("sensitive_memory_not_saved")
    now = datetime.now(timezone.utc).isoformat()
    cur = conn.execute(
        "UPDATE memory_facts SET content = ?, updated_at = ? WHERE id = ?",
        (cleaned, now, int(memory_id)),
    )
    conn.commit()
    if cur.rowcount == 0:
        return None
    row = conn.execute(
        "SELECT id,content,created_at,updated_at FROM memory_facts WHERE id = ?",
        (int(memory_id),),
    ).fetchone()
    return _row(row) if row else None


def sync_memories(conn, incoming_facts: list[dict] | None = None) -> dict:
    """Merge incoming cross-device facts (Galaxy S24 / Simmu Desktop) into authoritative SQLite FTS5 store."""
    initialize(conn)
    applied = 0
    deleted = 0
    for item in (incoming_facts or []):
        if not isinstance(item, dict):
            continue
        if item.get("deleted"):
            mid = item.get("id")
            if mid is not None:
                if delete_memory_by_id(conn, int(mid)):
                    deleted += 1
            elif item.get("content"):
                cur = conn.execute("DELETE FROM memory_facts WHERE lower(content) = lower(?)", (str(item["content"]).strip(),))
                conn.commit()
                deleted += cur.rowcount
            continue
        content = str(item.get("content") or "").strip()
        if len(content) < 3 or len(content) > 500 or SENSITIVE.search(content):
            continue
        now = str(item.get("updated_at") or datetime.now(timezone.utc).isoformat())
        source = str(item.get("category") or item.get("source") or "cross_device_sync")[:64]
        conn.execute(
            """INSERT INTO memory_facts(content, created_at, updated_at, source)
               VALUES(?, ?, ?, ?)
               ON CONFLICT(content) DO UPDATE SET updated_at = excluded.updated_at""",
            (content, now, now, source),
        )
        applied += 1
    conn.commit()
    rows = conn.execute(
        "SELECT id, content, created_at, updated_at, source FROM memory_facts ORDER BY updated_at DESC LIMIT 200"
    ).fetchall()
    merged = [
        {"id": r[0], "content": r[1], "created_at": r[2], "updated_at": r[3], "category": r[4]}
        for r in rows
    ]
    return {"ok": True, "applied": applied, "deleted": deleted, "count": len(merged), "facts": merged}


def forget_memory(conn, exact_phrase: str):
    phrase = " ".join((exact_phrase or "").split()).strip()
    if len(phrase) < 3:
        raise ValueError("forget_phrase_too_short")
    rows = conn.execute(
        """SELECT id,content FROM memory_facts
           WHERE instr(lower(content), lower(?)) > 0""",
        (phrase,),
    ).fetchall()
    if not rows:
        return {"deleted": 0, "matches": []}
    if len(rows) > 1:
        return {"deleted": 0, "matches": [{"id": r[0], "content": r[1]} for r in rows]}
    memory_id = rows[0][0]
    conn.execute("DELETE FROM memory_facts WHERE id=?", (memory_id,))
    _audit(conn, "memory_forgotten", memory_id)
    conn.commit()
    return {"deleted": 1, "matches": [{"id": memory_id, "content": rows[0][1]}]}



def initialize_preferences(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS simmu_preferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(category, content)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_simmu_preferences_active ON simmu_preferences(active, updated_at DESC)")
    conn.commit()


def save_preference(conn, content: str, category: str = "behavior"):
    content = " ".join((content or "").split()).strip()
    if len(content) < 3 or len(content) > 1000:
        raise ValueError("preference_must_be_3_to_1000_characters")
    if SENSITIVE.search(content):
        raise ValueError("sensitive_memory_not_saved")
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """INSERT INTO simmu_preferences(category,content,active,created_at,updated_at)
           VALUES(?,?,1,?,?) ON CONFLICT(category,content)
           DO UPDATE SET active=1,updated_at=excluded.updated_at""",
        (category, content, now, now),
    )
    row = conn.execute(
        "SELECT id,category,content,created_at,updated_at FROM simmu_preferences WHERE category=? AND content=?",
        (category, content),
    ).fetchone()
    conn.commit()
    return {"id": row[0], "category": row[1], "content": row[2], "created_at": row[3], "updated_at": row[4]}


def list_preferences(conn, limit: int = 50):
    rows = conn.execute(
        "SELECT id,category,content,created_at,updated_at FROM simmu_preferences WHERE active=1 ORDER BY updated_at DESC LIMIT ?",
        (max(1, min(int(limit), 100)),),
    ).fetchall()
    return [{"id":r[0],"category":r[1],"content":r[2],"created_at":r[3],"updated_at":r[4]} for r in rows]


def parse_preference_command(message: str):
    text = (message or "").strip()
    patterns = (
        r"^(?:simmu[, ]+)?remember (?:this|that|forever)[: ,]+(.+)$",
        r"^(?:from now on|going forward),? (.+)$",
        r"^(?:always|never) (.+)$",
        r"^(?:i want you to|please) (.+)$",
    )
    for pattern in patterns:
        match = re.match(pattern, text, re.I)
        if match:
            content = match.group(1).strip()
            if len(content) >= 5:
                return content
    return None

def parse_memory_command(message: str):
    text = (message or "").strip()
    patterns = (
        ("save", r"^(?:please\s+)?remember\s+(?:that\s+)?(.+)$"),
        ("save", r"^(?:please\s+)?save\s+(?:this|that)\s+to\s+memory\s*:?\s*(.+)$"),
        ("forget", r"^(?:please\s+)?forget\s+(?:that\s+)?(.+)$"),
        ("forget", r"^(?:please\s+)?delete\s+memory\s+(?:about\s+)?(.+)$"),
    )
    for action, pattern in patterns:
        match = re.match(pattern, text, re.I)
        if match:
            return {"action": action, "content": match.group(1).strip()}
    if re.fullmatch(r"(?:please\s+)?(?:show|list)\s+(?:my\s+)?memories", text, re.I):
        return {"action": "list", "content": ""}
    match = re.fullmatch(r"(?:please\s+)?what\s+do\s+you\s+remember(?:\s+about\s+(.+))?", text, re.I)
    if match:
        query = (match.group(1) or "").strip()
        tokens = _tokens(query)
        if not any(token not in STOP_WORDS for token in tokens):
            query = ""
        return {"action": "search", "content": query}
    return None


def _row(row):
    return {"id": row[0], "content": row[1], "created_at": row[2], "updated_at": row[3]}


def deactivate_preference(conn, preference_id: int):
    now = datetime.now(timezone.utc).isoformat()
    cur = conn.execute(
        "UPDATE simmu_preferences SET active=0,updated_at=? WHERE id=? AND active=1",
        (now, int(preference_id)),
    )
    conn.commit()
    return cur.rowcount == 1
