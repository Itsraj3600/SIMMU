"""Restricted, read-only local operations for the Simmu SDCP agent."""
from __future__ import annotations
import os, platform, shutil
from pathlib import Path

DEFAULT_WORKSPACE = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "Simmu" / "workspace"
MAX_READ_BYTES = 64 * 1024
MAX_LIST_ITEMS = 200

class OperationError(ValueError):
    pass

def _workspace_root() -> Path:
    root = Path(os.environ.get("SIMMU_WORKSPACE", str(DEFAULT_WORKSPACE)))
    try:
        resolved = root.resolve(strict=True)
    except OSError as exc:
        raise OperationError("workspace_unavailable") from exc
    if not resolved.is_dir():
        raise OperationError("workspace_unavailable")
    return resolved

def _safe_target(relative_path: str) -> Path:
    if not isinstance(relative_path, str) or len(relative_path) > 512 or "\x00" in relative_path:
        raise OperationError("invalid_path")
    rel = Path(relative_path or ".")
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        raise OperationError("path_outside_workspace")
    root = _workspace_root()
    candidate = root / rel
    current = root
    for part in rel.parts:
        if part == ".":
            continue
        current = current / part
        if current.is_symlink():
            raise OperationError("symlink_not_allowed")
    try:
        target = candidate.resolve(strict=True)
        target.relative_to(root)
    except (OSError, ValueError) as exc:
        raise OperationError("path_outside_workspace") from exc
    return target

def system_status() -> dict:
    try:
        root_path = Path.cwd().anchor or os.path.abspath(os.sep)
        disk = shutil.disk_usage(root_path)
        load = list(os.getloadavg()) if hasattr(os, "getloadavg") else None
        return {"hostname":platform.node()[:128],"platform":platform.system(),
          "platform_release":platform.release()[:128],"architecture":platform.machine()[:64],
          "cpu_count":os.cpu_count() or 0,"disk_root_total_bytes":disk.total,
          "disk_root_free_bytes":disk.free,"load_average":load}
    except OSError as exc:
        raise OperationError("status_unavailable") from exc

def list_workspace(relative_path: str = ".") -> dict:
    target = _safe_target(relative_path)
    if not target.is_dir():
        raise OperationError("not_a_directory")
    entries = []
    try:
        for item in sorted(target.iterdir(),key=lambda p:p.name.casefold())[:MAX_LIST_ITEMS]:
            kind = "symlink_blocked" if item.is_symlink() else "directory" if item.is_dir() else "file" if item.is_file() else "other"
            entries.append({"name":item.name[:255],"type":kind})
    except OSError as exc:
        raise OperationError("workspace_read_failed") from exc
    return {"path":relative_path or ".","entries":entries,"truncated":len(entries)==MAX_LIST_ITEMS}

def read_workspace_file(relative_path: str) -> dict:
    target = _safe_target(relative_path)
    if not target.is_file():
        raise OperationError("not_a_file")
    try:
        size = target.stat().st_size
        if size > MAX_READ_BYTES:
            raise OperationError("file_too_large")
        flags = os.O_RDONLY | getattr(os,"O_NOFOLLOW",0)
        fd = os.open(target,flags)
        try:
            chunks=[]; remaining=MAX_READ_BYTES+1
            while remaining:
                chunk=os.read(fd,min(8192,remaining))
                if not chunk: break
                chunks.append(chunk); remaining-=len(chunk)
        finally:
            os.close(fd)
        raw=b"".join(chunks)
        if len(raw)>MAX_READ_BYTES:
            raise OperationError("file_too_large")
        try: content=raw.decode("utf-8")
        except UnicodeDecodeError as exc: raise OperationError("file_not_utf8_text") from exc
        return {"path":relative_path,"size_bytes":len(raw),"content":content}
    except OperationError:
        raise
    except OSError as exc:
        raise OperationError("workspace_read_failed") from exc

def execute(operation: str, args: dict | None = None) -> dict:
    if not isinstance(args,dict):
        raise OperationError("arguments_must_be_object")
    if operation=="system.status" and not args:
        return system_status()
    if operation=="workspace.list" and set(args)<={"path"}:
        return list_workspace(args.get("path","."))
    if operation=="workspace.read" and set(args)=={"path"}:
        return read_workspace_file(args["path"])
    raise OperationError("operation_not_allowed")
