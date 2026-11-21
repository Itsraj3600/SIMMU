# SIMMU Personal MCP Gateway

## Purpose
The personal MCP gateway is the primary integration point for SIMMU and authorised AI clients, including a ChatGPT connector where current account and connector configuration permit it. It is the policy-enforcing control plane, not merely another device agent.

## Current implementation status
- Implemented in this branch: minimal Streamable HTTP MCP server, bearer authentication middleware, health endpoint, safe status tool, and read-only device-list adapter to the existing SDCP API.
- Not yet implemented: per-client token registry/scopes, central Human Override adapter, approval-bound mutations, terminal/filesystem/browser controls, Windows/Android agent RPC, audit adapter, and external ChatGPT connectivity.
- This first release deliberately exposes no mutating tools.

## Deployment target
- Host: existing Ubuntu homelab (kirxt-homelab).
- Network: Tailscale-only private access initially; no public unauthenticated listener.
- Runtime: separate Python service alongside the existing SIMMU API.
- Transport: MCP Streamable HTTP at /mcp; health at /healthz.
- State: existing API and SDCP stores; no duplicate device registry.
- Secrets: Docker secrets under /run/secrets; never Git, logs, tool outputs or chat.

## Required Docker secrets
- simmu_mcp_client_token: a dedicated random bearer token for the first MCP client. Do not reuse the admin or device token.
- simmu_api_token: existing backend service token used only for the internal SDCP read adapter.

Set SIMMU_API_BASE_URL to the internal API URL if it differs from http://simmu-api:8787. Install dependencies from requirements.txt and start with python -m simmu_mcp.server. Do not expose the listener publicly. Restrict it to the homelab/Tailscale network and configure firewall rules before any remote-client test.

## Trust model
1. Every AI client gets its own revocable identity and token; never share the homelab admin token.
2. Every device agent has a separate device identity and credential.
3. Tool discovery never grants execution permission.
4. Every tool passes through one policy gateway with client identity, device scope, risk level, approval state and audit correlation.
5. Human Override is authoritative. If unavailable, locked, or policy evaluation fails, write/control tools fail closed.
6. Tool outputs and files are untrusted data and cannot modify policy or grant permissions.
7. Read, reversible write, sensitive write and destructive/system-level operations have separate scopes.

## Implemented read-only tools
- simmu_status: gateway mode and upstream API reachability.
- devices_list: enrolled devices from the existing SDCP endpoint.

## Planned read-only tools
- homelab.services: allowlisted Docker/service status (never secrets or arbitrary environment dumps).
- homelab.metrics: CPU, memory, disk and network summaries.
- tasks.list: task state and recent outcomes.
- audit.recent: redacted audit events visible to the requesting client.

## Controlled operations, only after policy tests
- tasks.propose, tasks.approve, tasks.cancel.
- files.list, files.read, files.write restricted to explicit workspace roots; write uses preview/diff and approval.
- terminal.run restricted to named command profiles and sandbox/workspace; no arbitrary root shell.
- homelab.service_action restricted to named services and explicit start/stop/restart approval.
- device.action only for implemented device capabilities, per-device scope and explicit approval.
- browser.session and external service tools only through separately connected, scoped adapters.

No catch-all shell, unrestricted filesystem, arbitrary ADB, arbitrary PowerShell, credential retrieval, or unrestricted remote-control tool is exposed.

## Risk levels
- L0: safe status and read-only data.
- L1: reversible changes in a dedicated workspace; preview and user policy.
- L2: external communication, account changes, device settings, service restarts or sensitive data access; explicit approval.
- L3: destructive, security-sensitive, privilege, identity, vault, firewall, remote access or Human Override changes; explicit confirmation, backup/recovery plan and audit. Some actions remain prohibited.

## Request lifecycle
authenticate -> identify client -> resolve tool -> validate schema -> evaluate policy + Human Override -> require approval if needed -> execute least-privilege adapter -> redact result -> audit outcome -> return

Approvals must be bound to the exact tool, arguments, target device and expiry; changed arguments require new approval. Include idempotency keys and replay protection for mutations.

## ChatGPT access
A running MCP endpoint on a private Tailscale address is not automatically reachable by ChatGPT's hosted connector. Integration must use a supported remote MCP/custom app connection and an authenticated HTTPS endpoint ChatGPT can reach. Do not expose the homelab directly to the public internet merely to make this work. Evaluate a narrowly scoped authenticated relay/tunnel or supported connector path; verify current product support and account availability before promising connectivity. Once connected, ChatGPT sees the same policy-filtered catalog, with its own client identity and audit trail.

## Implementation sequence
1. Inspect existing API, Human Override enforcement, auth, audit and SDCP code; map real versus planned behavior.
2. Add MCP adapter calling existing services; do not duplicate device-control logic.
3. Implement client identity, scoped tokens, request limits, redaction and protocol tests.
4. Expose read-only tools first and verify from a local MCP client.
5. Add approval-bound task proposals and controlled write tools one family at a time.
6. Connect Ubuntu, Windows and Android agents. Keep Android observe-only until native permissioned action support exists.
7. Configure ChatGPT connector only after secure reachable transport is validated.
8. Add deployment, rollback and operational checks.

## Acceptance criteria
- MCP initialize, tools/list and tools/call work with selected protocol transport.
- Unauthenticated, expired, revoked, wrong-client and wrong-scope requests are rejected.
- Human Override lockdown blocks every mutation even if an AI client asks directly.
- Every tool call has a redacted audit event and correlation ID.
- No secrets appear in resources, tool descriptions, errors or logs.
- Read-only tools work without Desktop Commander after deployment.
- ChatGPT access is verified end-to-end using its own restricted client identity before being described as connected.
