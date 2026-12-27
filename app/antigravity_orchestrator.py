#!/usr/bin/env python3
"""Simmu Master Infrastructure Knowledge Base & Antigravity (KiratsPC + Homelab) Task Orchestrator."""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from typing import Any

MASTER_INFRA_KNOWLEDGE = r"""
AUTHORITATIVE INFRASTRUCTURE MAP (Kirat's Ecosystem — 100% verified):

1. HOMELAB (kirxt-homelab · LAN 10.0.0.248 · Tailscale 100.86.4.2 · Linux · 24/7):
   - Role: Simmu's always-on brain + all self-hosted Docker services.
   - Local Private AI & OnePlus Nord CE 2 Bridge: OnePlus Nord CE 2 over USB ADB (`oneplus-llm.service`, `http://host.docker.internal:11435/v1`, model `simmu-local` / `gemma-3-4b-it-Q4_K_M`) for strictly private messages and cloud-outage fallback, PLUS USB/ADB + Bluetooth HFP outbound AI calling bridge (`scripts/simmu_bt_call_bridge.py` + `app/simmu_mail.py`) for 2ndLine calls and recordings.
   - Live Composio v3 Bridge: `app/tools_composio.py` connects Composio OAuth v3 toolkits (Gmail, Calendar, Contacts, Drive, etc.) dynamically when configured.
   - Full SIMMU Git Repo & CI/CD on Homelab: `/home/kirxt/.gemini/antigravity-cli/scratch/SIMMU` (`Itsraj3600/SIMMU`) with branches `backend` and `android-app`. Android APKs are built & signed automatically by GitHub Actions (`.github/workflows/build-android.yml`) whenever a `vX.Y.Z` tag is pushed — so `kirxt-homelab` handles BOTH backend and Android feature builds without needing `KiratsPC` (only route to `kirats_pc` for Windows-only desktop/PC tasks).
   - Antigravity on Homelab: /home/kirxt/.local/bin/agy (v1.5.18), daemon antigravity-cli-daemon.service ("Kirat's Homelab"). Headless dispatch: agy -p "<prompt>" --output-format json --mode auto.
   - Docker compose stacks under /opt/homelab/compose/:
     * simmu (simmu-api at 100.86.4.2:8787 -> https://simmu.kirxt.xyz: SQLite memory, Wajo Fo MCP, Tavily, Jina, Shift Prep, Watchdog, Audit Log)
     * plex (network_mode: host, *:32400, HW transcode /dev/dri; movies at /srv/homelab-data/plex/movies, tv/media under /srv/homelab-data/plex/)
     * immich (immich_server/ml/postgres/redis — contains ~95 photos/videos in album 'simmu' for hologram project, NEVER delete)
     * nextcloud (cloud.kirxt.xyz + mariadb + redis + cron)
     * paperless (document OCR archive + postgres + redis — distinct from Stirling-PDF)
     * stirling-pdf (pdf.kirxt.xyz, 127.0.0.1:8082)
     * movie-bot + telegram-api (nightly cache cleanup cron at 00:00 America/Toronto)
     * qbittorrent, adguardhome (DNS 10.0.0.248:53), homepage (homelab.kirxt.xyz), dozzle (logs.kirxt.xyz), uptime-kuma, portainer (Tailscale Serve https://kirxt-homelab.taila2789c.ts.net:443 -> 127.0.0.1:9443), kirxt-updates, human-override.
   - Host services: openvpn-client@portmap.service (tun0 10.9.87.214 -> Itsraj3600-55539.portmap.host:55539 -> :32400), cloudflared.service, tailscaled.service, kirxt-homelab-bot.service (+ weekly Sunday 09:00 report timer), smartmontools, chrome-remote-desktop.
   - CRITICAL PLEX & HOMELAB FRAGILE RULES (NEVER BREAK):
     1) NEVER revert Plex from network_mode: host to Docker bridge.
     2) NEVER stop/disable/re-route openvpn-client@portmap.service (tun0) or make it the default gateway (split-routed; default stays on enp1s0 10.0.0.1).
     3) NEVER strip customConnections or LanNetworksBandwidth in Plex Preferences.xml (always stop Plex before editing Preferences.xml).
     4) Ignore Plex's red "Not available outside your network" badge (it probes Rogers WAN IP, while Portmap direct HTTPS works).
     5) NEVER proxy Plex video through Cloudflare Tunnel.
     6) No automated off-site backup exists yet (flag this if asked about backups).

2. KIRATS PC (Windows 11 ASUS Vivobook):
   - Role: Simmu's app builder, Android Studio/Gradle/ADB host, and Windows desktop voice client.
   - Antigravity IDE runs locally on KiratsPC.
   - Projects:
     * Simmu-Android (D:\Projects\Android-Studio\Simmu-Android — Kotlin/Compose, signed with C:\Users\Kirat\.simmu-keys\simmu-release.p12, deployed via ADB USB or wireless to Galaxy S24).
     * Simmu-PC (C:\Users\Kirat\.gemini\antigravity\scratch\Simmu-PC — local sherpa-onnx wake word, AMOLED mic orb popup, QuickDesk).
     * Other repos in D:\Projects\* and C:\Users\Kirat\Documents\GitHub\*.

3. GALAXY S24 (Android 15 / One UI):
   - Role: Simmu's mobile voice & phone-control body (offline sherpa-onnx wake word, bottom-half lock-screen sheet, Gemini Live, SimmuUiAgentService Accessibility, FoNotificationBridgeService for @hey_fo_bot + WhatsApp/Telegram direct replies, AES-256-GCM biometric Vault, Shizuku).

ROUTING & AUTONOMY RULE FOR ANTIGRAVITY ORCHESTRATION:
- Normal / read-only / inspection / listing / status tasks on HOMELAB or KIRATSPC run AUTOMATICALLY without asking Kirat for permission.
- ONLY destructive or important/high-impact actions (delete/wipe/format, restart/stop/shutdown/reboot, credential/firewall/VPN/registry mutations, or code/APK builds & deployments) require Kirat's confirmation.
- Route to HOMELAB Antigravity for: Docker containers, Plex, Immich, Nextcloud, Paperless, Stirling-PDF, AdGuard, Movie Bot, qBittorrent, Cloudflare/Tailscale/VPN, cron/backups, simmu-api backend changes, OnePlus ADB/Bluetooth scripts, AND Simmu Android app UI/features/APK builds (pushed to `android-app` + `vX.Y.Z` tag -> GitHub Actions `.github/workflows/build-android.yml`).
- Route to KIRATSPC Antigravity ONLY for: Windows-only desktop/PC tasks (Simmu-PC desktop client, Windows files/processes/registry on KiratsPC, or local Windows IDE/iOS builds).
""".strip()

