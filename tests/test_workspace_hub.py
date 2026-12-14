"""Tests for the unified Workspace Hub overview API (/api/workspace/overview)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi.testclient import TestClient


def test_workspace_overview_auth_and_aggregation(tmp_path: Path, monkeypatch):
    from landppt.auth.auth_service import get_auth_service
    from landppt.database.database import SessionLocal, init_db
    from landppt.database.models import User, UserSession
    from landppt.main import app

    eduslide_root = tmp_path / "eduslide_store"
    monkeypatch.setenv("LANDPPT_EDUSLIDE_ROOT", str(eduslide_root))
    asyncio.run(init_db(bootstrap_admin=True))

    with SessionLocal() as db:
        user = db.query(User).first()
        assert user is not None
        user_id = user.id

    # Seed one sample EduSlide textbook folder
    book_dir = eduslide_root / str(user_id) / "sample-net-book"
    book_dir.mkdir(parents=True, exist_ok=True)
    (book_dir / "project.json").write_text(
        json.dumps(
            {
                "title": "计算机网络教材测试",
                "page_count": 120,
                "mineru_ready": True,
                "units": [{"id": "u1"}, {"id": "u2"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with TestClient(app) as client:
        assert client.get("/api/workspace/overview").status_code == 401

    auth_service = get_auth_service()
    with SessionLocal() as db:
        session_id = auth_service.create_session(db, user)

    try:
        with TestClient(app) as client:
            client.cookies.set("session_id", session_id)
            resp = client.get("/api/workspace/overview?live=false")
            assert resp.status_code == 200
            body = resp.json()
            assert body["success"] is True
            assert "counts" in body
            assert body["counts"]["textbook_books"] == 1
            assert body["textbook_books"][0]["title"] == "计算机网络教材测试"
            assert body["textbook_books"][0]["chapters"] == 2
            assert body["textbook_books"][0]["mineru_parsed"] is True
            assert isinstance(body["banana_decks"], list)
            assert isinstance(body["video_jobs"], list)
    finally:
        with SessionLocal() as db:
            db.query(UserSession).filter(UserSession.session_id == session_id).delete()
            db.commit()
