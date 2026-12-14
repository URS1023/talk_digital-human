"""Dedicated async GPT-Image client for the standalone Banana Slides module.

Auto-resolves LandPPT's per-user `openai_image` configuration (e.g. gpt-image-2.6)
and supports:
- Native OpenAI `/images/generations` (text-to-image)
- Native OpenAI `/images/edits` (multi-reference images + RGBA alpha mask editing)
- Chat Completions image endpoints (when `api_base` points to `/chat/completions`)
- Graceful size/mask/multipart fallbacks across official OpenAI and compatible relays
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
import os
import re
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import aiohttp
from PIL import Image, ImageDraw

from ..services.db_config_service import get_db_config_service
from ..utils.http_clients import shared_http_session

logger = logging.getLogger(__name__)

_RESOLUTION_LONG_EDGE = {
    "1K": 1280,
    "2K": 2048,
    "4K": 3840,
}

_SAFE_GPT_IMAGE_SIZES = {
    "16:9": "1536x1024",
    "4:3": "1536x1024",
    "3:2": "1536x1024",
    "9:16": "1024x1536",
    "3:4": "1024x1536",
    "2:3": "1024x1536",
    "1:1": "1024x1024",
}

_DALLE3_SIZES = {
    "16:9": "1792x1024",
    "4:3": "1792x1024",
    "9:16": "1024x1792",
    "1:1": "1024x1024",
}

_GPT_IMAGE_QUALITY_ALLOWED = {"auto", "low", "medium", "high", "xhigh", "max"}


@dataclass
class GPTImageRuntimeConfig:
    api_key: str
    api_base: str
    model: str
    quality: str = "auto"
    timeout_seconds: int = 240

    @property
    def is_configured(self) -> bool:
        return bool((self.api_key or "").strip())

    def safe_summary(self) -> Dict[str, Any]:
        parsed = urlparse(self.api_base or "")
        host = parsed.netloc or self.api_base
        return {
            "configured": self.is_configured,
            "provider": "openai_image",
            "model": self.model,
            "api_base_host": host,
            "quality": self.quality,
            "supports_edits": not self.is_dalle3,
            "supports_mask": self.is_gpt_image and not self.is_chat_completions,
        }

    @property
    def is_chat_completions(self) -> bool:
        return "/chat/completions" in (self.api_base or "").lower().rstrip("/")

    @property
    def is_dalle3(self) -> bool:
        return (self.model or "").strip().lower() == "dall-e-3"

    @property
    def is_gpt_image(self) -> bool:
        m = (self.model or "").strip().lower()
        return m.startswith(("gpt-image", "chatgpt-image"))


async def resolve_gpt_image_config(user_id: Optional[int]) -> GPTImageRuntimeConfig:
    """Read the user's configured OpenAI / GPT-Image settings from LandPPT."""
    config_service = get_db_config_service()
    all_cfg = await config_service.get_all_config(user_id=user_id)

    api_key = str(all_cfg.get("openai_image_api_key") or "").strip()
    api_base = str(all_cfg.get("openai_image_api_base") or "").strip()
    model = str(all_cfg.get("openai_image_model") or "").strip()
    quality = str(all_cfg.get("openai_image_quality") or "auto").strip().lower()

    # Fallback to environment variables or DALL-E key if openai_image is empty
    if not api_key:
        api_key = (
            os.getenv("OPENAI_IMAGE_API_KEY", "").strip()
            or str(all_cfg.get("openai_api_key_image") or "").strip()
        )
    if not api_base:
        api_base = os.getenv("OPENAI_IMAGE_API_BASE", "").strip() or "https://api.openai.com/v1"
    if not model:
        model = os.getenv("OPENAI_IMAGE_MODEL", "").strip() or "gpt-image-2.5-sunburst"
    if quality not in _GPT_IMAGE_QUALITY_ALLOWED:
        quality = "auto"

    return GPTImageRuntimeConfig(
        api_key=api_key,
        api_base=api_base,
        model=model,
        quality=quality,
    )


def _gpt_image_version(model: str) -> Tuple[int, int]:
    match = re.match(r"^gpt-image-(\d+)(?:\.(\d+))?", (model or "").strip().lower())
    if not match:
        return (0, 0)
    return int(match.group(1)), int(match.group(2) or 0)


