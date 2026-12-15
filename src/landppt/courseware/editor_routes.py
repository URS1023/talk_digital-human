"""Project-scoped editing. Only a confirmed preview is written back to the deck."""
from __future__ import annotations

import asyncio
import base64
import logging
from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from ..auth.middleware import get_current_user_required
from ..database.models import User
from . import editing

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/projects/{pid}")
Owner = Annotated[User, Depends(get_current_user_required)]
Fraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Positive = Annotated[float, Field(gt=0, le=1, allow_inf_nan=False)]
ImageData = Annotated[str, Field(min_length=1, max_length=23_000_000)]
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Coordinate(Strict):
    x: Fraction
    y: Fraction


class Rect(Coordinate):
    w: Positive
    h: Positive


class Pointer(Coordinate):
    at: Fraction


class Layer(Strict):
    rect: Rect
    text: str | None = Field(None, max_length=500)
    image: ImageData | None = None
    book_id: str | None = None
    figure_id: str | None = None
    color: Color = "#17253c"
    background: Color = "#ffffff"


class Version(Strict):
    version: int = Field(ge=1)
    digest: str | None = Field(None, max_length=64)


class Edit(Version):
    script: str | None = Field(None, max_length=40000)
    pointer_waypoints: list[Pointer] | None = Field(None, max_length=200)
    layer: Layer | None = None
    restore: int | None = Field(None, ge=1)
    replacement: ImageData | None = None
    source_version: int | None = Field(None, ge=0)


class Insert(Version):
    after: str | None = None
    source_id: str | None = None
    page_ids: list[str] | None = Field(None, min_length=1, max_length=30)
    title: str | None = Field(None, max_length=255)
    body: str | None = Field(None, max_length=3000)
    image: ImageData | None = None


class Redraw(Version):
    prompt: str = Field(min_length=1, max_length=3000)
    rect: Rect | None = None


@router.get("")
def overview(pid: str, user: Owner):
    return editing.overview(user.id, pid)


@router.get("/slides/{sid}")
def detail(pid: str, sid: str, user: Owner):
    return editing.describe(user.id, pid, sid)


@router.patch("/slides/{sid}")
def revise(pid: str, sid: str, body: Edit, user: Owner):
    data = body.model_dump(exclude_none=True)
    if len({"restore", "replacement", "layer", "source_version"} & data.keys()) > 1:
        raise HTTPException(422, "请一次提交一种画面操作")
    if not (data.keys() - {"version", "digest"}):
        raise HTTPException(422, "请先编辑页面")
    return editing.revise(user.id, pid, sid, data)


@router.post("/slides")
def insert(pid: str, body: Insert, user: Owner):
    if bool(body.page_ids) != bool(body.source_id) or (body.page_ids and body.image):
        raise HTTPException(422, "请选择图片来源和页码")
    return editing.insert(user.id, pid, body.model_dump(exclude_none=True))


@router.post("/slides/{sid}/recognize")
def recognize(pid: str, sid: str, body: Version, user: Owner):
    try:
        return editing.identify(user.id, pid, sid, body.version, body.digest)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Page recognition failed")
        raise HTTPException(503, "本页未能完成识别，请检查页面预览后重试") from exc


