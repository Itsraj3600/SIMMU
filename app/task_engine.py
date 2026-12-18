"""Persistent task lifecycle for Simmu. Planning and state tracking only; no shell execution."""
from __future__ import annotations
import json
from datetime import datetime, timezone

STATUSES = {"queued", "researching", "planning", "awaiting_approval", "executing", "testing", "troubleshooting", "verified", "failed", "cancelled"}
TERMINAL = {"verified", "failed", "cancelled"}
TRANSITIONS = {
    "queued": {"researching", "planning", "awaiting_approval", "cancelled"},
    "researching": {"planning", "troubleshooting", "failed", "cancelled"},
    "planning": {"awaiting_approval", "executing", "troubleshooting", "failed", "cancelled"},
    "awaiting_approval": {"planning", "executing", "cancelled"},
    "executing": {"testing", "troubleshooting", "failed", "cancelled"},
    "testing": {"verified", "troubleshooting", "failed", "cancelled"},
    "troubleshooting": {"researching", "planning", "executing", "testing", "failed", "cancelled"},
    "verified": set(), "failed": set(), "cancelled": set(),
}

def _now():
    return datetime.now(timezone.utc).isoformat()

def initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS simmu_tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        objective TEXT NOT NULL,
        status TEXT NOT NULL,
        plan_json TEXT NOT NULL DEFAULT '[]',
        evidence_json TEXT NOT NULL DEFAULT '[]',
        attempts INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        completed_at TEXT
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS simmu_task_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id INTEGER NOT NULL,
        event_type TEXT NOT NULL,
        from_status TEXT,
        to_status TEXT,
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        FOREIGN KEY(task_id) REFERENCES simmu_tasks(id)
    )""")
    conn.commit()

def _task(row):
    return {"id": row[0], "title": row[1], "objective": row[2], "status": row[3],
            "plan": json.loads(row[4]), "evidence": json.loads(row[5]), "attempts": row[6],
            "created_at": row[7], "updated_at": row[8], "completed_at": row[9],
            "execution_enabled": False}

def get_task(conn, task_id):
    row = conn.execute("SELECT id,title,objective,status,plan_json,evidence_json,attempts,created_at,updated_at,completed_at FROM simmu_tasks WHERE id=?", (task_id,)).fetchone()
    return _task(row) if row else None

def list_tasks(conn, limit=50):
    rows = conn.execute("SELECT id,title,objective,status,plan_json,evidence_json,attempts,created_at,updated_at,completed_at FROM simmu_tasks ORDER BY id DESC LIMIT ?", (max(1,min(int(limit),100)),)).fetchall()
    return [_task(r) for r in rows]

def create_task(conn, title, objective):
    if not isinstance(title,str) or not title.strip() or len(title)>160: raise ValueError("invalid_task_title")
    if not isinstance(objective,str) or not objective.strip() or len(objective)>12000: raise ValueError("invalid_task_objective")
    now=_now()
    cur=conn.execute("INSERT INTO simmu_tasks(title,objective,status,created_at,updated_at) VALUES(?,?,?,?,?)",(title.strip(),objective.strip(),"queued",now,now))
    task_id=cur.lastrowid
    conn.execute("INSERT INTO simmu_task_events(task_id,event_type,to_status,note,created_at) VALUES(?,?,?,?,?)",(task_id,"created","queued","Task accepted; no work is claimed as completed.",now))
    conn.commit()
    return get_task(conn,task_id)

def transition_task(conn, task_id, status, note="", plan=None, evidence=None, increment_attempt=False):
    current=get_task(conn,task_id)
    if not current: raise ValueError("task_not_found")
    if status not in STATUSES: raise ValueError("invalid_task_status")
    if status not in TRANSITIONS[current["status"]]: raise ValueError("invalid_task_transition")
    if not isinstance(note,str) or len(note)>2000: raise ValueError("invalid_task_note")
    if plan is not None and (not isinstance(plan,list) or len(plan)>40 or any(not isinstance(x,str) or len(x)>500 for x in plan)): raise ValueError("invalid_task_plan")
    if evidence is not None and (not isinstance(evidence,list) or len(evidence)>80 or any(not isinstance(x,str) or len(x)>1000 for x in evidence)): raise ValueError("invalid_task_evidence")
    if status=="verified" and not evidence: raise ValueError("verification_evidence_required")
    attempts=current["attempts"] + (1 if increment_attempt else 0)
    now=_now()
    conn.execute("UPDATE simmu_tasks SET status=?,plan_json=?,evidence_json=?,attempts=?,updated_at=?,completed_at=? WHERE id=?",
        (status,json.dumps(plan if plan is not None else current["plan"],ensure_ascii=False),json.dumps(evidence if evidence is not None else current["evidence"],ensure_ascii=False),attempts,now,now if status in TERMINAL else None,task_id))
    conn.execute("INSERT INTO simmu_task_events(task_id,event_type,from_status,to_status,note,created_at) VALUES(?,?,?,?,?,?)",(task_id,"transition",current["status"],status,note.strip(),now))
    conn.commit()
    return get_task(conn,task_id)

def task_events(conn, task_id):
    if not get_task(conn,task_id): raise ValueError("task_not_found")
    rows=conn.execute("SELECT event_type,from_status,to_status,note,created_at FROM simmu_task_events WHERE task_id=? ORDER BY id",(task_id,)).fetchall()
    return [{"type":r[0],"from":r[1],"to":r[2],"note":r[3],"created_at":r[4]} for r in rows]
