"""Project search filters before pagination without changing ownership/status."""

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from landppt.auth.request_context import current_user_id
from landppt.database.models import Base, Project, User
from landppt.database.repositories import ProjectRepository
from landppt.database.service import DatabaseService


class AsyncSessionAdapter:
    def __init__(self, session):
        self.session = session

    async def execute(self, statement):
        return self.session.execute(statement)


@pytest.fixture
def search_service():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add_all(
        [
            User(id=1, username="owner", password_hash="fixture", is_active=True),
            User(id=2, username="other", password_hash="fixture", is_active=True),
        ]
    )
    rows = [
        Project(
            project_id="finance",
            user_id=1,
            title="Finance report",
            topic="预算规划",
            scenario="general",
            updated_at=50,
        ),
        Project(
            project_id="topic-match",
            user_id=1,
            title="产品路线图",
            topic="Research & Strategy",
            scenario="general",
            updated_at=40,
        ),
        Project(
            project_id="literal",
            user_id=1,
            title="50%_growth / budget",
            topic="比例",
            scenario="general",
            updated_at=30,
        ),
        Project(
            project_id="outsider",
            user_id=2,
            title="Finance report",
            topic="Research & Strategy",
            scenario="general",
            updated_at=60,
        ),
    ]
    rows.extend(
        Project(
            project_id=f"owned-{index:02}",
            user_id=1,
            title=f"Research plan {index}",
            topic="测试",
            scenario="general",
            confirmed_requirements={"confirmed": True} if index == 3 else None,
            updated_at=index,
        )
        for index in range(15)
    )
    session.add_all(rows)
    session.commit()
    token = current_user_id.set(1)
    service = DatabaseService(AsyncSessionAdapter(session))
    try:
        yield service
    finally:
        current_user_id.reset(token)
        session.close()
        engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query,expected",
    [
        ("FINANCE", {"finance"}),
        ("预算", {"finance"}),
        ("topic-match", {"topic-match"}),
        ("%", {"literal"}),
        ("_", {"literal"}),
        ("/", {"literal"}),
        ("missing query", set()),
    ],
)
async def test_search_uses_title_topic_id_and_literal_wildcards(
    search_service, query, expected
):
    repo = search_service.project_repo
    rows = await repo.list_projects(search=query, page_size=100)
    assert {row.project_id for row in rows} == expected
    assert await repo.count_projects(search=query) == len(expected)


@pytest.mark.asyncio
async def test_search_total_and_pages_cover_all_owned_matches(search_service):
    first = await search_service.list_projects(
        search="  research  ", page_size=10, user_id=1
    )
    second = await search_service.list_projects(
        search="research", page=2, page_size=10, user_id=1
    )
    assert first.total == second.total == 16
    assert len(first.projects) == 10 and len(second.projects) == 6
    first_ids = {project.project_id for project in first.projects}
    second_ids = {project.project_id for project in second.projects}
    assert not first_ids & second_ids
    assert "topic-match" in first_ids
    assert "outsider" not in first_ids | second_ids
    own_other = await search_service.list_projects(search="finance", user_id=2)
    assert own_other.total == 1
    assert [project.project_id for project in own_other.projects] == ["outsider"]


@pytest.mark.asyncio
async def test_search_keeps_effective_status_and_paginates_after_filter(search_service):
    running = await search_service.list_projects(
        search="research", status="in_progress", user_id=1
    )
    assert running.total == 1
    assert [project.project_id for project in running.projects] == ["owned-03"]
    draft = await search_service.list_projects(
        search="research", status="draft", page=2, page_size=10, user_id=1
    )
    assert draft.total == 15 and len(draft.projects) == 5
    assert "owned-03" not in {project.project_id for project in draft.projects}
    empty = await search_service.list_projects(
        search="missing", status="in_progress", user_id=1
    )
    assert empty.total == 0 and not empty.projects


@pytest.mark.asyncio
async def test_blank_search_preserves_unfiltered_list(search_service):
    response = await search_service.list_projects(
        search="   ", page_size=100, user_id=1
    )
    assert response.total == 18 and len(response.projects) == 18


def test_search_predicate_escapes_postgresql_wildcards():
    clause = ProjectRepository._search_filter("50%_/").compile(
        dialect=postgresql.dialect()
    )
    assert "ESCAPE '/'" in str(clause)
    assert all(value == "50/%/_//" for value in clause.params.values())


