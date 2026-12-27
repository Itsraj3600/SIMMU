#!/usr/bin/env python3
"""Autonomous SIMMU Self-Builder workflow.

Enables Simmu to plan, implement, test, deploy, and CI-verify new features or
bugfixes across backend, homelab hardware/ADB/Bluetooth scripts, and Android app
end-to-end via headless Antigravity (`agy`) on `kirxt-homelab`.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import antigravity_orchestrator

REPO_PATH = Path(os.environ.get("SIMMU_REPO_PATH", "/home/kirxt/.gemini/antigravity-cli/scratch/SIMMU"))
COMPOSE_APP_PATH = Path(os.environ.get("SIMMU_COMPOSE_APP_PATH", "/opt/homelab/compose/simmu/app"))
GITHUB_REPO = os.environ.get("SIMMU_GITHUB_REPO", "Itsraj3600/SIMMU")
VALID_SCOPES = frozenset({"auto", "backend", "android", "hardware", "fullstack"})
MAX_CI_RETRIES = 2
CI_WATCH_TIMEOUT_SECONDS = 480  # 8 minutes
CI_POLL_INTERVAL_SECONDS = 20

_WATCHERS_LOCK = threading.Lock()
_ACTIVE_WATCHERS: dict[str, threading.Thread] = {}


def init_db(conn: sqlite3.Connection) -> None:
    """Create the self_build_plans table if it does not exist."""
    antigravity_orchestrator.init_db(conn)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS self_build_plans (
            plan_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            scope TEXT NOT NULL DEFAULT 'auto',
            feature_request TEXT NOT NULL DEFAULT '',
            summary_for_kirat TEXT NOT NULL DEFAULT '',
            technical_spec TEXT NOT NULL DEFAULT '',
            test_plan TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'planned',
            job_id TEXT NOT NULL DEFAULT '',
            conversation_id TEXT NOT NULL DEFAULT '',
            ci_retries INTEGER NOT NULL DEFAULT 0,
            completion_summary TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(self_build_plans)").fetchall()}
    if "completion_summary" not in cols:
        conn.execute("ALTER TABLE self_build_plans ADD COLUMN completion_summary TEXT NOT NULL DEFAULT ''")
    conn.commit()


def _infer_scope(feature_request: str, requested_scope: str = "auto") -> str:
    sc = (requested_scope or "auto").strip().lower()
    if sc in VALID_SCOPES and sc != "auto":
        return sc
    text = (feature_request or "").lower()
    has_android = bool(re.search(r"\b(android|apk|kotlin|compose|screen|ui|button|widget|s24|app\s+ui|notification)\b", text))
    has_hardware = bool(re.search(r"\b(adb|oneplus|bluetooth|hfp|2ndline|usb|speaker|mic|hardware|tv|chromecast)\b", text))
    has_backend = bool(re.search(r"\b(api|backend|endpoint|sqlite|mcp|tool|server\.py|agent|cron|docker|composio|email|webhook)\b", text))
    if has_android and (has_backend or has_hardware):
        return "fullstack"
    if has_android:
        return "android"
    if has_hardware:
        return "hardware"
    return "backend"


def _safe_cmd(cmd: list[str], timeout: int = 4) -> str:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        out = (res.stdout or res.stderr or "").strip()
        return out[:600]
    except Exception:
        return ""


def _discover_environment(conn: sqlite3.Connection, scope: str) -> dict[str, Any]:
    """Quick read-only discovery of SIMMU repo files, connected hardware, and active MCP tools."""
    repo_files: list[str] = []
    for base in (REPO_PATH / "app", COMPOSE_APP_PATH, Path("/app")):
        if base.exists() and base.is_dir():
            repo_files = sorted(p.name for p in base.glob("*.py"))[:40]
            break

    adb_info = ""
    bt_info = ""
    docker_info = ""
    if scope in ("hardware", "fullstack", "android", "auto"):
        adb_info = _safe_cmd(["adb", "devices"])
        bt_info = _safe_cmd(["bluetoothctl", "devices"])
    if scope in ("backend", "hardware", "fullstack", "auto"):
        docker_info = _safe_cmd(["docker", "ps", "--format", "{{.Names}}:{{.Status}}"])

    active_tools: list[str] = []
    try:
        import mcp_registry
        active_tools = [t["name"] for t in mcp_registry.get_active_llm_tools(conn)][:60]
    except Exception:
        pass

    return {
        "repo_path": str(REPO_PATH),
        "repo_files": repo_files,
        "adb_devices": adb_info or "unavailable_in_container",
        "bluetooth_devices": bt_info or "unavailable_in_container",
        "docker_services": docker_info or "unavailable_in_container",
        "active_mcp_tools_count": len(active_tools),
        "active_mcp_tools_sample": active_tools[:25],
    }


def _read_secret(conn: sqlite3.Connection, key_name: str, env_var: str = "", secret_file: str = "") -> str:
    try:
        row = conn.execute(
            "SELECT secret_value FROM simmu_integrations WHERE key_name = ?",
            (key_name,),
        ).fetchone()
        if row and (row[0] or "").strip():
            return str(row[0]).strip()
    except Exception:
        pass
    if env_var and os.environ.get(env_var, "").strip():
        return os.environ[env_var].strip()
    if secret_file and os.path.exists(secret_file):
        try:
            return Path(secret_file).read_text(encoding="utf-8").strip()
        except Exception:
            pass
    return ""


def _call_gemini_architect(
    conn: sqlite3.Connection,
    feature_request: str,
    scope: str,
    discovery: dict[str, Any],
) -> dict[str, str] | None:
    """Use Gemini as Lead Architect (gemini-2.5-pro -> gemini-2.5-flash fallback) to produce a SelfBuildPlan JSON."""
    api_key = _read_secret(conn, "gemini_api_key", "GEMINI_API_KEY", "/run/secrets/gemini_api_key")
    if not api_key:
        return None
    primary_model = os.environ.get("GEMINI_ARCHITECT_MODEL", "gemini-2.5-pro")
    fallback_model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    models_to_try = [primary_model] if primary_model == fallback_model else [primary_model, fallback_model]
    prompt = (
        "You are SIMMU's Lead Architect. Given Kirat's feature request and read-only environment discovery, "
        "return ONLY a valid JSON object with keys: title, summary_for_kirat, technical_spec, test_plan.\n"
        "- title: short 4-8 word feature title\n"
        "- summary_for_kirat: crisp 3-bullet non-technical summary for 1-tap approval\n"
        "- technical_spec: concrete file-level implementation plan for headless Antigravity (agy) on kirxt-homelab\n"
        "- test_plan: exact unit/smoke tests and CI checks to verify before deploy\n\n"
        f"Scope: {scope}\n"
        f"Feature Request: {feature_request}\n"
        f"Discovery: {json.dumps(discovery, ensure_ascii=False)[:2500]}\n"
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1200, "responseMimeType": "application/json"},
    }
    for model in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            req = Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if text.startswith("```"):
                text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
            parsed = json.loads(text)
            if isinstance(parsed, dict) and parsed.get("title") and parsed.get("technical_spec"):
                return {
                    "title": str(parsed["title"])[:120],
                    "summary_for_kirat": str(parsed.get("summary_for_kirat") or "")[:1200],
                    "technical_spec": str(parsed["technical_spec"])[:4000],
                    "test_plan": str(parsed.get("test_plan") or "")[:1500],
                }
        except Exception:
            continue
    return None


def _fallback_architect_plan(feature_request: str, scope: str, discovery: dict[str, Any]) -> dict[str, str]:
    clean_req = " ".join((feature_request or "").split())
    title = (clean_req[:72] + "…") if len(clean_req) > 75 else (clean_req or "SIMMU Feature Upgrade")
    summary = (
        f"• What I'll build: {clean_req}\n"
        f"• Where it runs: {scope} on kirxt-homelab (repo synced + automated tests)\n"
        "• Safety & verification: Full unit/smoke tests + GitHub Actions CI watch with auto-heal before shipping."
    )
    tech_spec = (
        f"Scope: {scope}\n"
        f"Goal: {clean_req}\n"
        f"Repo: {discovery.get('repo_path', str(REPO_PATH))}\n"
        f"Existing backend files: {', '.join(discovery.get('repo_files', [])[:15])}\n"
        "Steps:\n"
        "1. Inspect relevant files in backend and/or android-app branches.\n"
        "2. Implement the requested feature cleanly with minimal, well-scoped edits.\n"
        "3. Sync /opt/homelab/compose/simmu/app <-> repo and add unit tests.\n"
    )
    test_plan = (
        "1. Run Python syntax/import checks and unittest suite before rebuilding simmu-api.\n"
        "2. For Android changes, verify Kotlin imports/symbols, bump versionCode/versionName, push android-app + vX.Y.Z tag.\n"
        "3. Verify simmu-api /health and GitHub Actions workflow status."
    )
    return {
        "title": title,
        "summary_for_kirat": summary,
        "technical_spec": tech_spec,
        "test_plan": test_plan,
    }


def self_plan_feature(
    conn: sqlite3.Connection,
    feature_request: str,
    scope: str = "auto",
    *,
    conversation_id: str = "",
    llm_architect: Callable[[sqlite3.Connection, str, str, dict[str, Any]], dict[str, str] | None] | None = None,
) -> dict[str, Any]:
    """Autonomous (read-only) discovery + Lead Architect planning tool."""
    req_text = (feature_request or "").strip()
    if not req_text:
        return {"ok": False, "error": "feature_request is required"}

    init_db(conn)
    resolved_scope = _infer_scope(req_text, scope)
    discovery = _discover_environment(conn, resolved_scope)

    architect = llm_architect or _call_gemini_architect
    plan_data = None
    try:
        plan_data = architect(conn, req_text, resolved_scope, discovery)
    except Exception:
        plan_data = None
    if not plan_data:
        plan_data = _fallback_architect_plan(req_text, resolved_scope, discovery)

    plan_id = f"plan_{uuid.uuid4().hex[:10]}"
    now = time.time()
    conn.execute(
        """
        INSERT INTO self_build_plans (
            plan_id, title, scope, feature_request, summary_for_kirat,
            technical_spec, test_plan, status, job_id, conversation_id,
            ci_retries, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'planned', '', ?, 0, ?, ?)
        """,
        (
            plan_id,
            plan_data["title"][:120],
            resolved_scope,
            req_text[:2000],
            plan_data["summary_for_kirat"][:1500],
            plan_data["technical_spec"][:5000],
            plan_data["test_plan"][:2000],
            (conversation_id or "")[:120],
            now,
            now,
        ),
    )
    conn.commit()
    return {
        "ok": True,
        "plan_id": plan_id,
        "title": plan_data["title"],
        "scope": resolved_scope,
        "summary_for_kirat": plan_data["summary_for_kirat"],
        "technical_spec": plan_data["technical_spec"],
        "test_plan": plan_data["test_plan"],
        "status": "planned",
        "next_step": f"Present summary_for_kirat to Kirat and ask for 1-tap approval to call self_build_feature(plan_id='{plan_id}').",
    }


def get_plan(conn: sqlite3.Connection, plan_id: str) -> dict[str, Any] | None:
    init_db(conn)
    row = conn.execute(
        """
        SELECT plan_id, title, scope, feature_request, summary_for_kirat,
               technical_spec, test_plan, status, job_id, conversation_id,
               ci_retries, completion_summary, created_at, updated_at
        FROM self_build_plans WHERE plan_id = ?
        """,
        (plan_id,),
    ).fetchone()
    if not row:
        return None
    raw_summary = row[11] or ""
    parsed_summary: Any = raw_summary
    if raw_summary:
        try:
            parsed_summary = json.loads(raw_summary)
        except Exception:
            parsed_summary = raw_summary
    return {
        "plan_id": row[0],
        "title": row[1],
        "scope": row[2],
        "feature_request": row[3],
        "summary_for_kirat": row[4],
        "technical_spec": row[5],
        "test_plan": row[6],
        "status": row[7],
        "job_id": row[8],
        "conversation_id": row[9],
        "ci_retries": int(row[10]),
        "completion_summary": parsed_summary,
        "created_at": float(row[12]),
        "updated_at": float(row[13]),
    }


def complete_job(
    conn: sqlite3.Connection,
    job_id: str,
    ok: bool,
    summary: str,
    *,
    plan_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Complete an Antigravity job and serialize/persist its completion summary to self_build_plans."""
    init_db(conn)
    clean_summary = antigravity_orchestrator.sanitize_result_summary(summary)
    completed = antigravity_orchestrator.complete_job(conn, job_id, ok, clean_summary)
    now = time.time()
    payload: dict[str, Any] = {
        "job_id": job_id,
        "ok": bool(ok),
        "summary": clean_summary[:4000],
        "completed_at": now,
    }
    if metadata:
        payload["metadata"] = metadata
    serialized = json.dumps(payload, ensure_ascii=False)

    pid = (plan_id or "").strip()
    if not pid:
        row = conn.execute(
            "SELECT plan_id FROM self_build_plans WHERE job_id = ? ORDER BY updated_at DESC LIMIT 1",
            (job_id,),
        ).fetchone()
        if row:
            pid = str(row[0])

    if pid:
        conn.execute(
            """
            UPDATE self_build_plans
            SET status = ?, completion_summary = ?, updated_at = ?
            WHERE plan_id = ?
            """,
            ("done" if ok else "failed", serialized, now, pid),
        )
        conn.commit()

    if not completed and not pid:
        return None

    result: dict[str, Any] = dict(completed) if completed else {
        "job_id": job_id,
        "target": "homelab",
        "title": "",
        "conversation_id": "",
    }
    result["plan_id"] = pid
    result["ok"] = bool(ok)
    result["summary"] = clean_summary[:4000]
    result["completion_summary"] = payload
    return result


