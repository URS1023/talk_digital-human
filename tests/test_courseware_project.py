"""Round-trip through the same authenticated project, editor and downstream APIs."""
import asyncio
import io
import uuid

import fitz
import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from sqlalchemy import select

from landppt.auth.auth_service import get_auth_service
from landppt.courseware import service
from landppt.database.database import SessionLocal, init_db
from landppt.database.models import Project, SlideData, SpeechScript, User
from landppt.main import app


@pytest.fixture()
def owner():
    asyncio.run(init_db(bootstrap_admin=True))
    with SessionLocal() as db:
        user = db.query(User).first()
        uid = user.id
        token = get_auth_service().create_session(db, user)
    with TestClient(app) as client:
        client.cookies.set("session_id", token)
        yield client, uid


def sample():
    prs = Presentation()
    for title in ["Opening", "Private", "Closing"]:
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = title
        slide.notes_slide.notes_text_frame.text = "讲稿 " + title
        if title == "Private":
            slide._element.set("show", "0")
    prs.core_properties.title = uuid.uuid4().hex
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def fake_pdf(raw):
    doc = fitz.open()
    deck = Presentation(io.BytesIO(raw))
    assert [slide.shapes.title.text for slide in deck.slides] == ["Opening", "Closing"]
    for slide in deck.slides:
        page = doc.new_page(width=800, height=600)
        page.insert_text((20, 45), slide.shapes.title.text)
    return doc.tobytes(), []


def test_import_edit_and_reopen(owner, monkeypatch):
    client, uid = owner
    monkeypatch.setattr("landppt.services.template_package.pptx_render.render_pdf", fake_pdf)
    raw = sample()
    response = client.post("/api/courseware/import/pptx", files={"file": ("讲义.pptx", raw)})
    assert response.status_code == 200, response.text
    links = response.json()
    pid = links["project_id"]
    assert client.get(links["studio_url"]).status_code == 200
    with SessionLocal() as db:
        p = db.scalar(select(Project).filter_by(project_id=pid, user_id=uid))
        assert p.title == "讲义" and len(p.outline["slides"]) == 2
        assert [s.script_content for s in db.scalars(select(SpeechScript).filter_by(project_id=pid)
                .order_by(SpeechScript.slide_index))] == ["讲稿 Opening", "讲稿 Closing"]
        page = db.scalar(select(SlideData).filter_by(project_id=pid, slide_index=0))
        assert 0.12 < page.slide_metadata["ocr_regions"][0]["x"] < 0.2
        assert 'data-courseware-page' in page.html_content
        page.title = "修订后"
        db.commit()
    assert service.import_pptx(uid, "同一文件", raw) == pid
    with SessionLocal() as db:
        assert db.scalar(select(SlideData.title).filter_by(project_id=pid, slide_index=0)) == "修订后"
    assert client.post("/api/courseware/import/pptx", files={"file": ("旧.ppt", raw)}).status_code == 422
    assert client.post("/api/courseware/import/pptx", files={"file": ("空.pptx", b"")}).status_code == 422
    assert client.post("/api/courseware/from-image/missing").status_code == 404
    with TestClient(app) as anon:
        assert anon.post("/api/courseware/import/pptx", files={"file": ("a.pptx", raw)}).status_code == 401