AGY_TASK_PATTERN = re.compile(r"\bantigravity\b", re.IGNORECASE)

KIRATSPC_HINT_PATTERN = re.compile(
    r"\b(simmu[\s-]pc|kirats?\s*pc|my\s+pc|windows|vivobook|ios|iphone|desktop\s+client|pc\s+app)\b",
    re.IGNORECASE,
)

# Destructive or important/high-impact actions that MUST ask Kirat for confirmation.
# Everything else (normal checks, lists, counts, status, read-only queries, inspections)
# is auto-dispatched immediately without asking permission.
DESTRUCTIVE_OR_IMPORTANT_RULES = (
    (
        re.compile(r"\b(delete|remove|rm\s+-|wipe|format|erase|purge|drop\s+table|truncate|destroy|uninstall|prune|clear\s+all)\b", re.IGNORECASE),
        "destructive_or_data_loss",
    ),
    (
        re.compile(r"\b(shutdown|shut\s+down|reboot|power\s*off|restart|stop\s+(?:the\s+)?(?:container|service|plex|immich|nextcloud|vpn|homelab|docker|server)|kill\s+(?:process|service|container)|disable\s+(?:service|firewall|vpn))\b", re.IGNORECASE),
        "service_or_power_impact",
    ),
    (
        re.compile(r"\b(password|secret|api\s*key|ssh\s*key|token|firewall|ufw|iptables|chmod|chown|sudo|registry|openvpn|portmap|preferences\.xml|revoke|factory\s+reset)\b", re.IGNORECASE),
        "security_or_system_config",
    ),
    (
        re.compile(r"\b(deploy|push\s+(?:an?\s+)?update|post\s+(?:an?\s+)?update|release|build\s+(?:a|an)\s+(?:new\s+)?(?:simmu\s+)?(?:apk|update|feature|fix)|update\s+simmu|add\s+(?:a\s+|an\s+)?(?:new\s+)?feature|apt\s+upgrade|flash|migrate|install\s+)\b", re.IGNORECASE),
        "code_build_or_deployment",
    ),
)


