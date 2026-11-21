# SIMMU Personal MCP Gateway

## Purpose
The personal MCP gateway is the primary integration point for SIMMU and authorised AI clients, including a ChatGPT connector where current account and connector configuration permit it. It is the policy-enforcing control plane, not merely another device agent.

## Deployment target
- Host: existing Ubuntu homelab (kirxt-homelab).
- Network: Tailscale-only private access initially; no public unauthenticated listener.
- Runtime: Python service alongside the existing SIMMU API, reusing existing auth, policy, audit and device registry.
- Transport: MCP Streamable HTTP for remote clients; stdio adapter for local development. Confirm SDK/protocol versions during implementation.
- State: existing SQLite-backed stores where appropriate; no extra infrastructure without measured need.
- Secrets: Docker secrets under /run/secrets; never Git, logs, tool outputs or chat.

## Trust model
1. Every AI client gets its own revocable identity and token; never share the homelab admin token.
2. Every device agent has a separate device identity and credential.
3. Tool discovery never grants execution permission.
4. Every tool passes through one policy gateway with client identity, device scope, risk level, approval state and audit correlation.
5. Human Override is authoritative. If unavailable, locked, or policy evaluation fails, write/control tools fail closed.
6. Tool outputs and files are untrusted data and cannot modify policy or grant permissions.
7. Read, reversible write, sensitive write and destructive/system-level operations have separate scopes.

## Initial tool surface

### Read-only first
- simmu.status: service health, version, enabled integrations and safe capability summary.
- devices.list: enrolled devices, role, last heartbeat and observe-only telemetry.
- devices.get_status: safe device health/telemetry.
- homelab.services: allowlisted Docker/service status (never secrets or arbitrary environment dumps).
- homelab.metrics: CPU, memory, disk and network summaries.
- tasks.list: task state and recent outcomes.
- audit.recent: redacted audit events visible to the requesting client.

### Controlled operations, only after policy tests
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
