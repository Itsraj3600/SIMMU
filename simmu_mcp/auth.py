"""Authentication middleware for the SIMMU MCP HTTP transport."""
from __future__ import annotations
import hmac
import json
from typing import Any

class BearerAuth:
    """Require a dedicated bearer token for all non-health HTTP routes."""
    def __init__(self, app: Any, token: str) -> None:
        if not token:
            raise ValueError("MCP client token must not be empty")
        self.app = app
        self.token = token.encode("utf-8")

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if scope.get("path") == "/healthz":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        supplied = headers.get(b"authorization", b"")
        prefix = b"Bearer "
        candidate = supplied[len(prefix):] if supplied.startswith(prefix) else b""
        if candidate and hmac.compare_digest(candidate, self.token):
            await self.app(scope, receive, send)
            return
        body = json.dumps({"error": "unauthorized"}).encode("utf-8")
        await send({"type":"http.response.start","status":401,
                    "headers":[(b"content-type",b"application/json"),
                               (b"content-length",str(len(body)).encode()),
                               (b"cache-control",b"no-store")]})
        await send({"type":"http.response.body","body":body})