FOLLOWUP_RETRY_PATTERN = re.compile(
    r"\b("
    r"dubara|dobara|phir\s+to|fer\s+to|again|retry|re-?pull|pull\s+(?:those|that|oh|the)\s+details?|"
    r"hje\s+nhi\s+aaya|haje\s+nahi|not\s+yet|still\s+waiting|fetch\s+(?:it|them|those)\s+again|"
    r"check\s+(?:it\s+)?again|do\s+it\s+again|try\s+again|pull\s+kr|pull\s+kar|puch\s+k\s+dss|puch\s+ke\s+dass|dekh\s+k\s+dss|dekh\s+ke\s+dass|plex\s+da\s+hi\s+puchna|(?:ohdia|uhdi|usdi|ohdi|ohna|movies?|list|size|storage).{0,35}(?:list|size|dssi|dass|dss|dekh|bata)"
    r")\b",
    re.IGNORECASE,
)

HOMELAB_OR_PC_TOPIC_PATTERN = re.compile(
    r"\b(plex|immich|nextcloud|paperless|stirling|adguard|movie\s*bot|qbittorrent|portainer|homelab|docker|containers?|kirats?\s*pc|my\s+pc|my\s+server|movies?|storage|disk\s+space)\b",
    re.IGNORECASE,
)


def is_antigravity_followup(message: str, history: list[dict] | None) -> tuple[bool, str]:
    """If the user asks to re-pull/retry details from a recent Homelab/PC task in history,
    carry forward that original request so Simmu actually executes it instead of hallucinating.
    """
    msg = (message or "").strip()
    if not msg or not FOLLOWUP_RETRY_PATTERN.search(msg):
        return False, ""
    if not isinstance(history, list) or not history:
        return False, ""
    # Look back across the last 8 messages for a recent user request about homelab/PC
    for item in reversed(history[-8:]):
        if not isinstance(item, dict) or item.get("role") != "user":
            continue
        prev = str(item.get("content") or "").strip()
        if not prev or prev == msg:
            continue
        if is_antigravity_task(prev) or HOMELAB_OR_PC_TOPIC_PATTERN.search(prev):
            combined = f"{prev}\n\n[Follow-up from Kirat]: {msg}"
            return True, combined
    return False, ""


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS antigravity_jobs (
            job_id TEXT PRIMARY KEY,
            target TEXT NOT NULL,
            title TEXT NOT NULL,
            prompt TEXT NOT NULL,
            status TEXT DEFAULT 'pending_approval',
            result_summary TEXT DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(antigravity_jobs)").fetchall()}
    if "conversation_id" not in cols:
        conn.execute("ALTER TABLE antigravity_jobs ADD COLUMN conversation_id TEXT DEFAULT ''")
    if "request_id" not in cols:
        conn.execute("ALTER TABLE antigravity_jobs ADD COLUMN request_id TEXT DEFAULT ''")
    if "progress_note" not in cols:
        conn.execute("ALTER TABLE antigravity_jobs ADD COLUMN progress_note TEXT DEFAULT ''")
    conn.commit()



EXPLICIT_AGY_PATTERN = re.compile(
    r"\b(tell\s+antigravity|ask\s+antigravity|dispatch\s+to\s+antigravity|send\s+to\s+antigravity)\b",
    re.IGNORECASE,
)

def is_explicit_antigravity_request(message: str) -> bool:
    return bool(EXPLICIT_AGY_PATTERN.search(message or ""))

def is_antigravity_task(message: str) -> bool:
    return bool(AGY_TASK_PATTERN.search(message or ""))


def requires_confirmation(message: str) -> tuple[bool, str]:
    """Return (True, reason) ONLY for destructive or important/high-impact tasks.
    Normal read-only / inspection / listing / status tasks return (False, 'safe_autonomous_task').
    """
    text = (message or "").strip()
    for pattern, reason in DESTRUCTIVE_OR_IMPORTANT_RULES:
        if pattern.search(text):
            return True, reason
    return False, "safe_autonomous_task"


def choose_target_machine(message: str) -> str:
    if KIRATSPC_HINT_PATTERN.search(message or ""):
        return "kirats_pc"
    return "homelab"


VALID_STEP_KINDS = ("analyze", "edit", "command", "test", "deploy", "ci", "info")
VALID_STEP_STATUSES = ("running", "done", "failed")


def _ensure_steps_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS antigravity_job_steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            seq INTEGER NOT NULL DEFAULT 1,
            kind TEXT NOT NULL DEFAULT 'info',
            title TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            diff_badge TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'done',
            created_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_agy_job_steps_job_seq ON antigravity_job_steps(job_id, seq, id)"
    )


