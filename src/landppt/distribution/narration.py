"""Match audio to the approved script and store only media from the published selection."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import insert, select

from ..database.models import NarrationAudio
from ..services.narration_service import _hash_for_tts
from .models import PublishedMedia


MIME = {
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
    ".flac": "audio/flac", ".ogg": "audio/ogg",
}


def _cues(raw):
    try:
        items = json.loads(raw or "[]")
        return [
            {"start_ms": int(item["start_ms"]), "end_ms": int(item["end_ms"]), "text": item["text"]}
            for item in items if isinstance(item, dict) and isinstance(item.get("text"), str)
        ]
    except (TypeError, ValueError, KeyError):
        return []


def _same_words(cues, text):
    """Provider-specific hashes include model configuration. Require verbatim cue text in that case."""
    normalize = lambda s: re.sub(r"\s+", "", s)
    return bool(cues and text and normalize("".join(cue["text"] for cue in cues)) == normalize(text))


def deck_recordings(db, project_id, scripts):
    matches = {}
    for row in db.scalars(select(NarrationAudio).where(
        NarrationAudio.project_id == project_id
    ).order_by(NarrationAudio.updated_at.desc())):
        script = scripts.get(row.slide_index)
        if row.slide_index in matches or not script or script.language != row.language:
            continue
        text = (script.script_content or "").strip()
        if not text or not row.file_path:
            continue
        path = Path(row.file_path)
        if path.suffix.lower() not in MIME or not path.is_file():
            continue
        digest = _hash_for_tts(provider=row.provider, language=row.language, voice=row.voice, rate=row.rate, text=text)
        cues = _cues(row.cues_json)
        same = _same_words(cues, text)
        if digest == row.content_hash or same:
            matches[row.slide_index] = (path, cues if same else [])
    return matches


def job_recording(folder: Path, position: int):
    for name in (f"audio-{position:02}.wav", f"page-{position:02}.mp4"):
        path = folder / name
        if path.is_file() and path.stat().st_size:
            return path, []
    return None, []


def store_audio(db, policy_id, index, path):
    if path.suffix.lower() == ".mp4":
        try:
            result = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vn", "-map", "0:a:0",
                 "-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", "pipe:1"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise HTTPException(409, "无法提取本页配音，请检查成片音轨及本机音视频服务") from exc
        content, mime = result.stdout, "audio/mpeg"
    else:
        content, mime = path.read_bytes(), MIME[path.suffix.lower()]
        if content[:3] == b"ID3" or content[:2] in (b"\xff\xfb", b"\xff\xf3"):
            mime = "audio/mpeg"
    if not content:
        raise HTTPException(409, "配音文件为空，请重新生成后再发布")
    db.execute(insert(PublishedMedia).values(
        policy_id=policy_id, position=index, kind="audio", mime=mime, content=content,
    ))
