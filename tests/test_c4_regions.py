"""Check local image edits, masked model output and versioned HTML/SVG layers in an isolated database."""

import asyncio
import base64
from io import BytesIO
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from PIL import Image

from landppt.banana_slides.gpt_image_client import GPTImageClient, GPTImageClientError, GPTImageRuntimeConfig
from landppt.banana_slides.prompts import DETAIL_LEVEL_SPECS
from landppt.banana_slides.service import BananaSlidesService
from landppt.courseware import service
from landppt.services.slide.svg_page.shell import build_slide_html, svg_from_shell
from test_courseware_project import owner  # noqa: F401


def png(color, size=(200, 100)):
    output = BytesIO()
    Image.new("RGB", size, color).save(output, "PNG")
    return output.getvalue()


def data_url(color):
    return "data:image/png;base64," + base64.b64encode(png(color)).decode()


@pytest.mark.parametrize("svg", [True, False])
def test_region_layer_preserves_vector_source_script_and_revision(owner, svg):
    client, uid = owner
    markup = (build_slide_html('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">'
                               '<text x="35" y="60">原有标题</text></svg>')
              if svg else "<html><body><h1>原有标题</h1></body></html>")
    pid = service.create_deck(uid, "矢量选区", [
        dict(title="原页", html=markup, script="保留讲稿"),
        dict(title="相邻页", html="<body>另一页</body>", script="不要改我"),
    ], source_kind="test", source_id=uuid4().hex)
    root = "/api/courseware/projects/" + pid
    original = client.get(root).json()
    slide, neighbor = original["slides"]
    url = root + "/slides/" + slide["id"]
    payload = dict(version=1, digest=slide["digest"], rect=dict(x=.1, y=.25, w=.3, h=.4), image=data_url("red"))
    assert client.patch(url + "/region", json={**payload, "digest": "0" * 64}).status_code == 409
    assert client.patch(url + "/region", json={**payload, "rect": dict(x=.98, y=.1, w=.4, h=.5)}).status_code == 422
    assert client.patch(url + "/region", json={**payload, "image": "not an image"}).status_code == 422
    assert client.patch(root + "/slides/missing/region", json=payload).status_code == 404
    edited = client.patch(url + "/region", json=payload)
    assert edited.status_code == 200, edited.text[:240]
    saved = edited.json()
    assert saved["version"] == 2 and saved["slide_id"] == slide["id"]
    assert saved["digest"] != slide["digest"] and "原有标题" in saved["html"]
    if svg:
        assert '<image x="128.000" y="180.000" width="384.000" height="288.000"' in svg_from_shell(saved["html"])
        assert '<text x="35" y="60">原有标题</text>' in saved["html"]
    else:
        assert 'data-courseware-layer="image"' in saved["html"] and "left:128.00px" in saved["html"]
    assert client.patch(url + "/region", json=payload).status_code == 409
    current = client.get(root).json()
    assert current["slides"][0]["script"] == "保留讲稿" and current["slides"][1] == neighbor
    detail = client.get(url).json()
    assert detail["history"][0]["label"] == "选区修改" and detail["html"] == saved["html"]
    restored = client.patch(url, json=dict(version=2, digest=detail["digest"], restore=1))
    assert restored.status_code == 200
    assert client.get(url).json()["html"] == markup


