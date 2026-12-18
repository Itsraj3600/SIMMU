#!/usr/bin/env python3
"""Simmu native maintenance agent: narrow, authenticated project maintenance API."""
from __future__ import annotations
import hashlib, hmac, json, os, ipaddress, re, shutil, subprocess, sys, tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path("/opt/homelab/compose/simmu").resolve()
if str(ROOT / "app") not in sys.path:
    sys.path.insert(0, str(ROOT / "app"))
import device_operations
BACKUPS = Path("/srv/homelab-data/simmu/maintenance-backups")
TOKEN_FILE = Path("/opt/homelab/secrets/simmu/maintenance_agent_token")
HOST = "0.0.0.0"
PORT = 18878
MAX_BODY = 160 * 1024
ALLOWED_PREFIXES = {"app", "tests"}
ALLOWED_SUFFIXES = {".py", ".json", ".md", ".yaml", ".yml", ".toml"}

def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()

def safe_path(raw: str, *, writable: bool = False) -> Path:
    if not isinstance(raw, str) or not raw or len(raw) > 300 or "\\" in raw:
        raise ValueError("invalid_project_path")
    rel = Path(raw)
    if rel.is_absolute() or any(p in ("", ".", "..") for p in rel.parts):
        raise ValueError("invalid_project_path")
    if not rel.parts or rel.parts[0] not in ALLOWED_PREFIXES:
        raise ValueError("path_outside_maintenance_scope")
    if writable and rel.parts[0] != "app":
        raise ValueError("write_scope_app_only")
    if rel.suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError("file_type_not_allowed")
    current = ROOT
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("symlink_path_rejected")
    resolved = current.resolve(strict=False)
    if ROOT not in resolved.parents:
        raise ValueError("path_outside_project")
    return resolved

def atomic_write(path: Path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".simmu-maint-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    finally:
        try: os.unlink(temp_name)
        except FileNotFoundError: pass

def run_fixed(command, timeout):
    result = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True,
                            timeout=timeout, check=False, env={**os.environ, "PYTHONDONTWRITEBYTECODE":"1", "PYTHONPYCACHEPREFIX":"/tmp/simmu-pycache"})
    return {"returncode": result.returncode, "stdout": result.stdout[-12000:],
            "stderr": result.stderr[-12000:], "ok": result.returncode == 0}

def run_tests():
    py_files = [str(p.relative_to(ROOT)) for base in ("app", "tests")
                for p in (ROOT / base).rglob("*.py") if "__pycache__" not in p.parts]
    compile_result = run_fixed(["python3", "-m", "py_compile", *py_files], 90)
    test_result = run_fixed(["python3", "-m", "unittest", "discover", "-s", "tests", "-q"], 180) if compile_result["ok"] else {"ok": False, "returncode": -1, "stdout": "", "stderr": "compile_failed"}
    return {"ok": compile_result["ok"] and test_result["ok"], "compile": compile_result, "tests": test_result}


BLOCKED_EXEC_PATTERNS = (
    re.compile(r"(?i)(?:^|[;&|\s])(?:rm|rmdir|shred|dd|mkfs|fdisk|parted|wipefs|shutdown|reboot|poweroff|halt|sudo|su|chmod|chown|passwd|useradd|userdel|iptables|ufw|killall|pkill)\b"),
    re.compile(r"(?i)\bsystemctl\s+(?:--user\s+)?(?:stop|disable|restart|mask|kill|reload)\b"),
    re.compile(r"(?i)\bdocker\s+(?:rm|rmi|stop|kill|restart|prune|system\s+prune|volume\s+rm|compose\s+(?:down|rm|stop|restart))\b"),
    re.compile(r"(?i)(?:\btee\b|>>?\s*/|curl[^|]*\|\s*(?:ba)?sh|wget[^|]*\|\s*(?:ba)?sh)"),
    re.compile(r"(?i)(?:/opt/homelab/secrets|/etc/shadow|\.ssh/id_|\.p12|\.pem|Preferences\.xml|maintenance_agent_token|simmu_api_token)"),
)

def run_safe_homelab_exec(command: str, timeout: int = 15) -> dict:
    if not isinstance(command, str) or not command.strip() or len(command) > 1200:
        raise ValueError("invalid_command")
    cmd = command.strip()
    for pat in BLOCKED_EXEC_PATTERNS:
        if pat.search(cmd):
            raise ValueError("command_blocked_by_safety_guard")
    capped_timeout = max(2, min(20, int(timeout) if isinstance(timeout, int) else 15))
    result = subprocess.run(
        ["bash", "-lc", cmd],
        cwd="/opt/homelab/compose",
        capture_output=True,
        text=True,
        timeout=capped_timeout,
        check=False,
    )
    return {
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "command": cmd,
        "stdout": (result.stdout or "")[-12000:],
        "stderr": (result.stderr or "")[-4000:],
    }

