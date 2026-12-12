"""File ingestion, template lookup, and outline generation."""

from __future__ import annotations

import io
import json
import logging
import re
import sqlite3
from pathlib import Path
from zipfile import ZipFile

import pymupdf
from docx import Document
from PIL import Image, ImageOps
from pptx import Presentation

from ppt_backend import pdf_lock
from ppt_backend.ai import model_outline, model_settings
from ppt_backend.deck_skills import NATIVE_PRESETS
from ppt_backend.image_styles import resolve_style, style_direction, style_font
from ppt_backend.models import OutlinePage, ProjectContent, Slide, SourceReference, Template
from ppt_backend.storage import Problem, Store

LOG = logging.getLogger(__name__)
MAX_UPLOAD = 20 * 1024 * 1024
MAX_SOURCE_CHARS = 60_000
MAX_SOURCE_PAGES = 100
DOCUMENT_SUFFIXES = {".txt", ".md", ".pdf", ".docx", ".pptx"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}

BUILTIN_TEMPLATES = {"auto": Template(id="auto", name="自主设计", background="#FAF9F5",
                                      foreground="#24384C", accent="#356479")}


def is_simple_template(label: str) -> bool:
    return bool(re.search(r"简约|极简|简洁|精简|\bminimal(?:ist|ism)?\b", label, re.I))


def template_for(db: sqlite3.Connection, workspace: str, template_id: str) -> Template:
    """Read an original built-in or workspace template."""
    if template_id in BUILTIN_TEMPLATES:
        return BUILTIN_TEMPLATES[template_id]
    from ppt_backend import gorden
    if template_id in gorden.catalog():
        return gorden.themes(include_simple=True)[template_id]
    row = db.execute("SELECT content FROM templates WHERE id=? AND workspace=?", (template_id, workspace)).fetchone()
    if not row:
        raise Problem(404, "template_not_found", "Template not found")
    return Template.model_validate_json(row["content"])


def project_theme(db,workspace,content):
    base=template_for(db,workspace,content.template_id)
    if content.uses_storyboard() and not content.full_page_image:
        style = resolve_style(content)
        return base.model_copy(update={**style_direction(style).model_dump(exclude={"rationale"}),
                                       "font": style_font(style)})
    if content.template_id=="auto" and content.art_direction:
        return base.model_copy(update=content.art_direction.model_dump(exclude={"rationale"}))
    return base


def validate_assets(store: Store, db: sqlite3.Connection, workspace: str, content: ProjectContent) -> None:
    """Validate reference ownership and ensure the declared file type agrees."""
    template_for(db, workspace, content.template_id)
    from ppt_backend import gorden
    if content.template_id in gorden.catalog() and content.ratio!="16:9":
        raise Problem(422,"template_ratio","这套原生样板使用 16:9，请选择宽屏比例。")
    if content.author_skill not in {"auto","gorden-ppt-skill"} and not db.execute("SELECT 1 FROM approved_skills WHERE workspace=? AND id=?", (workspace,content.author_skill)).fetchone():
        raise Problem(422, "skill_unpublished", "该技能尚未通过评审。")
    assets = {}
    for asset_id in content.source_ids:
        assets[asset_id] = store.asset(db, workspace, asset_id)
        if assets[asset_id]["kind"] != "document":
            raise Problem(422, "incompatible_asset", "Project sources must be documents")
    for page in [*content.outline, *content.slides]:
        for ref in page.references:
            if ref.asset_id not in assets or ref.locator not in {
                chunk["locator"] for chunk in assets[ref.asset_id]["data"]["chunks"]
            }:
                raise Problem(422, "invalid_source_reference", "Reference must point to a selected document location")
    image_ids = set(content.illustration_ids) | {
        image.asset_id for p in content.slides
        for image in (p.image, p.background_image, p.full_page, *(p.image_canvas.photos if p.image_canvas else []))
        if image and image.asset_id
    }
    for image_id in image_ids:
        if store.asset(db, workspace, image_id)["kind"] != "image":
            raise Problem(422, "incompatible_asset", "Slide media must reference an uploaded image")


