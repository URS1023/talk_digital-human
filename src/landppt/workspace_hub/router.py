"""Cross-engine Workspace Overview API aggregating LandPPT, Banana Slides, EduSlide, and Digital Human."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Response

from .assets import _add_covers, _summaries, router as assets_router
from .availability import router as availability_router
from ..auth.middleware import get_current_user_required
from ..database.database import SessionLocal
from ..database.models import User
from ..digital_human.client import get_avatar_service_url
from ..digital_human.service import digital_human_service
from ..eduslide.mineru_http import get_mineru_web_url
from ..web.route_modules.support import _apply_no_store_headers

logger = logging.getLogger(__name__)
router = APIRouter()


router.include_router(assets_router)
router.include_router(availability_router)


def _collect_overview(user_id: int, include_live_studio: bool = True) -> Dict[str, Any]:
    with SessionLocal() as db:
        # Keep the legacy summary aligned with the catalogue and avoid fetching
        # prompts, slide bodies and media options just to render recent items.
        rows = _summaries(db, user_id)
        images = [r for r in rows if r["category"] == "banana"]
        vector_count = sum(r["kind"] == "landppt" and r["category"] != "banana" for r in rows)
        banana_total = len(images)
        banana_decks = sorted(images, key=lambda r: r["updated_at"], reverse=True)[:24]
        _add_covers(db, banana_decks)
        jobs = [r for r in rows if r["kind"] == "video"]
        video_total = len(jobs)
        active_jobs = sum(r["status"] == "in_progress" for r in jobs)
        video_jobs = [dict(r, status=r["job_status"])
                      for r in sorted(jobs, key=lambda r: r["created_at"], reverse=True)[:24]]
        textbook_books = [r for r in rows if r["kind"] == "textbook"]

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
