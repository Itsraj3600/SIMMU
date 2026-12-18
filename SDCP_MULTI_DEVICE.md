# Simmu SDCP Multi-Device Android Architecture

## Current design
- Simmu API remains the central registry and policy point on the homelab.
- KiratsPC runs one Windows Scheduled Task named Simmu SDCP Android Bridge.
- The bridge reads C:\ProgramData\Simmu\android-devices.json and services every explicitly enrolled USB serial.
- Each phone has a separate device name, stable device ID, and credential file.
- The bridge ignores wireless ADB transports and only contacts serials explicitly listed in the local configuration.
- The raw Android serial is used locally to derive a stable UUIDv5 and select the USB target; it is not sent to Simmu.
- First enrolled Android phone becomes primary automatically. Later phones are secondary until explicitly promoted.
- The API exposes role and is_primary in /v1/sdcp/devices.
- Admin-only POST /v1/admin/sdcp/primary promotes an enrolled device and demotes the previous primary.
- Current bridge is read-only. No arbitrary shell, app launch, SMS, call, notification, or file-write actions are enabled.

## Current enrolled phone
- Display name: Galaxy-S24-primary
- Model: SM-S921W
- Android: 17
- USB serial configured locally: RFCX10TV0CH
- Stable SDCP device ID: 43c8303b-ae42-5da8-a979-eb27fa72c833
- Role: primary

## Add a future phone (e.g. Galaxy S27 Ultra)
1. Connect the new phone to KiratsPC by USB and enable USB debugging after reviewing the prompt on the phone.
2. Run the full ADB command and note its USB serial: C:\Users\Public\AndroidTools\platform-tools\adb.exe devices -l. Do not use an IP address or adb-..._adb-tls-connect entry.
3. On the homelab, issue a one-time pairing code for a unique name such as Galaxy-S27-Ultra.
4. On KiratsPC, run:
   py -3 C:\Users\Public\SDCP\sdcp_android_bridge.py --enroll --device-name Galaxy-S27-Ultra --serial USB_SERIAL
   Enter the short-lived pairing code when prompted.
5. The bridge writes a separate token file and adds the phone to android-devices.json. The existing scheduled task automatically services it; no second task is needed.
6. The first phone remains primary. Promote the S27 Ultra using the admin-only /v1/admin/sdcp/primary endpoint after its first heartbeat.
7. The S24 remains enrolled and can continue as a secondary device.

## Security boundaries
- Never share pairing codes or token files in chat.
- Do not expose ADB TCP port 5037 to the LAN or Tailscale.
- Do not enroll wireless serials in the USB bridge.
- Keep Human Override authoritative.
- Before adding control features, implement narrow operation allowlists, approval checks, per-device permissions, audit records, and explicit Android permission onboarding.
