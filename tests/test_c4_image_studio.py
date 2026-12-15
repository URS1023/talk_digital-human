"""Exercise the real authenticated app, SQLite history and local gallery without a model."""

import asyncio
import json
import time
from pathlib import Path
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from PIL import Image

from landppt.api import image_api
from landppt.auth.auth_service import get_auth_service
from landppt.auth.request_context import current_user_id
from landppt.banana_slides import image_studio as studio
from landppt.database.database import SessionLocal
from landppt.database.models import User
from landppt.services import storage
from landppt.services.storage.local_storage import LocalArtifactStorage
from landppt.services.image import image_service
from landppt.services.image.cache.image_cache import ImageCacheManager
from landppt.services.image.providers.local_storage_provider import FileSystemStorageProvider
from test_courseware_project import owner  # noqa: F401

API = "/api/image-studio"


def png(color="blue", size=(144, 96)):
    output = BytesIO()
    with Image.new("RGB", size, color) as im:
        im.save(output, "PNG")
    return output.getvalue()


def login(client):
    with SessionLocal() as db:
        user = User(username="studio-" + uuid4().hex, password_hash="disabled", is_admin=False)
        db.add(user)
        db.commit()
        uid = user.id
        session = get_auth_service().create_session(db, user)
    client.cookies.clear()
    client.cookies.set("session_id", session)
    return uid


def options(**overrides):
    return {"request_id": uuid4().hex, "prompt": "云层中的光", "negative_prompt": "水印",
            "aspect_ratio": "3:4", "resolution": "1K", "style": "teaching-illustration",
            "count": 1, **overrides}


def send(client, payload, refs=(), extra=()):
    files = [("options", (None, json.dumps(payload)))]
    files.extend(("references", entry) for entry in refs)
    return client.post(API + "/jobs", files=files + list(extra))


def wait(client, key):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        response = client.get(API + "/jobs/" + key)
        assert response.status_code == 200, response.text[:150]
        info = response.json()
        if not info["running"]:
            return info
        time.sleep(.03)
    pytest.fail("Image studio batch did not finish")


@pytest.fixture()
def studio_client(owner, tmp_path, monkeypatch):
    client, _ = owner
    uid = login(client)
    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path / "artwork"))
    state = SimpleNamespace(uid=uid, calls=[], active=0, peak=0, bad=set(), delay=.01,
                            config=studio.GPTImageRuntimeConfig("fake-credential", "https://drawing.invalid", "gpt-image-2.6"),
                            settings={"enable_image_service": True, "enable_ai_generation": True,
                                      "default_ai_image_provider": "openai_image"})

    async def config(category, user_id):
        assert user_id is None and category == "image_service"
        return state.settings

    async def resolve(user_id):
        assert user_id is None
        return state.config

    async def generate(self, **args):
        n = len(state.calls)
        state.calls.append({**args, "refs": [ref.getpixel((0, 0))[:3] for ref in args["ref_images"] or []]})
        state.active += 1
        state.peak = max(state.peak, state.active)
        try:
            await asyncio.sleep(state.delay)
            if n in state.bad:
                raise studio.GPTImageClientError("fake-credential " + self.config.api_base, status_code=429)
            return png(["red", "yellow", "green", "teal"][n % 4]), (123, 234)
        finally:
            state.active -= 1

    monkeypatch.setattr(studio, "get_db_config_service", lambda: SimpleNamespace(get_config_by_category=config))
    monkeypatch.setattr(studio, "resolve_gpt_image_config", resolve)
    monkeypatch.setattr(studio.GPTImageClient, "generate_slide_image", generate)
    return client, state


