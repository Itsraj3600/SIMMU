# Simmu QuickDesk MCP adapter

## Windows endpoint

- QuickDesk host: KiratsPC
- QuickDesk local WebSocket API: `ws://127.0.0.1:9600`
- QuickDesk MCP upstream: `http://127.0.0.1:18081/mcp` (Windows loopback only)
- Bearer gateway: `http://100.98.67.23:18080/mcp` (KiratsPC Tailscale IPv4 only)
- Allowed QuickDesk device ID: `716519922` (this PC only)
- MCP and gateway launch: `%APPDATA%\QuickDesk\Start-SimmuQuickDeskMCP.ps1`
- Gateway implementation: `%APPDATA%\QuickDesk\SimmuQuickDeskBearerGateway.py`
- Startup shortcut: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Simmu QuickDesk MCP.lnk`
- Launcher waits for QuickDesk's local port 9600 before starting the MCP child and keeps its stdio pipe open.

## Simmu gateway

- Existing `simmu-mcp` service is extended; no parallel MCP server was created.
- Authenticated gateway: `/quickdesk/mcp` on the Tailscale-bound Simmu MCP listener. It requires both the Simmu MCP bearer and the existing `quickdesk_mcp_token` in `X-QuickDesk-Token`; neither token is logged or forwarded upstream.
- Upstream QuickDesk MCP remains bound only to KiratsPC’s Tailscale IPv4 address and is reached at `SIMMU_QUICKDESK_UPSTREAM_URL`. Simmu calls the local gateway via `SIMMU_QUICKDESK_MCP_URL`.
- The QuickDesk launcher does not set `QUICKDESK_TOKEN`; QuickDesk local WebSocket auth compatibility is bypassed while bearer enforcement stays at the gateway.
- Exposed Simmu tools: `quickdesk_status`, `quickdesk_connect_local`, `quickdesk_screen_summary`, `quickdesk_screen_text`.
- Screen text is private device content; use `quickdesk_screen_text` only when the owner explicitly requests inspection.
- Mouse, keyboard, shell, skill execution, file writes and other mutating QuickDesk tools are intentionally not exposed until Human Override approval is wired in.

## Security note

The Simmu MCP listener is published only on the homelab Tailscale address. Its `/quickdesk/mcp` gateway validates the Simmu bearer and the existing QuickDesk bearer before proxying Streamable HTTP. The unauthenticated QuickDesk upstream is bound only to KiratsPC loopback and its process is allowlisted to this PC's device ID. Neither listener is published on a public interface or routed through a public tunnel. Mouse, keyboard, browser and other mutating QuickDesk tools remain disabled until Human Override approval is enforced for those operations.

## Restore points

Verified active snapshots are kept alongside each file:

- Homelab MCP source: `/opt/homelab/compose/simmu/simmu_mcp/server.py.active-quickdesk-gateway-20261122T172632Z.bak`
- Homelab Compose: `/opt/homelab/compose/simmu/compose.yaml.active-quickdesk-gateway-20261122T172632Z.bak`
- Homelab documentation: `/opt/homelab/compose/simmu/QUICKDESK_MCP.md.active-quickdesk-gateway-20261122T172632Z.bak`
- Windows launcher: `%APPDATA%\QuickDesk\Start-SimmuQuickDeskMCP.ps1.active-quickdesk-gateway-20261122T122628Z.bak`
- Windows gateway: `%APPDATA%\QuickDesk\SimmuQuickDeskBearerGateway.py.active-quickdesk-gateway-20261122T122628Z.bak`

To restore the verified deployment, copy each snapshot over its matching live file. Then run `docker compose up -d --build simmu-mcp` from `/opt/homelab/compose/simmu` and restart the Simmu QuickDesk launcher on Windows. The earlier `pre-quickdesk-gateway` and `pre-bearer-gateway` files remain preserved as the pre-change rollback point; that rollback returns to the prior unauthenticated/incompatible QuickDesk setup.
