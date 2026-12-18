#!/usr/bin/env bash
set -euo pipefail

# Run on kirxt-homelab after the SIMMU API has been rebuilt and deployed.
# The one-time code is printed only to this terminal; do not paste it into chat.
if ! docker inspect -f '{{.State.Running}}' simmu-api 2>/dev/null | grep -qx true; then
  echo 'simmu-api is not running. Deploy the tested pairing build first.' >&2
  exit 1
fi
DEVICE_NAME="${1:-Galaxy S24}"
printf '\nSIMMU one-time pairing code for %s (expires in 5 minutes; one use):\n' "$DEVICE_NAME"
docker exec simmu-api python -c 'import server,sys; print(server.issue_pairing_code(sys.argv[1]))' "$DEVICE_NAME"
printf '\nUse this code only on the intended device.\n'
