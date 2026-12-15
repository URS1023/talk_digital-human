"""The creation chooser and focused pages have independent, authenticated URLs."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from landppt.auth.middleware import get_current_user_required
from landppt.web.route_modules import project_lifecycle_routes as pages


@pytest.fixture
def client(monkeypatch):
    user = SimpleNamespace(id=41, username="teacher", is_admin=False)
    app = FastAPI()
    app.include_router(pages.router)
    app.dependency_overrides[get_current_user_required] = lambda: user
    monkeypatch.setattr(pages, "resolve_unattended_config", AsyncMock(return_value=None))
    service = SimpleNamespace(global_template_service=SimpleNamespace(get_all_templates=AsyncMock(return_value=[])))
    monkeypatch.setattr(pages, "get_ppt_service_for_user", lambda uid: service)
    with TestClient(app) as session:
        yield session


@pytest.mark.parametrize(("path", "mode"), [
    ("/create", "choose"), ("/create/topic", "topic"), ("/create/document", "document"),
    ("/create/image2k", "image2k"), ("/create/pptx", "pptx"),
])
def test_focused_creation_pages(client, path, mode):
    response = client.get(path)
    assert response.status_code == 200
    assert f'"creationMode": "{mode}"' in response.text
    assert pages.resolve_unattended_config.await_count == int(mode in {"document", "topic"})
    assert client.get("/create/unknown").status_code == 404


@pytest.mark.parametrize(("path", "target", "params"), [
    ("/scenarios?scenario=education", "/create/topic", {"scenario": ["education"]}),
    ("/create?mode=vector", "/create/topic", {}),
    ("/create?mode=document&source=url", "/create/document", {"source": ["url"]}),
    ("/create?mode=image2k", "/create/image2k", {}),
    ("/create?mode=image2k&project=art&source=1", "/courseware/artwork/art", {"source": ["1"]}),
    ("/create?mode=textbook&project=abc&job=xyz", "/eduslide", {"project": ["abc"], "job": ["xyz"]}),
    ("/create?mode=video", "/create/pptx", {}),
    ("/create?mode=video&source=banana&project=a", "/video-studio", {"source": ["banana"], "project": ["a"]}),
])
def test_legacy_creation_links_preserve_context(client, path, target, params):
    response = client.get(path, follow_redirects=False)
    assert response.status_code in (303, 307)
    redirected = urlsplit(response.headers["location"])
    assert not redirected.netloc
    assert redirected.path == target
    assert parse_qs(redirected.query) == params
    pages.resolve_unattended_config.assert_not_awaited()
