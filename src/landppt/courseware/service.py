"""Materialize a source as one owned, ordinary LandPPT project, in one transaction."""

from __future__ import annotations

import base64
import hashlib
import html
import re
import uuid
from io import BytesIO

from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..database.database import SessionLocal
from ..database.models import Project, SlideData, SpeechScript, TodoBoard, TodoStage


def project_key(user_id: int, source_kind: str, source_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"landppt:courseware:{user_id}:{source_kind}:{source_id}"))


def artwork(raw: bytes) -> tuple[str, str]:
    """Keep slide images portable for the existing presentation, export and rendering engines."""
    with Image.open(BytesIO(raw)) as original:
        if original.width * original.height > 25_000_000:
            raise ValueError("图片像素过多，请缩小后再试")
        image = ImageOps.exif_transpose(original)
        image.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
        output = BytesIO()
        if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
            image.save(output, format="PNG", optimize=True)
            mime = "image/png"
        else:
            image.convert("RGB").save(output, format="JPEG", quality=95, subsampling=0)
            mime = "image/jpeg"
    return mime, base64.b64encode(output.getvalue()).decode("ascii")


def image_html(raw: bytes, title: str, *, lossless=False) -> str:
    if lossless and raw.startswith(b"\x89PNG"):
        mime, encoded = "image/png", base64.b64encode(raw).decode("ascii")
    else:
        mime, encoded = artwork(raw)
    return (
        '<!doctype html><html lang="zh"><head><meta charset="utf-8">'
        '<style>*{box-sizing:border-box}body{margin:0;background:#fff}'
        '.slide{position:relative;width:1280px;height:720px;overflow:hidden}</style></head>'
        '<body><div class="slide"><img data-courseware-page="1" alt="'
        + html.escape(title, quote=True)
        + f'" style="display:block;width:100%;height:100%;object-fit:contain" src="data:{mime};base64,{encoded}">'
        '</div></body></html>'
    )


