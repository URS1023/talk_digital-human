"""Windows stop helper for LandPPT. Keeps .env / port resolution aligned with run.py."""

from __future__ import annotations

import http.client
import json
import msvcrt
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Dict, Iterable, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run  # Loads the project's .env with the same precedence as python run.py.

_NETSTAT_LINE_RE = re.compile(
    r"^\s*TCP\s+(\S+)\s+\S+\s+(LISTENING|LISTEN)\s+(\d+)\s*$",
    re.IGNORECASE,
)


def _resolve_host_port() -> Tuple[str, int]:
    host = os.getenv("HOST", "127.0.0.1")
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
    port = int(os.getenv("PORT", "8000"))
    return host, port


def is_landppt_healthy(host: str, port: int, timeout: float = 2.0) -> bool:
    connection = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        data = json.loads(response.read(4096))
        return bool(
            response.status == 200
            and isinstance(data, dict)
            and data.get("service") == "LandPPT API"
            and data.get("status") == "healthy"
        )
    except (OSError, http.client.HTTPException, ValueError, json.JSONDecodeError):
        return False
    finally:
        connection.close()


def parse_listening_pids(netstat_output: str, port: int) -> List[int]:
    """Extract unique PIDs listening on the exact TCP port from `netstat -ano -p TCP`."""
    target_suffix = f":{port}"
    pids: List[int] = []
    seen: Set[int] = set()
    for line in (netstat_output or "").splitlines():
        match = _NETSTAT_LINE_RE.match(line)
        if not match:
            continue
        local_addr, _, pid_text = match.groups()
        if not local_addr.endswith(target_suffix):
            continue
        pid = int(pid_text)
        if pid > 0 and pid not in seen:
            seen.add(pid)
            pids.append(pid)
    return pids


