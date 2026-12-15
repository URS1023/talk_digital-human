"""Resolve local/private LandPPT image URLs into base64 data URLs for remote LLMs.

When LandPPT runs on localhost or a private LAN (e.g. ``http://127.0.0.1:8000``),
cloud LLM gateways cannot download ``/api/image/view/{image_id}`` URLs directly.
This module reads only LandPPT-owned local image artifacts/files directly from
storage (no outbound HTTP loopback) and encodes them as ``data:image/...`` URLs
right before sending multimodal messages to the model provider.
"""

from __future__ import annotations

import base64
from io import BytesIO
import ipaddress
import logging
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse

from .base import AIMessage, ImageContent, MessageContentType

logger = logging.getLogger(__name__)

_LOCAL_IMAGE_PATH_RE = re.compile(r"^/api/image/(view|thumbnail)/([^/?#]+)$")
_MAX_RAW_IMAGE_BYTES = 20 * 1024 * 1024
_SOFT_INLINE_IMAGE_BYTES = 4 * 1024 * 1024
_SOFT_MAX_DIMENSION = 2048


def _is_local_or_private_host(hostname: Optional[str]) -> bool:
    if not hostname:
        return False
    host = hostname.strip().lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain", "0.0.0.0"} or host.endswith(".local"):
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(
        addr.is_loopback
        or addr.is_private
        or addr.is_link_local
        or addr.is_unspecified
    )


def extract_local_image_ref(url: str) -> Optional[Tuple[str, str]]:
    """Return ``(kind, image_id)`` when ``url`` points to a local LandPPT image endpoint."""
    raw = str(url or "").strip()
    if not raw or raw.startswith("data:"):
        return None

    if raw.startswith("/"):
        parsed = urlparse(raw)
        match = _LOCAL_IMAGE_PATH_RE.match(unquote(parsed.path or ""))
        if not match:
            return None
        return match.group(1), match.group(2)

    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        return None
    if not _is_local_or_private_host(parsed.hostname):
        return None
    match = _LOCAL_IMAGE_PATH_RE.match(unquote(parsed.path or ""))
    if not match:
        return None
    return match.group(1), match.group(2)


def _detect_mime_type(
    raw_bytes: bytes,
    declared_mime: Optional[str] = None,
    filename: Optional[str] = None,
) -> str:
    declared = str(declared_mime or "").strip().lower().split(";", 1)[0]
    if declared in {"image/png", "image/jpeg", "image/webp", "image/gif"}:
        return declared
    if declared == "image/jpg":
        return "image/jpeg"

    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "image/webp"
    if raw_bytes.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"

    suffix = Path(str(filename or "")).suffix.lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(suffix, "image/png")


def _compact_if_oversized(raw_bytes: bytes, mime_type: str) -> Tuple[bytes, str]:
    """Keep huge screenshots under typical cloud gateway payload limits."""
    if len(raw_bytes) <= _SOFT_INLINE_IMAGE_BYTES:
        return raw_bytes, mime_type
    try:
        from PIL import Image

        with Image.open(BytesIO(raw_bytes)) as img:
            width, height = img.size
            if max(width, height) > _SOFT_MAX_DIMENSION:
                img.thumbnail((_SOFT_MAX_DIMENSION, _SOFT_MAX_DIMENSION), Image.Resampling.LANCZOS)
            out = BytesIO()
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGB")
            img.save(out, format="JPEG", quality=85, optimize=True)
            compacted = out.getvalue()
            if compacted and len(compacted) < len(raw_bytes):
                return compacted, "image/jpeg"
    except Exception as exc:
        logger.debug("Could not compact oversized inline image (%s): %s", mime_type, exc)
    return raw_bytes, mime_type


