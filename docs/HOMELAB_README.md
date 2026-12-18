# Simmu — KIRXT Homelab

## Architecture
- Homelab is Simmu's always-on control plane and persistent home.
- Chat inference uses free cloud providers only (Gemini, Groq, Cloudflare) with automatic fallback. The homelab remains the always-on control plane and local memory store; no local Ollama worker is required.
- ASUS VivoBook and Samsung Galaxy S24 are independent voice/UI endpoints.
- Wake-word detection runs locally on each endpoint; standby audio is not streamed to the homelab.
- Voice sessions, orchestration, memory, integrations, and audit logs are hosted on the homelab.
- The VivoBook renders the optional holographic UI only while a session is active.
- The Galaxy S24 is intended to become the default digital assistant where Android/Samsung permits; background hotword support must be validated on-device.

## Gemini API credential
- Secret file: `/opt/homelab/secrets/simmu/gemini_api_key`
- Setup script: `/opt/homelab/compose/simmu/configure-gemini-key.sh`
- Run the script in a private SSH terminal as the `kirxt` user.
- Enter the key only into the hidden terminal prompt; never paste it into chat or commit it to Git.
- Expected permissions: directory `0700`, key file `0600`.
- Future Compose services should mount it as a read-only Compose secret at `/run/secrets/gemini_api_key`.

## Safety and deployment principles
- Do not modify existing homelab services or their networks without a specific need.
- Expose the Simmu API only through authenticated access (prefer Tailscale initially).
- Keep API keys and device credentials in `/opt/homelab/secrets/simmu/`; never commit secrets.
- Use persistent data under `/srv/homelab-data/simmu/`.
- Do not disable Bixby or Gemini until Simmu's mobile endpoint has been tested successfully.

## Planned services
1. API / session orchestrator
2. Persistent memory store
3. Voice-session gateway
4. Device authentication and pairing
5. Automation and approved tool execution
6. Optional web dashboard / hologram client


## Cloudflare Workers AI
- API token: `/opt/homelab/secrets/simmu/cloudflare_workers_ai_token`
- Account ID: `/opt/homelab/secrets/simmu/cloudflare_account_id`
- Initial free-plan test model: `@cf/zai-org/glm-4.7-flash`
- REST endpoint pattern: `https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/run/{MODEL_ID}`
- Credentials are stored separately with mode `0600`; secrets directory remains `0700`.
- Keep the account on Workers Free; do not enable paid billing or upgrade. Workers AI free allocation is 10,000 Neurons/day; free-plan usage beyond the allowance fails instead of upgrading automatically. Avoid models flagged as requiring paid billing.
- Last verification: small GLM-4.7-Flash REST request returned HTTP 200 and `success: true`.


## Simmu AI gateway (deployed)
- Container: `simmu-api`; Compose project: `/opt/homelab/compose/simmu/compose.yaml`.
- Current API base URL: `http://100.86.4.2:8787` (bound only to the homelab Tailscale interface).
- Health: `GET /health` (returns service status and provider count; no provider names or credentials).
- Chat: `POST /v1/chat` with a per-device bearer token and JSON `{"message":"...","conversation_id":"optional-id","mode":"reasoning|fast"}`.
- Reuse the returned `conversation_id` across devices to continue the same SQLite-backed conversation.
- Modes: `reasoning` prefers Gemini, then Groq, then Cloudflare; `fast` prefers Groq, then Cloudflare, then Gemini. Failed providers are skipped automatically.
- Optional `provider` can prioritize `gemini`, `groq`, or `cloudflare`; `strict_provider: true` disables fallback for diagnostics.
- Administrator API token: `/opt/homelab/secrets/simmu/simmu_api_token` (mode `0600`); it is not accepted by public device endpoints.
- Provider keys and Account ID are mounted read-only under `/run/secrets`; no API key is placed in environment variables or image layers.
- Conversation text is stored in `/srv/homelab-data/simmu/memory/simmu.sqlite3`; database file is mode `0600`. It is stored locally in plaintext; protect the host and its backups.
- Container hardening: non-root UID 1000, read-only root filesystem, dropped Linux capabilities, no-new-privileges, resource limits, and no request-body logging.
- The API provides authenticated text chat, shared conversation history, explicit long-term memory, and an allowlisted read-only skill execution engine. No arbitrary shell, device-control, phone, messaging, or write/automation actions are enabled.

