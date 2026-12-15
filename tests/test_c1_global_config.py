"""Global configuration is applied on the next request, even to open editors."""
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

from landppt.api import config_api, managed_provider_api
from landppt.auth.middleware import get_current_user_required
from landppt.database import database
from landppt.database.models import Base, User, UserConfig
from landppt.services import db_config_service as settings
from landppt.services.runtime.runtime_config_service import RuntimeConfigService
from landppt.services.runtime.runtime_provider_service import RuntimeProviderService
from landppt.web.route_modules import config_routes


def config_app(*, admin):
    app = FastAPI()
    app.include_router(config_api.router)
    app.include_router(config_routes.router)
    app.include_router(managed_provider_api.router)
    app.dependency_overrides[get_current_user_required] = lambda: SimpleNamespace(id=1, is_admin=admin)
    return app


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/ai-config"),
    ("GET", "/api/config/all"),
    ("GET", "/api/config/ai_providers"),
    ("GET", "/api/config/user"),
    ("GET", "/api/config/system"),
    ("POST", "/api/config/default-provider"),
    ("POST", "/api/config/generation_params"),
    ("POST", "/api/config/ai_providers"),
    ("POST", "/api/config/model_roles"),
    ("POST", "/api/config/image_service"),
    ("POST", "/api/config/all"),
    ("POST", "/api/config/user"),
    ("POST", "/api/config/user/reset"),
    ("POST", "/api/config/system"),
    ("POST", "/api/ai/providers/test"),
    ("PUT", "/api/managed-providers/relay/config"),
    ("DELETE", "/api/managed-providers/relay/config"),
    ("POST", "/api/managed-providers/relay/test"),
])
def test_creator_cannot_access_admin_configuration(method, path):
    with TestClient(config_app(admin=False)) as client:
        response = client.request(method, path, json={"config": {"openai_model": "ignored"}, "provider": "ollama"})
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_existing_editors_and_new_users_read_only_committed_system_values(tmp_path, monkeypatch):
    from landppt.ai.providers import AIProviderFactory
    from landppt.services import service_instances

    path = (tmp_path / "system.sqlite").as_posix()
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
    sync = create_engine(f"sqlite:///{path}")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(database, "AsyncSessionLocal", sessions)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(sync))
    service = settings.DatabaseConfigService()
    monkeypatch.setattr(settings, "_db_config_service", service)
    monkeypatch.setattr(settings, "ai_config", settings.ai_config.model_copy())
    reloads = []
    monkeypatch.setattr(service_instances, "reload_services", lambda: reloads.append(True))
    monkeypatch.setattr(AIProviderFactory, "create_provider", lambda name, config: SimpleNamespace(name=name, **config))
    settings.invalidate_sync_config_cache()
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            await connection.execute(insert(User), [
                dict(id=i, username=f"u{i}", password_hash="unused", is_admin=i == 1) for i in (1, 2)
            ])
            await connection.execute(insert(UserConfig), [
                dict(user_id=2, config_key=key, config_value=value, category="ai_providers")
                for key, value in [("default_ai_provider", "ollama"), ("openai_model", "personal")]
            ])
        assert not await service.update_config({"openai_model": "creator"}, user_id=2)
        assert service.get_config_value_sync("openai_model", 2) != "personal"
        assert service.get_all_config_sync(2)["default_ai_provider"] != "ollama"
        owner = SimpleNamespace(user_id=2, provider_name="ollama")
        runtime = RuntimeProviderService(owner)
        config = RuntimeConfigService(owner)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=config_app(admin=True)), base_url="http://test"
        ) as client:
            for category, values in [
                ("ai_providers", {"default_ai_provider": "openai", "openai_model": "first"}),
                ("model_roles", {"outline_model_name": "outline-v2"}),
                ("generation_params", {"llm_timeout_seconds": 222, "enable_auto_layout_repair": False}),
                ("image_service", {"default_ai_image_provider": "openai_image"}),
            ]:
                response = await client.post("/api/config/" + category, json={"config": values})
                assert response.status_code == 200, response.text
            assert runtime.ai_provider.model == "first"
            assert (await runtime.get_role_provider_async("outline"))[1]["model"] == "outline-v2"
            assert config._get_current_ai_config("outline")["llm_provider"] == "openai"
            assert (await config._get_current_ai_config_async("outline"))["llm_model"] == "outline-v2"
            response = await client.post("/api/config/user", json={"config": {"openai_model": "second"}})
            assert response.status_code == 200
        assert runtime.ai_provider.model == "second"
        assert runtime.ai_provider.llm_timeout_seconds == 222
        assert service.get_config_value_sync("openai_model", 2) == "second"
        assert await service.get_config_value("openai_model", 2) == "second"
        for user_id in [None, 1, 2, 3]:
            snapshot = await service.get_all_config(user_id)
            assert snapshot == service.get_all_config_sync(user_id)
            assert snapshot["default_ai_image_provider"] == "openai_image"
            assert snapshot["enable_auto_layout_repair"] is False
        async with sessions() as session:
            rows = (await session.scalars(select(UserConfig).where(UserConfig.user_id.is_not(None)))).all()
        assert {row.config_value for row in rows} == {"personal", "ollama"}
        assert len(reloads) == 5
    finally:
        settings.invalidate_sync_config_cache()
        await engine.dispose()
        sync.dispose()
