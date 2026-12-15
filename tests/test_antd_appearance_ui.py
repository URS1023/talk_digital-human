"""The creator and admin shells share the selected application palette."""

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401

LIGHT = "切换到浅色模式"
DARK = "切换到深色模式"

PALETTES = {
    "light": dict(bg="rgb(243, 244, 251)", surface="rgb(255, 255, 255)", primary="rgb(98, 101, 240)",
                  elevated="rgb(247, 247, 255)", text="rgb(31, 41, 55)", secondary="rgb(96, 105, 131)"),
    "dark": dict(bg="rgb(11, 17, 32)", surface="rgb(30, 41, 59)", primary="rgb(129, 140, 248)",
                 elevated="rgb(25, 34, 54)", text="rgb(241, 245, 249)", secondary="rgb(203, 213, 225)"),
}


def assert_palette(page, mode, *, admin=False):
    palette = PALETTES[mode]
    expect(page.locator("html")).to_have_attribute("data-theme", mode)
    expect(page.locator("body")).to_have_css("background-color", palette["bg"])
    if admin:
        expect(page.locator(".lp-admin-stat").first).to_have_css("background-color", palette["surface"])
        expect(page.get_by_role("link", name="打开系统配置")).to_have_css("background-color", palette["primary"])


def test_header_toggle_switches_native_tokens_and_ant_components(ui_page):
    page, load = ui_page
    load("pages/project/project_dashboard.html", path="/dashboard")
    toggle = page.get_by_role("button", name=DARK, exact=True)
    expect(toggle).to_have_attribute("aria-pressed", "true")
    assert_palette(page, "light")
    toggle.hover()
    # Give a delayed hover tooltip time to appear before checking its absence.
    page.wait_for_timeout(250)
    expect(page.get_by_role("tooltip")).to_have_count(0)
    toggle.click()
    expect(page.get_by_role("button", name=LIGHT)).to_have_attribute("aria-pressed", "false")
    assert_palette(page, "dark")
    assert page.evaluate("localStorage.getItem('landppt-theme')") == "dark"
    page.route("**/admin/api/operations/health", lambda route: route.fulfill(json={
        "success": True, "nodes": {"app": "online", "avatar": "offline", "mineru": "offline"}, "queue": {},
    }))
    load("pages/admin/directory.html", path="/admin")
    assert_palette(page, "dark", admin=True)
    page.get_by_role("button", name=LIGHT).click()
    assert_palette(page, "light", admin=True)
    assert page.evaluate("localStorage.getItem('landppt-theme')") == "light"
    expect(page.get_by_role("button", name=DARK)).to_have_attribute("aria-pressed", "true")
    page.wait_for_timeout(250)
    expect(page.get_by_role("tooltip")).to_have_count(0)
    load("pages/project/project_dashboard.html", path="/dashboard")
    assert_palette(page, "light")


@pytest.mark.parametrize("mode", ["dark", "light"])
@pytest.mark.parametrize("template,path", [
    ("pages/project/project_dashboard.html", "/dashboard"),
    ("pages/auth/login.html", "/auth/login"),
])
def test_saved_appearance_applies_before_the_app_mounts(ui_page, template, path, mode):
    page, load = ui_page
    page.add_init_script(f"localStorage.setItem('landppt-theme', '{mode}')")
    page.add_init_script(
        "document.addEventListener('DOMContentLoaded', () => { window.themeAtReady = document.documentElement.dataset.theme; })"
    )
    load(template, path=path)
    assert page.evaluate("window.themeAtReady") == mode
    assert_palette(page, mode)


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("template,path", [
    ("pages/project/project_dashboard.html", "/dashboard"), ("pages/admin/directory.html", "/admin"),
])
def test_toggle_fits_the_mobile_header(ui_page, width, template, path):
    page, load = ui_page
    page.set_viewport_size(dict(width=width, height=700))
    load(template, path=path)
    toggle = page.get_by_role("button", name=DARK)
    expect(toggle).to_be_visible()
    box = toggle.bounding_box()
    assert box["height"] >= 32 and 0 <= box["x"] and box["x"] + box["width"] <= width
    toggle.click()
    expect(page.get_by_role("button", name=LIGHT)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
