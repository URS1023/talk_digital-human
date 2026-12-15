"""Management controls use a disposable SQLite store, without a GPU or real model."""
from types import SimpleNamespace

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from landppt.auth.middleware import get_current_user_required
from landppt.database.models import (
    AsyncTask, CreditTransaction, GlobalMasterTemplate, Project, TemplatePackageVersion, User,
)
from landppt.services.runtime import admin_operations as ops


@pytest_asyncio.fixture
async def admin_api(tmp_path, monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///" + (tmp_path / "ops.db").as_posix())
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as con:
        for model in (User, Project, AsyncTask, CreditTransaction, GlobalMasterTemplate, TemplatePackageVersion):
            await con.run_sync(model.__table__.create)
    async with sessions() as db, db.begin():
        db.add_all([
            User(id=1, username="operator", password_hash="unused", credits_balance=10, is_admin=True),
            User(id=2, username="creator", password_hash="unused", credits_balance=2),
            Project(project_id="p", user_id=2, title="demo", topic="demo", scenario="general"),
            AsyncTask(id="bad", task_type="pdf_generation", status="failed", project_id="p",
                      user_id=2, input_data={"individual": True, "user_id": 47},
                      error="导出超时 https://example.invalid/?token=privatetoken api_key=privatevalue"),
            AsyncTask(id="live", task_type="pdf_generation", status="running", project_id="p", user_id=2),
            GlobalMasterTemplate(id=1, template_name="系统", html_template="<p>系统</p>", is_default=True),
            GlobalMasterTemplate(id=2, template_name="私人", user_id=2, html_template="private", is_default=True),
            GlobalMasterTemplate(id=3, template_name="未审核", html_template="<p>新</p>", is_active=False),
        ])
    monkeypatch.setattr(ops, "AsyncSessionLocal", sessions)
    monkeypatch.setenv("LANDPPT_AVATAR_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("EDUSLIDE_MINERU_URL", "http://127.0.0.1:1")
    user = SimpleNamespace(id=1, username="operator", is_admin=True)
    app = FastAPI()
    app.include_router(ops.router)
    app.dependency_overrides[get_current_user_required] = lambda: user
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
            yield http, user, sessions
    finally:
        await engine.dispose()


API = "/admin/api/operations/"


@pytest.mark.asyncio
async def test_management_pages_and_apis_are_admin_only(admin_api):
    http, user, _ = admin_api
    for page in ("/admin/operations", "/admin/assets"):
        response = await http.get(page)
        assert response.status_code == 200
        assert '"page": "admin-directory"' in response.text
        assert "no-store" in response.headers["cache-control"]
    user.is_admin = False
    for path in ("/admin/operations", "/admin/assets", API + "health", API + "templates", API + "failures"):
        assert (await http.get(path)).status_code == 403
    assert (await http.post(API + "templates/builtin")).status_code == 403
    assert (await http.post(API + "failures/bad/retry")).status_code == 403
    assert (await http.delete(API + "failures/bad")).status_code == 403
    assert (await http.post(API + "credits", json={"user_ids": [2], "amount": 4, "description": "demo"})).status_code == 403


@pytest.mark.asyncio
async def test_local_management_live_with_both_compute_nodes_offline(admin_api):
    http, _, _ = admin_api
    response = await http.get(API + "health")
    assert "no-store" in response.headers["cache-control"]
    result = response.json()
    assert result["nodes"]["app"] == "online"
    assert result["nodes"]["mineru"] == result["nodes"]["avatar"] == "offline"
    assert result["queue"] == {"running": 1, "failed": 1, "unhandled": 1}
    errors = await http.get(API + "failures")
    assert "导出超时" in errors.text
    assert "privatetoken" not in errors.text and "privatevalue" not in errors.text
    assert "individual" not in errors.text


@pytest.mark.asyncio
async def test_batch_credits_atomic_and_audited(admin_api, monkeypatch):
    http, _, sessions = admin_api
    body = {"user_ids": [1, 2, 2], "amount": -3, "description": "回收测试额度"}
    monkeypatch.setattr(ops.app_config, "enable_credits_system", False)
    assert (await http.post(API + "credits", json=body)).status_code == 409
    monkeypatch.setattr(ops.app_config, "enable_credits_system", True)
    assert (await http.post(API + "credits", json=body)).status_code == 409
    assert (await http.post(API + "credits", json={**body, "amount": 0})).status_code == 422
    assert (await http.post(API + "credits", json={**body, "amount": 5})).json()["count"] == 2
    async with sessions() as db:
        assert list(await db.scalars(select(User.credits_balance).order_by(User.id))) == [15, 7]
        rows = list(await db.scalars(select(CreditTransaction)))
        assert len(rows) == 2
        assert all(row.reference_id == "admin:1" and row.amount == 5 for row in rows)


@pytest.mark.asyncio
async def test_admin_cannot_clear_running_job_or_erase_failure_history(admin_api):
    http, _, sessions = admin_api
    assert (await http.delete(API + "failures/live")).status_code == 409
    assert (await http.delete(API + "failures/bad")).status_code == 200
    assert (await http.get(API + "failures")).json()["items"] == []
    assert (await http.post(API + "failures/bad/retry")).status_code == 409
    async with sessions() as db:
        assert (await db.get(AsyncTask, "bad")).status == "failed"
        assert (await db.get(AsyncTask, "live")).status == "running"


@pytest.mark.asyncio
async def test_retry_persists_before_enqueue_and_preserves_ownership(admin_api, monkeypatch):
    from landppt.tasks import queue
    http, _, sessions = admin_api
    seen = []

    async def enqueue(new_id, task_type):
        async with sessions() as db:
            row = await db.get(AsyncTask, new_id)
            assert row.status == "pending" and task_type == "pdf_generation"
            assert row.input_data == {"user_id": 2, "project_id": "p", "individual": True, "retry_of": "bad"}
            seen.append(row.id)

    monkeypatch.setattr(ops.app_config, "task_execution_mode", "queue")
    monkeypatch.setattr(queue, "enqueue_task", enqueue)
    response = await http.post(API + "failures/bad/retry")
    assert [response.json()["task_id"]] == seen
    assert (await http.post(API + "failures/bad/retry")).status_code == 409
    assert (await http.get(API + "failures")).json()["items"] == []


@pytest.mark.asyncio
async def test_retry_queue_failure_returns_new_actionable_record(admin_api, monkeypatch):
    from landppt.tasks import queue
    http, _, _ = admin_api

    async def offline(*_):
        raise RuntimeError("offline")

    monkeypatch.setattr(ops.app_config, "task_execution_mode", "queue")
    monkeypatch.setattr(queue, "enqueue_task", offline)
    assert (await http.post(API + "failures/bad/retry")).status_code == 503
    items = (await http.get(API + "failures")).json()["items"]
    assert len(items) == 1 and items[0]["id"] != "bad"
    assert "队列离线" in items[0]["error"]


@pytest.mark.asyncio
async def test_template_review_protects_private_defaults_and_validates_builtin(admin_api):
    http, _, sessions = admin_api
    path = API + "templates/"
    assert (await http.post(path + "2", json={"action": "disable"})).status_code == 404
    assert (await http.post(path + "3", json={"action": "default"})).status_code == 409
    async with sessions() as db:
        assert (await db.get(GlobalMasterTemplate, 1)).is_default
    assert (await http.post(path + "3", json={"action": "approve"})).status_code == 200
    assert (await http.post(path + "3", json={"action": "default"})).status_code == 200
    assert (await http.post(path + "builtin")).status_code == 200
    assert (await http.post(path + "builtin")).status_code == 409
    items = (await http.get(API + "templates")).json()["items"]
    assert all(row["id"] != 2 for row in items)
    package = next(row for row in items if row["template_kind"] == "package")
    assert not package["is_active"]
    assert (await http.post(path + str(package["id"]), json={
        "action": "approve", "version_id": package["versions"][0]["id"],
    })).status_code == 200
    from landppt.services.template_package.catalog import PackageCatalog

    version_id = package["versions"][0]["id"]
    for selected, code in [(version_id + 809, 409), (version_id, 200)]:
        assert (await http.post(path + str(package["id"]), json={
            "action": "default", "version_id": selected,
        })).status_code == code
    published = await PackageCatalog(2, sessions).list()
    assert [item["id"] for item in published if item["is_default"]] == [version_id]
    items = (await http.get(API + "templates")).json()["items"]
    assert next(i["default_version_id"] for i in items if i["id"] == package["id"]) == version_id
    async with sessions() as db:
        assert not (await db.get(GlobalMasterTemplate, 1)).is_default
        assert (await db.get(GlobalMasterTemplate, 2)).is_default
        assert (await db.get(GlobalMasterTemplate, 3)).is_default
        version = await db.get(TemplatePackageVersion, package["versions"][0]["id"])
        assert version.status == "published" and version.validation_report["examples_rendered"] > 0
