"""End-to-end tests for the standalone Banana Slides module (GPT-Image powered)."""

from __future__ import annotations

import asyncio
import base64
import json
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from PIL import Image
from pptx import Presentation

from landppt.banana_slides.exporter import build_pdf_bytes, build_pptx_bytes
from landppt.banana_slides.gpt_image_client import (
    GPTImageClient,
    GPTImageClientError,
    GPTImageRuntimeConfig,
    build_alpha_mask_from_normalized_bboxes,
    compute_dynamic_size,
    resolve_target_sizes,
)
from landppt.banana_slides.service import (
    BananaSlidesService,
    extract_json_payload,
    normalize_outline_pages,
)


def _make_sample_png_bytes(color=(30, 80, 160), size=(320, 180)) -> bytes:
    img = Image.new("RGB", size, color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_gpt_image_size_resolution():
    assert compute_dynamic_size("16:9", "1K") == "1280x720"
    assert compute_dynamic_size("16:9", "2K") == "2048x1152"
    assert compute_dynamic_size("9:16", "2K") == "1152x2048"
    assert resolve_target_sizes("gpt-image-2.6", "16:9", "2K") == ["2048x1152", "1536x1024"]
    assert resolve_target_sizes("gpt-image-1", "16:9", "2K") == ["1536x1024"]
    assert resolve_target_sizes("dall-e-3", "16:9", "2K") == ["1792x1024"]


def test_alpha_mask_from_normalized_bboxes():
    mask = build_alpha_mask_from_normalized_bboxes(
        (200, 100),
        [{"x1": 0.25, "y1": 0.2, "x2": 0.75, "y2": 0.8}],
        expand_px=0,
    )
    assert mask.mode == "RGBA"
    assert mask.size == (200, 100)
    # Outside box must be opaque (alpha=255), inside box must be transparent (alpha=0)
    assert mask.getpixel((5, 5))[3] == 255
    assert mask.getpixel((100, 50))[3] == 0


def test_extract_json_and_normalize_grouped_outline():
    raw = """<think>thinking...</think>
```json
{
  "title": "AI Agent 演进",
  "pages": [
    {"title": "封面", "points": ["2026 企业级落地路线图"]},
    {"part": "第一部分", "pages": [
      {"title": "核心痛点", "points": ["孤岛系统阻断自动化", "人工搬运耗时 60%"]}
    ]}
  ]
}
```"""
    parsed = extract_json_payload(raw)
    title, pages = normalize_outline_pages(parsed)
    assert title == "AI Agent 演进"
    assert len(pages) == 2
    assert pages[0]["part"] == ""
    assert pages[1]["part"] == "第一部分"
    assert pages[1]["points"] == ["孤岛系统阻断自动化", "人工搬运耗时 60%"]


def test_gpt_image_client_size_and_mask_fallbacks():
    sample_png = _make_sample_png_bytes((20, 120, 90), (256, 144))
    cfg = GPTImageRuntimeConfig(
        api_key="test-key",
        api_base="https://example.invalid/v1",
        model="gpt-image-2.6",
        quality="auto",
    )
    client = GPTImageClient(cfg)

    calls = []

    async def fake_post_gen(*, prompt, size):
        calls.append(("gen", size))
        if size == "2048x1152":
            raise GPTImageClientError("invalid size", status_code=400, raw_body="invalid size parameter")
        return sample_png, (256, 144)

    with patch.object(client, "_post_images_generations", side_effect=fake_post_gen):
        out_bytes, dims = asyncio.run(
            client.generate_slide_image(prompt="hello", aspect_ratio="16:9", resolution="2K")
        )
    assert dims == (256, 144)
    assert len(out_bytes) > 0
    assert calls == [("gen", "2048x1152"), ("gen", "1536x1024")]

    # Strict edits can retry a size but must preserve the mask. Legacy best-effort calls opt in to fallback.
    edit_calls = []

    async def fake_post_edit(*, prompt, ref_images, size, mask=None, use_array_field=False):
        edit_calls.append((size, len(ref_images), mask is not None, use_array_field))
        if mask is not None or size == "2048x1152":
            raise GPTImageClientError("mask unsupported", status_code=400, raw_body="bad request")
        return sample_png, (256, 144)

    src_img = Image.new("RGBA", (256, 144), (10, 20, 30, 255))
    mask_img = build_alpha_mask_from_normalized_bboxes((256, 144), [{"x1": 0.1, "y1": 0.1, "x2": 0.5, "y2": 0.5}])
    with patch.object(client, "_post_images_edits", side_effect=fake_post_edit):
        with pytest.raises(GPTImageClientError, match="mask unsupported"):
            asyncio.run(client.generate_slide_image(
                prompt="edit box", ref_images=[src_img, src_img], mask=mask_img,
                fallback_to_generation_on_edit_unsupported=False,
            ))
        assert edit_calls == [("2048x1152", 2, True, True), ("1536x1024", 2, True, True)]
        out_bytes, dims = asyncio.run(client.generate_slide_image(
            prompt="edit box", ref_images=[src_img], mask=mask_img,
            fallback_to_generation_on_edit_unsupported=True,
        ))
    assert dims == (256, 144)
    assert edit_calls[-1] == ("1536x1024", 1, False, False)


def test_exporters_produce_valid_pptx_and_pdf(tmp_path: Path):
    p1 = tmp_path / "slide1.png"
    p2 = tmp_path / "slide2.png"
    p1.write_bytes(_make_sample_png_bytes((11, 31, 59), (640, 360)))
    p2.write_bytes(_make_sample_png_bytes((20, 40, 80), (640, 360)))

    pptx_bytes = build_pptx_bytes(
        slides=[(p1, "封面", "副标题说明"), (p2, "核心结论", "效率提升 3 倍")],
        aspect_ratio="16:9",
    )
    prs = Presentation(BytesIO(pptx_bytes))
    assert len(prs.slides) == 2
    assert "封面" in prs.slides[0].notes_slide.notes_text_frame.text
    assert "效率提升 3 倍" in prs.slides[1].notes_slide.notes_text_frame.text

    pdf_bytes = build_pdf_bytes(image_paths=[p1, p2])
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 500


def test_end_to_end_banana_slides_service_closed_loop(tmp_path: Path, monkeypatch):
    """Verify complete workflow: create -> outline -> descriptions -> deck gen -> mask edit -> rollback -> export."""
    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path / "banana_store"))

    async def _run():
        from landppt.database.database import init_db
        from landppt.database.models import User
        from landppt.database.database import AsyncSessionLocal
        from sqlalchemy import select

        await init_db(bootstrap_admin=True)
        async with AsyncSessionLocal() as session:
            user = (await session.execute(select(User).limit(1))).scalar_one()
            uid = user.id

        svc = BananaSlidesService()

        # 1. Create project
        proj = await svc.create_project(
            uid,
            {
                "creation_type": "idea",
                "idea_prompt": "测试 Banana Slides 端到端闭环",
                "target_page_count": 3,
                "style_preset_id": "tech-modern",
                "aspect_ratio": "16:9",
                "resolution": "2K",
            },
        )
        pid = proj["id"]

        # 2. Generate outline (mock LLM)
        fake_outline = json.dumps(
            {
                "title": "端到端闭环测试",
                "pages": [
                    {"part": "", "title": "端到端闭环测试", "points": ["GPT-Image 驱动的图像 PPT"]},
                    {"part": "方案", "title": "三步交付极速成稿", "points": ["大纲-描述-生图一体化", "支持框选局部精修"]},
                ],
            },
            ensure_ascii=False,
        )
        with patch.object(svc, "_call_user_llm", new=AsyncMock(return_value=fake_outline)):
            proj = await svc.generate_outline(uid, pid)
        assert proj["title"] == "端到端闭环测试"
        assert len(proj["pages"]) == 2
        page1_id = proj["pages"][0]["id"]
        page2_id = proj["pages"][1]["id"]

        # 3. Generate descriptions (mock LLM)
        fake_descs = json.dumps(
            {
                "pages": [
                    {"id": page1_id, "title": "端到端闭环测试", "description_text": "端到端闭环测试\nGPT-Image 图像 PPT", "visual_notes": "", "layout_notes": "居中大标题"},
                    {"id": page2_id, "title": "三步交付极速成稿", "description_text": "- 大纲一键生成\n- 框选局部重绘", "visual_notes": "三步横向流程图标", "layout_notes": "上标题下三栏"},
                ]
            },
            ensure_ascii=False,
        )
        with patch.object(svc, "_call_user_llm", new=AsyncMock(return_value=fake_descs)):
            proj = await svc.generate_descriptions(uid, pid)
        assert proj["pages"][1]["visual_notes"] == "三步横向流程图标"

        # 4. Upload material
        mat = await svc.add_material(uid, pid, "chart.png", _make_sample_png_bytes((200, 100, 50)))
        assert mat["id"]

        # 5. Concurrent deck image generation (mock GPTImageClient + config)
        v1_png = _make_sample_png_bytes((15, 25, 45), (640, 360))
        v2_png = _make_sample_png_bytes((80, 20, 120), (640, 360))
        mock_cfg = GPTImageRuntimeConfig(
            api_key="sk-test",
            api_base="https://mock.local/v1",
            model="gpt-image-2.6",
        )
        with patch("landppt.banana_slides.service.resolve_gpt_image_config", new=AsyncMock(return_value=mock_cfg)), \
             patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(return_value=(v1_png, (640, 360)))):
            task = await svc.start_deck_image_generation(uid, pid, only_missing=False, use_cover_as_ref=True, concurrency=2)
            assert task["total"] == 2
            # Wait for background asyncio task to finish
            running_state = svc._tasks[pid]
            assert running_state.async_task is not None
            await running_state.async_task

        proj = await svc.get_project(uid, pid)
        assert proj["completed_image_count"] == 2
        assert proj["pages"][0]["current_version_number"] == 1
        assert proj["pages"][1]["current_version_number"] == 1

        # 6. Box-select mask local edit on page 2 -> creates v2
        with patch("landppt.banana_slides.service.resolve_gpt_image_config", new=AsyncMock(return_value=mock_cfg)), \
             patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(return_value=(v2_png, (640, 360)))) as edit_mock:
            edited_page = await svc.edit_page_image(
                uid,
                pid,
                page2_id,
                edit_instruction="把框选区域换成三柱对比柱状图",
                mask_bboxes=[{"x1": 0.5, "y1": 0.3, "x2": 0.9, "y2": 0.8}],
                edit_mode="redraw",
                material_ids=[mat["id"]],
            )
        assert edited_page["current_version_number"] == 2
        # Verify mask and ref_images (current slide + material) were passed to GPTImageClient
        call_kwargs = edit_mock.await_args.kwargs
        assert call_kwargs["mask"] is not None
        assert len(call_kwargs["ref_images"]) == 2

        # 7. Version history list & rollback to v1
        versions = await svc.list_page_versions(uid, pid, page2_id)
        assert len(versions) == 2
        v1_id = next(v["id"] for v in versions if v["version_number"] == 1)
        rolled_back = await svc.activate_page_version(uid, pid, page2_id, v1_id)
        assert rolled_back["current_version_number"] == 1

        # 8. Export PPTX & PDF
        pptx_name, pptx_bytes = await svc.export_project_pptx(uid, pid)
        pdf_name, pdf_bytes = await svc.export_project_pdf(uid, pid)
        assert pptx_name.endswith(".pptx")
        assert len(Presentation(BytesIO(pptx_bytes)).slides) == 2
        assert pdf_name.endswith(".pdf")
        assert pdf_bytes.startswith(b"%PDF-")

        # 9. Tenant isolation: another user cannot access this project
        with pytest.raises(KeyError):
            await svc.get_project(uid + 99999, pid)

        # 10. Cleanup project
        await svc.delete_project(uid, pid)
        with pytest.raises(KeyError):
            await svc.get_project(uid, pid)

    asyncio.run(_run())


