# SDCP v0.2 – early access
This build is a self-hosted, Tailscale-oriented inventory and enrollment foundation.

## Current capabilities
- Authenticated device pairing using the existing Simmu one-time pairing-code flow.
- Read-only inventory heartbeat for Windows and Linux.
- Device registry and heartbeat history in the Simmu SQLite database.
- Risk classification and action-proposal data model.
- Temporary portable friend session with local consent, no installation, in-memory credential, and best-effort close/revocation.
- No remote shell, file modification, registry changes, app installation, media controls, or device mutation is enabled yet.

## Enroll KiratsPC or another owner device
1. An administrator issues a one-time pairing code with the exact device label.
2. Run: python sdcp_agent.py --server http://100.86.4.2:8787 --pairing-code CODE --name "KiratsPC" --interval 60
3. For persistent owner enrollment, add --token-file PATH to save the device-scoped credential with restrictive file permissions.
4. Stop with Ctrl+C. Owner credentials remain active until revoked.

## Portable friend session
1. The owner issues a one-time pairing code whose device label begins with Friend Session: .
2. Copy sdcp_agent.py and SDCP-Portable.ps1 to the friend's PC.
3. The friend launches SDCP-Portable.ps1 locally, enters the server URL and one-time code, and confirms consent.
4. The session runs only while the script is open. Ctrl+C attempts to close the session and revoke the temporary credential.
5. If the session is interrupted, the owner must revoke its device credential. Never share an owner/admin token.

## Security
- Portable mode requires local explicit consent.
- Friend tokens are scoped to the exact paired device label and device-list visibility is restricted to that device.
- Device inventory is allowlisted and excludes environment variables, user files, process command lines, and secrets.
- All agents report in observe-only mode. The server does not execute commands from agent payloads.
- Use Tailscale or another authenticated private network; do not expose the HTTP origin publicly.
