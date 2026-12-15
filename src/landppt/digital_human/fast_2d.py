"""Fast 2D illustrated talking-head avatar engine ported from ai_talk.

Renders crisp 4x supersampled circular 2D avatars with 3 mouth states (closed / half / open)
driven by audio RMS energy at 12 FPS, bypassing GPU video rendering for seconds-fast output.
"""

from __future__ import annotations

import array
import json
import subprocess
from pathlib import Path
from threading import Lock
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from .client import DigitalHumanError
from .pointer import build_pointer_actions, resolve_pointer_visual, write_pointer_ass

_avatar_lock = Lock()
STEP = 1.0 / 12.0  # 12 Hz lip-sync update rate
AVATAR_SIZE = 240
_SUPERSAMPLE = 4

FAST_2D_AVATARS: Dict[str, Dict[str, object]] = {
    "girl": dict(name="小雅（知性女讲师）", bg=("#FFE3EC", "#FFB6CE"), skin="#FFDCC2", shade="#F5BFA0", hair="#5B3A36", hair2="#7A4E48", cloth="#6366F1", kind="girl"),
    "pro": dict(name="小林（商务男主播）", bg=("#D1F4E0", "#9BE7D2"), skin="#FFDCC2", shade="#F5BFA0", hair="#3D2B24", hair2="#5C4033", cloth="#1E293B", kind="boy"),
    "boy": dict(name="小明（清爽科普）", bg=("#DCEBFF", "#A9CBFF"), skin="#FFDCC2", shade="#F5BFA0", hair="#2D3340", hair2="#454C5C", cloth="#3B82F6", kind="boy"),
    "robot": dict(name="小智（AI 助教）", bg=("#D9F7EF", "#9BE7D2"), skin="#EEF2F7", shade="#C9D3E0", hair="#2B3445", hair2="#3A465C", cloth="#0EA5A4", kind="robot"),
}


def _grad(w: int, c1: str, c2: str) -> Image.Image:
    im = Image.new("RGB", (1, 2))
    im.putpixel((0, 0), tuple(int(c1[i : i + 2], 16) for i in (1, 3, 5)))
    im.putpixel((0, 1), tuple(int(c2[i : i + 2], 16) for i in (1, 3, 5)))
    return im.resize((w, w), Image.Resampling.BILINEAR)


def _draw_mouth(d: ImageDraw.ImageDraw, u: float, cx: float, y: float, state: int, color: str = "#8E3B46", inner: str = "#E8707F") -> None:
    if state == 0:
        d.arc([cx - 15 * u, (y - 12) * u, cx + 15 * u, (y + 8) * u], 25, 155, fill=color, width=int(3.5 * u))
    elif state == 1:
        d.chord([cx - 12 * u, (y - 6) * u, cx + 12 * u, (y + 12) * u], 0, 180, fill=color)
    else:
        d.ellipse([cx - 13 * u, (y - 6) * u, cx + 13 * u, (y + 18) * u], fill=color)
        d.ellipse([cx - 8 * u, (y + 7) * u, cx + 8 * u, (y + 17) * u], fill=inner)
        d.chord([cx - 11 * u, (y - 6) * u, cx + 11 * u, (y + 4) * u], 0, 180, fill="#FFFFFF")


def _draw_eye(d: ImageDraw.ImageDraw, u: float, x: float, y: float, lash: bool) -> None:
    d.ellipse([(x - 8) * u, (y - 9) * u, (x + 8) * u, (y + 9) * u], fill="#FFFFFF")
    d.ellipse([(x - 6) * u, (y - 7) * u, (x + 6) * u, (y + 8) * u], fill="#3A2A2A")
    d.ellipse([(x - 3.5) * u, (y - 4) * u, (x + 3.5) * u, (y + 4) * u], fill="#1B1313")
    d.ellipse([(x - 4) * u, (y - 6) * u, x * u, (y - 2) * u], fill="#FFFFFF")
    if lash:
        d.arc([(x - 9) * u, (y - 11) * u, (x + 9) * u, (y + 7) * u], 200, 340, fill="#2B1B1B", width=int(2.5 * u))


