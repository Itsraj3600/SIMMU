# SIMMU Android Security Audit — 2026-11-18

## Scope
Reviewed the Android app manifest, application source tree, network client, token storage, voice interaction components, device-action allowlist, updater, backup rules, Gradle dependency declarations, and release build configuration. This is a source/build review, not a formal penetration test or Google Play Protect verdict.

## Verified controls
- Cleartext networking disabled in the manifest and network security config; only system trust anchors are used.
- API client requires HTTPS and disables redirects.
- Update manifest client now disables redirects and requires HTTPS.
- Android backup and device transfer exclude app data; `allowBackup=false`.
- Device token is encrypted with AES-GCM using an Android Keystore key; the token itself is not stored as plaintext in SharedPreferences.
- No `REQUEST_INSTALL_PACKAGES`, notification-listener service, AccessibilityService, WebView, dynamic class loading, shell execution, SMS/call-log, overlay, or broad package-query permission found in the app source scan. Matches for `http://` were only Android XML namespace declarations and a commented ProGuard documentation URL.
- Device actions are implemented as explicit phrase allowlists; no shell command execution. Calls use `ACTION_CALL` only after CALL_PHONE and READ_CONTACTS permissions are granted. Ambiguous multiple contact matches return a clarification instead of calling.
- Voice interaction uses Android's on-device speech recognizer API and requires microphone permission.
- Dependencies declared directly are AndroidX/Jetpack Compose and JUnit test dependencies; no ad, analytics, or third-party tracking SDK is declared directly.
- Release signing uses the locally protected RSA 3072-bit key; the private key/password remain outside the project.

## Declared Android permissions
- INTERNET — API connectivity and update checks.
- RECORD_AUDIO — voice assistant input.
- CAMERA — flashlight control via CameraManager.
- CALL_PHONE — direct calling when explicitly requested.
- READ_CONTACTS — resolving a requested contact's phone number.

These permissions are feature-related but sensitive. Grant microphone, camera, phone and contacts only when you want to use those features. Android's permission prompts remain in control.

## Findings / remaining blockers
1. **Play Protect reason unknown.** The earlier warning did not expose a detection family or explanation. Source review cannot establish why Google flagged the previous APK and cannot guarantee the new APK will be accepted. Keep Play Protect enabled; do not bypass a warning.
2. **Updater is not production-ready.** `updates.kirxt.xyz` is not configured. The app validates the manifest's SHA-256 string format and trusted HTTPS URL, but the current browser-download flow does not download the APK inside the app or independently verify the downloaded APK bytes against the manifest checksum. Do not rely on this updater until download-and-hash verification is implemented and tested.
3. **No formal external dependency vulnerability scan completed.** Gradle declarations were inspected, but a complete resolved dependency inventory / CVE scan still needs to be completed.
4. **No runtime S24 testing.** Voice interaction, permission flows, calling, flashlight, and Android OS compatibility have not been tested on the physical Galaxy S24.
5. **Pairing security is implemented server-side and tested.** Pairing codes expire after five minutes, are single-use, and device tokens are stored as hashes. Failed attempts are rate-limited in process memory; a container restart resets the in-memory rate-limit counter. Consider persistent per-source rate limiting before wider exposure.
6. **Cloudflare public API exposure.** Device endpoints require a device token and admin endpoints require the separate admin secret. Keep admin secrets private and monitor Cloudflare/backend access logs. Health endpoint intentionally exposes minimal service metadata.

## Backend pairing verification
- 33 backend unit tests pass.
- Public `/v1/pair` rejects invalid codes with HTTP 401.
- Public `/v1/admin/pairing-code` rejects unauthenticated requests with HTTP 401.
- End-to-end test issued a temporary code locally, paired a test device, verified the new token against `/v1/self` (HTTP 200), revoked that test device using the administrator credential, then confirmed `/v1/self` returned HTTP 401. Test device token was not retained or shown.
- The production Galaxy S24 has not yet been paired.

## Release build
- App ID: `com.kirxt.simmu`
- Version: `0.6.0` / versionCode `8`
- Release signing certificate SHA-256: `5edb678006dd78795444c9ca683cf313c9d2c277ff71a019a99cf4b49b359def`
- Previous verified release APK SHA-256 before the final voice/updater text changes: `7C57F1A7E35033155CF71A0AD790E43DE397FA0E558DA6BFD604A310F34E1D75`
- A fresh clean build is in progress after the final source edits; do not use the previous APK hash for the new build.

## Decision
**Not yet cleared for installation.** Complete a fresh clean release build and signature/permission inspection; complete resolved dependency review; implement verified APK download; configure update hosting; then perform cautious physical-device testing while observing Play Protect. No APK has been installed or published as part of this audit.