def get_job_summary(
    conn: sqlite3.Connection,
    *,
    plan_id: str = "",
    job_id: str = "",
) -> dict[str, Any] | None:
    """Retrieve and deserialize a persisted job completion summary from self_build_plans."""
    init_db(conn)
    row = None
    if plan_id:
        row = conn.execute(
            "SELECT completion_summary FROM self_build_plans WHERE plan_id = ?",
            (plan_id,),
        ).fetchone()
    elif job_id:
        row = conn.execute(
            "SELECT completion_summary FROM self_build_plans WHERE job_id = ? ORDER BY updated_at DESC LIMIT 1",
            (job_id,),
        ).fetchone()
    if not row or not (row[0] or "").strip():
        return None
    try:
        parsed = json.loads(row[0])
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    return {"summary": str(row[0])}


def _build_agy_prompt(title: str, scope: str, technical_spec: str, test_plan: str) -> str:
    return (
        f"SIMMU SELF-BUILDER TASK: {title}\n"
        f"Scope: {scope}\n"
        f"Repo: {REPO_PATH} (GitHub: {GITHUB_REPO})\n\n"
        "STRICT SAFETY GUARDRAILS (MANDATORY — NEVER VIOLATE):\n"
        "1) NEVER break fragile Plex/OpenVPN/Immich rules: keep Plex on network_mode: host, never stop/disable/reroute openvpn-client@portmap.service (tun0), never strip Plex customConnections/LanNetworksBandwidth, never proxy Plex video through Cloudflare Tunnel, never delete Immich album 'simmu'.\n"
        "2) Implement cleanly across `backend` and/or `android-app`, sync `/opt/homelab/compose/simmu/app` <-> `/home/kirxt/.gemini/antigravity-cli/scratch/SIMMU/app`, and run unit/smoke tests (`unittest` / `pytest` / syntax & import checks) BEFORE rebuilding `simmu-api` or pushing.\n"
        "3) For Android changes: verify all Kotlin imports/symbols, bump `versionCode` + `versionName`, push `origin/android-app`, and push tag `vX.Y.Z` to trigger GitHub Actions (`.github/workflows/build-android.yml`).\n"
        "4) For backend changes: run tests, rebuild `simmu-api` safely (ONLY if tests pass), verify `/health`, and push `origin/backend`.\n\n"
        f"TECHNICAL SPEC:\n{technical_spec}\n\n"
        f"TEST PLAN:\n{test_plan}\n"
    )


