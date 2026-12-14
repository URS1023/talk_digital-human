"""Cross-engine Workspace Overview API aggregating LandPPT, Banana Slides, EduSlide, and Digital Human."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..auth.middleware import get_current_user_required
from ..banana_slides.models import BananaProject
from ..database.database import SessionLocal
from ..database.models import Project, User
from ..digital_human.client import get_avatar_service_url
from ..digital_human.models import DigitalHumanJob
from ..digital_human.service import digital_human_service
from ..eduslide.mineru_http import get_mineru_web_url
from ..web.route_modules.support import _apply_no_store_headers

logger = logging.getLogger(__name__)
router = APIRouter()


def _scan_eduslide_books(user_id: int, limit: int = 12) -> List[Dict[str, Any]]:
    custom = os.getenv("LANDPPT_EDUSLIDE_ROOT", "").strip()
    root = (Path(custom) if custom else Path("temp/eduslide")).resolve() / str(user_id)
    if not root.is_dir():
        return []
    books: List[Dict[str, Any]] = []
    try:
        for child in root.iterdir():
            if not child.is_dir():
                continue
            meta_file = child / "project.json"
            if not meta_file.is_file():
                meta_file = child / "meta.json"
            title = child.name
            chapters = 0
            pages = 0
            parsed = False
            updated_at = child.stat().st_mtime
            if meta_file.is_file():
                try:
                    raw = json.loads(meta_file.read_text(encoding="utf-8"))
                    title = str(raw.get("title") or raw.get("name") or child.name)
                    units = raw.get("units") or raw.get("chapters") or []
                    chapters = len(units) if isinstance(units, list) else 0
                    pages = int(raw.get("page_count") or raw.get("pages") or 0)
                    parsed = bool(raw.get("mineru_ready") or (child / "_mineru").is_dir())
                    updated_at = meta_file.stat().st_mtime
                except Exception:
                    pass
            elif (child / "_mineru").is_dir():
                parsed = True
            books.append(
                {
                    "id": child.name,
                    "title": title,
                    "chapters": chapters,
                    "pages": pages,
                    "mineru_parsed": parsed,
                    "updated_at": updated_at,
                    "href": f"/eduslide?project={child.name}",
                }
            )
    except OSError:
        return []
    books.sort(key=lambda item: item["updated_at"], reverse=True)
    return books[:limit]


def _collect_overview(user_id: int, include_live_studio: bool = True) -> Dict[str, Any]:
    with SessionLocal() as db:
        vector_count = (
            db.execute(select(func.count()).select_from(Project).where(Project.user_id == user_id)).scalar()
            or 0
        )

        banana_rows = (
            db.execute(
                select(BananaProject)
                .options(selectinload(BananaProject.pages))
                .where(BananaProject.user_id == user_id)
                .order_by(BananaProject.updated_at.desc())
                .limit(24)
            )
            .scalars()
            .all()
        )
        banana_total = (
            db.execute(
                select(func.count()).select_from(BananaProject).where(BananaProject.user_id == user_id)
            ).scalar()
            or 0
        )
        banana_decks = []
        for bp in banana_rows:
            pages = bp.pages or []
            cover = next((pg.image_url(bp.id) for pg in pages if pg.current_image_path), None)
            ready_pages = sum(1 for pg in pages if pg.current_image_path)
            banana_decks.append(
                {
                    "id": bp.id,
                    "title": bp.title or "未命名 2K 图像课件",
                    "status": bp.status,
                    "page_count": len(pages),
                    "ready_pages": ready_pages,
                    "cover_url": cover,
                    "updated_at": bp.updated_at,
                    "href": f"/banana-slides?project={bp.id}",
                }
            )

        dh_jobs_rows = (
            db.execute(
                select(DigitalHumanJob)
                .where(DigitalHumanJob.user_id == user_id)
                .order_by(DigitalHumanJob.created_at.desc())
                .limit(24)
            )
            .scalars()
            .all()
        )
        video_total = (
            db.execute(
                select(func.count()).select_from(DigitalHumanJob).where(DigitalHumanJob.user_id == user_id)
            ).scalar()
            or 0
        )
        video_jobs = [j.to_dict() for j in dh_jobs_rows]

    textbook_books = _scan_eduslide_books(user_id, limit=24)

    dh_online = False
    dh_gpu = ""
    dh_models_count = 0
    avatars_preview: List[Dict[str, Any]] = []
    if include_live_studio and get_avatar_service_url():
        try:
            models_info = digital_human_service.get_models()
            dh_online = bool(models_info.get("online"))
            dh_gpu = str(models_info.get("gpu") or "")
            dh_models_count = len(models_info.get("models") or [])
            if dh_online:
                all_avatars = digital_human_service.list_library(user_id, "avatars")
                avatars_preview = all_avatars[:6]
        except Exception as exc:
            logger.debug("Workspace overview skipped live digital human studio probe: %s", exc)

    mineru_url = get_mineru_web_url()
    return {
        "counts": {
            "vector_decks": int(vector_count),
            "image_decks": int(banana_total),
            "textbook_books": len(textbook_books),
            "video_jobs": int(video_total),
            "active_videos": sum(1 for v in video_jobs if v.get("status") in ("queued", "running")),
        },
        "engines": {
            "mineru_configured": bool(mineru_url),
            "mineru_url": mineru_url,
            "digital_human_online": dh_online,
            "digital_human_gpu": dh_gpu,
            "digital_human_models": dh_models_count,
        },
        "avatars_preview": avatars_preview,
        "banana_decks": banana_decks,
        "textbook_books": textbook_books,
        "video_jobs": video_jobs,
    }


@router.get("/api/workspace/overview")
async def get_workspace_overview(
    response: Response,
    live: bool = True,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    data = await asyncio.to_thread(_collect_overview, user.id, live)
    return {"success": True, **data}