def find_listening_pids(port: int) -> List[int]:
    result = subprocess.run(
        ["netstat", "-ano", "-p", "TCP"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    return parse_listening_pids(result.stdout, port)


def _read_pid_file(pid_file: Path) -> Optional[int]:
    if not pid_file.is_file():
        return None
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        return pid if pid > 0 else None
    except (OSError, ValueError):
        return None


def _query_processes_windows(pids: Optional[Iterable[int]] = None) -> Dict[int, Dict[str, str]]:
    """Return {pid: {name, executable, command_line, parent_pid}} via CIM."""
    if pids is not None:
        pid_list = sorted({int(p) for p in pids if int(p) > 0})
        if not pid_list:
            return {}
        where_clause = " OR ".join(f"ProcessId={p}" for p in pid_list)
        ps_cmd = (
            f"Get-CimInstance Win32_Process -Filter \"{where_clause}\" "
            "| Select-Object ProcessId, ParentProcessId, Name, ExecutablePath, CommandLine "
            "| ConvertTo-Json -Compress"
        )
    else:
        ps_cmd = (
            "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" "
            "| Select-Object ProcessId, ParentProcessId, Name, ExecutablePath, CommandLine "
            "| ConvertTo-Json -Compress"
        )

    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    raw = (result.stdout or "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    items = [parsed] if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
    info: Dict[int, Dict[str, str]] = {}
    for item in items:
        if not isinstance(item, dict) or not item.get("ProcessId"):
            continue
        pid = int(item["ProcessId"])
        info[pid] = {
            "name": str(item.get("Name") or ""),
            "executable": str(item.get("ExecutablePath") or ""),
            "command_line": str(item.get("CommandLine") or ""),
            "parent_pid": str(item.get("ParentProcessId") or ""),
        }
    return info


def is_landppt_process(proc: Dict[str, str], root: Path = ROOT) -> bool:
    """Confirm a Windows process belongs to this LandPPT workspace."""
    cmd = (proc.get("command_line") or "").lower().replace("/", "\\")
    exe = (proc.get("executable") or "").lower().replace("/", "\\")
    root_norm = str(root.resolve()).lower().replace("/", "\\")
    venv_norm = str((root / ".venv").resolve()).lower().replace("/", "\\")

    if "stop_landppt.py" in cmd:
        return False

    has_entrypoint = any(
        marker in cmd
        for marker in (
            "start_landppt.py",
            "landppt.main:app",
            "landppt.main",
            "pptx-renderer\\worker.py",
        )
    ) or bool(re.search(r'(?:^|[\s"\\])run\.py(?:$|[\s"])', cmd))

    if not has_entrypoint:
        return False

    if root_norm in cmd or root_norm in exe or venv_norm in exe:
        return True
    return "start_landppt.py" in cmd or "landppt.main" in cmd or "pptx-renderer\\worker.py" in cmd


def _pid_alive(pid: int) -> bool:
    result = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    return f'"{pid}"' in (result.stdout or "")


def _is_lock_free(lock_file: Path) -> bool:
    if not lock_file.exists():
        return True
    try:
        with lock_file.open("a+b") as handle:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            return True
    except OSError:
        return False


def _terminate_pid(pid: int) -> bool:
    # Try graceful tree termination first, then force if required (console Python on Windows).
    graceful = subprocess.run(
        ["taskkill", "/PID", str(pid), "/T"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    if graceful.returncode == 0:
        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            if not _pid_alive(pid):
                return True
            time.sleep(0.2)

    forced = subprocess.run(
        ["taskkill", "/PID", str(pid), "/T", "/F"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        check=False,
    )
    return forced.returncode == 0 or not _pid_alive(pid)


def stop_landppt(
    *,
    host: Optional[str] = None,
    port: Optional[int] = None,
    root: Path = ROOT,
    timeout_seconds: float = 12.0,
) -> int:
    """Stop running LandPPT instance(s). Returns 0 on success (or already stopped), 1 on error."""
    default_host, default_port = _resolve_host_port()
    host = host or default_host
    port = int(port or default_port)
    pid_file = root / "data" / f"landppt-{port}.pid"
    lock_file = root / "data" / f"landppt-{port}.lock"

    current_pid = os.getpid()
    parent_pid = os.getppid()
    excluded = {current_pid, parent_pid}

    listening_pids = [p for p in find_listening_pids(port) if p not in excluded]
    saved_pid = _read_pid_file(pid_file)
    healthy = is_landppt_healthy(host, port) if listening_pids else False

    candidate_pids: Set[int] = set(listening_pids)
    if saved_pid and saved_pid not in excluded:
        candidate_pids.add(saved_pid)

    proc_info = _query_processes_windows(candidate_pids) if candidate_pids else {}

    # Also scan workspace Python processes for orphaned local PPTX renderer workers
    # or a launcher holding the startup lock before listening.
    all_py = _query_processes_windows(None)
    for pid, info in all_py.items():
        if pid in excluded or pid in candidate_pids:
            continue
        cmd_lower = (info.get("command_line") or "").lower().replace("/", "\\")
        if "pptx-renderer\\worker.py" in cmd_lower and is_landppt_process(info, root):
            candidate_pids.add(pid)
            proc_info[pid] = info
        elif not candidate_pids and not _is_lock_free(lock_file) and is_landppt_process(info, root):
            candidate_pids.add(pid)
            proc_info[pid] = info

    if not candidate_pids:
        try:
            pid_file.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"LandPPT 当前未在运行（端口 {port}）。")
        return 0

    verified_pids: List[int] = []
    foreign_listening_pids: List[int] = []

    for pid in sorted(candidate_pids):
        info = proc_info.get(pid, {})
        if is_landppt_process(info, root):
            verified_pids.append(pid)
        elif pid in listening_pids and healthy:
            verified_pids.append(pid)
        elif pid in listening_pids:
            foreign_listening_pids.append(pid)

    if not verified_pids:
        if foreign_listening_pids:
            pids_str = ", ".join(str(p) for p in foreign_listening_pids)
            print(f"端口 {port} 被其他非 LandPPT 程序占用（PID: {pids_str}），已取消关闭。")
            return 1
        try:
            pid_file.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"LandPPT 当前未在运行（端口 {port}，已清理过期 PID 文件）。")
        return 0

    # If a verified worker was spawned by a uvicorn reloader/supervisor in this workspace,
    # include the parent so the supervisor does not respawn the worker.
    parent_candidates = {
        int(proc_info[p]["parent_pid"])
        for p in verified_pids
        if p in proc_info and (proc_info[p].get("parent_pid") or "").isdigit()
    } - set(verified_pids) - excluded
    if parent_candidates:
        parent_infos = _query_processes_windows(parent_candidates)
        for ppid, pinfo in parent_infos.items():
            if is_landppt_process(pinfo, root):
                verified_pids.append(ppid)
                proc_info[ppid] = pinfo

    # Stop parent launcher before child workers when both are in our list, so supervisors don't respawn.
    verified_set = set(verified_pids)
    ordered_pids = sorted(
        verified_pids,
        key=lambda p: (
            1 if int(proc_info.get(p, {}).get("parent_pid") or 0) in verified_set else 0,
            p,
        ),
    )

    print(f"正在关闭 LandPPT（端口 {port}，PID: {', '.join(str(p) for p in ordered_pids)}）...")
    for pid in ordered_pids:
        if _pid_alive(pid):
            _terminate_pid(pid)

    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        remaining_listen = [p for p in find_listening_pids(port) if p not in excluded]
        remaining_alive = [p for p in ordered_pids if _pid_alive(p)]
        if not remaining_listen and not remaining_alive and _is_lock_free(lock_file):
            try:
                pid_file.unlink(missing_ok=True)
            except OSError:
                pass
            print(f"LandPPT 已成功关闭（端口 {port} 已释放）。")
            return 0
        time.sleep(0.25)

    print(f"等待 LandPPT 关闭超时，端口 {port} 仍未释放，请检查任务管理器。")
    return 1


def main() -> None:
    sys.exit(stop_landppt())


if __name__ == "__main__":
    main()
