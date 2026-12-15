"""Small read-only probes for the tools a creator can actually use."""

from __future__ import annotations

import asyncio
import os
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, Depends, Response

from ..auth.middleware import get_current_user_required
from ..database.models import User
from ..digital_human.client import AvatarStudioClient, get_avatar_service_url
from ..eduslide.mineru_http import check_mineru_health, get_mineru_web_url
from ..eduslide.router import _resolve_user_model_defaults
from ..web.route_modules.support import _apply_no_store_headers

router = APIRouter()


def _renderer() -> str:
    spool = os.environ.get("LANDPPT_PPTX_RENDER_SPOOL")
    if not spool or not Path(spool).is_dir():
        return "unconfigured"
    deadline = Path(os.environ.get("LANDPPT_PPTX_RENDER_HEALTH_FILE") or
                    Path(tempfile.gettempdir()) / "landppt-pptx-renderer.deadline")
    try:
        return "online" if float(deadline.read_text(encoding="ascii")) > time.monotonic() else "offline"
    except (OSError, ValueError):
        # A container may expose a spool but keep the worker's heartbeat private.
        return "unverified"


def _avatar() -> str:
    if not get_avatar_service_url():
        return "unconfigured"
    with AvatarStudioClient() as client:
        health = client.request("health", timeout=2.5).json()
    return "online" if health.get("status") == "ok" else "offline"


def _textbook() -> str:
    if not get_mineru_web_url():
        return "unconfigured"
    report = check_mineru_health(timeout=2.5)
    return "online" if report.get("reachable") else "offline"


async def _probe(fn) -> str:
    try:
        return await asyncio.wait_for(asyncio.to_thread(fn), timeout=3.5)
    except Exception:
        return "offline"


@router.get("/api/workspace/availability")
async def availability(response: Response, user: User = Depends(get_current_user_required)):
    _apply_no_store_headers(response)
    renderer, avatar, textbook, config = await asyncio.gather(
        _probe(_renderer), _probe(_avatar), _probe(_textbook),
        asyncio.wait_for(_resolve_user_model_defaults(user.id), timeout=3.5), return_exceptions=True,
    )
    data = {"renderer": renderer, "presenter": avatar, "textbook": textbook}
    for key in ("llm", "tts"):
        data[key] = ("configured" if config.get(key + "_key") else "unconfigured") if isinstance(config, dict) else "unverified"
    return {"success": True, "tools": data}