def test_local_replace_never_calls_model_and_ai_preserves_unselected_pixels(owner, tmp_path, monkeypatch):
    client, uid = owner
    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path))
    svc = BananaSlidesService()
    cfg = GPTImageRuntimeConfig("offline", "https://mock.invalid", "gpt-image-2.6")
    boxes = [dict(x1=.25, y1=.2, x2=.75, y2=.8)]

    async def prepare():
        project = await svc.create_project(uid, {"title": "局部修改"})
        pid = project["id"]
        page = await svc.add_page(uid, pid, {"title": "选区"})
        material = await svc.add_material(uid, pid, "green.png", png("lime", (80, 80)))
        with patch("landppt.banana_slides.service.resolve_gpt_image_config", new=AsyncMock(return_value=cfg)), \
                patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(return_value=(png("navy"), (200, 100)))) as draw:
            await svc.generate_single_page_image(uid, pid, page["id"], detail_level="concise")
            assert DETAIL_LEVEL_SPECS["concise"] in draw.await_args.kwargs["prompt"]
        with pytest.raises(KeyError):
            await svc.edit_page_image(uid + 1000000, pid, page["id"], edit_instruction="不要越权")
        return pid, page["id"], material["id"]

    pid, page_id, material_id = asyncio.run(prepare())
    url = f"/api/banana-slides/projects/{pid}/pages/{page_id}"
    payload = dict(edit_mode="replace", mask_bboxes=boxes, material_ids=[material_id], version=1)
    with patch("landppt.banana_slides.service.resolve_gpt_image_config", side_effect=AssertionError("local only")):
        for invalid in ({"mask_bboxes": []}, {"material_ids": ["missing"]}, {"version": 2},
                        {"mask_bboxes": [dict(x1=.5, y1=.5, x2=.4, y2=.9)]}):
            assert client.post(url + "/edit-image", json={**payload, **invalid}).status_code == 400
        result = client.post(url + "/edit-image", json=payload)
        assert result.status_code == 200, result.text[:200]
        assert client.post(url + "/edit-image", json=payload).status_code == 400
    v2 = result.json()["page"]
    assert v2["current_version_number"] == 2
    with Image.open(BytesIO(client.get(v2["image_url"]).content)) as img:
        assert img.size == (200, 100)
        assert img.getpixel((50, 20))[:3] == (0, 255, 0)
        assert img.getpixel((149, 79))[:3] == (0, 255, 0)
        assert img.getpixel((150, 80))[:3] == (0, 0, 128)
    with patch("landppt.banana_slides.service.resolve_gpt_image_config", new=AsyncMock(return_value=cfg)), \
            patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(return_value=(png("red", (100, 80)), (100, 80)))) as draw:
        results = client.post(url + "/edit-image", json=dict(
            edit_mode="redraw", mask_bboxes=boxes, edit_instruction="调整选中的配图", version=2, detail_level="detailed"))
        assert results.status_code == 200, results.text[:300]
        arguments = draw.await_args.kwargs
        assert arguments["mask"] is not None and not arguments["fallback_to_generation_on_edit_unsupported"]
        assert DETAIL_LEVEL_SPECS["detailed"] in arguments["prompt"]
    with Image.open(BytesIO(client.get(results.json()["page"]["image_url"]).content)) as img:
        assert img.size == (200, 100)
        assert all(img.getpixel((x, y))[:3] == ((255, 0, 0) if 50 <= x < 150 and 20 <= y < 80 else (0, 0, 128))
                   for x in range(200) for y in range(100))
    versions = client.get(url + "/versions").json()["versions"]
    assert len(versions) == 3 and versions[0]["mask_bboxes"] == boxes
    assert sum(bool(v["is_current"]) for v in versions) == 1
    v1 = client.post(url + "/versions/" + versions[-1]["id"] + "/activate").json()["page"]
    assert v1["current_version_number"] == 1
    assert client.get(v1["image_url"]).content == png("navy")
    deck = client.post("/api/courseware/from-image/" + pid).json()
    slide = client.get("/api/courseware/projects/" + deck["project_id"]).json()["slides"][0]
    page_html = client.get(f"/courseware/artwork/{pid}?source=1").text
    assert "linked_slides" in page_html and slide["id"] in page_html


@pytest.mark.parametrize("model,base", [("dall-e-3", "https://offline.invalid"), ("gpt-image-2.6", "https://offline.invalid/chat/completions")])
def test_incompatible_endpoints_cannot_silently_remove_a_mask(model, base):
    client = GPTImageClient(GPTImageRuntimeConfig("offline", base, model))
    with Image.new("RGBA", (50, 60)) as img, patch.object(client, "_call_chat_completions") as chat, \
            patch.object(client, "_call_generations_with_fallbacks") as gen, pytest.raises(GPTImageClientError, match="蒙版"):
        asyncio.run(client.generate_slide_image(prompt="重绘选区", ref_images=[img], mask=img,
                                                 fallback_to_generation_on_edit_unsupported=False))
    chat.assert_not_called()
    gen.assert_not_called()


def test_page_generation_failure_and_cancellation_do_not_leave_a_lock(owner, tmp_path, monkeypatch):
    _, uid = owner
    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path))
    svc = BananaSlidesService()
    cfg = GPTImageRuntimeConfig("offline", "https://mock.invalid", "gpt-image-2.6")

    async def run():
        pid = (await svc.create_project(uid, {"title": "恢复绘制"}))["id"]
        page_id = (await svc.add_page(uid, pid, {"title": "重新尝试"}))["id"]
        with patch("landppt.banana_slides.service.resolve_gpt_image_config", new=AsyncMock(return_value=cfg)):
            with patch("landppt.banana_slides.service.build_slide_image_prompt", side_effect=ValueError("准备失败")), \
                    pytest.raises(ValueError, match="准备失败"):
                await svc.generate_single_page_image(uid, pid, page_id)
            assert (await svc.get_project(uid, pid))["pages"][0]["status"] != "GENERATING"
            with patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(side_effect=asyncio.CancelledError)), \
                    pytest.raises(asyncio.CancelledError):
                await svc.generate_single_page_image(uid, pid, page_id)
            assert (await svc.get_project(uid, pid))["pages"][0]["status"] != "GENERATING"
            with patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(return_value=(png("red"), (200, 100)))):
                result = await svc.generate_single_page_image(uid, pid, page_id)
                assert result["status"] == "COMPLETED" and result["current_version_number"] == 1

    asyncio.run(run())
