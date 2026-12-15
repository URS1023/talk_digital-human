"""A public edition must preserve the author's selection, even after edits."""

from __future__ import annotations

import io
import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from landppt.auth.middleware import get_current_user_required
from landppt.banana_slides.models import BananaPage, BananaProject
from landppt.database.models import Base, Project, SlideData, SpeechScript, User
from landppt.digital_human.models import DigitalHumanJob
from landppt.distribution import router as routes
from landppt.distribution.models import PublishedMedia


@pytest.fixture
def studio(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(routes, "SessionLocal", sessions)
    monkeypatch.setattr("landppt.distribution.delivery.SessionLocal", sessions)
    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path / "images"))
    with sessions.begin() as db:
        db.add(User(id=1, username="test-user", password_hash="disabled"))
        db.add(Project(project_id="deck", user_id=1, title="教材", scenario="general", topic="教材"))
        db.add(BananaProject(id="visual", user_id=1, title="绘本"))
        db.flush()
        for index in range(3):
            db.add(SlideData(project_id="deck", slide_index=index, slide_id=f"page-{index}",
                             title=f"页 {index}", html_content=f"<h1>内容 {index}</h1>", content_type="body"))
            db.add(SpeechScript(project_id="deck", slide_index=index, slide_title=f"页 {index}",
                                script_content=f"原稿 {index}", generation_type="single", tone="professional",
                                target_audience="general", language_complexity="medium", speaking_pace="normal"))
            png = tmp_path / "images" / "1" / "visual" / f"{index}.png"
            png.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (80, 60), (index * 70, 0, 0)).save(png)
            db.add(BananaPage(id=f"page-{index}", order_index=index, project_id="visual",
                              title=f"图 {index}", current_image_path=png.name))
        for kind, pid in [("landppt", "deck"), ("banana", "visual")]:
            output = tmp_path / pid / "final.mp4"
            output.parent.mkdir()
            output.write_bytes(b"test")
            db.add(DigitalHumanJob(
                id=f"job-{pid}", user_id=1, source_type=kind, source_project_id=pid, title="选页视频",
                status="completed", avatar_id="fast2d:girl", voice_id="voice", tts_model_id="qwen3",
                pages_json=json.dumps([{"slide_id": "page-1", "position": 1, "slide_index": 1,
                                        "title": "第 2 页", "script": "成片改稿", "waypoints": [
                                            {"x": .76, "y": .3, "at": 0}]}]),
                finished_count=1, total_count=1, output_path=str(output),
            ))
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[get_current_user_required] = lambda: SimpleNamespace(id=1)
    with TestClient(app) as client:
        yield client, sessions
    engine.dispose()


@pytest.mark.parametrize("source", ["deck", "visual"])
def test_video_editions_never_republish_unselected_pages(studio, tmp_path, source):
    client, sessions = studio
    url = f"/api/distribution/policy/video/job-{source}"
    response = client.put(url, json={"share_ppt_enabled": True, "watermark_enabled": False})
    assert response.status_code == 200
    policy = response.json()["policy"]
    assert policy["ppt_page_count"] == 1 and policy["ppt_published_at"]
    endpoint = "/api/public/share/ppt/" + policy["share_ppt_token"]
    with sessions.begin() as db:
        page = db.query(SlideData).filter_by(slide_id="page-1").one()
        page.html_content = "<p>更新后不应发布</p>"
        page.slide_index = 4
        (tmp_path / "images" / "1" / "visual" / "1.png").write_bytes(b"changed")
    data = client.get(endpoint)
    assert data.headers["cache-control"] == "private, no-store"
    slides = data.json()["slides"]
    assert len(slides) == 1 and slides[0]["script"] == "成片改稿"
    assert slides[0]["actions"][0]["x"] == .76
    assert client.get(endpoint + "/slide/1.png").status_code == 404
    if source == "deck":
        assert slides[0]["html"] == "<h1>内容 1</h1>"
    else:
        png = client.get(slides[0]["image_url"])
        assert Image.open(io.BytesIO(png.content)).getpixel((1, 1)) == (70, 0, 0)
    rotated = client.put(url, json={"rotate_ppt_token": True}).json()["policy"]
    assert client.get(endpoint).status_code == 404
    assert rotated["ppt_published_at"] == policy["ppt_published_at"]
    assert client.put(url, json={"share_ppt_enabled": False}).status_code == 200
    assert client.get(rotated["share_ppt_url"]).status_code == 404
    with sessions() as db:
        assert db.query(PublishedMedia).count() == 0


