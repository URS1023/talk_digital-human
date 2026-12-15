"""Capture selected originals before queueing. Render and retry only from these copies."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps
from sqlalchemy import select

from ..banana_slides.models import BananaPage, BananaProject
from ..banana_slides.service import resolve_project_file
from ..courseware.service import embedded_frame
from ..database.database import SessionLocal
from ..database.models import Project, SlideData
from .client import DigitalHumanError
from .video_composition import render_html_slide_to_png


def _png(data: bytes) -> bytes:
    with Image.open(BytesIO(data)) as image:
        if image.width * image.height > 25_000_000:
            raise DigitalHumanError(422, "slide_too_large", "页面图像过大，请缩小图片后再制片。")
        image = ImageOps.exif_transpose(image).convert("RGBA")
        canvas = Image.new("RGB", image.size, "white")
        canvas.paste(image, mask=image.getchannel("A"))
        result = BytesIO()
        canvas.save(result, "PNG")
        return result.getvalue()


def source_page(user_id: int, kind: str, project_id: str, slide_id: str) -> tuple[bytes | str, dict]:
    """Resolve one page through its owning project. Never substitute an adjacent page."""
    with SessionLocal() as db:
        if kind == "landppt":
            page = db.scalar(
                select(SlideData).join(Project, Project.project_id == SlideData.project_id)
                .where(Project.user_id == user_id, Project.project_id == project_id, SlideData.slide_id == slide_id)
            )
            if page and page.html_content.strip():
                markup, metadata = page.html_content, page.slide_metadata or {}
                return embedded_frame(markup) or markup, metadata
        if kind == "banana":
            page = db.scalar(
                select(BananaPage).join(BananaProject, BananaProject.id == BananaPage.project_id)
                .where(BananaProject.user_id == user_id, BananaProject.id == project_id, BananaPage.id == slide_id)
            )
            if page and page.current_image_path:
                file = resolve_project_file(user_id, project_id, page.current_image_path)
                if file.is_file():
                    return _png(file.read_bytes()), {}
    raise DigitalHumanError(404, "slide_missing", "本页已移除或无权访问，请重新载入课件。")


def capture_sources(user_id: int, kind: str, project_id: str, pages: list[dict], folder: Path) -> None:
    """Freeze HTML for deferred rendering, and PNG frames for image-only slides."""
    for page in pages:
        media, metadata = source_page(user_id, kind, project_id, page["slide_id"])
        name = f"slide-{page['position']:02d}"
        if isinstance(media, str):
            (folder / f"{name}.html").write_text(media, encoding="utf-8")
        else:
            (folder / f"{name}.png").write_bytes(media)
        if metadata.get("ocr_regions"):
            (folder / f"{name}.json").write_text(json.dumps(metadata["ocr_regions"], ensure_ascii=False), encoding="utf-8")


def job_frame(user_id: int, kind: str, project_id: str | None, page: dict, folder: Path) -> bytes | None:
    if kind == "custom":
        return None
    name = f"slide-{page['position']:02d}"
    image = folder / f"{name}.png"
    if image.is_file():
        return image.read_bytes()
    source = folder / f"{name}.html"
    if source.is_file():
        media = source.read_text(encoding="utf-8")
    else:
        # Jobs saved before per-page captures were introduced.
        media, _ = source_page(user_id, kind, project_id or "", page.get("slide_id") or "")
    data = render_html_slide_to_png(media, page.get("title", "")) if isinstance(media, str) else media
    tmp = image.with_suffix(".pending")
    tmp.write_bytes(data)
    tmp.replace(image)
    source.unlink(missing_ok=True)
    return data


def get_regions(image: bytes, regions: Any = None) -> list[dict]:
    if isinstance(regions, list) and regions:
        return regions
    from ..courseware.vision import recognize

    return recognize(image)
