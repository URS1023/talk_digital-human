"""A configured URL alone must never be displayed as a working service."""

import time

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_service_probes_distinguish_configured_offline_and_online(tmp_path, monkeypatch):
    from landppt.auth.middleware import get_current_user_required
    from landppt.database.models import User
    from landppt.workspace_hub import availability as module

    async def defaults(_user):
        return {"llm_key": "not-a-real-key"}

    def disconnected():
        raise TimeoutError()

    monkeypatch.setattr(module, "_resolve_user_model_defaults", defaults)
    monkeypatch.setattr(module, "_avatar", disconnected)
    monkeypatch.setattr(module, "get_mineru_web_url", lambda: "https://internal.invalid")
    monkeypatch.setattr(module, "check_mineru_health", lambda **_: {"reachable": False})
    monkeypatch.setenv("LANDPPT_PPTX_RENDER_SPOOL", str(tmp_path))
    deadline = tmp_path / "heartbeat"
    monkeypatch.setenv("LANDPPT_PPTX_RENDER_HEALTH_FILE", str(deadline))
    app = FastAPI()
    app.include_router(module.router)
    app.dependency_overrides[get_current_user_required] = lambda: User(id=23)
    with TestClient(app) as client:
        url = "/api/workspace/availability"
        first = client.get(url)
        assert first.json()["tools"] == dict(llm="configured", tts="unconfigured", renderer="unverified",
                                              presenter="offline", textbook="offline")
        assert "internal" not in first.text and "key" not in first.text
        deadline.write_text(str(time.monotonic() - 3), encoding="ascii")
        assert client.get(url).json()["tools"]["renderer"] == "offline"
        deadline.write_text(str(time.monotonic() + 30), encoding="ascii")
        monkeypatch.setattr(module, "check_mineru_health", lambda **_: {"reachable": True})
        latest = client.get(url).json()["tools"]
        assert latest["textbook"] == latest["renderer"] == "online"
