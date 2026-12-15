"""End-to-end service for the standalone Digital Human module in LandPPT."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
import uuid
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from threading import RLock
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..banana_slides.models import BananaPage, BananaProject
from ..database.database import SessionLocal
from ..database.models import Project, SlideData, SpeechScript
from .client import (
    MIMO_PROVIDER,
    SAFE_ID,
    TTS_MODEL,
    VIDEO_MODEL,
    AvatarStudioClient,
    DigitalHumanError,
    filter_library_items,
    find_mimo_model,
    get_avatar_service_url,
    pick_fields,
    resolve_voice_tts_model,
)
from .fast_2d import FAST_2D_AVATARS, compose_fast_2d_page
from .frames import capture_sources, get_regions, job_frame, source_page
from .pointer import match_narration
from .models import DigitalHumanAsset, DigitalHumanAvatarSetting, DigitalHumanJob
from .speech import EDGE_VOICES, edge_audio
from .video_composition import check_ffmpeg_tools, compose_page, join_pages, render_html_slide_to_png

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MiB
_AVATAR_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov"}
_VOICE_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac"}


def _storage_root() -> Path:
    custom = os.getenv("LANDPPT_DIGITAL_HUMAN_DIR", "").strip()
    root = Path(custom) if custom else Path("temp/digital_human")
    resolved = root.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _job_dir(user_id: int, job_id: str) -> Path:
    base = _storage_root()
    target = (base / str(user_id) / job_id).resolve()
    if not target.is_relative_to(base):
        raise DigitalHumanError(400, "invalid_path", "无效的任务目录路径")
    target.mkdir(parents=True, exist_ok=True)
    return target


class DigitalHumanService:
    """Thread-safe service coordinating Digital Human Studio + FFmpeg 1080p video composition."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._active_jobs: Set[str] = set()
        # GPU 1 renders QuickTalk HD serially to avoid VRAM OOM
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="landppt-dh-worker")
        self._fast_queue = ThreadPoolExecutor(max_workers=1, thread_name_prefix="landppt-2d-job")
        self._fast_pages = ThreadPoolExecutor(max_workers=3, thread_name_prefix="landppt-2d-page")

    # ------------------------------------------------------------------
    # Model Center
    # ------------------------------------------------------------------

    def get_models(self) -> Dict[str, Any]:
        url = get_avatar_service_url()
        try:
            with AvatarStudioClient(url) as studio:
                health = studio.get_json("health")
                models = studio.get_json("models")
        except DigitalHumanError as exc:
            return {
                "online": False,
                "service_url": url,
                "error": exc.message,
                "models": [],
            }
        mimo = find_mimo_model(models)
        supported_ids = {TTS_MODEL, VIDEO_MODEL, mimo["id"] if mimo else ""}
        selected = [
            pick_fields(
                row,
                ("id", "name", "category", "provider", "enabled", "is_default", "model_name", "has_api_key"),
            )
            for row in models
            if row.get("id") in supported_ids
        ]
        return {
            "online": health.get("status") == "ok",
            "service_url": url,
            "gpu": health.get("gpu", ""),
            "version": health.get("version", ""),
            "models": selected,
        }

    def configure_mimo(self, *, enabled: bool) -> Dict[str, Any]:
        with AvatarStudioClient() as studio:
            model = find_mimo_model(studio.get_json("models"))
            if not model:
                raise DigitalHumanError(404, "mimo_missing", "数字人服务尚未配置 MiMo TTS。")
            if enabled and not model.get("has_api_key"):
                raise DigitalHumanError(409, "mimo_key_missing", "请先在数字人服务中配置 MiMo API 密钥。")
            updated = studio.request(f"models/{model['id']}", "PUT", json={"enabled": bool(enabled)}).json()
        return pick_fields(updated, ("id", "enabled", "has_api_key", "model_name"))

    # ------------------------------------------------------------------
    # Avatar Library & Voice Workshop
    # ------------------------------------------------------------------

    def _owned_ids(self, db, user_id: int, kind: str) -> Set[str]:
        rows = (
            db.execute(
                select(DigitalHumanAsset.asset_id).where(
                    DigitalHumanAsset.user_id == user_id,
                    DigitalHumanAsset.kind == kind,
                )
            )
            .scalars()
            .all()
        )
        return set(rows)

    def _workspace_library(
        self,
        studio: AvatarStudioClient,
        user_id: int,
        kind: str,
        *,
        include_deleted: bool = False,
    ) -> List[Dict[str, Any]]:
        with SessionLocal() as db:
            owned = self._owned_ids(db, user_id, kind)
            items = filter_library_items(studio, kind, owned)
            for item in items:
                item["owned"] = item["id"] in owned
            if kind != "avatars":
                return items
            rows = (
                db.execute(
                    select(DigitalHumanAvatarSetting).where(DigitalHumanAvatarSetting.user_id == user_id)
                )
                .scalars()
                .all()
            )
            settings_map = {r.asset_id: r for r in rows}

        visible: List[Dict[str, Any]] = []
        for item in items:
            row = settings_map.get(item["id"])
            if row and row.deleted_at is not None and not include_deleted:
                continue
            if row:
                item.update(row.get_config())
            visible.append(item)
        return visible

    def _find_library_item(
        self, studio: AvatarStudioClient, user_id: int, kind: str, item_id: str
    ) -> Dict[str, Any]:
        if SAFE_ID.fullmatch(item_id or ""):
            for item in self._workspace_library(studio, user_id, kind):
                if item["id"] == item_id:
                    return item
        raise DigitalHumanError(404, "avatar_item_missing", "找不到此工作区可用的形象或音色。")

    def list_library(self, user_id: int, kind: str) -> List[Dict[str, Any]]:
        with AvatarStudioClient() as studio:
            items = self._workspace_library(studio, user_id, kind)
            if kind == "voices":
                mimo = find_mimo_model(studio.get_json("models"))
                if not mimo or not mimo.get("enabled") or not mimo.get("has_api_key"):
                    return [item for item in items if item.get("tts_provider") != MIMO_PROVIDER]
            return items

    def configure_avatar(self, user_id: int, item_id: str, config: Dict[str, Any]) -> Dict[str, Any]:
        with AvatarStudioClient() as studio:
            item = self._find_library_item(studio, user_id, "avatars", item_id)
            default_voice_id = str(config.get("default_voice_id") or "").strip()
            if default_voice_id:
                self._find_library_item(studio, user_id, "voices", default_voice_id)

        cleaned = {
            "name": str(config.get("name") or item["name"]).strip()[:80],
            "gender": str(config.get("gender") or "").strip()[:10],
            "description": str(config.get("description") or "").strip()[:240],
            "default_voice_id": default_voice_id,
            "green_screen": bool(config.get("green_screen", False)),
        }
        with SessionLocal() as db:
            row = (
                db.execute(
                    select(DigitalHumanAvatarSetting).where(
                        DigitalHumanAvatarSetting.user_id == user_id,
                        DigitalHumanAvatarSetting.asset_id == item_id,
                    )
                )
                .scalars()
                .first()
            )
            if row and row.deleted_at is not None:
                raise DigitalHumanError(404, "avatar_item_missing", "此形象已从工作区删除。")
            if row is None:
                row = DigitalHumanAvatarSetting(
                    user_id=user_id,
                    asset_id=item_id,
                    config_json=json.dumps(cleaned, ensure_ascii=False),
                )
                db.add(row)
            else:
                row.config_json = json.dumps(cleaned, ensure_ascii=False)
                row.updated_at = time.time()
            db.commit()
        return {**item, **cleaned}

    def remove_avatars(self, user_id: int, ids: List[str]) -> int:
        unique_ids = list(dict.fromkeys(str(i).strip() for i in ids if str(i).strip()))
        if not unique_ids:
            return 0
        with AvatarStudioClient() as studio:
            visible = {
                item["id"]
                for item in self._workspace_library(studio, user_id, "avatars", include_deleted=True)
            }
        if set(unique_ids) - visible:
            raise DigitalHumanError(404, "avatar_item_missing", "有形象已不可用，请刷新形象库。")

        now = time.time()
        with SessionLocal() as db:
            for asset_id in unique_ids:
                row = (
                    db.execute(
                        select(DigitalHumanAvatarSetting).where(
                            DigitalHumanAvatarSetting.user_id == user_id,
                            DigitalHumanAvatarSetting.asset_id == asset_id,
                        )
                    )
                    .scalars()
                    .first()
                )
                if row is None:
                    db.add(
                        DigitalHumanAvatarSetting(
                            user_id=user_id,
                            asset_id=asset_id,
                            deleted_at=now,
                        )
                    )
                elif row.deleted_at is None:
                    row.deleted_at = now
                    row.updated_at = now
            db.commit()
        return len(unique_ids)

    def upload_library_asset(
        self,
        *,
        user_id: int,
        kind: str,
        filename: str,
        raw: bytes,
        name: str,
        authorized: bool,
        ref_text: str = "",
        description: str = "",
        gender: str = "",
        default_voice_id: str = "",
        green_screen: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if not authorized:
            raise DigitalHumanError(422, "asset_permission_required", "请确认你有权使用该形象或声音。")
        suffix = Path(filename or "").suffix.lower()
        allowed_ext = _AVATAR_EXTENSIONS if kind == "avatars" else _VOICE_EXTENSIONS
        if suffix not in allowed_ext or (kind == "voices" and not ref_text.strip()):
            raise DigitalHumanError(422, "invalid_avatar_asset", "请选择受支持的素材格式，音色样本需填写录音原文。")
        if not raw or len(raw) > MAX_UPLOAD_BYTES:
            raise DigitalHumanError(413, "file_too_large", "素材必须小于 20 MiB。")
        clean_name = (name or "").strip()[:80]
        if not clean_name:
            raise DigitalHumanError(422, "invalid_avatar_asset", "请输入素材名称。")

        fields: Dict[str, str] = {"name": clean_name}
        avatar_cfg: Optional[Dict[str, Any]] = None
        if kind == "avatars":
            fields["animate_image"] = "false"
            avatar_cfg = {
                "name": clean_name,
                "gender": (gender or "").strip()[:10],
                "description": (description or "").strip()[:240],
                "default_voice_id": (default_voice_id or "").strip(),
                "green_screen": bool(green_screen) if green_screen is not None else ("绿幕" in clean_name),
            }
        else:
            fields.update(source_type="cloned", ref_text=ref_text.strip()[:1000])

        with AvatarStudioClient() as studio:
            if avatar_cfg and avatar_cfg["default_voice_id"]:
                self._find_library_item(studio, user_id, "voices", avatar_cfg["default_voice_id"])
            result = studio.request(
                f"{kind}/upload",
                "POST",
                data=fields,
                files={"file": (f"source{suffix}", raw)},
            ).json()

        asset_id = str(result["id"])
        with SessionLocal() as db:
            db.add(DigitalHumanAsset(user_id=user_id, kind=kind, asset_id=asset_id))
            if avatar_cfg:
                db.add(
                    DigitalHumanAvatarSetting(
                        user_id=user_id,
                        asset_id=asset_id,
                        config_json=json.dumps(avatar_cfg, ensure_ascii=False),
                    )
                )
            db.commit()
        return pick_fields(result, ("id", "name"))

    def fetch_library_media(
        self, user_id: int, kind: str, item_id: str, media: str = "preview"
    ) -> Tuple[bytes, str]:
        with AvatarStudioClient() as studio:
            item = self._find_library_item(studio, user_id, kind, item_id)
            if kind == "avatars" and media == "video":
                if item.get("media_type") != "video":
                    raise DigitalHumanError(404, "avatar_video_missing", "这个数字人形象使用照片素材。")
                upstream = f"avatars/{item_id}/video"
            elif kind == "avatars":
                upstream = f"avatars/{item_id}/preview"
            else:
                upstream = f"voices/{item_id}/audio"
            resp = studio.request(upstream)
            return resp.content, resp.headers.get("content-type") or "application/octet-stream"

    def synthesize_voice_preview(
        self, user_id: int, voice_id: str, text: str, speech_rate: float = 1.0
    ) -> bytes:
        if voice_id in EDGE_VOICES:
            return edge_audio((text or "你好，欢迎试听这段课件讲解。").strip()[:300], voice_id, speech_rate)
        with AvatarStudioClient() as studio:
            voice = self._find_library_item(studio, user_id, "voices", voice_id)
            tts_model = resolve_voice_tts_model(studio, voice)
            resp = studio.request(
                "voices/preview",
                "POST",
                json={
                    "voice_id": voice_id,
                    "text": (text or "你好，欢迎试听这段数字人讲解。").strip()[:300],
                    "speech_rate": max(0.7, min(1.3, float(speech_rate or 1.0))),
                    "tts_model_id": tts_model,
                },
            )
            return resp.content

    # ------------------------------------------------------------------
    # PPT Source Discovery (LandPPT Projects + Banana Slides Projects)
    # ------------------------------------------------------------------

    def list_ppt_sources(self, user_id: int) -> Dict[str, List[Dict[str, Any]]]:
        with SessionLocal() as db:
            vectors = db.execute(
                select(Project.project_id, Project.title, Project.topic, Project.updated_at, func.count(SlideData.id))
                .join(SlideData, SlideData.project_id == Project.project_id)
                .where(Project.user_id == user_id)
                .group_by(Project.project_id, Project.title, Project.topic, Project.updated_at)
                .order_by(Project.updated_at.desc())
            )
            # Once materialized, the editable project is the canonical source. Keep
            # the original accessible by ID for saved jobs and older studio links.
            converted = select(Project.project_id).where(
                Project.user_id == user_id,
                Project.project_metadata["source_kind"].as_string() == "banana",
                Project.project_metadata["source_id"].as_string() == BananaProject.id,
            ).exists()
            images = db.execute(
                select(BananaProject.id, BananaProject.title, BananaProject.updated_at, func.count(BananaPage.id))
                .join(BananaPage, BananaPage.project_id == BananaProject.id)
                .where(BananaProject.user_id == user_id, BananaPage.current_image_path != "", ~converted)
                .group_by(BananaProject.id, BananaProject.title, BananaProject.updated_at)
                .order_by(BananaProject.updated_at.desc())
            )
            return {
                "landppt": [
                    dict(source_type="landppt", id=key, title=title or topic or "未命名课件",
                         slide_count=count, updated_at=updated)
                    for key, title, topic, updated, count in vectors
                ],
                "banana": [
                    dict(source_type="banana", id=key, title=title or "未命名图像课件",
                         slide_count=count, updated_at=updated)
                    for key, title, updated, count in images
                ],
            }

    def get_source_slides(self, user_id: int, source_type: str, project_id: str) -> Dict[str, Any]:
        with SessionLocal() as db:
            if source_type == "landppt":
                proj = (
                    db.execute(
                        select(Project)
                        .options(selectinload(Project.slides).defer(SlideData.html_content))
                        .where(Project.project_id == project_id, Project.user_id == user_id)
                    )
                    .scalars()
                    .first()
                )
                if not proj:
                    raise DigitalHumanError(404, "project_missing", "该课件不存在或你没有访问权限")
                scripts = (
                    db.execute(
                        select(SpeechScript)
                        .where(SpeechScript.project_id == project_id)
                        .order_by((SpeechScript.language == "zh").desc(), SpeechScript.updated_at.desc(), SpeechScript.id.desc())
                    )
                    .scalars()
                    .all()
                )
                script_map: Dict[int, str] = {}
                for sc in scripts:
                    if sc.slide_index not in script_map:
                        script_map[sc.slide_index] = sc.script_content.strip()

                ordered = sorted(proj.slides or [], key=lambda s: s.slide_index)
                slides = []
                for idx, sl in enumerate(ordered):
                    slides.append(
                        {
                            "slide_index": sl.slide_index,
                            "slide_id": sl.slide_id,
                            "title": sl.title or f"第 {idx + 1} 页",
                            "script": script_map.get(sl.slide_index, ""),
                            "waypoints": (sl.slide_metadata or {}).get("pointer_waypoints"),
                        }
                    )
                return {"title": proj.title or proj.topic or "PPT 讲解", "slides": slides, "version": int(proj.version or 1)}

            if source_type == "banana":
                proj = (
                    db.execute(
                        select(BananaProject)
                        .options(selectinload(BananaProject.pages))
                        .where(BananaProject.id == project_id, BananaProject.user_id == user_id)
                    )
                    .scalars()
                    .first()
                )
                if not proj:
                    raise DigitalHumanError(404, "project_missing", "该图像课件不存在或你没有访问权限")
                slides = []
                for idx, pg in enumerate(proj.pages or []):
                    if not pg.current_image_path:
                        continue
                    default_script = (pg.description_text or "").strip() or "。".join(pg.get_outline_points())
                    slides.append(
                        {
                            "slide_index": idx,
                            "slide_id": pg.id,
                            "title": pg.title or f"第 {idx + 1} 页",
                            "script": default_script,
                            "image_url": pg.image_url(proj.id),
                        }
                    )
                return {"title": proj.title or "图像 PPT 讲解", "slides": slides}

        raise DigitalHumanError(400, "invalid_source", "不支持的来源类型")

    # ------------------------------------------------------------------
    # Video Job Creation, Execution, Retry & Cancel
    # ------------------------------------------------------------------

    def list_jobs(self, user_id: int, limit: int = 30) -> List[Dict[str, Any]]:
        with SessionLocal() as db:
            jobs = (
                db.execute(
                    select(DigitalHumanJob)
                    .where(DigitalHumanJob.user_id == user_id)
                    .order_by(DigitalHumanJob.created_at.desc())
                    .limit(max(1, min(100, limit)))
                )
                .scalars()
                .all()
            )
            with self._lock:
                active = set(self._active_jobs)
            out = []
            changed = False
            for j in jobs:
                if j.status in ("queued", "running") and j.id not in active:
                    j.status = "failed"
                    j.error_message = "服务重启中断了视频生成任务，点击「重试」可继续完成未生成的页面。"
                    changed = True
                out.append(j.to_dict())
            if changed:
                db.commit()
            return out

    def get_job(self, user_id: int, job_id: str) -> Dict[str, Any]:
        with SessionLocal() as db:
            job = (
                db.execute(
                    select(DigitalHumanJob).where(
                        DigitalHumanJob.id == job_id,
                        DigitalHumanJob.user_id == user_id,
                    )
                )
                .scalars()
                .first()
            )
            if not job:
                raise DigitalHumanError(404, "job_missing", "找不到该视频任务")
            with self._lock:
                running = job.id in self._active_jobs
            if job.status in ("queued", "running") and not running:
                job.status = "failed"
                job.error_message = "服务重启中断了视频生成任务，点击「重试」可继续完成未生成的页面。"
                db.commit()
            result = job.to_dict()
            for page, stored in zip(result["pages"], job.get_pages()):
                page.update({key: stored.get(key) for key in ("slide_id", "script", "waypoints")})
            return result

    def create_job(self, user_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        check_ffmpeg_tools()
        source_type = str(payload.get("source_type") or "custom").strip().lower()
        if source_type not in {"landppt", "banana", "custom"}:
            raise DigitalHumanError(400, "invalid_source", "不支持的来源类型")

        raw_pages = payload.get("pages") or []
        if not isinstance(raw_pages, list) or not raw_pages:
            raise DigitalHumanError(422, "empty_pages", "请至少选择或填写 1 段讲解文案。")

        source_project_id = str(payload.get("source_project_id") or "").strip() or None
        if source_type == "custom":
            source_project_id = None
        elif not source_project_id:
            raise DigitalHumanError(422, "missing_source", "请先选择课件。")
        else:
            source = self.get_source_slides(user_id, source_type, source_project_id)
            if source_type == "landppt" and payload.get("version") is not None and payload["version"] != source["version"]:
                raise DigitalHumanError(409, "stale_version", "原课件已更新，请载入当前课件并核对选页。")
            by_id = {row["slide_id"]: row for row in source["slides"]}
            by_index = {row["slide_index"]: row for row in source["slides"]}
            for item in raw_pages:
                key, index = item.get("slide_id"), item.get("slide_index")
                match = by_id.get(key) if key else by_index.get(index)
                if match is None or (index is not None and match["slide_index"] != index):
                    raise DigitalHumanError(409, "stale_slide", "课件页面已调整或移除，请重新载入并检查选页。")
                item.update(slide_id=match["slide_id"], slide_index=match["slide_index"])
                if item.get("waypoints") is None:
                    item["waypoints"] = match.get("waypoints")

        pages_spec: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw_pages, start=1):
            script = str(item.get("script") or "").strip()
            if not script:
                raise DigitalHumanError(422, "video_missing_notes", f"第 {idx} 段缺少讲解文案，请先填写。")
            pages_spec.append(
                {
                    "position": idx,
                    "slide_index": item.get("slide_index"),
                    "slide_id": item.get("slide_id") or f"p-{idx}",
                    "title": str(item.get("title") or f"片段 {idx}").strip()[:200],
                    "script": script[:4000],
                    "waypoints": item.get("waypoints") if isinstance(item.get("waypoints"), list) else None,
                    "status": "queued",
                    "detail": None,
                    "duration": None,
                    "remote_id": None,
                    "attempt": 0,
                }
            )

        presenter_mode = "fast_2d" if payload.get("presenter_mode") == "fast_2d" else "realtime_dh"
        fast_2d_avatar = str(payload.get("fast_2d_avatar") or "girl").strip()
        if fast_2d_avatar not in FAST_2D_AVATARS:
            fast_2d_avatar = "girl"

        avatar_id = str(payload.get("avatar_id") or "").strip()
        voice_id = str(payload.get("voice_id") or "").strip()
        edge_fallback = payload.get("edge_fallback") if presenter_mode == "fast_2d" else None
        if edge_fallback and edge_fallback not in EDGE_VOICES:
            raise DigitalHumanError(422, "invalid_edge_voice", "请选择可用的备用音色。")
        if presenter_mode == "fast_2d":
            avatar_id = f"fast2d:{fast_2d_avatar}"
        if voice_id in EDGE_VOICES:
            if presenter_mode != "fast_2d":
                raise DigitalHumanError(422, "invalid_voice_track", "在线配音仅适用于轻量 2D 讲师。")
            tts_model = "edge_tts"
            edge_fallback = None
        else:
            try:
                with AvatarStudioClient() as studio:
                    if presenter_mode != "fast_2d":
                        self._find_library_item(studio, user_id, "avatars", avatar_id)
                    voice = self._find_library_item(studio, user_id, "voices", voice_id)
                    tts_model = resolve_voice_tts_model(studio, voice)
            except DigitalHumanError as exc:
                if not edge_fallback or exc.status_code < 500:
                    raise
                voice_id, tts_model = edge_fallback, "edge_tts"

        options = {
            "presenter_mode": presenter_mode,
            "source_version": source.get("version") if source_type == "landppt" else None,
            "edge_fallback": edge_fallback,
            "fast_2d_avatar": fast_2d_avatar,
            "background": "green" if payload.get("background") == "green" else "original",
            "speech_rate": max(0.7, min(1.3, float(payload.get("speech_rate") or 1.0))),
            "subtitles": bool(payload.get("subtitles", True)),
            "pointer_enabled": bool(payload.get("pointer_enabled", presenter_mode == "fast_2d")),
            "pointer_shape": str(payload.get("pointer_shape") or "hand").strip(),
            "pointer_color": str(payload.get("pointer_color") or "auto").strip(),
        }
        title = str(payload.get("title") or "数字人讲解视频").strip()[:200]

        job = DigitalHumanJob(
            id=uuid.uuid4().hex,
            user_id=user_id,
            source_type=source_type,
            source_project_id=source_project_id,
            title=title,
            status="queued",
            avatar_id=avatar_id,
            voice_id=voice_id,
            tts_model_id=tts_model,
            options_json=json.dumps(options, ensure_ascii=False),
            pages_json=json.dumps(pages_spec, ensure_ascii=False),
            finished_count=0,
            total_count=len(pages_spec),
        )
        job_id = job.id
        folder = _job_dir(user_id, job_id)
        try:
            if source_type != "custom":
                capture_sources(user_id, source_type, source_project_id, pages_spec, folder)
                if source_type == "landppt":
                    with SessionLocal() as db:
                        current = db.scalar(select(Project.version).where(
                            Project.user_id == user_id, Project.project_id == source_project_id))
                    if current != options["source_version"]:
                        raise DigitalHumanError(409, "stale_version", "截取页面时课件已更新，请载入当前课件后重试。")
            with self._lock, SessionLocal() as db:
                db.add(job)
                db.flush()
                result = job.to_dict()
                db.commit()
                self._enqueue_job(job_id, presenter_mode)
        except Exception:
            # A failed preflight must not leave the author's page copies on disk.
            with SessionLocal() as db:
                if not db.get(DigitalHumanJob, job_id):
                    shutil.rmtree(folder, ignore_errors=True)
            raise
        return result

    def retry_job(self, user_id: int, job_id: str) -> Dict[str, Any]:
        check_ffmpeg_tools()
        with SessionLocal() as db:
            job = (
                db.execute(
                    select(DigitalHumanJob).where(
                        DigitalHumanJob.id == job_id,
                        DigitalHumanJob.user_id == user_id,
                    )
                )
                .scalars()
                .first()
            )
            if not job:
                raise DigitalHumanError(404, "job_missing", "找不到该视频任务")
            with self._lock:
                if job.id in self._active_jobs:
                    return job.to_dict()
            pages = job.get_pages()
            for p in pages:
                if p.get("status") != "completed":
                    p["status"] = "queued"
                    p["detail"] = None
                    p["attempt"] = int(p.get("attempt") or 0) + 1
            job.pages_json = json.dumps(pages, ensure_ascii=False)
            job.status = "queued"
            job.error_message = None
            job.cancel_requested = False
            job.updated_at = time.time()
            with self._lock:
                if job_id in self._active_jobs:
                    db.rollback()
                    return job.to_dict()
                db.commit()
                result = job.to_dict()
                self._enqueue_job(job_id, job.get_options().get("presenter_mode"))
        return result

    def cancel_job(self, user_id: int, job_id: str) -> Dict[str, Any]:
        with SessionLocal() as db:
            job = (
                db.execute(
                    select(DigitalHumanJob).where(
                        DigitalHumanJob.id == job_id,
                        DigitalHumanJob.user_id == user_id,
                    )
                )
                .scalars()
                .first()
            )
            if not job:
                raise DigitalHumanError(404, "job_missing", "找不到该视频任务")
            job.cancel_requested = True
            with self._lock:
                running = job.id in self._active_jobs
            if not running and job.status in ("queued", "running"):
                job.status = "cancelled"
            job.updated_at = time.time()
            db.commit()
            return job.to_dict()

    def delete_job(self, user_id: int, job_id: str) -> None:
        with self._lock:
            if job_id in self._active_jobs:
                raise DigitalHumanError(409, "job_running", "任务正在运行中，请先取消后再删除。")
        with SessionLocal() as db:
            job = (
                db.execute(
                    select(DigitalHumanJob).where(
                        DigitalHumanJob.id == job_id,
                        DigitalHumanJob.user_id == user_id,
                    )
                )
                .scalars()
                .first()
            )
            if not job:
                raise DigitalHumanError(404, "job_missing", "找不到该视频任务")
            db.delete(job)
            db.commit()
        folder = _storage_root() / str(user_id) / job_id
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)

    def resolve_job_video(self, user_id: int, job_id: str, position: Optional[int] = None) -> Tuple[Path, str]:
        with SessionLocal() as db:
            job = (
                db.execute(
                    select(DigitalHumanJob).where(
                        DigitalHumanJob.id == job_id,
                        DigitalHumanJob.user_id == user_id,
                    )
                )
                .scalars()
                .first()
            )
            if not job:
                raise DigitalHumanError(404, "job_missing", "找不到该视频任务")
            title = job.title

        folder = _job_dir(user_id, job_id)
        safe_title = re.sub(r'[\\/:*?"<>|]+', "_", title).strip() or "digital_human"
        if position is not None:
            path = folder / f"page-{position:02d}.mp4"
            if not path.is_file():
                raise DigitalHumanError(404, "page_video_missing", "该页片段尚未生成")
            return path, f"{safe_title}-第{position}页.mp4"

        path = folder / "final.mp4"
        if not path.is_file():
            raise DigitalHumanError(404, "video_missing", "成片尚未生成完成")
        return path, f"{safe_title}-数字人讲解.mp4"

    # ------------------------------------------------------------------
    # Background Worker
    # ------------------------------------------------------------------

    def _enqueue_job(self, job_id: str, presenter_mode: str | None = None) -> None:
        with self._lock:
            if job_id in self._active_jobs:
                return
            self._active_jobs.add(job_id)
        pool = self._fast_queue if presenter_mode == "fast_2d" else self._pool
        try:
            pool.submit(self._run_job, job_id)
        except Exception:
            with self._lock:
                self._active_jobs.discard(job_id)
            raise

    def preview_page(self, user_id: int, kind: str, project_id: str, slide_id: str) -> bytes:
        media, _ = source_page(user_id, kind, project_id, slide_id)
        return render_html_slide_to_png(media) if isinstance(media, str) else media

    def locate_pointer(self, user_id: int, kind: str, project_id: str, slide_id: str, script: str) -> list[dict]:
        media, info = source_page(user_id, kind, project_id, slide_id)
        regions = info.get("ocr_regions")
        if not regions:
            png = render_html_slide_to_png(media) if isinstance(media, str) else media
            regions = get_regions(png)
        return match_narration(script, regions)

    @staticmethod
    def _prepare_frame(user_id, source_type, source_project_id, page, folder, options):
        image = job_frame(user_id, source_type, source_project_id, page, folder)
        if image and options.get("pointer_enabled") and page.get("waypoints") is None:
            try:
                boxes = folder / f"slide-{page['position']:02d}.json"
                stored = json.loads(boxes.read_text(encoding="utf-8")) if boxes.is_file() else None
                page["waypoints"] = match_narration(page["script"], get_regions(image, stored))
            except Exception as exc:
                logger.warning("Unable to locate pointer targets (%s)", type(exc).__name__)
                page["waypoints"] = []
            if not page["waypoints"]:
                page["pointer_warning"] = "未匹配到对应文字，本页不显示指针，可手工标点后重新生成。"
        return image

    def _render_fast_page(self, page, folder, user_id, source_type, source_project_id, options, settings):
        """Each worker owns a page copy and unique file names. Only the coordinator writes job state."""
        pos = int(page["position"])
        image = self._prepare_frame(user_id, source_type, source_project_id, page, folder, options)
        audio = folder / f"audio-{pos:02d}.wav"
        if not audio.is_file():
            voice_id = settings["voice_id"]
            if voice_id in EDGE_VOICES:
                voice = edge_audio(page["script"], voice_id, settings["speech_rate"])
            else:
                try:
                    with AvatarStudioClient() as studio:
                        voice = studio.request("voices/preview", "POST", json={
                            "voice_id": voice_id, "text": page["script"],
                            "speech_rate": settings["speech_rate"], "tts_model_id": settings["tts_model_id"],
                        }).content
                except DigitalHumanError as exc:
                    if not options.get("edge_fallback") or exc.status_code < 500:
                        raise
                    voice_id = options["edge_fallback"]
                    voice = edge_audio(page["script"], voice_id, settings["speech_rate"])
            page["rendered_voice_id"] = voice_id
            temporary = audio.with_suffix(".pending.wav")
            temporary.write_bytes(voice)
            # Reject broken responses before caching them across retries.
            from .fast_2d import probe_audio_duration
            probe_audio_duration(temporary)
            temporary.replace(audio)
        duration = compose_fast_2d_page(
            folder, image, audio, folder / f"page-{pos:02d}.mp4", page["script"],
            avatar_key=str(options.get("fast_2d_avatar") or "girl"),
            captions=bool(options.get("subtitles", True)),
            pointer_enabled=bool(options.get("pointer_enabled", True)),
            pointer_shape=str(options.get("pointer_shape") or "hand"),
            pointer_color=str(options.get("pointer_color") or "auto"),
            pointer_waypoints=page.get("waypoints"),
        )
        details = []
        if options.get("edge_fallback") and page.get("rendered_voice_id") == options["edge_fallback"]:
            details.append("已使用备用在线配音。")
        if page.get("pointer_warning"):
            details.append(page["pointer_warning"])
        page.update(status="completed", duration=round(duration, 2), detail="".join(details) or None)
        return page

    def _render_fast_pages(self, job_id, pages, folder, sync, *context) -> bool:
        """Keep at most three pages in flight and stop issuing work when a cancellation arrives."""
        pending = iter(page for page in pages if page.get("status") != "completed"
                       or not (folder / f"page-{int(page['position']):02d}.mp4").is_file())
        active = {}
        cancelled = sync()
        while True:
            while not cancelled and len(active) < 3:
                page = next(pending, None)
                if page is None:
                    break
                page.update(status="rendering", detail="正在合成配音、讲师与课件画面…")
                active[self._fast_pages.submit(self._render_fast_page, dict(page), folder, *context)] = page
            if not active:
                break
            cancelled = sync() or cancelled
            done, _ = wait(active, return_when=FIRST_COMPLETED)
            for task in done:
                page = active.pop(task)
                try:
                    page.update(task.result())
                except Exception as exc:
                    logger.warning("2D page %s failed for job %s (%s)", page["position"], job_id, type(exc).__name__)
                    page.update(status="failed", detail=exc.message if isinstance(exc, DigitalHumanError)
                                else "本页合成失败，请检查画面和配音后重试。")
            cancelled = sync() or cancelled
        if cancelled:
            for page in pages:
                if page["status"] == "queued":
                    page.update(status="cancelled", detail=None)
            sync(extra_status="cancelled", error_msg="任务已取消，继续时将复用已完成页面。")
        return cancelled

    def _run_job(self, job_id: str) -> None:
        try:
            with SessionLocal() as db:
                job = db.get(DigitalHumanJob, job_id)
                if not job:
                    return
                user_id = job.user_id
                source_type = job.source_type
                source_project_id = job.source_project_id
                title = job.title
                options = job.get_options()
                pages = job.get_pages()
                submit_settings = {
                    "avatar_id": job.avatar_id,
                    "voice_id": job.voice_id,
                    "tts_model_id": job.tts_model_id,
                    "speech_rate": options.get("speech_rate", 1.0),
                }
                job.status = "running"
                job.updated_at = time.time()
                db.commit()

            folder = _job_dir(user_id, job_id)

            def _sync_pages(extra_status: Optional[str] = None, error_msg: Optional[str] = None) -> bool:
                """Persist page progress and return True if cancellation was requested."""
                with SessionLocal() as db:
                    j = db.get(DigitalHumanJob, job_id)
                    if not j:
                        return True
                    j.pages_json = json.dumps(pages, ensure_ascii=False)
                    j.finished_count = sum(1 for p in pages if p.get("status") == "completed")
                    if extra_status:
                        j.status = extra_status
                    if error_msg is not None:
                        j.error_message = error_msg
                    j.updated_at = time.time()
                    db.commit()
                    return bool(j.cancel_requested)

            if options.get("presenter_mode") == "fast_2d":
                if self._render_fast_pages(job_id, pages, folder, _sync_pages, user_id, source_type,
                                           source_project_id, options, submit_settings):
                    return
            else:
                with AvatarStudioClient() as studio:
                    for page in pages:
                        pos = int(page["position"])
                        seg_path = folder / f"page-{pos:02d}.mp4"
                        if page.get("status") == "completed" and seg_path.is_file():
                            continue
                        if _sync_pages():
                            _sync_pages(extra_status="cancelled", error_msg="任务已取消")
                            return
                        try:
                            slide_png = self._prepare_frame(user_id, source_type, source_project_id, page, folder, options)
                            raw_presenter = folder / f"presenter-{pos:02d}.mp4"
                            remote_id = page.get("remote_id")
                            remote_title = f"LP-{job_id[:8]}-{pos}-{page.get('attempt', 0)}"

                            if not remote_id:
                                page["status"] = "submitting"
                                page["detail"] = None
                                if _sync_pages():
                                    _sync_pages(extra_status="cancelled", error_msg="任务已取消")
                                    return
                                remote_id = studio.submit_video(remote_title, page["script"], submit_settings)
                                page["remote_id"] = remote_id

                            page["status"] = "rendering"
                            page["detail"] = "正在生成讲师口播画面…"
                            _sync_pages()

                            deadline = time.monotonic() + 600
                            while True:
                                if _sync_pages():
                                    _sync_pages(extra_status="cancelled", error_msg="任务已取消")
                                    return
                                remote = studio.get_json(f"videos/jobs/{remote_id}")
                                if remote.get("status") == "completed":
                                    break
                                if remote.get("status") == "failed":
                                    err_txt = str(remote.get("error") or "")
                                    if "out of memory" in err_txt.lower():
                                        raise DigitalHumanError(502, "video_model_memory", "真人讲解服务繁忙，请稍后重试。")
                                    raise DigitalHumanError(502, "video_model_failed", "口播生成未完成，请检查形象和音色后重试。")
                                if time.monotonic() >= deadline:
                                    raise DigitalHumanError(504, "video_model_timeout", "数字人服务渲染超时，可点击重试继续查询")
                                time.sleep(2)

                            if not raw_presenter.is_file():
                                studio.download_video(remote_id, raw_presenter)

                            page["detail"] = "正在合成课件、指针与字幕…"
                            _sync_pages()
                            duration = compose_page(
                                folder,
                                slide_png,
                                raw_presenter,
                                seg_path,
                                page["script"],
                                keyed=options.get("background") == "green",
                                captions=bool(options.get("subtitles", True)),
                                pointer_enabled=bool(options.get("pointer_enabled", False)),
                                pointer_shape=str(options.get("pointer_shape") or "hand"),
                                pointer_color=str(options.get("pointer_color") or "auto"),
                                pointer_waypoints=page.get("waypoints"),
                            )
                            page["status"] = "completed"
                            page["duration"] = round(duration, 2)
                            page["detail"] = page.get("pointer_warning")
                            _sync_pages()
                        except Exception as exc:
                            logger.warning("Digital human page %s failed for job %s: %s", pos, job_id, exc)
                            page["status"] = "failed"
                            page["detail"] = exc.message if isinstance(exc, DigitalHumanError) else "本页合成失败，请稍后重试。"
                            if isinstance(exc, DigitalHumanError) and exc.code in {
                                "video_model_failed",
                                "video_model_memory",
                                "avatar_item_missing",
                            }:
                                page["remote_id"] = None
                            _sync_pages()

            if _sync_pages():
                _sync_pages(extra_status="cancelled", error_msg="任务已取消")
                return
            failures = sum(1 for p in pages if p.get("status") != "completed")
            if failures == 0:
                segments = [folder / f"page-{int(p['position']):02d}.mp4" for p in pages]
                final_mp4 = folder / "final.mp4"
                pending_mp4 = folder / "final.pending.mp4"
                if len(segments) == 1:
                    shutil.copy2(segments[0], pending_mp4)
                else:
                    join_pages(folder, segments, pending_mp4)
                if _sync_pages():
                    _sync_pages(extra_status="cancelled", error_msg="任务已取消")
                    return
                pending_mp4.replace(final_mp4)

                safe_title = re.sub(r'[\\/:*?"<>|]+', "_", title).strip() or "digital_human"
                with SessionLocal() as db:
                    j = db.get(DigitalHumanJob, job_id)
                    if j:
                        j.pages_json = json.dumps(pages, ensure_ascii=False)
                        j.finished_count = len(pages)
                        j.status = "completed"
                        j.output_filename = f"{safe_title}-数字人讲解.mp4"
                        j.output_path = str(final_mp4)
                        j.error_message = None
                        j.updated_at = time.time()
                        db.commit()
            else:
                finished = sum(1 for p in pages if p.get("status") == "completed")
                _sync_pages(
                    extra_status="partial" if finished > 0 else "failed",
                    error_msg=f"有 {failures} 页未完成，点击「重试」可只重跑失败页（已完成片段自动复用）。",
                )
        except Exception as exc:
            logger.exception("Digital human worker crashed for job %s", job_id)
            with SessionLocal() as db:
                j = db.get(DigitalHumanJob, job_id)
                if j:
                    j.status = "failed"
                    j.error_message = exc.message if isinstance(exc, DigitalHumanError) else "视频任务异常中断，可以重试未完成的页面。"
                    j.updated_at = time.time()
                    db.commit()
        finally:
            with self._lock:
                self._active_jobs.discard(job_id)


digital_human_service = DigitalHumanService()
