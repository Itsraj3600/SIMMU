import os, shutil
src='/opt/homelab/secrets/simmu'
dst='/opt/homelab/secrets/simmu-mcp'
os.makedirs(dst, mode=0o700, exist_ok=True)
for name in ('simmu_mcp_api_token','simmu_mcp_client_token'):
    target=os.path.join(dst,name)
    shutil.copyfile(os.path.join(src,name),target)
    os.chown(target,10001,10001)
    os.chmod(target,0o400)
os.chown(dst,10001,10001)
os.chmod(dst,0o500)
print('Dedicated MCP secret mounts prepared for UID 10001; values withheld.')
