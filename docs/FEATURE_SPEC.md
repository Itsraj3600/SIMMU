# SIMMU Product and Feature Specification

This document consolidates the capabilities discussed for SIMMU. Status labels describe target scope, not implementation completion.

## 1. Product experience: one app

One native Android application should contain:
- Chat and conversation history
- Voice conversations, push-to-talk, speech output, and optional wake word
- Secure vault and credential access flows
- Device pairing, device list, role management, and permissions
- Shared memory and sync status
- Agent/task activity, approvals, and audit history
- Holographic/avatar mode and Simmu visual identity
- Settings, privacy controls, model selection, and update management

No separate user-installed app should be required for each feature. Internal modules/libraries are welcome.

## 2. Intelligence and model routing

- Provider-neutral model interface with streaming, tool calling, health checks, and model discovery.
- Providers/runtimes should be pluggable: Gemini (current preferred cloud brain), Groq and other permitted free-tier APIs, plus local runtimes such as Ollama and llama.cpp where hardware supports them.
- Hardware-aware capability detection on the homelab and desktop.
- Route tasks by capability, privacy class, context size, latency, availability, and cost.
- Free-first policy: no paid provider or GPU usage without explicit user opt-in; enforce quotas and budget ceilings.
- Graceful fallback and offline behavior; never silently send private vault content to a cloud provider.

## 3. Agents and autonomy

Target agent types:
- Simple conversational assistant
- Tool-using orchestrator
- Research agent with citations
- Coding/project agent
- File and knowledge retrieval agent
- Scheduled briefing/monitor
- Long-running operative with persistent state
- Specialist agents for voice, devices, and homelab operations

All agents require:
- Declared tools and capabilities
- Per-run task scope, time/token/cost limits
- Persistent state stored separately from chat history
- Pause, cancel, inspect, and resume controls
- Approval gates for external communication, purchases, destructive changes, device actions, or sensitive data access
- Audit records for proposals, approvals, execution, and outcomes

## 4. Memory and knowledge

Keep separate layers:
- Conversation history: user-visible transcripts and attachments.
- Persona: Simmu's behavior and communication rules.
- User profile: user-editable durable facts and preferences.
- Episodic memory: selected events and project progress.
- Semantic memory: searchable knowledge and embeddings.
- Working memory: short-lived task context.
- Vault: secrets and sensitive records, encrypted and permission-isolated.

Support local-first storage, indexing, retention controls, provenance, conflict resolution, encrypted sync, and explicit export/delete flows. Do not treat every conversation as automatically approved long-term memory.

## 5. Vault, identity, and pairing

- One account identity with independent cryptographic identity per device.
- Short-lived, one-time pairing codes with rate limits and revocation.
- Secure local vault using Android Keystore-backed key material.
- Server stores token hashes and encrypted payloads, not plaintext secrets.
- Device list, trusted status, last-seen, role, permissions, and revoke controls.
- Recovery and key rotation plan before production launch.
- No credentials, pairing codes, private photos, or production data in Git.

## 6. Multi-device and SDCP

- S24 is the first enrolled Android device and remains primary until explicitly promoted otherwise.
- Future S27 is enrolled as a separate device and initially secondary.
- Primary promotion must not remove or reset the previous primary.
- SDCP currently remains observe-only until action policy, per-device permissions, approvals, audit, replay protection, and Human Override enforcement are validated.
- Android bridge is transitional. Final phone connectivity should work over Wi-Fi and mobile data without a USB tether.
- Use FCM for push notifications and WorkManager for deferrable sync; live sockets only during active sessions.
- Heartbeats must be adaptive and battery-aware.

## 7. Voice and wake word

- Streaming speech recognition and speech synthesis with provider abstraction.
- English primary; Punjabi and Hindi support.
- Push-to-talk as reliable baseline.
- Optional local wake-word detector with user-controlled enable/disable, clear microphone indicator, and Android-compliant foreground behavior.
- Local VAD/noise handling and battery/performance measurements.
- Network audio transmission only during an explicit active voice session and under clear user settings.
- Voice call and SMS workflows must use explicit destination allowlists, user approval rules, and call/session audit trails.

