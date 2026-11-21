"""Authentication middleware for the SIMMU MCP HTTP transport."""
from __future__ import annotations
import hmac
from typing import Any
from starlette.responses import JSONResponse

class BearerAuth:
    """Require one dedicated bearer token for all non-health HTTP routes."""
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
        if not candidate or not hmac.compare_digest(candidate, self.token):
            response = JSONResponse({"error": "unauthorized"}, status_code=401)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
