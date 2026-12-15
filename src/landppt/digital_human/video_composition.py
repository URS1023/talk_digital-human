"""1080p presentation + digital human video compositor & HTML slide screenshot helper.

Composites:
- Studio broadcast backdrop (1920x1080)
- Left PPT slide frame (1392x783 with green-screen keyed lecturer, or 1296x729 framed)
- Right QuickTalk HD presenter (green-screen chromakey + despill, or framed portrait)
- Bottom-left Chinese ASS subtitles (Microsoft YaHei)
- Also supports standalone talking-head video (with optional subtitles) when no slide background is used.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from typing import List, Optional

from PIL import Image, ImageDraw, ImageOps

from .client import DigitalHumanError
from .pointer import build_pointer_actions, resolve_pointer_visual, write_pointer_ass

logger = logging.getLogger(__name__)

WIDTH, HEIGHT = 1920, 1080


def check_ffmpeg_tools() -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise DigitalHumanError(503, "video_tools_missing", "生成视频需要本机安装 FFmpeg 和 ffprobe。")


def _run_cmd(directory: Path, command: List[str], timeout: int = 600) -> bytes:
    try:
        return subprocess.run(
            command,
            cwd=str(directory),
            capture_output=True,
            check=True,
            timeout=timeout,
        ).stdout
    except (subprocess.SubprocessError, OSError) as exc:
        stderr = ""
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            stderr = exc.stderr.decode("utf-8", errors="ignore")[-300:]
        logger.error("FFmpeg command failed: %s | stderr=%s", command[:6], stderr)
        raise DigitalHumanError(
            502,
            "video_encode_failed",
            "视频合成失败，请检查人物视频与音频后重试。",
        ) from exc


def _stage_png(slide: bytes, path: Path, keyed: bool) -> tuple[int, int, int, int]:
    texture = Image.new("RGB", (480, 270))
    draw = ImageDraw.Draw(texture)
    for x in range(480):
        for y in range(270):
            edge = math.exp(-((x - 12) / 118) ** 2)
            glow = math.exp(-((x - 394) / 155) ** 2 - ((y - 241) / 132) ** 2)
            ridge = (1 + math.cos(x * 0.31)) * 0.5
            light = 9 + 26 * edge + 18 * glow + ridge * (7 + 10 * edge)
            draw.point((x, y), (int(light * 0.66), int(light * 0.98), int(light * 1.24 + 6)))
    stage = texture.resize((WIDTH, HEIGHT), Image.Resampling.BICUBIC)
    with Image.open(BytesIO(slide)) as page:
        size = (1392, 783) if keyed else (1296, 729)
        scaled = ImageOps.contain(page.convert("RGB"), size, Image.Resampling.LANCZOS)
        x = 76 + (size[0] - scaled.width) // 2
        y = 104 + (806 - scaled.height) // 2
        drawing = ImageDraw.Draw(stage)
        drawing.rectangle((x + 3, y + 5, x + scaled.width + 2, y + scaled.height + 4), fill="#07141e")
        stage.paste(scaled, (x, y))
    stage.save(path)
    return x, y, scaled.width, scaled.height


def _ass_time(seconds: float) -> str:
    ticks = round(max(0.0, seconds) * 100)
    return f"{ticks // 360000}:{ticks // 6000 % 60:02d}:{ticks // 100 % 60:02d}.{ticks % 100:02d}"


def build_ass_subtitles(script: str, duration: float, *, margin_right: int = 405) -> str:
    clean = re.sub(r"\s+", " ", script or "").translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"})).strip()
    pieces = [part.strip() for part in re.findall(r"[^，。！？；,.!?;]+[，。！？；,.!?;]*", clean) if part.strip()]
    cues: List[str] = []
    for part in pieces:
        if cues and len(cues[-1]) + len(part) <= 28:
            cues[-1] += part
        else:
            cues.extend(part[idx : idx + 28] for idx in range(0, len(part), 28))
    if not cues:
        cues = [clean[:28] or " "]

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,43,&H00FFFFFF,&H00FFFFFF,&H00101D25,&H60070C12,-1,0,0,0,100,100,0,0,1,3,1,2,76,76,48,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    total = sum(len(c) for c in cues) or 1
    used = 0
    for cue in cues:
        start = duration * used / total
        used += len(cue)
        end = duration * used / total
        header += f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,{margin_right},0,,{cue}\n"
    return header


def probe_presenter_duration(directory: Path, presenter: Path) -> float:
    probe = json.loads(
        _run_cmd(
            directory,
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type",
                "-of",
                "json",
                presenter.name,
            ],
            timeout=30,
        )
    )
    duration = float((probe.get("format") or {}).get("duration") or 0)
    streams = probe.get("streams") or []
    if duration <= 0 or not any(s.get("codec_type") == "audio" for s in streams):
        raise DigitalHumanError(502, "video_audio_missing", "数字人口播片段没有可用音轨。")
    return duration


def compose_page(
    directory: Path,
    slide: Optional[bytes],
    presenter: Path,
    output: Path,
    script: str,
    keyed: bool,
    captions: bool,
    *,
    pointer_enabled: bool = False,
    pointer_shape: str = "hand",
    pointer_color: str = "auto",
    pointer_waypoints: Optional[List[dict]] = None,
) -> float:
    """Compose one PPT + digital human clip (or standalone digital human clip if slide is None)."""
    duration = probe_presenter_duration(directory, presenter)
    temporary = output.with_suffix(".tmp.mp4")

    if slide is None:
        # Standalone talking-head mode (1920x1080 canvas or direct transcode + optional subtitles)
        subtitle = output.with_suffix(".ass")
        if captions and script.strip():
            subtitle.write_text(build_ass_subtitles(script, duration, margin_right=76), encoding="utf-8")
            vf = (
                "scale=1920:1080:force_original_aspect_ratio=decrease,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x0d141c,"
                f"ass={subtitle.name},fps=25,format=yuv420p"
            )
        else:
            vf = (
                "scale=1920:1080:force_original_aspect_ratio=decrease,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x0d141c,fps=25,format=yuv420p"
            )
        _run_cmd(
            directory,
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-v",
                "error",
                "-i",
                presenter.name,
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-threads",
                "4",
                "-crf",
                "19",
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-b:a",
                "160k",
                temporary.name,
            ],
        )
        temporary.replace(output)
        return duration

    stage = output.with_suffix(".png")
    subtitle = output.with_suffix(".ass")
    slide_box = _stage_png(slide, stage, keyed)

    if keyed:
        person = (
            "crop=iw-4:ih-4:2:2,format=yuva420p,chromakey=0x6db653:0.08:0.025,"
            "despill=type=green,scale=-2:756[person]"
        )
        overlay = "overlay=1650-w/2:H-h"
    else:
        person = (
            "scale=423:752:force_original_aspect_ratio=decrease,"
            "pad=424:752:(ow-iw)/2:(oh-ih)/2:color=0x111f2a[person]"
        )
        overlay = "overlay=1432:135"

    filters = f"[1:v]{person};[0:v][person]{overlay}:eof_action=pass"
    if pointer_enabled and slide is not None and pointer_waypoints != []:
        ptr_ass = output.with_suffix(".ptr.ass")
        actions = build_pointer_actions(script, pointer_waypoints)
        visual = resolve_pointer_visual(pointer_shape, pointer_color, slide)
        write_pointer_ass(ptr_ass, actions, duration, visual, slide_box=slide_box)
        filters += f",ass={ptr_ass.name}"
    if captions and script.strip():
        subtitle.write_text(build_ass_subtitles(script, duration, margin_right=405), encoding="utf-8")
        filters += f",ass={subtitle.name}"
    filters += ",fps=25,format=yuv420p[out]"

    _run_cmd(
        directory,
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-filter_complex_threads",
            "2",
            "-loop",
            "1",
            "-framerate",
            "25",
            "-i",
            stage.name,
            "-i",
            presenter.name,
            "-filter_complex",
            filters,
            "-map",
            "[out]",
            "-map",
            "1:a:0",
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-threads",
            "4",
            "-crf",
            "19",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            "160k",
            temporary.name,
        ],
    )
    temporary.replace(output)
    return duration


def join_pages(directory: Path, parts: List[Path], output: Path) -> None:
    playlist = directory / "pages.ffconcat"
    playlist.write_text("".join(f"file '{part.name}'\n" for part in parts), encoding="ascii")
    _run_cmd(
        directory,
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            playlist.name,
            "-map",
            "0",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(output),
        ],
    )


async def _inline_local_images_in_html(html: str) -> str:
    """Replace local `/api/image/view/...` URLs with inline data URLs before Playwright screenshot."""
    from ..ai.local_image_resolver import resolve_local_image_data_url

    pattern = re.compile(r"""(?:https?://(?:127\.0\.0\.1|localhost)(?::\d+)?)?/api/image/view/[^"'\s)]+""")
    matches = sorted(set(pattern.findall(html or "")), key=len, reverse=True)
    result = html or ""
    for url in matches:
        try:
            data_url = await resolve_local_image_data_url(url)
            if data_url:
                result = result.replace(url, data_url)
        except Exception:
            continue
    return result


def render_html_slide_to_png(html_content: str, title: str = "") -> bytes:
    """Render a LandPPT 1280x720 HTML/SVG slide into PNG bytes via Playwright."""
    try:
        inlined = asyncio.run(_inline_local_images_in_html(html_content))
    except Exception:
        inlined = html_content or ""

    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
                page.set_content(inlined, wait_until="load", timeout=15000)
                page.evaluate("document.fonts.ready")
                page.wait_for_timeout(350)
                if page.evaluate("Array.from(document.images).some(img => !img.complete || !img.naturalWidth)"):
                    raise ValueError("A slide image did not load")
                if not page.evaluate("""() => Boolean(document.body?.innerText.trim()
                      || document.querySelector('img,svg,canvas,video')
                      || Array.from(document.querySelectorAll('body,body *')).some(
                         n => getComputedStyle(n).backgroundImage !== 'none'))"""):
                    raise ValueError("Slide content is empty")
                return page.screenshot(type="png")
            finally:
                browser.close()
    except Exception as exc:
        logger.warning("Could not capture slide image (%s)", type(exc).__name__)
        raise DigitalHumanError(
            422, "slide_render_failed", "未能渲染课件画面，请检查页面素材和浏览器渲染环境后重试。"
        ) from exc
