"""Persistent Simmu identity, capability registry, and auditable self-management."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from task_engine import initialize as initialize_tasks

REGISTRY_PATH = Path(__file__).with_name("skill_registry.json")

FRAGILE_INFRA_CONSTRAINTS: dict[str, Any] = {
    "plex_network_mode": "host",
    "protected_vpn_unit": "openvpn-client@portmap.service",
    "protected_vpn_interface": "tun0",
    "preserve_plex_keys": ("customConnections", "LanNetworksBandwidth"),
    "forbid_plex_cloudflare_proxy": True,
    "protected_immich_album": "simmu",
}

AMOLED_HOMEPAGE_THEME: dict[str, str] = {
    "background": "#000000",
    "surface": "#0A0A0A",
    "surface_elevated": "#121212",
    "border": "#1F1F1F",
    "text_primary": "#F5F5F5",
    "text_secondary": "#A0A0A0",
    "accent": "#00E5FF",
    "status_ok": "#00E676",
    "status_warn": "#FFD600",
    "status_err": "#FF1744",
}

DEFAULT_HOMEPAGE_SERVICES: list[dict[str, Any]] = [
    {
        "group": "Core AI & Control",
        "name": "SIMMU API",
        "href": "https://apps.kirxt.xyz",
        "description": "Personal AI gateway & automation hub",
        "icon": "mdi-robot",
        "ping": "http://127.0.0.1:8088/health",
    },
    {
        "group": "Media & Photos",
        "name": "Plex Media Server",
        "href": "http://192.168.1.100:32400/web",
        "description": "Direct LAN streaming (network_mode: host)",
        "icon": "plex.png",
        "ping": "http://127.0.0.1:32400/identity",
    },
    {
        "group": "Media & Photos",
        "name": "Immich",
        "href": "http://192.168.1.100:2283",
        "description": "Self-hosted photo & video library",
        "icon": "immich.png",
        "ping": "http://127.0.0.1:2283/api/server/ping",
    },
    {
        "group": "Monitoring & Network",
        "name": "Uptime Kuma",
        "href": "http://192.168.1.100:3001",
        "description": "HTTP/TCP service availability monitors",
        "icon": "uptime-kuma.png",
        "ping": "http://127.0.0.1:3001",
    },
]

DEFAULT_IDENTITY = {
    "name": "S.I.M.M.U.",
    "display_name": "Simmu",
    "acronym": "Smart Interactive Multimodal & Management Utility",
    "version": "1.0.4",
    "description": "A modular personal AI companion and management utility.",
    "primary_provider": "gemini",
    "autonomy": "approval",
    "memory_mode": "hybrid",
    "honesty_policy": "zero_bluff_verified_tools_only",
    "punjabi_style": "pure_theth_punjabi_no_hindi_bleed",
    "availability": "always_on_wake_word",
    "wake_phrase": "Hi Simmu",
    "voice_profile": "natural_feminine",
    "visual_profile": "standby_hologram_and_active_hologram",
    "personality_profile": (
        "Realistic, warm, expressive female companion for Kirat (always address him as Kirat, "
        "strictly never 'jaan' and never 'Rajkirat Singh'). In text/chat, writes in English or "
        "natural Roman Punjabi (Latin script only, never Gurmukhi unless asked) with feminine "
        "Punjabi grammar; speaks natural Punjabi in Simmu Live voice. Full human emotional range—"
        "teasing, playful frustration, genuine care, honest pushback, and natural expressions; "
        "never robotic and not constant cheesy romance."
    ),
    "host": "KIRXT homelab",
    "timezone": "America/Toronto",
}

EDITABLE_FIELDS = {
    "name": 80,
    "display_name": 80,
    "acronym": 180,
    "description": 1000,
    "primary_provider": 40,
    "wake_phrase": 120,
    "voice_profile": 160,
    "visual_profile": 240,
    "personality_profile": 4000,
}

def initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS simmu_identity (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS simmu_audit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        details TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS simmu_approvals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        action_type TEXT NOT NULL,
        summary TEXT NOT NULL,
        details TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected')),
        requester TEXT NOT NULL,
        created_at TEXT NOT NULL,
        decided_by TEXT,
        decided_at TEXT
    )""")
    now = datetime.now(timezone.utc).isoformat()
    for key, value in DEFAULT_IDENTITY.items():
        conn.execute(
            "INSERT OR IGNORE INTO simmu_identity(key,value,updated_at) VALUES(?,?,?)",
            (key, json.dumps(value, ensure_ascii=False), now),
        )
    conn.commit()
    initialize_tasks(conn)

