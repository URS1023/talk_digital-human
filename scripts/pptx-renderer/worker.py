"""One conversion at a time; run with network=none and a shared spool directory."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SPOOL = Path(os.environ.get("LANDPPT_PPTX_RENDER_SPOOL") or "/spool")
HEALTH_DEADLINE = Path(
    os.environ.get("LANDPPT_PPTX_RENDER_HEALTH_FILE")
    or (
        Path(tempfile.gettempdir()) / "landppt-pptx-renderer.deadline"
        if os.name == "nt"
        else "/tmp/landppt-pptx-renderer.deadline"
    )
)
POLL_STALL_TIMEOUT = 15
CONVERSION_TIMEOUT = 100

_WINDOWS_SOFFICE_CANDIDATES = (
    Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
    Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
)


def find_soffice() -> str:
    configured = (os.environ.get("LANDPPT_SOFFICE_PATH") or "").strip()
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which("soffice")
    if found:
        return found
    if os.name == "nt":
        for candidate in _WINDOWS_SOFFICE_CANDIDATES:
            if candidate.is_file():
                return str(candidate)
    return "soffice"


def list_installed_fonts():
    if os.name != "nt":
        return sorted(
            set(subprocess.check_output(["fc-list", ":", "family"], text=True).splitlines())
        )
    fonts = set()
    try:
        import winreg

        reg_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, reg_path) as key:
                    index = 0
                    while True:
                        try:
                            name, _, _ = winreg.EnumValue(key, index)
                        except OSError:
                            break
                        index += 1
                        cleaned = re.sub(r"\s*\([^)]*\)\s*$", "", str(name)).strip()
                        for part in cleaned.split("&"):
                            family = part.strip()
                            if family:
                                fonts.add(family)
            except OSError:
                continue
    except Exception:
        pass
    return sorted(fonts)


def refresh_health(timeout):
    staging = HEALTH_DEADLINE.with_suffix(".tmp")
    staging.write_text(str(time.monotonic() + timeout), encoding="ascii")
    staging.replace(HEALTH_DEADLINE)


def check_health():
    try:
        deadline = float(HEALTH_DEADLINE.read_text(encoding="ascii"))
    except (OSError, ValueError):
        raise SystemExit("PPTX renderer heartbeat unavailable") from None
    if deadline > time.monotonic():
        return
    raise SystemExit("PPTX renderer heartbeat expired")


def _terminate_process_tree(process):
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def convert(job, fonts):
    result = {}
    try:
        soffice = find_soffice()
        with tempfile.TemporaryDirectory(prefix="lo-") as profile:
            user = Path(profile) / "user"
            user.mkdir()
            (user / "registrymodifications.xcu").write_text(
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
                '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
                '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
                "</item></oor:items>",
                encoding="utf-8",
            )
            command = [
                soffice,
                f"-env:UserInstallation={Path(profile).as_uri()}",
                "--headless",
                "--nologo",
                "--nodefault",
                "--nofirststartwizard",
                "--convert-to",
                'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}',
                "--outdir",
                str(job),
                str(job / "input.pptx"),
            ]
            popen_kwargs = {
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = (
                    getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                    | getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
            else:
                popen_kwargs["start_new_session"] = True
            process = subprocess.Popen(command, **popen_kwargs)
            try:
                process.wait(timeout=CONVERSION_TIMEOUT)
            except subprocess.TimeoutExpired:
                _terminate_process_tree(process)
                raise ValueError(f"PPTX 渲染超过 {CONVERSION_TIMEOUT} 秒")
            if process.returncode or not (job / "input.pdf").exists():
                raise ValueError("LibreOffice 无法渲染此文件")
            result["fonts"] = fonts
    except Exception as exc:
        result = {"error": str(exc)}
    if job.exists():
        staging = job / "result.tmp"
        staging.write_text(json.dumps(result), encoding="utf-8")
        staging.replace(job / "result.json")


def reap():
    """As PID 1 on Linux, collect LibreOffice's orphaned helpers (gpg, gpgconf).

    Without this every conversion leaves zombies until the container's PID
    limit is reached and soffice can no longer start.
    """
    if os.name == "nt":
        return
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if not pid:
            return


def process_jobs(fonts):
    refresh_health(POLL_STALL_TIMEOUT)
    reap()
    for job in sorted(SPOOL.glob("pptx-*")):
        ready = job / "ready"
        if job.is_symlink() or not ready.is_file():
            continue
        try:
            ready.rename(job / "running")
        except FileNotFoundError:
            continue
        # Only the worker loop can renew the deadline. Allow the full render
        # timeout plus cleanup before the probe calls a conversion stalled.
        refresh_health(CONVERSION_TIMEOUT + POLL_STALL_TIMEOUT)
        convert(job, fonts)
        refresh_health(POLL_STALL_TIMEOUT)


def main():
    try:
        SPOOL.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    HEALTH_DEADLINE.unlink(missing_ok=True)
    fonts = list_installed_fonts()
    while True:
        process_jobs(fonts)
        time.sleep(0.25)


if __name__ == "__main__":
    if sys.argv[1:] == ["--healthcheck"]:
        check_health()
    else:
        main()
