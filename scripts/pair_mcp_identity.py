import json, os, secrets, urllib.request
base = 'http://100.86.4.2:8787'
admin = open('/opt/homelab/secrets/simmu/simmu_api_token').read().strip()
def post(path, payload, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(base + path, data=json.dumps(payload).encode(), headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.load(response)
created = post('/v1/admin/pairing-code', {'device_name': 'SIMMU MCP Gateway'}, admin)
code = created.get('pairing_code')
if not code:
    raise RuntimeError('Pairing-code response missing pairing_code')
paired = post('/v1/pair', {'pairing_code': code, 'device_name': 'SIMMU MCP Gateway'})
service_token = paired.get('device_token')
if not service_token:
    raise RuntimeError('Pair response missing device_token')
root = '/opt/homelab/secrets/simmu'
for name, value in [('simmu_mcp_api_token', service_token), ('simmu_mcp_client_token', secrets.token_urlsafe(48))]:
    path = os.path.join(root, name)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as handle:
        handle.write(value + '\n')
    os.chmod(path, 0o600)
print('Dedicated MCP identity paired; both secrets saved with mode 0600. Values withheld.')