async def _load_local_image_bytes(
    kind: str, image_id: str, *, owner_id: Optional[int] = None,
) -> Optional[Tuple[bytes, str]]:
    from ..services.image.image_service import get_image_service
    from ..services.storage import get_artifact_service

    # A thumbnail URL supplied by a creator must use the same ownership check
    # as the original. The thumbnail cache itself carries no owner metadata.
    if kind == "view" or (kind == "thumbnail" and owner_id is not None):
        try:
            artifact_service = get_artifact_service()
            artifact = await artifact_service.get_task_artifact(
                image_id,
                artifact_type="image_cache",
                user_id=owner_id,
            )
            if artifact is not None:
                if owner_id is not None and artifact.user_id != owner_id:
                    return None
                chunks = []
                size = 0
                async for chunk in artifact_service.open_stream(artifact):
                    size += len(chunk)
                    if size > _MAX_RAW_IMAGE_BYTES:
                        return None
                    chunks.append(chunk)
                raw_bytes = b"".join(chunks)
                if raw_bytes:
                    mime = _detect_mime_type(raw_bytes, artifact.content_type, artifact.filename)
                    return raw_bytes, mime
        except Exception as exc:
            logger.debug("Artifact lookup failed for local image %s: %s", image_id, exc)

        try:
            image_service = get_image_service()
            if not getattr(image_service, "initialized", True):
                await image_service.initialize()
            image_info = await image_service.get_image(image_id)
            if owner_id is not None and (
                getattr(image_info, "owner_user_id", None) != owner_id
                or getattr(image_info, "image_id", None) != image_id
            ):
                return None
            if image_info and image_info.local_path:
                image_path = Path(image_info.local_path)
                if image_path.is_file() and image_path.stat().st_size <= _MAX_RAW_IMAGE_BYTES:
                    raw_bytes = image_path.read_bytes()
                    fmt = getattr(getattr(image_info, "metadata", None), "format", None)
                    declared = f"image/{fmt.value}" if fmt is not None and hasattr(fmt, "value") else None
                    mime = _detect_mime_type(raw_bytes, declared, image_info.filename or image_path.name)
                    return raw_bytes, mime
        except Exception as exc:
            logger.debug("ImageService lookup failed for local image %s: %s", image_id, exc)
        return None

    if kind == "thumbnail":
        try:
            image_service = get_image_service()
            if not getattr(image_service, "initialized", True):
                await image_service.initialize()
            thumb_path = await image_service.get_thumbnail(image_id)
            if thumb_path and Path(thumb_path).is_file():
                raw_bytes = Path(thumb_path).read_bytes()
                mime = _detect_mime_type(raw_bytes, None, str(thumb_path))
                return raw_bytes, mime
        except Exception as exc:
            logger.debug("Thumbnail lookup failed for local image %s: %s", image_id, exc)
    return None


async def resolve_local_image_data_url(url: str, *, owner_id: Optional[int] = None) -> Optional[str]:
    """Convert a local LandPPT image URL into a ``data:image/...;base64,...`` URL."""
    ref = extract_local_image_ref(url)
    if ref is None:
        return None
    kind, image_id = ref
    loaded = await _load_local_image_bytes(kind, image_id, owner_id=owner_id)
    if not loaded:
        logger.warning("Local image %s (%s) could not be resolved for multimodal request", image_id, kind)
        return None
    raw_bytes, mime_type = loaded
    if len(raw_bytes) > _MAX_RAW_IMAGE_BYTES:
        logger.warning(
            "Local image %s exceeds max inline size (%d > %d bytes); skipping inline",
            image_id, len(raw_bytes), _MAX_RAW_IMAGE_BYTES,
        )
        return None
    raw_bytes, mime_type = _compact_if_oversized(raw_bytes, mime_type)
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


async def inline_local_image_urls_in_messages(messages: List[AIMessage]) -> List[AIMessage]:
    """Return messages with local/private LandPPT image URLs inlined as base64 data URLs."""
    needs_resolution = False
    for message in messages or []:
        if not isinstance(message.content, list):
            continue
        for part in message.content:
            if isinstance(part, ImageContent) and isinstance(part.image_url, dict):
                if extract_local_image_ref(part.image_url.get("url", "")) is not None:
                    needs_resolution = True
                    break
        if needs_resolution:
            break

    if not needs_resolution:
        return messages

    cache: Dict[str, Optional[str]] = {}
    resolved_messages: List[AIMessage] = []
    inlined_count = 0

    for message in messages:
        if not isinstance(message.content, list):
            resolved_messages.append(message)
            continue

        changed = False
        new_parts = []
        for part in message.content:
            if isinstance(part, ImageContent) and isinstance(part.image_url, dict):
                url = str(part.image_url.get("url") or "")
                if extract_local_image_ref(url) is not None:
                    if url not in cache:
                        cache[url] = await resolve_local_image_data_url(url)
                    data_url = cache[url]
                    if data_url:
                        new_image_url = dict(part.image_url)
                        new_image_url["url"] = data_url
                        new_parts.append(
                            ImageContent(
                                image_url=new_image_url,
                                content_type=getattr(part, "content_type", MessageContentType.IMAGE_URL),
                            )
                        )
                        changed = True
                        inlined_count += 1
                        continue
            new_parts.append(part)

        if changed:
            resolved_messages.append(message.model_copy(update={"content": new_parts}))
        else:
            resolved_messages.append(message)

    if inlined_count:
        logger.info("Inlined %d local image URL(s) as base64 data URLs for multimodal LLM request", inlined_count)
    return resolved_messages
