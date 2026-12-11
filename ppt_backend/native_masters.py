"""Published PowerPoint model files and native previews for the skills library."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore

import pymupdf

from ppt_backend import pdf_lock
from ppt_backend.deck_skills import NATIVE_PRESETS
from ppt_backend.storage import Problem

# Cover, agenda, divider, body and ending page numbers in each source deck.
ROLES = ("cover", "agenda", "section", "content", "summary")
NATIVE_PAGES = {id: item.pages for id, item in NATIVE_PRESETS.items()}
SAMPLE_PAGES = (1, 2, 3, 4, 5)
_office_processes = BoundedSemaphore(3)


def master_file(root: Path, template: str) -> Path | None:
    """Resolve only entries explicitly published in the local registry."""
    from ppt_backend import gorden
    if template in gorden.catalog():return gorden.catalog()[template]["folder"]/"template.pptx"
    if template in NATIVE_PAGES:
        candidate = root / "native-skill-masters" / template / "master.pptx"
        if candidate.is_file():
            return candidate
    return None


def sample_file(root: Path, template: str) -> Path | None:
    if master := master_file(root, template):
        sample = master.with_name("sample.pptx")
        return sample if sample.is_file() else master
    return None


def _office() -> str:
    if program := os.getenv("PPT_SOFFICE") or shutil.which("soffice.com") or shutil.which("soffice"):
        return program
    installed = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "LibreOffice/program/soffice.com"
    if installed.is_file():
        return str(installed)
    raise Problem(503, "native_preview_unavailable", "当前没有可用的 PowerPoint 预览转换器。")


def powerpoint_pdf(raw: bytes) -> bytes:
    with _office_processes, tempfile.TemporaryDirectory(prefix="ppt-master-render-") as tmp:
        directory = Path(tmp).resolve()
        source = directory / "presentation.pptx"
        source.write_bytes(raw)
        result = directory / "presentation.pdf"
        try:
            subprocess.run([_office(), f"-env:UserInstallation={(directory / 'profile').as_uri()}", "--headless",
                            "--convert-to", "pdf", "--outdir", str(directory), str(source)],
                           check=True, capture_output=True, timeout=70,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return result.read_bytes()
        except (OSError, subprocess.SubprocessError) as error:
            raise Problem(502, "native_preview_failed", "PowerPoint 样稿暂时无法渲染预览。") from error


@lru_cache(maxsize=24)
def _master_pdf(path: Path, modified: int) -> bytes:
    return powerpoint_pdf(path.read_bytes())


def master_preview(root: Path, template: str, role: str) -> bytes | None:
    from ppt_backend import gorden
    if template in gorden.catalog():
        return (gorden.catalog()[template]["folder"]/"preview.png").read_bytes()
    if not (path := sample_file(root, template)):
        return None
    positions = SAMPLE_PAGES if path.name == "sample.pptx" else NATIVE_PAGES[template]
    page_number = positions[ROLES.index(role)] - 1
    raw = _master_pdf(path, path.stat().st_mtime_ns)
    with pdf_lock, pymupdf.open(stream=raw, filetype="pdf") as pdf:
        if page_number >= len(pdf):
            raise Problem(500, "bad_template_page", "技能模板预览页与 PPTX 样稿不一致。")
        page = pdf[page_number]
        scale = 960 / page.rect.width
        return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