def compose_preview(original, result, mask):
    with Image.open(BytesIO(editing.check_image(result))) as generated:
        edited = generated.convert("RGB").resize(original.size, Image.Resampling.LANCZOS)
        if mask:
            edited = Image.composite(original, edited, mask.getchannel("A"))
        output = BytesIO()
        edited.save(output, "PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()


@router.post("/slides/{sid}/redraw")
async def redraw(pid: str, sid: str, body: Redraw, user: Owner):
    from ..banana_slides.gpt_image_client import (
        GPTImageClient, build_alpha_mask_from_normalized_bboxes, resolve_gpt_image_config,
    )

    rect = body.rect
    if not body.prompt.strip() or (rect and (rect.x + rect.w > 1.0001 or rect.y + rect.h > 1.0001)):
        raise HTTPException(422, "请检查重绘说明和选区范围")
    info = await asyncio.to_thread(editing.describe, user.id, pid, sid)
    if info["version"] != body.version or info["digest"] != body.digest:
        raise HTTPException(409, "本页已修改，请重新载入后再重绘")
    config = await resolve_gpt_image_config(user.id)
    if not config.is_configured or config.is_dalle3:
        raise HTTPException(422, "当前绘图服务未配置或不支持参考图，请联系管理员")
    try:
        source = await asyncio.to_thread(editing.frame, info["html"], "")
        with Image.open(BytesIO(source)) as img:
            original = img.convert("RGB")
        mask = None
        if rect:
            box = dict(x1=rect.x, y1=rect.y, x2=rect.x + rect.w, y2=rect.y + rect.h)
            mask = build_alpha_mask_from_normalized_bboxes(original.size, [box], expand_px=0)
        prompt = "按说明修改这张教学幻灯片，保持其他内容、文字位置和画面比例。" + body.prompt
        result, _ = await GPTImageClient(config).generate_slide_image(
            prompt=prompt, ref_images=[original], mask=mask, fallback_to_generation_on_edit_unsupported=False)
        return {"preview": await asyncio.to_thread(compose_preview, original, result, mask)}
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Redraw failed for project %s (%s)", pid, type(exc).__name__)
        raise HTTPException(502, "重绘未完成，请稍后重试。原页没有变化") from exc


class ScriptDraft(Version):
    current: str = Field("", max_length=40000)
    instruction: str = Field("", max_length=800)


@router.post("/slides/{sid}/draft-script")
async def draft_script(pid: str, sid: str, body: ScriptDraft, user: Owner):
    """Draft with the existing speech role. The user must review and explicitly save it."""
    import html
    from ..services.speech_script_service import SpeechScriptCustomization, SpeechScriptService
    from ..web.route_modules.support import (
        check_credits_for_operation, consume_credits_for_operation, ppt_service,
    )

    info = await asyncio.to_thread(editing.describe, user.id, pid, sid)
    if info["version"] != body.version or info["digest"] != body.digest:
        raise HTTPException(409, "本页已修改，请刷新后再拟稿")
    deck = await ppt_service.project_manager.get_project(pid, user_id=user.id)
    pages = (deck.slides_data or []) if deck else []
    index = next((i for i, slide in enumerate(pages) if slide.get("slide_id") == sid), None)
    if index is None or editing.hash_markup(pages[index].get("html_content", "")) != body.digest:
        raise HTTPException(409, "本页已变更，请重新载入")
    # Image-only decks need visible words to ground the speech. Never send their base64 payload.
    text = "\n".join(str(line.get("text", "")) for line in info["regions"]).strip()
    if 'data-courseware-page="1"' in info["html"]:
        context = text or info["reference"]
        if not text and context.strip() == pages[index].get("title") and not body.current.strip():
            raise HTTPException(422, "本页只有图片，请先识别文字或输入讲稿要点")
        pages[index] = {**pages[index], "html_content": "<p>" + html.escape(context[:10000]) + "</p>"}
    service = SpeechScriptService(user_id=user.id)
    await service.initialize_async()
    if not service.ai_provider:
        raise HTTPException(503, "讲稿服务未启用，请先配置文本模型或直接编辑讲稿")
    provider = (service.provider_settings or {}).get("provider")
    allowed, required, balance = await check_credits_for_operation(user.id, "ai_other", 1, provider_name=provider)
    if not allowed:
        raise HTTPException(402, f"拟稿需要 {required} 积分，当前余额 {balance}")
    instruction = body.instruction.strip() or "用教学口吻讲清本页重点，便于直接朗读。"
    if body.current.strip():
        instruction += "\n保留原稿的事实和数字，依据页面内容改写下列讲稿。\n" + body.current.strip()
    result = await service.generate_single_slide_script(
        deck, index, SpeechScriptCustomization(custom_style_prompt=instruction))
    if not result.success or not result.scripts or not result.scripts[0].script_content.strip():
        raise HTTPException(502, "未生成可用讲稿，原稿已保留，请稍后重试")
    billed, _ = await consume_credits_for_operation(user.id, "ai_other", 1, description="单页讲稿拟稿",
                                                  reference_id=pid, provider_name=provider)
    if not billed:
        raise HTTPException(402, "讲稿扣费未完成，请核对积分")
    return {"script": result.scripts[0].script_content.strip(), "slide_id": sid, "version": body.version}
