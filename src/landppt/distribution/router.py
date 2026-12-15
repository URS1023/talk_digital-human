"""FastAPI router for Brand Watermark configuration and Dual Read-Only Share Center (`/s/ppt/{token}`, `/s/video/{token}`)."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import load_only

from ..auth.middleware import get_current_user_required
from ..banana_slides.models import BananaPage, BananaProject
from ..database.database import SessionLocal
from ..database.models import Project, SlideData, User
from ..digital_human.models import DigitalHumanJob
from ..web.route_modules.support import templates
from .models import CoursewareSharePolicy, PublishedEdition, PublishedMedia, generate_share_token
from . import editions
from .delivery import saved_style, style_from_policy as _style_from_policy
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
    expected_ppt_revision: Optional[str] = Field(default=None, max_length=64)
    expected_video_id: Optional[str] = Field(default=None, max_length=64)
    republish_ppt: bool = False
    republish_video: bool = False
    rotate_ppt_token: bool = False
    rotate_video_token: bool = False
    pointer_enabled: Optional[bool] = None
    pointer_shape: Optional[Literal["hand", "arrow", "diamond", "pin", "dot", "crosshair"]] = None

    @field_validator("watermark_text")
    @classmethod
    def validate_brand(cls, value):
        return WatermarkStyle(text=value).text if value is not None else None


def _default_policy_dict(target_kind: str, target_id: str, parent=None) -> Dict[str, Any]:
    return {
        "id": None,
        "target_kind": target_kind,
        "target_id": target_id,
        **_brand_defaults(parent),
        "inherited": bool(parent),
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


def _brand_defaults(parent=None):
    defaults = {"watermark_enabled": False, "watermark_text": "云智课件", "watermark_opacity": 0.09,
                "watermark_spacing": 100, "watermark_size": 24}
    return {key: parent.get(key, value) for key, value in defaults.items()} if parent else defaults


def _parent_policy(db, owner, kind, target_id):
    if kind != "video":
        return None
    job = db.get(DigitalHumanJob, target_id)
    if not job or job.user_id != owner or job.source_type not in ("landppt", "banana"):
        return None
    row = db.scalar(select(CoursewareSharePolicy).where(
        CoursewareSharePolicy.user_id == owner, CoursewareSharePolicy.target_kind == job.source_type,
        CoursewareSharePolicy.target_id == job.source_project_id,
    ))
    return row.to_dict() if row else None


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
        vpath = Path(job.output_path) if job.status == "completed" and job.output_path else None
        if vpath and not vpath.is_file():
            vpath = None
        return (job.title or "数字人讲解视频"), vpath

    raise HTTPException(status_code=400, detail="不支持的作品类型")


def _resolve_public_ppt_payload(db, policy: CoursewareSharePolicy) -> Dict[str, Any]:
    edition = db.get(PublishedEdition, (policy.id, "ppt")) if policy.id else None
    if edition:
        editions.verify_target(db, policy)
        content = edition.content
    elif policy.id and policy.share_ppt_enabled:
        # Existing links from before edition storage are pinned on first access.
        content = editions.publish(db, policy, "ppt").content
        db.commit()
    else:
        content = editions.assemble(db, policy)
    title = content["title"]
    slides = []
    for index, item in enumerate(content["slides"]):
        slide = dict(item)
        audio = slide.pop("audio", False)
        slide["audio_url"] = (
            f"/api/public/share/ppt/{policy.share_ppt_token}/audio/{index}" if audio else None
        )
        image = slide.pop("image", False)
        slide["image_url"] = (
            f"/api/public/share/ppt/{policy.share_ppt_token}/slide/{index}.png" if image else None
        )
        slides.append(slide)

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
    pinned = editions.resolved_video(db, policy)
    if pinned:
        return pinned
    title, vpath = _verify_owner_target(db, policy.user_id, policy.target_kind, policy.target_id)
    if not vpath or not vpath.is_file():
        raise HTTPException(status_code=404, detail="该作品尚未生成可播放的数字人讲解视频")
    editions.publish(db, policy, "video", video_path=vpath)
    db.commit()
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
    response: Response,
    user: User = Depends(get_current_user_required),
):
    def _load() -> List[Dict[str, Any]]:
        with SessionLocal() as db:
            policies = (
                db.execute(select(CoursewareSharePolicy).where(CoursewareSharePolicy.user_id == user.id))
                .scalars()
                .all()
            )
            published = {}
            for edition in db.scalars(select(PublishedEdition).join(CoursewareSharePolicy).where(
                CoursewareSharePolicy.user_id == user.id
            )):
                published.setdefault(edition.policy_id, []).append(edition)
            policy_map = {(p.target_kind, p.target_id): editions.describe(p, published.get(p.id, [])) for p in policies}

            # Fetch only metadata and counts, even when an older project contains hundreds of slides.
            jobs = db.scalars(select(DigitalHumanJob).options(load_only(
                DigitalHumanJob.id, DigitalHumanJob.title, DigitalHumanJob.source_type,
                DigitalHumanJob.source_project_id, DigitalHumanJob.output_path, DigitalHumanJob.status,
                DigitalHumanJob.total_count, DigitalHumanJob.updated_at, DigitalHumanJob.created_at,
            )).where(DigitalHumanJob.user_id == user.id, DigitalHumanJob.status == "completed")
                .order_by(DigitalHumanJob.created_at.desc())).all()
            targets = []
            latest = {}
            for job in jobs:
                source = job.source_type, job.source_project_id
                ready = bool(job.output_path and Path(job.output_path).is_file())
                policy = policy_map.get(("video", job.id))
                if not ready and not policy:
                    continue
                if ready:
                    latest.setdefault(source, job)
                targets.append({
                    "target_kind": "video", "target_id": job.id, "title": job.title or "讲解视频",
                    "subtitle": f"讲解视频 · 已选 {job.total_count} 页",
                    "source_kind": job.source_type, "source_id": job.source_project_id,
                    "page_count": job.total_count, "has_ppt": job.total_count > 0, "has_video": ready,
                    "updated_at": job.updated_at or job.created_at,
                    "policy": policy or _default_policy_dict("video", job.id, policy_map.get(source)),
                })

            counts = select(func.count(SlideData.id)).where(
                SlideData.project_id == Project.project_id
            ).correlate(Project).scalar_subquery()
            masters = {}
            for proj in db.execute(select(
                Project.project_id, Project.title, Project.topic, Project.share_enabled, Project.share_token,
                Project.updated_at, Project.created_at, counts.label("pages"),
                Project.project_metadata["source_kind"].as_string().label("origin_kind"),
                Project.project_metadata["source_id"].as_string().label("origin_id"),
            ).where(Project.user_id == user.id)):
                key = ("landppt", proj.project_id)
                legacy = bool(proj.share_enabled and proj.share_token)
                artwork_id = proj.origin_id if proj.origin_kind == "banana" else None
                if artwork_id:
                    masters[artwork_id] = proj.project_id
                targets.append({
                    "target_kind": key[0], "target_id": key[1], "title": proj.title or proj.topic or "未命名课件",
                    "artwork_id": artwork_id, "subtitle": f"课件 · {proj.pages} 页", "page_count": proj.pages, "has_ppt": proj.pages > 0,
                    "has_video": key in latest, "latest_video_id": latest[key].id if key in latest else None,
                    "legacy_share_enabled": legacy, "legacy_share_url": f"/share/{proj.share_token}" if legacy else None,
                    "updated_at": proj.updated_at or proj.created_at, "policy": policy_map.get(key) or _default_policy_dict(*key),
                })
            ready_pages = select(func.count(BananaPage.id)).where(
                BananaPage.project_id == BananaProject.id, BananaPage.current_image_path.is_not(None),
                BananaPage.current_image_path != "",
            ).correlate(BananaProject).scalar_subquery()
            for proj in db.execute(select(
                BananaProject.id, BananaProject.title, BananaProject.updated_at, BananaProject.created_at,
                ready_pages.label("pages"),
            ).where(BananaProject.user_id == user.id)):
                key = ("banana", proj.id)
                master = masters.get(proj.id)
                old = policy_map.get(key) or {}
                if master and not (old.get("share_ppt_enabled") or old.get("share_video_enabled")):
                    continue
                targets.append({
                    "master_id": master,
                    "target_kind": key[0], "target_id": key[1], "title": proj.title or "未命名图像课件",
                    "subtitle": "原图历史链接 · 可撤回" if master else f"图像课件 · {proj.pages} 页成图", "page_count": proj.pages, "has_ppt": proj.pages > 0,
                    "has_video": key in latest, "latest_video_id": latest[key].id if key in latest else None,
                    "updated_at": proj.updated_at or proj.created_at, "policy": policy_map.get(key) or _default_policy_dict(*key),
                })

            targets.sort(key=lambda item: item["updated_at"], reverse=True)
            return targets

    response.headers.update(NO_STORE)
    items = await asyncio.to_thread(_load)
    return {"success": True, "targets": items}


@router.get("/api/distribution/preview/{target_kind}/{target_id}")
async def preview_distribution(
    response: Response, target_kind: TargetKind, target_id: str, user: User = Depends(get_current_user_required),
):
    """Review exactly the page list and narration that would be published, without creating a link."""
    def _preview():
        with SessionLocal() as db:
            policy = CoursewareSharePolicy(user_id=user.id, target_kind=target_kind, target_id=target_id)
            content = editions.assemble(db, policy)
            return {"revision": content["revision"], "pages": [
                {"title": page["title"], "script": page["script"], "has_audio": page["audio"]} for page in content["slides"]
            ]}

    response.headers.update(NO_STORE)
    return {"success": True, **await asyncio.to_thread(_preview)}


@router.get("/api/distribution/policy/{target_kind}/{target_id}")
async def get_distribution_policy(
    response: Response,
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
                "policy": editions.describe(row, db.scalars(select(PublishedEdition).where(
                    PublishedEdition.policy_id == row.id
                ))) if row else _default_policy_dict(target_kind, target_id, _parent_policy(db, user.id, target_kind, target_id)),
            }

    response.headers.update(NO_STORE)
    data = await asyncio.to_thread(_load)
    return {"success": True, **data}


@router.put("/api/distribution/policy/{target_kind}/{target_id}")
async def update_distribution_policy(
    response: Response,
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
                    **_brand_defaults(_parent_policy(db, user.id, target_kind, target_id)),
                )
                db.add(row)

            if body.watermark_enabled is not None:
                row.watermark_enabled = bool(body.watermark_enabled)
            if body.watermark_text is not None:
                row.watermark_text = body.watermark_text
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

            for channel in ("ppt", "video"):
                flag, token = f"share_{channel}_enabled", f"share_{channel}_token"
                change = getattr(body, flag)
                refresh = getattr(body, f"republish_{channel}")
                rotate = getattr(body, f"rotate_{channel}_token")
                active = bool(getattr(row, flag))
                if change is False:
                    setattr(row, flag, False)
                    setattr(row, token, None)
                    editions.revoke(db, row, channel)
                    continue
                if (rotate or refresh) and not (active or change):
                    raise HTTPException(409, "分享已关闭，请先开启相应链接")
                if (change and not active) or refresh:
                    expected = body.expected_ppt_revision if channel == "ppt" else body.expected_video_id
                    editions.publish(db, row, channel, video_path=vpath, expected_revision=expected)
                    setattr(row, flag, True)
                if rotate or (getattr(row, flag) and not getattr(row, token)):
                    setattr(row, token, generate_share_token())

            row.updated_at = time.time()
            db.commit()
            db.refresh(row)
            return {
                "title": title,
                "has_video": vpath is not None,
                "policy": editions.describe(row, db.scalars(select(PublishedEdition).where(
                    PublishedEdition.policy_id == row.id
                ))),
            }

    response.headers.update(NO_STORE)
    data = await asyncio.to_thread(_save)
    return {"success": True, **data}


@router.get("/api/distribution/overlay/{target_kind}/{target_id}.png")
async def download_overlay(
    target_kind: TargetKind, target_id: str, user: User = Depends(get_current_user_required),
):
    style = await asyncio.to_thread(saved_style, user.id, target_kind, target_id)
    if not style or not style.enabled:
        return Response(status_code=204, headers=NO_STORE)
    png = await asyncio.to_thread(render_watermark_preview_png, style, 1920, 1080)
    return Response(content=png, media_type="image/png", headers=NO_STORE)


@router.get("/api/distribution/watermark-preview")
async def watermark_preview_png(
    text: str = Query(default="云天智慧", max_length=24),
    opacity: float = Query(default=0.09, ge=0.02, le=0.35),
    spacing: int = Query(default=100, ge=65, le=200),
    size: int = Query(default=24, ge=14, le=42),
    enabled: bool = Query(default=True),
    user: User = Depends(get_current_user_required),
):
    try:
        style = WatermarkStyle(enabled=enabled, text=text, opacity=opacity, spacing=spacing, size=size)
    except ValueError as exc:
        raise HTTPException(422, "请输入 1 至 24 个字的单行水印") from exc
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
async def public_ppt_share_json(token: str, response: Response):
    response.headers.update(NO_STORE)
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


@router.get("/api/public/share/ppt/{token}/audio/{slide_index}")
async def public_ppt_share_audio(token: str, slide_index: int):
    def _load():
        with SessionLocal() as db:
            policy = db.scalar(select(CoursewareSharePolicy).where(
                CoursewareSharePolicy.share_ppt_token == token,
                CoursewareSharePolicy.share_ppt_enabled.is_(True),
            ))
            if not policy:
                raise HTTPException(404, "分享已关闭")
            editions.verify_target(db, policy)
            audio = db.get(PublishedMedia, (policy.id, slide_index, "audio"))
            if not audio:
                raise HTTPException(404, "当前发布版本没有此页配音")
            return audio.content, audio.mime

    data, mime = await asyncio.to_thread(_load)
    return Response(content=data, media_type=mime, headers={**NO_STORE, "X-Content-Type-Options": "nosniff"})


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

            editions.verify_target(db, policy)
            media = db.get(PublishedMedia, (policy.id, slide_index, "image"))
            if not media:
                raise HTTPException(404, "该发布版本没有此图片")
            return apply_watermark_to_image_bytes(media.content, _style_from_policy(policy))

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
