"""Full-library pagination and atomic cross-type organization, using a throwaway database."""

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def test_full_library_and_atomic_organization(tmp_path, monkeypatch):
    from landppt.auth.middleware import get_current_user_required
    from landppt.banana_slides.models import BananaPage, BananaProject
    from landppt.database.models import Base, Project, User
    from landppt.digital_human.models import DigitalHumanJob
    from landppt.workspace_hub import assets
    from importlib import import_module
    overview = import_module("landppt.workspace_hub.router")

    engine = create_engine(f"sqlite:///{tmp_path / 'library.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)
    monkeypatch.setattr(assets, "SessionLocal", sessions)
    monkeypatch.setattr(overview, "SessionLocal", sessions)
    monkeypatch.setenv("LANDPPT_EDUSLIDE_ROOT", str(tmp_path / "books"))
    with sessions.begin() as db:
        db.add_all([User(id=i, username=f"user{i}", password_hash="unused") for i in (1, 2)])
        db.add(Project(user_id=1, project_id="vector", title="视觉传达", topic="图像理论", scenario="教育"))
        db.add(BananaProject(user_id=2, id="alien", title="不可见"))
        for i in range(27):
            db.add(BananaProject(user_id=1, id=f"img{i}", title=f"图像 #{i:02}", updated_at=i,
                                 pages=[BananaPage(current_image_path="cover.png")]))
            db.add(DigitalHumanJob(user_id=1, id=f"vid{i}", title=f"视频 #{i:02}", created_at=i,
                                   status="running" if i == 0 else "completed", avatar_id="a", voice_id="v", tts_model_id="s"))
            book = tmp_path / "books" / "1" / f"{i:032x}"
            book.mkdir(parents=True)
            (book / "project.json").write_text(json.dumps({"name": f"教材 #{i:02}", "page_count": 32}))
    app = FastAPI()
    app.include_router(overview.router)
    user = User(id=1)
    app.dependency_overrides[get_current_user_required] = lambda: user
    with TestClient(app) as c:
        overview_data = c.get("/api/workspace/overview?live=false").json()
        assert overview_data["counts"]["active_videos"] == 1
        assert overview_data["counts"]["textbook_books"] == 27
        assert len(overview_data["textbook_books"]) == 24
        assert "mineru_url" not in overview_data["engines"]
        api = "/api/workspace/assets"
        first = c.get(api).json()
        assert first["total"] == 82
        assert first["counts"] == dict(vector=1, banana=27, videos=27, textbooks=27, imports=0, lessons=0, decks=28, all=82, favorites=0)
        decks = c.get(api, params={"tab": "decks"}).json()
        assert decks["total"] == 28 and all(item["kind"] in {"landppt", "banana"} for item in decks["items"])
        assert c.get("/api/workspace/collections").json() == {"success": True, "counts": first["counts"]}
        assert overview_data["banana_decks"][0]["href"].startswith("/courseware/artwork/")
        assert overview_data["video_jobs"][0]["href"].startswith("/video-studio?job=")
        last = c.get(api, params={"tab": "banana", "page": 3}).json()
        assert [item["id"] for item in last["items"]] == ["img2", "img1", "img0"]
        assert last["items"][-1]["href"] == "/courseware/artwork/img0"
        assert last["items"][-1]["cover_url"].endswith("/img0/cover.png")
        assert c.get(api, params={"search": "#00"}).json()["total"] == 3
        assert c.get(api, params={"search": "图像理论"}).json()["total"] == 1
        assert c.get(api, params={"status": "in_progress"}).json()["items"][0]["href"] == "/video-studio?job=vid0"
        keys = [{"kind": "banana", "id": "img0"}, {"kind": "landppt", "id": "vector"},
                {"kind": "video", "id": "vid0"}, {"kind": "textbook", "id": "0" * 32}]
        assert c.patch(api, json={"items": keys + [{"kind": "banana", "id": "alien"}], "folder": "未授权"}).status_code == 404
        assert c.get(api).json()["folders"] == []
        assert c.patch(api, json={"items": keys, "folder": "近现代史", "is_favorite": True,
                                  "is_pinned": True}).json()["changed"] == 4
        filtered = c.get(api, params={"tab": "favorites", "folder": "近现代史"}).json()
        assert filtered["total"] == 4 and all(r["is_pinned"] for r in filtered["items"])
        assert c.get(api).json()["items"][3]["is_pinned"]
        user.id = 2
        assert c.get(api).json()["folders"] == [] and c.get(api).json()["total"] == 1
        assert c.patch(api, json={"items": keys, "folder": ""}).status_code == 404
        user.id = 1
        assert c.patch(api, json={"items": keys, "folder": ""}).status_code == 200
        assert c.get(api).json()["folders"] == []
        assert c.get(api, params={"tab": "favorites", "page": 55}).json()["page"] == 1
        assert c.patch(api, json={"items": [keys[0]], "folder": "资料"}).status_code == 200
        with sessions.begin() as db:
            db.add(Project(user_id=1, project_id="master", title="图像课件", topic="演示", scenario="教育", status="completed",
                           project_metadata={"source_kind": "banana", "source_id": "img0"}))
            db.flush()
            assets.inherit_image_placement(db, 1, "img0", "master")
        canonical = c.get(api, params={"tab": "banana", "folder": "资料"}).json()["items"]
        assert len(canonical) == 1 and canonical[0]["id"] == "master" and canonical[0]["is_favorite"]
        assert c.get(api).json()["total"] == 82
        assert canonical[0]["href"] == "/projects/master/edit"
        summary = c.get("/api/workspace/overview?live=false").json()
        assert summary["counts"]["image_decks"] == 27
        assert summary["counts"]["vector_decks"] == 1
        assert summary["banana_decks"][0]["href"] == "/projects/master/edit"
        with sessions.begin() as db:
            for key in ("pptx", "textbook"):
                db.add(Project(user_id=1, project_id=key, title=f"课件 {key}", topic="课程", scenario="教育",
                               status="completed", project_metadata={"source_kind": key, "source_id": f"src-{key}"}))
        for tab, expected in [("vector", "vector"), ("imports", "pptx"), ("lessons", "textbook")]:
            result = c.get(api, params={"tab": tab}).json()
            assert result["total"] == 1 and result["items"][0]["id"] == expected
        counts = c.get("/api/workspace/collections").json()["counts"]
        assert counts["imports"] == counts["lessons"] == 1
        assert counts["decks"] == counts["vector"] + counts["banana"] + counts["imports"] + counts["lessons"]
        assert counts["all"] == sum(counts[k] for k in assets.COLLECTIONS)
        user.id = 2
        counts = c.get("/api/workspace/collections").json()["counts"]
        assert counts["all"] == counts["banana"] == 1 and counts["imports"] == 0
        user.id = 1
        with sessions.begin() as db:
            for page_status in ("FAILED", "GENERATING", "DRAFT"):
                db.add(BananaProject(user_id=1, id=f"partial-{page_status}", status="COMPLETED", title="部分出图",
                                     pages=[BananaPage(current_image_path="first.png"), BananaPage(status=page_status)]))
        for page_status, work_status in [("FAILED", "failed"), ("GENERATING", "in_progress"), ("DRAFT", "draft")]:
            query = {"tab": "banana", "status": work_status, "search": "部分出图"}
            result = c.get(api, params=query).json()
            assert result["total"] == 1 and result["items"][0]["id"] == f"partial-{page_status}"
            assert result["items"][0]["ready_pages"] == 1 and result["items"][0]["page_count"] == 2
        assert c.get(api, params={"tab": "banana", "status": "completed", "search": "部分出图"}).json()["total"] == 0
    engine.dispose()