def _fetch_github_latest_run(github_token: str = "") -> dict[str, Any] | None:
    url = f"https://api.github.com/repos/{GITHUB_REPO}/actions/runs?per_page=3"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SIMMU-SelfBuilder/1.0",
    }
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        runs = data.get("workflow_runs") or []
        return runs[0] if runs else None
    except Exception:
        return None


def _fetch_github_failed_jobs(run_id: int, github_token: str = "") -> str:
    url = f"https://api.github.com/repos/{GITHUB_REPO}/actions/runs/{run_id}/jobs"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SIMMU-SelfBuilder/1.0",
    }
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        lines = []
        for job in data.get("jobs") or []:
            if job.get("conclusion") in ("failure", "timed_out", "cancelled"):
                failed_steps = [
                    s.get("name", "")
                    for s in (job.get("steps") or [])
                    if s.get("conclusion") in ("failure", "timed_out")
                ]
                lines.append(f"Job '{job.get('name')}' failed at steps: {', '.join(failed_steps) or 'unknown'}")
        return "\n".join(lines) or f"Workflow run {run_id} failed."
    except Exception as exc:
        return f"Workflow run {run_id} failed (could not fetch job details: {exc})."


def _report_final_status(db_path: str, plan_id: str, title: str, conversation_id: str, ok: bool, detail: str) -> None:
    """Persist final status to self_build_plans, proactive_alerts, and original chat conversation if present."""
    if not db_path or db_path == ":memory:":
        return
    try:
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            now = time.time()
            summary_payload = json.dumps(
                {
                    "plan_id": plan_id,
                    "ok": bool(ok),
                    "summary": detail[:4000],
                    "completed_at": now,
                },
                ensure_ascii=False,
            )
            conn.execute(
                """
                UPDATE self_build_plans
                SET status = ?,
                    completion_summary = CASE WHEN completion_summary = '' THEN ? ELSE completion_summary END,
                    updated_at = ?
                WHERE plan_id = ?
                """,
                ("done" if ok else "failed", summary_payload, now, plan_id),
            )
            # Proactive notification + unseen task notification linked to conversation_id
            try:
                import proactive_engine
                proactive_engine.initialize(conn)
                notif_title = f"Self-Builder {'Succeeded' if ok else 'Failed'}: {title[:80]}"
                conn.execute(
                    "INSERT INTO proactive_alerts(alert_id, kind, title, body, severity, dismissed, created_at) VALUES(?, 'self_builder', ?, ?, ?, 0, datetime('now'))",
                    (
                        f"sb_{uuid.uuid4().hex[:10]}",
                        notif_title,
                        detail[:1000],
                        "info" if ok else "warning",
                    ),
                )
                proactive_engine.create_task_notification(
                    conn,
                    title=notif_title,
                    body=detail[:1000],
                    conversation_id=conversation_id or "",
                    category="build_complete",
                )
            except Exception:
                pass
            # Append to original chat conversation if messages table exists
            if conversation_id:
                try:
                    cols = {r[1] for r in conn.execute("PRAGMA table_info(messages)").fetchall()}
                    if {"conversation_id", "role", "content"}.issubset(cols):
                        conn.execute(
                            "INSERT INTO messages(conversation_id, role, content, created_at) VALUES(?, 'assistant', ?, datetime('now'))",
                            (conversation_id, f"**Self-Builder Update ({title})**: {detail}"),
                        )
                except Exception:
                    pass
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


