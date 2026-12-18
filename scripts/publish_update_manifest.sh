#!/usr/bin/env bash
# Usage: ./scripts/publish_update_manifest.sh <versionName> <versionCode> <apk_path> [changelog]
set -euo pipefail
VERSION_NAME="${1:?versionName required (e.g. 1.3.0)}"
VERSION_CODE="${2:?versionCode required (e.g. 54)}"
APK_PATH="${3:?path to built APK required}"
CHANGELOG="${4:-Simmu v${VERSION_NAME} release}"
UPDATES_DIR="${SIMMU_UPDATES_DIR:-/opt/homelab/compose/updates/www/simmu}"

mkdir -p "$UPDATES_DIR"
DEST_APK="${UPDATES_DIR}/simmu-${VERSION_NAME}.apk"
cp -f "$APK_PATH" "$DEST_APK"
SHA256="$(sha256sum "$DEST_APK" | awk '{print $1}')"

cat > "${UPDATES_DIR}/update.json.tmp" <<EOF
{
    "versionName": "${VERSION_NAME}",
    "versionCode": ${VERSION_CODE},
    "changelog": "${CHANGELOG}",
    "apkUrl": "https://updates.kirxt.xyz/simmu/simmu-${VERSION_NAME}.apk",
    "sha256": "${SHA256}"
}
EOF
mv -f "${UPDATES_DIR}/update.json.tmp" "${UPDATES_DIR}/update.json"
echo "Published ${DEST_APK} (sha256=${SHA256}) -> ${UPDATES_DIR}/update.json"
