# Simmu VivoBook Endpoint

Initial Windows desktop UI scaffold.
- Manual session start/end and explicit standby indicator.
- Health check and authenticated text chat over the private Tailscale-only API.
- Reads only the VivoBook-specific token from `device.token`.
- No microphone capture, audio recording, streaming, or wake-word detection is enabled in this build.

Run with `python simmu_client.py`.

Pairing: place the VivoBook-only bearer token in `%LOCALAPPDATA%\KIRXT\Simmu\device.token`. Do not share the file or use the admin token.

Next build: local offline wake-word detection, active-session audio input/output, then the avatar renderer. Standby microphone audio must never be sent to the homelab.



## Smart AI routing update (2026-11-15)
- The desktop client now selects the fast provider route for short everyday requests and the reasoning route for complex, long, or analysis-oriented requests.
- The desktop HTTP request timeout is 55 seconds so it can wait for bounded provider fallback from the homelab gateway.
- Routing helper regression tests: `python -m unittest discover -s tests -v` (4 passing).
- These source changes take effect after restarting the desktop client. The currently running session was left uninterrupted.



## Windows phase-1 validation (2026-11-15)
- Ran the package's isolated clean-test workflow on this PC using Python 3.14.10 / Windows 11.
- The package preflight passed, including model checksum and required dependency validation.
- All 73 phase-1 audio-engine tests passed in the isolated test environment (20.76 seconds test runtime).
- The separate read-only live-environment preflight also passed: Python 3.14.10, Silero ONNX session, Vosk, ONNX Runtime, CTranslate2, Faster-Whisper, Sherpa-ONNX, and input device 12 (2 channels, 48 kHz).
- This does not replace a live microphone diagnostic or a real speech-quality test. The existing wake listener is currently running, so it was not interrupted to run a second capture session.


## Read-only Windows PC agent (2026-11-15)
- Added `pc_agent.py`, a local allowlisted inspection module using psutil and read-only Windows uninstall-registry queries.
- Supported exact commands: `pc status`, `show disk space`, `show running processes`, `show installed apps`, and `pc help` (also documented aliases).
- These requests are intercepted by the desktop client and handled locally; they are not sent to the homelab AI provider.
- Unknown commands are not executed. The authenticated local bridge remains read-only: no shell, PowerShell, file writes, process termination, or configuration changes are exposed through it. The desktop client separately supports exact-match app/folder opening through a fixed allowlist.
- Current full Windows suite: 24 passing tests, including PC allowlisting, bridge single-instance protection, audio-pipe handling, wake-listener modes and smart-routing. Python compilation passed.
- The desktop client has been restarted with the latest code. Local wake-word standby is active; Ctrl+Shift+Space starts an active voice session.


## Desktop activation and session mode — 2026-11-16
- Added the Windows global shortcut `Ctrl+Shift+Space`; it brings Simmu forward and activates the voice session.
- The wake listener now supports an explicit `--active` mode. The Start Session button and global shortcut switch from wake-word standby to active speech capture; End Session returns to local wake-word standby.
- Listener shutdown now waits for the child process and closes its handles. The stdout gate safely detaches if the UI closes its pipe.
- Verified the global hotkey by injecting the key chord: the listener restarted in active mode and reported `SIMMU_ACTIVE_READY` and `MIC_READY:WASAPI`. Restarted the client afterward into standby mode.
- Current Windows Python suite: 24/24 passing; `compileall` passes.
- The current desktop client is still a Python/Tkinter native window. System-tray integration, automatic login startup, and the complete Xojo UI are still outstanding.

- Added exact-match local launch actions for Calculator, Notepad, File Explorer, Task Manager, Windows Settings, Chrome, VS Code and Xojo, plus the user's standard folders and Simmu project folder. These use Windows ShellExecute on fixed targets only; no arbitrary paths, shell commands, file edits or deletes are exposed.


## Background desktop operation — 2026-11-16
- Added a Windows notification-area tray icon with Show Simmu, Start/End voice session, Pause/Resume wake and Exit actions. Closing the window now hides it to the tray instead of stopping the assistant.
- Verified tray initialization, hidden-window state and global hotkey operation from the tray. The wake listener returned `MIC_READY:WASAPI` after startup.
- Created the current-user Startup shortcut `Simmu.lnk`. It launches the Python desktop client with `--minimized`, so Simmu starts at sign-in and stays in the tray.
- Added the free `pystray` and Pillow packages for the tray icon.


## Android companion — 2026-11-16
- Separate native Android project created at `D:\Projects\Android-Studio\Simmu-Android`.
- Added encrypted device-token storage, Tailscale API chat, a native Android VoiceInteractionService/SessionService, on-device-only speech recognition, TTS, and Punjabi/Hindi voice UI resources.
- `assembleDebug`, `testDebugUnitTest`, and `lintDebug` pass; APK signature verification passes. The APK is debug-signed and not yet installed on the S24.
- Private tailnet download: `http://100.98.67.23:8789/Simmu-Android-debug.apk` (PC Tailscale IP; server is bound only to that interface).
- Manual S24 token entry is used for this first build; token is encrypted on-device with Android Keystore. Always-on Android wake word remains future work; system assistant gesture/side-key invocation is implemented.
