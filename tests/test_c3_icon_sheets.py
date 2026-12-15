"""Offline GPT-Image sheet contracts, alpha quality, ownership and agent placement."""
import asyncio
import io
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from PIL import Image, ImageDraw

from landppt.auth.middleware import get_current_user_required
from landppt.auth.request_context import current_user_id
from landppt.banana_slides import gpt_image_client as client
from landppt.services.image import image_service
from landppt.services.image.cache.image_cache import ImageCacheManager
from landppt.services.image.models import ImageSourceType
from landppt.services.image.providers.local_storage_provider import FileSystemStorageProvider
from landppt.services.slide.edit_agent import SlideEditToolbox
from landppt.web.route_modules import slide_edit_agent_routes
from test_slide_edit_agent_image_tool import _generator, _toolbox


def sheet(grid=2, size=321, blank=None):
    image = Image.new("RGB", (size, size), "white")
    draw = ImageDraw.Draw(image)
    for i in range(grid**2):
        if i == blank:
            continue
        y, x = divmod(i, grid)
        cx, cy = (x * 2 + 1) * size // (grid * 2), (y * 2 + 1) * size // (grid * 2)
        r = size // (4 * grid)
        draw.ellipse((cx-r, cy-r, cx+r, cy+r), fill=(16 + i * 12, 40, 184))
        draw.rectangle((cx-4, cy+r+3, cx+4, cy+r+8), fill=(230, 235, 240))
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.parametrize("grid,count", [(1, 1), (2, 3), (2, 4), (4, 7), (4, 16)])
def test_cell_order_feathering_and_real_transparency(grid, count):
    icons = client.split_icon_sheet(sheet(grid), grid, count)
    assert len(icons) == count
    for i, data in enumerate(icons):
        with Image.open(io.BytesIO(data)) as image:
            assert image.format == "WEBP" and image.mode == "RGBA"
            assert image.getpixel((0, 0))[3] == 0
            assert image.getpixel((image.width // 2, image.height // 2)) == (16 + 12*i, 40, 184, 255)
            assert any(40 < value < 220 for value in image.getchannel("A").getdata())


def test_blank_or_invalid_sheet_is_rejected_before_any_write():
    with pytest.raises(ValueError, match="第 3 格"):
        client.split_icon_sheet(sheet(blank=2), 2, 4)
    with pytest.raises(ValueError):
        client.split_icon_sheet(b"bad response", 1, 1)
    with pytest.raises(ValueError):
        client.split_icon_sheet(sheet(), 2, 5)


@pytest.fixture
def engine(monkeypatch, tmp_path):
    state = SimpleNamespace(calls=[], owners=[], missing=False, store={}, removed=[], failed=None)
    cache = ImageCacheManager({"base_dir": str(tmp_path / "cache")})

    async def config(owner):
        state.owners.append(owner)
        return SimpleNamespace(is_configured=not state.missing, is_gpt_image=True)

    async def render(self, **params):
        state.calls.append(params)
        description = json.loads(params["prompt"])
        grid = int(description["grid"][0])
        return sheet(grid), (321, 321)

    class Gallery:
        cache_manager = cache

        async def get_image(self, key):
            return state.store.get(key)

        async def upload_image(self, request, data):
            assert current_user_id.get() == 7 and request.source_type == ImageSourceType.AI_GENERATED
            if request.title == state.failed:
                return SimpleNamespace(success=False, error_code="storage_quota_exceeded")
            key = cache._scoped_cache_key(7, cache._generate_content_hash(data))
            state.store[key] = data
            return SimpleNamespace(success=True, image_info=SimpleNamespace(image_id=key))

        async def delete_image(self, key):
            state.removed.append(key)
            state.store.pop(key)

    monkeypatch.setattr(client, "resolve_gpt_image_config", config)
    monkeypatch.setattr(client.GPTImageClient, "generate_slide_image", render)
    monkeypatch.setattr(image_service, "get_image_service", Gallery)
    return state


def api():
    app = FastAPI()
    app.include_router(slide_edit_agent_routes.router)
    app.dependency_overrides[get_current_user_required] = lambda: SimpleNamespace(id=7)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://offline")


@pytest.mark.asyncio
async def test_sheet_api_uses_one_square_2k_call_and_saves_ordered_owner_urls(engine):
    cells = [{"key": f"node-{i}", "prompt": f"图标{i}"} for i in range(5)]
    async with api() as http:
        response = await http.post("/api/ai/icons/generate-sheet", json={"items": cells, "style_hint": "玻璃"})
        assert response.status_code == 200, response.text
        data = response.json()
        assert [item["key"] for item in data] == [c["key"] for c in cells]
        assert all(row["url"] == "/api/image/view/" + row["image_id"] for row in data)
        assert all(row["image_id"] in engine.store and row["image_id"].startswith("u7_") for row in data)
        assert len(engine.calls) == 1 and engine.owners == [7]
        assert engine.calls[0]["aspect_ratio"] == "1:1" and engine.calls[0]["resolution"] == "2K"
        assert json.loads(engine.calls[0]["prompt"])["grid"].startswith("4x4")
        response = await http.post("/api/ai/icons/generate-sheet", json={"prompt": "独立图标"})
        assert response.status_code == 200 and response.json()[0]["key"] == "image"
        assert current_user_id.get() is None


@pytest.mark.asyncio
async def test_sheet_api_validation_and_offline_failure_never_call_real_provider(engine):
    cell = {"key": "a", "prompt": "主题"}
    async with api() as http:
        for value in ({}, {"items": []}, {"items": [cell, cell]}, {"items": [cell] * 17},
                      {"items": [cell], "prompt": "冲突"}, {"prompt": "   "},
                      {"prompt": "单张", "provider": "untrusted"},
                      {"items": [{"key": str(i), "prompt": "图标"} for i in range(5)], "grid": 2}):
            assert (await http.post("/api/ai/icons/generate-sheet", json=value)).status_code == 422
        engine.missing = True
        assert (await http.post("/api/ai/icons/generate-sheet", json={"items": [cell]})).status_code == 503
    assert not engine.calls and not engine.store


@pytest.mark.asyncio
async def test_failed_sheet_cleanup_does_not_delete_deduplicated_artwork(engine):
    cells = [{"key": str(i), "prompt": "图标"} for i in range(3)]
    first = await client.generate_icon_sheet(7, cells[:1], grid=2)
    engine.failed = "2"
    with pytest.raises(ValueError, match="空间不足"):
        await client.generate_icon_sheet(7, cells, grid=2)
    assert list(engine.store) == [first[0]["image_id"]] and len(engine.removed) == 1


@pytest.mark.asyncio
async def test_registered_tool_is_scoped_and_can_place_generated_icons(engine):
    assert "generate_icon_sheet" not in SlideEditToolbox.tool_names()
    assert "generate_icon_sheet" in SlideEditToolbox.tool_names(True)
    assert "generate_icon_sheet" in {row["name"] for row in SlideEditToolbox.text_reference(True)}
    generator = _generator(max_images=1)
    generator.user_id = 7
    toolbox, draft = _toolbox(generator)
    args = {"items": [{"key": "课程", "description": "书本"}, {"key": "评价", "description": "星星"}]}
    result = await toolbox.aexecute("generate_icon_sheet", args)
    assert result.ok and not draft.changed and result.data["remaining_images"] == 0
    assert not (await toolbox.aexecute("generate_icon_sheet", args)).ok
    assert not (await toolbox.aexecute("generate_image", {"prompt": "tried again"})).ok
    assert len(engine.calls) == 1 and len(result.data["items"]) == 2
    placed = await toolbox.aexecute("insert_html", {"selector": ".visual", "position": "append",
                                                   "html": result.data["usage"][1]})
    assert placed.ok and result.data["items"][1]["url"] in draft.clean_html()
    assert toolbox.execute("validate_draft", {}).ok


@pytest.mark.asyncio
async def test_real_local_gallery_round_trip_and_owner_isolation(engine, monkeypatch, tmp_path):
    from landppt.services import storage

    class LocalArtifacts:
        async def get_task_artifact(self, *args, **kwargs):
            return None
        async def save_file(self, *args, **kwargs):
            pass
    monkeypatch.setattr(storage, "get_artifact_service", LocalArtifacts)
    cache = ImageCacheManager({"base_dir": str(tmp_path / "real")})
    provider = FileSystemStorageProvider({"base_dir": str(tmp_path / "stage")})
    monkeypatch.setattr(image_service.provider_registry, "get_storage_providers", lambda: [provider])
    service = object.__new__(image_service.ImageService)
    service.config, service.initialized, service.cache_manager = {}, True, cache
    monkeypatch.setattr(image_service, "get_image_service", lambda: service)
    result = await client.generate_icon_sheet(7, [{"key": "学习", "prompt": "书本"}])
    key = result[0]["image_id"]
    token = current_user_id.set(7)
    try:
        item = await service.get_image(key)
        assert item.owner_user_id == 7 and item.title == "学习"
        with Image.open(item.local_path) as image:
            assert image.mode == "RGBA" and image.getpixel((0, 0))[3] == 0
        current_user_id.set(8)
        assert await service.get_image(key) is None
    finally:
        current_user_id.reset(token)
    await asyncio.sleep(0)


def test_2k_sheet_preserves_full_cell_resolution():
    icons = client.split_icon_sheet(sheet(grid=4, size=2048), 4, 16)
    assert len(icons) == 16
    for raw in icons:
        with Image.open(io.BytesIO(raw)) as cell:
            assert cell.size == (512, 512) and cell.mode == "RGBA"
