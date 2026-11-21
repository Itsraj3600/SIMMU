# OpenJarvis Research Review for SIMMU

**Source reviewed:** Stanford Hazy Research / Scaling Intelligence Lab's OpenJarvis public project and documentation.  
**Upstream:** https://github.com/open-jarvis/OpenJarvis  
**Project site:** https://openjarvis.stanford.edu/  
**Review date:** 2026-11-21

## What OpenJarvis contributes

OpenJarvis describes a local-first personal AI framework built around five composable primitives:

1. **Intelligence** — model catalog and model selection.
2. **Engine** — interchangeable inference runtimes and providers.
3. **Agents** — single-turn, tool-using, multi-step, scheduled, and persistent agent patterns.
4. **Tools and memory** — tools, retrieval, persistent local state, and external MCP integrations.
5. **Learning** — interaction traces and evaluation-driven improvement.

Its design documentation emphasizes pluggable interfaces, runtime registries, offline-first operation, and measuring quality alongside latency, energy, compute, and cost. Its agent documentation also distinguishes persistent persona context from searchable retrieval memory.

## Ideas adopted for SIMMU

| OpenJarvis idea | SIMMU adaptation |
|---|---|
| Pluggable primitives | Stable interfaces for model providers, runtimes, agents, memory stores, tools, and learning policies |
| Registry-driven extensions | Capability registry with explicit enablement, versioning, and permission metadata |
| Local-first inference | Local model path on homelab/desktop; cloud providers are optional and policy-routed |
| Hardware-aware engine choice | Detect CPU, RAM, GPU/VRAM, accelerator availability, and choose a compatible model/runtime |
| Multiple agent patterns | Chat, orchestrator, research, coding, scheduled monitor, and persistent operative agents |
| Persona files | Separate editable persona/profile context from searchable long-term memory |
| Tool/MCP ecosystem | Typed tools with scoped credentials, risk levels, approvals, and audit trails |
| Trace-driven learning | Privacy-filtered traces, opt-in feedback, offline evaluations, and reversible policy tuning |
| Energy/cost evaluation | Record latency, token use, energy estimates where measurable, provider cost, and task success |
| Offline-first | Local chat, cached memory, local tools, and queued sync when disconnected |

## What SIMMU should not copy blindly

- OpenJarvis is a framework, not the complete SIMMU product. SIMMU additionally needs a unified Android companion, secure vault, multi-device identity, SDCP, phone permissions, push sync, and the Simmu holographic/avatar experience.
- Local inference on every phone is not a requirement. The S24 should prioritize battery and can use the homelab or approved cloud inference; local mobile inference is optional and hardware-dependent.
- Learning must not silently train on private conversations, upload traces, alter model weights, or change safety policies. Any trace sharing, optimization, or profile learning must be opt-in, inspectable, deletable through supported data controls, and evaluated before deployment.
- Tool execution must not inherit broad shell, file, or device permissions by default. Each capability needs a narrow scope and approval policy.
- OpenJarvis source code and documentation remain under their own license. SIMMU adopts architectural ideas, not copied implementation code. Any future code reuse must receive a separate license and dependency review.

## SIMMU architectural decisions inspired by this review

1. Define provider/runtime/agent/memory/tool interfaces before multiplying implementations.
2. Use registries for extension discovery, but keep security policy outside plugin-controlled code.
3. Keep persona, profile, episodic memory, semantic retrieval, and conversation history as distinct data classes.
4. Route work based on capability, privacy class, connectivity, latency, available hardware, and the user's free-only cost preference.
5. Make scheduled and continuous agents explicit, observable, pausable, and bounded by budgets and permissions.
6. Build an evaluation harness before enabling automated prompt or routing optimization.
7. Treat energy, battery impact, latency, cost, and reliability as first-class product metrics.

This is an independent design review, not an endorsement or affiliation with Stanford or OpenJarvis.
