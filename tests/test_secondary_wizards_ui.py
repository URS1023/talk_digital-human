"""Verify sidebar-free template selection, Image-5 secondary wizards, 3D icons, and direct AI editor routing."""

from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401


@pytest.mark.parametrize("width", [1440, 390])
def test_template_selection_has_no_sidebar_and_routes_directly_to_ai_editor(ui_page, width):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": 900})
    errors, posted = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))

    def api(route):
        path = urlsplit(route.request.url).path
        if path.endswith("/select-template"):
            posted.append(route.request.post_data_json)
            route.fulfill(json={"success": True})
        elif path.endswith("/default/template"):
            route.fulfill(json={"id": 1})
        elif "/api/global-master-templates/" in path:
            route.fulfill(json={
                "templates": [dict(id=1, template_name="极光玻璃母版", description="浅色玻璃风格",
                                   html_template="<div>demo</div>", tags=["商务"], is_default=True, usage_count=3)],
                "pagination": {"current_page": 1, "total_pages": 1, "total_count": 1},
            })
        else:
            route.fallback()

    page.route("**/api/**", api)
    page.route("**/projects/demo-deck/edit*", lambda r: r.fulfill(body="<h1>AI Editor</h1>", content_type="text/html"))

    load(
        "pages/template/template_selection.html",
        path="/projects/demo-deck/template-selection",
        project_id="demo-deck",
        project_topic="人工智能与教育变革",
        package_preference={},
        package_notice="",
    )

    expect(page.get_by_role("heading", name="选择 PPT 模板", exact=True)).to_be_visible()
    expect(page.locator(".app-sidebar, .ac-service-dock")).to_have_count(0)
    expect(page.locator(".ac-guide-bubble")).to_be_visible()
    expect(page.locator('.template-free-preview img[src*="/static/images/yunzhi/"]')).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

    page.locator(".template-free-card").get_by_role("button", name="选择并开始", exact=True).click()
    page.wait_for_url("**/projects/demo-deck/edit?auto_start=true")
    assert posted and posted[0]["template_mode"] == "free"
    assert not errors


@pytest.mark.parametrize("width", [1440, 390])
def test_secondary_creation_wizards_render_image5_cards_and_3d_icons(ui_page, width):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    # 1. /create two-step Image-4 hero with 4 visual mode tiles & generated vector icons
    load("pages/project/scenarios.html", path="/create", creation_mode="choose")
    expect(page.locator(".app-sidebar")).to_have_count(0)
    expect(page.locator(".ac-mode-tile")).to_have_count(4)
    expect(page.locator('.ac-mode-tile img[src*="/static/images/yunzhi/"]')).to_have_count(4)
    page.get_by_role("textbox", name="输入 PPT 主题").fill("人工智能课堂创新")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

    # 2. /create/topic Image-3 clean parameter card wizard with 3 visual spec pills
    load("pages/project/scenarios.html", path="/create/topic", creation_mode="topic", scenarios=[{"id": "general", "name": "通用"}])
    expect(page.locator(".app-sidebar")).to_have_count(0)
    expect(page.locator(".ac-guide-bubble")).to_be_visible()
    expect(page.locator(".ac-config-card")).to_be_visible()
    expect(page.locator(".ac-spec-pill").filter(visible=True)).to_have_count(3)
    expect(page.locator(".ac-advanced-toggle")).to_have_attribute("aria-expanded", "false")
    keynote = page.get_by_role("radio", name="发布会", exact=False)
    keynote.click()
    expect(keynote).to_have_attribute("aria-checked", "true")
    expect(keynote.locator(".ac-select-card__check")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

    # 3. /create/image2k Image-5 parameter card wizard
    page.route("**/api/banana-slides/status", lambda r: r.fulfill(json={
        "presets": [{"id": "business-simple", "name": "商务极简"}],
        "supported_aspect_ratios": ["16:9"],
        "supported_resolutions": ["2K"],
        "image": {"configured": True},
    }))
    load("pages/project/scenarios.html", path="/create/image2k", creation_mode="image2k")
    expect(page.locator(".ac-config-card")).to_be_visible()
    concise = page.get_by_role("radio", name="简洁视觉", exact=False)
    concise.click()
    expect(concise).to_have_attribute("aria-checked", "true")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors
