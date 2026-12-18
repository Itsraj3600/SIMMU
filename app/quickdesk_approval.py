"""Task-bound approval state machine for narrow QuickDesk actions."""
import hashlib
import json
import secrets
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse

DEVICE_ID = "15581b11-aa10-47f9-a91c-efddb774bda5"
ALLOWED_DEVICE_IDS = frozenset({"daa3ff1e-a69d-4ee0-bd21-9911f7f95ed6", DEVICE_ID})
ACTIONS = {
    "open_application": ("apps.launch",),
    "open_website": ("apps.launch", "browser.control"),
    "search_youtube": ("apps.launch", "browser.control"),
    "play_media": ("browser.control",),
    "pause_media": ("browser.control",),
    "manage_browser_tabs": ("apps.launch", "browser.control"),
    "click_approved_element": ("remote.input",),
    "type_approved_text": ("remote.input",),
}

def _now():
    return datetime.now(timezone.utc)

def _iso(value):
    return value.astimezone(timezone.utc).isoformat()

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def _hash(action, args):
    return hashlib.sha256(_canonical({"action": action, "args": args}).encode()).hexdigest()

def _string(v, n):
    if not isinstance(v, str) or not v.strip() or len(v) > n or any(ord(c) < 32 for c in v):
        raise ValueError("invalid_action_arguments")
    return v.strip()

def validate_action(action, args):
    if action not in ACTIONS or not isinstance(args, dict):
        raise ValueError("quickdesk_action_not_allowed")
    if action == "open_application":
        if set(args) != {"application"} or args["application"] not in {"chrome", "notepad", "calculator"}:
            raise ValueError("application_not_allowed")
        return {"application": args["application"]}
    if action == "open_website":
        if set(args) != {"url"}: raise ValueError("invalid_action_arguments")
        url = _string(args["url"], 300)
        p = urlparse(url)
        if p.scheme != "https" or p.hostname not in {"youtube.com", "www.youtube.com", "m.youtube.com"} or p.username or p.password or p.port:
            raise ValueError("website_not_allowed")
        return {"url": url}
    if action in {"search_youtube", "play_media"}:
        if set(args) != {"query" if action == "search_youtube" else "title"}:
            raise ValueError("invalid_action_arguments")
        k = "query" if action == "search_youtube" else "title"
        return {k: _string(args[k], 160)}
    if action == "manage_browser_tabs":
        if set(args) != {"operation"} or not isinstance(args["operation"], str) or args["operation"] not in {"new","close","next","previous"}:
            raise ValueError("invalid_tab_operation")
        return {"operation": args["operation"]}
    if action == "pause_media":
        if args: raise ValueError("invalid_action_arguments")
        return {}
    if action == "click_approved_element":
        if set(args) != {"element_text"}: raise ValueError("coordinates_not_allowed")
        return {"element_text": _string(args["element_text"], 160)}
    if set(args) != {"element_text", "text"}:
        raise ValueError("invalid_action_arguments")
    return {"element_text": _string(args["element_text"], 160), "text": _string(args["text"], 300)}

def initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS quickdesk_approvals (
      id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL, device_id TEXT NOT NULL,
      action TEXT NOT NULL, args_json TEXT NOT NULL, args_hash TEXT NOT NULL,
      state TEXT NOT NULL CHECK(state IN ('pending','approved','claimed','executing','executed','failed','expired','revoked','rejected')),
      created_at TEXT NOT NULL, expires_at TEXT NOT NULL, decided_by TEXT, decided_at TEXT,
      claim_nonce TEXT, claimed_at TEXT, finished_at TEXT, result_json TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS quickdesk_emergency (
      singleton INTEGER PRIMARY KEY CHECK(singleton=1), stopped INTEGER NOT NULL, changed_at TEXT NOT NULL, actor TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS quickdesk_audit (
      id INTEGER PRIMARY KEY AUTOINCREMENT, approval_id INTEGER, event TEXT NOT NULL,
      actor TEXT NOT NULL, detail_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
    conn.execute("INSERT OR IGNORE INTO quickdesk_emergency VALUES(1,0,?,?)", (_iso(_now()), "system"))
    conn.commit()

def _audit(conn, approval_id, event, actor, detail=None):
    conn.execute("INSERT INTO quickdesk_audit(approval_id,event,actor,detail_json,created_at) VALUES(?,?,?,?,?)",
        (approval_id, event, actor, _canonical(detail or {}), _iso(_now())))

def create(conn, task_id, action, args, ttl_seconds=300, device_id=DEVICE_ID, approval_id=None):
    clean = validate_action(action, args)
    if not isinstance(task_id, str) or not task_id or len(task_id) > 80:
        raise ValueError("task_id_required")
    if device_id not in ALLOWED_DEVICE_IDS: raise ValueError("device_not_allowed")
    if type(ttl_seconds) is not int or not 30 <= ttl_seconds <= 900:
        raise ValueError("invalid_expiry")
    now = _now()
    values=(task_id, device_id, action, _canonical(clean), _hash(action, clean), _iso(now), _iso(now+timedelta(seconds=ttl_seconds)))
    if approval_id is None:
        cur = conn.execute("INSERT INTO quickdesk_approvals(task_id,device_id,action,args_json,args_hash,state,created_at,expires_at) VALUES(?,?,?,?,?,'pending',?,?)", values)
        aid = cur.lastrowid
    else:
        if type(approval_id) is not int or approval_id <= 0: raise ValueError("invalid_approval_id")
        conn.execute("INSERT INTO quickdesk_approvals(id,task_id,device_id,action,args_json,args_hash,state,created_at,expires_at) VALUES(?,?,?,?,?,?,'pending',?,?)", (approval_id,)+values)
        aid = approval_id
    _audit(conn, aid, "requested", "simmu", {"action": action, "args_hash": _hash(action, clean), "task_id": task_id})
    conn.commit()
    return get(conn, aid)

def get(conn, approval_id):
    r = conn.execute("SELECT id,task_id,device_id,action,args_json,args_hash,state,created_at,expires_at,decided_by,decided_at,claimed_at,finished_at,result_json FROM quickdesk_approvals WHERE id=?", (approval_id,)).fetchone()
    if not r: return None
    return {"id":r[0],"task_id":r[1],"device_id":r[2],"action":r[3],"args":json.loads(r[4]),"args_hash":r[5],"state":r[6],"created_at":r[7],"expires_at":r[8],"decided_by":r[9],"decided_at":r[10],"claimed_at":r[11],"finished_at":r[12],"result":json.loads(r[13]) if r[13] else None}

def _expire(conn, approval_id):
    r=conn.execute("SELECT state,expires_at FROM quickdesk_approvals WHERE id=?",(approval_id,)).fetchone()
    if r and r[0] in {"pending","approved"} and datetime.fromisoformat(r[1]) <= _now():
        conn.execute("UPDATE quickdesk_approvals SET state='expired' WHERE id=? AND state=?",(approval_id,r[0]))
        _audit(conn,approval_id,"expired","system")
        return True
    return False

def decide(conn, approval_id, decision, actor="owner"):
    if decision not in {"approved","rejected"}: raise ValueError("invalid_decision")
    conn.execute("BEGIN IMMEDIATE")
    if _expire(conn, approval_id):
        conn.commit(); raise ValueError("approval_expired")
    r=conn.execute("SELECT state FROM quickdesk_approvals WHERE id=?",(approval_id,)).fetchone()
    if not r: conn.rollback(); raise ValueError("approval_not_found")
    if r[0] != "pending": conn.rollback(); raise ValueError("approval_not_pending")
    conn.execute("UPDATE quickdesk_approvals SET state=?,decided_by=?,decided_at=? WHERE id=? AND state='pending'",
        (decision,_string(actor,80),_iso(_now()),approval_id))
    _audit(conn,approval_id,decision,actor)
    conn.commit()
    return get(conn,approval_id)

def revoke(conn, approval_id, actor="owner"):
    conn.execute("BEGIN IMMEDIATE")
    if _expire(conn, approval_id):
        conn.commit(); raise ValueError("approval_expired")
    r=conn.execute("SELECT state FROM quickdesk_approvals WHERE id=?",(approval_id,)).fetchone()
    if not r: conn.rollback(); raise ValueError("approval_not_found")
    if r[0] not in {"pending","approved","claimed"}: conn.rollback(); raise ValueError("approval_not_revocable")
    conn.execute("UPDATE quickdesk_approvals SET state='revoked',decided_by=?,decided_at=? WHERE id=?",
        (_string(actor,80),_iso(_now()),approval_id))
    _audit(conn,approval_id,"revoked",actor)
    conn.commit()
    return get(conn,approval_id)

def emergency_stop(conn, enabled=True, actor="owner"):
    if type(enabled) is not bool: raise ValueError("invalid_emergency_stop")
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("UPDATE quickdesk_emergency SET stopped=?,changed_at=?,actor=? WHERE singleton=1",
        (int(enabled),_iso(_now()),_string(actor,80)))
    _audit(conn,None,"emergency_stop" if enabled else "emergency_stop_cleared",actor)
    conn.commit()
    return enabled

def claim(conn, approval_id, action, args, policy_check):
    clean=validate_action(action,args)
    conn.execute("BEGIN IMMEDIATE")
    if _expire(conn,approval_id):
        conn.commit(); raise ValueError("approval_expired")
    r=conn.execute("SELECT task_id,device_id,action,args_json,args_hash,state,expires_at FROM quickdesk_approvals WHERE id=?",(approval_id,)).fetchone()
    if not r: conn.rollback(); raise ValueError("approval_not_found")
    if conn.execute("SELECT stopped FROM quickdesk_emergency WHERE singleton=1").fetchone()[0]:
        conn.rollback(); raise ValueError("emergency_stop_active")
    if r[5] != "approved": conn.rollback(); raise ValueError("approval_not_executable")
    if datetime.fromisoformat(r[6]) <= _now():
        conn.execute("UPDATE quickdesk_approvals SET state='expired' WHERE id=?",(approval_id,))
        _audit(conn,approval_id,"expired","system"); conn.commit(); raise ValueError("approval_expired")
    if r[2] != action or r[3] != _canonical(clean) or r[4] != _hash(action,clean):
        conn.rollback(); raise ValueError("approval_action_mismatch")
    capability=ACTIONS[action]
    policy=policy_check(r[1],capability,action)
    if not isinstance(policy,dict) or policy.get("allowed") is not True:
        conn.rollback(); raise ValueError(str(policy.get("reason","human_override_denied")) if isinstance(policy,dict) else "human_override_denied")
    nonce=secrets.token_urlsafe(32)
    changed=conn.execute("UPDATE quickdesk_approvals SET state='claimed',claim_nonce=?,claimed_at=? WHERE id=? AND state='approved'",
        (nonce,_iso(_now()),approval_id)).rowcount
    if changed != 1: conn.rollback(); raise ValueError("approval_claim_conflict")
    _audit(conn,approval_id,"claimed","simmu",{"action":action,"args_hash":r[4]})
    conn.commit()
    return {"approval_id":approval_id,"task_id":r[0],"device_id":r[1],"action":action,"args":clean,"args_hash":r[4],"claim_nonce":nonce}

def start_execution(conn, approval_id, claim_nonce):
    conn.execute("BEGIN IMMEDIATE")
    stopped=conn.execute("SELECT stopped FROM quickdesk_emergency WHERE singleton=1").fetchone()[0]
    if stopped: conn.rollback(); raise ValueError("emergency_stop_active")
    r=conn.execute("SELECT state,claim_nonce,expires_at FROM quickdesk_approvals WHERE id=?",(approval_id,)).fetchone()
    if not r: conn.rollback(); raise ValueError("approval_not_found")
    if r[0] != "claimed" or not secrets.compare_digest(r[1] or "",str(claim_nonce or "")):
        conn.rollback(); raise ValueError("execution_claim_mismatch")
    if datetime.fromisoformat(r[2]) <= _now():
        conn.execute("UPDATE quickdesk_approvals SET state='expired' WHERE id=? AND state='claimed'",(approval_id,))
        _audit(conn,approval_id,"expired","system"); conn.commit(); raise ValueError("approval_expired")
    conn.execute("UPDATE quickdesk_approvals SET state='executing' WHERE id=? AND state='claimed'",(approval_id,))
    _audit(conn,approval_id,"execution_started","quickdesk")
    conn.commit()
    return get(conn,approval_id)

def check_execution(conn, approval_id, claim_nonce):
    stopped=conn.execute("SELECT stopped FROM quickdesk_emergency WHERE singleton=1").fetchone()[0]
    if stopped: raise ValueError("emergency_stop_active")
    r=conn.execute("SELECT state,claim_nonce,expires_at FROM quickdesk_approvals WHERE id=?",(approval_id,)).fetchone()
    if not r or r[0]!="executing" or not secrets.compare_digest(r[1] or "",str(claim_nonce or "")):
        raise ValueError("execution_claim_mismatch")
    if datetime.fromisoformat(r[2]) <= _now(): raise ValueError("approval_expired")
    return True

def verify_execution(conn, approval_id, claim_nonce, step_index=0):
    """Read-only live verification of a claimed/executing grant without mutating state."""
    if type(step_index) is not int or step_index < 0:
        raise ValueError("invalid_step_index")
    stopped=conn.execute("SELECT stopped FROM quickdesk_emergency WHERE singleton=1").fetchone()[0]
    if stopped: raise ValueError("emergency_stop_active")
    r=conn.execute("SELECT state,claim_nonce,expires_at FROM quickdesk_approvals WHERE id=?",(approval_id,)).fetchone()
    if not r: raise ValueError("approval_not_found")
    expected_state = "claimed" if step_index == 0 else "executing"
    if r[0] != expected_state or not secrets.compare_digest(r[1] or "", str(claim_nonce or "")):
        raise ValueError("execution_claim_mismatch")
    if datetime.fromisoformat(r[2]) <= _now(): raise ValueError("approval_expired")
    return True

def finish(conn, approval_id, claim_nonce, success, result=None):
    if type(success) is not bool: raise ValueError("invalid_execution_result")
    data={"ok":success,"result":result if isinstance(result,(dict,list,str,int,float,bool,type(None))) else {"type":"invalid"}}
    encoded=_canonical(data)
    if len(encoded)>4096: data={"ok":success,"result":{"truncated":True}}
    conn.execute("BEGIN IMMEDIATE")
    r=conn.execute("SELECT state,claim_nonce FROM quickdesk_approvals WHERE id=?",(approval_id,)).fetchone()
    if not r: conn.rollback(); raise ValueError("approval_not_found")
    allowed_states = ("executing",) if success else ("claimed", "executing")
    if r[0] not in allowed_states or not secrets.compare_digest(r[1] or "",str(claim_nonce or "")):
        conn.rollback(); raise ValueError("execution_claim_mismatch")
    state="executed" if success else "failed"
    conn.execute("UPDATE quickdesk_approvals SET state=?,finished_at=?,result_json=? WHERE id=? AND state=?",
        (state,_iso(_now()),_canonical(data),approval_id,r[0]))
    _audit(conn,approval_id,state,"quickdesk",{"result_ok":success,"result_hash":hashlib.sha256(_canonical(data).encode()).hexdigest()})
    conn.commit()
    return get(conn,approval_id)

def list_pending(conn, limit=50):
    limit=max(1,min(int(limit),100))
    rows=conn.execute("SELECT id FROM quickdesk_approvals WHERE state='pending' ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
    for (aid,) in rows: _expire(conn,aid)
    conn.commit()
    rows=conn.execute("SELECT id FROM quickdesk_approvals WHERE state='pending' ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
    return [get(conn,r[0]) for r in rows]
