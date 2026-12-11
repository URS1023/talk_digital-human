"""Compose slide images and talking-head clips into a 1080p presentation video."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from ppt_backend.storage import Problem

WIDTH, HEIGHT = 1920, 1080


def check_tools() -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise Problem(503, "video_tools_missing", "生成视频需要 FFmpeg 和 ffprobe。")


def _run(directory: Path, command: list[str], timeout: int = 600) -> bytes:
    try:
        return subprocess.run(command, cwd=directory, capture_output=True, check=True, timeout=timeout).stdout
    except (subprocess.SubprocessError, OSError) as exc:
        raise Problem(502, "video_encode_failed", "视频合成失败，请检查人物视频和 FFmpeg 配置。") from exc


def _stage_png(slide: bytes, path: Path, keyed: bool) -> None:
    from io import BytesIO

    texture = Image.new("RGB", (480, 270))
    draw = ImageDraw.Draw(texture)
    for x in range(480):
        for y in range(270):
            edge = math.exp(-((x - 12) / 118) ** 2)
            glow = math.exp(-((x - 394) / 155) ** 2 - ((y - 241) / 132) ** 2)
            ridge = (1 + math.cos(x * 0.31)) * 0.5
            light = 9 + 26 * edge + 18 * glow + ridge * (7 + 10 * edge)
            draw.point((x, y), (int(light * .66), int(light * .98), int(light * 1.24 + 6)))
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


def _ass_time(seconds: float) -> str:
    ticks = round(seconds * 100)
    return f"{ticks // 360000}:{ticks // 6000 % 60:02d}:{ticks // 100 % 60:02d}.{ticks % 100:02d}"


def _captions(script: str, duration: float) -> str:
    clean = re.sub(r"\s+", " ", script).translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"}))
    pieces = [part.strip() for part in re.findall(r"[^，。！？；,.!?;]+[，。！？；,.!?;]*", clean) if part.strip()]
    cues: list[str] = []
    for part in pieces:
        if cues and len(cues[-1]) + len(part) <= 28:
            cues[-1] += part
        else:
            cues.extend(part[index:index + 28] for index in range(0, len(part), 28))
    if not cues:
        cues = [clean[:28]]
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
    total = sum(map(len, cues)) or 1
    used = 0
    for cue in cues:
        start = duration * used / total
        used += len(cue)
        end = duration * used / total
        header += f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,405,0,,{cue}\n"
    return header


def compose_page(directory: Path, slide: bytes, presenter: Path, output: Path,
                 script: str, keyed: bool, captions: bool) -> float:
    probe = json.loads(_run(directory, [
        "ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
        "-of", "json", presenter.name,
    ], 30))
    duration = float(probe["format"]["duration"])
    if duration <= 0 or not any(stream["codec_type"] == "audio" for stream in probe["streams"]):
        raise Problem(502, "video_audio_missing", "数字人口播片段没有可用音轨。")
    stage, subtitle = output.with_suffix(".png"), output.with_suffix(".ass")
    _stage_png(slide, stage, keyed)
    if keyed:
        person = ("crop=iw-4:ih-4:2:2,format=yuva420p,chromakey=0x6db653:0.08:0.025,"
                  "despill=type=green,scale=-2:756[person]")
        overlay = "overlay=1650-w/2:H-h"
    else:
        person = ("scale=423:752:force_original_aspect_ratio=decrease,"
                  "pad=424:752:(ow-iw)/2:(oh-ih)/2:color=0x111f2a[person]")
        overlay = "overlay=1432:135"
    filters = f"[1:v]{person};[0:v][person]{overlay}:eof_action=pass"
    if captions:
        subtitle.write_text(_captions(script, duration), encoding="utf-8")
        filters += f",ass={subtitle.name}"
    filters += ",fps=25,format=yuv420p[out]"
    temporary = output.with_suffix(".tmp.mp4")
    _run(directory, [
        "ffmpeg", "-nostdin", "-y", "-v", "error", "-filter_complex_threads", "2",
        "-loop", "1", "-framerate", "25", "-i", stage.name, "-i", presenter.name,
        "-filter_complex", filters, "-map", "[out]", "-map", "1:a:0", "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-threads", "4", "-crf", "19",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "160k", temporary.name,
    ])
    temporary.replace(output)
    return duration


def join_pages(directory: Path, parts: list[Path], output: Path) -> None:
    playlist = directory / "pages.ffconcat"
    playlist.write_text("".join(f"file '{part.name}'\n" for part in parts), encoding="ascii")
    _run(directory, ["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "concat", "-safe", "1",
                     "-i", playlist.name, "-map", "0", "-c", "copy", "-movflags", "+faststart", str(output)])