def test_stale_id_cannot_switch_to_another_page_by_position(studio):
    client, sessions = studio
    with sessions.begin() as db:
        db.query(SlideData).filter_by(slide_id="page-1").update({"slide_id": "replaced"})
    result = client.put("/api/distribution/policy/video/job-deck", json={"share_ppt_enabled": True})
    assert result.status_code == 409
    assert not client.get("/api/distribution/policy/video/job-deck").json()["policy"]["share_ppt_enabled"]


def test_edits_and_new_videos_do_not_silently_change_a_live_link(studio, tmp_path):
    client, sessions = studio
    endpoint = "/api/distribution/policy/landppt/deck"
    policy = client.put(endpoint, json={
        "share_ppt_enabled": True, "share_video_enabled": True, "watermark_enabled": False,
    }).json()["policy"]
    url = "/api/public/share/ppt/" + policy["share_ppt_token"]
    with sessions.begin() as db:
        db.query(SlideData).filter_by(slide_id="page-0").update({"html_content": "修改后"})
        other = tmp_path / "new.mp4"
        other.write_bytes(b"new")
        db.add(DigitalHumanJob(
            id="newer", user_id=1, source_type="landppt", source_project_id="deck", title="新版",
            status="completed", avatar_id="fast2d:girl", voice_id="voice", tts_model_id="qwen3",
            output_path=str(other),
        ))
    assert client.get(url).json()["slides"][0]["html"] == "<h1>内容 0</h1>"
    stream = "/api/public/share/video/" + policy["share_video_token"] + "/stream"
    assert client.get(stream).content == b"test"
    assert client.put(endpoint, json={"republish_ppt": True, "republish_video": True}).status_code == 200
    assert client.get(url).json()["slides"][0]["html"] == "修改后"
    assert client.get(stream).content == b"new"


def test_saved_brand_applies_to_editable_downloads_and_video_inheritance(studio, monkeypatch):
    import fitz
    from pptx import Presentation
    from landppt.distribution.delivery import watermark_pptx, watermark_pdf, watermark_video

    client, sessions = studio
    deck = Presentation()
    page = deck.slides.add_slide(deck.slide_layouts[6])
    page.shapes.add_textbox(100, 100, 50000, 50000).text = "可编辑"
    page.notes_slide.notes_text_frame.text = "讲稿"
    buf = io.BytesIO()
    deck.save(buf)
    plain = buf.getvalue()
    who = (1, "landppt", "deck")
    assert watermark_pptx(plain, *who) == plain
    assert client.get("/api/distribution/overlay/landppt/deck.png").status_code == 204
    assert client.put("/api/distribution/policy/landppt/deck", json={
        "watermark_enabled": True, "watermark_text": "课程品牌",
    }).status_code == 200
    overlay = client.get("/api/distribution/overlay/landppt/deck.png")
    assert overlay.status_code == 200 and overlay.content.startswith(b"\x89PNG")
    marked = Presentation(io.BytesIO(watermark_pptx(plain, *who)))
    assert marked.slides[0].shapes[0].text == "可编辑"
    assert len(marked.slides[0].shapes) == 2
    assert marked.slides[0].notes_slide.notes_text_frame.text == "讲稿"
    with fitz.open() as doc:
        doc.new_page().insert_text((50, 50), "Editable")
        output = watermark_pdf(doc.tobytes(), *who)
    with fitz.open(stream=output, filetype="pdf") as pdf:
        assert "Editable" in pdf[0].get_text()
        assert len(pdf[0].get_images()) == 1
    monkeypatch.setattr("landppt.distribution.delivery.apply_watermark_to_mp4",
                        lambda path, style: path.with_name(style.text + ".mp4"))
    from pathlib import Path
    path = Path("video.mp4")
    assert watermark_video(path, 1, "video", "job-deck").name == "课程品牌.mp4"
    assert watermark_video(path, 2, "video", "job-deck") == path
    client.put("/api/distribution/policy/video/job-deck", json={"watermark_enabled": False})
    assert watermark_video(path, 1, "video", "job-deck") == path


