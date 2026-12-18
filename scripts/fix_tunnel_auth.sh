#!/usr/bin/env bash
set -e
umask 077
TOKEN=$(cat /opt/homelab/secrets/simmu/simmu_mcp_client_token)
printf 'Bearer %s' "$TOKEN" > /opt/homelab/secrets/simmu/simmu_mcp_authorization_header
unset TOKEN
chmod 600 /opt/homelab/secrets/simmu/simmu_mcp_authorization_header
sed -i 's#file:/opt/homelab/secrets/simmu/simmu_mcp_client_token#file:/opt/homelab/secrets/simmu/simmu_mcp_authorization_header#g' /opt/homelab/secrets/simmu/tunnel-client.yaml
chmod 600 /opt/homelab/secrets/simmu/tunnel-client.yaml
systemctl --user restart simmu-tunnel-client.service
sleep 4
echo '--- service ---'
systemctl --user is-active simmu-tunnel-client.service
echo '--- MCP probe ---'
curl -fsS http://127.0.0.1:18085/readyz
echo
echo '--- control plane ---'
curl -fsS http://127.0.0.1:18085/health/control-plane
echo
echo '--- recent MCP log ---'
journalctl --user -u simmu-tunnel-client.service -n 35 --no-pager | grep -Ei 'MCP server|probe|401|unauthorized|error|tunnel metadata|process started' | tail -15