def _open_package(raw: bytes, expected: str) -> None:
    with ZipFile(io.BytesIO(raw)) as package:
        parts = package.infolist()
        if expected not in package.namelist() or len(parts) > 2000 or sum(p.file_size for p in parts) > 120 * 1024**2:
            raise Problem(422, "invalid_package", "Office package is invalid or exceeds its expanded size limit")


def _pdf_chunks(raw: bytes, ocr_language: str | None) -> tuple[list[tuple[str, str]], list[str]]:
    pages, warnings = [], []
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        if doc.needs_pass:
            raise Problem(422, "encrypted_pdf", "Unlock this PDF before importing")
        if doc.page_count > MAX_SOURCE_PAGES:
            raise Problem(422, "page_limit", f"Use at most {MAX_SOURCE_PAGES} PDF pages")
        for index, page in enumerate(doc, 1):
            data = page.get_text().strip()
            if not data and ocr_language:
                try:
                    text_page = page.get_textpage_ocr(language=ocr_language, dpi=150, full=True)
                    data = page.get_text(textpage=text_page).strip()
                except (RuntimeError, ValueError) as err:
                    raise Problem(422, "ocr_unavailable", "Install Tesseract language data or upload searchable text") from err
            if data:
                pages.append((f"page:{index}", data))
            else:
                warnings.append(f"Page {index} has no readable text")
    return pages, warnings


def _pptx_chunks(raw: bytes) -> tuple[list[tuple[str, str]], list[dict]]:
    _open_package(raw, "ppt/presentation.xml")
    chunks, pages = [], []
    source = Presentation(io.BytesIO(raw))
    if len(source.slides) > 50:
        raise Problem(422, "page_limit", "Import at most 50 slides")
    for index, slide in enumerate(source.slides, 1):
        title = slide.shapes.title
        paragraphs = [
            p.text.strip()
            for shape in slide.shapes if shape.has_text_frame and (title is None or shape.shape_id != title.shape_id)
            for p in shape.text_frame.paragraphs if p.text.strip()
        ]
        if title and title.text.strip():
            heading = title.text.strip()
        elif paragraphs:
            heading = paragraphs.pop(0)
        else:
            heading = f"Slide {index}"
        notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        for shape in slide.shapes:
            if shape.has_table:
                paragraphs.extend(" / ".join(cell.text for cell in row.cells) for row in shape.table.rows)
        pages.append({"title": heading[:140], "bullets": [line[:300] for line in paragraphs[:8] if line.strip()],
                      "notes": notes.text[:4000] if notes else ""})
        chunks.append((f"slide:{index}", "\n".join([heading, *paragraphs])))
    return chunks, pages


def parse_asset(filename: str, raw: bytes, ocr_language: str | None) -> tuple[str, str, bytes, dict]:
    """Normalize uploaded images and extract structured source text from documents."""
    suffix = Path(filename).suffix.lower()
    if len(raw) > MAX_UPLOAD:
        raise Problem(413, "file_too_large", "The upload limit is 20 MiB")
    if not raw:
        raise Problem(422, "empty_file", "The upload is empty")
    chunks, warnings, slides, tables = [], [], [], []
    try:
        if suffix in IMAGE_SUFFIXES:
            with Image.open(io.BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as img:
                if img.width * img.height > 25_000_000:
                    raise Problem(422, "image_too_large", "The image is larger than 25 megapixels")
                normalized = ImageOps.exif_transpose(img).convert("RGBA")
                normalized.thumbnail((2400, 2400))
                payload = io.BytesIO()
                normalized.save(payload, format="PNG")
                return "image", "image/png", payload.getvalue(), {"width": normalized.width, "height": normalized.height}
        if suffix == ".pdf":
            with pdf_lock:
                chunks, warnings = _pdf_chunks(raw, ocr_language)
        elif suffix == ".docx":
            _open_package(raw, "word/document.xml")
            document = Document(io.BytesIO(raw))
            blocks = [p.text for p in document.paragraphs if p.text.strip()]
            for table in document.tables:
                rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
                blocks.extend(" / ".join(row) for row in rows)
                if 3 <= len(rows) <= 7 and all(len(row) == 2 for row in rows):
                    tables.append(rows)
            chunks = [(f"block:{index}", text) for index, text in enumerate(blocks, 1)]
        elif suffix == ".pptx":
            chunks, slides = _pptx_chunks(raw)
            warnings = ["Text, table text and notes were imported. Original drawing, media and animations are retained in the source file."]
        elif suffix in {".txt", ".md"}:
            text = raw.decode("utf-8-sig")
            parts = [part for part in re.split(r"\n\s*\n", text) if part.strip()]
            chunks = [(f"block:{index}", part) for index, part in enumerate(parts, 1)]
        else:
            raise Problem(415, "unsupported_file", "Upload TXT, Markdown, PDF, DOCX, PPTX, PNG, JPEG, or WebP")
    except Problem:
        raise
    except Exception as err:
        LOG.info("Could not parse an uploaded %s file: %s", suffix, type(err).__name__)
        raise Problem(422, "invalid_file", "The file is damaged, unreadable, or encoded incorrectly") from err
    remaining, normalized_chunks = MAX_SOURCE_CHARS, []
    for locator, text in chunks:
        if remaining <= 0:
            warnings.append("Source text was limited to 60,000 characters")
            break
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", "", text).strip()
        if cleaned:
            normalized_chunks.append({"locator": locator, "text": cleaned[:remaining]})
            if len(cleaned) > remaining:
                warnings.append("Source text was limited to 60,000 characters")
            remaining -= len(cleaned)
    if not normalized_chunks:
        raise Problem(422, "no_readable_text", "No readable text was found. Try OCR or supply text manually.")
    types = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown",
             ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
             ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}
    return "document", types[suffix], raw, {
        "chunks": normalized_chunks, "warnings": warnings, "slides": slides, "tables": tables[:24],
    }


