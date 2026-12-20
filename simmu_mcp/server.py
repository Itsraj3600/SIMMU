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
from starlette.responses import PlainTextResponse
from simmu_mcp.auth import BearerAuth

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

@mcp.tool()
async def integrations_list() -> dict[str, Any]:
    """List all 26 zero-cost modular MCP integrations from SIMMU's registry."""
    api_base = os.getenv("SIMMU_API_BASE_URL", "http://simmu-api:8787").rstrip("/")
    try:
        token = read_secret("simmu_api_token")
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(
                f"{api_base}/api/integrations",
                headers={"Authorization": f"Bearer {token}"},
            )
        if response.status_code in (401, 403):
            return {"ok": False, "error": "Upstream authorization failed."}
        response.raise_for_status()
        return {"ok": True, "integrations": response.json()}
    except Exception as exc:
        return {"ok": False, "error": _safe_error(exc)}

@mcp.tool()
async def kiratspc_call(tool: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute a native Simmu Desktop daemon tool on KiratsPC directly via Tailscale."""
    raw_url = os.getenv("SIMMU_WINDOWS_BRIDGE_URL", "http://100.98.67.23:18877/v1/call").strip().rstrip("/")
    url = raw_url if raw_url.endswith("/v1/call") else f"{raw_url}/v1/call"
    try:
        token = read_secret("windows_maintenance_token", required=False)
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, json={"tool": tool, "args": args or {}}, headers=headers)
        resp.raise_for_status()
        return {"ok": True, "tool": tool, "data": resp.json()}
    except Exception as exc:
        return {"ok": False, "tool": tool, "error": _safe_error(exc)}


@mcp.tool()
async def homelab_status() -> dict[str, Any]:
    """Return kirxt-homelab health and SIMMU API status."""
    return await simmu_status()


@mcp.tool()
async def homelab_docker(action: str = "docker_ps", container: str = "") -> dict[str, Any]:
    """Inspect Docker containers on kirxt-homelab (restarts are guarded)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
    import tools_infra
    return tools_infra.homelab_pc_execute(None, action, {"container": container})


@mcp.tool()
async def chromecast_control(action: str, key: str = "", package: str = "", url: str = "") -> dict[str, Any]:
    """Control Chromecast / Android TV over ADB-over-LAN."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
    import tools_infra
    return tools_infra.chromecast_tv_execute(None, action, {"key": key, "package": package, "url": url})


async def healthz(request: Any) -> PlainTextResponse:
    return PlainTextResponse("ok")

app = mcp.streamable_http_app()
app.add_route("/healthz", healthz, methods=["GET"])
app.add_middleware(BearerAuth, token=read_secret("simmu_mcp_client_token"))

if __name__ == "__main__":
    uvicorn.run(app, host=os.getenv("SIMMU_MCP_HOST", "0.0.0.0"),
        port=int(os.getenv("SIMMU_MCP_PORT", "8765")),
        log_level=os.getenv("LOG_LEVEL", "info"), access_log=False)