def test_account_scope_page_download_and_history_can_survive_refresh(studio_client, tmp_path):
    client, state = studio_client
    response = client.get("/image-studio")
    assert response.status_code == 200 and '"page": "image-studio"' in response.text
    assert "no-store" in response.headers["cache-control"]
    initial = client.get(API)
    assert initial.json()["jobs"] == [] and initial.json()["settings"]["references"]
    assert "fake-credential" not in initial.text and "drawing.invalid" not in initial.text
    assert not state.calls
    data = options()
    refs = [("ref.png", png(color), "image/png") for color in ("navy", "red", "yellow", "lime")]
    created = send(client, data, refs)
    assert created.status_code == 200, created.text[:160]
    key = created.json()["id"]
    job = wait(client, key)
    assert job == client.get(API).json()["jobs"][0]
    assert client.get(API, params={"lookup": data["request_id"]}).json()["recovered_id"] == key
    assert client.get(API, params={"lookup": uuid4().hex}).json()["recovered_id"] is None
    assert job["options"]["reference_count"] == 4 and "request_id" not in job["options"]
    assert job["results"][0]["width"] == 144 and job["results"][0]["height"] == 96
    args = state.calls[0]
    assert args["aspect_ratio"] == "3:4" and args["resolution"] == "1K"
    assert "云层中的光" in args["prompt"] and "水印" in args["prompt"]
    assert studio.get_style_preset("teaching-illustration")["prompt"] in args["prompt"]
    assert args["refs"] == [(0, 0, 128), (255, 0, 0), (255, 255, 0), (0, 255, 0)]
    assert args["fallback_to_generation_on_edit_unsupported"] is False
    path = API + "/jobs/" + key
    image = path + "/images/0"
    preview = client.get(image)
    assert preview.status_code == 200 and preview.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(preview.content)) as stored:
        assert stored.getpixel((0, 0))[:3] == (255, 0, 0)
    download = client.get(image + "?download=true")
    assert download.content == preview.content and "attachment" in download.headers["content-disposition"]
    assert "no-store" in download.headers["cache-control"]
    assert len(list((tmp_path / "artwork").rglob("*.webp"))) == 1
    assert client.get(path + "/images/3").status_code == 404
    assert send(client, data, refs).json() == job and len(state.calls) == 1
    assert send(client, {**data, "prompt": "修改描述"}, refs).status_code == 409
    other = login(client)
    assert other != state.uid and client.get(API).json()["jobs"] == []
    for method, url in (("get", path), ("get", image), ("post", image + "/save"), ("delete", path)):
        assert getattr(client, method)(url).status_code == 404
    assert client.delete(API + "/jobs").json()["removed"] == 0
    assert len(list((tmp_path / "artwork").rglob("*.webp"))) == 1
    client.cookies.clear()
    assert client.get(API, follow_redirects=False).status_code in (401, 403, 302, 303, 307)
    assert client.get(image, follow_redirects=False).status_code in (401, 403, 302, 303, 307)


def test_replay_running_batch_and_partial_failure_keep_successful_images(studio_client):
    client, state = studio_client
    state.bad = {1}
    state.delay = .25
    payload = options(count=4, resolution="2K", aspect_ratio="4:3")
    key = send(client, payload).json()["id"]
    path = API + "/jobs/" + key
    assert send(client, payload).json()["id"] == key
    assert send(client, options()).status_code == 409
    assert client.delete(path).status_code == 409 and client.delete(API + "/jobs").status_code == 409
    job = wait(client, key)
    assert len(state.calls) == 4 and state.peak == 2
    assert [r["index"] for r in job["results"]] == list(range(4))
    failed = [r for r in job["results"] if "error" in r]
    assert len(failed) == 1 and "繁忙" in failed[0]["error"] and "fake-credential" not in str(job)
    for row in job["results"]:
        assert client.get(path + "/images/" + str(row["index"])).status_code == (404 if "error" in row else 200)
    assert client.delete(path).json() == {"removed": 1}
    assert client.get(API).json()["jobs"] == [] and client.get(path + "/images/3").status_code == 404


def test_invalid_references_and_overrides_never_reach_drawing(studio_client):
    client, state = studio_client
    for change in ({"count": 0}, {"count": 5}, {"count": True}, {"style": "missing"},
                   {"prompt": "   "}, {"aspect_ratio": "3:2"}, {"resolution": "4K"},
                   {"provider": "other"}, {"request_id": "../escape"}, {"negative_prompt": "x" * 1001}):
        assert send(client, options(**change)).status_code == 422
    assert send(client, options(), extra=[("provider", (None, "x"))]).status_code == 422
    for refs in ([("a.png", b"junk", "image/png")], [("a.jpg", png(), "image/jpeg")],
                 [("a.svg", b"<svg/>", "image/svg+xml")], [(None, "http://localhost/local")],
                 [("a.png", png(), "image/png")] * 5):
        assert send(client, options(), refs).status_code in (400, 422)
    assert not state.calls and not client.get(API).json()["jobs"]


def test_global_switches_capabilities_and_no_silent_reference_fallback(studio_client):
    client, state = studio_client
    for option in ("enable_image_service", "enable_ai_generation"):
        state.settings[option] = False
        assert not client.get(API).json()["settings"]["configured"]
        assert send(client, options()).status_code == 503
        state.settings[option] = True
    state.config.api_key = ""
    assert send(client, options()).status_code == 503
    state.config.api_key = "fake-credential"
    state.config.model = "dall-e-3"
    assert not client.get(API).json()["settings"]["references"]
    assert send(client, options(), [("r.png", png(), "image/png")]).status_code == 422
    assert not state.calls


