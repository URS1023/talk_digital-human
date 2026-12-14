"""FastAPI router for Brand Watermark configuration and Dual Read-Only Share Center (`/s/ppt/{token}`, `/s/video/{token}`)."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..auth.middleware import get_current_user_required
from ..banana_slides.models import BananaProject
from ..banana_slides.service import resolve_project_file as resolve_banana_file
from ..database.database import SessionLocal
from ..database.models import Project, SpeechScript, User
from ..digital_human.models import DigitalHumanJob
from ..digital_human.pointer import build_pointer_actions
from ..web.route_modules.support import templates
from .models import CoursewareSharePolicy, generate_share_token
from .share_pages import (
    render_public_ppt_share_html,
    render_public_video_share_html,
    render_share_not_found_html,
)
from .watermark import (
    WatermarkStyle,
    apply_watermark_to_image_bytes,
    apply_watermark_to_mp4,
    render_watermark_preview_png,
)

router = APIRouter()

TargetKind = Literal["landppt", "banana", "video"]
NO_STORE = {"Cache-Control": "private, no-store"}


class PolicyUpdateBody(BaseModel):
    watermark_enabled: Optional[bool] = None
    watermark_text: Optional[str] = Field(default=None, min_length=1, max_length=24)
    watermark_opacity: Optional[float] = Field(default=None, ge=0.02, le=0.35)
    watermark_spacing: Optional[int] = Field(default=None, ge=65, le=200)
    watermark_size: Optional[int] = Field(default=None, ge=14, le=42)
    share_ppt_enabled: Optional[bool] = None
    share_video_enabled: Optional[bool] = None
    rotate_ppt_token: bool = False
    rotate_video_token: bool = False
    pointer_enabled: Optional[bool] = None
    pointer_shape: Optional[Literal["hand", "arrow", "diamond", "pin", "dot", "crosshair"]] = None


def _style_from_policy(policy: CoursewareSharePolicy) -> WatermarkStyle:
    return WatermarkStyle(
        enabled=bool(policy.watermark_enabled),
        text=(policy.watermark_text or "云天智慧").strip() or "云天智慧",
        opacity=max(0.02, min(0.35, float(policy.watermark_opacity or 0.09))),
        spacing=max(65, min(200, int(policy.watermark_spacing or 100))),
        size=max(14, min(42, int(policy.watermark_size or 24))),
    )


def _default_policy_dict(target_kind: str, target_id: str) -> Dict[str, Any]:
    return {
        "id": None,
        "target_kind": target_kind,
        "target_id": target_id,
        "watermark_enabled": True,
        "watermark_text": "云天智慧",
        "watermark_opacity": 0.09,
        "watermark_spacing": 100,
        "watermark_size": 24,
        "share_ppt_enabled": False,
        "share_ppt_token": None,
        "share_ppt_url": None,
        "share_video_enabled": False,
        "share_video_token": None,
        "share_video_url": None,
        "pointer_enabled": True,
        "pointer_shape": "hand",
        "updated_at": None,
    }


def _verify_owner_target(db, user_id: int, target_kind: str, target_id: str) -> Tuple[str, Optional[Path]]:
    """Verify the target exists and belongs to `user_id`; returns `(title, video_mp4_path_if_any)`."""
    if target_kind == "landppt":
        proj = (
            db.execute(select(Project).where(Project.project_id == target_id, Project.user_id == user_id))
            .scalars()
            .first()
        )
        if not proj:
            raise HTTPException(status_code=404, detail="找不到该向量 PPT 项目")
        video_job = (
            db.execute(
                select(DigitalHumanJob)
                .where(
                    DigitalHumanJob.user_id == user_id,
                    DigitalHumanJob.source_type == "landppt",
                    DigitalHumanJob.source_project_id == target_id,
                    DigitalHumanJob.status == "completed",
                )
                .order_by(DigitalHumanJob.created_at.desc())
            )
            .scalars()
            .first()
        )
        vpath = Path(video_job.output_path) if (video_job and video_job.output_path) else None
        if vpath and not vpath.is_file():
            vpath = None
        return (proj.title or proj.topic or "未命名向量课件"), vpath

    if target_kind == "banana":
        proj = (
            db.execute(select(BananaProject).where(BananaProject.id == target_id, BananaProject.user_id == user_id))
            .scalars()
            .first()
        )
        if not proj:
            raise HTTPException(status_code=404, detail="找不到该 2K 视觉课件项目")
        video_job = (
            db.execute(
                select(DigitalHumanJob)
                .where(
                    DigitalHumanJob.user_id == user_id,
                    DigitalHumanJob.source_type == "banana",
                    DigitalHumanJob.source_project_id == target_id,
                    DigitalHumanJob.status == "completed",
                )
                .order_by(DigitalHumanJob.created_at.desc())
            )
            .scalars()
            .first()
        )
        vpath = Path(video_job.output_path) if (video_job and video_job.output_path) else None
        if vpath and not vpath.is_file():
            vpath = None
        return (proj.title or "未命名 2K 视觉课件"), vpath

    if target_kind == "video":
        job = (
            db.execute(
                select(DigitalHumanJob).where(DigitalHumanJob.id == target_id, DigitalHumanJob.user_id == user_id)
            )
            .scalars()
            .first()
        )
        if not job:
            raise HTTPException(status_code=404, detail="找不到该数字人视频任务")
        vpath = Path(job.output_path) if job.output_path else None
        if vpath and not vpath.is_file():
            vpath = None
        return (job.title or "数字人讲解视频"), vpath

    raise HTTPException(status_code=400, detail="不支持的作品类型")


def _resolve_public_ppt_payload(db, policy: CoursewareSharePolicy) -> Dict[str, Any]:
    """Assemble read-only slides + narration scripts + Smart Pointer trajectories for `/s/ppt/{token}`."""
    kind = policy.target_kind
    target_id = policy.target_id
    owner_id = policy.user_id
    title = "云智课件 · 只读互动演播"
    slides: List[Dict[str, Any]] = []

    # If a video policy points back to a LandPPT or Banana source project, share its slide deck
    if kind == "video":
        job = (
            db.execute(
                select(DigitalHumanJob).where(DigitalHumanJob.id == target_id, DigitalHumanJob.user_id == owner_id)
            )
            .scalars()
            .first()
        )
        if job:
            title = job.title or title
            if job.source_type in {"landppt", "banana"} and job.source_project_id:
                kind = job.source_type
                target_id = job.source_project_id
            else:
                for idx, pg in enumerate(job.get_pages()):
                    script = str(pg.get("script") or "").strip()
                    slides.append(
                        {
                            "index": idx,
                            "title": pg.get("title") or f"第 {idx + 1} 页",
                            "html": f"<html><body style='margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:64px;background:linear-gradient(135deg,#eef2ff,#f8fafc);font-family:PingFang SC,Microsoft YaHei,sans-serif;color:#0f172a;'><h1 style='margin:0 0 18px;font-size:44px;'>{pg.get('title') or f'第 {idx + 1} 页'}</h1><p style='font-size:22px;line-height:1.7;color:#334155;max-width:960px;text-align:center;'>{script}</p></body></html>",
                            "image_url": None,
                            "script": script,
                            "actions": build_pointer_actions(script),
                        }
                    )

    if kind == "landppt":
        proj = (
            db.execute(
                select(Project)
                .options(selectinload(Project.slides))
                .where(Project.project_id == target_id, Project.user_id == owner_id)
            )
            .scalars()
            .first()
        )
        if not proj:
            raise HTTPException(status_code=404, detail="分享课件不存在")
        title = proj.title or proj.topic or title
        scripts = (
            db.execute(
                select(SpeechScript)
                .where(SpeechScript.project_id == target_id)
                .order_by(SpeechScript.created_at.desc())
            )
            .scalars()
            .all()
        )
        script_map: Dict[int, str] = {}
        for sc in scripts:
            if sc.slide_index not in script_map and sc.script_content:
                script_map[sc.slide_index] = sc.script_content.strip()

        ordered = sorted(proj.slides or [], key=lambda s: s.slide_index)
        for idx, sl in enumerate(ordered):
            script = (
                script_map.get(sl.slide_index)
                or script_map.get(idx)
                or script_map.get(idx + 1)
                or ""
            )
            slides.append(
                {
                    "index": idx,
                    "title": sl.title or f"第 {idx + 1} 页",
                    "html": sl.html_content or "",
                    "image_url": None,
                    "script": script,
                    "actions": build_pointer_actions(script or sl.title or ""),
                }
            )
    elif kind == "banana":
        proj = (
            db.execute(
                select(BananaProject)
                .options(selectinload(BananaProject.pages))
                .where(BananaProject.id == target_id, BananaProject.user_id == owner_id)
            )
            .scalars()
            .first()
        )
        if not proj:
            raise HTTPException(status_code=404, detail="分享 2K 课件不存在")
        title = proj.title or title
        for idx, pg in enumerate(proj.pages or []):
            if not pg.current_image_path:
                continue
            script = (pg.description_text or "").strip() or "。".join(pg.get_outline_points())
            slides.append(
                {
                    "index": idx,
                    "title": pg.title or f"第 {idx + 1} 页",
                    "html": None,
                    "image_url": f"/api/public/share/ppt/{policy.share_ppt_token}/slide/{idx}.png",
                    "script": script,
                    "actions": build_pointer_actions(script or pg.title or ""),
                }
            )

    style = _style_from_policy(policy)
    return {
        "title": title,
        "target_kind": policy.target_kind,
        "pointer_enabled": bool(policy.pointer_enabled),
        "pointer_shape": policy.pointer_shape or "hand",
        "watermark": {
            "enabled": style.enabled,
            "text": style.text,
            "opacity": style.opacity,
            "spacing": style.spacing,
            "size": style.size,
            "preview_url": (
                f"/api/public/share/ppt/{policy.share_ppt_token}/watermark.png?v={style.cache_key}"
                if style.enabled
                else None
            ),
        },
        "slides": slides,
    }


def _resolve_public_video_target(db, policy: CoursewareSharePolicy) -> Tuple[str, Path]:
    title, vpath = _verify_owner_target(db, policy.user_id, policy.target_kind, policy.target_id)
    if not vpath or not vpath.is_file():
        raise HTTPException(status_code=404, detail="该作品尚未生成可播放的数字人讲解视频")
    return title, vpath


# ------------------------------------------------------------------
# Authenticated Shell Entry & Management APIs
# ------------------------------------------------------------------


@router.get("/distribution", response_class=HTMLResponse)
async def distribution_page(
    request: Request,
    user: User = Depends(get_current_user_required),
):
    response = templates.TemplateResponse(
        request,
        "pages/distribution/index.html",
        {"user": user},
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


@router.get("/api/distribution/targets")
async def list_distribution_targets(
    user: User = Depends(get_current_user_required),
):
    def _load() -> List[Dict[str, Any]]:
        with SessionLocal() as db:
            policies = (
                db.execute(select(CoursewareSharePolicy).where(CoursewareSharePolicy.user_id == user.id))
                .scalars()
                .all()
            )
            policy_map = {(p.target_kind, p.target_id): p.to_dict() for p in policies}

            completed_jobs = (
                db.execute(
                    select(DigitalHumanJob)
                    .where(DigitalHumanJob.user_id == user.id, DigitalHumanJob.status == "completed")
                    .order_by(DigitalHumanJob.created_at.desc())
                    .limit(60)
                )
                .scalars()
                .all()
            )
            video_by_source: Dict[Tuple[str, str], str] = {}
            for job in completed_jobs:
                if job.output_path and Path(job.output_path).is_file():
                    if job.source_type in {"landppt", "banana"} and job.source_project_id:
                        key = (job.source_type, job.source_project_id)
                        video_by_source.setdefault(key, job.id)

            targets: List[Dict[str, Any]] = []

            # 1. LandPPT vector decks
            lp_projects = (
                db.execute(
                    select(Project)
                    .options(selectinload(Project.slides))
                    .where(Project.user_id == user.id)
                    .order_by(Project.updated_at.desc())
                    .limit(50)
                )
                .scalars()
                .all()
            )
            for proj in lp_projects:
                has_video = ("landppt", proj.project_id) in video_by_source
                targets.append(
                    {
                        "target_kind": "landppt",
                        "target_id": proj.project_id,
                        "title": proj.title or proj.topic or "未命名向量课件",
                        "subtitle": f"向量 PPT · {len(proj.slides or [])} 页",
                        "has_ppt": len(proj.slides or []) > 0,
                        "has_video": has_video,
                        "updated_at": float(proj.updated_at or proj.created_at or 0.0),
                        "policy": policy_map.get(("landppt", proj.project_id))
                        or _default_policy_dict("landppt", proj.project_id),
                    }
                )

            # 2. Banana 2K visual decks
            bn_projects = (
                db.execute(
                    select(BananaProject)
                    .options(selectinload(BananaProject.pages))
                    .where(BananaProject.user_id == user.id)
                    .order_by(BananaProject.updated_at.desc())
                    .limit(50)
                )
                .scalars()
                .all()
            )
            for proj in bn_projects:
                ready_pages = [p for p in (proj.pages or []) if p.current_image_path]
                has_video = ("banana", proj.id) in video_by_source
                targets.append(
                    {
                        "target_kind": "banana",
                        "target_id": proj.id,
                        "title": proj.title or "未命名 2K 视觉课件",
                        "subtitle": f"2K 视觉 PPT · {len(ready_pages)} 页成图",
                        "has_ppt": len(ready_pages) > 0,
                        "has_video": has_video,
                        "updated_at": float(proj.updated_at or proj.created_at or 0.0),
                        "policy": policy_map.get(("banana", proj.id)) or _default_policy_dict("banana", proj.id),
                    }
                )

            # 3. Completed Digital Human Videos
            for job in completed_jobs:
                if not job.output_path or not Path(job.output_path).is_file():
                    continue
                opts = job.get_options()
                mode_label = "极速 2D 口型轨" if opts.get("presenter_mode") == "fast_2d" else "真人数字人演播"
                targets.append(
                    {
                        "target_kind": "video",
                        "target_id": job.id,
                        "title": job.title or "数字人讲解视频",
                        "subtitle": f"{mode_label} · {job.finished_count}/{job.total_count} 页 1080p MP4",
                        "has_ppt": True,
                        "has_video": True,
                        "updated_at": float(job.updated_at or job.created_at or 0.0),
                        "policy": policy_map.get(("video", job.id)) or _default_policy_dict("video", job.id),
                    }
                )

            targets.sort(key=lambda item: item["updated_at"], reverse=True)
            return targets

    items = await asyncio.to_thread(_load)
    return {"success": True, "targets": items}


@router.get("/api/distribution/policy/{target_kind}/{target_id}")
async def get_distribution_policy(
    target_kind: TargetKind,
    target_id: str,
    user: User = Depends(get_current_user_required),
):
    def _load() -> Dict[str, Any]:
        with SessionLocal() as db:
            title, vpath = _verify_owner_target(db, user.id, target_kind, target_id)
            row = (
                db.execute(
                    select(CoursewareSharePolicy).where(
                        CoursewareSharePolicy.user_id == user.id,
                        CoursewareSharePolicy.target_kind == target_kind,
                        CoursewareSharePolicy.target_id == target_id,
                    )
                )
                .scalars()
                .first()
            )
            return {
                "title": title,
                "has_video": vpath is not None,
                "policy": row.to_dict() if row else _default_policy_dict(target_kind, target_id),
            }

    data = await asyncio.to_thread(_load)
    return {"success": True, **data}


@router.put("/api/distribution/policy/{target_kind}/{target_id}")
async def update_distribution_policy(
    target_kind: TargetKind,
    target_id: str,
    body: PolicyUpdateBody,
    user: User = Depends(get_current_user_required),
):
    def _save() -> Dict[str, Any]:
        with SessionLocal() as db:
            title, vpath = _verify_owner_target(db, user.id, target_kind, target_id)
            row = (
                db.execute(
                    select(CoursewareSharePolicy).where(
                        CoursewareSharePolicy.user_id == user.id,
                        CoursewareSharePolicy.target_kind == target_kind,
                        CoursewareSharePolicy.target_id == target_id,
                    )
                )
                .scalars()
                .first()
            )
            if row is None:
                row = CoursewareSharePolicy(
                    user_id=user.id,
                    target_kind=target_kind,
                    target_id=target_id,
                )
                db.add(row)

            if body.watermark_enabled is not None:
                row.watermark_enabled = bool(body.watermark_enabled)
            if body.watermark_text is not None:
                style_check = WatermarkStyle(text=body.watermark_text)
                row.watermark_text = style_check.text
            if body.watermark_opacity is not None:
                row.watermark_opacity = float(body.watermark_opacity)
            if body.watermark_spacing is not None:
                row.watermark_spacing = int(body.watermark_spacing)
            if body.watermark_size is not None:
                row.watermark_size = int(body.watermark_size)
            if body.pointer_enabled is not None:
                row.pointer_enabled = bool(body.pointer_enabled)
            if body.pointer_shape is not None:
                row.pointer_shape = body.pointer_shape

            if body.share_ppt_enabled is not None:
                row.share_ppt_enabled = bool(body.share_ppt_enabled)
            if body.rotate_ppt_token or (row.share_ppt_enabled and not row.share_ppt_token):
                row.share_ppt_token = generate_share_token()

            if body.share_video_enabled is not None:
                if body.share_video_enabled and vpath is None:
                    raise HTTPException(status_code=422, detail="该作品尚未生成数字人讲解视频，请先在数字人专区合成成片。")
                row.share_video_enabled = bool(body.share_video_enabled)
            if body.rotate_video_token or (row.share_video_enabled and not row.share_video_token):
                row.share_video_token = generate_share_token()

            row.updated_at = time.time()
            db.commit()
            db.refresh(row)
            return {
                "title": title,
                "has_video": vpath is not None,
                "policy": row.to_dict(),
            }

    data = await asyncio.to_thread(_save)
    return {"success": True, **data}


@router.get("/api/distribution/watermark-preview")
async def watermark_preview_png(
    text: str = Query(default="云天智慧", max_length=24),
    opacity: float = Query(default=0.09, ge=0.02, le=0.35),
    spacing: int = Query(default=100, ge=65, le=200),
    size: int = Query(default=24, ge=14, le=42),
    enabled: bool = Query(default=True),
    user: User = Depends(get_current_user_required),
):
    style = WatermarkStyle(enabled=enabled, text=text or "云天智慧", opacity=opacity, spacing=spacing, size=size)
    raw = await asyncio.to_thread(render_watermark_preview_png, style)
    return Response(content=raw, media_type="image/png", headers=NO_STORE)


# ------------------------------------------------------------------
# Public Zero-Login Read-Only Share Routes (`/s/ppt/*`, `/s/video/*`)
# ------------------------------------------------------------------


@router.get("/s/ppt/{token}", response_class=HTMLResponse)
async def public_ppt_share_page(token: str):
    def _load() -> Optional[Dict[str, Any]]:
        with SessionLocal() as db:
            policy = (
                db.execute(
                    select(CoursewareSharePolicy).where(
                        CoursewareSharePolicy.share_ppt_token == token,
                        CoursewareSharePolicy.share_ppt_enabled.is_(True),
                    )
                )
                .scalars()
                .first()
            )
            if not policy:
                return None
            return _resolve_public_ppt_payload(db, policy)

    payload = await asyncio.to_thread(_load)
    if payload is None:
        return HTMLResponse(content=render_share_not_found_html("互动 PPT 分享"), status_code=404, headers=NO_STORE)
    return HTMLResponse(content=render_public_ppt_share_html(payload), status_code=200, headers=NO_STORE)


@router.get("/api/public/share/ppt/{token}")
async def public_ppt_share_json(token: str):
    def _load() -> Dict[str, Any]:
        with SessionLocal() as db:
            policy = (
                db.execute(
                    select(CoursewareSharePolicy).where(
                        CoursewareSharePolicy.share_ppt_token == token,
                        CoursewareSharePolicy.share_ppt_enabled.is_(True),
                    )
                )
                .scalars()
                .first()
            )
            if not policy:
                raise HTTPException(status_code=404, detail="互动 PPT 分享已关闭或不存在")
            return _resolve_public_ppt_payload(db, policy)

    payload = await asyncio.to_thread(_load)
    return {"success": True, **payload}


@router.get("/api/public/share/ppt/{token}/watermark.png")
async def public_ppt_share_watermark(token: str):
    def _load() -> bytes:
        with SessionLocal() as db:
            policy = (
                db.execute(
                    select(CoursewareSharePolicy).where(
                        CoursewareSharePolicy.share_ppt_token == token,
                        CoursewareSharePolicy.share_ppt_enabled.is_(True),
                    )
                )
                .scalars()
                .first()
            )
            if not policy:
                raise HTTPException(status_code=404, detail="分享已关闭")
            return render_watermark_preview_png(_style_from_policy(policy), width=1280, height=720)

    raw = await asyncio.to_thread(_load)
    return Response(content=raw, media_type="image/png", headers=NO_STORE)


@router.get("/api/public/share/ppt/{token}/slide/{slide_index}.png")
async def public_ppt_share_slide_image(token: str, slide_index: int):
    def _load() -> bytes:
        with SessionLocal() as db:
            policy = (
                db.execute(
                    select(CoursewareSharePolicy).where(
                        CoursewareSharePolicy.share_ppt_token == token,
                        CoursewareSharePolicy.share_ppt_enabled.is_(True),
                    )
                )
                .scalars()
                .first()
            )
            if not policy:
                raise HTTPException(status_code=404, detail="分享已关闭")

            target_kind = policy.target_kind
            target_id = policy.target_id
            if target_kind == "video":
                job = db.execute(select(DigitalHumanJob).where(DigitalHumanJob.id == target_id)).scalars().first()
                if job and job.source_type == "banana" and job.source_project_id:
                    target_kind = "banana"
                    target_id = job.source_project_id

            if target_kind != "banana":
                raise HTTPException(status_code=404, detail="该课件不包含 PNG 图像页")

            proj = (
                db.execute(
                    select(BananaProject)
                    .options(selectinload(BananaProject.pages))
                    .where(BananaProject.id == target_id, BananaProject.user_id == policy.user_id)
                )
                .scalars()
                .first()
            )
            if not proj:
                raise HTTPException(status_code=404, detail="课件不存在")
            pages = list(proj.pages or [])
            if slide_index < 0 or slide_index >= len(pages) or not pages[slide_index].current_image_path:
                raise HTTPException(status_code=404, detail="页面图片不存在")
            img_path = resolve_banana_file(policy.user_id, proj.id, pages[slide_index].current_image_path)
            if not img_path.is_file():
                raise HTTPException(status_code=404, detail="页面文件不存在")
            return apply_watermark_to_image_bytes(img_path.read_bytes(), _style_from_policy(policy))

    raw = await asyncio.to_thread(_load)
    return Response(content=raw, media_type="image/png", headers=NO_STORE)


@router.get("/s/video/{token}", response_class=HTMLResponse)
async def public_video_share_page(token: str):
    def _load() -> Optional[Tuple[str, WatermarkStyle]]:
        with SessionLocal() as db:
            policy = (
                db.execute(
                    select(CoursewareSharePolicy).where(
                        CoursewareSharePolicy.share_video_token == token,
                        CoursewareSharePolicy.share_video_enabled.is_(True),
                    )
                )
                .scalars()
                .first()
            )
            if not policy:
                return None
            try:
                title, _ = _resolve_public_video_target(db, policy)
            except HTTPException:
                return None
            return title, _style_from_policy(policy)

    info = await asyncio.to_thread(_load)
    if info is None:
        return HTMLResponse(content=render_share_not_found_html("讲解视频分享"), status_code=404, headers=NO_STORE)
    title, style = info
    return HTMLResponse(
        content=render_public_video_share_html(
            title=title,
            stream_url=f"/api/public/share/video/{token}/stream",
            watermark_enabled=style.enabled,
            watermark_text=style.text,
        ),
        status_code=200,
        headers=NO_STORE,
    )


@router.get("/api/public/share/video/{token}/stream")
async def public_video_share_stream(token: str):
    def _prepare() -> Path:
        with SessionLocal() as db:
            policy = (
                db.execute(
                    select(CoursewareSharePolicy).where(
                        CoursewareSharePolicy.share_video_token == token,
                        CoursewareSharePolicy.share_video_enabled.is_(True),
                    )
                )
                .scalars()
                .first()
            )
            if not policy:
                raise HTTPException(status_code=404, detail="视频分享已关闭或不存在")
            _, src_mp4 = _resolve_public_video_target(db, policy)
            style = _style_from_policy(policy)
        return apply_watermark_to_mp4(src_mp4, style)

    out_mp4 = await asyncio.to_thread(_prepare)
    return FileResponse(
        path=str(out_mp4),
        media_type="video/mp4",
        headers={
            "Content-Disposition": "inline",
            "Cache-Control": "private, no-store",
        },
    )
