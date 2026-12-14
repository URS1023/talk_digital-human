"""Synthesize narration and compose lesson videos."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
from pathlib import Path

from landppt.eduslide.course_builder import api, config


def synthesize(
    text: str,
    output: Path,
    api_key: str,
    model: str,
    voice: str,
    voice_prompt: str,
) -> None:
    response = api.post_with_retries(
        "Mimo",
        config.MIMO_TTS_URL,
        headers={"api-key": api_key, "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {"role": "user", "content": voice_prompt},
                {"role": "assistant", "content": text},
            ],
            "audio": {"format": "wav", "voice": voice},
        },
        timeout=config.MIMO_TIMEOUT_SECONDS,
    )
    api.api_error(response, "Mimo")
    data = response.json()
    try:
        audio = data["choices"][0]["message"]["audio"]["data"]
    except (KeyError, IndexError, TypeError) as error:
        raise RuntimeError(f"Unexpected Mimo response: {data}") from error
    if not isinstance(audio, str):
        raise RuntimeError("Mimo response did not include base64 audio data.")
    if "," in audio and audio.startswith("data:"):
        audio = audio.split(",", 1)[1]
    output.write_bytes(base64.b64decode(audio))


def ffmpeg_executable() -> str:
    configured = os.getenv('FFMPEG_BINARY') or os.getenv('IMAGEIO_FFMPEG_EXE')
    if configured:
        if not Path(configured).is_file():
            raise RuntimeError('Configured FFmpeg executable does not exist.')
        return configured
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError as error:
        raise RuntimeError("Need FFmpeg in PATH or install imageio-ffmpeg.") from error


def compose_video(slides, audios, output, work, cues=None):
    from landppt.eduslide.course_builder.video_render import render_video
    return render_video(slides, audios, output, work, cues)


__all__ = ["compose_video", "ffmpeg_executable", "synthesize"]