def document_illustrations(filename: str, raw: bytes) -> list[tuple[bytes, dict]]:
    """Read a bounded selection of real embedded Word images after document validation."""
    if Path(filename).suffix.lower() != ".docx":
        return []
    images = []
    with ZipFile(io.BytesIO(raw)) as package:
        for part in package.infolist():
            if len(images) == 6:
                break
            if not (part.filename.startswith("word/media/") and Path(part.filename).suffix.lower() in IMAGE_SUFFIXES
                    and part.file_size <= 8 * 1024**2):
                continue
            try:
                _, _, data, size = parse_asset(part.filename, package.read(part), None)
            except Problem:
                continue
            if min(size["width"], size["height"]) >= 360 and len(data) <= 8 * 1024**2:
                images.append((data, size))
    return images


def document_sources(store: Store, db: sqlite3.Connection, workspace: str, project: ProjectContent) -> list[dict]:
    """Collect source excerpts together with their authorized locators."""
    output = [{"text": project.source_text}] if project.source_text else []
    for asset_id in project.source_ids:
        asset = store.asset(db, workspace, asset_id)
        output.extend({**chunk, "asset_id": asset_id} for chunk in asset["data"]["chunks"])
    output.extend({"text": item.snippet, "title": item.title, "url": item.url, "date": item.date}
                  for item in project.research_sources if project.web_research)
    return output


ZH_PHASES = (
    ("目标与边界", ["描述希望达成的结果", "明确讨论范围与成功标准", "记录必须处理的限制和依赖"]),
    ("会前准备", ["准备必要资料并提前发给参与者", "确认分工和要讨论的问题", "列出需要提前决定的事项"]),
    ("执行步骤", ["从影响最大的一项开始", "依次检查输入、执行动作和交付结果", "遇到偏差时记录并指定后续处理人"]),
    ("常见风险", ["核对内容、时间和资源是否匹配", "识别缺少事实依据的判断", "为关键风险准备替代方案"]),
    ("验证与复盘", ["核对交付结果和预期是否一致", "记录发现的问题及改进措施", "约定下一次检查时间"]),
    ("行动清单", ["写下结论和下一步动作", "为每项动作指定负责人和截止时间", "使用共享记录追踪进展"]),
)
EN_PHASES = (
    ("Goals and boundaries", ["Describe the intended outcome", "Agree the scope and success criteria", "Record constraints and dependencies"]),
    ("Preparation", ["Share the necessary material in advance", "Confirm responsibilities and discussion points", "List decisions that need advance input"]),
    ("Execution", ["Start with the highest-impact item", "Check inputs, actions, and deliverables in order", "Record exceptions and give each one an owner"]),
    ("Risks", ["Check the scope against available time and resources", "Identify statements that need evidence", "Prepare a fallback for key risks"]),
    ("Review", ["Compare the result with the agreed outcome", "Record findings and improvements", "Schedule the next review"]),
    ("Action checklist", ["Document decisions and next steps", "Assign an owner and due date to each action", "Track progress in a shared record"]),
)


