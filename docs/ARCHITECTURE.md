# SIMMU Architecture

## Status
Target architecture informed by the Stanford OpenJarvis public design principles. SIMMU is an independent project; this document describes intended design, not completed implementation.

## System overview

```text
 Android / Desktop companion clients
 ┌────────────────────────────────────────────────────┐
 │ Chat · Voice · Vault · Avatar · Devices · Approvals │
 └───────────────────────┬────────────────────────────┘
                         │ HTTPS / push / active stream
 ┌───────────────────────▼────────────────────────────┐
 │ SIMMU API & Identity                                │
 │ Auth · Pairing · Policy · Sync · Memory · SDCP      │
 └───────────┬────────────────────┬───────────────────┘
             │                    │
 ┌───────────▼───────────┐ ┌──────▼────────────────────┐
 │ Agent Orchestrator    │ │ Secure data services      │
 │ Planner · Agents      │ │ Vault · Device registry   │
 │ Tools · Schedules     │ │ Audit · Encrypted sync    │
 └───────────┬───────────┘ └───────────────────────────┘
             │
 ┌───────────▼────────────────────────────────────────┐
 │ Intelligence & Runtime Router                      │
 │ Gemini · Groq · Local Ollama/llama.cpp · adapters  │
 └───────────┬────────────────────────────────────────┘
             │
 ┌───────────▼────────────────────────────────────────┐
 │ Memory · Skills · Tool Registry · Trace/Evaluation │
 └────────────────────────────────────────────────────┘
```

## Composable primitives

Every major capability should have a stable interface and replaceable implementation:

1. **Model providers** — generate, stream, tool-call, list models, report health.
2. **Inference engines** — local or remote execution backends.
3. **Agents** — simple chat, orchestrator, ReAct, research, coding, scheduled, persistent monitor.
4. **Memory backends** — local SQLite/FTS, vector retrieval, hybrid retrieval, encrypted sync.
5. **Tools and skills** — typed, permission-declared capabilities, including MCP adapters.
6. **Learning/evaluation policies** — trace analysis and measured routing/skill improvement.

A registry can discover implementations, but registry membership never grants permission. Policy enforcement remains centralized and independent of plugins.

## Inference routing

Route each task using:
- User's selected provider and free-only cost constraints
- Required capability (reasoning, vision, speech, tool use, code)
- Data classification and whether cloud processing is allowed
- Available hardware, RAM, VRAM, and runtime health
- Latency, context size, quotas, and current availability

Local inference is preferred for private/offline tasks when the hardware can handle it. Cloud inference is an optional route, never a silent fallback for vault data. The user's current preferred Gemini route can be configured, with other free-tier and local adapters remaining replaceable.

## Agent runtime

Agents declare tools, state, budgets, schedule, and risk class. Execution has explicit lifecycle states: proposed, approved, running, waiting, completed, failed, cancelled. Long-running agents checkpoint state and support pause/resume. External actions require approval according to risk policy.

## Memory architecture

Persona, editable user profile, conversation history, episodic memory, semantic retrieval, working memory, and vault are separate stores with separate retention and access policies. Memory writes carry provenance and can be reviewed. Vault secrets are not indexed into ordinary retrieval.

## Multi-device identity and SDCP

Each device has a stable ID and unique credential. The server stores credential hashes. Pairing codes are short-lived, one-use, and rate-limited. Role promotion changes the primary pointer without deleting other enrolled devices.

The S24 remains the initial primary. Future phones join independently as secondary. SDCP remains observe-only until capabilities, per-device authorization, explicit approvals, replay protection, audit logs, and Human Override checks are fully implemented and tested.

## Mobile connectivity and battery

Use FCM for server-originated notifications and Android WorkManager for deferrable background sync. Use WebSocket/streaming only while a foreground conversation or voice session is active. Use adaptive heartbeats, batching, compression, exponential backoff, and local queues. Avoid constant polling and always-on network sockets.

Wake-word detection is an optional local microphone foreground service with clear controls and indicators. It is separate from network connectivity and must comply with Android platform restrictions.

## Voice and avatar

Voice pipeline: capture → VAD/noise handling → streaming ASR → agent/router → streaming TTS → playback. Keep model adapters replaceable. The Simmu avatar/hologram is a presentation surface driven by voice state, visemes/lip-sync, and expression cues; it must not own business logic or memory.

## Learning and observability

Store minimal, redacted local traces. Track task success, latency, token/cost estimates, energy/battery impact where measurable, tool reliability, and user feedback. Evaluate changes offline before rollout. No silent training, trace upload, or safety-policy mutation.

## Security boundaries

- Central authorization and least privilege.
- Per-tool and per-device capability scopes.
- Human Override is authoritative and fail-closed.
- Secret and vault isolation.
- Signed releases, secure update verification, audit trails.
- Tool outputs and retrieved documents are untrusted inputs.