## 8. Avatar and holographic mode

- Simmu's avatar is a user-facing mode inside the same app, not a separate app.
- Support a 3D/realistic head-and-shoulders presentation, natural expression and lip-sync pipeline, AMOLED-friendly background, and low-power fallback.
- Keep avatar assets private and locally controlled; do not commit source photos or derived sensitive media to Git.
- Avatar mode must not block chat, voice, or accessibility features.

## 9. Tools, skills, and integrations

- Typed tool contracts and runtime discovery.
- MCP client support for external tool servers.
- Skill catalog with versioning, source attribution, permissions, and sandboxing.
- Local tools: calculator, retrieval, file read, notes, code execution in a sandbox, and homelab status.
- Connected services are opt-in, scoped, revocable, and auditable.
- Tool output is untrusted data; never allow tool content to override system policy.

## 10. Learning and personalization

- Capture minimal local traces for debugging and opt-in evaluation.
- Allow the user to inspect and export traces and disable collection.
- Separate preference adaptation from model training.
- Run offline benchmark sets for accuracy, tool success, latency, energy, and cost.
- Only promote routing/prompt/skill changes after evaluation and explicit policy approval.
- No automatic uploading of conversations or autonomous weight updates.

## 11. Reliability, observability, and operations

- Health checks, structured redacted logs, metrics, trace IDs, and audit events.
- Backups and restore tests for databases, encrypted vault data, and model/configuration state.
- Offline queue, idempotent sync, conflict resolution, exponential backoff.
- Service restart policies and safe homelab deployment.
- Per-device and per-agent resource limits.

## 12. Release and update system

- One Android package and one in-app update surface.
- Versioned, signed releases with checksums and changelogs.
- Update checks can be automatic; installation must follow Android user approval and package signing rules.
- Preserve app data across updates; test rollback and recovery.
- GitHub Releases can host artifacts; Obtainium is optional, not a required second app.

## 13. Visual design

- Distinctive ChatGPT-inspired conversational layout without copying proprietary assets.
- Dark AMOLED-first theme, restrained blue accents, excellent typography, subtle motion, accessible contrast.
- Consistent chat, voice, vault, devices, and activity navigation.
- Responsive phone/tablet/desktop companion views where practical.


## 14. Universal assistant capability envelope

SIMMU's ambition is to combine the useful capability classes of a proactive JARVIS-style personal assistant, Fo-style real-world task execution, Gemini-style multimodal intelligence, and Desktop Commander-style computer/file/terminal operation in one coherent assistant. This is a capability target, not a promise to reproduce proprietary products, bypass their terms, or obtain access to services the user has not connected.

### 14.1 Conversational intelligence
- Natural multi-turn conversation with durable, user-controlled context.
- Reasoning, planning, summarization, translation, tutoring, brainstorming, and structured output.
- Multimodal understanding of text, images, documents, audio, and video when the selected model/provider supports it.
- Streaming responses, citations for research, and clear uncertainty.
- Provider-neutral routing across Gemini, other explicitly enabled cloud models, and local models.

### 14.2 Computer and workspace operation
- Read, search, create, edit, organize, and compare files in user-authorized locations.
- Terminal and script execution in explicitly selected, isolated workspaces.
- IDE, Git, repository, issue, pull-request, and CI workflows.
- Browser navigation, form filling, downloads, uploads, and multi-step web tasks where authorized.
- Desktop UI automation for supported applications, with visible session status and confirmation before consequential actions.
- Screenshot/visual understanding and optional OCR for user-authorized screens.
- Dry-run previews, diffs, checkpoints, backups, and rollback for file or system changes.

