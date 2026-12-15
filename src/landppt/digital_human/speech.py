"""Opt-in Edge speech for the lightweight video track. Never send voice samples."""

from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

from .client import DigitalHumanError

EDGE_VOICES = {
    "edge-xiaoxiao": "zh-CN-XiaoxiaoNeural",
    "edge-yunxi": "zh-CN-YunxiNeural",
    "edge-jenny": "en-US-JennyNeural",
}


def edge_audio(text: str, voice_id: str, speed: float) -> bytes:
    """Use a job's frozen text, independent of any subsequent changes to the source script."""
    if voice_id not in EDGE_VOICES:
        raise DigitalHumanError(422, "invalid_edge_voice", "请选择可用的在线配音。")
    voice = EDGE_VOICES[voice_id]
    rate = f"{round((max(0.7, min(1.3, speed)) - 1) * 100):+d}%"

    async def speak(path: Path):
        from edge_tts import Communicate

        speaker = Communicate(text=text, voice=voice, rate=rate)
        await asyncio.wait_for(speaker.save(str(path)), timeout=100)

    try:
        with tempfile.TemporaryDirectory(prefix="courseware-narration-") as temp:
            mp3, wav = Path(temp) / "voice.mp3", Path(temp) / "voice.wav"
            asyncio.run(speak(mp3))
            subprocess.run(
                ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(mp3),
                 "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
                check=True, capture_output=True, timeout=60,
            )
            return wav.read_bytes()
    except Exception:
        # Some transport exceptions include a complete signed WebSocket URL.
        raise DigitalHumanError(503, "edge_speech_failed", "在线配音未完成，请检查网络，或更换音色后重试。") from None