## Verified provider models
- Gemini: `gemini-2.5-flash` (this is listed by the user's API key and successfully tested).
- Groq: `openai/gpt-oss-20b` (successfully tested; explicit User-Agent header required for this host's outbound requests).
- Cloudflare Workers AI: `@cf/zai-org/glm-4.7-flash` (successfully tested).
- Smoke tests: each provider returned HTTP 200; default routing selected Gemini; fast routing successfully fell back from Groq to Cloudflare; shared conversation history was recalled across requests.
- The API is currently Tailscale-only. A public Cloudflare Tunnel route is not configured; do not expose the current HTTP origin directly. Public use requires the planned HTTPS hostname, verified device authentication, and restricted origin routing.


## Private endpoint connectivity and public HTTPS plan
- Current API binding: `100.86.4.2:8787` on the homelab's Tailscale interface only.
- Current base URL: `http://100.86.4.2:8787`; health check: `GET /health`.
- The homelab's Cloudflare Tunnel daemon is running, but no verified public hostname route for SIMMU has been configured. Do not assume the API is reachable from the public internet.
- The Android 0.6.0 source is configured for `https://simmu.kirxt.xyz`; this hostname must not be used until its Cloudflare Tunnel route and HTTPS certificate are verified.
- The planned update host is `https://updates.kirxt.xyz`; it is not configured yet.
- Do not expose the current HTTP API directly through a public reverse proxy. Public access is permitted only after the HTTPS tunnel route is configured, device-token authentication is tested, and the origin remains restricted to the homelab.
- Cloudflare Tunnel should forward to the existing Tailscale-bound origin; do not bind the API to all host interfaces.

## Per-device authentication
- The administrator token remains stored separately but is no longer accepted by public device endpoints.
- The VivoBook device token remains separate.
- The previous Galaxy S24 token was revoked by replacing the server-side secret and recreating the API container. A new S24 credential has not yet been provisioned.
- Device tokens are mounted read-only into the API container and are never printed in logs.
- Backend tests verify that the administrator token is rejected by device endpoints and that a valid device token is accepted.


## Daily-life tools (first integration wave)
- Deterministic local clock/date using America/Toronto; no model guesswork.
- Current weather, 3-day forecast, humidity, feels-like temperature, wind, precipitation, sunrise/sunset, and air quality through Open-Meteo.
- Route estimates between named places through Open-Meteo geocoding + OSRM/OpenStreetMap. These are explicitly labelled non-live traffic estimates.
- Live traffic-aware route estimates are enabled automatically when /opt/homelab/secrets/simmu/tomtom_api_key contains a valid TomTom Routing API key. The key is mounted as a read-only Compose secret.
- Default home context: Thunder Bay, Ontario; timezone America/Toronto. Ask for another city in the request to override the default for weather.
- External service facts are fetched server-side per request and passed to the model only for that turn. No API credentials are sent to the model.
- Weather source: Open-Meteo (CC BY 4.0; attribution required). Traffic provider when configured: TomTom.


## Self-awareness and skill registry (implemented)
- Persistent identity profile is stored in SQLite and initialized with Simmu's approved project defaults.
- Authenticated endpoints: `GET /v1/self` (identity, runtime, capability counts, current limitations) and `GET /v1/skills` (the complete versioned skill catalog).
- `PATCH /v1/self` updates only allowlisted identity/presentation fields for authenticated paired devices; every change is recorded in `simmu_audit`.
- Explicit chat commands such as "change your name to Nova" and "call yourself Nova" update the display name and formal name locally, without a model guess. The command is accepted only from an authenticated device.
- The self profile is injected into each chat turn so Simmu can answer questions about her own identity and must distinguish implemented capabilities from planned capabilities.
- Skill catalog v1.0.0 contains 160 capability entries across 12 departments. Catalog entries are not claims of implementation: only verified capabilities are marked available; the rest remain planned.
- Identity edits cannot change autonomy, approval policy, credential access, or security boundaries.


## Permission and approval queue (implemented foundation)
- Authenticated endpoints: `POST /v1/approvals` creates a pending action request; `GET /v1/approvals` lists pending requests; `PATCH /v1/approvals/{id}` records an explicit `approved` or `rejected` decision.
- Approval requests and decisions are written to the audit log. A request can only be decided once.
- This is the approval and audit foundation only. It does not execute external actions; communications, device-control, and automation adapters must be connected separately before approved requests can run.
- Pending approval count is included in Simmu's self-profile.



## Reliability and latency guard (2026-11-15)
- Provider requests now have bounded per-attempt timeouts: Gemini 20 seconds; Groq 12 seconds; Cloudflare Workers AI 12 seconds. This prevents one stalled upstream from holding a request for the previous 45-second default per provider.
- Routing order remains Gemini-first for reasoning and Groq-first for fast mode, with configured-provider fallback.
- Core regression tests live in `tests/test_core.py` and use only Python's standard library.
- Run tests before deployment: `PYTHONPATH=app python3 -m unittest discover -s tests -v`.
- Deployment validation: `docker compose config -q`; then rebuild with `docker compose up -d --build simmu-api`; verify `curl http://100.86.4.2:8787/health` and container health.
- Current verified test count: 11 passing.



## Explicit long-term memory (2026-11-15)
- Hybrid memory now combines the recent SQLite conversation window (short-term context) with a separate persistent `memory_facts` table (long-term user facts).
- Simmu only stores facts when the user explicitly says `Remember that ...` or `Save this to memory: ...`; there is no silent auto-save.
- Supported voice/chat commands: `Remember that ...`, `What do you remember about ...?`, `Show my memories`, and `Forget ...`.
- Relevant long-term facts are retrieved by Unicode-aware keyword overlap and injected as context, not instructions.
- Passwords, PINs, API keys, tokens, secrets, SIN/SSN, credit-card and security-question data are rejected.
- Forget only deletes an unambiguous exact phrase match; ambiguous matches are shown and nothing is deleted.
- Save/forget operations are audited without copying the remembered fact into the audit record.
- Cross-device memory synchronization and encrypted cloud backup remain future work; current memory is local SQLite.
- Tests cover save, retrieval, Punjabi search, sensitive-data rejection, ambiguous deletion and command parsing.


- Backend regression count after the skill execution engine: 28 passing tests across discovery (2026-11-15); `tests/test_core.py` also runs directly with 18 passing tests.

## Skill execution engine — first wave (2026-11-15)
- New module: `app/skill_executor.py`; it exposes a fixed allowlist of five read-only tools: `system.status`, `skills.list`, `skills.search`, `approvals.pending`, and `memory.search`.
- Authenticated discovery: `GET /v1/tools`. Authenticated execution: `POST /v1/tools/execute` with JSON `{"tool_id":"skills.search","args":{"query":"Docker"}}`.
- The chat endpoint also routes a small set of unambiguous commands locally: “check Simmu status”, “show my skills”, “search skills for Docker”, “show pending approvals”, and “search my memories for homelab”.
- Tool calls are recorded in `simmu_audit` by tool ID only; search arguments and returned personal data are not copied into the audit record.
- Strict allowlist and argument validation reject unknown tools, extra arguments, and non-object argument payloads. No shell, dynamic code, arbitrary URL, file write, device-control or external communication handler exists in this executor.
- All 28 tests pass with unittest discovery; direct core test run passes 18 tests. The module is included in the container image.

## Autonomous task engine — lifecycle foundation (2026-11-18)
- New module: `app/task_engine.py`; persists tasks, objective, plan, evidence, attempt count, timestamps and append-only lifecycle events in local SQLite.
- Authenticated API: `POST /v1/tasks` creates a queued task; `GET /v1/tasks` lists tasks; `PATCH /v1/tasks/{id}` advances a task through explicit states; terminal states cannot be reopened.
- Lifecycle: queued, researching, planning, awaiting_approval, executing, testing, troubleshooting, verified, failed, cancelled.
- A task cannot be marked verified without explicit evidence. State transitions are validated and every transition is recorded.
- Important limitation: this is task tracking and state integrity, not yet an autonomous research or execution agent. No shell or arbitrary command execution was added.
- Verified on the homelab: 39 unit tests pass; Docker image builds; container recreated and reports healthy; authenticated create/list/transition API smoke tests passed and temporary test records were removed.

## Privacy gateway prototype (2026-11-18)
- New module: `app/privacy_gateway.py`; fail-closed decision helpers for future public-research-only integrations.
- External sharing requires explicit per-request approval, a single-line public question under 1,200 characters, and rejection of common credential, email, IP, SIN/SSN, local-path and numeric-identifier patterns.
- Chat history, long-term memory, credentials, host data and tool output are always denied by the helper; the helper does not attempt to sanitize arbitrary private context into something safe.
- Six unit tests validated the original policy prototype. The production integration is documented below: local-first chat is connected, and the cloud path receives only an explicitly approved sanitized current question. See the integration section for the remaining client and deployment caveats.
- Hardware reconnaissance: the homelab is an i3-7100U with 11 GiB RAM and no NVIDIA GPU; KiratsPC reports an i9-13900H, 16 GiB RAM and Intel Iris Xe graphics. This supports testing a small quantized local model, but performance and usable context must be benchmarked before selecting it.


## Inference architecture — cloud-only (current)
- Simmu chat uses the configured free cloud providers (Gemini, Groq, Cloudflare) with automatic fallback.
- The homelab remains the always-on control plane, private SQLite memory store, and integration gateway. KiratsPC is used for desktop access through QuickDesk, not as an AI inference worker.
- Local model runtimes and local model routing are not required. No Ollama service, package, container, or model is part of the active deployment.
- Historical hybrid-compute experiments from 2026-11-18 are retired; their old worker address, environment variable, and model benchmark details are not current configuration.
- Recent chat context may be sent to the selected cloud provider for inference; local long-term memory, profile, and tool results remain on the homelab.


## Personal Vault — encrypted storage foundation (2026-11-20)
- Added authenticated `GET /v1/vault/records` and `POST /v1/vault/records` endpoints for opaque encrypted records.
- The API accepts only AES-256-GCM envelopes with a 12-byte nonce, versioned key metadata, bounded payload sizes, and UUID record IDs. Record contents and labels must be encrypted by the trusted client before upload.
- The backend stores ciphertext only. It does not receive a master passphrase, biometric, encryption key, or plaintext credential; vault data is not injected into chat history or sent to model providers.
- Android Keystore wrapping, biometric unlock, passphrase recovery, client-side AES-GCM encryption/decryption, credential autofill/use approvals, Gmail OAuth, and phone/SMS/call adapters are not implemented yet. No vault records or credentials have been added.
- Record deletion is intentionally not exposed until the approval-bound deletion flow is implemented.

## Galaxy S24 companion — vault prototype installed (2026-11-21)
- Native Kotlin Android application source: `android/`; package `xyz.kirxt.simmu`; min Android 11 / API 30; target API 35.
- Built with JDK 17, Gradle 8.10.2, Android SDK 35; debug APK: `android/app/build/outputs/apk/debug/app-debug.apk`.
- Installed on the paired ADB target `SM-S921W` (Galaxy S24). Verified the app launches without a fatal exception and the phone can reach the private homelab API port over the tailnet.
- Current prototype features: one-time device pairing; device token encrypted using a non-exportable Android Keystore AES key; vault data key protected by biometric-authenticated Android Keystore AES-GCM; recovery wrapping via PBKDF2-HMAC-SHA256 (310,000 iterations) and AES-GCM; client-side AES-256-GCM encryption/decryption; encrypted contact/password/secure-note record creation and sync; manual lock; screenshots blocked with FLAG_SECURE; vault key wiped on activity stop.
- The server stores only ciphertext, nonce, algorithm and key version. It cannot search record titles or contents. Vault records are not sent to Simmu's model.
- The user must enter a one-time pairing code directly in the S24 app and create a unique recovery passphrase. Never send the recovery passphrase through chat. Keep an offline copy in a secure place.
- Prototype limitations: no automatic contact import, password autofill, account login execution, SMS/MMS/call integration, call recording, Gmail OAuth, multi-account mail, secure delete workflow, or encrypted backup/restore yet. No permissions for contacts, SMS, call logs, or microphone are requested by this first APK.
- Debug APK is for controlled personal testing only; it is not a production/release-signed app. Validate biometric and recovery flows on-device before storing real credentials. Use a unique strong recovery passphrase.
