from types import SimpleNamespace

import pytest
from fastapi import HTTPException


def _user(user_id: int, *, is_admin: bool = False):
    return SimpleNamespace(id=user_id, is_admin=is_admin)


@pytest.mark.asyncio
async def test_owned_project_helper_scopes_to_authenticated_user(monkeypatch):
    from landppt.services import db_project_manager as db_project_manager_module
    from landppt.web.route_modules import project_workspace_routes

    calls = {}

    class FakeProjectManager:
        async def get_project(self, project_id: str, user_id=None):
            calls["project_id"] = project_id
            calls["user_id"] = user_id
            return SimpleNamespace(project_id=project_id, user_id=user_id)

    monkeypatch.setattr(
        db_project_manager_module, "DatabaseProjectManager", FakeProjectManager
    )

    project = await project_workspace_routes._get_owned_project_or_404(
        "proj-1", _user(42)
    )

    assert project.project_id == "proj-1"
    assert calls == {"project_id": "proj-1", "user_id": 42}


@pytest.mark.asyncio
async def test_owned_project_helper_hides_other_users_projects(monkeypatch):
    from landppt.services import db_project_manager as db_project_manager_module
    from landppt.web.route_modules import project_workspace_routes

    class FakeProjectManager:
        async def get_project(self, project_id: str, user_id=None):
            return None

    monkeypatch.setattr(
        db_project_manager_module, "DatabaseProjectManager", FakeProjectManager
    )

    with pytest.raises(HTTPException) as excinfo:
        await project_workspace_routes._get_owned_project_or_404("proj-2", _user(7))

    assert excinfo.value.status_code == 404
    assert excinfo.value.detail == "Project not found"


@pytest.mark.parametrize(
    "query,expected",
    [
        ("", "generate"),
        ("?view=planning", "planning"),
        ("?view=planning&auto_start=true", "planning"),
        ("?view=auto", "generate"),
    ],
)
def test_explicit_planning_view_stays_accessible_after_slides_exist(
    monkeypatch, query, expected
):
    from unittest.mock import AsyncMock

    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient

    from landppt.auth.middleware import get_current_user_required
    from landppt.web.route_modules import project_workspace_routes as routes

    project = SimpleNamespace(
        project_id="owned",
        topic="Demo",
        confirmed_requirements={"topic": "Demo"},
        outline={"slides": [{"title": "Page"}]},
        slides_data=[{"html_content": "Saved"}],
        project_metadata={},
    )
    manager = SimpleNamespace(get_project=AsyncMock(return_value=project), get_project_versions=AsyncMock(return_value=[]))
    service = SimpleNamespace(
        project_manager=manager,
        get_project_todo_board=AsyncMock(return_value=SimpleNamespace(stages=[])),
        reconcile_stale_slides_generation=AsyncMock(return_value=False),
    )
    monkeypatch.setattr(routes, "ppt_service", service)
    monkeypatch.setattr(routes, "_resolve_project_narration_state", AsyncMock(return_value=(False, [])))
    monkeypatch.setattr(
        routes, "has_active_unattended_run", AsyncMock(return_value=False)
    )
    monkeypatch.setattr(
        routes,
        "templates",
        SimpleNamespace(
            TemplateResponse=lambda name, context: JSONResponse({"template": name, "view": context.get("workspace_view")})
        ),
    )
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[get_current_user_required] = lambda: _user(7)
    response = TestClient(app).get("/projects/owned/todo" + query)
    assert response.status_code == 200
    template = "project_slides_editor.html" if expected == "generate" else "todo_board.html"
    assert response.json() == {"template": "pages/project/" + template, "view": None}
    assert "no-store" in response.headers["cache-control"]
    assert manager.get_project.await_count == (3 if expected == "generate" else 2)
    assert all(
        call.kwargs == {"user_id": 7} for call in manager.get_project.await_args_list
    )
    service.get_project_todo_board.assert_awaited_once_with("owned", user_id=7)

    service.get_project_todo_board.return_value = None
    for slides, target in [([{"html_content": "Saved"}], "/projects/owned/edit"), ([], "/projects/owned")]:
        project.slides_data = slides
        legacy = TestClient(app).get("/projects/owned/todo" + query, follow_redirects=False)
        assert legacy.status_code == 307
        assert legacy.headers["location"] == target

@pytest.mark.parametrize("enabled", [True, False])
def test_page_tools_are_scoped_to_the_editor_and_use_the_export_feature_flag(monkeypatch, enabled):
    from unittest.mock import AsyncMock
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient
    from landppt.auth.middleware import get_current_user_required
    from landppt.web.route_modules import project_workspace_routes as routes

    manager = SimpleNamespace(get_project=AsyncMock(return_value=SimpleNamespace(project_id="owned")))
    monkeypatch.setattr(routes, "ppt_service", SimpleNamespace(project_manager=manager))
    monkeypatch.setattr(routes, "_resolve_project_narration_state", AsyncMock(return_value=(False, [])))
    flag = AsyncMock(return_value=enabled)
    monkeypatch.setattr(routes, "_is_standard_pptx_export_enabled", flag)
    monkeypatch.setattr(routes, "templates", SimpleNamespace(TemplateResponse=lambda name, ctx: JSONResponse(
        {"tool": ctx["native_tool"], "standard": ctx["standard_pptx_export_enabled"]})))
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[get_current_user_required] = lambda: _user(7)
    client = TestClient(app)
    url = "/projects/owned/page-tools?slide=second&tool="
    top = client.get(url + "design", follow_redirects=False)
    assert top.status_code == 307 and top.headers["location"] == "/projects/owned/edit?slide=second"
    for tool in ("design", "export"):
        response = client.get(url + tool, headers={"Sec-Fetch-Dest": "iframe"})
        assert response.json() == {"tool": tool, "standard": enabled and tool == "export"}
        assert "no-store" in response.headers["cache-control"]
    flag.assert_awaited_once()
    assert all(call.kwargs == {"user_id": 7} for call in manager.get_project.await_args_list)