@pytest.fixture()
def local_gallery(tmp_path, monkeypatch):
    artifacts = storage.ArtifactService(LocalArtifactStorage(str(tmp_path / "catalogue")))
    monkeypatch.setattr(storage, "get_artifact_service", lambda: artifacts)
    monkeypatch.setattr(image_api, "get_artifact_service", lambda: artifacts)
    cache = ImageCacheManager({"base_dir": str(tmp_path / "cache")})
    provider = FileSystemStorageProvider({"base_dir": str(tmp_path / "stage")})
    monkeypatch.setattr(image_service.provider_registry, "get_storage_providers", lambda: [provider])
    service = object.__new__(image_service.ImageService)
    service.config, service.initialized, service.cache_manager = {}, True, cache
    monkeypatch.setattr(image_service, "get_image_service", lambda: service)
    monkeypatch.setattr(image_api, "get_image_service", lambda: service)
    return service


def test_local_gallery_ownership_deduplication_and_independent_lifetime(studio_client, local_gallery):
    client, state = studio_client
    service = local_gallery
    key = send(client, options()).json()["id"]
    wait(client, key)
    path = API + f"/jobs/{key}/images/0"
    original = client.get(path).content
    saved = client.post(path + "/save")
    assert saved.status_code == 200, saved.text[:150]
    assert client.post(path + "/save").json() == saved.json()
    image_id = saved.json()["image_id"]
    assert image_id.startswith(f"u{state.uid}_")
    gallery = client.get("/api/image/gallery/list", params={"search": "云层中的光"}).json()
    assert [row["image_id"] for row in gallery["images"]] == [image_id]
    assert client.get("/api/image/download/" + image_id).content == original
    assert client.get(API).json()["jobs"][0]["results"][0]["image_id"] == image_id
    assert client.delete(API + "/jobs").json()["removed"] == 1
    assert client.get(path).status_code == 404

    async def verify():
        token = current_user_id.set(state.uid)
        try:
            item = await service.get_image(image_id)
            assert item.owner_user_id == state.uid and item.title == "云层中的光"
            assert Path(item.local_path).read_bytes() == original
            current_user_id.set(state.uid + 1)
            assert await service.get_image(image_id) is None
        finally:
            current_user_id.reset(token)
    asyncio.run(verify())


def test_failed_save_and_full_history_never_remove_results_or_start_inference(studio_client, monkeypatch):
    client, state = studio_client
    key = send(client, options()).json()["id"]
    wait(client, key)
    path = API + f"/jobs/{key}/images/0"
    monkeypatch.setattr(studio, "save_gallery_image", AsyncMock(side_effect=ValueError("素材库空间不足")))
    assert client.post(path + "/save").status_code == 409
    monkeypatch.setattr(studio, "MAX_BATCHES", 1)
    assert send(client, options()).status_code == 409
    assert client.get(path).status_code == 200 and len(state.calls) == 1


def test_stop_skips_unstarted_requests_and_keeps_finished_files(studio_client):
    client, state = studio_client
    state.delay = .45
    job = send(client, options(count=4)).json()
    deadline = time.monotonic() + 3
    while len(state.calls) < 2 and time.monotonic() < deadline:
        time.sleep(.01)
    assert len(state.calls) == 2
    result = client.post(API + "/jobs/" + job["id"] + "/stop")
    assert result.json()["stopping"]
    job = wait(client, job["id"])
    assert len(state.calls) == 2 and len(job["results"]) == 4
    assert sum(bool(r.get("width")) for r in job["results"]) == 2
    assert sum("已停止" in r.get("error", "") for r in job["results"]) == 2


