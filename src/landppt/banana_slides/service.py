"""Image generation and original artwork for a courseware project."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageOps
from sqlalchemy import delete, inspect, or_, select, update
from sqlalchemy.orm import selectinload

from ..ai.base import AIMessage, MessageRole
from ..database.database import AsyncSessionLocal
from ..services.db_config_service import get_db_config_service, get_user_ai_provider
from ..services.runtime.ai_execution import ai_conversation_context, new_ai_conversation_id
from .exporter import ASPECT_RATIO_INCHES, build_pdf_bytes, build_pptx_bytes
from .gpt_image_client import (
    GPTImageClient,
    GPTImageClientError,
    build_alpha_mask_from_normalized_bboxes,
    resolve_gpt_image_config,
)
from .models import BananaMaterial, BananaPage, BananaPageVersion, BananaProject
from .presets import BUILTIN_STYLE_PRESETS, resolve_effective_style_prompt
from .prompts import (
    DETAIL_LEVEL_SPECS,
    build_descriptions_generation_prompt,
    build_descriptions_refine_prompt,
    build_outline_generation_prompt,
    build_outline_refine_prompt,
    build_slide_edit_prompt,
    build_slide_image_prompt,
)

logger = logging.getLogger(__name__)

# Register the portrait poster in the exporter's shared format table. The wizard,
# saved projects and exported slide dimensions must use the same set of ratios.
ASPECT_RATIO_INCHES.setdefault("3:4", (7.5, 10.0))


def _storage_root() -> Path:
    custom = os.getenv("LANDPPT_BANANA_SLIDES_DIR", "").strip()
    root = Path(custom) if custom else Path("temp/banana_slides")
    return root.resolve()


def _project_dir(user_id: int, project_id: str) -> Path:
    base = _storage_root()
    target = (base / str(user_id) / project_id).resolve()
    if not target.is_relative_to(base):
        raise ValueError("Invalid project storage path")
    target.mkdir(parents=True, exist_ok=True)
    return target


def resolve_project_file(user_id: int, project_id: str, rel_path: str) -> Path:
    """Safely resolve a file path inside a user's project directory."""
    proj_dir = _project_dir(user_id, project_id)
    cleaned = (rel_path or "").replace("\\", "/").lstrip("/")
    if not cleaned or ".." in Path(cleaned).parts:
        raise ValueError("Invalid file path")
    candidate = (proj_dir / cleaned).resolve()
    if not candidate.is_relative_to(proj_dir):
        raise ValueError("Path escapes project directory")
    return candidate


def _strip_think_tags(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<think[\s\S]*?</think>", "", text, flags=re.IGNORECASE)
    return cleaned.strip()


def extract_json_payload(raw_text: str) -> Any:
    """Robustly parse JSON object or array from LLM output."""
    text = _strip_think_tags(raw_text)
    if not text:
        raise ValueError("AI 未返回有效内容")

    # 1. Direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 2. Fenced code blocks
    fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE)
    for block in fenced:
        try:
            return json.loads(block.strip())
        except json.JSONDecodeError:
            continue

    # 3. Outermost JSON object or array
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = text.find(open_ch)
        end = text.rfind(close_ch)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue

    raise ValueError(f"无法从 AI 输出中解析 JSON：{text[:240]}")