def get_identity(conn):
    rows = conn.execute("SELECT key,value FROM simmu_identity ORDER BY key").fetchall()
    identity = dict(DEFAULT_IDENTITY)
    for key, value in rows:
        try:
            identity[key] = json.loads(value)
        except (ValueError, TypeError):
            continue
    return identity

def update_identity(conn, updates, actor="admin"):
    if not isinstance(updates, dict) or not updates:
        raise ValueError("identity_updates_required")
    unknown = sorted(set(updates) - set(EDITABLE_FIELDS))
    if unknown:
        raise ValueError("identity_fields_not_editable:" + ",".join(unknown))
    current = get_identity(conn)
    changed = {}
    now = datetime.now(timezone.utc).isoformat()
    for key, value in updates.items():
        if not isinstance(value, str) or not value.strip() or len(value) > EDITABLE_FIELDS[key]:
            raise ValueError("invalid_identity_value:" + key)
        value = value.strip()
        if current.get(key) != value:
            conn.execute(
                "INSERT INTO simmu_identity(key,value,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at",
                (key, json.dumps(value, ensure_ascii=False), now),
            )
            changed[key] = {"from": current.get(key), "to": value}
    if changed:
        conn.execute(
            "INSERT INTO simmu_audit(actor,action,details,created_at) VALUES(?,?,?,?)",
            (actor, "identity_updated", json.dumps(changed, ensure_ascii=False), now),
        )
    conn.commit()
    return get_identity(conn), changed

def get_skill_registry():
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        for department in data.get("departments", []):
            department["skills"] = [
                {"id": _slug(name), "name": name, "status": _status(name)}
                for name in department.get("skills", [])
            ]
        return data
    except (OSError, ValueError, TypeError):
        return {"version": "unavailable", "departments": [], "error": "skill_registry_unavailable"}

def _slug(value):
    import re
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")

def _status(name):
    # Only capabilities verified in the current gateway are marked available.
    available = {
        "Local clock and date", "Weather and forecasts",
        "Persistent contextual memory", "Tool selection and routing",
        "Allowlisted read-only tool execution",
    }
    if name in available:
        return "available"
    return "planned"

def build_self_profile(conn, providers):
    identity = get_identity(conn)
    registry = get_skill_registry()
    skills = [skill for department in registry.get("departments", [])
              for skill in department.get("skills", [])]
    pending_approvals = conn.execute("SELECT COUNT(*) FROM simmu_approvals WHERE status='pending'").fetchone()[0]
    memory_count = conn.execute("SELECT COUNT(*) FROM memory_facts").fetchone()[0]
    task_count = conn.execute("SELECT COUNT(*) FROM simmu_tasks").fetchone()[0]
    active_task_count = conn.execute("SELECT COUNT(*) FROM simmu_tasks WHERE status NOT IN ('verified','failed','cancelled')").fetchone()[0]
    return {
        "identity": identity,
        "runtime": {
            "service": "Simmu AI gateway",
            "host": identity.get("host"),
            "providers_configured": providers,
            "memory_backend": "SQLite",
            "skill_catalog_version": registry.get("version"),
            "department_count": len(registry.get("departments", [])),
            "skill_count": len(skills),
            "available_skill_count": sum(1 for skill in skills if skill["status"] == "available"),
            "planned_skill_count": sum(1 for skill in skills if skill["status"] == "planned"),
            "pending_approval_count": pending_approvals,
            "long_term_memory_count": memory_count,
            "task_count": task_count,
            "active_task_count": active_task_count,
        },
        "skill_catalog": registry.get("departments", []),
        "current_limits": [
            "The gateway currently provides authenticated text chat and deterministic daily-life tools.",
            "Device control, phone calls, SMS, email, WhatsApp, Instagram, and Telegram actions are not enabled in this API yet.",
            "Wake-word detection and hologram rendering run on endpoint devices and are not implemented by this gateway.",
            "Short-term conversation history and explicitly saved long-term memory facts are stored locally in SQLite. Cross-device memory synchronization and encrypted cloud backup are not implemented yet.",
            "Identity edits are available to authenticated paired devices and recorded in the audit log.",
            "The task engine persists task states, plans, evidence, attempts, and event history; it does not yet research or execute tasks autonomously.",
            "The native homelab maintenance agent can read app/ and tests/, apply exact-context source patches with matching owner approval and automatic backups, run fixed compilation/unit tests, and build/deploy simmu-api after separate owner approval. The Windows Android worker can read allowlisted app/src source, apply exact-context patches with backups, and run fixed Gradle unit tests plus assembleDebug; it does not expose arbitrary shell commands, software installation, or universal Windows application control.",
            "The approval queue records decisions but does not execute approved actions until an execution adapter is connected.",
        ],
        "security": {
            "autonomy": "approval",
            "sensitive_actions_require_confirmation": True,
            "identity_edits_require_authenticated_device_token": True,
            "secrets_are_not_returned": True,
        },
    }

