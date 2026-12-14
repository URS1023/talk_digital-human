"""Resolve PDF and Markdown course sources."""

from __future__ import annotations

import os
import shlex
import subprocess
from contextlib import nullcontext
from contextlib import contextmanager
import tempfile
import time


@contextmanager
def mineru_machine_slot():
    """Serialize CPU model loads across local app copies to avoid commit exhaustion."""
    if os.name != 'nt':
        yield
        return
    import msvcrt
    path = Path(tempfile.gettempdir()) / 'course-studio-mineru.lock'
    with path.open('a+b') as stream:
        if path.stat().st_size == 0:
            stream.write(b'0');stream.flush()
        while True:
            try:
                stream.seek(0)
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
                break
            except OSError:
                time.sleep(1)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
from pathlib import Path


def parse_pdf(
    input_path: Path,
    output: Path,
    mineru_command: str,
    resume: bool,
    log_path: Path | None = None,
) -> Path:
    """Run MinerU's pipeline backend on CPU and locate its Markdown output."""
    parse_output = output / "_mineru"
    search_roots = [parse_output]
    configured_root = os.getenv("MINERU_OUTPUT_ROOT")
    if configured_root:
        search_roots.append(Path(configured_root))
    expected = [
        candidate
        for root in search_roots
        if root.exists()
        for candidate in root.rglob(f"{input_path.stem}.md")
    ]
    if resume and expected:
        return max(expected, key=lambda path: path.stat().st_mtime)

    command = [part.strip('"') for part in shlex.split(mineru_command, posix=False)] + [
        "-p",
        str(input_path),
        "-o",
        str(parse_output),
        "-b",
        "pipeline",
    ]
    mineru_env = os.environ.copy()
    mineru_env["MINERU_DEVICE_MODE"] = "cpu"
    mineru_env["MINERU_MODEL_SOURCE"] = "local"
    mineru_env["CUDA_VISIBLE_DEVICES"] = ""
    mineru_env.setdefault('MINERU_PROCESSING_WINDOW_SIZE', '16')
    if log_path:
        log_path.write_text('等待本机其他 MinerU 任务结束，然后开始解析。\n', encoding='utf-8')
    try:
        with mineru_machine_slot(), (log_path.open('w', encoding='utf-8') if log_path else nullcontext()) as log:
            kwargs = {'stdout': log, 'stderr': subprocess.STDOUT} if log else {}
            subprocess.run(command, check=True, env=mineru_env, **kwargs)
    except FileNotFoundError as error:
        raise RuntimeError(
            "MinerU command was not found. Install MinerU or set MINERU_COMMAND "
            "to the working parser command."
        ) from error
    markdown = list(parse_output.rglob(f"{input_path.stem}.md"))
    if not markdown:
        raise RuntimeError(
            f"MinerU completed but no Markdown for {input_path.name} was found "
            f"under {parse_output}."
        )
    return max(markdown, key=lambda path: path.stat().st_mtime)


__all__ = ["parse_pdf"]