def test_preview_is_read_only_and_stale_or_empty_inputs_do_not_publish(studio):
    client, sessions = studio
    before = client.get("/api/distribution/preview/video/job-deck")
    assert before.status_code == 200
    assert before.json()["pages"] == [{"title": "第 2 页", "script": "成片改稿"}]
    items = client.get("/api/distribution/targets").json()["targets"]
    assert all(not t["policy"]["share_ppt_enabled"] for t in items)
    assert all(not t["policy"]["watermark_enabled"] for t in items)
    url = "/api/distribution/policy/video/job-deck"
    assert client.put(url, json={"watermark_text": "   "}).status_code == 422
    assert client.put(url, json={"watermark_text": "多\n行"}).status_code == 422
    with sessions.begin() as db:
        db.query(SlideData).filter_by(slide_id="page-1").update({"html_content": "变动过的页面"})
    stale = client.put(url, json={"share_ppt_enabled": True, "expected_ppt_revision": before.json()["revision"]})
    assert stale.status_code == 409
    assert client.get(url).json()["policy"]["share_ppt_url"] is None
    revision = client.get("/api/distribution/preview/video/job-deck").json()["revision"]
    assert client.put(url, json={"share_ppt_enabled": True, "expected_ppt_revision": revision}).status_code == 200
    assert client.put(url, json={"watermark_opacity": .2}).json()["policy"]["share_ppt_enabled"]


def test_all_works_and_older_share_are_visible_only_to_their_owner(studio):
    from landppt.services.share_service import ShareService

    client, sessions = studio
    with sessions.begin() as db:
        db.query(Project).filter_by(project_id="deck").update({"share_enabled": True, "share_token": "sample", "updated_at": 1.0})
        db.add_all(Project(project_id=f"deck-{i}", user_id=1, title="课程", topic="资料", scenario="general")
                   for i in range(75))
        db.add(User(id=2, username="other", password_hash="disabled"))
        db.add(Project(project_id="other", user_id=2, title="别人的", scenario="general", topic="资料",
                       share_enabled=True, share_token="someone-else"))
    result = client.get("/api/distribution/targets")
    assert "no-store" in result.headers["cache-control"]
    items = result.json()["targets"]
    assert len(items) == 79
    old = next(t for t in items if t["target_id"] == "deck")
    assert old["legacy_share_enabled"] and old["legacy_share_url"] == "/share/sample"
    assert old["page_count"] == 3 and old["latest_video_id"] == "job-deck"
    assert "someone-else" not in result.text
    assert client.get("/api/distribution/preview/landppt/other").status_code == 404
    with sessions() as db:
        assert ShareService(db).disable_sharing("deck", user_id=1)
    items = client.get("/api/distribution/targets").json()["targets"]
    assert not next(t for t in items if t["target_id"] == "deck")["legacy_share_url"]


def test_video_first_publish_uses_the_same_watermark_as_source(studio):
    client, _ = studio
    client.put("/api/distribution/policy/landppt/deck", json={"watermark_enabled": True, "watermark_text": "示例机构"})
    url = "/api/distribution/policy/video/job-deck"
    assert client.get(url).json()["policy"]["inherited"]
    policy = client.put(url, json={"share_ppt_enabled": True}).json()["policy"]
    assert policy["watermark_enabled"] and policy["watermark_text"] == "示例机构"
    assert client.put(url, json={"share_video_enabled": True, "expected_video_id": "changed"}).status_code == 409
