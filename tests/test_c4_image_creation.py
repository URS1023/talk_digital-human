"""Image project formats and presets use the real local database and exporters."""

import asyncio
from io import BytesIO
from unittest.mock import AsyncMock, patch

from PIL import Image
from pptx import Presentation

from landppt.banana_slides.gpt_image_client import GPTImageClient, GPTImageRuntimeConfig, compute_dynamic_size, resolve_target_sizes
from landppt.banana_slides.presets import get_style_preset, resolve_effective_style_prompt
from landppt.banana_slides.service import BananaSlidesService


def test_image_wizard_formats_survive_create_edit_generation_and_export(tmp_path, monkeypatch):
    from landppt.database.database import SessionLocal, init_db
    from landppt.database.models import User

    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path))
    image = BytesIO()
    Image.new("RGB", (360, 480), "#148787").save(image, "PNG")
    cfg = GPTImageRuntimeConfig(api_key="offline", api_base="https://example.invalid", model="gpt-image-2.6")

    async def run():
        await init_db(bootstrap_admin=True)
        with SessionLocal() as db:
            uid = db.query(User).first().id
        svc = BananaSlidesService()
        with patch("landppt.banana_slides.service.resolve_gpt_image_config", new=AsyncMock(return_value=cfg)):
            status = await svc.get_module_status(uid)
            assert set(status["supported_aspect_ratios"]) == {"16:9", "9:16", "3:4", "4:3", "1:1"}
            assert compute_dynamic_size("3:4", "2K") == "1536x2048"
            assert resolve_target_sizes("dall-e-3", "3:4") == ["1024x1792"]
            project = await svc.create_project(uid, dict(
                title="绿色课程", aspect_ratio="3:4", style_preset_id="teaching-illustration", style_prompt="保留页码",
            ))
            pid = project["id"]
            assert project["aspect_ratio"] == "3:4" and project["detail_level"] == "default"
            assert (await svc.update_project(uid, pid, {"aspect_ratio": "4:3"}))["aspect_ratio"] == "4:3"
            assert (await svc.update_project(uid, pid, {"aspect_ratio": "3:4"}))["aspect_ratio"] == "3:4"
            assert (await svc.update_project(uid, pid, {"aspect_ratio": "invalid"}))["aspect_ratio"] == "3:4"
            page = await svc.add_page(uid, pid, {"title": "自然课堂"})
            with patch.object(GPTImageClient, "generate_slide_image", new=AsyncMock(
                return_value=(image.getvalue(), (360, 480))
            )) as draw:
                await svc.generate_single_page_image(uid, pid, page["id"])
            args = draw.await_args.kwargs
            assert args["aspect_ratio"] == "3:4" and args["resolution"] == "2K"
            assert "教学插画" in args["prompt"] and "保留页码" in args["prompt"]
            _, data = await svc.export_project_pptx(uid, pid)
            deck = Presentation(BytesIO(data))
            assert deck.slide_width * 4 == deck.slide_height * 3
            picture = deck.slides[0].shapes[0]
            assert (picture.width, picture.height) == (deck.slide_width, deck.slide_height)
            await svc.delete_project(uid, pid)

    asyncio.run(run())


def test_new_styles_and_old_wizard_projects_resolve_without_losing_user_notes():
    for key, name in [
        ("commercial-brochure", "商业宣传手册"), ("real-photography", "真人写实摄影"),
        ("premium-infographic", "高级信息图"), ("teaching-illustration", "教学插画"),
        ("business-simple", "简约商务"), ("editorial-magazine", "杂志画报"),
    ]:
        preset = get_style_preset(key)
        assert preset["name"] == name
        style = resolve_effective_style_prompt(key, "使用统一图例")
        assert preset["prompt"] in style and style.endswith("使用统一图例")
