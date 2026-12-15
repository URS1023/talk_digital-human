"""Unified brand watermark engine ported from ai_talk.

Generates crisp diagonal staggered CJK watermarks with light outline stroke (legible on both
light and dark courseware backgrounds) for:
- Real-time PNG preview (`/api/distribution/watermark-preview`)
- Watermarked slide image streaming (`/api/public/share/ppt/{token}/slide/{idx}.png`)
- Cached FFmpeg MP4 video burn-in (`/api/public/share/video/{token}/stream`)
"""

from __future__ import annotations

import json
import os
import subprocess
import unicodedata
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Tuple
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, Field, field_validator


class WatermarkStyle(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    enabled: bool = True
    text: str = Field(default="云天智慧", min_length=1, max_length=24)
    opacity: float = Field(default=0.09, ge=0.02, le=0.35)
    spacing: int = Field(default=100, ge=65, le=200)
    size: int = Field(default=24, ge=14, le=42)

    @field_validator("text")
    @classmethod
    def _single_line_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return "云天智慧"
        if any(unicodedata.category(ch) in {"Cc", "Cf", "Zl", "Zp"} for ch in cleaned):
            raise ValueError("水印文字须为单行")
        return cleaned

    @property
    def cache_key(self) -> str:
        if not self.enabled:
            return "off"
        return sha256(self.model_dump_json().encode("utf-8")).hexdigest()[:16]


DEFAULT_WATERMARK = WatermarkStyle()


@lru_cache(maxsize=1)
def _find_cjk_font() -> str | None:
    candidates = (
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/wqy-microhei/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
    )
    for path in candidates:
        if Path(path).is_file():
            return path
    return None


def _load_font(px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_path = _find_cjk_font()
    if font_path:
        try:
            return ImageFont.truetype(font_path, max(8, px))
        except Exception:
            pass
    return ImageFont.load_default()


@lru_cache(maxsize=32)
def _build_tile(width: int, style: WatermarkStyle) -> Image.Image:
    scale = max(0.35, width / 1280.0)
    step_w = max(64, round(428 * scale * style.spacing / 100.0))
    step_h = max(48, round(302 * scale * style.spacing / 100.0))
    font_px = max(10, round(style.size * scale))
    font = _load_font(font_px)

    try:
        text_w = round(font.getlength(style.text)) + 24
    except Exception:
        text_w = max(60, len(style.text) * font_px + 24)
    stamp_w = max(24, text_w)
    stamp_h = max(24, round(font_px * 2.4))

    stamp = Image.new("RGBA", (stamp_w, stamp_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(stamp)
    alpha_fg = max(4, min(220, round(255 * style.opacity)))
    alpha_stroke = max(6, min(230, round(255 * min(0.45, style.opacity * 1.45))))
    stroke = max(1, round(scale))
    draw.text(
        (stamp.width / 2, stamp.height / 2),
        style.text,
        font=font,
        anchor="mm",
        fill=(34, 50, 66, alpha_fg),
        stroke_width=stroke,
        stroke_fill=(255, 255, 255, alpha_stroke),
    )
    bounds = stamp.getbbox()
    if bounds:
        stamp = stamp.crop(bounds).rotate(23, resample=Image.Resampling.BICUBIC, expand=True)
    stamp.thumbnail((max(8, int(step_w * 0.56)), max(8, int(step_h * 0.48))), Image.Resampling.LANCZOS)

    tile = Image.new("RGBA", (step_w, step_h), (0, 0, 0, 0))
    for rx, ry in ((0.256, 0.234), (0.752, 0.739)):
        tile.alpha_composite(
            stamp,
            (round(step_w * rx - stamp.width / 2), round(step_h * ry - stamp.height / 2)),
        )
    return tile


def render_watermark_layer(width: int, height: int, style: WatermarkStyle = DEFAULT_WATERMARK) -> Image.Image:
    w = max(16, int(width))
    h = max(16, int(height))
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if not style.enabled:
        return overlay
    tile = _build_tile(w, style)
    for y in range(0, h, tile.height):
        for x in range(0, w, tile.width):
            overlay.paste(tile, (x, y))
    return overlay


@lru_cache(maxsize=32)
def render_watermark_preview_png(style: WatermarkStyle, width: int = 860, height: int = 484) -> bytes:
    buf = BytesIO()
    render_watermark_layer(width, height, style).save(buf, format="PNG", compress_level=4)
    return buf.getvalue()


def apply_watermark_to_image_bytes(raw_png: bytes, style: WatermarkStyle) -> bytes:
    if not style.enabled:
        return raw_png
    with Image.open(BytesIO(raw_png)) as original:
        rgba = original.convert("RGBA")
        marked = Image.alpha_composite(rgba, render_watermark_layer(rgba.width, rgba.height, style))
    out = BytesIO()
    marked.save(out, format="PNG", compress_level=4)
    return out.getvalue()


def _probe_video_dimensions(video_path: Path) -> Tuple[int, int]:
    try:
        raw = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "json",
                str(video_path),
            ],
            capture_output=True,
            check=True,
            timeout=20,
        ).stdout
        streams = json.loads(raw).get("streams") or []
        if streams:
            w = int(streams[0].get("width") or 1920)
            h = int(streams[0].get("height") or 1080)
            return max(16, w), max(16, h)
    except Exception:
        pass
    return 1920, 1080


def _watermark_cache_dir() -> Path:
    custom = (os.getenv("LANDPPT_WATERMARK_CACHE_DIR") or "").strip()
    if custom:
        root = Path(custom)
    else:
        root = Path("temp") / "distribution_watermarks"
    root.mkdir(parents=True, exist_ok=True)
    return root


def apply_watermark_to_mp4(src_mp4: Path, style: WatermarkStyle, *, dst_mp4: Path | None = None) -> Path:
    """Burn tiled brand watermark onto an MP4 video, reusing cached output by source mtime+style hash."""
    if not style.enabled:
        return src_mp4

    stat = src_mp4.stat()
    if dst_mp4 is None:
        sig = sha256(
            f"{src_mp4.resolve()}:{stat.st_mtime_ns}:{stat.st_size}:{style.cache_key}".encode("utf-8")
        ).hexdigest()[:20]
        dst_mp4 = _watermark_cache_dir() / f"wm_{sig}.mp4"

    if dst_mp4.is_file() and dst_mp4.stat().st_size > 1024:
        return dst_mp4

    dst_mp4.parent.mkdir(parents=True, exist_ok=True)
    width, height = _probe_video_dimensions(src_mp4)
    # Each request owns its scratch files, including concurrent previews of the same asset.
    nonce = uuid4().hex
    overlay_png = dst_mp4.with_suffix(f".{nonce}.overlay.png")
    tmp_mp4 = dst_mp4.with_suffix(f".{nonce}.tmp.mp4")

    try:
        render_watermark_layer(width, height, style).save(overlay_png, format="PNG")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                "-i",
                str(src_mp4),
                "-i",
                str(overlay_png),
                "-filter_complex",
                "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[out]",
                "-map",
                "[out]",
                "-map",
                "0:a?",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-c:a",
                "copy",
                "-movflags",
                "+faststart",
                str(tmp_mp4),
            ],
            check=True,
            capture_output=True,
            timeout=180,
        )
        if not dst_mp4.is_file() or dst_mp4.stat().st_size <= 1024:
            tmp_mp4.replace(dst_mp4)
    finally:
        overlay_png.unlink(missing_ok=True)
        if tmp_mp4.exists():
            tmp_mp4.unlink(missing_ok=True)

    return dst_mp4