def normalize_outline_pages(parsed: Any) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """Normalize LLM outline payload into `(optional_title, flat_pages)`."""
    deck_title: Optional[str] = None
    raw_items: Any = parsed

    if isinstance(parsed, dict):
        if isinstance(parsed.get("title"), str) and parsed["title"].strip():
            deck_title = parsed["title"].strip()
        raw_items = parsed.get("pages") or parsed.get("outline") or parsed.get("slides") or []

    if not isinstance(raw_items, list):
        raise ValueError("大纲 JSON 缺少页面数组")

    pages: List[Dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        # Support grouped part format: {"part": "...", "pages": [...]}
        if "part" in item and isinstance(item.get("pages"), list):
            part_name = str(item.get("part") or "").strip()
            for sub in item["pages"]:
                if isinstance(sub, dict):
                    pages.append(_normalize_single_outline_entry(sub, default_part=part_name))
        else:
            pages.append(_normalize_single_outline_entry(item))

    if not pages:
        raise ValueError("解析后的大纲为空，请重试或补充需求描述")
    return deck_title, pages


def _normalize_single_outline_entry(entry: Dict[str, Any], default_part: str = "") -> Dict[str, Any]:
    title = str(entry.get("title") or "未命名页面").strip()
    part = str(entry.get("part") if entry.get("part") is not None else default_part).strip()
    raw_points = entry.get("points") or entry.get("outline_points") or []
    if isinstance(raw_points, str):
        points = [line.lstrip("-•* ").strip() for line in raw_points.splitlines() if line.strip()]
    elif isinstance(raw_points, list):
        points = [str(x).strip() for x in raw_points if str(x).strip()]
    else:
        points = []
    return {
        "part": part,
        "title": title,
        "points": points,
        "description_text": str(entry.get("description_text") or "").strip(),
        "visual_notes": str(entry.get("visual_notes") or "").strip(),
        "layout_notes": str(entry.get("layout_notes") or "").strip(),
    }


@dataclass
class BananaTaskState:
    task_id: str
    project_id: str
    user_id: int
    task_type: str  # generate_images | generate_descriptions
    status: str = "running"  # running | completed | failed | cancelled
    total: int = 0
    completed: int = 0
    failed: int = 0
    current_message: str = ""
    error: Optional[str] = None
    started_at: float = field(default_factory=time.time)
    finished_at: Optional[float] = None
    cancel_requested: bool = False
    async_task: Optional[asyncio.Task] = field(default=None, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "project_id": self.project_id,
            "task_type": self.task_type,
            "status": self.status,
            "total": self.total,
            "completed": self.completed,
            "failed": self.failed,
            "current_message": self.current_message,
            "error": self.error,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class BananaSlidesService:
    """Manage visual source material while keeping the courseware identity stable."""

    def __init__(self) -> None:
        self._tasks: Dict[str, BananaTaskState] = {}  # project_id -> latest task

    # ------------------------------------------------------------------
    # Status & config
    # ------------------------------------------------------------------

    async def get_module_status(self, user_id: int) -> Dict[str, Any]:
        img_cfg = await resolve_gpt_image_config(user_id)
        cfg_svc = get_db_config_service()
        all_cfg = await cfg_svc.get_all_config(user_id=user_id)
        default_llm = str(all_cfg.get("default_ai_provider") or "openai").strip()
        llm_model = str(all_cfg.get(f"{default_llm}_model") or all_cfg.get("openai_model") or "").strip()
        llm_key_present = bool(
            all_cfg.get(f"{default_llm}_api_key")
            or all_cfg.get("openai_api_key")
            or default_llm in {"ollama", "landppt"}
            or default_llm.startswith("custom:")
        )
        return {
            "image": img_cfg.safe_summary(),
            "llm": {
                "configured": llm_key_present,
                "provider": default_llm,
                "model": llm_model,
            },
            "presets": BUILTIN_STYLE_PRESETS,
            "supported_aspect_ratios": list(ASPECT_RATIO_INCHES),
            "supported_resolutions": ["1K", "2K", "4K"],
        }

    # ------------------------------------------------------------------
    # Project CRUD
    # ------------------------------------------------------------------

    async def list_projects(self, user_id: int) -> List[Dict[str, Any]]:
        async with AsyncSessionLocal() as session:
            stmt = (
                select(BananaProject)
                .options(selectinload(BananaProject.pages))
                .where(BananaProject.user_id == user_id)
                .order_by(BananaProject.updated_at.desc())
            )
            result = await session.execute(stmt)
            projects = result.scalars().all()
            return [p.to_dict(include_pages=False) for p in projects]

    async def create_project(self, user_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        creation_type = str(payload.get("creation_type") or "idea").strip().lower()
        if creation_type not in {"idea", "outline", "descriptions"}:
            creation_type = "idea"

        idea_prompt = str(payload.get("idea_prompt") or "").strip()
        outline_text = str(payload.get("outline_text") or "").strip()
        description_text = str(payload.get("description_text") or "").strip()
        title = str(payload.get("title") or "").strip()
        if not title:
            seed = idea_prompt or outline_text or description_text or "未命名图像 PPT"
            first_line = next((ln.strip() for ln in seed.splitlines() if ln.strip()), "未命名图像 PPT")
            title = first_line[:40]

        aspect_ratio = str(payload.get("aspect_ratio") or "16:9").strip()
        if aspect_ratio not in ASPECT_RATIO_INCHES:
            aspect_ratio = "16:9"
        resolution = str(payload.get("resolution") or "2K").strip().upper()
        if resolution not in {"1K", "2K", "4K"}:
            resolution = "2K"
        language = str(payload.get("language") or "zh").strip().lower()
        if language not in {"zh", "en", "ja", "auto"}:
            language = "zh"
        detail_level = str(payload.get("detail_level") or "default").strip().lower()
        if detail_level not in {"concise", "default", "detailed"}:
            detail_level = "default"
        try:
            target_page_count = max(3, min(30, int(payload.get("target_page_count") or 8)))
        except (TypeError, ValueError):
            target_page_count = 8

        project = BananaProject(
            user_id=user_id,
            title=title,
            creation_type=creation_type,
            idea_prompt=idea_prompt,
            outline_text=outline_text,
            description_text=description_text,
            target_page_count=target_page_count,
            style_preset_id=payload.get("style_preset_id") or "business-simple",
            style_prompt=str(payload.get("style_prompt") or "").strip(),
            aspect_ratio=aspect_ratio,
            resolution=resolution,
            language=language,
            detail_level=detail_level,
            extra_requirements=str(payload.get("extra_requirements") or "").strip(),
            status="DRAFT",
        )

        async with AsyncSessionLocal() as session:
            session.add(project)
            await session.commit()
            return await self.get_project(user_id, project.id)

    async def get_project(self, user_id: int, project_id: str) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            data = project.to_dict(include_pages=True, include_materials=True)
            task = self._tasks.get(project_id)
            data["active_task"] = task.to_dict() if task and task.user_id == user_id else None
            return data

    async def update_project(self, user_id: int, project_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            editable_fields = {
                "title",
                "idea_prompt",
                "outline_text",
                "description_text",
                "style_preset_id",
                "style_prompt",
                "aspect_ratio",
                "resolution",
                "language",
                "detail_level",
                "extra_requirements",
                "target_page_count",
            }
            for key in editable_fields:
                if key in payload and payload[key] is not None:
                    val = payload[key]
                    if key == "target_page_count":
                        val = max(3, min(30, int(val)))
                    elif key == "resolution":
                        val = str(val).upper()
                        if val not in {"1K", "2K", "4K"}:
                            continue
                    elif key == "aspect_ratio":
                        val = str(val).strip()
                        if val not in ASPECT_RATIO_INCHES:
                            continue
                    setattr(project, key, val)
            project.updated_at = time.time()
            await session.commit()
        return await self.get_project(user_id, project_id)

    async def delete_project(self, user_id: int, project_id: str) -> None:
        from ..courseware.service import project_key
        from ..database.models import Project, SlideData
        from ..digital_human.models import DigitalHumanJob
        from ..distribution.models import CoursewareSharePolicy, PublishedEdition, PublishedMedia
        from ..workspace_hub.assets import WorkspacePlacement

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            task = self.get_latest_task(user_id, project_id)
            if task and task["status"] == "running":
                raise ValueError("请先停止绘图任务，再删除原稿")
            connection = await session.connection()
            tables = await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))
            if DigitalHumanJob.__tablename__ in tables and await session.scalar(select(DigitalHumanJob.id).filter_by(
                user_id=user_id, source_type="banana", source_project_id=project_id
            ).where(DigitalHumanJob.status.in_(("queued", "running", "processing"))).limit(1)):
                raise ValueError("原稿正在用于视频制作，请等待任务完成")
            pid = project_key(user_id, "banana", project_id)
            linked = await session.scalar(select(Project.id).filter_by(user_id=user_id, project_id=pid))
            referenced = await session.scalar(
                select(SlideData.id).join(Project, Project.project_id == SlideData.project_id).where(
                    Project.user_id == user_id, SlideData.slide_metadata["source_kind"].as_string() == "banana",
                    SlideData.slide_metadata["source_id"].as_string() == project_id,
                ).limit(1)
            )
            if linked or referenced:
                raise ValueError("原稿仍有关联课件。为保留原图版本，请先解除课件中的引用。")
            policies = select(CoursewareSharePolicy.id).filter_by(
                user_id=user_id, target_kind="banana", target_id=project_id)
            if CoursewareSharePolicy.__tablename__ in tables:
                for model in (PublishedMedia, PublishedEdition):
                    if model.__tablename__ in tables:
                        await session.execute(delete(model).where(model.policy_id.in_(policies)))
                await session.execute(delete(CoursewareSharePolicy).filter_by(
                    user_id=user_id, target_kind="banana", target_id=project_id))
            if WorkspacePlacement.__tablename__ in tables:
                await session.execute(delete(WorkspacePlacement).filter_by(
                    user_id=user_id, kind="banana", asset_id=project_id))
            await session.delete(project)
            await session.commit()

        proj_dir = _storage_root() / str(user_id) / project_id
        if proj_dir.exists():
            await asyncio.to_thread(shutil.rmtree, proj_dir, True)
        self._tasks.pop(project_id, None)

    # ------------------------------------------------------------------
    # Style ref image & Materials
    # ------------------------------------------------------------------

    async def save_style_ref_image(self, user_id: int, project_id: str, filename: str, raw_bytes: bytes) -> Dict[str, Any]:
        png_bytes = await asyncio.to_thread(self._validate_and_encode_image, raw_bytes)
        rel_path = f"style_ref_{int(time.time())}.png"
        full_path = resolve_project_file(user_id, project_id, rel_path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(full_path.write_bytes, png_bytes)

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            project.style_ref_image_path = rel_path
            project.updated_at = time.time()
            await session.commit()
        return await self.get_project(user_id, project_id)

    async def delete_style_ref_image(self, user_id: int, project_id: str) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            old_path = project.style_ref_image_path
            project.style_ref_image_path = None
            project.updated_at = time.time()
            await session.commit()
        if old_path:
            try:
                p = resolve_project_file(user_id, project_id, old_path)
                if p.exists():
                    p.unlink()
            except Exception:
                pass
        return await self.get_project(user_id, project_id)

    async def add_material(
        self, user_id: int, project_id: str, filename: str, raw_bytes: bytes, note: str = ""
    ) -> Dict[str, Any]:
        png_bytes = await asyncio.to_thread(self._validate_and_encode_image, raw_bytes)
        async with AsyncSessionLocal() as session:
            await self._load_project(session, user_id, project_id)
        mat_id = str(uuid.uuid4())
        rel_path = f"materials/{mat_id}.png"
        full_path = resolve_project_file(user_id, project_id, rel_path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(full_path.write_bytes, png_bytes)

        async with AsyncSessionLocal() as session:
            await self._load_project(session, user_id, project_id)
            mat = BananaMaterial(
                id=mat_id,
                project_id=project_id,
                user_id=user_id,
                filename=(filename or "material.png")[:255],
                file_path=rel_path,
                note=(note or "").strip()[:500],
            )
            session.add(mat)
            await session.commit()
            return mat.to_dict(project_id)

    async def delete_material(self, user_id: int, project_id: str, material_id: str) -> None:
        async with AsyncSessionLocal() as session:
            await self._load_project(session, user_id, project_id)
            stmt = select(BananaMaterial).where(
                BananaMaterial.id == material_id,
                BananaMaterial.project_id == project_id,
                BananaMaterial.user_id == user_id,
            )
            mat = (await session.execute(stmt)).scalar_one_or_none()
            if not mat:
                raise KeyError("素材不存在")
            rel_path = mat.file_path
            await session.delete(mat)
            await session.commit()
        try:
            p = resolve_project_file(user_id, project_id, rel_path)
            if p.exists():
                p.unlink()
        except Exception:
            pass

    @staticmethod
    def _validate_and_encode_image(raw_bytes: bytes) -> bytes:
        with Image.open(BytesIO(raw_bytes)) as img:
            rgb = img.convert("RGB")
            # Cap oversized uploads to keep multipart requests fast
            if max(rgb.size) > 2560:
                rgb.thumbnail((2560, 2560), Image.Resampling.LANCZOS)
            out = BytesIO()
            rgb.save(out, format="PNG", optimize=True)
            return out.getvalue()

    # ------------------------------------------------------------------
    # LLM Outline & Visual Descriptions
    # ------------------------------------------------------------------

    async def _call_user_llm(self, user_id: int, prompt: str, *, temperature: float = 0.6) -> str:
        provider = await get_user_ai_provider(user_id)
        messages = [AIMessage(role=MessageRole.USER, content=prompt)]
        with ai_conversation_context(new_ai_conversation_id()):
            response = await provider.chat_completion(messages, temperature=temperature)
        return response.content or ""

    async def generate_outline(self, user_id: int, project_id: str) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            prompt = build_outline_generation_prompt(
                creation_type=project.creation_type,
                idea_prompt=project.idea_prompt or "",
                outline_text=project.outline_text or "",
                description_text=project.description_text or "",
                target_page_count=project.target_page_count,
                language=project.language,
                extra_requirements=project.extra_requirements or "",
            )

        raw = await self._call_user_llm(user_id, prompt, temperature=0.6)
        parsed = extract_json_payload(raw)
        deck_title, entries = normalize_outline_pages(parsed)

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            # Clear previous pages cleanly
            for existing in list(project.pages):
                await session.delete(existing)
            await session.flush()

            if deck_title and (project.title == "未命名图像 PPT" or project.creation_type == "idea"):
                project.title = deck_title[:255]

            for idx, entry in enumerate(entries):
                has_desc = bool(entry.get("description_text"))
                page = BananaPage(
                    project_id=project.id,
                    order_index=idx,
                    part=entry.get("part") or "",
                    title=entry.get("title") or f"第 {idx + 1} 页",
                    description_text=entry.get("description_text") or "",
                    visual_notes=entry.get("visual_notes") or "",
                    layout_notes=entry.get("layout_notes") or "",
                    status="DESCRIPTION_GENERATED" if has_desc else "DRAFT",
                )
                page.set_outline_points(entry.get("points") or [])
                session.add(page)

            project.status = "DESCRIPTIONS_READY" if all(e.get("description_text") for e in entries) else "OUTLINE_READY"
            project.updated_at = time.time()
            await session.commit()

        return await self.get_project(user_id, project_id)

    async def refine_outline(self, user_id: int, project_id: str, instruction: str) -> Dict[str, Any]:
        if not (instruction or "").strip():
            raise ValueError("请输入大纲调整指令")

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            current_pages = [
                {"part": p.part or "", "title": p.title, "points": p.get_outline_points()}
                for p in project.pages
            ]
            prompt = build_outline_refine_prompt(
                current_title=project.title,
                current_pages=current_pages,
                user_instruction=instruction,
                original_idea=project.idea_prompt or "",
                language=project.language,
            )

        raw = await self._call_user_llm(user_id, prompt, temperature=0.5)
        parsed = extract_json_payload(raw)
        deck_title, entries = normalize_outline_pages(parsed)

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            for existing in list(project.pages):
                await session.delete(existing)
            await session.flush()

            if deck_title:
                project.title = deck_title[:255]
            for idx, entry in enumerate(entries):
                page = BananaPage(
                    project_id=project.id,
                    order_index=idx,
                    part=entry.get("part") or "",
                    title=entry.get("title") or f"第 {idx + 1} 页",
                    status="DRAFT",
                )
                page.set_outline_points(entry.get("points") or [])
                session.add(page)
            project.status = "OUTLINE_READY"
            project.updated_at = time.time()
            await session.commit()

        return await self.get_project(user_id, project_id)

    async def generate_descriptions(self, user_id: int, project_id: str) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            if not project.pages:
                raise ValueError("请先生成或添加大纲页面")
            pages_snapshot = [p.to_dict(project.id) for p in project.pages]
            style_prompt = resolve_effective_style_prompt(project.style_preset_id, project.style_prompt)
            prompt = build_descriptions_generation_prompt(
                project_title=project.title,
                idea_prompt=project.idea_prompt or "",
                pages=pages_snapshot,
                style_summary=style_prompt,
                detail_level=project.detail_level,
                language=project.language,
                extra_requirements=project.extra_requirements or "",
            )

        raw = await self._call_user_llm(user_id, prompt, temperature=0.6)
        parsed = extract_json_payload(raw)
        items = parsed.get("pages") if isinstance(parsed, dict) else parsed
        if not isinstance(items, list) or not items:
            raise ValueError("AI 未返回有效的页面视觉描述数组")

        by_id = {str(item.get("id")): item for item in items if isinstance(item, dict) and item.get("id")}
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            for idx, page in enumerate(project.pages):
                matched = by_id.get(page.id) or (items[idx] if idx < len(items) and isinstance(items[idx], dict) else None)
                if not matched:
                    continue
                if matched.get("title"):
                    page.title = str(matched["title"]).strip()[:500]
                page.description_text = str(matched.get("description_text") or "").strip()
                page.visual_notes = str(matched.get("visual_notes") or "").strip()
                page.layout_notes = str(matched.get("layout_notes") or "").strip()
                if page.status == "DRAFT":
                    page.status = "DESCRIPTION_GENERATED"
                page.updated_at = time.time()
            project.status = "DESCRIPTIONS_READY"
            project.updated_at = time.time()
            await session.commit()

        return await self.get_project(user_id, project_id)

    async def refine_descriptions(self, user_id: int, project_id: str, instruction: str) -> Dict[str, Any]:
        if not (instruction or "").strip():
            raise ValueError("请输入视觉描述修订要求")

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            if not project.pages:
                raise ValueError("当前项目尚无页面")
            pages_snapshot = [p.to_dict(project.id) for p in project.pages]
            prompt = build_descriptions_refine_prompt(
                project_title=project.title,
                pages=pages_snapshot,
                user_instruction=instruction,
                language=project.language,
            )

        raw = await self._call_user_llm(user_id, prompt, temperature=0.5)
        parsed = extract_json_payload(raw)
        items = parsed.get("pages") if isinstance(parsed, dict) else parsed
        if not isinstance(items, list) or not items:
            raise ValueError("AI 未返回有效的修订结果")

        by_id = {str(item.get("id")): item for item in items if isinstance(item, dict) and item.get("id")}
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            for idx, page in enumerate(project.pages):
                matched = by_id.get(page.id) or (items[idx] if idx < len(items) and isinstance(items[idx], dict) else None)
                if not matched:
                    continue
                if matched.get("title"):
                    page.title = str(matched["title"]).strip()[:500]
                page.description_text = str(matched.get("description_text") or "").strip()
                page.visual_notes = str(matched.get("visual_notes") or "").strip()
                page.layout_notes = str(matched.get("layout_notes") or "").strip()
                if page.status == "DRAFT":
                    page.status = "DESCRIPTION_GENERATED"
                page.updated_at = time.time()
            project.updated_at = time.time()
            await session.commit()

        return await self.get_project(user_id, project_id)

    # ------------------------------------------------------------------
    # Page CRUD & Reordering
    # ------------------------------------------------------------------

    async def add_page(self, user_id: int, project_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            next_idx = len(project.pages)
            order_index = payload.get("order_index")
            if isinstance(order_index, int) and 0 <= order_index <= next_idx:
                for p in project.pages:
                    if p.order_index >= order_index:
                        p.order_index += 1
                insert_idx = order_index
            else:
                insert_idx = next_idx

            page = BananaPage(
                project_id=project.id,
                order_index=insert_idx,
                part=str(payload.get("part") or "").strip(),
                title=str(payload.get("title") or f"第 {insert_idx + 1} 页").strip(),
                description_text=str(payload.get("description_text") or "").strip(),
                visual_notes=str(payload.get("visual_notes") or "").strip(),
                layout_notes=str(payload.get("layout_notes") or "").strip(),
                status="DESCRIPTION_GENERATED" if payload.get("description_text") else "DRAFT",
            )
            page.set_outline_points(payload.get("outline_points") or payload.get("points") or [])
            session.add(page)
            project.updated_at = time.time()
            await session.commit()
            return page.to_dict(project.id)

    async def update_page(
        self, user_id: int, project_id: str, page_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            page = next((p for p in project.pages if p.id == page_id), None)
            if not page:
                raise KeyError("页面不存在")
            if "title" in payload and payload["title"] is not None:
                page.title = str(payload["title"]).strip()[:500]
            if "part" in payload and payload["part"] is not None:
                page.part = str(payload["part"]).strip()[:255]
            if "outline_points" in payload and isinstance(payload["outline_points"], list):
                page.set_outline_points(payload["outline_points"])
            if "description_text" in payload and payload["description_text"] is not None:
                page.description_text = str(payload["description_text"]).strip()
            if "visual_notes" in payload and payload["visual_notes"] is not None:
                page.visual_notes = str(payload["visual_notes"]).strip()
            if "layout_notes" in payload and payload["layout_notes"] is not None:
                page.layout_notes = str(payload["layout_notes"]).strip()
            if page.description_text and page.status == "DRAFT":
                page.status = "DESCRIPTION_GENERATED"
            page.updated_at = time.time()
            project.updated_at = time.time()
            await session.commit()
            return page.to_dict(project.id)

    async def delete_page(self, user_id: int, project_id: str, page_id: str) -> None:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            page = next((p for p in project.pages if p.id == page_id), None)
            if not page:
                raise KeyError("页面不存在")
            await session.delete(page)
            remaining = [p for p in project.pages if p.id != page_id]
            for idx, p in enumerate(remaining):
                p.order_index = idx
            project.updated_at = time.time()
            await session.commit()

    async def reorder_pages(self, user_id: int, project_id: str, page_ids: List[str]) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            by_id = {p.id: p for p in project.pages}
            seen = set()
            idx = 0
            for pid in page_ids:
                if pid in by_id and pid not in seen:
                    by_id[pid].order_index = idx
                    seen.add(pid)
                    idx += 1
            for p in project.pages:
                if p.id not in seen:
                    p.order_index = idx
                    idx += 1
            project.updated_at = time.time()
            await session.commit()
        return await self.get_project(user_id, project_id)

    # ------------------------------------------------------------------
    # GPT-Image Generation (Deck & Single Page) + Vibe / Mask Editing
    # ------------------------------------------------------------------

    def get_latest_task(self, user_id: int, project_id: str) -> Optional[Dict[str, Any]]:
        task = self._tasks.get(project_id)
        if task and task.user_id == user_id:
            return task.to_dict()
        return None

    def cancel_project_task(self, user_id: int, project_id: str) -> bool:
        task = self._tasks.get(project_id)
        if task and task.user_id == user_id and task.status == "running":
            task.cancel_requested = True
            task.status = "cancelled"
            task.current_message = "绘制已取消，可继续制作。"
            task.finished_at = time.time()
            if task.async_task and not task.async_task.done():
                task.async_task.cancel()
            return True
        return False

    async def stop_drawing(self, user_id: int, project_id: str) -> bool:
        task = self._tasks.get(project_id)
        if not task or not self.cancel_project_task(user_id, project_id):
            return False
        if task.async_task:
            # Let cancelled page workers persist their final state before the UI refreshes.
            await asyncio.gather(task.async_task, return_exceptions=True)
        return True

    async def start_deck_image_generation(
        self,
        user_id: int,
        project_id: str,
        *,
        only_missing: bool = False,
        use_cover_as_ref: bool = True,
        concurrency: Optional[int] = None,
    ) -> Dict[str, Any]:
        img_cfg = await resolve_gpt_image_config(user_id)
        if not img_cfg.is_configured:
            raise GPTImageClientError(
                "尚未配置 OpenAI 图像生成（GPT-Image）API Key，请前往「系统配置 → 图片服务」完成配置。"
            )

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            existing = self.get_latest_task(user_id, project_id)
            if existing and existing["status"] == "running":
                return existing
            if not project.pages:
                raise ValueError("当前项目尚无页面，请先生成大纲")
            target_pages = [
                p.id
                for p in project.pages
                if not (only_missing and p.current_image_path)
            ]
            if not target_pages:
                raise ValueError("所有页面均已生成图片；如需重绘请关闭「仅生成未完成页」或单页重新生成。")

        if concurrency is None:
            cfg_svc = get_db_config_service()
            all_cfg = await cfg_svc.get_all_config(user_id=user_id)
            try:
                user_parallel = int(all_cfg.get("parallel_slides_count") or 3)
            except (TypeError, ValueError):
                user_parallel = 3
            concurrency = max(1, min(5, user_parallel))
        else:
            concurrency = max(1, min(6, int(concurrency)))

        # A concurrent submission can arrive while configuration is being read.
        existing = self.get_latest_task(user_id, project_id)
        if existing and existing["status"] == "running":
            return existing
        state = BananaTaskState(
            task_id=str(uuid.uuid4()),
            project_id=project_id,
            user_id=user_id,
            task_type="generate_images",
            status="running",
            total=len(target_pages),
            current_message=f"正在准备绘制 {len(target_pages)} 页…",
        )
        self._tasks[project_id] = state
        state.async_task = asyncio.create_task(
            self._run_deck_generation(
                state=state,
                target_page_ids=target_pages,
                use_cover_as_ref=use_cover_as_ref,
                concurrency=concurrency,
            )
        )
        return state.to_dict()

    async def _run_deck_generation(
        self,
        *,
        state: BananaTaskState,
        target_page_ids: List[str],
        use_cover_as_ref: bool,
        concurrency: int,
    ) -> None:
        try:
            async with AsyncSessionLocal() as session:
                project = await self._load_project(session, state.user_id, state.project_id)
                first_page_id = project.pages[0].id if project.pages else None
                has_custom_style_ref = bool(project.style_ref_image_path)

            # Generate cover page first when anchoring full-deck style to cover
            remaining = list(target_page_ids)
            if (
                use_cover_as_ref
                and not has_custom_style_ref
                and first_page_id
                and first_page_id in remaining
                and len(remaining) > 1
            ):
                remaining.remove(first_page_id)
                state.current_message = "正在优先生成第 1 页（封面页）作为全套视觉锚点…"
                try:
                    await self.generate_single_page_image(
                        state.user_id,
                        state.project_id,
                        first_page_id,
                        use_cover_as_ref=False,
                    )
                    state.completed += 1
                except Exception as exc:
                    logger.error("Cover page generation failed: %s", exc)
                    state.failed += 1
                    state.error = str(exc)

            sem = asyncio.Semaphore(concurrency)

            async def _worker(pid: str) -> None:
                if state.cancel_requested:
                    return
                async with sem:
                    if state.cancel_requested:
                        return
                    try:
                        await self.generate_single_page_image(
                            state.user_id,
                            state.project_id,
                            pid,
                            use_cover_as_ref=use_cover_as_ref,
                        )
                        state.completed += 1
                        state.current_message = (
                            f"已完成 {state.completed}/{state.total} 页"
                            + (f"（失败 {state.failed} 页）" if state.failed else "")
                        )
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.error("Banana slide generation failed for page %s: %s", pid, exc)
                        state.failed += 1
                        state.error = str(exc)
                        state.current_message = f"已完成 {state.completed}/{state.total} 页（失败 {state.failed} 页）"

            await asyncio.gather(*[_worker(pid) for pid in remaining])

            if state.cancel_requested:
                state.status = "cancelled"
                state.current_message = "任务已取消"
            elif state.failed:
                state.status = "failed"
                state.current_message = f"已绘制 {state.completed} 页，失败 {state.failed} 页。可保留已完成页面，单独重试失败页。"
            else:
                state.status = "completed"
                state.current_message = f"已绘制 {state.completed} 页"

            async with AsyncSessionLocal() as session:
                project = await self._load_project(session, state.user_id, state.project_id)
                if project.pages and all(page.current_image_path for page in project.pages):
                    project.status = "COMPLETED"
                elif state.failed:
                    project.status = "FAILED"
                project.updated_at = time.time()
                await session.commit()

        except asyncio.CancelledError:
            state.status = "cancelled"
            state.current_message = "任务已取消"
        except Exception as exc:
            logger.exception("Unexpected error during Banana deck generation")
            state.status = "failed"
            state.error = str(exc)
            state.current_message = f"任务异常终止：{exc}"
        finally:
            state.finished_at = time.time()

    @staticmethod
    async def _claim_page(session, page: BananaPage) -> None:
        """Serialize generation, local replacements and AI edits for one image version."""
        claimed = await session.execute(update(BananaPage).where(
            BananaPage.id == page.id, BananaPage.project_id == page.project_id,
            BananaPage.current_version_number == page.current_version_number,
            # A process interruption must not leave this page locked permanently.
            or_(BananaPage.status != "GENERATING", BananaPage.updated_at < time.time() - 3600),
        ).values(status="GENERATING", error_message=None, updated_at=time.time()))
        if claimed.rowcount != 1:
            raise ValueError("本页正在绘制或原图已更新，请稍后刷新再试")
        await session.commit()

    async def _finish_interrupted_page(
        self, user_id: int, project_id: str, page_id: str, reason: BaseException,
    ) -> None:
        """Restore a usable page even after cancellation or a failed version write."""
        async with AsyncSessionLocal() as session:
            page = await session.scalar(select(BananaPage).join(BananaProject).where(
                BananaProject.user_id == user_id, BananaPage.project_id == project_id,
                BananaPage.id == page_id, BananaPage.status == "GENERATING",
            ))
            if page is None:
                return
            cancelled = isinstance(reason, asyncio.CancelledError)
            if page.current_image_path:
                page.status = "COMPLETED"
            elif cancelled:
                page.status = "DESCRIPTION_GENERATED" if page.description_text else "DRAFT"
            else:
                page.status = "FAILED"
            page.error_message = "绘制已取消，可继续制作。" if cancelled else str(reason)
            page.updated_at = time.time()
            await session.commit()

    async def generate_single_page_image(
        self,
        user_id: int,
        project_id: str,
        page_id: str,
        *,
        use_cover_as_ref: bool = True,
        material_ids: Optional[List[str]] = None,
        extra_instruction: str = "",
        detail_level: Optional[str] = None,
    ) -> Dict[str, Any]:
        img_cfg = await resolve_gpt_image_config(user_id)
        client = GPTImageClient(img_cfg)

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            page = next((p for p in project.pages if p.id == page_id), None)
            if not page:
                raise KeyError("页面不存在")

            page_index = page.order_index + 1
            total_pages = max(1, len(project.pages))
            page_desc = page.compose_full_description()
            style_prompt = resolve_effective_style_prompt(project.style_preset_id, project.style_prompt)
            aspect_ratio = project.aspect_ratio
            resolution = project.resolution
            language = project.language
            extra_req = "\n".join(
                part for part in (project.extra_requirements or "", DETAIL_LEVEL_SPECS.get(detail_level, ""),
                                  extra_instruction or "") if part.strip()
            )

            # Collect reference images (style ref or cover anchor + optional materials)
            ref_paths: List[Path] = []
            has_style_ref = False
            if project.style_ref_image_path:
                try:
                    p = resolve_project_file(user_id, project_id, project.style_ref_image_path)
                    if p.is_file():
                        ref_paths.append(p)
                        has_style_ref = True
                except Exception:
                    pass
            elif use_cover_as_ref and page_index > 1 and project.pages and project.pages[0].current_image_path:
                try:
                    cover_p = resolve_project_file(user_id, project_id, project.pages[0].current_image_path)
                    if cover_p.is_file():
                        ref_paths.append(cover_p)
                        has_style_ref = True
                except Exception:
                    pass

            has_materials = False
            if material_ids:
                mat_map = {m.id: m for m in project.materials if m.user_id == user_id}
                for mid in material_ids:
                    mat = mat_map.get(mid)
                    if not mat:
                        raise ValueError("参考素材不可用，请重新选择")
                    mp = resolve_project_file(user_id, project_id, mat.file_path)
                    if not mp.is_file():
                        raise FileNotFoundError("参考素材文件不存在，请重新选择")
                    ref_paths.append(mp)
                    has_materials = True
                if len(ref_paths) > (6 if img_cfg.is_chat_completions else 8):
                    raise ValueError("当前绘图服务无法处理这么多参考素材，请减少选图数量")
            prompt = build_slide_image_prompt(
                page_description=page_desc,
                style_prompt=style_prompt,
                aspect_ratio=aspect_ratio,
                page_index=page_index,
                total_pages=total_pages,
                has_style_ref_image=has_style_ref,
                has_material_images=has_materials,
                language=language,
                extra_requirements=extra_req,
            )
            version = page.current_version_number
            await self._claim_page(session, page)

        ref_images = []
        try:
            ref_images = await asyncio.to_thread(self._load_pil_images, ref_paths)
            if has_materials and len(ref_images) != len(ref_paths):
                raise ValueError("参考素材无法读取，请重新选择")
            png_bytes, _dims = await client.generate_slide_image(
                prompt=prompt, aspect_ratio=aspect_ratio, resolution=resolution,
                ref_images=ref_images or None, mask=None,
                fallback_to_generation_on_edit_unsupported=not has_materials,
            )
            return await self._persist_new_page_version(
                user_id=user_id, project_id=project_id, page_id=page_id, expected_version=version,
                png_bytes=png_bytes, prompt_used=prompt,
                edit_instruction=extra_instruction.strip() if extra_instruction else "",
                mask_bboxes=None,
            )
        except (Exception, asyncio.CancelledError) as exc:
            await self._finish_interrupted_page(user_id, project_id, page_id, exc)
            raise
        finally:
            for im in ref_images:
                im.close()

    @staticmethod
    def _apply_regions(original: Image.Image, boxes: List[Dict[str, float]], *,
                       replacement: Optional[Image.Image] = None, generated: Optional[bytes] = None) -> bytes:
        """Keep pixels outside the approved rectangles, even if the model changed the entire image."""
        width, height = original.size
        output = original.convert("RGBA")
        edited = None
        try:
            if generated is not None:
                with Image.open(BytesIO(generated)) as source:
                    edited = source.convert("RGBA").resize(original.size, Image.Resampling.LANCZOS)
            for box in boxes:
                left, top, right, bottom = (
                    round(box[key] * scale)
                    for key, scale in (("x1", width), ("y1", height), ("x2", width), ("y2", height))
                )
                if left >= right or top >= bottom:
                    raise ValueError("选区太小，请重新框选")
                if replacement is not None:
                    with ImageOps.fit(replacement, (right - left, bottom - top), Image.Resampling.LANCZOS) as patch:
                        output.alpha_composite(patch, (left, top))
                elif edited is not None:
                    bounds = (left, top, right, bottom)
                    with edited.crop(bounds) as patch:
                        output.paste(patch, bounds)
                else:
                    raise ValueError("未能读取修改结果")
            buffer = BytesIO()
            output.save(buffer, "PNG")
            return buffer.getvalue()
        finally:
            output.close()
            if edited is not None:
                edited.close()

    async def edit_page_image(
        self,
        user_id: int,
        project_id: str,
        page_id: str,
        *,
        edit_instruction: str,
        mask_bboxes: Optional[List[Dict[str, float]]] = None,
        edit_mode: str = "redraw",
        material_ids: Optional[List[str]] = None,
        expected_version: Optional[int] = None,
        detail_level: Optional[str] = None,
    ) -> Dict[str, Any]:
        if edit_mode not in {"redraw", "erase", "replace"}:
            raise ValueError("请选择重绘、擦除或替换配图")
        if edit_mode == "redraw" and not (edit_instruction or "").strip():
            raise ValueError("请输入修改指令")
        boxes = self._normalize_normalized_bboxes(mask_bboxes)
        if len(boxes) != len(mask_bboxes or []) or len(boxes) > 12:
            raise ValueError("选区无效，请在画面内重新框选，最多选择 12 处")
        if edit_mode in {"erase", "replace"} and not boxes:
            raise ValueError("请先在原图上框选要修改的区域")
        if edit_mode == "replace" and len(material_ids or []) != 1:
            raise ValueError("请选择一张素材替换选区")
        if len(material_ids or []) > 7:
            raise ValueError("最多可添加 7 张参考素材")

        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            page = next((p for p in project.pages if p.id == page_id), None)
            if not page:
                raise KeyError("页面不存在")
            if not page.current_image_path:
                raise ValueError("该页尚未生成图片，请先生成后再进行改图")
            version = page.current_version_number
            if expected_version is not None and version != expected_version:
                raise ValueError("原图版本已变化，请刷新后再框选")
            current_path = resolve_project_file(user_id, project_id, page.current_image_path)
            if not current_path.is_file():
                raise FileNotFoundError("原幻灯片图片文件不存在")
            materials = {m.id: m for m in project.materials if m.user_id == user_id}
            paths = [current_path]
            for key in material_ids or []:
                mat = materials.get(key)
                if not mat:
                    raise ValueError("参考素材不可用，请重新选择")
                path = resolve_project_file(user_id, project_id, mat.file_path)
                if not path.is_file():
                    raise FileNotFoundError("参考素材文件不存在，请重新选择")
                paths.append(path)

            prompt = ""
            client = None
            if edit_mode != "replace":
                config = await resolve_gpt_image_config(user_id)
                if not config.is_configured or config.is_dalle3 or (boxes and config.is_chat_completions):
                    raise ValueError("当前绘图服务未配置或不支持选区编辑。可直接替换配图，或请管理员启用图片编辑接口。")
                if config.is_chat_completions and len(paths) > 6:
                    raise ValueError("当前绘图服务最多支持 5 张附加参考图")
                client = GPTImageClient(config)
                instruction = edit_instruction.strip()
                if detail_level and edit_mode == "redraw":
                    instruction += "\n" + DETAIL_LEVEL_SPECS[detail_level]
                prompt = build_slide_edit_prompt(
                    edit_instruction=instruction,
                    original_description=page.compose_full_description(),
                    style_prompt=resolve_effective_style_prompt(project.style_preset_id, project.style_prompt),
                    edit_mode=edit_mode, has_mask=bool(boxes), mask_bboxes=boxes or None,
                    has_materials=len(paths) > 1, language=project.language,
                )
            aspect_ratio, resolution = project.aspect_ratio, project.resolution
            await self._claim_page(session, page)

        refs: List[Image.Image] = []
        mask = None
        try:
            refs = await asyncio.to_thread(self._load_pil_images, paths)
            if len(refs) != len(paths):
                raise ValueError("无法读取原始图片或素材，请重新选择")
            if client is None:
                png = await asyncio.to_thread(self._apply_regions, refs[0], boxes, replacement=refs[1])
                label = "[替换配图] " + materials[material_ids[0]].filename
            else:
                if boxes:
                    mask = await asyncio.to_thread(build_alpha_mask_from_normalized_bboxes, refs[0].size, boxes, expand_px=0)
                png, _ = await client.generate_slide_image(
                    prompt=prompt, aspect_ratio=aspect_ratio, resolution=resolution,
                    ref_images=refs, mask=mask, fallback_to_generation_on_edit_unsupported=False,
                )
                if boxes:
                    png = await asyncio.to_thread(self._apply_regions, refs[0], boxes, generated=png)
                label = ("[智能擦除] " if edit_mode == "erase" else "[框选重绘] " if boxes else "") + edit_instruction.strip()
            return await self._persist_new_page_version(
                user_id=user_id, project_id=project_id, page_id=page_id, expected_version=version,
                png_bytes=png, prompt_used=prompt, edit_instruction=label, mask_bboxes=boxes or None,
            )
        except (Exception, asyncio.CancelledError) as exc:
            await self._finish_interrupted_page(user_id, project_id, page_id, exc)
            raise
        finally:
            for ref in refs:
                ref.close()
            if mask is not None:
                mask.close()

    async def list_page_versions(self, user_id: int, project_id: str, page_id: str) -> List[Dict[str, Any]]:
        async with AsyncSessionLocal() as session:
            await self._load_project(session, user_id, project_id)
            stmt = (
                select(BananaPageVersion)
                .where(BananaPageVersion.project_id == project_id, BananaPageVersion.page_id == page_id)
                .order_by(BananaPageVersion.version_number.desc())
            )
            versions = (await session.execute(stmt)).scalars().all()
            return [v.to_dict() for v in versions]

    async def activate_page_version(
        self, user_id: int, project_id: str, page_id: str, version_id: str
    ) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            page = next((p for p in project.pages if p.id == page_id), None)
            if not page:
                raise KeyError("页面不存在")

            if page.status == "GENERATING":
                raise ValueError("本页正在绘制，请在完成后恢复版本")
            stmt = select(BananaPageVersion).where(
                BananaPageVersion.project_id == project_id,
                BananaPageVersion.page_id == page_id,
            )
            versions = (await session.execute(stmt)).scalars().all()
            target = next((v for v in versions if v.id == version_id), None)
            if not target:
                raise KeyError("版本不存在")

            for v in versions:
                v.is_current = v.id == target.id

            page.current_image_path = target.image_path
            page.current_version_number = target.version_number
            page.status = "COMPLETED"
            page.error_message = None
            page.updated_at = time.time()
            project.updated_at = time.time()
            await session.commit()
            return page.to_dict(project.id)

    # ------------------------------------------------------------------
    # Exporters (PPTX & PDF)
    # ------------------------------------------------------------------

    async def export_project_pptx(self, user_id: int, project_id: str) -> Tuple[str, bytes]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            slides: List[Tuple[Path, str, str]] = []
            for p in project.pages:
                if not p.current_image_path:
                    continue
                img_path = resolve_project_file(user_id, project_id, p.current_image_path)
                slides.append((img_path, p.title, p.description_text or "\n".join(p.get_outline_points())))
            title = project.title
            aspect_ratio = project.aspect_ratio

        pptx_bytes = await asyncio.to_thread(build_pptx_bytes, slides=slides, aspect_ratio=aspect_ratio)
        safe_name = re.sub(r'[\\/:*?"<>|]+', "_", title).strip() or "banana_slides"
        return f"{safe_name}.pptx", pptx_bytes

    async def export_project_pdf(self, user_id: int, project_id: str) -> Tuple[str, bytes]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            paths: List[Path] = []
            for p in project.pages:
                if not p.current_image_path:
                    continue
                paths.append(resolve_project_file(user_id, project_id, p.current_image_path))
            title = project.title

        pdf_bytes = await asyncio.to_thread(build_pdf_bytes, image_paths=paths)
        safe_name = re.sub(r'[\\/:*?"<>|]+', "_", title).strip() or "banana_slides"
        return f"{safe_name}.pdf", pdf_bytes

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _persist_new_page_version(
        self,
        *,
        user_id: int,
        project_id: str,
        page_id: str,
        png_bytes: bytes,
        prompt_used: str,
        edit_instruction: str,
        mask_bboxes: Optional[List[Dict[str, float]]],
        expected_version: Optional[int] = None,
    ) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            project = await self._load_project(session, user_id, project_id)
            page = next((p for p in project.pages if p.id == page_id), None)
            if not page:
                raise KeyError("页面不存在")

            if expected_version is not None and (page.current_version_number != expected_version or page.status != "GENERATING"):
                raise ValueError("原图已变化，未覆盖新版本。请刷新后重新框选")
            stmt = select(BananaPageVersion).where(BananaPageVersion.page_id == page_id)
            existing_versions = (await session.execute(stmt)).scalars().all()
            next_ver = max((v.version_number for v in existing_versions), default=0) + 1

            rel_path = f"pages/{page_id}/v{next_ver}_{int(time.time())}.png"
            full_path = resolve_project_file(user_id, project_id, rel_path)
            full_path.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(full_path.write_bytes, png_bytes)

            for v in existing_versions:
                v.is_current = False

            version = BananaPageVersion(
                page_id=page.id,
                project_id=project.id,
                version_number=next_ver,
                image_path=rel_path,
                prompt_used=prompt_used,
                edit_instruction=edit_instruction,
                mask_bbox_json=json.dumps(mask_bboxes, ensure_ascii=False) if mask_bboxes else None,
                is_current=True,
            )
            session.add(version)
            page.current_image_path = rel_path
            page.current_version_number = next_ver
            page.status = "COMPLETED"
            page.error_message = None
            page.updated_at = time.time()
            project.updated_at = time.time()
            await session.commit()
            return page.to_dict(project.id)

    async def _load_project(self, session, user_id: int, project_id: str) -> BananaProject:
        stmt = (
            select(BananaProject)
            .options(selectinload(BananaProject.pages), selectinload(BananaProject.materials))
            .where(BananaProject.id == project_id, BananaProject.user_id == user_id)
        )
        project = (await session.execute(stmt)).scalar_one_or_none()
        if not project:
            raise KeyError("项目不存在或无权访问")
        return project

    @staticmethod
    def _load_pil_images(paths: List[Path]) -> List[Image.Image]:
        loaded: List[Image.Image] = []
        for path in paths:
            try:
                with Image.open(path) as im:
                    loaded.append(im.convert("RGBA").copy())
            except Exception as exc:
                logger.warning("Failed to load reference image %s: %s", path, exc)
        return loaded

    @staticmethod
    def _normalize_normalized_bboxes(bboxes: Optional[List[Dict[str, float]]]) -> List[Dict[str, float]]:
        result: List[Dict[str, float]] = []
        for b in bboxes or []:
            if not isinstance(b, dict):
                continue
            try:
                x1, y1, x2, y2 = (float(b[key]) for key in ("x1", "y1", "x2", "y2"))
            except (KeyError, TypeError, ValueError):
                continue
            if (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1
                    and round(x2 - x1, 6) >= 0.01 and round(y2 - y1, 6) >= 0.01):
                result.append({"x1": round(x1, 4), "y1": round(y1, 4), "x2": round(x2, 4), "y2": round(y2, 4)})
        return result


banana_slides_service = BananaSlidesService()