def embedded_frame(markup: str) -> bytes | None:
    """Fast path for an unmodified imported page. All coordinates use the 16:9 canvas."""
    if ('data-courseware-page="1"' not in markup or markup.count("<img") != 1
            or "data-courseware-layer" in markup or re.search(r"</?svg\b|<canvas\b", markup)):
        return None
    match = re.search(r'src="data:image/(?:png|jpeg);base64,([A-Za-z0-9+/=]+)"', markup)
    if not match or re.sub(r"<[^>]*>", "", markup.split("<body>")[-1]).strip():
        return None
    with Image.open(BytesIO(base64.b64decode(match[1]))) as image:
        if image.width * image.height > 25_000_000:
            raise ValueError("图片像素过多")
        canvas = Image.new("RGB", (1920, 1080), "white")
        fitted = ImageOps.contain(image.convert("RGBA"), canvas.size, Image.Resampling.LANCZOS)
        canvas.paste(fitted, ((1920 - fitted.width) // 2, (1080 - fitted.height) // 2), fitted)
        buf = BytesIO()
        canvas.save(buf, "PNG")
        return buf.getvalue()


def add_script(db, project_id: str, index: int, title: str, script: str) -> None:
    if script.strip():
        db.add(SpeechScript(project_id=project_id, slide_index=index, language="zh",
                            slide_title=title, script_content=script.strip(), generation_type="single",
                            tone="conversational", target_audience="general_public",
                            language_complexity="moderate", speaking_pace="normal"))


def create_deck(user_id: int, title: str, pages: list[dict], *, source_kind: str, source_id: str) -> str:
    """Idempotent by source and owner. Reopening a source must preserve subsequent edits."""
    if not pages or not source_id or not source_kind:
        raise ValueError("课件来源或页面为空")
    pid = project_key(user_id, source_kind, source_id)
    with SessionLocal() as db:
        if db.scalar(select(Project.id).filter_by(project_id=pid, user_id=user_id)):
            return pid
    title = (title.strip() or "未命名课件")[:255]
    outline, records = [], []
    for i, page in enumerate(pages):
        label = str(page.get("title") or f"第 {i + 1} 页")[:255]
        metadata = dict(page.get("metadata") or {})
        image = page.get("image_bytes")
        content = image_html(image, label) if image else page.get("html")
        if not content or not content.strip():
            raise ValueError(f"第 {i + 1} 页没有可用内容")
        metadata.update(slide_kind="image" if image else "vector", source_kind=source_kind)
        sid = str(uuid.uuid5(uuid.UUID(pid), str(page.get("source_page_id") or i)))
        outline.append({"page_number": i + 1, "title": label, "slide_id": sid,
                        "content_type": "content", "content_points": page.get("points") or []})
        records.append(SlideData(project_id=pid, slide_id=sid, slide_index=i, title=label,
                                 html_content=content, content_type="content", slide_metadata=metadata))
    if len({r.slide_id for r in records}) != len(records):
        raise ValueError("来源页标识重复")
    if sum(len(r.html_content) for r in records) > 100_000_000:
        raise ValueError("课件图像内容过大，请按章节拆分导入")
    project = Project(project_id=pid, user_id=user_id, title=title, topic=title, scenario="general",
                      status="completed", outline={"title": title, "slides": outline,
                                                   "total_slides": len(records)},
                      confirmed_requirements={"topic": title, "page_count": len(records), "language": "zh"},
                      project_metadata={"source_kind": source_kind, "source_id": source_id,
                                        "language": "zh", "render_mode": "html"})
    board = TodoBoard(project_id=pid, current_stage_index=2, overall_progress=100)
    for i, (key, label) in enumerate([("requirements_confirmation", "确认来源"),
                                      ("outline_generation", "整理大纲"), ("ppt_creation", "导入课件")]):
        board.stages.append(TodoStage(project_id=pid, stage_id=key, stage_index=i, title=label,
                                     description=label, status="completed", progress=100))
    with SessionLocal() as db:
        try:
            db.add(project)
            db.flush()
            if source_kind == "banana":
                from ..workspace_hub.assets import inherit_image_placement

                inherit_image_placement(db, user_id, source_id, pid)
                # Copy visual preferences once, never transfer public access or its tokens.
                from ..distribution.models import CoursewareSharePolicy

                old_policy = db.scalar(select(CoursewareSharePolicy).filter_by(
                    user_id=user_id, target_kind="banana", target_id=source_id))
                if old_policy and not db.scalar(select(CoursewareSharePolicy.id).filter_by(
                        user_id=user_id, target_kind="landppt", target_id=pid)):
                    fields = ("watermark_enabled", "watermark_text", "watermark_opacity", "watermark_spacing",
                              "watermark_size", "pointer_enabled", "pointer_shape")
                    db.add(CoursewareSharePolicy(user_id=user_id, target_kind="landppt", target_id=pid,
                                                 **{k: getattr(old_policy, k) for k in fields}))
            db.add_all([board, *records])
            for i, row in enumerate(records):
                add_script(db, pid, i, row.title, str(pages[i].get("script") or ""))
            db.commit()
        except IntegrityError:
            db.rollback()
            if not db.scalar(select(Project.id).filter_by(project_id=pid, user_id=user_id)):
                raise
    return pid


def import_pptx(user_id: int, title: str, raw: bytes) -> str:
    import fitz
    from pptx import Presentation
    from ..services.template_package.pptx_import import normalize_pptx
    from ..services.template_package.pptx_render import render_input, render_pdf

    digest = hashlib.sha256(raw).hexdigest()
    key = project_key(user_id, "pptx", digest)
    with SessionLocal() as db:
        if db.scalar(select(Project.id).filter_by(project_id=key, user_id=user_id)):
            return key
    normalized = normalize_pptx(raw)
    deck = Presentation(BytesIO(normalized))
    # Hidden speaker-only material must not silently become a distributable slide.
    visible = [(n, s) for n, s in enumerate(deck.slides, 1)
               if str(s._element.get("show", "1")).lower() not in {"false", "0", "off"}]
    if len(visible) > 100:
        raise ValueError("单次最多导入 100 页，请按章节拆分")
    if not visible:
        raise ValueError("演示文稿没有可见页")
    pdf, _ = render_pdf(render_input(normalized, [n for n, _ in visible]))
    pages = []
    with fitz.open(stream=pdf, filetype="pdf") as doc:
        if len(doc) != len(visible):
            raise ValueError("转换后页数与原稿不一致，未保存。请检查文件后重试")
        for i, (number, slide) in enumerate(visible):
            page = doc[i]
            width, height = page.rect.width, page.rect.height
            scale = min(1920 / width, 1080 / height)
            sx, sy = width * scale / 1920, height * scale / 1080
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
            lines = []
            for block in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]:
                for line in block.get("lines", []):
                    text = "".join(s["text"] for s in line["spans"]).strip()
                    if not text:
                        continue
                    x, y, right, bottom = line["bbox"]
                    lines.append(dict(text=text, x=(1-sx)/2 + x/width*sx, y=(1-sy)/2 + y/height*sy,
                                      w=(right-x)/width*sx,
                                      h=(bottom-y)/height*sy, confidence=1.0))
            label = (slide.shapes.title.text if slide.shapes.title is not None else "").strip()
            pages.append({"title": label or (lines[0]["text"][:80] if lines else f"第 {number} 页"),
                          "source_page_id": number, "image_bytes": pix.tobytes("jpeg", jpg_quality=94),
                          "script": notes.text if notes is not None else "",
                          "metadata": {"original_page": number, "ocr_regions": lines,
                                       "source_text": "\n".join(line["text"] for line in lines)}})
    return create_deck(user_id, title, pages, source_kind="pptx", source_id=digest)


class IncompleteImageDeck(ValueError):
    """Only the completed artwork is available for a partial narration."""


def image_project(user_id: int, project_id: str) -> str:
    from ..banana_slides.models import BananaProject
    from ..banana_slides.service import resolve_project_file

    with SessionLocal() as db:
        source = db.scalar(select(BananaProject).filter_by(id=project_id, user_id=user_id))
        if source is None:
            raise LookupError("找不到图像课件")
        key = project_key(user_id, "banana", project_id)
        if db.scalar(select(Project.id).filter_by(project_id=key, user_id=user_id)):
            return key
        pages = []
        for pg in source.pages:
            if not pg.current_image_path:
                raise IncompleteImageDeck("请先完成所有页面的生图，或在精修台单独插入已完成的页面")
            image = resolve_project_file(user_id, project_id, pg.current_image_path)
            points = pg.get_outline_points()
            pages.append({"title": pg.title, "source_page_id": pg.id, "image_bytes": image.read_bytes(),
                          "points": points, "script": "。".join(points) or pg.description_text or "",
                          "metadata": {"source_page_id": pg.id, "source_version": pg.current_version_number,
                                       "source_text": "\n".join([pg.title, *points, pg.description_text or ""])}})
        return create_deck(user_id, source.title, pages, source_kind="banana", source_id=project_id)