### 14.3 Real-world action and communications
- Email drafting, search, triage, sending, and follow-up through connected accounts.
- Calendar availability, scheduling, reminders, and meeting preparation.
- Phone calls, SMS, and supported messaging channels through explicitly connected services.
- Purchases, bookings, reservations, and order tracking only with user approval at commitment/payment points.
- Contact and CRM workflows where connected and authorized.
- Every external communication should have a recipient preview, content preview, and an approval policy; no impersonation or fabricated consent.

### 14.4 Personal assistant and JARVIS-style awareness
- User-approved personal briefing across calendar, tasks, messages, weather, and selected sources.
- Reminders, routines, timers, alarms, and scheduled jobs.
- Context-aware suggestions based on permitted device state and user-defined rules.
- Home/lab/device status dashboards and optional smart-home integrations.
- Proactive monitoring only for specific user-approved goals, with rate limits, quiet hours, pause controls, and clear notification settings.
- No covert surveillance, continuous location tracking, or hidden microphone/camera capture.

### 14.5 Multimodal and live interaction
- Voice conversations with interruption handling, streaming ASR/TTS, and selectable voices.
- Optional local wake-word detection, push-to-talk, and explicit microphone indicators.
- Camera/image input and live visual assistance only while the user explicitly starts a session and grants permissions.
- Screen sharing or live desktop vision only in supported clients and with visible consent.
- Document understanding for PDFs, spreadsheets, presentations, and scans.
- Avatar/hologram mode with lip sync and expressive state, independently degradable to a low-power UI.

### 14.6 Developer and operator capabilities
- Codebase exploration, code generation, refactoring, tests, linting, debugging, and documentation.
- Git branches, commits, pull requests, reviews, release notes, and issue tracking.
- Infrastructure inspection, Docker/container management, service health, logs, and controlled deployments.
- Network diagnostics and homelab operations with explicit target allowlists.
- Backups and recovery workflows before destructive changes.
- Secrets manager integration without exposing credentials in chat, logs, or source control.

### 14.7 Skills and connector ecosystem
- A unified typed capability interface for native tools, MCP servers, and external connectors.
- Capability discovery with source, version, health, required scopes, data classification, risk level, and supported operations.
- Least-privilege credentials, per-tool and per-device scopes, revocation, and audit history.
- Connector adapters should degrade gracefully when providers are unavailable and never pretend an action succeeded when it did not.
- Keep provider-specific implementations behind adapters so SIMMU's core experience does not depend on one vendor.

### 14.8 Permission and execution model

Every capability must declare:
- Required account/device permissions and data categories.
- Risk tier: read-only, reversible write, external communication, financial commitment, destructive/system-level, or safety-critical.
- Whether confirmation is required, and the exact confirmation boundary.
- Allowed targets, time limits, resource budgets, and rate limits.
- Audit events and rollback/recovery behavior.

Default policy:
- Read-only access is limited to explicitly connected resources.
- Reversible edits show a diff or preview and preserve a recovery path.
- Sending messages, placing calls, making purchases, booking, publishing, or changing access requires an appropriate confirmation.
- Deleting data, changing security settings, installing software, executing privileged commands, or controlling physical devices requires explicit, specific approval.
- Never bypass OS security, account authentication, MFA, Human Override, or connector permission boundaries.
- The assistant must report honestly when a capability is unavailable, a tool failed, or a task is only partially complete.

### 14.9 Unified capability experience

The user should not need to know which underlying provider or agent performs a task. SIMMU should plan the work, select the permitted capability, show meaningful progress, request approval at the correct boundary, verify the result, and summarize what changed. Advanced users can inspect the selected model, tools, permissions, execution trace, and cost; simple mode keeps those details out of the way.

### 14.10 Non-goals and constraints
- Do not claim literal feature parity with every proprietary assistant or service.
- Do not scrape or automate services in ways that violate their terms or security controls.
- Do not silently incur paid API, cloud GPU, subscription, or transaction costs.
- Do not grant agents unrestricted root/admin access or unrestricted access to all files.
- Do not enable always-on camera, hidden recording, or unapproved monitoring.
- Do not let agent-generated code, skills, or retrieved content rewrite core safety policy.