def _render_avatar_state(key: str, state: int) -> Image.Image:
    spec = FAST_2D_AVATARS.get(key, FAST_2D_AVATARS["girl"])
    w = AVATAR_SIZE * _SUPERSAMPLE
    u = w / 240.0
    canvas = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    layer = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    bg = spec["bg"]
    layer.paste(_grad(w, bg[0], bg[1]), (0, 0))  # type: ignore[index]
    d = ImageDraw.Draw(layer)
    cx = 120 * u

    if spec["kind"] == "robot":
        d.rounded_rectangle([40 * u, 176 * u, 200 * u, 290 * u], radius=int(40 * u), fill=str(spec["cloth"]))
        d.rounded_rectangle([cx - 16 * u, 154 * u, cx + 16 * u, 186 * u], radius=int(6 * u), fill=str(spec["shade"]))
        d.line([cx, 50 * u, cx, 30 * u], fill=str(spec["hair"]), width=int(5 * u))
        d.ellipse([cx - 9 * u, 18 * u, cx + 9 * u, 36 * u], fill="#FF6B6B")
        for ex in (52, 188):
            d.rounded_rectangle([(ex - 9) * u, 98 * u, (ex + 9) * u, 134 * u], radius=int(8 * u), fill=str(spec["cloth"]))
        d.rounded_rectangle([60 * u, 50 * u, 180 * u, 168 * u], radius=int(34 * u), fill=str(spec["skin"]))
        d.rounded_rectangle([72 * u, 74 * u, 168 * u, 150 * u], radius=int(22 * u), fill=str(spec["hair"]))
        for ex in (98, 142):
            d.rounded_rectangle([(ex - 9) * u, 92 * u, (ex + 9) * u, 114 * u], radius=int(9 * u), fill="#5CF2D0")
            d.ellipse([(ex - 5) * u, 94 * u, (ex - 1) * u, 99 * u], fill="#FFFFFF")
        _draw_mouth(d, u, cx, 128, state, color="#5CF2D0", inner="#1F7F6C")
    else:
        girl = spec["kind"] == "girl"
        if girl:
            d.rounded_rectangle([44 * u, 46 * u, 196 * u, 215 * u], radius=int(58 * u), fill=str(spec["hair"]))
        d.rounded_rectangle([40 * u, 176 * u, 200 * u, 290 * u], radius=int(44 * u), fill=str(spec["cloth"]))
        d.polygon([(cx - 22 * u, 176 * u), (cx + 22 * u, 176 * u), (cx, 206 * u)], fill=str(spec["skin"]))
        d.rounded_rectangle([cx - 15 * u, 150 * u, cx + 15 * u, 186 * u], radius=int(8 * u), fill=str(spec["shade"]))
        for ex in (62, 178):
            d.ellipse([(ex - 9) * u, 100 * u, (ex + 9) * u, 130 * u], fill=str(spec["skin"]))
        d.rounded_rectangle([66 * u, 52 * u, 174 * u, 168 * u], radius=int(54 * u), fill=str(spec["skin"]))
        if girl:
            d.pieslice([60 * u, 40 * u, 180 * u, 150 * u], 180, 360, fill=str(spec["hair"]))
            d.pieslice([64 * u, 56 * u, 150 * u, 122 * u], 180, 270, fill=str(spec["hair"]))
        else:
            d.pieslice([62 * u, 38 * u, 178 * u, 150 * u], 180, 360, fill=str(spec["hair"]))
        for ex in (97, 143):
            d.arc([(ex - 11) * u, 92 * u, (ex + 11) * u, 108 * u], 200, 340, fill=str(spec["hair2"]), width=int(3 * u))
        _draw_eye(d, u, 97, 116, girl)
        _draw_eye(d, u, 143, 116, girl)
        for ex in (82, 158):
            d.ellipse([(ex - 9) * u, 132 * u, (ex + 9) * u, 144 * u], fill="#FF9AA244")
        _draw_mouth(d, u, cx, 152, state)

    mask = Image.new("L", (w, w), 0)
    ImageDraw.Draw(mask).ellipse([6 * u, 6 * u, 234 * u, 234 * u], fill=255)
    canvas.paste(layer, (0, 0), mask)
    ImageDraw.Draw(canvas).ellipse([6 * u, 6 * u, 234 * u, 234 * u], outline="#FFFFFF", width=int(5 * u))
    return canvas.resize((AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)


def ensure_avatar_pngs(cache_dir: Path, avatar_key: str) -> Tuple[Path, Path, Path]:
    key = avatar_key if avatar_key in FAST_2D_AVATARS else "girl"
    cache_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for st in (0, 1, 2):
        p = cache_dir / f"fast2d_{key}_{st}.png"
        with _avatar_lock:
            if not p.is_file():
                pending = p.with_suffix(".pending.png")
                _render_avatar_state(key, st).save(pending)
                pending.replace(p)
        paths.append(p)
    return paths[0], paths[1], paths[2]


def extract_mouth_states(audio_path: Path) -> List[int]:
    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio_path), "-f", "s16le", "-ac", "1", "-ar", "8000", "-"],
        capture_output=True,
        check=True,
    ).stdout
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) // 2 * 2])
    win = max(1, int(8000 * STEP))
    rms: List[float] = []
    for idx in range(0, len(samples), win):
        seg = samples[idx : idx + win]
        rms.append((sum(x * x for x in seg) / max(len(seg), 1)) ** 0.5)
    peak = max(rms) if rms else 1.0
    if peak <= 1e-6:
        peak = 1.0
    return [0 if (r / peak) < 0.12 else 1 if (r / peak) < 0.38 else 2 for r in rms] or [0]


