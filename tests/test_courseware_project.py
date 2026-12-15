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


def test_mixed_edit_and_publishing_share_the_same_pages(owner, monkeypatch):
    import base64
    from PIL import Image
    from landppt.courseware import editing
    from landppt.database.models import NarrationAudio

    client, uid = owner
    pid = service.create_deck(uid, "讲稿测试", [
        {"title": label, "html": f"<body><h1>{label}</h1></body>", "script": label + "稿"}
        for label in ["第一页", "第二页"]], source_kind="test", source_id=uuid.uuid4().hex)
    base = "/api/courseware/projects/" + pid
    start = client.get(base).json()
    first, second = start["slides"]
    assert start["version"] == 1
    with pytest.raises(Exception) as exc:
        editing.overview(uid + 98765, pid)
    assert exc.value.status_code == 404
    with SessionLocal() as db:
        for i in range(2):
            db.add(NarrationAudio(project_id=pid, slide_index=i, content_hash="same", voice="voice", file_path="test"))
        db.commit()
    img = io.BytesIO()
    Image.new("RGB", (480, 360), "white").save(img, format="PNG")
    data = "data:image/png;base64," + base64.b64encode(img.getvalue()).decode("ascii")
    insert = client.post(base + "/slides", json={"version": 1, "after": first["id"], "title": "图片测试", "image": data})
    assert insert.status_code == 200, insert.text
    sid = insert.json()["slide_id"]
    url = base + "/slides/" + sid
    assert client.patch(url, json={"version": 1, "script": "旧窗口"}).status_code == 409
    assert client.patch(url, json={"version": 2, "pointer_waypoints": [{"at": 1, "x": 2, "y": .3}]}).status_code == 422
    monkeypatch.setattr("landppt.courseware.vision.recognize", lambda png: [
        dict(x=.1, y=.1, w=.3, h=.2, text="图片测式", confidence=.79)])
    ocr = client.post(url + "/recognize", json={"version": 2})
    assert ocr.json()["regions"][0]["suggestion"] == "图片测试"
    patch = client.patch(url, json={"version": 3, "script": "看图片", "pointer_waypoints": [{"x": .4, "y": .5, "at": .2}],
                                    "layer": {"text": "示例 <script>", "rect": {"x": .1, "y": .1, "w": .5, "h": .1}}})
    assert patch.status_code == 200, patch.text
    revised = client.get(url).json()
    assert "&lt;script&gt;" in revised["html"] and revised["history"][0]["version"] == 3
    assert service.embedded_frame(revised["html"]) is None
    studio = client.get(f"/api/digital-human/sources/landppt/{pid}/slides").json()["slides"]
    assert [s["script"] for s in studio] == ["第一页稿", "看图片", "第二页稿"]
    assert studio[1]["waypoints"][0]["x"] == .4
    preview = client.get("/api/distribution/preview/landppt/" + pid).json()["pages"]
    assert [s["script"] for s in preview] == ["第一页稿", "看图片", "第二页稿"]
    with SessionLocal() as db:
        assert sorted(db.scalars(select(NarrationAudio.slide_index).filter_by(project_id=pid))) == [0, 2]
    restore = client.patch(url, json={"version": 4, "restore": 3})
    assert restore.status_code == 200
    assert "data-courseware-layer" not in client.get(url).json()["html"]
    assert client.patch(url, json={"version": 5, "digest": "expired", "script": "过期稿"}).status_code == 409
    assert client.post(base + "/slides", json={"version": 5, "title": "矢量", "body": "大纲"}).status_code == 200
    assert [s["kind"] for s in client.get(base).json()["slides"]] == ["vector", "image", "vector", "vector"]
    assert client.patch(base + "/slides/" + second["id"], json={"version": 6, "script": "新稿"}).status_code == 200
    with SessionLocal() as db:
        assert list(db.scalars(select(NarrationAudio.slide_index).filter_by(project_id=pid))) == [0]


def test_redraw_only_changes_the_selected_rectangle():
    import base64
    from PIL import Image
    from landppt.courseware.editor_routes import compose_preview
    from landppt.banana_slides.gpt_image_client import build_alpha_mask_from_normalized_bboxes

    im = Image.new("RGB", (120, 90), "white")
    output = io.BytesIO()
    Image.new("RGB", (20, 25), "blue").save(output, format="PNG")
    mask = build_alpha_mask_from_normalized_bboxes(im.size, [dict(x1=.25, y1=.25, x2=.5, y2=.5)], expand_px=0)
    result = compose_preview(im, output.getvalue(), mask)
    with Image.open(io.BytesIO(base64.b64decode(result.split(",")[1]))) as preview:
        assert preview.getpixel((34, 30)) == (0, 0, 255)
        assert preview.getpixel((29, 30)) == (255, 255, 255)
