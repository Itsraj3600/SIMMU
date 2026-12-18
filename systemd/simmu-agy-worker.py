#!/usr/bin/env python3
"""Homelab Antigravity Worker: polls simmu-api every 1s, streams live progress steps, and returns clean results."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen

SIMMU_API_URL = os.environ.get("SIMMU_API_URL", "http://100.86.4.2:8787")
TOKEN_FILE = Path(os.environ.get("SIMMU_TOKEN_FILE", "/opt/homelab/secrets/simmu/simmu_api_token"))
AGY_BIN = os.environ.get("AGY_BIN", "/home/kirxt/.local/bin/agy")


def load_token() -> str:
    return TOKEN_FILE.read_text(encoding="utf-8").strip()


def api_req(path: str, method: str = "GET", payload: dict | None = None) -> dict:
    token = load_token()
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = Request(
        SIMMU_API_URL + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    with urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def push_progress(job_id: str, status: str, step: str | None = None) -> None:
    try:
        api_req(
            f"/v1/antigravity/jobs/{job_id}/progress",
            method="POST",
            payload={"status": status[:140], "step": (step or status)[:180]},
        )
    except Exception:
        pass


def describe_stream_event(obj: dict) -> str | None:
    etype = str(obj.get("type") or obj.get("event") or "").lower()
    # Tool call / command execution descriptions
    tool_name = obj.get("tool_name") or obj.get("name") or ""
    if not tool_name and isinstance(obj.get("tool"), dict):
        tool_name = obj["tool"].get("name") or ""
    if "tool" in etype or tool_name:
        summary = obj.get("toolSummary") or obj.get("summary") or ""
        if not summary and isinstance(obj.get("input"), dict):
            summary = obj["input"].get("toolSummary") or obj["input"].get("CommandLine") or obj["input"].get("command") or ""
        if isinstance(summary, str) and summary.strip():
            return f"Homelab: {summary.strip()[:120]}"
        if tool_name:
            return f"Homelab running {tool_name}…"
    # Assistant message with tool_use blocks
    msg = obj.get("message")
    if isinstance(msg, dict) and isinstance(msg.get("content"), list):
        for part in msg["content"]:
            if isinstance(part, dict) and part.get("type") == "tool_use":
                tname = part.get("name") or "tool"
                inp = part.get("input") if isinstance(part.get("input"), dict) else {}
                desc = inp.get("toolSummary") or inp.get("description") or inp.get("command") or inp.get("CommandLine") or tname
                return f"Homelab: {str(desc).strip()[:120]}"
    if etype in ("thinking", "status", "progress"):
        txt = obj.get("text") or obj.get("status") or obj.get("message") or ""
        if isinstance(txt, str) and txt.strip():
            return f"Homelab: {txt.strip()[:120]}"
    return None


def extract_final_text(events: list[dict], raw_lines: list[str], returncode: int) -> str:
    # Prefer explicit result event from stream-json
    for obj in reversed(events):
        if str(obj.get("type") or "").lower() == "result":
            for key in ("result", "response", "text", "output", "message"):
                val = obj.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()[-5000:]
    # Next, collect assistant text blocks from message events
    assistant_chunks: list[str] = []
    for obj in events:
        msg = obj.get("message")
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            content = msg.get("content")
            if isinstance(content, str) and content.strip():
                assistant_chunks.append(content.strip())
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                        t = part["text"].strip()
                        if t:
                            assistant_chunks.append(t)
        elif str(obj.get("type") or "").lower() in ("assistant", "text", "delta"):
            val = obj.get("text") or obj.get("content") or obj.get("delta")
            if isinstance(val, str) and val.strip():
                assistant_chunks.append(val.strip())
    if assistant_chunks:
        return "\n".join(assistant_chunks)[-5000:]
    joined = "\n".join(raw_lines).strip()
    return joined[-4000:] if joined else f"Completed with exit code {returncode}"


def run_job(job: dict) -> None:
    job_id = job["job_id"]
    title = job.get("title", "Homelab task")
    prompt = job.get("prompt", "")
    print(f"[AGY Worker] Running job {job_id}: {title}", flush=True)
    push_progress(job_id, "Homelab received task — starting Antigravity…", "Homelab Antigravity started")

    cmd = [
        AGY_BIN,
        "-p",
        prompt,
        "--output-format",
        "stream-json",
        "--mode",
        "auto",
        "--effort",
        "low",
        "--dangerously-skip-permissions",
        "--print-timeout",
        "5m",
    ]
    events: list[dict] = []
    raw_lines: list[str] = []
    last_push_ts = time.time()
    last_step = ""

    try:
        proc = subprocess.Popen(
            cmd,
            cwd="/opt/homelab/compose",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            s = line.strip()
            if not s:
                continue
            raw_lines.append(s)
            if s.startswith("{"):
                try:
                    obj = json.loads(s)
                    events.append(obj)
                    desc = describe_stream_event(obj)
                    now = time.time()
                    if desc and desc != last_step and (now - last_push_ts) >= 1.2:
                        push_progress(job_id, desc, desc)
                        last_step = desc
                        last_push_ts = now
                except Exception:
                    pass
        rc = proc.wait(timeout=320)
        summary = extract_final_text(events, raw_lines, rc)
        push_progress(job_id, "Homelab finished — sending results to Simmu…", "Homelab returned results")
        api_req(
            f"/v1/antigravity/jobs/{job_id}/complete",
            method="POST",
            payload={"ok": rc == 0, "summary": summary},
        )
    except Exception as exc:
        api_req(
            f"/v1/antigravity/jobs/{job_id}/complete",
            method="POST",
            payload={"ok": False, "summary": f"Homelab AGY execution error: {exc}"},
        )


def main() -> None:
    print("Simmu Homelab Antigravity Worker started; polling simmu-api every 1s...", flush=True)
    while True:
        try:
            res = api_req("/v1/antigravity/jobs/next?target=homelab")
            job = res.get("job")
            if job:
                run_job(job)
                continue
        except Exception:
            pass
        time.sleep(1)


if __name__ == "__main__":
    main()
