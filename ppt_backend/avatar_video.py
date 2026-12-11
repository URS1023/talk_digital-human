"""Client for Digital Human Studio video and voice providers."""

from __future__ import annotations

import os
import re
from pathlib import Path

import httpx

from ppt_backend.storage import Problem

TTS_MODEL = "tts-qwen3-local"
VIDEO_MODEL = "video-quicktalk-local"
MIMO_PROVIDER = "xiaomi_mimo_tts"
SAFE_ID = re.compile(r"[a-zA-Z0-9_-]{1,100}")


def service_url() -> str:
    return os.getenv("PPT_AVATAR_URL", "").strip().rstrip("/")


class AvatarStudio:
    def __init__(self) -> None:
        if not (url := service_url()):
            raise Problem(503, "avatar_unconfigured", "请先配置数字人服务地址 PPT_AVATAR_URL。")
        self.client = httpx.Client(base_url=url, timeout=httpx.Timeout(12, read=90), trust_env=False)

    def __enter__(self) -> AvatarStudio:
        return self

    def __exit__(self, *_args) -> None:
        self.client.close()

    def request(self, path: str, method: str = "GET", **kwargs) -> httpx.Response:
        try:
            response = self.client.request(method, f"/api/{path}", **kwargs)
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise Problem(404, "avatar_item_missing", "数字人服务中找不到这项资源。") from exc
            raise Problem(502, "avatar_rejected", "数字人服务未接受请求，请检查素材和模型状态。") from exc
        except httpx.RequestError as exc:
            raise Problem(503, "avatar_unavailable", "连接数字人服务超时或中断。") from exc

    def get(self, path: str):
        return self.request(path).json()

    def submit(self, title: str, script: str, settings: dict) -> str:
        fields = {
            "title": title, "source_text": script, "avatar_id": settings["avatar_id"],
            "voice_id": settings["voice_id"], "tts_model_id": settings.get("tts_model_id", TTS_MODEL),
            "video_model_id": VIDEO_MODEL,
            "speech_rate": str(settings["speech_rate"]), "subtitle_enabled": "false",
        }
        result = self.request("videos/jobs", "POST", files={key: (None, value) for key, value in fields.items()}).json()
        return result["id"]

    def find_submission(self, title: str) -> str | None:
        return next((item["id"] for item in self.get("videos/jobs") if item.get("title") == title), None)

    def download(self, job_id: str, destination: Path) -> None:
        temporary = destination.with_suffix(".part")
        try:
            with self.client.stream("GET", f"/api/videos/jobs/{job_id}/video") as response:
                response.raise_for_status()
                with temporary.open("wb") as output:
                    for chunk in response.iter_bytes():
                        output.write(chunk)
            temporary.replace(destination)
        except httpx.HTTPError as exc:
            raise Problem(502, "avatar_download", "数字人口播片段下载失败。") from exc
        finally:
            temporary.unlink(missing_ok=True)


def public_item(item: dict, fields: tuple[str, ...]) -> dict:
    return {field: item.get(field) for field in fields}


def mimo_model(rows: list[dict]) -> dict | None:
    return next((row for row in rows if row["category"] == "tts" and row["provider"] == MIMO_PROVIDER), None)


def voice_model(studio: AvatarStudio, voice: dict) -> str:
    if voice["tts_provider"] != MIMO_PROVIDER:
        return TTS_MODEL
    model = mimo_model(studio.get("models"))
    if not model or not model["enabled"] or not model["has_api_key"]:
        raise Problem(409, "mimo_unavailable", "请在模型中心启用已配置 API 密钥的 MiMo TTS。")
    return model["id"]


def library_items(studio: AvatarStudio, kind: str, owned: set[str]) -> list[dict]:
    """Expose shared library items and this workspace's own uploads."""
    rows = studio.get(kind)
    if kind == "avatars":
        return [
            dict(public_item(row, ("id", "name", "gender", "media_type", "default_voice_id", "description")),
                 green_screen="绿幕" in row["name"])
            for row in rows if row["source_type"] in {"builtin", "cloud_download"} or row["id"] in owned
        ]
    return [
        public_item(row, ("id", "name", "gender", "language", "duration_sec", "tts_provider"))
        for row in rows if (
            row["tts_provider"] == "qwen3_tts_local" and (row["source_type"] == "system_clone" or row["id"] in owned)
            or row["tts_provider"] == MIMO_PROVIDER and row["source_type"] == "api_preset"
        )
    ]
