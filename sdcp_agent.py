#!/usr/bin/env python3
"""Simmu SDCP agent: allowlisted read-only commands with durable ack retry."""
from __future__ import annotations
import argparse,json,os,platform,shutil,socket,sys,time,urllib.error,urllib.request,uuid
from datetime import datetime,timezone
from pathlib import Path
APP_DIR=Path(__file__).resolve().parent/"app"
if str(APP_DIR) not in sys.path:sys.path.insert(0,str(APP_DIR))
import device_operations
VERSION="0.4.0"
POLL=5
def inventory():
 d={"hostname":socket.gethostname(),"os":platform.system(),"os_version":platform.version()[:120],"architecture":platform.machine(),"cpu_count":os.cpu_count() or 0,"agent_mode":"installed","python_version":platform.python_version()}
 try:
  for line in Path("/proc/meminfo").read_text().splitlines():
   if line.startswith("MemTotal:"):d["memory_total_mb"]=int(line.split()[1])//1024;break
 except Exception:pass
 d["adb_available"]=shutil.which("adb") is not None
 return d
def request(base,path,token,payload):
 req=urllib.request.Request(base.rstrip("/") + path,data=json.dumps(payload,separators=(",",":")).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json"},method="POST")
 with urllib.request.urlopen(req,timeout=12) as r:return json.loads(r.read(16384))
def persist(path,data):
 temp=path.with_suffix(".tmp")
 temp.write_text(json.dumps(data,separators=(",",":")),encoding="utf-8")
 os.replace(temp,path)
def run_command(path,did,command):
 cid=command.get("command_id")
 if not isinstance(cid,str):return
 persist(path,{"state":"started","device_id":did,"command_id":cid})
 try:
  expiry=command.get("expires_at")
  if expiry and datetime.now(timezone.utc)>datetime.fromisoformat(expiry.replace("Z","+00:00")):raise device_operations.OperationError("command_expired")
  payload={"device_id":did,"command_id":cid,"result":device_operations.execute(command.get("operation"),command.get("args",{}))}
 except device_operations.OperationError as e:payload={"device_id":did,"command_id":cid,"error_code":str(e)[:80]}
 except Exception as e:
  payload={"device_id":did,"command_id":cid,"error_code":"command_execution_failed"}
  print("Command execution failed:",type(e).__name__,flush=True)
 persist(path,{"state":"pending_ack","device_id":did,"command_id":cid,"payload":payload})
def deliver(path,base,token):
 try:data=json.loads(path.read_text(encoding="utf-8"))
 except FileNotFoundError:return False
 if data.get("state")=="started":
  did=data.get("device_id","");cid=data.get("command_id","")
  data={"state":"pending_ack","device_id":did,"command_id":cid,"payload":{"device_id":did,"command_id":cid,"error_code":"interrupted_execution"}}
  persist(path,data)
 try:
  result=request(base,"/v1/sdcp/commands/result",token,data["payload"])
  path.unlink(missing_ok=True)
  print(json.dumps({"command_id":data.get("command_id"),"acknowledgement":result.get("status"),"already_completed":bool(result.get("already_completed"))}),flush=True)
 except urllib.error.HTTPError as e:print("Acknowledgement retry: HTTP",e.code,flush=True)
 except Exception as e:print("Acknowledgement retry:",type(e).__name__,flush=True)
 return True
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--server",default=os.environ.get("SDCP_SERVER","http://100.86.4.2:8787"))
 p.add_argument("--token-file",default=os.environ.get("SDCP_TOKEN_FILE"))
 p.add_argument("--token",default=os.environ.get("SDCP_TOKEN"))
 p.add_argument("--device-id",default=os.environ.get("SDCP_DEVICE_ID"))
 p.add_argument("--name",default=socket.gethostname())
 p.add_argument("--interval",type=int,default=60)
 p.add_argument("--version",action="version",version=VERSION)
 a=p.parse_args()
 token=a.token or (Path(a.token_file).read_text(encoding="utf-8").strip() if a.token_file else "")
 if not token:p.error("provide --token or --token-file")
 did=a.device_id or str(uuid.uuid4())
 state=Path(os.environ.get("SDCP_STATE_FILE","/var/lib/simmu-sdcp/sdcp-pending-command.json"))
 state.parent.mkdir(parents=True,exist_ok=True)
 try:os.chmod(state.parent,0o700)
 except OSError:pass
 payload={"device_id":did,"name":a.name,"platform":platform.system(),"agent_version":VERSION,"inventory":inventory(),"capabilities":["system_inventory","agent_heartbeat","device.read"],"agent_mode":"installed"}
 last=0.0
 print("Simmu SDCP agent",VERSION,"allowlisted read-only mode",flush=True)
 try:
  while True:
   now=time.monotonic()
   if now>=last:
    try:request(a.server,"/v1/sdcp/heartbeat",token,payload);print("Heartbeat accepted",flush=True)
    except Exception as e:print("Heartbeat retry:",type(e).__name__,flush=True)
    last=now+max(30,min(a.interval,3600))
   if not deliver(state,a.server,token):
    try:
     q=request(a.server,"/v1/sdcp/commands/next",token,{"device_id":did})
     if isinstance(q,dict) and q.get("command"):
      run_command(state,did,q["command"]);deliver(state,a.server,token)
    except Exception as e:print("Command poll retry:",type(e).__name__,flush=True)
   if a.interval<=0:break
   time.sleep(POLL)
 except KeyboardInterrupt:pass
if __name__=="__main__":main()