def probe_audio_duration(audio_path: Path) -> float:
    raw = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(audio_path)],
        capture_output=True,
        check=True,
    ).stdout
    dur = float((json.loads(raw).get("format") or {}).get("duration") or 0.0)
    if dur <= 0:
        raise DigitalHumanError(502, "audio_duration_invalid", "合成音频时长异常，无法生成 2D 讲解视频。")
    return dur


def compose_fast_2d_page(
    directory: Path,
    slide_png: Optional[bytes],
    audio_path: Path,
    output: Path,
    script: str,
    *,
    avatar_key: str = "girl",
    captions: bool = True,
    pointer_enabled: bool = True,
    pointer_shape: str = "hand",
    pointer_color: str = "auto",
    pointer_waypoints: Optional[Sequence[Dict[str, object]]] = None,
) -> float:
    """Compose a 1080p slide + 2D RMS lip-synced circular avatar + smart hand pointer + ASS subtitles."""
    from .video_composition import _run_cmd, _stage_png, build_ass_subtitles

    duration = probe_audio_duration(audio_path)
    states = extract_mouth_states(audio_path)
    av_paths = ensure_avatar_pngs(directory / "_avatars", avatar_key)

    runs: List[List[object]] = []
    for st in states:
        if runs and runs[-1][0] == st:
            runs[-1][1] = float(runs[-1][1]) + STEP
        else:
            runs.append([st, STEP])
    concat_lines: List[str] = []
    for st, d in runs:
        concat_lines.append(f"file '{av_paths[int(st)].resolve().as_posix()}'")
        concat_lines.append(f"duration {float(d):.4f}")
    concat_lines.append(f"file '{av_paths[0].resolve().as_posix()}'")
    av_list = directory / f"{output.stem}_av.ffconcat"
    av_list.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    # Build 1920x1080 background slide stage
    stage = output.with_suffix(".png")
    if slide_png:
        slide_box = _stage_png(slide_png, stage, keyed=True)
    else:
        blank = Image.new("RGB", (1920, 1080), (16, 26, 44))
        blank.save(stage)
        slide_box = (120, 120, 1680, 840)

    filters = "[1:v]scale=260:260,format=rgba[av];[0:v][av]overlay=1590:760:eof_action=pass"
    if pointer_enabled and slide_png and pointer_waypoints != []:
        ptr_ass = output.with_suffix(".ptr.ass")
        actions = build_pointer_actions(script, pointer_waypoints)
        visual = resolve_pointer_visual(pointer_shape, pointer_color, slide_png)
        write_pointer_ass(ptr_ass, actions, duration, visual, slide_box=slide_box)
        filters += f",ass={ptr_ass.name}"

    if captions and script.strip():
        sub_ass = output.with_suffix(".ass")
        sub_ass.write_text(build_ass_subtitles(script, duration, margin_right=360), encoding="utf-8")
        filters += f",ass={sub_ass.name}"

    filters += ",fps=25,format=yuv420p[out]"
    temporary = output.with_suffix(".tmp.mp4")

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
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            av_list.name,
            "-i",
            audio_path.name,
            "-filter_complex",
            filters,
            "-map",
            "[out]",
            "-map",
            "2:a:0",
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
