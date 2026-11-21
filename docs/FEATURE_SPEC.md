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
