# Simmu Desktop Commander bridge

This integration connects Simmu's authenticated API and MCP gateway to the locally installed Desktop Commander MCP servers.

## Connected endpoints

- Homelab: systemd user service `simmu-desktop-bridge.service`, listening on TCP 18876.
- Windows PC: `C:\\Users\\Public\\SDCP\\desktop_commander_bridge.mjs`, listening on the PC's Tailscale address `100.98.67.23:18877`.
- Simmu API: exposes six read-only desktop tools in `/v1/tools` and `/v1/tools/execute`.
- Simmu MCP: exposes corresponding `desktop_*` tools on the existing authenticated MCP endpoint.

## Available Simmu API tool IDs

- `desktop.linux.status`
- `desktop.linux.read`
- `desktop.linux.list`
- `desktop.windows.status`
- `desktop.windows.read`
- `desktop.windows.list`

The MCP gateway also exposes `desktop_commander_status`, `desktop_commander_tools`, `desktop_project_read`, `desktop_project_list`, `desktop_project_file_info`, and Windows equivalents.

## Security boundary

Only `read_file`, `list_directory`, and `get_file_info` are callable through the bridges. Terminal execution, writes, deletes, process control, and arbitrary MCP tools are not forwarded.

- Homelab reads are confined to `/opt/homelab/compose/simmu`, reject parent traversal and symlink components, require a dedicated bearer secret, and accept protected requests only from loopback or the Docker bridge subnet.
- Windows reads are confined to `D:\\Projects\\Android-Studio\\Simmu-Android`, reject parent traversal and symlink components, bind only to the Tailscale interface, and accept requests only from the homelab Tailscale address.
- Simmu's existing SDCP Human Override and device approval rules are unchanged.

## Windows startup

The user's Startup folder launches `run_desktop_bridge.cmd`. That supervisor waits for Tailscale, launches the bridge, and restarts it if it exits.

## Verification

- Both local Desktop Commander MCP children complete initialization and expose three allowlisted tools.
- Simmu API bridge wrappers successfully checked both endpoints and read a project file on each.
- Parent traversal was rejected on both platforms.
- Existing Simmu test suite: 106 tests passing.
- Simmu API and MCP containers healthy after rebuild.