def test_browser_round_trip_through_application_gallery_and_second_generation(studio_client, local_gallery):
    """Only the paid drawing engine is simulated. Real templates, routes, files and DB."""
    import mimetypes
    from urllib.parse import urlsplit

    from playwright.sync_api import expect, sync_playwright
    from test_app_ui import ANTD_DIR, STATIC

    client, state = studio_client
    errors = []

    def handle(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != "studio.test":
            return route.abort()
        if url.path.startswith("/static/"):
            root, prefix = (ANTD_DIR, "/static/antd/") if url.path.startswith("/static/antd/") else (STATIC, "/static/")
            path = (root / url.path.removeprefix(prefix)).resolve()
            if path.is_relative_to(root.resolve()) and path.is_file():
                return route.fulfill(body=path.read_bytes(), content_type=mimetypes.guess_type(str(path))[0])
            return route.fulfill(status=404, body="")
        if url.path == "/image-studio" or url.path.startswith(("/api/image-studio", "/api/image/")):
            headers = {"Content-Type": req.headers["content-type"]} if "content-type" in req.headers else {}
            res = client.request(req.method, url.path + "?" + url.query, content=req.post_data_buffer, headers=headers)
            if res.status_code >= 400:
                errors.append((url.path, res.status_code))
            safe = {k: v for k, v in res.headers.items() if k.lower() in {"content-disposition", "content-type", "cache-control"}}
            return route.fulfill(status=res.status_code, headers=safe, body=res.content)
        return route.fulfill(json={"enabled": False, "notifications": []})

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.set_default_timeout(8000)
            page.route("**/*", handle)
            page.on("pageerror", lambda exc: errors.append(type(exc).__name__))
            page.goto("http://studio.test/image-studio", wait_until="networkidle")
            page.get_by_label("正向提示词", exact=True).fill("生成后从图床复用")
            page.locator('input[type="file"]').set_input_files(dict(name="ref.png", mimeType="image/png", buffer=png("blue")))
            expect(page.get_by_alt_text("参考图 1")).to_be_visible()
            page.get_by_role("button", name="生成图片").click()
            expect(page.get_by_text("原图 144 × 96 px")).to_be_visible()
            page.get_by_role("button", name="保存到图床").click()
            expect(page.get_by_role("button", name="已存入图床")).to_be_disabled()
            page.reload(wait_until="networkidle")
            expect(page.get_by_role("button", name="已存入图床")).to_be_disabled()
            page.get_by_role("button", name="从图床选择").click()
            page.get_by_role("button", name="使用图片 生成后从图床复用").click()
            expect(page.get_by_alt_text("参考图 1")).to_be_visible()
            page.get_by_label("正向提示词", exact=True).fill("用刚保存的图再绘制")
            page.get_by_role("button", name="生成图片").click()
            expect(page.locator(".is-caption")).to_have_text("用刚保存的图再绘制")
            assert len(state.calls) == 2
            assert state.calls[0]["refs"] == [(0, 0, 255)] and state.calls[1]["refs"] == [(255, 0, 0)]
            assert not errors
        finally:
            browser.close()


def test_incomplete_gallery_write_reports_failure_and_can_be_repaired(studio_client, local_gallery, monkeypatch):
    client, state = studio_client
    key = send(client, options()).json()["id"]
    wait(client, key)
    path = API + f"/jobs/{key}/images/0"
    artifacts = storage.get_artifact_service()
    with monkeypatch.context() as broken:
        broken.setattr(artifacts, "save_file", AsyncMock(side_effect=OSError("catalogue offline")))
        assert client.post(path + "/save").status_code == 503
        assert client.get(path).status_code == 200
        assert not client.get(API).json()["jobs"][0]["results"][0]["image_id"]
    saved = client.post(path + "/save")
    assert saved.status_code == 200 and len(state.calls) == 1
    assert client.get(API).json()["jobs"][0]["results"][0]["image_id"] == saved.json()["image_id"]


@pytest.mark.parametrize("provider", ["dalle", "gemini", "stable_diffusion", "siliconflow", "pollinations"])
def test_existing_text_only_services_follow_admin_choice_without_reference_loss(
    studio_client, monkeypatch, tmp_path, provider,
):
    from landppt.services.image.config import image_config

    client, state = studio_client
    state.settings["default_ai_image_provider"] = provider
    config = SimpleNamespace(load_config_from_db_async=AsyncMock(), is_provider_configured=lambda name: name == provider)
    monkeypatch.setattr(image_config, "ImageServiceConfig", lambda: config)
    path = tmp_path / "output.png"
    path.write_bytes(png("navy"))
    item = SimpleNamespace(image_id="gallery-image", local_path=str(path))
    shared = SimpleNamespace(reload_providers_for_user=AsyncMock(), generate_image=AsyncMock(
        return_value=SimpleNamespace(success=True, image_info=item),
    ))
    monkeypatch.setattr(image_service, "get_image_service", lambda: shared)
    settings = client.get(API).json()["settings"]
    assert settings["configured"] and settings["auto_gallery"] and not settings["references"]
    assert send(client, options(), [("ref.png", png(), "image/png")]).status_code == 422
    assert not shared.generate_image.called
    job = wait(client, send(client, options()).json()["id"])
    assert job["results"][0]["width"] == 144 and not state.calls
    args = shared.generate_image.await_args.args[0]
    assert args.provider.value == provider and args.negative_prompt == "水印"
    assert args.height > args.width and args.num_images == 1
    shared.reload_providers_for_user.assert_awaited_with(None)


def test_crashed_worker_releases_stale_batch_without_automatically_redrawing(studio_client):
    client, state = studio_client
    key = uuid4().hex
    with SessionLocal() as db:
        db.add(studio.StudioJob(id=key, user_id=state.uid, active_user=state.uid, updated_at=time.time() - 2000,
                                options=options(count=2), fingerprint="0" * 64, results=[]))
        db.commit()
    status = client.get(API).json()["jobs"][0]
    assert not status["running"] and len(status["results"]) == 2
    assert all("中断" in r["error"] for r in status["results"]) and not state.calls
    assert wait(client, send(client, options()).json()["id"])["results"][0]["height"] == 96
    assert len(state.calls) == 1
