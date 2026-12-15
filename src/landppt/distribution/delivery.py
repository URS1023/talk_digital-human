"""Resolve the saved policy at download time without modifying the source file."""

from __future__ import annotations

import asyncio
import tempfile
from io import BytesIO
from pathlib import Path

from sqlalchemy import select
from starlette.background import BackgroundTask
from starlette.responses import FileResponse, Response

from ..database.database import SessionLocal
from ..digital_human.models import DigitalHumanJob
from .models import CoursewareSharePolicy
from .watermark import (
    WatermarkStyle, apply_watermark_to_mp4, render_watermark_preview_png,
)


def style_from_policy(policy: CoursewareSharePolicy) -> WatermarkStyle:
    return WatermarkStyle(
        enabled=bool(policy.watermark_enabled),
        text=(policy.watermark_text or "云天智慧").strip() or "云天智慧",
        opacity=max(0.02, min(0.35, float(policy.watermark_opacity or 0.09))),
        spacing=max(65, min(200, int(policy.watermark_spacing or 100))),
        size=max(14, min(42, int(policy.watermark_size or 24))),
    )


def saved_style(user_id: int, kind: str, target_id: str) -> WatermarkStyle | None:
    """Explicit video settings take precedence over inherited source branding."""
    if not user_id or not target_id:
        return None
    with SessionLocal() as db:
        def lookup(key, value):
            return db.scalar(select(CoursewareSharePolicy).where(
                CoursewareSharePolicy.user_id == user_id,
                CoursewareSharePolicy.target_kind == key,
                CoursewareSharePolicy.target_id == value,
            ))

        policy = lookup(kind, target_id)
        if policy is None and kind == "video":
            source = db.execute(select(DigitalHumanJob.source_type, DigitalHumanJob.source_project_id).where(
                DigitalHumanJob.id == target_id, DigitalHumanJob.user_id == user_id,
            )).first()
            if source and source.source_type in ("landppt", "banana") and source.source_project_id:
                policy = lookup(source.source_type, source.source_project_id)
        return style_from_policy(policy) if policy else None


def _mark_presentation(data: bytes, style: WatermarkStyle) -> bytes:
    from pptx import Presentation

    deck = Presentation(BytesIO(data))
    width, height = deck.slide_width, deck.slide_height
    layer = render_watermark_preview_png(style, 1920, min(4096, round(1920 * height / width)))
    for slide in deck.slides:
        stamp = slide.shapes.add_picture(BytesIO(layer), 0, 0, width=width, height=height)
        stamp.name = "云智课件 · 品牌水印"
    output = BytesIO()
    deck.save(output)
    return output.getvalue()


def _mark_pdf(data: bytes, style: WatermarkStyle) -> bytes:
    import fitz

    with fitz.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            ratio = page.rect.height / max(1, page.rect.width)
            png = render_watermark_preview_png(style, 1600, min(4096, round(1600 * ratio)))
            page.insert_image(page.rect, stream=png, overlay=True, keep_proportion=False)
        return doc.tobytes(garbage=3, deflate=True)


def watermark_pptx(data: bytes, user_id: int, kind: str, target_id: str) -> bytes:
    style = saved_style(user_id, kind, target_id)
    return _mark_presentation(data, style) if style and style.enabled else data


def watermark_pdf(data: bytes, user_id: int, kind: str, target_id: str) -> bytes:
    style = saved_style(user_id, kind, target_id)
    return _mark_pdf(data, style) if style and style.enabled else data


def watermark_video(path: Path, user_id: int, kind: str, target_id: str) -> Path:
    style = saved_style(user_id, kind, target_id)
    return apply_watermark_to_mp4(path, style) if style and style.enabled else path


async def branded_artifact(artifact, service, headers):
    """Keep ordinary streams cheap. Large video artifacts spool to disk for FFmpeg."""
    suffix = Path(artifact.filename or "").suffix.lower()
    if suffix not in (".pptx", ".mp4", ".pdf"):
        return None
    owner = getattr(artifact, "user_id", None)
    project = getattr(artifact, "project_id", None)
    if not owner or not project:
        return None
    style = await asyncio.to_thread(saved_style, owner, "landppt", project)
    if not style or not style.enabled:
        return None
    headers = {**headers, "Cache-Control": "private, no-store"}
    if suffix != ".mp4":
        data = bytearray()
        async for chunk in service.open_stream(artifact):
            data.extend(chunk)
        fn = _mark_presentation if suffix == ".pptx" else _mark_pdf
        result = await asyncio.to_thread(fn, bytes(data), style)
        return Response(result, media_type=artifact.content_type, headers=headers)

    folder = tempfile.TemporaryDirectory(prefix="courseware-export-")
    source = Path(folder.name) / "original.mp4"
    dest = Path(folder.name) / "branded.mp4"
    try:
        with source.open("wb") as output:
            async for chunk in service.open_stream(artifact):
                await asyncio.to_thread(output.write, chunk)
        await asyncio.to_thread(apply_watermark_to_mp4, source, style, dst_mp4=dest)
        return FileResponse(dest, media_type="video/mp4", headers=headers,
                            background=BackgroundTask(folder.cleanup))
    except BaseException:
        folder.cleanup()
        raise