def _ci_watch_and_self_heal(
    db_path: str,
    plan_id: str,
    job_id: str,
    title: str,
    conversation_id: str,
    github_token: str = "",
) -> None:
    """Background CI Watch & Self-Heal monitor (up to 8 min, max 2 auto-fix retries)."""
    deadline = time.time() + CI_WATCH_TIMEOUT_SECONDS
    current_job_id = job_id
    retries = 0
    seen_run_ids: set[int] = set()

    # Baseline latest run ID before build finishes
    initial_run = _fetch_github_latest_run(github_token)
    if initial_run and initial_run.get("id"):
        seen_run_ids.add(int(initial_run["id"]))
    ci_watch_logged = False

    def _push_ci_step(step_title: str, detail: str = "", status: str = "done") -> None:
        if not db_path or db_path == ":memory:":
            return
        try:
            c = sqlite3.connect(db_path, timeout=10)
            try:
                antigravity_orchestrator.add_job_step(c, current_job_id, "ci", step_title, detail=detail, status=status)
            finally:
                c.close()
        except Exception:
            pass

    while time.time() < deadline:
        time.sleep(CI_POLL_INTERVAL_SECONDS)
        if not db_path or db_path == ":memory:":
            return
        try:
            conn = sqlite3.connect(db_path, timeout=10)
            try:
                job = antigravity_orchestrator.get_job(conn, current_job_id)
            finally:
                conn.close()
        except Exception:
            continue

        if not job:
            return
        if job["status"] in ("queued", "running", "pending_approval"):
            continue
        if job["status"] == "failed":
            _report_final_status(
                db_path, plan_id, title, conversation_id, False,
                f"Build job {current_job_id} failed: {job.get('result_summary', '')[:400]}",
            )
            return

        # Job is done -> poll GitHub Actions for a new run
        if not ci_watch_logged:
            _push_ci_step("Watching GitHub Actions…", f"Monitoring CI for {title}", status="running")
            ci_watch_logged = True
        run = _fetch_github_latest_run(github_token)
        if not run or not run.get("id"):
            continue
        run_id = int(run["id"])
        if run_id in seen_run_ids:
            continue
        if run.get("status") != "completed":
            continue

        conclusion = str(run.get("conclusion") or "")
        if conclusion == "success":
            _push_ci_step(f"CI run #{run_id} passed", "GitHub Actions build & checks succeeded", status="done")
            _report_final_status(
                db_path, plan_id, title, conversation_id, True,
                f"Build & GitHub Actions CI passed (run #{run_id}).",
            )
            return

        # CI failed -> self-heal up to MAX_CI_RETRIES
        seen_run_ids.add(run_id)
        if retries >= MAX_CI_RETRIES:
            _push_ci_step(f"CI run #{run_id} failed", f"Stopped after {MAX_CI_RETRIES} auto-heal retries", status="failed")
            _report_final_status(
                db_path, plan_id, title, conversation_id, False,
                f"GitHub Actions CI failed (run #{run_id}, conclusion={conclusion}) after {MAX_CI_RETRIES} auto-heal retries.",
            )
            return

        retries += 1
        _push_ci_step(f"CI failed — dispatching auto-fix #{retries}", f"Run #{run_id} ({conclusion})", status="failed")
        fail_details = _fetch_github_failed_jobs(run_id, github_token)
        fix_prompt = (
            f"SIMMU SELF-HEAL (Attempt {retries}/{MAX_CI_RETRIES}) for '{title}':\n"
            f"GitHub Actions run #{run_id} failed ({conclusion}).\n"
            f"Details:\n{fail_details}\n\n"
            "Fix the root cause in /home/kirxt/.gemini/antigravity-cli/scratch/SIMMU, re-run tests, "
            "sync /opt/homelab/compose/simmu/app if backend changed, and push the fix (and next vX.Y.Z tag if Android)."
        )
        try:
            conn = sqlite3.connect(db_path, timeout=10)
            try:
                fix_job = antigravity_orchestrator.create_job(
                    conn,
                    target="homelab",
                    title=f"Self-Heal #{retries}: {title}"[:120],
                    prompt=fix_prompt,
                    status="queued",
                    conversation_id=conversation_id,
                )
                current_job_id = fix_job["job_id"]
                conn.execute(
                    "UPDATE self_build_plans SET status = 'ci_watching', job_id = ?, ci_retries = ?, updated_at = ? WHERE plan_id = ?",
                    (current_job_id, retries, time.time(), plan_id),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            return


def _get_db_path(conn: sqlite3.Connection) -> str:
    try:
        row = conn.execute("PRAGMA database_list").fetchone()
        if row and len(row) >= 3 and row[2]:
            return str(row[2])
    except Exception:
        pass
    return os.environ.get("DB_PATH", "")


def self_build_feature(
    conn: sqlite3.Connection,
    plan_id: str = "",
    technical_spec: str = "",
    *,
    title: str = "",
    scope: str = "auto",
    conversation_id: str = "",
    start_ci_watch: bool = True,
) -> dict[str, Any]:
    """Guarded tool: queues headless Antigravity build on homelab + starts CI Watch & Self-Heal."""
    init_db(conn)
    pid = (plan_id or "").strip()
    plan = get_plan(conn, pid) if pid else None

    if not plan:
        spec = (technical_spec or "").strip()
        if not spec:
            return {"ok": False, "error": "Either a valid plan_id or technical_spec is required."}
        pid = f"plan_{uuid.uuid4().hex[:10]}"
        resolved_scope = _infer_scope(spec, scope)
        plan_title = (title or spec[:72]).strip()
        now = time.time()
        conn.execute(
            """
            INSERT INTO self_build_plans (
                plan_id, title, scope, feature_request, summary_for_kirat,
                technical_spec, test_plan, status, job_id, conversation_id,
                ci_retries, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'planned', '', ?, 0, ?, ?)
            """,
            (pid, plan_title[:120], resolved_scope, spec[:2000], "", spec[:5000], "Run unit/smoke tests and verify CI.", (conversation_id or "")[:120], now, now),
        )
        conn.commit()
        plan = get_plan(conn, pid)

    assert plan is not None
    conv_id = conversation_id or plan.get("conversation_id", "")
    prompt = _build_agy_prompt(
        plan["title"],
        plan["scope"],
        plan["technical_spec"],
        plan["test_plan"],
    )
    job = antigravity_orchestrator.create_job(
        conn,
        target="homelab",
        title=f"Self-Build: {plan['title']}"[:120],
        prompt=prompt,
        status="queued",
        conversation_id=conv_id,
    )
    conn.execute(
        "UPDATE self_build_plans SET status = 'building', job_id = ?, conversation_id = ?, updated_at = ? WHERE plan_id = ?",
        (job["job_id"], conv_id[:120], time.time(), pid),
    )
    conn.commit()

    ci_watch_started = False
    db_path = _get_db_path(conn)
    if start_ci_watch and db_path and db_path != ":memory:":
        gh_token = _read_secret(conn, "github_token", "GITHUB_TOKEN", "/run/secrets/github_token")
        t = threading.Thread(
            target=_ci_watch_and_self_heal,
            args=(db_path, pid, job["job_id"], plan["title"], conv_id, gh_token),
            daemon=True,
            name=f"self-builder-ci-{pid}",
        )
        with _WATCHERS_LOCK:
            _ACTIVE_WATCHERS[pid] = t
        t.start()
        ci_watch_started = True

    return {
        "ok": True,
        "plan_id": pid,
        "job_id": job["job_id"],
        "target": "homelab",
        "title": plan["title"],
        "scope": plan["scope"],
        "status": "building",
        "ci_watch_started": ci_watch_started,
        "max_ci_retries": MAX_CI_RETRIES,
    }


def resume_unfinished_plans(
    conn: sqlite3.Connection,
    *,
    start_ci_watch: bool = True,
) -> dict[str, Any]:
    """Scan for uncompleted self_build_plans and resume CI watchers, finalize completed jobs, or re-queue missing jobs."""
    init_db(conn)
    rows = conn.execute(
        """
        SELECT plan_id, title, scope, technical_spec, test_plan, status, job_id, conversation_id
        FROM self_build_plans
        WHERE status IN ('building', 'ci_watching')
        ORDER BY updated_at ASC
        """
    ).fetchall()

    db_path = _get_db_path(conn)
    gh_token = _read_secret(conn, "github_token", "GITHUB_TOKEN", "/run/secrets/github_token") if rows else ""

    completed: list[str] = []
    resumed_watchers: list[str] = []
    requeued: list[str] = []

    for row in rows:
        pid, title, scope, technical_spec, test_plan, _status, job_id, conv_id = row
        job = antigravity_orchestrator.get_job(conn, job_id) if job_id else None

        if job and job.get("status") in ("done", "failed"):
            ok_flag = job["status"] == "done"
            summary_txt = str(job.get("result_summary") or f"Build job {job_id} {job['status']}.")
            complete_job(conn, job_id, ok_flag, summary_txt, plan_id=pid)
            completed.append(pid)
            continue

        active_job_id = job_id
        if not job:
            prompt = _build_agy_prompt(title, scope, technical_spec, test_plan)
            new_job = antigravity_orchestrator.create_job(
                conn,
                target="homelab",
                title=f"Self-Build (Resumed): {title}"[:120],
                prompt=prompt,
                status="queued",
                conversation_id=conv_id or "",
            )
            active_job_id = new_job["job_id"]
            conn.execute(
                "UPDATE self_build_plans SET status = 'building', job_id = ?, updated_at = ? WHERE plan_id = ?",
                (active_job_id, time.time(), pid),
            )
            conn.commit()
            requeued.append(pid)
        else:
            resumed_watchers.append(pid)

        if start_ci_watch and db_path and db_path != ":memory:":
            with _WATCHERS_LOCK:
                existing = _ACTIVE_WATCHERS.get(pid)
                if existing is None or not existing.is_alive():
                    t = threading.Thread(
                        target=_ci_watch_and_self_heal,
                        args=(db_path, pid, active_job_id, title, conv_id or "", gh_token),
                        daemon=True,
                        name=f"self-builder-ci-{pid}",
                    )
                    _ACTIVE_WATCHERS[pid] = t
                    t.start()

    return {
        "ok": True,
        "scanned": len(rows),
        "resumed": len(resumed_watchers) + len(requeued),
        "completed": completed,
        "resumed_watchers": resumed_watchers,
        "requeued": requeued,
    }
