"""Authenticated courseware artwork pages and image generation endpoints."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.datastructures import UploadFile as FormFile
from sqlalchemy import select

from ..auth.middleware import get_current_user_required
from ..courseware.service import project_key
from ..database.database import AsyncSessionLocal
from ..database.models import Project, SlideData, User
from ..web.route_modules.support import _apply_no_store_headers, templates
from . import image_studio as studio
from .gpt_image_client import GPTImageClientError
from .service import banana_slides_service, resolve_project_file

logger = logging.getLogger(__name__)
router = APIRouter()


class ProjectCreateBody(BaseModel):
    title: Optional[str] = None
    creation_type: str = "idea"
    idea_prompt: str = ""
    outline_text: str = ""
    description_text: str = ""
    target_page_count: int = Field(default=8, ge=3, le=30)
    style_preset_id: Optional[str] = "business-simple"
    style_prompt: str = ""
    aspect_ratio: str = "16:9"
    resolution: str = "2K"
    language: str = "zh"
    detail_level: str = "default"
    extra_requirements: str = ""


class ProjectUpdateBody(BaseModel):
    title: Optional[str] = None
    idea_prompt: Optional[str] = None
    outline_text: Optional[str] = None
    description_text: Optional[str] = None
    target_page_count: Optional[int] = Field(default=None, ge=3, le=30)
    style_preset_id: Optional[str] = None
    style_prompt: Optional[str] = None
    aspect_ratio: Optional[str] = None
    resolution: Optional[str] = None
    language: Optional[str] = None
    detail_level: Optional[str] = None
    extra_requirements: Optional[str] = None


class RefineBody(BaseModel):
    instruction: str = Field(..., min_length=1, max_length=4000)


class PageCreateBody(BaseModel):
    order_index: Optional[int] = None
    part: str = ""
    title: str = "新页面"
    outline_points: List[str] = Field(default_factory=list)
    description_text: str = ""
    visual_notes: str = ""
    layout_notes: str = ""


class PageUpdateBody(BaseModel):
    title: Optional[str] = None
    part: Optional[str] = None
    outline_points: Optional[List[str]] = None
    description_text: Optional[str] = None
    visual_notes: Optional[str] = None
    layout_notes: Optional[str] = None


class ReorderBody(BaseModel):
    page_ids: List[str]


class GenerateDeckImagesBody(BaseModel):
    only_missing: bool = False
    use_cover_as_ref: bool = True
    concurrency: Optional[int] = Field(default=None, ge=1, le=6)


DetailLevel = Literal["concise", "default", "detailed"]


class GenerateSinglePageBody(BaseModel):
    detail_level: Optional[DetailLevel] = None
    use_cover_as_ref: bool = True
    material_ids: List[str] = Field(default_factory=list)
    extra_instruction: str = ""


class MaskBBox(BaseModel):
    x1: float = Field(..., ge=0.0, le=1.0)
    y1: float = Field(..., ge=0.0, le=1.0)
    x2: float = Field(..., ge=0.0, le=1.0)
    y2: float = Field(..., ge=0.0, le=1.0)


class EditPageImageBody(BaseModel):
    edit_instruction: str = ""
    edit_mode: Literal["redraw", "erase", "replace"] = "redraw"
    detail_level: Optional[DetailLevel] = None
    version: Optional[int] = Field(None, ge=1)
    mask_bboxes: List[MaskBBox] = Field(default_factory=list, max_length=12)
    material_ids: List[str] = Field(default_factory=list, max_length=7)


def _handle_service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc).strip("'\""))
    if isinstance(exc, (ValueError, GPTImageClientError)):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, FileNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    logger.exception("Banana Slides endpoint error")
    return HTTPException(status_code=500, detail=f"操作失败：{exc}")


# ------------------------------------------------------------------
# Artwork is a creation stage. Existing converted decks open in their own editor.
# ------------------------------------------------------------------


@router.get("/banana-slides", response_class=HTMLResponse)
async def banana_slides_page(
    request: Request,
    user: User = Depends(get_current_user_required),
):
    query = request.query_params
    project_id = query.get("project", "").strip()
    path = "/courseware/artwork/" + quote(project_id, safe="") if project_id else "/library/images"
    params = [(key, value) for key, value in query.multi_items() if key != "project"]
    return RedirectResponse(path + ("?" + urlencode(params) if params else ""), status_code=303)


@router.get("/courseware/artwork/{source_id}", response_class=HTMLResponse)
async def courseware_artwork_page(
    request: Request,
    source_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        artwork = await banana_slides_service.get_project(user.id, source_id)
    except KeyError as exc:
        raise HTTPException(404, "没有找到这份原稿") from exc

    pid = project_key(user.id, "banana", source_id)
    async with AsyncSessionLocal() as db:
        linked = await db.scalar(select(Project.project_id).filter_by(user_id=user.id, project_id=pid))
        if linked and request.query_params.get("source") == "1":
            rows = await db.execute(select(SlideData.slide_id, SlideData.slide_metadata).filter_by(project_id=pid))
            artwork["linked_slides"] = {
                str(meta["source_page_id"]): {"id": sid, "version": meta.get("source_version")}
                for sid, meta in rows if meta and meta.get("source_page_id")
                and meta.get("source_kind") == "banana" and meta.get("source_id", source_id) == source_id
            }
    if linked and request.query_params.get("source") != "1":
        return _apply_no_store_headers(RedirectResponse(f"/projects/{linked}/edit", status_code=303))

    response = templates.TemplateResponse(
        request, "pages/banana_slides/index.html",
        {"user": user, "artwork": artwork, "linked_project": linked},
    )
    return _apply_no_store_headers(response)


# ------------------------------------------------------------------
# Status & Projects
# ------------------------------------------------------------------


@router.get("/api/banana-slides/status")
async def get_banana_status(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        status_data = await banana_slides_service.get_module_status(user.id)
        return {"success": True, **status_data}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/api/banana-slides/projects")
async def list_banana_projects(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        projects = await banana_slides_service.list_projects(user.id)
        return {"success": True, "projects": projects}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects")
async def create_banana_project(
    body: ProjectCreateBody,
    user: User = Depends(get_current_user_required),
):
    try:
        project = await banana_slides_service.create_project(user.id, body.model_dump())
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/api/banana-slides/projects/{project_id}")
async def get_banana_project(
    project_id: str,
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        project = await banana_slides_service.get_project(user.id, project_id)
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.patch("/api/banana-slides/projects/{project_id}")
async def update_banana_project(
    project_id: str,
    body: ProjectUpdateBody,
    user: User = Depends(get_current_user_required),
):
    try:
        project = await banana_slides_service.update_project(
            user.id, project_id, body.model_dump(exclude_none=True)
        )
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.delete("/api/banana-slides/projects/{project_id}")
async def delete_banana_project(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        await banana_slides_service.delete_project(user.id, project_id)
        return {"success": True}
    except Exception as exc:
        raise _handle_service_error(exc)


# ------------------------------------------------------------------
# Style Reference & Materials Upload
# ------------------------------------------------------------------


@router.post("/api/banana-slides/projects/{project_id}/style-image")
async def upload_style_ref_image(
    project_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user_required),
):
    try:
        raw = await file.read()
        if not raw:
            raise ValueError("上传的文件为空")
        if len(raw) > 20 * 1024 * 1024:
            raise ValueError("参考图片大小不能超过 20MB")
        project = await banana_slides_service.save_style_ref_image(
            user.id, project_id, file.filename or "style.png", raw
        )
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.delete("/api/banana-slides/projects/{project_id}/style-image")
async def delete_style_ref_image(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        project = await banana_slides_service.delete_style_ref_image(user.id, project_id)
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects/{project_id}/materials")
async def upload_material_image(
    project_id: str,
    file: UploadFile = File(...),
    note: str = Form(default=""),
    user: User = Depends(get_current_user_required),
):
    try:
        raw = await file.read()
        if not raw:
            raise ValueError("上传的文件为空")
        if len(raw) > 20 * 1024 * 1024:
            raise ValueError("素材图片大小不能超过 20MB")
        material = await banana_slides_service.add_material(
            user.id, project_id, file.filename or "material.png", raw, note=note
        )
        return {"success": True, "material": material}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.delete("/api/banana-slides/projects/{project_id}/materials/{material_id}")
async def delete_material_image(
    project_id: str,
    material_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        await banana_slides_service.delete_material(user.id, project_id, material_id)
        return {"success": True}
    except Exception as exc:
        raise _handle_service_error(exc)


# ------------------------------------------------------------------
# Outline & Descriptions Workflow
# ------------------------------------------------------------------


@router.post("/api/banana-slides/projects/{project_id}/generate-outline")
async def generate_outline(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        project = await banana_slides_service.generate_outline(user.id, project_id)
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects/{project_id}/refine-outline")
async def refine_outline(
    project_id: str,
    body: RefineBody,
    user: User = Depends(get_current_user_required),
):
    try:
        project = await banana_slides_service.refine_outline(user.id, project_id, body.instruction)
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects/{project_id}/generate-descriptions")
async def generate_descriptions(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        project = await banana_slides_service.generate_descriptions(user.id, project_id)
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects/{project_id}/refine-descriptions")
async def refine_descriptions(
    project_id: str,
    body: RefineBody,
    user: User = Depends(get_current_user_required),
):
    try:
        project = await banana_slides_service.refine_descriptions(user.id, project_id, body.instruction)
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


# ------------------------------------------------------------------
# Page CRUD & Reorder
# ------------------------------------------------------------------


@router.post("/api/banana-slides/projects/{project_id}/pages")
async def add_banana_page(
    project_id: str,
    body: PageCreateBody,
    user: User = Depends(get_current_user_required),
):
    try:
        page = await banana_slides_service.add_page(user.id, project_id, body.model_dump())
        return {"success": True, "page": page}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.patch("/api/banana-slides/projects/{project_id}/pages/{page_id}")
async def update_banana_page(
    project_id: str,
    page_id: str,
    body: PageUpdateBody,
    user: User = Depends(get_current_user_required),
):
    try:
        page = await banana_slides_service.update_page(
            user.id, project_id, page_id, body.model_dump(exclude_none=True)
        )
        return {"success": True, "page": page}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.delete("/api/banana-slides/projects/{project_id}/pages/{page_id}")
async def delete_banana_page(
    project_id: str,
    page_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        await banana_slides_service.delete_page(user.id, project_id, page_id)
        return {"success": True}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects/{project_id}/pages/reorder")
async def reorder_banana_pages(
    project_id: str,
    body: ReorderBody,
    user: User = Depends(get_current_user_required),
):
    try:
        project = await banana_slides_service.reorder_pages(user.id, project_id, body.page_ids)
        return {"success": True, "project": project}
    except Exception as exc:
        raise _handle_service_error(exc)


# ------------------------------------------------------------------
# GPT-Image Generation, Editing & Version History
# ------------------------------------------------------------------


@router.post("/api/banana-slides/projects/{project_id}/generate-images")
async def start_deck_images(
    project_id: str,
    body: GenerateDeckImagesBody,
    user: User = Depends(get_current_user_required),
):
    try:
        task = await banana_slides_service.start_deck_image_generation(
            user.id,
            project_id,
            only_missing=body.only_missing,
            use_cover_as_ref=body.use_cover_as_ref,
            concurrency=body.concurrency,
        )
        return {"success": True, "task": task}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/api/banana-slides/projects/{project_id}/tasks/latest")
async def get_latest_task(
    project_id: str,
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        project = await banana_slides_service.get_project(user.id, project_id)
        return {
            "success": True,
            "task": project.get("active_task"),
            "project": project,
        }
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects/{project_id}/tasks/cancel")
async def cancel_task(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    cancelled = await banana_slides_service.stop_drawing(user.id, project_id)
    return {"success": True, "cancelled": cancelled}


@router.post("/api/banana-slides/projects/{project_id}/pages/{page_id}/generate-image")
async def generate_single_page(
    project_id: str,
    page_id: str,
    body: GenerateSinglePageBody,
    user: User = Depends(get_current_user_required),
):
    try:
        page = await banana_slides_service.generate_single_page_image(
            user.id,
            project_id,
            page_id,
            use_cover_as_ref=body.use_cover_as_ref,
            material_ids=body.material_ids,
            extra_instruction=body.extra_instruction,
            detail_level=body.detail_level,
        )
        return {"success": True, "page": page}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects/{project_id}/pages/{page_id}/edit-image")
async def edit_page_image(
    project_id: str,
    page_id: str,
    body: EditPageImageBody,
    user: User = Depends(get_current_user_required),
):
    try:
        page = await banana_slides_service.edit_page_image(
            user.id,
            project_id,
            page_id,
            edit_instruction=body.edit_instruction,
            detail_level=body.detail_level,
            expected_version=body.version,
            mask_bboxes=[b.model_dump() for b in body.mask_bboxes],
            edit_mode=body.edit_mode,
            material_ids=body.material_ids,
        )
        return {"success": True, "page": page}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/api/banana-slides/projects/{project_id}/pages/{page_id}/versions")
async def list_page_versions(
    project_id: str,
    page_id: str,
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    try:
        versions = await banana_slides_service.list_page_versions(user.id, project_id, page_id)
        return {"success": True, "versions": versions}
    except Exception as exc:
        raise _handle_service_error(exc)


@router.post("/api/banana-slides/projects/{project_id}/pages/{page_id}/versions/{version_id}/activate")
async def activate_page_version(
    project_id: str,
    page_id: str,
    version_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        page = await banana_slides_service.activate_page_version(user.id, project_id, page_id, version_id)
        return {"success": True, "page": page}
    except Exception as exc:
        raise _handle_service_error(exc)


# ------------------------------------------------------------------
# Authenticated File Serving & Exports
# ------------------------------------------------------------------


@router.get("/api/banana-slides/files/{project_id}/{file_path:path}")
async def serve_banana_file(
    project_id: str,
    file_path: str,
    user: User = Depends(get_current_user_required),
):
    try:
        # Verify user owns this project before serving any asset
        await banana_slides_service.get_project(user.id, project_id)
        full_path = resolve_project_file(user.id, project_id, file_path)
        if not full_path.is_file():
            raise HTTPException(status_code=404, detail="文件不存在")
        return FileResponse(
            str(full_path),
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=3600"},
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/api/banana-slides/projects/{project_id}/export/pptx")
async def export_pptx(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        from ..distribution.delivery import watermark_pptx

        filename, content = await banana_slides_service.export_project_pptx(user.id, project_id)
        content = await asyncio.to_thread(watermark_pptx, content, user.id, "banana", project_id)
        encoded = quote(filename)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"},
        )
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/api/banana-slides/projects/{project_id}/export/pdf")
async def export_pdf(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    try:
        from ..distribution.delivery import watermark_pdf

        filename, content = await banana_slides_service.export_project_pdf(user.id, project_id)
        content = await asyncio.to_thread(watermark_pdf, content, user.id, "banana", project_id)
        encoded = quote(filename)
        return Response(
            content=content,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"},
        )
    except Exception as exc:
        raise _handle_service_error(exc)


@router.get("/image-studio", response_class=HTMLResponse)
async def image_studio_page(request: Request, user: User = Depends(get_current_user_required)):
    return _apply_no_store_headers(templates.TemplateResponse(
        request, "pages/image/image_studio.html", {"user": user},
    ))


@router.get("/api/image-studio")
async def image_studio_dashboard(response: Response, lookup: str = "", user: User = Depends(get_current_user_required)):
    _apply_no_store_headers(response)
    jobs = await studio.history(user.id)
    try:
        engine = await studio.resolve_engine()
    except Exception as exc:
        logger.warning("Studio config unavailable (%s)", type(exc).__name__)
        engine = studio.StudioEngine(unavailable="暂时无法读取绘图配置，请稍后刷新。")
    expected = studio.submission_key(user.id, lookup) if len(lookup) == 32 else None
    return {"settings": engine.public(), "jobs": await studio.public_history(user.id, jobs),
            "recovered_id": next((j.id for j in jobs if j.id == expected), None),
            "max_batches": studio.MAX_BATCHES}


@router.post("/api/image-studio/jobs")
async def create_image_studio_job(request: Request, response: Response, user: User = Depends(get_current_user_required)):
    _apply_no_store_headers(response)
    if int(request.headers.get("content-length") or 0) > studio.MAX_TOTAL + 128 * 1024:
        raise HTTPException(413, "参考图合计不得超过 24 MB")
    async with request.form(max_files=4, max_fields=2, max_part_size=64 * 1024) as form:
        if form.keys() - {"options", "references"} or len(form.getlist("options")) != 1:
            raise HTTPException(422, "请检查生成选项和参考图")
        try:
            options = studio.StudioOptions.model_validate_json(form.get("options"))
        except (TypeError, ValidationError) as exc:
            raise HTTPException(422, "请填写画面描述，检查画幅、风格、分辨率和生成数量") from exc
        uploads = []
        for file in form.getlist("references"):
            if not isinstance(file, FormFile):
                raise HTTPException(422, "请直接上传参考图文件")
            uploads.append((await file.read(studio.MAX_FILE + 1), file.content_type))
    try:
        return await studio.submit(user.id, options, uploads)
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Could not submit studio job (%s)", type(exc).__name__)
        raise HTTPException(503, "暂时无法提交，请刷新记录后再试") from exc


@router.get("/api/image-studio/jobs/{job_id}")
async def image_studio_progress(job_id: str, response: Response, user: User = Depends(get_current_user_required)):
    _apply_no_store_headers(response)
    job = await studio.get_job(user.id, job_id)
    if job.active_user:
        await studio.expire_interrupted(user.id)
        job = await studio.get_job(user.id, job_id)
    return (await studio.public_history(user.id, [job]))[0]


@router.post("/api/image-studio/jobs/{job_id}/stop")
async def stop_image_studio_job(job_id: str, user: User = Depends(get_current_user_required)):
    return await studio.stop_pending(user.id, job_id)


@router.get("/api/image-studio/jobs/{job_id}/images/{index}")
async def image_studio_result(job_id: str, index: int, download: bool = False,
                              user: User = Depends(get_current_user_required)):
    _, path = await studio.result_file(user.id, job_id, index)
    return _apply_no_store_headers(FileResponse(
        path, media_type="image/webp", filename=f"studio-{job_id[:8]}-{index + 1}.webp" if download else None,
        headers={"X-Content-Type-Options": "nosniff"},
    ))


@router.post("/api/image-studio/jobs/{job_id}/images/{index}/save")
async def save_image_studio_result(job_id: str, index: int, user: User = Depends(get_current_user_required)):
    return await studio.save(user.id, job_id, index)


@router.delete("/api/image-studio/jobs/{job_id}")
async def delete_image_studio_job(job_id: str, user: User = Depends(get_current_user_required)):
    return {"removed": await studio.remove(user.id, job_id)}


@router.delete("/api/image-studio/jobs")
async def clear_image_studio_history(user: User = Depends(get_current_user_required)):
    return {"removed": await studio.remove(user.id, None)}