class Handler(BaseHTTPRequestHandler):
    server_version = "SimmuMaintenance/1.0"
    def log_message(self, fmt, *args):
        # Do not log request bodies, tokens, or source contents.
        print("simmu-maintenance", self.client_address[0], fmt % args, flush=True)
    def reply(self, code, data):
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw))); self.send_header("Cache-Control","no-store")
        self.end_headers(); self.wfile.write(raw)
    def authorized(self):
        try:
            addr = ipaddress.ip_address(self.client_address[0])
            if not (addr.is_loopback or addr in ipaddress.ip_network("172.16.0.0/12") or addr in ipaddress.ip_network("100.64.0.0/10")):
                return False
            expected = TOKEN_FILE.read_text().strip()
            supplied = self.headers.get("Authorization","")
            return bool(expected) and hmac.compare_digest(supplied, "Bearer " + expected)
        except Exception:
            return False
    def do_GET(self):
        if not self.authorized(): return self.reply(403, {"ok":False,"error":"forbidden"})
        if self.path == "/healthz":
            return self.reply(200, {"ok":True,"service":"simmu-maintenance","version":1})
        if self.path == "/v1/status":
            return self.reply(200, {"ok":True,"service":"simmu-maintenance","scope":["app/","tests/"],
                "operations":["read","patch","test","release"],"arbitrary_shell":False,
                "docker_scope":"simmu-api only"})
        return self.reply(404, {"ok":False,"error":"not_found"})
    def do_POST(self):
        if not self.authorized(): return self.reply(403, {"ok":False,"error":"forbidden"})
        try:
            length = int(self.headers.get("Content-Length","0"))
            if length < 1 or length > MAX_BODY: return self.reply(413, {"ok":False,"error":"invalid_body_size"})
            body = json.loads(self.rfile.read(length))
            if not isinstance(body,dict): raise ValueError("invalid_request")
            if self.path == "/v1/read":
                path = safe_path(body.get("path"))
                if not path.is_file(): return self.reply(404, {"ok":False,"error":"file_not_found"})
                raw = path.read_bytes()
                if len(raw) > 512*1024: return self.reply(413, {"ok":False,"error":"file_too_large"})
                return self.reply(200, {"ok":True,"path":str(path.relative_to(ROOT)),"sha256":digest(raw),
                    "content":raw.decode("utf-8")})
            if self.path == "/v1/patch":
                path = safe_path(body.get("path"), writable=True)
                old, new = body.get("old_text"), body.get("new_text")
                if not isinstance(old,str) or not old or not isinstance(new,str) or len(old)>60000 or len(new)>60000:
                    raise ValueError("invalid_patch")
                if not path.is_file(): return self.reply(404, {"ok":False,"error":"file_not_found"})
                original = path.read_bytes()
                try: text = original.decode("utf-8")
                except UnicodeDecodeError: raise ValueError("file_not_utf8")
                if text.count(old) != 1: return self.reply(409, {"ok":False,"error":"patch_context_must_match_exactly_once","matches":text.count(old),"sha256":digest(original)})
                updated = text.replace(old,new,1).encode("utf-8")
                if path.suffix == ".py":
                    compile(updated, str(path), "exec")
                BACKUPS.mkdir(parents=True,exist_ok=True)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                backup = BACKUPS / (str(path.relative_to(ROOT)).replace("/","__") + "." + stamp + ".bak")
                shutil.copy2(path,backup)
                atomic_write(path,updated)
                return self.reply(200, {"ok":True,"path":str(path.relative_to(ROOT)),
                    "before_sha256":digest(original),"after_sha256":digest(updated),
                    "backup":str(backup),"changed":True})
            if self.path == "/v1/test":
                return self.reply(200, run_tests())
            if self.path == "/v1/release":
                tests = run_tests()
                if not tests["ok"]: return self.reply(409, {"ok":False,"stage":"tests","tests":tests,"deployed":False})
                build = run_fixed(["docker","compose","build","simmu-api"],240)
                if not build["ok"]: return self.reply(409, {"ok":False,"stage":"build","tests":tests,"build":build,"deployed":False})
                deploy = run_fixed(["docker","compose","up","-d","simmu-api"],120)
                return self.reply(200 if deploy["ok"] else 503, {"ok":deploy["ok"],"stage":"deploy",
                    "tests":tests,"build":build,"deploy":deploy,"deployed":deploy["ok"]})
            if self.path == "/v1/homelab/run":
                operation = body.get("operation")
                args = body.get("args", {})
                preview = body.get("preview") is True
                result = device_operations.execute_homelab(operation, args, preview=preview)
                return self.reply(200, result)
            if self.path == "/v1/homelab/exec":
                result = run_safe_homelab_exec(body.get("command", ""), body.get("timeout", 15))
                return self.reply(200, result)
            return self.reply(404, {"ok":False,"error":"not_found"})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return self.reply(400, {"ok":False,"error":str(exc)})
        except subprocess.TimeoutExpired:
            return self.reply(504, {"ok":False,"error":"fixed_operation_timeout"})
        except Exception:
            return self.reply(500, {"ok":False,"error":"maintenance_operation_failed"})
    def do_HEAD(self): return self.reply(405, {"ok":False,"error":"method_not_allowed"})

if __name__ == "__main__":
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