def add_job_step(
    conn: sqlite3.Connection,
    job_id: str,
    kind: str,
    title: str,
    detail: str = "",
    diff_badge: str = "",
    status: str = "done",
) -> dict[str, Any]:
    _ensure_steps_table(conn)
    clean_kind = kind if kind in VALID_STEP_KINDS else "info"
    clean_status = status if status in VALID_STEP_STATUSES else "done"
    row = conn.execute(
        "SELECT COALESCE(MAX(seq), 0) FROM antigravity_job_steps WHERE job_id = ?",
        (job_id,),
    ).fetchone()
    next_seq = int(row[0] or 0) + 1
    now = time.time()
    cur = conn.execute(
        """
        INSERT INTO antigravity_job_steps(job_id, seq, kind, title, detail, diff_badge, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            job_id,
            next_seq,
            clean_kind,
            str(title or "Working…")[:200],
            str(detail or "")[:1000],
            str(diff_badge or "")[:40],
            clean_status,
            now,
        ),
    )
    conn.commit()
    return {
        "id": cur.lastrowid,
        "job_id": job_id,
        "seq": next_seq,
        "kind": clean_kind,
        "title": str(title or "Working…")[:200],
        "detail": str(detail or "")[:1000],
        "diff_badge": str(diff_badge or "")[:40],
        "status": clean_status,
        "created_at": now,
    }


def get_job_timeline(conn: sqlite3.Connection, job_id: str) -> dict[str, Any]:
    _ensure_steps_table(conn)
    job = get_job(conn, job_id)
    if not job:
        return {"ok": False, "error": "job_not_found", "job_id": job_id}
    rows = conn.execute(
        """
        SELECT id, seq, kind, title, detail, diff_badge, status, created_at
        FROM antigravity_job_steps
        WHERE job_id = ?
        ORDER BY seq ASC, id ASC
        """,
        (job_id,),
    ).fetchall()
    steps = [
        {
            "id": r[0],
            "seq": int(r[1]),
            "kind": r[2],
            "title": r[3],
            "detail": r[4] or "",
            "diff_badge": r[5] or "",
            "status": r[6],
            "created_at": float(r[7]),
        }
        for r in rows
    ]
    now = time.time()
    end_ts = job["updated_at"] if job["status"] in ("done", "failed") else now
    elapsed_sec = max(0, int(end_ts - job["created_at"]))
    done_count = sum(1 for s in steps if s["status"] == "done")
    return {
        "ok": True,
        "job_id": job_id,
        "title": job["title"],
        "status": job["status"],
        "elapsed_sec": elapsed_sec,
        "step_count": len(steps),
        "done_count": done_count,
        "steps": steps,
        "result_summary": job["result_summary"],
    }


def create_job(
    conn: sqlite3.Connection,
    target: str,
    title: str,
    prompt: str,
    status: str = "queued",
    conversation_id: str = "",
    request_id: str = "",
) -> dict[str, Any]:
    job_id = str(uuid.uuid4())
    now = time.time()
    conn.execute(
        """
        INSERT INTO antigravity_jobs (job_id, target, title, prompt, status, result_summary, created_at, updated_at, conversation_id, request_id, progress_note)
        VALUES (?, ?, ?, ?, ?, '', ?, ?, ?, ?, '')
        """,
        (job_id, target, title[:120], prompt[:6000], status, now, now, (conversation_id or "")[:120], (request_id or "")[:120]),
    )
    conn.commit()
    try:
        host_label = "kirxt-homelab" if target == "homelab" else "KiratsPC"
        add_job_step(conn, job_id, "info", f"Queued on {host_label}", detail=title[:200], status="done")
    except Exception:
        pass
    return {
        "job_id": job_id,
        "target": target,
        "title": title,
        "prompt": prompt,
        "status": status,
        "conversation_id": conversation_id or "",
        "request_id": request_id or "",
    }


def get_job(conn: sqlite3.Connection, job_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT job_id, target, title, status, result_summary, conversation_id, request_id, progress_note, created_at, updated_at
        FROM antigravity_jobs WHERE job_id = ?
        """,
        (job_id,),
    ).fetchone()
    if not row:
        return None
    return {
        "job_id": row[0],
        "target": row[1],
        "title": row[2],
        "status": row[3],
        "result_summary": row[4] or "",
        "conversation_id": row[5] or "",
        "request_id": row[6] or "",
        "progress_note": row[7] or "",
        "created_at": float(row[8]),
        "updated_at": float(row[9]),
    }