def compute_dynamic_size(aspect_ratio: str, resolution: str = "2K") -> str:
    """Compute WxH multiples-of-16 size for GPT-Image 2.x models."""
    parts = (aspect_ratio or "16:9").split(":")
    if len(parts) != 2:
        return "1536x1024"
    try:
        aw, ah = int(parts[0]), int(parts[1])
        if aw <= 0 or ah <= 0:
            raise ValueError
    except ValueError:
        return "1536x1024"

    long_edge = _RESOLUTION_LONG_EDGE.get((resolution or "2K").upper(), 2048)
    if aw >= ah:
        w = long_edge
        h = round(w * ah / aw)
    else:
        h = long_edge
        w = round(h * aw / ah)

    w = max(256, (w // 16) * 16)
    h = max(256, (h // 16) * 16)

    max_pixels = 8_294_400
    if w * h > max_pixels:
        scale = math.sqrt(max_pixels / (w * h))
        w = max(256, (int(w * scale) // 16) * 16)
        h = max(256, (int(h * scale) // 16) * 16)
    return f"{w}x{h}"


def resolve_target_sizes(model: str, aspect_ratio: str, resolution: str = "2K") -> List[str]:
    """Return ordered candidate WxH sizes: preferred first, universal fallback second."""
    m = (model or "").strip().lower()
    ratio = (aspect_ratio or "16:9").strip()
    safe_size = _SAFE_GPT_IMAGE_SIZES.get(ratio, "1536x1024")

    if m == "dall-e-3":
        return [_DALLE3_SIZES.get(ratio, "1792x1024")]
    if m == "dall-e-2":
        return ["1024x1024"]

    ver = _gpt_image_version(m)
    # gpt-image-2.x supports dynamic 16-aligned 1K/2K/4K; gpt-image-1 uses fixed 1536x1024 etc.
    if ver >= (2, 0):
        dynamic = compute_dynamic_size(ratio, resolution)
        if dynamic != safe_size:
            return [dynamic, safe_size]
        return [dynamic]

    return [safe_size]


def build_alpha_mask_from_normalized_bboxes(
    image_size: Tuple[int, int],
    bboxes: List[Dict[str, float]],
    expand_px: int = 4,
) -> Image.Image:
    """Create an OpenAI-compatible RGBA edit mask from normalized [0..1] bboxes.

    OpenAI `/images/edits` mask contract:
    - Alpha = 255 (opaque): preserve original pixels untouched
    - Alpha = 0 (transparent): editable region to be regenerated/inpainted
    """
    w, h = image_size
    mask = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    draw = ImageDraw.Draw(mask)
    for box in bboxes:
        try:
            x1 = int(round(float(box["x1"]) * w)) - expand_px
            y1 = int(round(float(box["y1"]) * h)) - expand_px
            x2 = int(round(float(box["x2"]) * w)) + expand_px
            y2 = int(round(float(box["y2"]) * h)) + expand_px
        except (KeyError, TypeError, ValueError):
            continue
        x1, x2 = max(0, min(x1, w)), max(0, min(x2, w))
        y1, y2 = max(0, min(y1, h)), max(0, min(y2, h))
        if x2 > x1 and y2 > y1:
            draw.rectangle([x1, y1, x2, y2], fill=(0, 0, 0, 0))
    return mask


def _pil_to_png_bytes(image: Image.Image, *, target_size: Optional[Tuple[int, int]] = None, is_mask: bool = False) -> bytes:
    img = image.convert("RGBA")
    if target_size and img.size != target_size:
        resample = Image.Resampling.NEAREST if is_mask else Image.Resampling.LANCZOS
        img = img.resize(target_size, resample)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _pil_to_jpeg_b64(image: Image.Image) -> str:
    img = image.convert("RGB")
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _parse_size_tuple(size_str: str) -> Optional[Tuple[int, int]]:
    try:
        w_s, h_s = size_str.lower().split("x", 1)
        w, h = int(w_s), int(h_s)
        return (w, h) if w > 0 and h > 0 else None
    except Exception:
        return None


def _extract_payload_from_item(item: Any) -> Optional[str]:
    if isinstance(item, str) and item.strip():
        return item.strip()
    if not isinstance(item, dict):
        return None
    for key in ("b64_json", "url", "base64", "image_base64", "image", "data"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    img_url = item.get("image_url")
    if isinstance(img_url, dict) and img_url.get("url"):
        return str(img_url["url"]).strip()
    if isinstance(img_url, str) and img_url.strip():
        return img_url.strip()
    return None


def _extract_payload_from_chat(data: Dict[str, Any]) -> Optional[str]:
    for choice in data.get("choices") or []:
        for container in (choice.get("delta") or {}, choice.get("message") or {}):
            images = container.get("images")
            if isinstance(images, list):
                for img in images:
                    found = _extract_payload_from_item(img)
                    if found:
                        return found
            content = container.get("content")
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "image_url":
                        found = _extract_payload_from_item(part)
                        if found:
                            return found
            elif isinstance(content, str) and content.strip():
                md = re.findall(r"!\[.*?\]\((https?://[^\s)]+)\)", content)
                if md:
                    return md[0]
                b64 = re.findall(r"(data:image/[^;]+;base64,[A-Za-z0-9+/=]+)", content)
                if b64:
                    return b64[0]
                urls = re.findall(r"(https?://[^\s)\]]+\.(?:png|jpg|jpeg|webp)(?:\?[^\s)\]]*)?)", content, re.I)
                if urls:
                    return urls[0]
    return None


class GPTImageClientError(RuntimeError):
    """Structured error from GPT-Image API calls."""

    def __init__(self, message: str, status_code: Optional[int] = None, raw_body: str = ""):
        super().__init__(message)
        self.status_code = status_code
        self.raw_body = raw_body


class GPTImageClient:
    """Async GPT-Image generation and editing engine."""

    def __init__(self, config: GPTImageRuntimeConfig):
        self.config = config

    def _effective_quality(self) -> Optional[str]:
        m = (self.config.model or "").strip().lower()
        if m == "dall-e-3":
            return "standard"
        if m == "dall-e-2":
            return None
        q = (self.config.quality or "auto").strip().lower()
        if q in {"xhigh", "max"} and _gpt_image_version(m) < (2, 5):
            return "high"
        return q if q in _GPT_IMAGE_QUALITY_ALLOWED else "auto"

    async def generate_slide_image(
        self,
        *,
        prompt: str,
        aspect_ratio: str = "16:9",
        resolution: str = "2K",
        ref_images: Optional[List[Image.Image]] = None,
        mask: Optional[Image.Image] = None,
        fallback_to_generation_on_edit_unsupported: bool = True,
    ) -> Tuple[bytes, Tuple[int, int]]:
        """Generate or edit a slide image, returning `(png_bytes, (width, height))`."""
        if not self.config.is_configured:
            raise GPTImageClientError(
                "未配置 OpenAI 图像生成 API Key，请先在「系统配置 → 图片服务 → OpenAI 图像生成」中填写。"
            )

        if self.config.is_chat_completions:
            return await self._call_chat_completions(prompt, ref_images=ref_images)

        sizes = resolve_target_sizes(self.config.model, aspect_ratio, resolution)
        has_refs = bool(ref_images) and not self.config.is_dalle3

        if has_refs:
            try:
                return await self._call_edits_with_fallbacks(
                    prompt=prompt,
                    ref_images=ref_images or [],
                    sizes=sizes,
                    mask=mask,
                )
            except GPTImageClientError as exc:
                if (
                    fallback_to_generation_on_edit_unsupported
                    and mask is None
                    and exc.status_code in {404, 405, 501}
                ):
                    logger.warning(
                        "GPT-Image /images/edits unsupported (%s), falling back to /images/generations",
                        exc.status_code,
                    )
                else:
                    raise

        return await self._call_generations_with_fallbacks(prompt=prompt, sizes=sizes)

    async def _call_generations_with_fallbacks(
        self,
        *,
        prompt: str,
        sizes: List[str],
    ) -> Tuple[bytes, Tuple[int, int]]:
        last_error: Optional[Exception] = None
        for idx, size in enumerate(sizes):
            try:
                return await self._post_images_generations(prompt=prompt, size=size)
            except GPTImageClientError as exc:
                last_error = exc
                is_size_err = exc.status_code in {400, 422} and any(
                    kw in (exc.raw_body or str(exc)).lower()
                    for kw in ("size", "dimension", "resolution", "aspect", "invalid")
                )
                if is_size_err and idx + 1 < len(sizes):
                    logger.warning(
                        "Model %s rejected size=%s, retrying with fallback size=%s",
                        self.config.model,
                        size,
                        sizes[idx + 1],
                    )
                    continue
                raise
        raise last_error or GPTImageClientError("图像生成失败")

    async def _call_edits_with_fallbacks(
        self,
        *,
        prompt: str,
        ref_images: List[Image.Image],
        sizes: List[str],
        mask: Optional[Image.Image] = None,
    ) -> Tuple[bytes, Tuple[int, int]]:
        """Try `/images/edits` with smart fallback across size, mask, and multi-image syntax."""
        attempts: List[Tuple[str, List[Image.Image], Optional[Image.Image], bool]] = []
        primary_size = sizes[0]
        fallback_size = sizes[-1]

        # Attempt 1: full fidelity (preferred size, all refs, with mask if provided)
        attempts.append((primary_size, ref_images[:8], mask, len(ref_images) > 1))
        # Attempt 2: universal safe size (e.g. 1536x1024) if dynamic 2K/4K rejected
        if fallback_size != primary_size:
            attempts.append((fallback_size, ref_images[:8], mask, len(ref_images) > 1))
        # Attempt 3: single primary image without array syntax if multi-image rejected
        if len(ref_images) > 1:
            attempts.append((fallback_size, ref_images[:1], mask, False))
        # Attempt 4: drop mask if proxy rejects alpha mask (prompt still carries exact normalized coords)
        if mask is not None:
            attempts.append((fallback_size, ref_images[:1], None, False))

        last_exc: Optional[GPTImageClientError] = None
        for attempt_idx, (size, imgs, active_mask, use_array_field) in enumerate(attempts):
            try:
                return await self._post_images_edits(
                    prompt=prompt,
                    ref_images=imgs,
                    size=size,
                    mask=active_mask,
                    use_array_field=use_array_field,
                )
            except GPTImageClientError as exc:
                last_exc = exc
                if exc.status_code in {400, 422} and attempt_idx + 1 < len(attempts):
                    logger.warning(
                        "GPT-Image /images/edits attempt %d failed (HTTP %s, size=%s, refs=%d, mask=%s): %s; retrying fallback",
                        attempt_idx + 1,
                        exc.status_code,
                        size,
                        len(imgs),
                        bool(active_mask),
                        str(exc)[:200],
                    )
                    continue
                raise
        raise last_exc or GPTImageClientError("图像编辑失败")

    async def _post_images_generations(self, *, prompt: str, size: str) -> Tuple[bytes, Tuple[int, int]]:
        url = f"{self.config.api_base.rstrip('/')}/images/generations"
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "prompt": prompt,
            "n": 1,
            "size": size,
        }
        quality = self._effective_quality()
        if quality:
            payload["quality"] = quality

        async with shared_http_session() as session:
            async with session.post(
                url,
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=aiohttp.ClientTimeout(total=self.config.timeout_seconds),
            ) as resp:
                body_text = await resp.text()
                if resp.status != 200:
                    raise GPTImageClientError(
                        f"GPT-Image API 错误 (HTTP {resp.status}): {body_text[:300]}",
                        status_code=resp.status,
                        raw_body=body_text,
                    )
                data = json.loads(body_text)

        return await self._decode_images_api_response(data)

    async def _post_images_edits(
        self,
        *,
        prompt: str,
        ref_images: List[Image.Image],
        size: str,
        mask: Optional[Image.Image] = None,
        use_array_field: bool = False,
    ) -> Tuple[bytes, Tuple[int, int]]:
        url = f"{self.config.api_base.rstrip('/')}/images/edits"
        target_dims = _parse_size_tuple(size)

        # Prepare PNG bytes off the event loop
        def _prepare_buffers() -> Tuple[List[bytes], Optional[bytes]]:
            img_bytes_list = [
                _pil_to_png_bytes(img, target_size=target_dims, is_mask=False)
                for img in ref_images
            ]
            mask_bytes = (
                _pil_to_png_bytes(mask, target_size=target_dims, is_mask=True)
                if mask is not None
                else None
            )
            return img_bytes_list, mask_bytes

        img_bytes_list, mask_bytes = await asyncio.to_thread(_prepare_buffers)

        form = aiohttp.FormData()
        form.add_field("model", self.config.model)
        form.add_field("prompt", prompt)
        form.add_field("n", "1")
        form.add_field("size", size)
        quality = self._effective_quality()
        if quality:
            form.add_field("quality", quality)

        field_name = "image[]" if use_array_field else "image"
        for idx, raw in enumerate(img_bytes_list, start=1):
            filename = "image.png" if len(img_bytes_list) == 1 else f"image_{idx}.png"
            form.add_field(field_name, raw, filename=filename, content_type="image/png")

        if mask_bytes is not None:
            form.add_field("mask", mask_bytes, filename="mask.png", content_type="image/png")

        async with shared_http_session() as session:
            async with session.post(
                url,
                headers={"Authorization": f"Bearer {self.config.api_key}"},
                data=form,
                timeout=aiohttp.ClientTimeout(total=self.config.timeout_seconds),
            ) as resp:
                body_text = await resp.text()
                if resp.status != 200:
                    raise GPTImageClientError(
                        f"GPT-Image 编辑 API 错误 (HTTP {resp.status}): {body_text[:300]}",
                        status_code=resp.status,
                        raw_body=body_text,
                    )
                data = json.loads(body_text)

        return await self._decode_images_api_response(data)

    async def _call_chat_completions(
        self,
        prompt: str,
        *,
        ref_images: Optional[List[Image.Image]] = None,
    ) -> Tuple[bytes, Tuple[int, int]]:
        url = self.config.api_base.rstrip("/")
        content: Any
        if ref_images:
            parts: List[Dict[str, Any]] = []
            b64_list = await asyncio.to_thread(lambda: [_pil_to_jpeg_b64(img) for img in ref_images[:6]])
            for b64 in b64_list:
                parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
            parts.append({"type": "text", "text": prompt})
            content = parts
        else:
            content = prompt

        payload = {
            "model": self.config.model,
            "messages": [{"role": "user", "content": content}],
            "stream": False,
        }
        async with shared_http_session() as session:
            async with session.post(
                url,
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=aiohttp.ClientTimeout(total=self.config.timeout_seconds),
            ) as resp:
                body_text = await resp.text()
                if resp.status != 200:
                    raise GPTImageClientError(
                        f"Chat 图像接口错误 (HTTP {resp.status}): {body_text[:300]}",
                        status_code=resp.status,
                        raw_body=body_text,
                    )
                data = json.loads(body_text)

        img_payload = _extract_payload_from_chat(data)
        if not img_payload:
            raise GPTImageClientError("Chat 图像响应中未找到有效图片数据")
        return await self._resolve_image_bytes(img_payload)

    async def _decode_images_api_response(self, data: Any) -> Tuple[bytes, Tuple[int, int]]:
        img_payload: Optional[str] = None
        if isinstance(data, dict):
            items = data.get("data")
            if isinstance(items, list) and items:
                for item in items:
                    img_payload = _extract_payload_from_item(item)
                    if img_payload:
                        break
            if not img_payload:
                img_payload = _extract_payload_from_item(data)
        elif isinstance(data, str):
            img_payload = data.strip()

        if not img_payload:
            raise GPTImageClientError("GPT-Image 响应中未包含图片 URL 或 Base64 数据")
        return await self._resolve_image_bytes(img_payload)

    async def _resolve_image_bytes(self, payload: str) -> Tuple[bytes, Tuple[int, int]]:
        raw = payload.strip()
        if raw.startswith("data:") and "," in raw:
            raw_bytes = base64.b64decode(raw.split(",", 1)[1])
        elif raw.startswith(("http://", "https://")):
            async with shared_http_session() as session:
                async with session.get(
                    raw,
                    timeout=aiohttp.ClientTimeout(total=120),
                ) as resp:
                    if resp.status != 200:
                        raise GPTImageClientError(f"下载生成图片失败 (HTTP {resp.status})")
                    raw_bytes = await resp.read()
        else:
            raw_bytes = base64.b64decode(raw)

        def _normalize_png(data: bytes) -> Tuple[bytes, Tuple[int, int]]:
            with Image.open(BytesIO(data)) as img:
                rgb = img.convert("RGB")
                dims = rgb.size
                out = BytesIO()
                rgb.save(out, format="PNG", optimize=True)
                return out.getvalue(), dims

        return await asyncio.to_thread(_normalize_png, raw_bytes)