@pytest.mark.asyncio
async def test_manager_forwards_search_and_closes_session(monkeypatch):
    from landppt.services.db_project_manager import DatabaseProjectManager
    from unittest.mock import AsyncMock

    service = SimpleNamespace(
        list_projects=AsyncMock(return_value="result"),
        session=SimpleNamespace(close=AsyncMock()),
    )
    manager = DatabaseProjectManager()
    monkeypatch.setattr(manager, "_get_db_service", AsyncMock(return_value=service))
    assert (
        await manager.list_projects(page=2, status="draft", user_id=7, search="query")
        == "result"
    )
    service.list_projects.assert_awaited_once_with(
        2, 10, "draft", user_id=7, search="query"
    )
    service.session.close.assert_awaited_once()


def test_web_query_is_normalized_and_scoped_to_authenticated_user(monkeypatch, tmp_path):
    from sqlalchemy.orm import sessionmaker
    from landppt.auth.middleware import get_current_user_required
    from landppt.database.models import ProjectLibraryPreference
    from landppt.web.route_modules import project_lifecycle_routes
    from landppt.workspace_hub import assets

    engine = create_engine(f"sqlite:///{tmp_path / 'search.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)
    monkeypatch.setattr(assets, "SessionLocal", sessions)
    monkeypatch.setenv("LANDPPT_EDUSLIDE_ROOT", str(tmp_path / "no-books"))
    with sessions.begin() as db:
        db.add_all(User(id=i, username=f"user{i}", password_hash="unused") for i in (17, 18))
        # One more than a full page. Pinning the oldest pushes the second oldest to page two.
        for i in range(13):
            db.add(Project(user_id=17, project_id=f"match-{i}", status="draft", title=f"RESEARCH & 数据 {i}",
                           topic="课程", scenario="general", updated_at=100 + i))
        db.add(ProjectLibraryPreference(user_id=17, project_id="match-0", is_pinned=True))
        for key, owner, title, status in (
            ("other-user", 18, "Research & 数据", "draft"),
            ("other-status", 17, "Research & 数据", "completed"),
            ("other-title", 17, "项目管理", "draft"),
        ):
            db.add(Project(user_id=owner, project_id=key, status=status, title=title,
                           topic="课程", scenario="general", updated_at=200))

    app = FastAPI()
    app.include_router(project_lifecycle_routes.router)
    app.include_router(assets.router)
    app.dependency_overrides[get_current_user_required] = lambda: SimpleNamespace(
        id=17, username="owner", is_admin=False
    )
    params = {"page": "2", "status": "draft", "search": "  Research & 数据  "}
    with TestClient(app) as client:
        response = client.get("/projects", params=params)
        assert response.status_code == 200
        assert [step.status_code for step in response.history] == [303]
        assert response.url.path == "/library/all" and dict(response.url.params) == params
        payload = json.loads(
            response.text.split('<script id="antdData" type="application/json">')[1].split("</script>")[0]
        )
        assert payload["page"] == "library-all" and payload["pageSize"] == 12
        # The React library reads the URL. Scope and normalization must also hold
        # for direct API requests with an untrusted user_id and untrimmed term.
        result = client.get("/api/workspace/assets", params={
            **response.url.params, "page_size": payload["pageSize"], "user_id": 18, "tab": "all",
        })
        assert result.status_code == 200
        assert "no-store" in result.headers["cache-control"]
        data = result.json()
        assert (data["page"], data["page_size"], data["total"]) == (2, 12, 13)
        assert [item["id"] for item in data["items"]] == ["match-1"]
        assert data["statuses"] == {"draft": 13, "completed": 0, "in_progress": 0}
        first = client.get("/api/workspace/assets", params={**params, "page": 1}).json()
        assert first["items"][0]["id"] == "match-0"
        assert {item["id"] for item in first["items"] + data["items"]} == {f"match-{i}" for i in range(13)}
    engine.dispose()


@pytest.mark.parametrize("group", ["decks", "courseware", "images", "imports", "lessons", "favorites"])
def test_scoped_deck_filters_keep_the_current_collection_on_reload(group):
    from landppt.auth.middleware import get_current_user_required
    from landppt.web.route_modules import project_lifecycle_routes

    app = FastAPI()
    app.include_router(project_lifecycle_routes.router)
    app.dependency_overrides[get_current_user_required] = lambda: SimpleNamespace(id=17, username="owner", is_admin=False)
    with TestClient(app) as client:
        response = client.get("/projects", params={"collection": group, "page": 2, "status": "draft", "search": "课程"})
        assert response.status_code == 200 and not response.history
        assert response.url.path == "/projects"
        assert '"page": "projects"' in response.text
        previous = client.get("/projects", params={"tab": "banana", "collection": group, "search": "课程"})
        assert previous.url.path == "/library/images" and previous.url.params["search"] == "课程"
