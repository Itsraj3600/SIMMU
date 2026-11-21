# SIMMU Roadmap

Roadmap items are goals until implemented, tested, and documented. Work is organized by the repository's feature branches.

## Phase 0 — Project foundation
- [x] Private repository and development workstreams
- [x] README and MIT license
- [ ] CI, branch protection, dependency/security scanning
- [ ] Import existing homelab source after secret and personal-data review

## Phase 1 — Backend and SDCP consolidation (`backend`, `sdcp`)
- [ ] Migrate existing Simmu API and database schema
- [ ] Migrate SDCP registry, pairing, heartbeat, revocation, and primary-role API
- [ ] Preserve and run existing unittest suite
- [ ] Document API contracts, auth scopes, migrations, backup/restore
- [ ] Verify observe-only mode, Human Override, and fail-closed behavior

## Phase 2 — Composable AI core (`backend`, `voice-ai`)
- [ ] Define provider, inference engine, agent, memory, tool, and evaluation interfaces
- [ ] Implement runtime registries and capability discovery
- [ ] Add model catalog, hardware detection, health checks, and router policies
- [ ] Gemini adapter; optional Groq and local Ollama/llama.cpp adapters
- [ ] Enforce free-first quotas and prevent silent paid usage
- [ ] Add local-first fallback and offline behavior

## Phase 3 — Agent and skill platform (`backend`)
- [ ] Simple chat and multi-turn orchestrator
- [ ] Research, coding, retrieval, and file agents
- [ ] Scheduled monitor and persistent operative agents
- [ ] Skill registry, MCP integration, typed tools, and sandboxing
- [ ] Agent budgets, pause/cancel/resume, run state, and approval queue

## Phase 4 — Memory and vault (`backend`, `android-app`)
- [ ] Separate persona, profile, conversation, episodic, semantic, and working memory
- [ ] Local SQLite/FTS baseline and optional vector/hybrid retrieval
- [ ] Encrypted vault with Android Keystore-backed keys
- [ ] Encrypted multi-device sync, conflict resolution, retention, export, recovery
- [ ] Provenance and user-reviewable memory writes

## Phase 5 — Unified Android companion (`android-app`, `ui-design`)
- [ ] Single native app shell and ChatGPT-inspired visual system
- [ ] Chat, streaming responses, attachments, conversation history
- [ ] Pairing, device dashboard, role management, permissions
- [ ] Vault, memory controls, sync status, activity/approval centre
- [ ] Responsive tablet layout and accessibility

## Phase 6 — Voice and Simmu avatar (`voice-ai`, `android-app`)
- [ ] Push-to-talk, streaming ASR/TTS, English/Punjabi/Hindi
- [ ] Local VAD and noise handling
- [ ] Optional local wake-word foreground service with clear privacy controls
- [ ] Simmu avatar/hologram presentation, lip-sync, expression, low-power fallback
- [ ] Battery, latency, and audio privacy testing

## Phase 7 — Multi-device and mobile reliability (`sdcp`, `android-app`, `infra`)
- [ ] Replace USB-only bridge with authenticated internet connectivity
- [ ] FCM notifications and WorkManager background sync
- [ ] Adaptive heartbeat, offline queue, retry/backoff
- [ ] Keep S24 primary; enroll future S27 as secondary; test promotion without data loss
- [ ] Android permission onboarding and device revoke/recovery

## Phase 8 — Controlled actions and integrations (`sdcp`, `backend`)
- [ ] Capability allowlists and per-device policy
- [ ] Explicit approval for sensitive actions and external communication
- [ ] Audit proposals, approvals, execution, and results
- [ ] MCP and external service integrations with scoped, revocable credentials
- [ ] Human Override and fail-closed test suite

## Phase 9 — Learning, evaluation, and optimization (`backend`, `infra`)
- [ ] Local opt-in trace collection and redaction
- [ ] Benchmark task success, latency, cost, energy, battery, and reliability
- [ ] Offline evaluation harness and regression datasets
- [ ] Evaluate routing/skill/prompt updates before promotion
- [ ] No silent conversation upload, autonomous weight training, or safety-policy changes

## Phase 10 — Release and operations (`infra`, `android-app`)
- [ ] Signed, versioned GitHub Releases and checksums
- [ ] In-app update checks and user-approved Android installation
- [ ] Rollback, encrypted backup, restore, and disaster-recovery tests
- [ ] Homelab Docker deployment, health monitoring, log redaction, alerts

## Acceptance criteria
- One user-facing app for chat, voice, vault, pairing, sync, devices, and avatar.
- S24 remains enrolled and functional when additional devices join.
- Wi-Fi and mobile data work without permanent USB tethering.
- Background sync is battery-aware and transparent.
- Local inference and cloud routing are replaceable and governed by privacy/cost policy.
- No sensitive action executes without authorization and audit.
- No secrets or private personal data enter Git history.
