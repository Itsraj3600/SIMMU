#!/usr/bin/env python3
"""24/7 Homelab Playwright Browser Server for SIMMU (internal API + Tailscale noVNC)."""
from __future__ import annotations

import base64
import hmac
import json
import os
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

PORT = int(os.environ.get("BROWSER_API_PORT", "18880"))
PROFILE_DIR = os.environ.get("BROWSER_PROFILE_DIR", "/profile")
VIEWPORT_W = 1280
VIEWPORT_H = 800


def _read_token() -> str:
    for path in (Path("/run/secrets/homelab_daemon_token"), Path("/opt/homelab/secrets/simmu/homelab_daemon_token")):
        try:
            if path.exists():
                val = path.read_text(encoding="utf-8").strip()
                if val:
                    return val
        except OSError:
            pass
    return os.environ.get("SIMMU_BROWSER_TOKEN", "").strip()


class PlaywrightWorker:
    """Single-threaded Playwright controller backed by a persistent Chromium profile."""

    def __init__(self) -> None:
        self._q: queue.Queue[tuple[str, dict[str, Any], queue.Queue]] = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def call(self, tool: str, args: dict[str, Any] | None = None, timeout: float = 35.0) -> dict[str, Any]:
        reply_q: queue.Queue = queue.Queue(maxsize=1)
        self._q.put((tool, args or {}, reply_q))
        try:
            return reply_q.get(timeout=timeout)
        except queue.Empty:
            return {"ok": False, "error": f"browser_timeout:{tool}"}

    def _run(self) -> None:
        pw = sync_playwright().start()
        ctx = pw.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            executable_path="/usr/bin/chromium",
            headless=False,
            viewport={"width": VIEWPORT_W, "height": VIEWPORT_H},
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        while True:
            tool, args, reply_q = self._q.get()
            try:
                if ctx.pages:
                    page = ctx.pages[-1]
                else:
                    page = ctx.new_page()
                res = self._execute(page, tool, args)
            except Exception as exc:
                res = {"ok": False, "error": f"browser_error:{exc}"}
            reply_q.put(res)

    def _scale_xy(self, x: Any, y: Any) -> tuple[float, float]:
        fx = float(x if x is not None else VIEWPORT_W / 2)
        fy = float(y if y is not None else VIEWPORT_H / 2)
        if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0:
            return fx * VIEWPORT_W, fy * VIEWPORT_H
        return fx, fy

    def _execute(self, page, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool == "open_url":
            url = str(args.get("url") or "").strip()
            if not url:
                return {"ok": False, "error": "url_required"}
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            return {"ok": True, "data": {"url": page.url, "title": page.title()}}

        if tool in ("screenshot", "ui_observe_screen"):
            raw = page.screenshot(type="png")
            return {
                "ok": True,
                "data": {
                    "image_base64": base64.b64encode(raw).decode("ascii"),
                    "mime_type": "image/png",
                    "url": page.url,
                    "title": page.title(),
                },
            }

        if tool in ("click", "ui_click"):
            x, y = self._scale_xy(args.get("x"), args.get("y"))
            clicks = int(args.get("clicks") or 1)
            page.mouse.click(x, y, click_count=clicks)
            return {"ok": True, "data": {"clicked": [x, y], "clicks": clicks, "url": page.url}}

        if tool == "double_click":
            x, y = self._scale_xy(args.get("x"), args.get("y"))
            page.mouse.dblclick(x, y)
            return {"ok": True, "data": {"double_clicked": [x, y], "url": page.url}}

        if tool in ("type", "ui_type_text"):
            text = str(args.get("text") or "")
            page.keyboard.type(text)
            return {"ok": True, "data": {"typed_chars": len(text)}}

        if tool in ("hotkey", "ui_hotkey"):
            keys = args.get("keys") or []
            if isinstance(keys, str):
                keys = [k.strip() for k in keys.split("+") if k.strip()]
            key_map = {"ctrl": "Control", "cmd": "Meta", "win": "Meta", "alt": "Alt", "shift": "Shift", "enter": "Enter", "esc": "Escape", "tab": "Tab"}
            combo = "+".join(key_map.get(str(k).lower(), str(k)) for k in keys)
            if not combo:
                return {"ok": False, "error": "keys_required"}
            page.keyboard.press(combo)
            return {"ok": True, "data": {"hotkey": combo}}

        if tool in ("scroll", "ui_scroll"):
            dx = float(args.get("dx") or args.get("delta_x") or 0)
            dy = float(args.get("dy") or args.get("delta_y") or -400)
            page.mouse.wheel(dx, dy)
            return {"ok": True, "data": {"scrolled": [dx, dy]}}

        if tool == "current_url":
            return {"ok": True, "data": {"url": page.url, "title": page.title()}}

        return {"ok": False, "error": f"unknown_browser_tool:{tool}"}


WORKER = PlaywrightWorker()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send(self, code: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _auth_ok(self) -> bool:
        expected = _read_token()
        if not expected:
            return False
        auth = (self.headers.get("Authorization") or "").strip()
        if not auth.startswith("Bearer "):
            return False
        return hmac.compare_digest(auth[7:].strip(), expected)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "service": "simmu-browser"})
            return
        self._send(404, {"ok": False, "error": "not_found"})

    def do_POST(self):
        if self.path != "/v1/call":
            self._send(404, {"ok": False, "error": "not_found"})
            return
        if not self._auth_ok():
            self._send(401, {"ok": False, "error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            self._send(400, {"ok": False, "error": "invalid_json"})
            return
        tool = str(body.get("tool") or "").strip()
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        res = WORKER.call(tool, args)
        self._send(200 if res.get("ok") else 400, res)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.serve_forever()
