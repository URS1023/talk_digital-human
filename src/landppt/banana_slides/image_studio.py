"""Account-scoped image studio. Only an explicit submission can start inference."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import JSON, Float, ForeignKey, String, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

from ..database.database import AsyncSessionLocal
from ..database.models import Artifact, Base
from ..services.db_config_service import get_db_config_service
from .gpt_image_client import (
    GPTImageClient, GPTImageClientError, GPTImageRuntimeConfig, compute_dynamic_size,
    resolve_gpt_image_config, resolve_target_sizes, save_gallery_image,
)
from .presets import BUILTIN_STYLE_PRESETS, get_style_preset
from .service import _storage_root

logger = logging.getLogger(__name__)
MAX_FILE = 12 * 1024 * 1024
MAX_TOTAL = 24 * 1024 * 1024
MAX_BATCHES = 20
MAX_STORAGE = 256 * 1024 * 1024
MIME_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


class StudioOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    request_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    prompt: str = Field(min_length=1, max_length=3000)
    negative_prompt: str = Field(default="", max_length=1000)
    aspect_ratio: Literal["16:9", "9:16", "3:4", "4:3", "1:1"] = "16:9"
    resolution: Literal["1K", "2K"] = "2K"
    count: int = Field(default=1, ge=1, le=4)
    style: str = Field(default="", max_length=60)

    @field_validator("style")
    @classmethod
    def known_style(cls, value):
        if value and not get_style_preset(value):
            raise ValueError("请选择已有风格")
        return value

    def description(self) -> str:
        parts = [self.prompt, f"画幅 {self.aspect_ratio}，目标分辨率 {self.resolution}"]
        if self.style:
            parts.append(get_style_preset(self.style)["prompt"])
        if self.negative_prompt:
            parts.append("请避免出现以下内容：" + self.negative_prompt)
        return "\n\n".join(parts)


class StudioJob(Base):
    """History metadata lives in the application database. Reference files never enter history."""

    __tablename__ = "banana_image_studio_jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # One active batch per owner, including requests handled by different workers.
    active_user: Mapped[int | None] = mapped_column(unique=True)
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    fingerprint: Mapped[str] = mapped_column(String(64))
    options: Mapped[dict] = mapped_column(JSON)
    results: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time)

    def public(self, gallery: set[str] | None = None) -> dict:
        items = []
        for row in self.results:
            item = {k: v for k, v in row.items() if k != "sha256"}
            if "error" not in item and gallery is not None:
                saved = next((key for key in _gallery_keys(self.user_id, row) if key in gallery), "")
                item["image_id"] = saved
            items.append(item)
        return {
            "id": self.id, "created_at": self.created_at, "options": self.options,
            "running": self.active_user is not None, "results": items, "stopping": self.cancel_requested,
        }


@dataclass(frozen=True)
class StudioEngine:
    config: GPTImageRuntimeConfig | None = None
    shared_provider: str = ""
    unavailable: str = ""

    @property
    def references(self):
        return bool(self.config and not self.config.is_dalle3 and not self.unavailable)

    def public(self):
        return {
            "configured": not self.unavailable, "reason": self.unavailable,
            "references": self.references, "auto_gallery": bool(self.shared_provider),
            "styles": [{"id": s["id"], "name": s["name"], "color": s["color"],
                        "accent": s["accent"]} for s in BUILTIN_STYLE_PRESETS],
        }

    async def generate(self, options: StudioOptions, references: list[Image.Image]) -> tuple[bytes, str]:
        if self.config:
            data, _ = await GPTImageClient(self.config).generate_slide_image(
                prompt=options.description(), aspect_ratio=options.aspect_ratio,
                resolution=options.resolution, ref_images=references or None,
                fallback_to_generation_on_edit_unsupported=False,
            )
            return data, ""
        # Preserve text-to-image on sites whose default is a legacy gallery provider.
        # Its normal generation path already writes through the account's gallery quota.
        from ..services.image.image_service import get_image_service
        from ..services.image.models import ImageGenerationRequest, ImageProvider

        if not self.shared_provider or references:
            raise ValueError("当前绘图服务不支持该操作")
        size = (resolve_target_sizes("dall-e-3", options.aspect_ratio)[0] if self.shared_provider == "dalle"
                else compute_dynamic_size(options.aspect_ratio, options.resolution))
        width, height = map(int, size.split("x"))
        result = await get_image_service().generate_image(ImageGenerationRequest(
            prompt=options.description(), negative_prompt=options.negative_prompt or None,
            width=width, height=height, provider=ImageProvider(self.shared_provider),
        ))
        if not result.success or not result.image_info or not result.image_info.local_path:
            raise GPTImageClientError("未生成图片")
        return await asyncio.to_thread(Path(result.image_info.local_path).read_bytes), result.image_info.image_id


async def resolve_engine(*, prepare: bool = False) -> StudioEngine:
    settings = await get_db_config_service().get_config_by_category("image_service", user_id=None)
    if not settings.get("enable_image_service") or not settings.get("enable_ai_generation"):
        return StudioEngine(unavailable="图片生成尚未启用，请联系管理员。")
    provider = settings.get("default_ai_image_provider")
    if provider == "openai_image":
        config = await resolve_gpt_image_config(None)
        if config.is_configured:
            return StudioEngine(config=config)
    elif provider in {"dalle", "gemini", "siliconflow", "stable_diffusion", "pollinations"}:
        from ..services.image.config.image_config import ImageServiceConfig
        from ..services.image.image_service import get_image_service

        config = ImageServiceConfig()
        await config.load_config_from_db_async(None)
        if config.is_provider_configured(provider):
            if prepare:
                await get_image_service().reload_providers_for_user(None)
            return StudioEngine(shared_provider=provider)
    return StudioEngine(unavailable="绘图服务尚未配置完成，请联系管理员。")


def _reference(raw: bytes, mime: str) -> Image.Image:
    try:
        with Image.open(BytesIO(raw), formats=list(MIME_TYPES.values())) as source:
            if MIME_TYPES.get(mime) != source.format or getattr(source, "is_animated", False):
                raise ValueError
            if source.width * source.height > 25_000_000 or max(source.size) > 16000:
                raise HTTPException(422, "参考图尺寸过大，请使用 2500 万像素以内的图片")
            source.draft("RGB", (2048, 2048))
            source.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            with ImageOps.exif_transpose(source) as upright:
                return upright.convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "参考图无法读取，请使用静态 JPG、PNG 或 WebP 图片") from exc


def _prepare_directory(uid: int) -> None:
    root = _storage_root() / "_image_studio" / str(uid)
    if root.resolve() != root:
        raise HTTPException(503, "生成结果存储目录不可用，请联系管理员")
    root.mkdir(parents=True, exist_ok=True)


def _path(uid: int, job_id: str, index: int) -> Path:
    # Only database IDs and validated result indices are used in local paths.
    base = _storage_root()
    root = base / "_image_studio" / str(uid)
    target = root / f"{job_id}-{index}.webp"
    if target.resolve() != target or not target.is_relative_to(root):
        raise HTTPException(404, "没有找到这张图片")
    return target


def _store(raw: bytes, path: Path) -> dict:
    with Image.open(BytesIO(raw), formats=list(MIME_TYPES.values())) as im:
        if im.width * im.height > 16_000_000 or max(im.size) > 8192 or getattr(im, "is_animated", False):
            raise ValueError("生成图片尺寸异常")
        output = BytesIO()
        with im.convert("RGBA") as rgba:
            rgba.save(output, "WEBP", lossless=True, method=4)
        if output.tell() > MAX_FILE:
            raise ValueError("生成图片过大")
        temporary = path.with_suffix(".part")
        try:
            temporary.write_bytes(output.getvalue())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return {"width": im.width, "height": im.height, "size": output.tell(),
                "sha256": hashlib.sha256(output.getbuffer()).hexdigest()}


def _failure(exc: Exception) -> str:
    if isinstance(exc, GPTImageClientError):
        if exc.status_code == 429:
            return "绘图服务繁忙，请稍后重试。"
        if exc.status_code in (401, 403):
            return "绘图授权不可用，请联系管理员。"
        if exc.status_code in (404, 405, 501):
            return "当前绘图服务不支持该操作，请联系管理员。"
    if isinstance(exc, TimeoutError):
        return "绘图服务响应超时，请稍后重试。"
    return "没有取得可用图片，请检查画面要求或稍后重试。"


async def expire_interrupted(uid: int):
    async with AsyncSessionLocal() as db:
        job = await db.scalar(select(StudioJob).filter_by(active_user=uid))
        if job and job.updated_at < time.time() - 1800:
            seen = {r["index"] for r in job.results}
            results = job.results + [{"index": i, "error": "绘制已中断，请重新生成。"}
                                     for i in range(job.options["count"]) if i not in seen]
            await db.execute(update(StudioJob).filter_by(id=job.id, updated_at=job.updated_at, active_user=uid)
                             .values(active_user=None, results=results))
            await db.commit()


async def history(uid: int) -> list[StudioJob]:
    await expire_interrupted(uid)
    async with AsyncSessionLocal() as db:
        return list((await db.scalars(select(StudioJob).filter_by(user_id=uid)
                                     .order_by(StudioJob.created_at.desc()))).all())


def _gallery_keys(uid: int, row: dict) -> list[str]:
    # Legacy providers may already have cached a transcoded copy. Explicit
    # saves use the gallery's account-scoped SHA256 key for the exact WebP.
    return [key for key in (row.get("image_id"), f"u{uid}_{row['sha256']}" if row.get("sha256") else None) if key]


async def public_history(uid: int, jobs: list[StudioJob]) -> list[dict]:
    keys = {key for job in jobs for row in job.results for key in _gallery_keys(uid, row)}
    if not keys:
        return [job.public() for job in jobs]
    async with AsyncSessionLocal() as db:
        found = set(await db.scalars(select(Artifact.task_id).where(
            Artifact.user_id == uid, Artifact.artifact_type == "image_cache", Artifact.task_id.in_(keys),
        )))
    return [job.public(found) for job in jobs]


async def get_job(uid: int, job_id: str) -> StudioJob:
    async with AsyncSessionLocal() as db:
        job = await db.scalar(select(StudioJob).filter_by(user_id=uid, id=job_id))
        if not job:
            raise HTTPException(404, "没有找到这条生成记录")
        return job


_tasks: set[asyncio.Task] = set()


async def stop_pending(uid: int, job_id: str) -> dict:
    async with AsyncSessionLocal() as db:
        await db.execute(update(StudioJob).filter_by(id=job_id, active_user=uid).values(cancel_requested=True))
        await db.commit()
    return (await get_job(uid, job_id)).public()


async def _draw(job: StudioJob, engine: StudioEngine, options: StudioOptions, refs: list[Image.Image]):
    uid, key = job.user_id, job.id
    limit = asyncio.Semaphore(1 if engine.shared_provider else 2)
    results = []

    async def one(index):
        async with limit:
            phase = "read"
            try:
                current = await get_job(uid, key)
                if current.cancel_requested or not current.active_user:
                    return {"index": index, "error": "已停止，未发起绘制。"}
                async with asyncio.timeout(600):
                    phase = "draw"
                    raw, saved = await engine.generate(options, refs)
                    phase = "store"
                    metadata = await asyncio.to_thread(_store, raw, _path(uid, key, index))
                return {"index": index, **metadata, "image_id": saved}
            except Exception as exc:
                logger.warning("Studio generation failed (%s, phase=%s)", type(exc).__name__, phase)
                return {"index": index, "error": _failure(exc)}

    children = [asyncio.create_task(one(i)) for i in range(options.count)]
    try:
        for ready in asyncio.as_completed(children):
            results.append(await ready)
            results.sort(key=lambda it: it["index"])
            async with AsyncSessionLocal() as db:
                saved = await db.execute(update(StudioJob).filter_by(id=key, active_user=uid).values(
                    results=results, active_user=None if len(results) == options.count else uid, updated_at=time.time(),
                ))
                await db.commit()
                if not saved.rowcount:
                    return
    except (Exception, asyncio.CancelledError) as exc:
        logger.warning("Studio batch interrupted (%s)", type(exc).__name__)
        seen = {r["index"] for r in results}
        results.extend({"index": i, "error": "绘制已中断，请重新生成。"}
                       for i in range(options.count) if i not in seen)
        async with AsyncSessionLocal() as db:
            await db.execute(update(StudioJob).filter_by(id=key, active_user=uid)
                             .values(results=results, active_user=None, updated_at=time.time()))
            await db.commit()
        if isinstance(exc, asyncio.CancelledError):
            raise
    finally:
        for task in children:
            task.cancel()
        await asyncio.gather(*children, return_exceptions=True)
        for ref in refs:
            ref.close()


def submission_key(uid: int, request_id: str) -> str:
    return uuid5(NAMESPACE_URL, f"landppt/image-studio/{uid}/{request_id}").hex


async def submit(uid: int, options: StudioOptions, uploads: list[tuple[bytes, str]]) -> dict:
    if len(uploads) > 4 or sum(len(raw) for raw, _ in uploads) > MAX_TOTAL:
        raise HTTPException(422, "最多使用 4 张参考图，合计不超过 24 MB")
    if any(len(raw) > MAX_FILE or not raw or mime not in MIME_TYPES for raw, mime in uploads):
        raise HTTPException(422, "每张参考图须为 12 MB 以内的 JPG、PNG 或 WebP 图片")
    key = submission_key(uid, options.request_id)
    digest = hashlib.sha256(options.model_dump_json().encode())
    for raw, mime in uploads:
        digest.update(mime.encode())
        digest.update(hashlib.sha256(raw).digest())
    fingerprint = digest.hexdigest()
    jobs = await history(uid)
    for item in jobs:
        if item.id == key:
            if item.fingerprint != fingerprint:
                raise HTTPException(409, "这次提交的内容已变化，请重新提交")
            return item.public()
    if any(j.active_user for j in jobs):
        raise HTTPException(409, "已有一批图片正在生成，请刷新查看进度")
    used = sum(r.get("size", 0) for j in jobs for r in j.results)
    if len(jobs) >= MAX_BATCHES or used + MAX_FILE * options.count > MAX_STORAGE:
        raise HTTPException(409, "生成记录已满，请先将所需图片存入图床，再清理部分历史")
    engine = await resolve_engine(prepare=True)
    if engine.unavailable:
        raise HTTPException(503, engine.unavailable)
    if uploads and not engine.references:
        raise HTTPException(422, "当前绘图服务仅支持文字生成，请联系管理员启用图生图")
    refs = []
    try:
        for raw, mime in uploads:
            refs.append(await asyncio.to_thread(_reference, raw, mime))
        await asyncio.to_thread(_prepare_directory, uid)
        job = StudioJob(
            id=key, user_id=uid, active_user=uid, fingerprint=fingerprint, results=[],
            options={**options.model_dump(exclude={"request_id"}), "reference_count": len(refs)},
        )
        async with AsyncSessionLocal() as db:
            db.add(job)
            try:
                await db.commit()
            except IntegrityError as exc:
                await db.rollback()
                prior = await db.scalar(select(StudioJob).filter_by(user_id=uid, id=key, fingerprint=fingerprint))
                if prior:
                    return prior.public()
                raise HTTPException(409, "已有一批图片正在生成，请刷新查看进度") from exc
        task = asyncio.create_task(_draw(job, engine, options, refs))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
        refs = []
        return job.public()
    finally:
        for ref in refs:
            ref.close()


async def result_file(uid: int, job_id: str, index: int) -> tuple[StudioJob, Path]:
    job = await get_job(uid, job_id)
    if not any(r["index"] == index and "error" not in r for r in job.results):
        raise HTTPException(404, "没有找到这张图片")
    path = _path(uid, job.id, index)
    if not path.is_file():
        raise HTTPException(404, "生成记录中的图片已不可用，请检查本地图床")
    return job, path


async def save(uid: int, job_id: str, index: int) -> dict:
    job, path = await result_file(uid, job_id, index)
    try:
        data = await asyncio.to_thread(path.read_bytes)
        from ..services.image.image_service import get_image_service
        from ..services.storage import get_artifact_service

        result = await save_gallery_image(uid, data, title=job.options["prompt"][:100],
                                          category="image-studio", created_ids=set())
        image_id = result["image_id"]
        artifacts = get_artifact_service()
        record = await artifacts.get_task_artifact(image_id, artifact_type="image_cache", user_id=uid)
        if not record:
            # A prior interrupted upload can leave a valid local cache entry
            # without its gallery record. Make a retry repair that record.
            service = get_image_service()
            item = await service.get_image(image_id)
            if not item or item.owner_user_id != uid or not item.local_path:
                raise ValueError("无法读取已上传的素材")
            await service.cache_manager._save_image_artifact(image_id, item, Path(item.local_path), uid)
            if not await artifacts.get_task_artifact(image_id, artifact_type="image_cache", user_id=uid):
                raise ValueError("图床记录未写入")
        return result
    except ValueError as exc:
        if "空间不足" in str(exc):
            raise HTTPException(409, "素材库空间不足，请清理后重试") from exc
        raise HTTPException(503, "保存到图床失败，生成结果仍可下载") from exc
    except Exception as exc:
        raise HTTPException(503, "图床暂时不可用，结果仍可下载") from exc


async def remove(uid: int, job_id: str | None) -> int:
    jobs = [await get_job(uid, job_id)] if job_id else await history(uid)
    if any(job.active_user for job in jobs):
        raise HTTPException(409, "请等待当前绘制完成再清理记录")
    async with AsyncSessionLocal() as db:
        for job in jobs:
            for i in range(job.options["count"]):
                _path(uid, job.id, i).unlink(missing_ok=True)
            await db.delete(job)
        await db.commit()
    return len(jobs)
