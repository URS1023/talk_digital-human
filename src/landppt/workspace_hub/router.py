"""Cross-engine Workspace Overview API aggregating LandPPT, Banana Slides, EduSlide, and Digital Human."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from .assets import router as assets_router, scan_books
from .availability import router as availability_router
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


router.include_router(assets_router)
router.include_router(availability_router)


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
        video_jobs = [
            {"id": j.id, "title": j.title, "status": j.status, "finished": j.finished_count,
             "total": j.total_count, "created_at": j.created_at, "updated_at": j.updated_at,
             "source_type": j.source_type, "source_project_id": j.source_project_id,
             "href": f"/digital-human?tab=video&job={j.id}",
             "video_url": f"/api/digital-human/jobs/{j.id}/video" if j.status == "completed" and j.output_path else None}
            for j in dh_jobs_rows
        ]
        active_jobs = db.scalar(select(func.count()).select_from(DigitalHumanJob).where(
            DigitalHumanJob.user_id == user_id, DigitalHumanJob.status.in_(("queued", "running"))))

    textbook_books = scan_books(user_id)

    dh_online = False
    dh_models_count = 0
    avatars_preview: List[Dict[str, Any]] = []
    if include_live_studio and get_avatar_service_url():
        try:
            models_info = digital_human_service.get_models()
            dh_online = bool(models_info.get("online"))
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
            "active_videos": int(active_jobs or 0),
        },
        "engines": {
            "mineru_configured": bool(mineru_url),
            "digital_human_online": dh_online,
            "digital_human_models": dh_models_count,
        },
        "avatars_preview": avatars_preview,
        "banana_decks": banana_decks,
        "textbook_books": textbook_books[:24],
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
