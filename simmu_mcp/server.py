"""SIMMU Personal MCP Gateway — read-only bootstrap."""
from __future__ import annotations
import hmac
import logging
import os
from pathlib import Path
from typing import Any
import httpx
import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse, PlainTextResponse

LOG = logging.getLogger("simmu.mcp")
SECRET_DIR = Path(os.getenv("SIMMU_SECRET_DIR", "/run/secrets"))

def read_secret(name: str, *, required: bool = True) -> str:
    path = SECRET_DIR / name
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        value = os.getenv(name.upper(), "").strip()
    if not value and required:
        raise RuntimeError(f"Required secret unavailable: {name}")
    return value or ""

def _safe_error(exc: Exception) -> str:
    LOG.warning("MCP adapter failure: %s", type(exc).__name__)
    return "The requested service is temporarily unavailable."

class BearerAuth:
    """ASGI bearer-token gate; health endpoint is deliberately non-sensitive."""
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

mcp = FastMCP(
    "SIMMU Personal MCP",
    instructions="Authenticated personal control gateway. This initial release is read-only.",
)

@mcp.tool()
async def simmu_status() -> dict[str, Any]:
    """Return safe gateway and upstream API availability; never expose secrets."""
    api_base = os.getenv("SIMMU_API_BASE_URL", "http://simmu-api:8787").rstrip("/")
    result = {"gateway": "online", "mode": "read_only",
              "mutating_tools_enabled": False, "upstream_api": "unknown"}
    try:
        token = read_secret("simmu_api_token")
        async with httpx.AsyncClient(timeout=4.0) as client:
            response = await client.get(f"{api_base}/health",
                headers={"Authorization": f"Bearer {token}"})
        result["upstream_api"] = "online" if response.is_success else "unavailable"
    except Exception:
        result["upstream_api"] = "unavailable"
    return result

@mcp.tool()
async def devices_list() -> dict[str, Any]:
    """List enrolled device status from SIMMU's existing SDCP API."""
    api_base = os.getenv("SIMMU_API_BASE_URL", "http://simmu-api:8787").rstrip("/")
    try:
        token = read_secret("simmu_api_token")
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(f"{api_base}/v1/sdcp/devices",
                headers={"Authorization": f"Bearer {token}"})
        if response.status_code in (401, 403):
            return {"ok": False, "error": "Upstream authorization failed."}
        response.raise_for_status()
        return {"ok": True, "devices": response.json()}
    except Exception as exc:
        return {"ok": False, "error": _safe_error(exc)}

async def healthz(request: Any) -> PlainTextResponse:
    return PlainTextResponse("ok")

app = mcp.streamable_http_app()
app.add_route("/healthz", healthz, methods=["GET"])
app.add_middleware(BearerAuth, token=read_secret("simmu_mcp_client_token"))

if __name__ == "__main__":
    uvicorn.run(app, host=os.getenv("SIMMU_MCP_HOST", "0.0.0.0"),
        port=int(os.getenv("SIMMU_MCP_PORT", "8765")),
        log_level=os.getenv("LOG_LEVEL", "info"), access_log=False)
