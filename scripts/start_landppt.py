"""Windows one-click launcher. Keep the actual server configuration in run.py."""

import http.client
import json
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run  # Loads the project's .env with the same precedence as python run.py.


def is_landppt(host: str, port: int) -> bool:
    connection = http.client.HTTPConnection(host, port, timeout=5)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        data = json.loads(response.read(4096))
        if not (
            response.status == 200
            and isinstance(data, dict)
            and data.get("service") == "LandPPT API"
            and data.get("status") == "healthy"
        ):
            raise ValueError("Unexpected health response")
        return True
    except ConnectionRefusedError:
        return False
    finally:
        connection.close()


def open_dashboard(url: str) -> None:
    print(f"LandPPT 已就绪，项目列表地址为 {url}")
    if "--no-browser" not in sys.argv and not webbrowser.open(url):
        print("无法自动打开浏览器，请手动访问上面的地址。")


def wait_for_server(host: str, port: int, url: str) -> None:
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        time.sleep(0.5)
        try:
            if is_landppt(host, port):
                open_dashboard(url)
                return
        except (OSError, http.client.HTTPException, ValueError):
            continue
    print(f"启动时间较长，请查看服务日志。就绪后可手动访问 {url}")


_WINDOWS_SOFFICE_CANDIDATES = (
    Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
    Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
)


def _find_local_soffice() -> Optional[str]:
    configured = (os.environ.get("LANDPPT_SOFFICE_PATH") or "").strip()
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which("soffice")
    if found:
        return found
    for candidate in _WINDOWS_SOFFICE_CANDIDATES:
        if candidate.is_file():
            return str(candidate)
    return None


def _start_local_pptx_renderer() -> Optional[subprocess.Popen]:
    """Start the local LibreOffice spool worker when configured and soffice is installed."""
    raw_spool = (os.getenv("LANDPPT_PPTX_RENDER_SPOOL") or "").strip()
    if not raw_spool:
        return None
    spool_path = Path(raw_spool)
    if not spool_path.is_absolute():
        spool_path = (ROOT / spool_path).resolve()
    spool_path.mkdir(parents=True, exist_ok=True)
    os.environ["LANDPPT_PPTX_RENDER_SPOOL"] = str(spool_path)

    worker_script = ROOT / "scripts" / "pptx-renderer" / "worker.py"
    if not worker_script.is_file():
        return None
    soffice = _find_local_soffice()
    if not soffice:
        print("未检测到本机 LibreOffice（soffice），跳过自动启动本地 PPTX 渲染服务。")
        return None

    env = os.environ.copy()
    env["LANDPPT_PPTX_RENDER_SPOOL"] = str(spool_path)
    env["LANDPPT_SOFFICE_PATH"] = soffice
    popen_kwargs = {
        "cwd": str(ROOT),
        "env": env,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    proc = subprocess.Popen([sys.executable, "-X", "utf8", "-u", str(worker_script)], **popen_kwargs)
    print(f"已启动本地 PPTX 渲染服务（LibreOffice，PID={proc.pid}，spool={spool_path}）")
    return proc


def _stop_local_pptx_renderer(proc: Optional[subprocess.Popen]) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        proc.wait(timeout=5)
    except Exception:
        pass


def main() -> None:
    host = os.getenv("HOST", "127.0.0.1")
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
    port = int(os.getenv("PORT", "8000"))
    url = f"http://{'[' + host + ']' if ':' in host else host}:{port}/dashboard"
    try:
        ready = is_landppt(host, port)
    except (OSError, http.client.HTTPException, ValueError) as exc:
        sys.exit(f"端口 {port} 未返回正常的 LandPPT 状态，请检查服务或端口占用。({exc})")
    if ready:
        open_dashboard(url)
        return

    if not (ROOT / "src/landppt/web/static/antd/app.js").is_file():
        sys.exit("缺少前端资源。请先执行 npm ci --prefix frontend 和 npm run build --prefix frontend。")

    # Two quick double-clicks can arrive before Uvicorn starts listening.
    (ROOT / "data").mkdir(exist_ok=True)
    pid_file = ROOT / "data" / f"landppt-{port}.pid"
    with (ROOT / "data" / f"landppt-{port}.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            print("LandPPT 正在启动，请稍候。")
            return
        try:
            pid_file.write_text(str(os.getpid()), encoding="utf-8")
        except OSError:
            pass
        renderer_proc: Optional[subprocess.Popen] = None
        try:
            renderer_proc = _start_local_pptx_renderer()
            print("请保留此窗口，按 Ctrl+C 可停止服务。")
            threading.Thread(target=wait_for_server, args=(host, port, url), daemon=True).start()
            run.main()
        finally:
            _stop_local_pptx_renderer(renderer_proc)
            try:
                pid_file.unlink(missing_ok=True)
            except OSError:
                pass


if __name__ == "__main__":
    main()
