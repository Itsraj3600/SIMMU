#!/usr/bin/env python3
"""Simmu SDCP read-only Windows/Linux device agent."""
from __future__ import annotations
import argparse, json, os, platform, socket, sys, time, urllib.request, urllib.error, uuid, shutil
from datetime import datetime, timezone
from pathlib import Path
APP_DIR = Path(__file__).resolve().parent / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
import device_operations
VERSION = "0.3.0"

def inventory(mode):
    data={"hostname":socket.gethostname(),"os":platform.system(),"os_version":platform.version()[:120],
      "architecture":platform.machine(),"cpu_count":os.cpu_count() or 0,"agent_mode":mode,
      "python_version":platform.python_version()}
    try:
        if platform.system()=="Windows":
            import ctypes
            class M(ctypes.Structure):
                _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),
                  ("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),
                  ("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),
                  ("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),
                  ("ullAvailExtendedVirtual",ctypes.c_ulonglong)]
            m=M(); m.dwLength=ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                data["memory_total_mb"]=int(m.ullTotalPhys/1048576)
        else:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    data["memory_total_mb"]=int(line.split()[1])//1024; break
    except Exception:
        pass
    data["adb_available"]=shutil.which("adb") is not None
    return data

def request(base,path,token,payload):
    raw=json.dumps(payload).encode()
    req=urllib.request.Request(base.rstrip("/") + path,data=raw,
      headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=8) as response:
        return json.loads(response.read(16384))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--server",default=os.environ.get("SDCP_SERVER","http://100.86.4.2:8787"))
    p.add_argument("--token",default=os.environ.get("SDCP_TOKEN"))
    p.add_argument("--token-file",default=os.environ.get("SDCP_TOKEN_FILE"))
    p.add_argument("--pairing-code")
    p.add_argument("--device-id",default=os.environ.get("SDCP_DEVICE_ID"))
    p.add_argument("--name",default=socket.gethostname())
    p.add_argument("--interval",type=int,default=60)
    a=p.parse_args()
    token=a.token or ""
    if a.pairing_code:
        paired=request(a.server,"/v1/pair","",{"pairing_code":a.pairing_code,"device_name":a.name})
        token=paired["device_token"]
        if paired.get("device_name")!=a.name:
            p.error("pairing identity does not match requested device name")
        if a.token_file:
            target=Path(a.token_file); target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(token+"\n",encoding="utf-8")
    elif a.token_file:
        token=Path(a.token_file).read_text(encoding="utf-8").strip()
    if not token:
        p.error("provide --token, --token-file, or --pairing-code")
    did=a.device_id or str(uuid.uuid4())
    payload={"device_id":did,"name":a.name,"platform":platform.system(),"agent_version":VERSION,
      "inventory":inventory("installed"),"capabilities":["system_inventory","agent_heartbeat"]}
    try:
        next_heartbeat=0.0
        while True:
            now=time.monotonic()
            if now>=next_heartbeat:
                try:
                    print(json.dumps(request(a.server,"/v1/sdcp/heartbeat",token,payload)),flush=True)
                except (OSError,urllib.error.URLError,ValueError) as e:
                    print("SDCP heartbeat failed: "+str(e)[:180],file=sys.stderr,flush=True)
                next_heartbeat=now+max(30,min(a.interval if a.interval>0 else 60,3600))
            try:
                queued=request(a.server,"/v1/sdcp/commands/next",token,{"device_id":did})
                command=queued.get("command") if isinstance(queued,dict) else None
                if command:
                    try:
                        if datetime.now(timezone.utc)>datetime.fromisoformat(command["expires_at"]):
                            raise device_operations.OperationError("command_expired")
                        result=device_operations.execute(command.get("operation"),command.get("args",{}))
                        response={"device_id":did,"command_id":command["command_id"],"result":result}
                    except device_operations.OperationError as exc:
                        response={"device_id":did,"command_id":command.get("command_id"),"error_code":str(exc)[:80]}
                    try:
                        print(json.dumps(request(a.server,"/v1/sdcp/commands/result",token,response)),flush=True)
                    except (OSError,urllib.error.URLError,ValueError) as e:
                        print("SDCP result delivery failed: "+str(e)[:160],file=sys.stderr,flush=True)
            except (OSError,urllib.error.URLError,ValueError) as e:
                print("SDCP command poll failed: "+str(e)[:160],file=sys.stderr,flush=True)
            if a.interval<=0:
                break
            time.sleep(5)
    except KeyboardInterrupt:
        pass

if __name__=="__main__":
    main()
