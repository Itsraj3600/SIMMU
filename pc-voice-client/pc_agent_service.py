"""Loopback-only authenticated bridge for the Simmu native desktop UI."""
from __future__ import annotations

import hmac
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pc_agent

ROOT = Path(__file__).resolve().parent
TOKEN_PATH = ROOT / "pc_agent.localtoken"
HOST = "127.0.0.1"
PORT = 18765
MAX_BODY = 1024


def load_or_create_token() -> str:
    if TOKEN_PATH.exists():
        token = TOKEN_PATH.read_text(encoding="utf-8").strip()
        if len(token) >= 48:
            return token
    token = secrets.token_urlsafe(48)
    TOKEN_PATH.write_text(token, encoding="utf-8")
    try:
        TOKEN_PATH.chmod(0o600)
    except OSError:
        pass
    return token


TOKEN = load_or_create_token()


class Handler(BaseHTTPRequestHandler):
    server_version = "SimmuPCBridge/1.0"

    def log_message(self, fmt, *args):
        # Do not log request bodies, commands, tokens, or PC inventory.
        return

    def _send(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/health":
            self._send(404, {"ok": False, "error": "not_found"})
            return
        self._send(200, {"ok": True, "service": "SimmuPCBridge", "scope": "loopback_read_only"})

    def do_POST(self):
        if self.path != "/v1/pc/inspect":
            self._send(404, {"ok": False, "error": "not_found"})
            return
        auth = self.headers.get("Authorization", "")
        supplied = auth[7:] if auth.startswith("Bearer ") else ""
        if not supplied or not hmac.compare_digest(supplied, TOKEN):
            self._send(401, {"ok": False, "error": "unauthorized"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = MAX_BODY + 1
        if size <= 0 or size > MAX_BODY:
            self._send(413, {"ok": False, "error": "invalid_body_size"})
            return
        try:
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send(400, {"ok": False, "error": "invalid_json"})
            return
        if not isinstance(payload, dict) or set(payload) != {"command"} or not isinstance(payload["command"], str):
            self._send(400, {"ok": False, "error": "invalid_request"})
            return
        if not pc_agent.is_supported_command(payload["command"]):
            self._send(403, {"ok": False, "error": "command_not_allowed"})
            return
        try:
            result = pc_agent.handle_command(payload["command"])
            # Preserve one detail per line for the desktop inspection report.
            if isinstance(result, str):
                result = "\r\n".join(line.strip() for line in result.splitlines() if line.strip())
            self._send(200, {"ok": True, "result": result})
        except Exception as exc:
            # Only the exception class is returned; no sensitive local details.
            self._send(500, {"ok": False, "error": type(exc).__name__})


class SimmuBridgeServer(ThreadingHTTPServer):
    # Do not enable SO_REUSEADDR: only one local bridge may own this port.
    allow_reuse_address = False


def main():
    try:
        server = SimmuBridgeServer((HOST, PORT), Handler)
    except OSError:
        # A second launch is harmless; the existing loopback service remains authoritative.
        return
    server.daemon_threads = True
    print(f"Simmu PC bridge listening on http://{HOST}:{PORT}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
