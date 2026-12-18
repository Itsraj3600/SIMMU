# SDCP Implementation Plan
Version: 0.1
Status: Planning approved; no device-control implementation deployed.
Owner: Kirat
Primary control plane: kirxt-homelab
Protocol: Simmu Device Control Protocol (SDCP)

## Approved decisions
- Enroll all owner-authorized devices.
- Simmu: autonomous routine administration; explicit owner approval for destructive/high-impact actions.
- ChatGPT and Gemini: read/diagnose freely; request explicit approval before every mutation.
- Android integration: ADB plus a companion agent, using explicit USB/Wireless Debugging authorization.
- Self-healing engine: enabled, with bounded actions, verification, cooldowns and rollback.
- Portable edition: temporary, consent-based friend-support sessions; no hidden persistence or unattended access.

## Inspected baseline (2026-11-21)
- kirxt-homelab: Ubuntu 24.04.5, Lenovo IdeaPad 330-15IKB, 11 GiB RAM, Docker, Tailscale.
- Simmu API: healthy at Tailscale-only 100.86.4.2:8787; existing approval queue, audit log, task engine, memory and allowlisted read-only tools.
- Existing Simmu backend regression suite: 66 tests passed.
- KiratsPC: Windows 11 Pro build 26300, i9-13900H, 15.6 GiB RAM, Intel Iris Xe, Tailscale.
- Android Platform Tools / ADB 37.0.3 present on KiratsPC; no Android device attached during inspection.
- Ollama worker endpoint at 100.98.67.23:11434 responds and lists qwen2.5:1.5b and qwen2.5:3b; Simmu /health currently reports pc_worker_online=false, so reconcile heartbeat logic.
- One failed systemd unit observed: systemd-networkd-wait-online.service. Investigate only; do not alter network configuration without approval.
- Desktop Commander reports 80% of this month's tool usage consumed; batch future inspections and minimize remote calls.

## Architecture
1. SDCP Core API on homelab: device registry, identity, enrollment, capability discovery, policy evaluation, approvals, audit and task orchestration.
2. Device agents: Windows service/user agent, Linux agent, Android companion + ADB adapter; later macOS.
3. Capability adapters: shell, processes, files, registry, services, software, updates, media/volume, display, GUI, hardware, network, Docker and backups.
4. AI connectors: Simmu autonomous policy; ChatGPT/Gemini approval-required policy; common typed tool schemas.
5. Portable edition: signed, versioned, self-contained user-launched bundle; ephemeral session token, short expiry, owner-visible consent, least privilege, no auto-start, no persistence; uninstall/cleanup on exit.
6. Self-healing: detect -> diagnose -> plan -> risk-check -> execute if policy permits -> verify -> rollback/escalate; rate limits and circuit breaker.

## Permission and safety model
- L0 read-only: all connected AIs.
- L1 reversible low-impact changes: Simmu autonomous; ChatGPT/Gemini require approval.
- L2 privileged/system changes: classify impact; explicit approval when elevated, broad or hard to reverse.
- L3 destructive/irreversible: explicit approval always, with exact target, impact, benefits, harms, backup/rollback, and one-time scoped authorization.
- Friend/portable sessions: device owner controls consent and approvals; Simmu's personal-device authority never transfers.
- Never expose arbitrary shell as an unrestricted public API. Use typed operations, policy-enforced execution, allowlists, signed agent updates and append-only audit.
- Require secure transport, per-device certificates/tokens, revocation, short-lived session credentials, replay protection and no public unauthenticated ports.

## Implementation phases
0. Planning and threat model; preserve current Simmu service and collect baseline.
1. Define SDCP v1 schema, capability manifest, identity/enrollment and policy engine; add tests.
2. Build Linux agent in observe-only mode; connect through Tailscale; validate health and audit.
3. Build Windows agent in observe-only mode; validate PowerShell inventory and session controls.
4. Add approval-gated mutation executor, snapshots/rollback and verified action results.
5. Add Simmu autonomous L1 policy and bounded self-healing workflows.
6. Add media/volume, GUI, software lifecycle, services, registry, network, Docker and hardware adapters.
7. Add Android ADB adapter after device authorization; companion app for supported controls.
8. Build friend-support portable edition with owner consent, temporary access and session expiry.
9. Add ChatGPT/Gemini MCP connectors with approval-required policy; run cross-agent security tests.
10. Expand to additional devices and later macOS.

## Immediate next work
- Map existing Simmu API implementation, auth middleware, approval endpoints, audit schema and test fixtures.
- Reconcile PC-worker heartbeat status and investigate failed networkd wait-online unit.
- Draft SDCP OpenAPI/tool schemas and threat model before changing production code.
- No existing Compose service, firewall, network, device setting, credential or agent configuration is to be changed as part of reconnaissance.

## Build progress update (2026-11-21)
- Added app/sdcp_core.py: SQLite device registry, allowlisted inventory heartbeat, capability observations, risk classifier (L0-L3), action proposal records and audit trail.
- Added sdcp_agent.py v0.2: Windows/Linux read-only inventory agent; one-time Simmu pairing; owner mode; portable friend mode requires local consent and runs only while the process is open.
- Added SDCP-Portable.ps1 and SDCP_README.md for temporary friend-support onboarding.
- Integrated authenticated API routes: GET /v1/sdcp/devices, POST /v1/sdcp/heartbeat, POST /v1/sdcp/session/close. Friend device-list visibility is limited to its paired label; portable close marks offline and revokes the temporary token.
- Updated Dockerfile to include sdcp_core.py. Simmu API rebuilt; /health returned status=ok.
- Regression suite: 72 tests passed after SDCP integration.
- Current deployment gate: Simmu Human Override is in lockdown. API requests to /v1/sdcp/devices return HTTP 423 human_override_lockdown. Do not bypass; owner must unlock through the Human Override control before pairing/enrollment.
- ADB on KiratsPC currently reports no attached devices. Android Platform Tools are installed, but OnePlus and Galaxy S24 are not visible to this host's adb devices -l at inspection time.
- No device has been enrolled yet; no remote command execution, registry editing, media control, software management or self-healing mutation is enabled. v0.2 remains observe-only.
- ChatGPT/Gemini/Claude MCP connectors and unrestricted device-operation adapters are not yet implemented. Self-hosting removes Desktop Commander quota dependence once agents/connectors are deployed, but does not remove network, host, model, API or platform limits.
- Backup before server.py changes: app/server.py.pre-sdcp-20261121.bak.
