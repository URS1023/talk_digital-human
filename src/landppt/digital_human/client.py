"""HTTP client for Digital Human Studio server (default: http://192.168.1.229:8600).

Supports Qwen 3 TTS, QuickTalk HD, and Xiaomi MiMo TTS via the LAN Digital Human Studio API.
Uses `trust_env=False` so local LAN requests bypass any system HTTP/SOCKS proxies.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx

DEFAULT_AVATAR_STUDIO_URL = "http://192.168.1.229:8600"
TTS_MODEL = "tts-qwen3-local"
VIDEO_MODEL = "video-quicktalk-local"
MIMO_PROVIDER = "xiaomi_mimo_tts"
SAFE_ID = re.compile(r"^[a-zA-Z0-9_-]{1,100}$")


class DigitalHumanError(RuntimeError):
    """Structured error carrying HTTP status code and machine code."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def get_avatar_service_url() -> str:
    raw = os.getenv("LANDPPT_AVATAR_URL")
    if raw is None:
        raw = os.getenv("PPT_AVATAR_URL")
    if raw is None:
        return DEFAULT_AVATAR_STUDIO_URL
    cleaned = raw.strip().rstrip("/")
    if cleaned.lower() in {"", "none", "off", "false", "disabled"}:
        return ""
    return cleaned


class AvatarStudioClient:
    """Synchronous httpx client for Digital Human Studio (intended for worker threads / to_thread)."""

    def __init__(self, base_url: Optional[str] = None) -> None:
        url = (base_url if base_url is not None else get_avatar_service_url()).rstrip("/")
        if not url:
            raise DigitalHumanError(503, "avatar_unconfigured", "数字人服务尚未启用，请联系管理员。")
        self.base_url = url
        self.client = httpx.Client(
            base_url=url,
            timeout=httpx.Timeout(12.0, read=120.0),
            trust_env=False,
        )

    def __enter__(self) -> "AvatarStudioClient":
        return self

    def __exit__(self, *_args: Any) -> None:
        self.client.close()

    def request(self, path: str, method: str = "GET", **kwargs: Any) -> httpx.Response:
        try:
            resp = self.client.request(method, f"/api/{path.lstrip('/')}", **kwargs)
            resp.raise_for_status()
            return resp
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise DigitalHumanError(404, "avatar_item_missing", "数字人服务中找不到这项资源。") from exc
            raise DigitalHumanError(
                502,
                "avatar_rejected",
                "数字人服务未能处理请求，请检查所选素材或联系管理员。",
            ) from exc
        except httpx.RequestError as exc:
            raise DigitalHumanError(
                503,
                "avatar_unavailable",
                "数字人服务暂时不可用，请稍后重试。",
            ) from exc

    def get_json(self, path: str) -> Any:
        response = self.request(path, timeout=2.5) if path == "health" else self.request(path)
        try:
            return response.json()
        except ValueError as exc:
            raise DigitalHumanError(503, "avatar_unavailable", "数字人算力节点暂时不可用。") from exc

    def submit_video(self, title: str, script: str, settings: Dict[str, Any]) -> str:
        fields = {
            "title": title,
            "source_text": script,
            "avatar_id": settings["avatar_id"],
            "voice_id": settings["voice_id"],
            "tts_model_id": settings.get("tts_model_id", TTS_MODEL),
            "video_model_id": VIDEO_MODEL,
            "speech_rate": str(settings.get("speech_rate", 1.0)),
            "subtitle_enabled": "false",
        }
        result = self.request(
            "videos/jobs",
            "POST",
            files={k: (None, v) for k, v in fields.items()},
        ).json()
        return str(result["id"])

    def find_submission(self, title: str) -> Optional[str]:
        rows = self.get_json("videos/jobs")
        if isinstance(rows, list):
            for item in rows:
                if isinstance(item, dict) and item.get("title") == title:
                    return str(item["id"])
        return None

    def download_video(self, remote_job_id: str, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        tmp = destination.with_suffix(".part")
        try:
            with self.client.stream("GET", f"/api/videos/jobs/{remote_job_id}/video") as resp:
                resp.raise_for_status()
                with tmp.open("wb") as out:
                    for chunk in resp.iter_bytes():
                        out.write(chunk)
            tmp.replace(destination)
        except httpx.HTTPError as exc:
            raise DigitalHumanError(502, "avatar_download", "数字人口播片段下载失败。") from exc
        finally:
            tmp.unlink(missing_ok=True)


def pick_fields(item: Dict[str, Any], fields: Tuple[str, ...]) -> Dict[str, Any]:
    return {f: item.get(f) for f in fields}


def find_mimo_model(rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return next(
        (r for r in rows if r.get("category") == "tts" and r.get("provider") == MIMO_PROVIDER),
        None,
    )


def resolve_voice_tts_model(studio: AvatarStudioClient, voice: Dict[str, Any]) -> str:
    if voice.get("tts_provider") != MIMO_PROVIDER:
        return TTS_MODEL
    model = find_mimo_model(studio.get_json("models"))
    if not model or not model.get("enabled") or not model.get("has_api_key"):
        raise DigitalHumanError(409, "mimo_unavailable", "所选音色暂不可用，请更换音色或联系管理员。")
    return str(model["id"])


def filter_library_items(
    studio: AvatarStudioClient,
    kind: str,
    owned_ids: Set[str],
) -> List[Dict[str, Any]]:
    """Expose shared built-in/cloud library items plus this user's own uploads."""
    rows = studio.get_json(kind)
    if not isinstance(rows, list):
        raise DigitalHumanError(502, "invalid_remote_library", "算力节点返回的素材列表格式无效，本地素材不受影响。")
    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        item_id = row.get("id")
        owned = isinstance(item_id, str) and item_id in owned_ids
        source = row.get("source_type")
        if kind == "avatars":
            if not owned and source not in ("builtin", "cloud_download"):
                continue
            item = pick_fields(row, ("id", "name", "gender", "media_type", "default_voice_id", "description"))
            green = row.get("green_screen")
            item["green_screen"] = green if isinstance(green, bool) else "绿幕" in str(row.get("name") or "")
        else:
            provider = row.get("tts_provider")
            if not (
                (provider == "qwen3_tts_local" and (source == "system_clone" or owned))
                or (provider == MIMO_PROVIDER and source == "api_preset")
            ):
                continue
            item = pick_fields(row, ("id", "name", "gender", "language", "duration_sec", "tts_provider", "ref_text"))
        items.append(item)
    return items
