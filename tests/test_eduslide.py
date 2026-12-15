"""End-to-end tests for the standalone EduSlide AI module and MinerU Gradio HTTP adapter."""

from __future__ import annotations

import asyncio
import io
import json
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

import fitz
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pptx import Presentation

from landppt.eduslide.mineru_http import (
    _extract_layout_json_from_gradio_result,
    convert_gradio_layout_to_mineru_files,
    get_mineru_web_url,
)


def _make_sample_textbook_pdf() -> bytes:
    doc = fitz.open()
    # Page 1: Chapter 1 with embedded diagram figure
    p1 = doc.new_page()
    p1.insert_text((72, 72), "第1章 计算机网络概述", fontsize=18)
    p1.insert_text(
        (72, 110),
        "1.1 计算机网络的基本概念：计算机网络将分布在不同地理位置的独立计算机通过通信线路互联，实现资源共享与信息传输。",
        fontsize=11,
    )
    img = Image.new("RGB", (260, 160), (235, 243, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 110, 120], fill=(35, 95, 200), outline=(0, 0, 0), width=3)
    draw.rectangle([150, 20, 240, 120], fill=(40, 155, 95), outline=(0, 0, 0), width=3)
    draw.line([110, 70, 150, 70], fill=(0, 0, 0), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    p1.insert_image(fitz.Rect(72, 150, 332, 310), stream=buf.getvalue())
    p1.insert_text((72, 330), "图1-1 节点互联拓扑示意图", fontsize=10)

    # Page 2: Chapter 2
    p2 = doc.new_page()
    p2.insert_text((72, 72), "第2章 传输层协议", fontsize=18)
    p2.insert_text(
        (72, 110),
        "2.1 TCP 与 UDP 核心差异：TCP 面向连接并提供可靠字节流传输、流量控制与拥塞控制；UDP 面向无连接，低时延适合实时音视频。",
        fontsize=11,
    )
    raw = doc.tobytes()
    doc.close()
    return raw


def test_mineru_gradio_layout_conversion_and_figure_crop(tmp_path: Path):
    pdf_path = tmp_path / "source.pdf"
    pdf_path.write_bytes(_make_sample_textbook_pdf())

    layout = {
        "pages": [
            {
                "page_idx": 0,
                "blocks": [
                    {"type": "paragraph_title", "level": 1, "bbox": [0.1, 0.06, 0.6, 0.11], "content": "第1章 计算机网络概述"},
                    {
                        "type": "text",
                        "bbox": [0.1, 0.12, 0.85, 0.18],
                        "content": "计算机网络将分布在不同地理位置的独立计算机通过通信线路互联，实现资源共享与信息传输。",
                    },
                    {
                        "type": "image",
                        "bbox": [0.12, 0.17, 0.56, 0.37],
                        "content": "",
                        "captions": [{"content": "图1-1 节点互联拓扑示意图"}],
                    },
                ],
            },
            {
                "page_idx": 1,
                "blocks": [
                    {"type": "paragraph_title", "level": 1, "bbox": [0.1, 0.06, 0.6, 0.11], "content": "第2章 传输层协议"},
                    {
                        "type": "text",
                        "bbox": [0.1, 0.12, 0.85, 0.2],
                        "content": "TCP 面向连接并提供可靠字节流传输、流量控制与拥塞控制；UDP 面向无连接，低时延适合实时音视频。",
                    },
                ],
            },
        ],
        "metadata": {"producer": {"name": "mineru", "version": "4.4.6"}},
    }

    slots = ["status"] * 15 + [json.dumps(layout, ensure_ascii=False)]
    extracted = _extract_layout_json_from_gradio_result(slots)
    assert len(extracted["pages"]) == 2

    mineru_dir = tmp_path / "_mineru"
    content_path, middle_path, ver = convert_gradio_layout_to_mineru_files(extracted, pdf_path, mineru_dir, 2)
    assert ver == "mineru-gradio-4.4.6"
    assert content_path.is_file()
    assert middle_path.is_file()

    items = json.loads(content_path.read_text(encoding="utf-8"))
    image_items = [it for it in items if it.get("type") == "image"]
    assert len(image_items) == 1
    cropped = mineru_dir / image_items[0]["img_path"]
    assert cropped.is_file()
    with Image.open(cropped) as im:
        assert im.width >= 100 and im.height >= 100

    # Verify figures.py picks up the cropped figure seamlessly
    from landppt.eduslide.course_builder.figures import collect_figures

    figs = collect_figures(tmp_path, 1, 2, tmp_path / "out_figs", tmp_path)
    assert len(figs) == 1
    assert figs[0]["page"] == 1
    assert "图1-1" in figs[0]["caption"]


def test_mineru_url_default_and_override(monkeypatch):
    monkeypatch.delenv("EDUSLIDE_MINERU_URL", raising=False)
    monkeypatch.delenv("MINERU_WEB_URL", raising=False)
    assert get_mineru_web_url() == "http://192.168.1.229:7860"

    monkeypatch.setenv("EDUSLIDE_MINERU_URL", "http://10.0.0.5:7860/")
    assert get_mineru_web_url() == "http://10.0.0.5:7860"

    monkeypatch.setenv("EDUSLIDE_MINERU_URL", "disabled")
    assert get_mineru_web_url() == ""


def test_creator_uses_central_models_and_has_no_technical_config(monkeypatch):
    from fastapi import FastAPI
    from importlib import import_module
    from landppt.auth.middleware import get_current_user_required
    from landppt.database.models import User
    module = import_module("landppt.eduslide.router")
    settings = {"llm_key": "placeholder", "tts_key": "placeholder", "tts_model": "approved",
                "tts_protocol": "mimo", "tts_url": "https://configured.invalid/v1"}

    async def configured(_uid):
        return settings

    monkeypatch.setattr(module, "_resolve_user_model_defaults", configured)
    monkeypatch.setattr(module, "check_mineru_health", lambda: {"url": "internal", "reachable": True})
    app = FastAPI()
    app.include_router(module.router)
    app.dependency_overrides[get_current_user_required] = lambda: User(id=55, is_admin=False)
    with TestClient(app) as client:
        assert client.get("/api/eduslide/config").json() == {"llm_key_saved": True, "tts_key_saved": True}
        assert client.get("/api/eduslide/status").json()["mineru"] == {"configured": False, "reachable": True}
        old = client.get("/eduslide/app?project=42", follow_redirects=False)
        assert old.headers["location"] == "/eduslide?project=42"
    provider = module._configured_provider(module.Provider(voice="苏打", base_url="https://override.invalid"),
                                          settings, "tts", False)
    assert provider.model == "approved" and provider.voice == "苏打" and provider.base_url == settings["tts_url"]
    assert "internal" not in str(module._public_project({"parse": {"status": "failed", "log": "internal"}}))


def test_eduslide_http_end_to_end_draft_pptx_and_auth(tmp_path: Path, monkeypatch):
    """Verify auth enforcement, shell page, embedded app, upload, split, draft PPTX generation & ZIP export."""
    from landppt.auth.auth_service import get_auth_service
    from landppt.database.database import SessionLocal, init_db
    from landppt.database.models import User, UserSession
    from landppt.main import app

    monkeypatch.setenv("LANDPPT_EDUSLIDE_ROOT", str(tmp_path / "eduslide_store"))
    asyncio.run(init_db(bootstrap_admin=True))

    with SessionLocal() as db:
        user = db.query(User).first()
        assert user is not None

    with TestClient(app) as client:
        assert client.get("/api/eduslide/status").status_code == 401

    auth_service = get_auth_service()
    with SessionLocal() as db:
        session_id = auth_service.create_session(db, user)

    try:
        with TestClient(app) as client:
            client.cookies.set("session_id", session_id)

            # 1. Shell page + embedded app + rewritten app.js
            shell_resp = client.get("/eduslide")
            assert shell_resp.status_code == 200
            assert '"page": "eduslide"' in shell_resp.text

            app_resp = client.get("/eduslide/app")
            assert app_resp.status_code == 200
            assert app_resp.url.path == "/eduslide" and '"page": "eduslide"' in app_resp.text

            js_resp = client.get("/eduslide/static/app.js")
            assert js_resp.status_code == 200
            assert "/api/eduslide/projects" in js_resp.text

            with patch(
                "landppt.eduslide.router.check_mineru_health",
                return_value={"configured": True, "reachable": True, "url": "http://192.168.1.229:7860"},
            ):
                st_resp = client.get("/api/eduslide/status")
            assert st_resp.status_code == 200
            assert st_resp.json()["mineru"]["reachable"] is True

            cfg_resp = client.get("/api/eduslide/config")
            assert cfg_resp.status_code == 200
            assert "llm_url" in cfg_resp.json()

            # 2. Upload PDF (fast text extraction)
            pdf_bytes = _make_sample_textbook_pdf()
            up_resp = client.post(
                "/api/eduslide/projects",
                files={"file": ("net_textbook.pdf", pdf_bytes, "application/pdf")},
                data={"parser": "fast"},
            )
            assert up_resp.status_code == 200
            proj = up_resp.json()
            pid = proj["id"]
            assert proj["page_count"] == 2

            # 3. Split by pages (2 pages -> 1 lesson)
            split_resp = client.post(
                f"/api/eduslide/projects/{pid}/split",
                json={"mode": "pages", "size": 2},
            )
            assert split_resp.status_code == 200
            units = split_resp.json()
            assert len(units) == 1
            units[0]["slide_count"] = 3
            units[0]["minutes"] = 0

            save_u = client.put(f"/api/eduslide/projects/{pid}/units", json=units)
            assert save_u.status_code == 200

            # 4. Generate draft PPTX (no external LLM/TTS call needed in unit test)
            gen_resp = client.post(
                f"/api/eduslide/projects/{pid}/generate",
                json={
                    "units": units,
                    "llm": {
                        "protocol": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "model": "gpt-4.1",
                        "api_key": "",
                    },
                    "tts": {
                        "protocol": "mimo",
                        "base_url": "https://api.xiaomimimo.com/v1",
                        "model": "mimo-v2.5-tts",
                        "api_key": "",
                        "voice": "mimo_default",
                    },
                    "video": False,
                    "draft": True,
                    "template": "academic",
                    "subtitles": False,
                    "use_figures": True,
                    "teaching_style": "explain",
                },
            )
            assert gen_resp.status_code == 200
            job_id = gen_resp.json()["id"]

            # Poll until worker finishes
            deadline = time.monotonic() + 30
            job_data = {}
            while time.monotonic() < deadline:
                jr = client.get(f"/api/eduslide/projects/{pid}/jobs/{job_id}")
                assert jr.status_code == 200
                job_data = jr.json()
                if job_data["status"] in ("completed", "failed", "cancelled"):
                    break
                time.sleep(0.25)

            assert job_data["status"] == "completed", job_data
            assert len(job_data["results"]) == 1
            from landppt.database.models import Project, SlideData, SpeechScript
            deck_id = job_data["results"][0]["project_id"]
            with SessionLocal() as db:
                deck = db.query(Project).filter_by(user_id=user.id, project_id=deck_id).one()
                assert deck.project_metadata["source_id"] == f"{pid}:{job_id}:1"
                slides = db.query(SlideData).filter_by(project_id=deck_id).order_by(SlideData.slide_index).all()
                scripts = db.query(SpeechScript).filter_by(project_id=deck_id).order_by(SpeechScript.slide_index).all()
                assert len(slides) == len(scripts) == 3
                assert all(s.slide_metadata["book_id"] == pid and 'class="slide"' in s.html_content for s in slides)
                assert all(s.script_content for s in scripts)
                deck.title = "我的改稿"
                db.commit()
            registration = f"/api/eduslide/projects/{pid}/jobs/{job_id}/lessons/1/register"
            assert client.post(registration).json()["project_id"] == deck_id
            assert client.post(registration.replace("/1/register", "/0/register")).status_code == 404
            with SessionLocal() as db:
                assert db.query(Project).filter_by(project_id=deck_id).one().title == "我的改稿"
            pptx_url = job_data["results"][0]["pptx"]
            assert pptx_url.startswith("/api/eduslide/projects/")

            # 5. Download PPTX & ZIP
            pptx_resp = client.get(pptx_url)
            assert pptx_resp.status_code == 200
            prs = Presentation(io.BytesIO(pptx_resp.content))
            assert len(prs.slides) == 3

            zip_resp = client.get(job_data["archive"])
            assert zip_resp.status_code == 200
            assert zip_resp.content[:2] == b"PK"
            from landppt.distribution.models import CoursewareSharePolicy
            with SessionLocal() as db:
                db.add(CoursewareSharePolicy(user_id=user.id, target_kind="landppt", target_id=deck_id,
                                             watermark_enabled=True, watermark_text="教材交付测试"))
                db.commit()
            branded = client.get(pptx_url)
            assert branded.status_code == 200
            with zipfile.ZipFile(io.BytesIO(client.get(job_data["archive"]).content)) as archive:
                archived = archive.read("lesson-001/lesson.pptx")
            for content in (branded.content, archived):
                marked = Presentation(io.BytesIO(content))
                assert all(s.shapes[-1].name == "云智课件 · 品牌水印" for s in marked.slides)
            with SessionLocal() as db:
                db.query(CoursewareSharePolicy).filter_by(target_id=deck_id).delete()
                db.commit()
            assert client.get(pptx_url).content == pptx_resp.content
            assert client.get(job_data["archive"]).content == zip_resp.content

            # 6. Delete project cleanly
            del_resp = client.delete(f"/api/eduslide/projects/{pid}")
            assert del_resp.status_code == 200
    finally:
        with SessionLocal() as db:
            db.query(UserSession).filter(UserSession.session_id == session_id).delete()
            db.commit()
