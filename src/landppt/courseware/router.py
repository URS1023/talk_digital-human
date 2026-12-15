"""Courseware endpoints share the app session, owner and project library."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile

from ..auth.middleware import get_current_user_required
from ..database.models import User
from ..services.template_package.pptx_import import MAX_UPLOAD
from . import service
from .editor_routes import router as editor_router

router = APIRouter(prefix="/api/courseware", tags=["Courseware"])
router.include_router(editor_router)
logger = logging.getLogger(__name__)


def links(pid: str) -> dict:
    return {"project_id": pid, "edit_url": f"/projects/{pid}/edit",
            "studio_url": f"/projects/{pid}/edit?workspace=studio",
            "video_url": f"/digital-human?tab=video&source=landppt&project={pid}",
            "publish_url": f"/distribution?kind=landppt&id={pid}"}


@router.post("/import/pptx")
async def upload(file: UploadFile, user: User = Depends(get_current_user_required)):
    filename = Path((file.filename or "").replace("\\", "/")).name
    if not filename.lower().endswith(".pptx"):
        raise HTTPException(422, "请选择 .pptx 文件，旧版 PPT 请先另存为 PPTX")
    raw = await file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "文件超过 50 MB，请按章节拆分")
    try:
        return links(await asyncio.to_thread(service.import_pptx, user.id, Path(filename).stem, raw))
    except ValueError as exc:
        raise HTTPException(422, str(exc)[:240]) from exc
    except Exception as exc:
        logger.exception("PPTX conversion failed")
        raise HTTPException(422, "暂时无法转换，请检查文稿是否完整或稍后重试") from exc


@router.post("/from-image/{source_id}")
def from_image(source_id: str, user: User = Depends(get_current_user_required)):
    try:
        return links(service.image_project(user.id, source_id))
    except service.IncompleteImageDeck as exc:
        raise HTTPException(409, {"code": "partially_drawn", "message": str(exc)}) from exc
    except (LookupError, FileNotFoundError) as exc:
        raise HTTPException(404, "图像课件或原图不存在") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
