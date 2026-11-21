# SIMMU

**A private, multi-device personal AI assistant ecosystem.**

SIMMU brings conversational AI, secure vault capabilities, synchronized memory, voice interaction, and device-aware automation into one coherent experience.

> Project status: foundation and architecture in progress. Roadmap items are goals, not claims of completed implementation.

## Principles

- **One companion app:** chat, voice, vault, pairing, sync, device management, and settings in one application.
- **Privacy first:** minimize data collection, encrypt sensitive local data, never commit credentials, and make permissions explicit.
- **Multi-device by design:** each device has its own identity and credentials; primary-role changes never delete secondary devices.
- **Battery-aware:** prefer platform push notifications and scheduled background work over permanent polling.
- **Human control:** sensitive actions require explicit authorization; safety locks and approval gates are never bypassed.
- **Maintainable releases:** test, document, sign, and verify releases.

## Planned capabilities

| Area | Scope |
|---|---|
| Android companion | Unified chat, voice, vault, pairing, sync, settings, device controls |
| Backend | API, identity, encrypted sync, memory, policy enforcement |
| SDCP | Secure Device Control Protocol, enrollment, telemetry, roles, audited proposals |
| Voice | Speech input/output, local wake-word option, conversation sessions |
| UI | Accessible dark AMOLED interface with distinctive conversational design |
| Infrastructure | Reproducible homelab deployment, backups, monitoring, recovery |
| Releases | Versioned builds, signing, release notes, safe update flow |

## Repository layout

```text
SIMMU/
├── android/              # Unified Android companion
├── backend/              # API and server services
├── sdcp/                 # Secure Device Control Protocol
├── voice/                # Speech and wake-word components
├── docs/                 # Architecture, decisions, operations, roadmap
├── infra/                # Deployment and infrastructure
├── tests/                # Cross-component tests
├── .github/              # CI and contribution workflows
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
└── LICENSE
```

Existing homelab prototypes will be integrated deliberately after review. The repository must not contain secrets, production databases, private photographs, or personal records.

## Branch strategy

- `main`: stable reviewed integration baseline.
- `develop`: active integration.
- `android-app`: unified Android application.
- `backend`: API, memory, vault, and synchronization.
- `sdcp`: device enrollment, identity, roles, and protocol.
- `voice-ai`: speech, audio pipeline, wake-word work.
- `ui-design`: visual system and interaction design.
- `infra`: deployment, operations, backups, monitoring.
- `docs`: project documentation and architecture decisions.

Develop in the relevant workstream branch, test, and merge through pull requests. Branches are workstreams, not independent products.

## Security

Never commit API keys, passwords, access tokens, pairing codes, private keys, device credentials, personal records, private photos, database dumps, or production configuration. See [SECURITY.md](SECURITY.md).

## License

This repository uses the MIT License. See [LICENSE](LICENSE).

## Current implementation notes

The existing Simmu homelab prototype includes an API and an observe-only SDCP implementation with a USB Android bridge prototype. The bridge is not the intended final phone architecture. Migration must preserve behavior, tests, and security boundaries while removing secrets and machine-specific state.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/ROADMAP.md](docs/ROADMAP.md).