def test_banana_slides_http_routes_and_auth(tmp_path: Path, monkeypatch):
    """Verify FastAPI web page + API routes require auth and serve end-to-end JSON & downloads."""
    from fastapi.testclient import TestClient
    from landppt.main import app
    from landppt.auth.middleware import get_current_user_required
    from landppt.database.database import init_db, SessionLocal
    from landppt.database.models import User

    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path / "banana_http"))
    asyncio.run(init_db(bootstrap_admin=True))

    with SessionLocal() as db:
        user = db.query(User).first()
        assert user is not None

    # Unauthenticated request to API should be rejected (401)
    with TestClient(app) as client:
        unauth = client.get("/api/banana-slides/status")
        assert unauth.status_code == 401

    # Authenticated requests via real session cookie through AuthMiddleware
    from landppt.auth.auth_service import get_auth_service

    auth_service = get_auth_service()
    with SessionLocal() as db:
        session_id = auth_service.create_session(db, user)

    try:
        with TestClient(app) as client:
            client.cookies.set("session_id", session_id)

            page_resp = client.get("/banana-slides", follow_redirects=False)
            assert page_resp.status_code == 303
            assert page_resp.headers["location"] == "/library/images"

            status_resp = client.get("/api/banana-slides/status")
            assert status_resp.status_code == 200
            status_json = status_resp.json()
            assert status_json["success"] is True
            assert len(status_json["presets"]) == 13
            assert {"editorial", "commercial-brochure", "real-photography", "premium-infographic",
                    "teaching-illustration"} <= {preset["id"] for preset in status_json["presets"]}
            assert "3:4" in status_json["supported_aspect_ratios"]

            create_resp = client.post(
                "/api/banana-slides/projects",
                json={
                    "title": "HTTP 路由测试",
                    "creation_type": "idea",
                    "idea_prompt": "测试 HTTP 接口",
                    "style_preset_id": "business-simple",
                    "aspect_ratio": "16:9",
                    "resolution": "2K",
                },
            )
            assert create_resp.status_code == 200
            project_id = create_resp.json()["project"]["id"]

            artwork = f"/courseware/artwork/{project_id}"
            bookmark = client.get(f"/banana-slides?project={project_id}&source=1&page=p", follow_redirects=False)
            assert bookmark.status_code == 303
            assert bookmark.headers["location"] == f"{artwork}?source=1&page=p"
            assert client.get("/courseware/artwork/missing").status_code == 404
            page_resp = client.get(artwork)
            assert page_resp.status_code == 200
            assert '"page": "banana-slides"' in page_resp.text
            assert project_id in page_resp.text
            assert "no-store" in page_resp.headers["cache-control"]

            add_page_resp = client.post(
                f"/api/banana-slides/projects/{project_id}/pages",
                json={"title": "封面页", "outline_points": ["要点一"]},
            )
            assert add_page_resp.status_code == 200
            page_id = add_page_resp.json()["page"]["id"]

            sample_png = _make_sample_png_bytes((11, 31, 59), (640, 360))
            mock_cfg = GPTImageRuntimeConfig(
                api_key="sk-test",
                api_base="https://mock.local/v1",
                model="gpt-image-2.6",
            )
            with patch("landppt.banana_slides.service.resolve_gpt_image_config", new=AsyncMock(return_value=mock_cfg)), \
                 patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(return_value=(sample_png, (640, 360)))):
                gen_resp = client.post(
                    f"/api/banana-slides/projects/{project_id}/pages/{page_id}/generate-image",
                    json={"use_cover_as_ref": False},
                )
            assert gen_resp.status_code == 200
            img_url = gen_resp.json()["page"]["image_url"]
            assert img_url and img_url.startswith(f"/api/banana-slides/files/{project_id}/")

            file_resp = client.get(img_url)
            assert file_resp.status_code == 200
            assert file_resp.headers["content-type"].startswith("image/png")

            pptx_resp = client.get(f"/api/banana-slides/projects/{project_id}/export/pptx")
            assert pptx_resp.status_code == 200
            assert len(Presentation(BytesIO(pptx_resp.content)).slides) == 1

            pdf_resp = client.get(f"/api/banana-slides/projects/{project_id}/export/pdf")
            assert pdf_resp.status_code == 200
            assert pdf_resp.content.startswith(b"%PDF-")

            # The first deliberate conversion creates the editable deck. Old bookmarks
            # open it directly. Maintenance stays on the exact original page.
            conversion = client.post(f"/api/courseware/from-image/{project_id}")
            assert conversion.status_code == 200
            pid = conversion.json()["project_id"]
            entry = client.get(artwork, follow_redirects=False)
            assert entry.status_code == 303
            assert entry.headers["location"] == f"/projects/{pid}/edit"
            original = client.get(f"{artwork}?source=1&page={page_id}")
            assert original.status_code == 200 and pid in original.text
            assert client.delete(f"/api/banana-slides/projects/{project_id}").status_code == 400
            assert client.get(img_url).status_code == 200

            from landppt.services.db_project_manager import DatabaseProjectManager
            from landppt.distribution.models import CoursewareSharePolicy, PublishedEdition

            assert asyncio.run(DatabaseProjectManager().delete_project(pid, user_id=user.id))
            with SessionLocal() as db:
                policy = CoursewareSharePolicy(user_id=user.id, target_kind="banana", target_id=project_id,
                                               share_ppt_enabled=True, share_ppt_token=project_id)
                db.add(policy)
                db.flush()
                policy_id = policy.id
                db.add(PublishedEdition(policy_id=policy_id, channel="ppt", content={}))
                db.commit()
            del_resp = client.delete(f"/api/banana-slides/projects/{project_id}")
            assert del_resp.status_code == 200
            assert client.get(artwork).status_code == 404
            with SessionLocal() as db:
                assert db.get(CoursewareSharePolicy, policy_id) is None
                assert db.get(PublishedEdition, (policy_id, "ppt")) is None
    finally:
        from landppt.database.models import UserSession

        with SessionLocal() as db:
            db.query(UserSession).filter(UserSession.session_id == session_id).delete()
            db.commit()