def update_job_progress(conn: sqlite3.Connection, job_id: str, note: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT request_id, target, title FROM antigravity_jobs WHERE job_id = ?", (job_id,)).fetchone()
    if not row:
        return None
    conn.execute(
        "UPDATE antigravity_jobs SET progress_note = ?, updated_at = ? WHERE job_id = ?",
        ((note or "")[:300], time.time(), job_id),
    )
    conn.commit()
    return {"job_id": job_id, "request_id": row[0] or "", "target": row[1], "title": row[2], "progress_note": (note or "")[:300]}


def claim_next_job(conn: sqlite3.Connection, target: str) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT job_id, target, title, prompt, conversation_id FROM antigravity_jobs
        WHERE target = ? AND status = 'queued'
        ORDER BY created_at ASC LIMIT 1
        """,
        (target,),
    ).fetchone()
    if not row:
        return None
    job_id, tgt, title, prompt, conv_id = row
    conn.execute(
        "UPDATE antigravity_jobs SET status = 'running', updated_at = ? WHERE job_id = ?",
        (time.time(), job_id),
    )
    conn.commit()
    return {"job_id": job_id, "target": tgt, "title": title, "prompt": prompt, "conversation_id": conv_id or ""}


_APPARMOR_WARNING_RE = re.compile(
    r"^warning:\s*--mode\s+auto\s+is\s+not\s+available:.*apparmor.*$",
    re.IGNORECASE,
)


def _strip_agy_warnings(text: str) -> str:
    """Remove noisy agy CLI startup warnings (e.g. AppArmor userns) from summaries."""
    cleaned = [
        line for line in text.splitlines()
        if not _APPARMOR_WARNING_RE.match(line.strip())
    ]
    return "\n".join(cleaned).strip()


def sanitize_result_summary(raw: str) -> str:
    """Strip raw NDJSON step_update blobs and agy AppArmor warnings from summaries."""
    text = _strip_agy_warnings((raw or "").strip())
    if not text:
        return ""
    if '"event":"step_update"' in text or '"text_delta"' in text or (text.startswith("{") and "\n{" in text):
        deltas: list[str] = []
        plain: list[str] = []
        for line in text.splitlines():
            s = line.strip()
            if not s or _APPARMOR_WARNING_RE.match(s):
                continue
            if s.startswith("{") and s.endswith("}"):
                try:
                    obj = json.loads(s)
                    td = obj.get("text_delta")
                    if isinstance(td, str) and td:
                        deltas.append(td)
                        continue
                    for k in ("result", "response", "text", "summary"):
                        v = obj.get(k)
                        if isinstance(v, str) and v.strip():
                            deltas.append(v.strip())
                            break
                    continue
                except Exception:
                    pass
            elif '"text_delta"' in s:
                m = re.search(r'"text_delta"\s*:\s*"((?:[^"\\]|\\.)*)"', s)
                if m:
                    try:
                        deltas.append(json.loads(f'"{m.group(1)}"'))
                        continue
                    except Exception:
                        pass
            if not s.startswith("{"):
                plain.append(s)
        if deltas:
            return _strip_agy_warnings("".join(deltas).strip())[:4000]
        if plain:
            return _strip_agy_warnings("\n".join(plain).strip())[:4000]
    return text[:4000]


def complete_job(conn: sqlite3.Connection, job_id: str, ok: bool, summary: str) -> dict[str, Any] | None:
    clean_summary = sanitize_result_summary(summary)
    row = conn.execute(
        "SELECT target, title, conversation_id FROM antigravity_jobs WHERE job_id = ?",
        (job_id,),
    ).fetchone()
    cur = conn.execute(
        "UPDATE antigravity_jobs SET status = ?, result_summary = ?, updated_at = ? WHERE job_id = ?",
        ("done" if ok else "failed", clean_summary[:4000], time.time(), job_id),
    )
    conn.commit()
    if cur.rowcount <= 0 or not row:
        return None
    try:
        import proactive_engine
        proactive_engine.create_task_notification(
            conn,
            title=f"Task {'Completed' if ok else 'Failed'}: {str(row[1] or 'Background Task')[:80]}",
            body=clean_summary[:1000],
            conversation_id=row[2] or "",
            category="task_complete",
        )
    except Exception:
        pass
    return {"job_id": job_id, "target": row[0], "title": row[1], "conversation_id": row[2] or ""}


def list_jobs(conn: sqlite3.Connection, limit: int = 15) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT job_id, target, title, status, result_summary, created_at, updated_at FROM antigravity_jobs ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [
        {
            "job_id": r[0], "target": r[1], "title": r[2], "status": r[3],
            "result_summary": r[4], "created_at": float(r[5]), "updated_at": float(r[6]),
        }
        for r in rows
    ]
