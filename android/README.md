# SIMMU Android — KIRXT companion

Native Android companion for the private SIMMU homelab assistant.

## Current security baseline (v0.6.1, not distributed)

- HTTPS-only API target: `https://simmu.kirxt.xyz`.
- HTTPS-only update manifest target: `https://updates.kirxt.xyz/simmu/update.json`.
- Android cleartext traffic is disabled globally and the network security configuration trusts system CAs only.
- API requests reject redirects and require HTTPS.
- The app no longer requests permission to install APKs. Update links open in the browser; Android's installer handles the user-approved installation.
- Notification-reading service and notification-content cache were removed from the app.
- Device token is encrypted at rest with AES-GCM and a non-exportable Android Keystore key.
- The Galaxy S24's previous API credential has been revoked by rotating its server-side secret. A new app credential has not yet been provisioned.
- The administrator API credential is not accepted by public device endpoints.
- No shell execution, dynamic code loading, or Android Accessibility Service is implemented.

## Release signing

A unique 3072-bit RSA release key is stored outside this project under the current Windows user's protected `.simmu-keys` directory. Its password is DPAPI-protected for that Windows account.

Build a signed release on the same Windows user account:

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force
.\build-secure-release.ps1
```

The script runs a clean release build, unit tests and lint, verifies the APK signature, prints the APK SHA-256 and packaged permissions, and clears signing environment variables. It does not publish or install the APK.

Do not copy the keystore or DPAPI password file into source control, cloud storage, chat, or the APK. Keep secure backups of the keystore; without it, Android cannot accept in-place updates signed as the same app.

## Developer build

Requirements:
- Java 17
- Android SDK platform 35 and build-tools 35.0.0

```powershell
$env:JAVA_HOME = 'D:\Softwares\Temurin-17.0.21\jdk-17.0.21+9'
$env:ANDROID_HOME = 'D:\Softwares\AndroidStudioAdditionals'
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
.\gradlew.bat assembleDebug testDebugUnitTest lintDebug
```

Debug APK output: `app/build/outputs/apk/debug/app-debug.apk`.

## Current verification

- Release build: successful.
- Release APK signature: verified with APK Signature Scheme v2.
- Signer certificate SHA-256: `5edb678006dd78795444c9ca683cf313c9c2d277ff71a019a99cf4b49b359def`.
- Release APK SHA-256: `b490a6d7ce511bd897e51bbf44a1b2bffdcccfc090cae59ae92101287e10f46c`.
- Backend tests: 30 passed.
- Android unit tests and lint: successful.
- Packaged app permissions: INTERNET, RECORD_AUDIO, CAMERA, CALL_PHONE and READ_CONTACTS, plus AndroidX's generated non-exported receiver permission.

## Not ready for installation

The HTTPS public-hostname routes for `simmu.kirxt.xyz` and `updates.kirxt.xyz` are not configured or verified. The backend API remains reachable only through the homelab's Tailscale interface at this stage.

A new short-lived pairing flow and device credential still need to be provisioned. The release APK has not been installed on the Galaxy S24 or submitted for a Play Protect review. Do not reinstall any SIMMU APK until the security review and Play Protect issue are resolved.

## Current functional limitations

- The Android app provides chat and the native assistant invocation framework.
- A custom always-listening "Hey Simmu" wake-word detector is not implemented yet.
- On-device speech recognition requires a supported language model installed on the phone; audio is not streamed to the homelab for standby detection.
- Some phone actions require explicit Android runtime permissions.
- Notification-reading capability is intentionally absent from this security-focused build.
- App updates are checked automatically, but the update service is not live yet. Downloads will open in the browser and require Android's normal installation approval.


## Hybrid inference consent (2026-11-18)
- Chat requests include `allow_cloud` (default false). The checkbox in the composer is off by default and applies to the next message only.
- When enabled, the backend may send only a single-line, sanitized public question to a configured cloud provider if the KiratsPC worker is offline. Conversation history, memories, profile, live tool context and credentials are never included.
- Sensitive or identifying content is blocked even when the checkbox is enabled. The checkbox resets after each send.
- When the PC is offline and consent is not enabled, the app displays a clear message explaining how to approve cloud use for that one public question.
- Release version: `0.6.1` (versionCode 9), build output: `app/build/outputs/apk/release/app-release.apk`.
- Release SHA-256: `5F5116863C09B383B9437B467EF332EF15E2BC378B814C6A72716CF10C09387F`.
- Release signature verified using APK Signature Scheme v2; 3072-bit RSA signer certificate matches the existing SIMMU release certificate. `testDebugUnitTest` and `lintDebug` passed in the secure release script.
- The APK has not been installed or published. No Android device was attached to ADB during this build. The public HTTPS API and update host remain unverified; do not install until those deployment/security gates are cleared.