def test_interrupted_artwork_restores_page_status_and_retries_only_missing(tmp_path, monkeypatch):
    from landppt.database.database import AsyncSessionLocal, init_db
    from landppt.database.models import User
    from sqlalchemy import select

    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path / "interrupted"))
    cfg = GPTImageRuntimeConfig(api_key="sk-test", api_base="https://mock.local/v1", model="gpt-image-2.6")
    png = _make_sample_png_bytes((15, 25, 45), (640, 360))

    async def exercise():
        await init_db(bootstrap_admin=True)
        async with AsyncSessionLocal() as db:
            uid = await db.scalar(select(User.id).limit(1))
        svc = BananaSlidesService()
        pid = (await svc.create_project(uid, {"idea_prompt": "课堂练习"}))["id"]
        first = await svc.add_page(uid, pid, {"title": "第一课"})
        second = await svc.add_page(uid, pid, {"title": "第二课"})
        started = asyncio.Event()

        async def hold(**kwargs):
            started.set()
            await asyncio.Event().wait()

        with patch("landppt.banana_slides.service.resolve_gpt_image_config", new=AsyncMock(return_value=cfg)):
            with patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(side_effect=hold)):
                current = await svc.start_deck_image_generation(uid, pid, concurrency=1)
                await asyncio.wait_for(started.wait(), timeout=5)
                duplicate = await svc.start_deck_image_generation(uid, pid, concurrency=1)
                assert current["task_id"] == duplicate["task_id"]
                with pytest.raises(KeyError):
                    await svc.start_deck_image_generation(uid + 555, pid, concurrency=1)
                assert not await svc.stop_drawing(uid + 555, pid)
                assert await svc.stop_drawing(uid, pid)
            stopped = await svc.get_project(uid, pid)
            assert stopped["active_task"]["status"] == "cancelled"
            assert all(page["status"] != "GENERATING" for page in stopped["pages"])

            with patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(
                side_effect=[(png, (640, 360)), RuntimeError("绘制失败")],
            )):
                await svc.start_deck_image_generation(uid, pid, concurrency=1)
                await svc._tasks[pid].async_task
            partial = await svc.get_project(uid, pid)
            assert partial["status"] == "FAILED" and partial["active_task"]["status"] == "failed"
            assert partial["completed_image_count"] == 1
            assert partial["pages"][1]["status"] == "FAILED"

            with patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(return_value=(png, (640, 360)))):
                retry = await svc.start_deck_image_generation(uid, pid, only_missing=True, concurrency=1)
                assert retry["total"] == 1
                await svc._tasks[pid].async_task
                assert (await svc.get_project(uid, pid))["status"] == "COMPLETED"
                with patch.object(svc, "_persist_new_page_version", new=AsyncMock(side_effect=OSError("写入失败"))):
                    with pytest.raises(OSError):
                        await svc.generate_single_page_image(uid, pid, first["id"])
                    with pytest.raises(OSError):
                        await svc.edit_page_image(uid, pid, second["id"], edit_instruction="修改")
                with pytest.raises(ValueError, match="框选"):
                    await svc.edit_page_image(uid, pid, second["id"], edit_instruction="", edit_mode="erase")
            restored = await svc.get_project(uid, pid)
            assert all(page["status"] == "COMPLETED" and page["current_version_number"] == 1
                       and page["error_message"] == "写入失败" for page in restored["pages"])
            await svc.delete_project(uid, pid)

    asyncio.run(exercise())