def _meeting_phases(chinese: bool) -> tuple:
    if chinese:
        return (
            ("会前：确定目标与议程", ["为会议写下一个明确的决策或产出", "只邀请提供信息或参与决策的人", "提前发出议程、材料与会前问题"]),
            ("会中：聚焦讨论与决策", ["逐项确认议题的目标和可用时间", "把离题事项放入待处理清单", "结束前复述决定、异议和未决问题"]),
            ("会后：追踪承诺与结果", ["发送简要会议纪要与决定", "为每项行动记录负责人、截止日期和验收标准", "在下次会议前检查未完成事项"]),
        )
    return (
        ("Before: agree scope and agenda", ["Write down the decision the meeting should produce", "Invite participants who contribute evidence or make decisions", "Share an agenda and pre-reading"]),
        ("During: facilitate decisions", ["Time-box each agenda item", "Park off-topic issues", "Repeat decisions and unresolved questions"]),
        ("After: follow up", ["Send a concise decision log", "Assign an owner, deadline, and acceptance condition to each action", "Review outstanding actions before the next meeting"]),
    )


def _local_outline(project: ProjectContent, sources: list[dict]) -> list[OutlinePage]:
    chinese = project.language == "zh-CN"
    topic = (project.topic or project.title)[:140]
    phases = ZH_PHASES if chinese else EN_PHASES
    if re.search(r"会议|\bmeetings?\b", topic, re.I):
        phases = (*_meeting_phases(chinese), *phases[3:])
    segments = []
    for source in sources:
        parts = [p.strip() for p in re.split(r"\n+|(?<=[。！？])|(?<=[.!?])\s+", source["text"]) if p.strip()]
        references = [SourceReference(asset_id=source["asset_id"], locator=source["locator"])] if "asset_id" in source else []
        for part in parts:
            segments.extend((part[i:i + 130].strip(), references) for i in range(0, len(part), 130))
    max_points = {"concise": 2, "standard": 3, "detailed": 4}[project.depth]
    pages = []
    for index in range(project.page_count):
        heading, points = phases[max(0, index - 1) % len(phases)]
        layout = "content"
        if index == 0:
            heading, layout = topic, "cover"
            points = [project.audience] if project.audience else [phases[0][0]]
        elif index == project.page_count - 1:
            heading, points = phases[-1]
            layout = "summary"
        refs = []
        if segments and layout != "summary":
            content_pages = max(1, project.page_count - 2)
            if layout == "content" or project.page_count <= 2:
                block = max(0, index - 1)
                start = block * len(segments) // content_pages
                end = (block + 1) * len(segments) // content_pages
                chosen = segments[start:max(start + 1, end)][:max_points]
                if chosen:
                    points = [part for part, _ in chosen if part]
                    refs = list({(r.asset_id, r.locator): r for _, links in chosen for r in links}.values())
                    if layout == "content":
                        heading = points[0][:50]
        spoken = "。".join(points[:max_points]) if chinese else ". ".join(points[:max_points])
        notes = f"{heading}。{spoken}。" if chinese else f"{heading}. {spoken}."
        if index == 0 and project.requirements:
            notes += ("\n创作要求：" if chinese else "\nBrief: ") + project.requirements
        pages.append(OutlinePage(title=heading, layout=layout, bullets=points[:max_points], notes=notes, references=refs))
    return pages


def create_outline(project: ProjectContent, sources: list[dict], on_text=None) -> tuple[list[OutlinePage], str]:
    """Generate an outline with a configurable model or deterministic local rules."""
    if not any(model_settings()):
        return _local_outline(project, sources), "local_rules"
    return model_outline(project, sources, on_text), "configured_model"


def slide_from_outline(page: OutlinePage, previous: Slide | None = None) -> Slide:
    """Turn confirmed structure into an editable slide and preserve its media selection."""
    previous_values = previous.model_dump(exclude=set(OutlinePage.model_fields)) if previous else {}
    return Slide.model_validate(page.model_dump() | previous_values)
