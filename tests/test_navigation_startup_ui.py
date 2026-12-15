"""Startup parallelism and navigation continuity using the actual built assets."""

import json

import pytest
from playwright.sync_api import expect

from test_app_ui import ANTD_DIR, browser, ui_page  # noqa: F401
from test_antd_navigation_ui import ROUTES, navigation_app



@pytest.mark.parametrize("width,height", [(1440, 900), (390, 844)])
def test_startup_preloads_only_dashboard_code_and_defers_creation_settings(
    ui_page, width, height
):
    page, _ = ui_page
    page.set_viewport_size({"width": width, "height": height})
    state = navigation_app(page)
    manifest = json.loads((ANTD_DIR / "manifest.json").read_text(encoding="utf-8"))
    entry = manifest["src/main.tsx"]["file"]
    waiting = []
    page.route("**/" + entry, lambda route: waiting.append(route))
    page.goto("http://ui.test/dashboard", wait_until="domcontentloaded")
    expect(page.locator(".app-startup")).to_be_visible()
    expect(page.locator("#antdRoot")).to_have_text("")
    assert page.locator("body").evaluate("""element => {
      const probe = document.createElement('span');
      probe.style.color = 'var(--lp-bg)'; element.append(probe);
      const matches = getComputedStyle(element).backgroundColor === getComputedStyle(probe).color;
      probe.remove(); return matches;
    }""")
    expect(page.locator(".app-startup > span").first).to_have_css("height", "24px")
    assert waiting
    # The task directory must not load private settings for unrelated work.
    assert [item["path"] for item in state["reads"]] == ["/dashboard"]
    preloads = page.locator('link[rel="modulepreload"]').evaluate_all(
        "links=>links.map(link=>new URL(link.href).pathname)"
    )
    assert "/static/antd/" + entry in preloads
    assert "/static/antd/" + manifest["src/pages/dashboard.tsx"]["file"] in preloads
    assert len(preloads) == len(set(preloads))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for route in waiting:
        route.fulfill(
            body=(ANTD_DIR / entry).read_bytes(), content_type="text/javascript"
        )
    tools = page.get_by_role("region", name="核心创作入口", exact=True)
    expect(tools).to_be_visible()
    expect(tools.locator('a[href="/create"]').first).to_be_visible()
    expect(page.get_by_role("region", name="热门推荐")).to_be_visible()
    assert not [item for item in state["reads"] if item["path"].startswith("/create")]
    assert not state["errors"]


def test_pending_navigation_keeps_current_draft_and_header(ui_page):
    page, _ = ui_page
    state = navigation_app(page)
    page.goto("http://ui.test/create/topic", wait_until="networkidle")
    topic = page.get_by_role("textbox", name="PPT 主题", exact=True)
    topic.fill("保留我的输入")
    page.evaluate("window.originalHeader=document.querySelector('.app-header')")
    waiting = []
    state["handlers"]["/create"] = lambda route: waiting.append(route)
    page.get_by_role("button", name="上一步", exact=True).click()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "true")
    expect(topic).to_have_value("保留我的输入")
    assert page.evaluate("window.originalHeader===document.querySelector('.app-header')")
    assert waiting
    waiting[0].fulfill(body=state["render"]("/create"), content_type="text/html")
    expect(page.get_by_role("heading", name=ROUTES["/create"][1], exact=True)).to_be_visible()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "false")
    assert page.evaluate("window.originalHeader===document.querySelector('.app-header')")
    restored = page.get_by_role("textbox", name="输入 PPT 主题", exact=True)
    expect(restored).to_have_value("保留我的输入")
    restored.press("Enter")
    expect(page.get_by_role("button", name="保留我的输入 修改")).to_be_visible()
    page.get_by_role("button", name="保留我的输入 修改").click()
    expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).to_have_value("保留我的输入")
    assert page.evaluate("window.originalHeader===document.querySelector('.app-header')")
    assert [item["path"] for item in state["reads"]] == ["/create/topic", "/create", "/create/topic"]
    assert not state["errors"]


def test_cancelling_pending_navigation_does_not_restart_shell_requests(ui_page):
    page, _ = ui_page
    state = navigation_app(page)
    settings_reads = []

    def settings(route):
        settings_reads.append(route.request.url)
        route.fulfill(json={})

    page.route("**/api/community/public-settings", settings)
    page.goto("http://ui.test/credits", wait_until="networkidle")
    page.evaluate(
        """() => {
        const original=fetch;
        window.fetch=(url,...args)=>new URL(url,location.href).pathname==='/dashboard'
            ? new Promise(()=>{}) : original(url,...args);
    }"""
    )
    page.locator('.app-brand[href="/dashboard"]:visible').first.click()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "true")
    page.get_by_role("button", name="账户菜单").click()
    page.locator('.app-account-menu a[href="/credits"]').click()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "false")
    assert len(settings_reads) == 1
    assert not state["errors"]
