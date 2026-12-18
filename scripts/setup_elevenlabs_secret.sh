#!/usr/bin/env bash
set -euo pipefail
secret_dir="/opt/homelab/secrets/simmu"
secret_file="$secret_dir/elevenlabs_api_key"
mkdir -p "$secret_dir"
chmod 700 "$secret_dir"
printf 'Paste the ElevenLabs API key (input hidden): '
IFS= read -r -s api_key
printf '\n'
if [[ -z "$api_key" ]]; then
  echo 'No key entered; nothing changed.' >&2
  exit 1
fi
umask 077
tmp_file="$(mktemp "$secret_dir/.elevenlabs_api_key.XXXXXX")"
trap 'rm -f "$tmp_file"; unset api_key' EXIT
printf '%s' "$api_key" > "$tmp_file"
chmod 600 "$tmp_file"
mv -f "$tmp_file" "$secret_file"
chown "$(id -u):$(id -g)" "$secret_file"
unset api_key
trap - EXIT
echo 'ElevenLabs key saved securely. Key contents were not displayed.'
