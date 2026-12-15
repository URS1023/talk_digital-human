"""Authenticated pages for presenter assets and video production in LandPPT."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from ..auth.middleware import get_current_admin_user, get_current_user_required
from ..database.models import User
from ..distribution.delivery import watermark_video
from ..web.route_modules.support import _apply_no_store_headers, templates
from . import library
from .client import DigitalHumanError
from .service import MAX_UPLOAD_BYTES, digital_human_service

router = APIRouter()


class MiMoConfigBody(BaseModel):
    enabled: bool


class AvatarConfigBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    gender: Literal["", "男", "女"] = ""
    description: str = Field(default="", max_length=240)
    default_voice_id: str = Field(default="", max_length=100)
    green_screen: bool = False


class VoiceNameBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)


class PublicAssetBody(BaseModel):
    name: str = Field(default="", max_length=80)
    gender: Literal["", "男", "女"] = ""
    description: str = Field(default="", max_length=240)
    default_voice_id: str = Field(default="", max_length=100)
    green_screen: bool = False


class AvatarDeleteBody(BaseModel):
    ids: List[str] = Field(..., min_length=1)


class VoicePreviewBody(BaseModel):
    voice_id: str = Field(..., min_length=1, max_length=100)
    text: str = Field(default="你好，欢迎试听这段数字人讲解。", max_length=300)
    speech_rate: float = Field(default=1.0, ge=0.7, le=1.3)


class PointerPoint(BaseModel):
    x: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    y: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    at: float = Field(..., ge=0, le=1, allow_inf_nan=False)


class FindPointerBody(BaseModel):
    slide_id: str = Field(..., min_length=1, max_length=100)
    script: str = Field(..., min_length=1, max_length=4000)


class VideoPageInput(BaseModel):
    slide_index: Optional[int] = None
    slide_id: Optional[str] = None
    title: str = ""
    script: str = Field(..., min_length=1, max_length=4000)
    waypoints: Optional[List[PointerPoint]] = Field(default=None, max_length=64)


class CreateVideoJobBody(BaseModel):
    version: Optional[int] = None
    source_type: Literal["landppt", "banana", "custom"] = "custom"
    source_project_id: Optional[str] = None
    title: str = Field(default="数字人讲解视频", max_length=200)
    presenter_mode: Literal["realtime_dh", "fast_2d"] = "realtime_dh"
    edge_fallback: Optional[Literal["edge-xiaoxiao", "edge-yunxi", "edge-jenny"]] = None
    fast_2d_avatar: Literal["girl", "pro", "boy", "robot"] = "girl"
    avatar_id: str = Field(default="", max_length=100)
    voice_id: str = Field(..., min_length=1, max_length=100)
    background: Literal["original", "green"] = "original"
    speech_rate: float = Field(default=1.0, ge=0.7, le=1.3)
    subtitles: bool = True
    pointer_enabled: bool = False
    pointer_shape: Literal["hand", "arrow", "diamond", "pin", "dot", "crosshair"] = "hand"
    pointer_color: str = Field(default="auto", max_length=16)
    pages: List[VideoPageInput] = Field(..., min_length=1)


def _raise_http(exc: Exception) -> HTTPException:
    if isinstance(exc, DigitalHumanError):
        return HTTPException(status_code=exc.status_code, detail=exc.message)
    return HTTPException(status_code=500, detail="操作未完成，请稍后重试或联系管理员。")


# ------------------------------------------------------------------
# Creator pages and compatibility with bookmarks saved before the page split
# ------------------------------------------------------------------


@router.get("/digital-human", include_in_schema=False)
async def digital_human_page(
    request: Request,
    user: User = Depends(get_current_user_required),
):
    params = request.query_params
    fallback = "/video-studio" if any(key in params for key in ("job", "source", "project")) else "/avatars"
    destination = {
        "video": "/video-studio",
        "avatars": "/avatars",
        "voices": "/voices",
        "custom": "/my-customizations",
        "models": "/admin/model-center",
    }.get(params.get("tab"), fallback)
    query = urlencode([(key, value) for key, value in params.multi_items() if key != "tab"])
    return _apply_no_store_headers(RedirectResponse(destination + ("?" + query if query else ""), status_code=307))


def _render_page(request: Request, user: User, page: str, title: str):
    response = templates.TemplateResponse(
        request,
        "pages/digital_human/index.html",
        {"user": user, "module_page": page, "module_title": title},
    )
    return _apply_no_store_headers(response)


@router.get("/video-studio", response_class=HTMLResponse)
async def video_studio(request: Request, user: User = Depends(get_current_user_required)):
    return _render_page(request, user, "video-studio", "视频制作")


@router.get("/avatars", response_class=HTMLResponse)
async def avatar_library(request: Request, user: User = Depends(get_current_user_required)):
    return _render_page(request, user, "avatars", "数字人形象库")


@router.get("/voices", response_class=HTMLResponse)
async def voice_library(request: Request, user: User = Depends(get_current_user_required)):
    return _render_page(request, user, "voices", "音色工坊")


@router.get("/my-customizations", response_class=HTMLResponse)
async def custom_assets(request: Request, user: User = Depends(get_current_user_required)):
    return _render_page(request, user, "my-customizations", "我的定制")


@router.get("/admin/model-center", response_class=HTMLResponse)
async def model_center(request: Request, user: User = Depends(get_current_admin_user)):
    return _render_page(request, user, "model-center", "数字人模型中心")


# ------------------------------------------------------------------
# Model Center
# ------------------------------------------------------------------


@router.get("/api/digital-human/models")
async def get_dh_models(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        data = await asyncio.to_thread(digital_human_service.get_models)
        if not user.is_admin:
            return {"success": True, "online": bool(data.get("online")), "models": []}
        return {"success": True, **data}
    except Exception as exc:
        raise _raise_http(exc)


@router.patch("/api/digital-human/models/mimo")
async def patch_dh_mimo(
    body: MiMoConfigBody,
    user: User = Depends(get_current_admin_user),
):
    try:
        updated = await asyncio.to_thread(digital_human_service.configure_mimo, enabled=body.enabled)
        return {"success": True, "model": updated}
    except Exception as exc:
        raise _raise_http(exc)


# ------------------------------------------------------------------
# Avatar Library & Voice Workshop
# ------------------------------------------------------------------


@router.get("/api/digital-human/avatars")
async def list_dh_avatars(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        items = await asyncio.to_thread(digital_human_service.list_library, user.id, "avatars")
        return {"success": True, "items": items}
    except Exception as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/voices")
async def list_dh_voices(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        items = await asyncio.to_thread(digital_human_service.list_library, user.id, "voices")
        return {"success": True, "items": items}
    except Exception as exc:
        raise _raise_http(exc)


async def _handle_upload_dh_asset(
    kind: Literal["avatars", "voices"],
    file: UploadFile,
    name: str,
    authorized: bool,
    ref_text: str,
    description: str,
    gender: Literal["", "男", "女"],
    default_voice_id: str,
    green_screen: Optional[bool],
    user: User,
) -> Dict[str, Any]:
    try:
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
        result = await asyncio.to_thread(
            digital_human_service.upload_library_asset,
            user_id=user.id,
            kind=kind,
            filename=file.filename or "",
            raw=raw,
            name=name,
            authorized=authorized,
            ref_text=ref_text,
            description=description,
            gender=gender,
            default_voice_id=default_voice_id,
            green_screen=green_screen,
        )
        return {"success": True, "item": result}
    except Exception as exc:
        raise _raise_http(exc)


@router.post("/api/digital-human/avatars/upload", status_code=201)
async def upload_dh_avatar(
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=80),
    authorized: bool = Form(False),
    ref_text: str = Form("", max_length=1000),
    description: str = Form("", max_length=240),
    gender: Literal["", "男", "女"] = Form(""),
    default_voice_id: str = Form("", max_length=100),
    green_screen: Optional[bool] = Form(None),
    user: User = Depends(get_current_user_required),
):
    return await _handle_upload_dh_asset(
        kind="avatars",
        file=file,
        name=name,
        authorized=authorized,
        ref_text=ref_text,
        description=description,
        gender=gender,
        default_voice_id=default_voice_id,
        green_screen=green_screen,
        user=user,
    )


@router.post("/api/digital-human/voices/upload", status_code=201)
async def upload_dh_voice(
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=80),
    authorized: bool = Form(False),
    ref_text: str = Form("", max_length=1000),
    description: str = Form("", max_length=240),
    gender: Literal["", "男", "女"] = Form(""),
    default_voice_id: str = Form("", max_length=100),
    green_screen: Optional[bool] = Form(None),
    user: User = Depends(get_current_user_required),
):
    return await _handle_upload_dh_asset(
        kind="voices",
        file=file,
        name=name,
        authorized=authorized,
        ref_text=ref_text,
        description=description,
        gender=gender,
        default_voice_id=default_voice_id,
        green_screen=green_screen,
        user=user,
    )


@router.patch("/api/digital-human/avatars/{item_id}")
async def update_dh_avatar(
    item_id: str,
    body: AvatarConfigBody,
    user: User = Depends(get_current_user_required),
):
    try:
        updated = await asyncio.to_thread(
            digital_human_service.configure_avatar, user.id, item_id, body.model_dump()
        )
        return {"success": True, "item": updated}
    except Exception as exc:
        raise _raise_http(exc)


@router.delete("/api/digital-human/avatars")
async def delete_dh_avatars(
    body: AvatarDeleteBody,
    user: User = Depends(get_current_user_required),
):
    try:
        removed = await asyncio.to_thread(digital_human_service.remove_avatars, user.id, body.ids)
        return {"success": True, "removed": removed}
    except Exception as exc:
        raise _raise_http(exc)


@router.patch("/api/digital-human/voices/{item_id}")
async def update_voice(item_id: str, body: VoiceNameBody, user: User = Depends(get_current_user_required)):
    try:
        item = await asyncio.to_thread(library.configure, user.id, "voices", item_id, body.model_dump())
        return {"success": True, "item": item}
    except DigitalHumanError as exc:
        raise _raise_http(exc)


@router.delete("/api/digital-human/voices")
async def delete_voices(body: AvatarDeleteBody, user: User = Depends(get_current_user_required)):
    try:
        count = await asyncio.to_thread(library.remove, user.id, "voices", body.ids)
        return {"success": True, "removed": count}
    except DigitalHumanError as exc:
        raise _raise_http(exc)


@router.post("/api/digital-human/library/sync")
async def sync_library(user: User = Depends(get_current_user_required)):
    try:
        result = await asyncio.to_thread(digital_human_service.sync_library, user.id, include_public=bool(user.is_admin))
        return {"success": True, **result}
    except DigitalHumanError as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/admin/library/{kind}")
async def public_library(kind: Literal["avatars", "voices"], response: Response,
                         user: User = Depends(get_current_admin_user)):
    _apply_no_store_headers(response)
    items = await asyncio.to_thread(library.list_items, user.id, kind, public_only=True)
    return {"success": True, "items": items}


@router.post("/api/digital-human/admin/library/{kind}/upload", status_code=201)
async def upload_public_asset(
    kind: Literal["avatars", "voices"],
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=80),
    authorized: bool = Form(False),
    ref_text: str = Form("", max_length=1000),
    description: str = Form("", max_length=240),
    gender: Literal["", "男", "女"] = Form(""),
    default_voice_id: str = Form("", max_length=100),
    green_screen: Optional[bool] = Form(None),
    user: User = Depends(get_current_admin_user),
):
    try:
        item = await asyncio.to_thread(
            library.store, kind=kind, user_id=None, filename=file.filename or "",
            raw=await file.read(MAX_UPLOAD_BYTES + 1), name=name, authorized=authorized,
            ref_text=ref_text, description=description, gender=gender,
            default_voice_id=default_voice_id, green_screen=green_screen,
        )
        return {"success": True, "item": item}
    except DigitalHumanError as exc:
        raise _raise_http(exc)


@router.patch("/api/digital-human/admin/library/{kind}/{item_id}")
async def update_public_asset(kind: Literal["avatars", "voices"], item_id: str, body: PublicAssetBody,
                              user: User = Depends(get_current_admin_user)):
    try:
        item = await asyncio.to_thread(
            library.configure, user.id, kind, item_id, body.model_dump(exclude_unset=True), public_only=True
        )
        return {"success": True, "item": item}
    except DigitalHumanError as exc:
        raise _raise_http(exc)


@router.delete("/api/digital-human/admin/library/{kind}/{item_id}")
async def delete_public_asset(kind: Literal["avatars", "voices"], item_id: str,
                              user: User = Depends(get_current_admin_user)):
    try:
        count = await asyncio.to_thread(library.remove, user.id, kind, [item_id], public_only=True)
        return {"success": True, "removed": count}
    except DigitalHumanError as exc:
        raise _raise_http(exc)


async def _local_media(user_id, kind, item_id, media="preview", *, public_only=False):
    try:
        path, mime = await asyncio.to_thread(
            library.media_path, user_id, kind, item_id, media, public_only=public_only
        )
        return FileResponse(path, media_type=mime, headers={
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        })
    except DigitalHumanError as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/admin/library/{kind}/{item_id}/{media}")
async def public_media(kind: Literal["avatars", "voices"], item_id: str, media: Literal["preview", "video"],
                       user: User = Depends(get_current_admin_user)):
    return await _local_media(user.id, kind, item_id, media, public_only=True)


@router.get("/api/digital-human/avatars/{item_id}/preview")
async def preview_dh_avatar(item_id: str, user: User = Depends(get_current_user_required)):
    return await _local_media(user.id, "avatars", item_id)


@router.get("/api/digital-human/voices/{item_id}/preview")
async def preview_dh_voice(item_id: str, user: User = Depends(get_current_user_required)):
    return await _local_media(user.id, "voices", item_id)


@router.get("/api/digital-human/avatars/{item_id}/video")
async def preview_dh_avatar_video(item_id: str, user: User = Depends(get_current_user_required)):
    return await _local_media(user.id, "avatars", item_id, "video")


@router.post("/api/digital-human/voice-preview")
async def synthesize_dh_voice_preview(
    body: VoicePreviewBody,
    user: User = Depends(get_current_user_required),
):
    try:
        wav_bytes = await asyncio.to_thread(
            digital_human_service.synthesize_voice_preview,
            user.id,
            body.voice_id,
            body.text,
            body.speech_rate,
        )
        return Response(
            content=wav_bytes,
            media_type="audio/wav",
            headers={"Cache-Control": "private, no-store"},
        )
    except Exception as exc:
        raise _raise_http(exc)


# ------------------------------------------------------------------
# PPT Sources & Digital Human Video Jobs
# ------------------------------------------------------------------


@router.get("/api/digital-human/sources")
async def list_dh_ppt_sources(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        sources = await asyncio.to_thread(digital_human_service.list_ppt_sources, user.id)
        return {"success": True, **sources}
    except Exception as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/sources/{source_type}/{project_id}/slides")
async def get_dh_source_slides(
    source_type: Literal["landppt", "banana"],
    project_id: str,
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        data = await asyncio.to_thread(
            digital_human_service.get_source_slides, user.id, source_type, project_id
        )
        return {"success": True, **data}
    except Exception as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/sources/{source_type}/{project_id}/frame")
async def preview_frame(source_type: Literal["landppt", "banana"], project_id: str, slide_id: str,
                        user: User = Depends(get_current_user_required)):
    try:
        image = await asyncio.to_thread(digital_human_service.preview_page, user.id, source_type, project_id, slide_id)
        return Response(image, media_type="image/png", headers={"Cache-Control": "private, no-store"})
    except Exception as exc:
        raise _raise_http(exc)


@router.post("/api/digital-human/sources/{source_type}/{project_id}/locate")
async def locate_pointer(source_type: Literal["landppt", "banana"], project_id: str, body: FindPointerBody,
                         user: User = Depends(get_current_user_required)):
    try:
        points = await asyncio.to_thread(digital_human_service.locate_pointer, user.id, source_type, project_id,
                                         body.slide_id, body.script)
        return {"success": True, "waypoints": points}
    except Exception as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/jobs")
async def list_dh_jobs(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        jobs = await asyncio.to_thread(digital_human_service.list_jobs, user.id)
        return {"success": True, "jobs": jobs}
    except Exception as exc:
        raise _raise_http(exc)


@router.post("/api/digital-human/jobs", status_code=202)
async def create_dh_job(
    body: CreateVideoJobBody,
    user: User = Depends(get_current_user_required),
):
    try:
        job = await asyncio.to_thread(digital_human_service.create_job, user.id, body.model_dump())
        return {"success": True, "job": job}
    except Exception as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/jobs/{job_id}")
async def get_dh_job(
    job_id: str,
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        job = await asyncio.to_thread(digital_human_service.get_job, user.id, job_id)
        return {"success": True, "job": job}
    except Exception as exc:
        raise _raise_http(exc)


@router.post("/api/digital-human/jobs/{job_id}/retry")
async def retry_dh_job(
    job_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        job = await asyncio.to_thread(digital_human_service.retry_job, user.id, job_id)
        return {"success": True, "job": job}
    except Exception as exc:
        raise _raise_http(exc)


@router.post("/api/digital-human/jobs/{job_id}/cancel")
async def cancel_dh_job(
    job_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        job = await asyncio.to_thread(digital_human_service.cancel_job, user.id, job_id)
        return {"success": True, "job": job}
    except Exception as exc:
        raise _raise_http(exc)


@router.delete("/api/digital-human/jobs/{job_id}")
async def delete_dh_job(
    job_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        await asyncio.to_thread(digital_human_service.delete_job, user.id, job_id)
        return {"success": True}
    except Exception as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/jobs/{job_id}/video")
async def download_dh_job_video(
    job_id: str,
    download: bool = False,
    user: User = Depends(get_current_user_required),
):
    try:
        path, filename = await asyncio.to_thread(digital_human_service.resolve_job_video, user.id, job_id)
        path = await asyncio.to_thread(watermark_video, path, user.id, "video", job_id)
        headers: Dict[str, str] = {"Cache-Control": "private, no-store"}
        if download:
            headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
        return FileResponse(str(path), media_type="video/mp4", headers=headers)
    except Exception as exc:
        raise _raise_http(exc)


@router.get("/api/digital-human/jobs/{job_id}/pages/{position}/video")
async def download_dh_page_video(
    job_id: str,
    position: int,
    user: User = Depends(get_current_user_required),
):
    try:
        path, _filename = await asyncio.to_thread(
            digital_human_service.resolve_job_video, user.id, job_id, position
        )
        path = await asyncio.to_thread(watermark_video, path, user.id, "video", job_id)
        return FileResponse(
            str(path),
            media_type="video/mp4",
            headers={"Cache-Control": "private, no-store"},
        )
    except Exception as exc:
        raise _raise_http(exc)