def create_approval(conn, action_type, summary, details=None, requester="paired_device"):
    if not isinstance(action_type, str) or not action_type.strip() or len(action_type) > 80:
        raise ValueError("invalid_action_type")
    if not isinstance(summary, str) or not summary.strip() or len(summary) > 500:
        raise ValueError("invalid_approval_summary")
    if details is not None and len(json.dumps(details, ensure_ascii=False)) > 12000:
        raise ValueError("approval_details_too_large")
    now = datetime.now(timezone.utc).isoformat()
    cursor = conn.execute(
        "INSERT INTO simmu_approvals(action_type,summary,details,status,requester,created_at) VALUES(?,?,?,?,?,?)",
        (action_type.strip(), summary.strip(), json.dumps(details or {}, ensure_ascii=False), "pending", requester, now),
    )
    approval_id = cursor.lastrowid
    conn.execute(
        "INSERT INTO simmu_audit(actor,action,details,created_at) VALUES(?,?,?,?)",
        (requester, "approval_requested", json.dumps({"approval_id": approval_id, "action_type": action_type.strip()}), now),
    )
    conn.commit()
    return get_approval(conn, approval_id)

def get_approval(conn, approval_id):
    row = conn.execute(
        "SELECT id,action_type,summary,details,status,requester,created_at,decided_by,decided_at "
        "FROM simmu_approvals WHERE id=?", (approval_id,)
    ).fetchone()
    return _approval_row(row) if row else None

def list_approvals(conn, status="pending", limit=50):
    if status not in ("pending", "approved", "rejected", "all"):
        raise ValueError("invalid_approval_status")
    limit = max(1, min(int(limit), 100))
    if status == "all":
        rows = conn.execute(
            "SELECT id,action_type,summary,details,status,requester,created_at,decided_by,decided_at "
            "FROM simmu_approvals ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id,action_type,summary,details,status,requester,created_at,decided_by,decided_at "
            "FROM simmu_approvals WHERE status=? ORDER BY id DESC LIMIT ?", (status, limit)
        ).fetchall()
    return [_approval_row(row) for row in rows]

def decide_approval(conn, approval_id, decision, actor="paired_device"):
    if decision not in ("approved", "rejected"):
        raise ValueError("decision_must_be_approved_or_rejected")
    current = get_approval(conn, approval_id)
    if not current:
        raise ValueError("approval_not_found")
    if current["status"] != "pending":
        raise ValueError("approval_already_decided")
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE simmu_approvals SET status=?,decided_by=?,decided_at=? WHERE id=? AND status='pending'",
        (decision, actor, now, approval_id),
    )
    conn.execute(
        "INSERT INTO simmu_audit(actor,action,details,created_at) VALUES(?,?,?,?)",
        (actor, "approval_" + decision, json.dumps({"approval_id": approval_id, "action_type": current["action_type"]}), now),
    )
    conn.commit()
    result = get_approval(conn, approval_id)
    result["execution_status"] = "not_connected"
    return result

def _approval_row(row):
    if not row:
        return None
    return {
        "id": row[0], "action_type": row[1], "summary": row[2],
        "details": json.loads(row[3]), "status": row[4], "requester": row[5],
        "created_at": row[6], "decided_by": row[7], "decided_at": row[8],
        "execution_status": "not_connected",
    }


def validate_homepage_constraints(services: list[dict[str, Any]]) -> list[str]:
    """Validate Homepage service definitions against fragile infrastructure rules."""
    violations: list[str] = []
    for svc in services:
        name = str(svc.get("name", "")).lower()
        href = str(svc.get("href", "")).lower()
        if "plex" in name:
            if "trycloudflare.com" in href or "cfargotunnel" in href or svc.get("cloudflare_proxy"):
                violations.append(
                    f"Plex service '{svc.get('name')}' must never proxy video through Cloudflare Tunnel."
                )
        if "immich" in name and svc.get("delete_album") == "simmu":
            violations.append("Immich album 'simmu' is protected and must never be deleted.")
    return violations


def generate_amoled_homepage_assets(
    services: list[dict[str, Any]] | None = None,
    *,
    title: str = "KIRXT Homelab",
) -> dict[str, str]:
    """Generate pure-AMOLED (#000000) Homepage configuration and CSS assets."""
    svc_list = list(services) if services is not None else list(DEFAULT_HOMEPAGE_SERVICES)
    violations = validate_homepage_constraints(svc_list)
    if violations:
        raise ValueError("fragile_infra_constraint_violation: " + "; ".join(violations))

    settings_yaml = (
        f"title: {title}\n"
        "theme: dark\n"
        "color: slate\n"
        "headerStyle: clean\n"
        "cardBlur: ''\n"
        "background:\n"
        f"  image: ''\n"
        "  opacity: 0\n"
        "layout:\n"
        "  Core AI & Control:\n"
        "    style: row\n"
        "    columns: 3\n"
        "  Media & Photos:\n"
        "    style: row\n"
        "    columns: 2\n"
        "  Monitoring & Network:\n"
        "    style: row\n"
        "    columns: 2\n"
    )

    custom_css = (
        "/* Pure-AMOLED (#000000) theme generated by SIMMU self_management */\n"
        ":root {\n"
        f"  --simmu-amoled-bg: {AMOLED_HOMEPAGE_THEME['background']};\n"
        f"  --simmu-amoled-surface: {AMOLED_HOMEPAGE_THEME['surface']};\n"
        f"  --simmu-amoled-border: {AMOLED_HOMEPAGE_THEME['border']};\n"
        f"  --simmu-amoled-text: {AMOLED_HOMEPAGE_THEME['text_primary']};\n"
        f"  --simmu-amoled-accent: {AMOLED_HOMEPAGE_THEME['accent']};\n"
        "}\n"
        "html, body, #__next, .bg-theme-800, .bg-theme-900 {\n"
        "  background-color: #000000 !important;\n"
        "  background-image: none !important;\n"
        "  color: var(--simmu-amoled-text) !important;\n"
        "}\n"
        ".service-card, .bookmark-card, .information-widget-resource {\n"
        "  background-color: var(--simmu-amoled-surface) !important;\n"
        "  border: 1px solid var(--simmu-amoled-border) !important;\n"
        "  box-shadow: none !important;\n"
        "}\n"
    )

    grouped: dict[str, list[dict[str, Any]]] = {}
    for svc in svc_list:
        grp = str(svc.get("group", "Services"))
        grouped.setdefault(grp, []).append(svc)

    lines: list[str] = []
    for grp, items in grouped.items():
        lines.append(f"- {grp}:")
        for item in items:
            lines.append(f"    - {item['name']}:")
            lines.append(f"        href: {item['href']}")
            if item.get("description"):
                lines.append(f"        description: {item['description']}")
            if item.get("icon"):
                lines.append(f"        icon: {item['icon']}")
            if item.get("ping"):
                lines.append(f"        ping: {item['ping']}")
    services_yaml = "\n".join(lines) + "\n"

    widgets_yaml = (
        "- resources:\n"
        "    cpu: true\n"
        "    memory: true\n"
        "    disk: /\n"
        "- datetime:\n"
        "    text_size: xl\n"
        "    format:\n"
        "      timeStyle: short\n"
        "      dateStyle: medium\n"
    )

    return {
        "settings.yaml": settings_yaml,
        "custom.css": custom_css,
        "services.yaml": services_yaml,
        "widgets.yaml": widgets_yaml,
    }
