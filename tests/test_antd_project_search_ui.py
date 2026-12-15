"""Project search submits URL filters, retains pagination and fits narrow screens."""

from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_library_pages_ui import asset, catalogue, library_ui, response  # noqa: F401

SIZES = [(1920, 1080), (1440, 900), (1024, 768), (390, 844), (320, 568), (844, 390)]


def library(page, visit, query, total=1, rows=None):
    items = rows if rows is not None else [asset("landppt", "示例项目")]

    def serve(route):
        params = parse_qs(urlsplit(route.request.url).query)
        result = response(items)
        result.update(total=total, page=int(params.get("page", ["1"])[0]))
        route.fulfill(json=result)

    page.route("**/api/workspace/assets?*", serve)
    visit("all", query)
    page.locator(".library-browser h1").wait_for()


@pytest.mark.parametrize("width,height", SIZES)
def test_search_input_button_and_clear_preserve_status_and_fit_page(
    catalogue, width, height
):
    page, visit = catalogue
    page.set_viewport_size(dict(width=width, height=height))
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    library(page, visit, "?status=draft&page=3&search=old", total=30)
    field = page.get_by_role("searchbox", name="搜索项目", exact=True)
    expect(field).to_have_value("old")
    field.fill("  数据 & 50%_ / +  ")
    assert parse_qs(urlsplit(page.url).query)["search"] == ["old"]
    toolbar = page.locator(".projects-toolbar")
    toolbar.get_by_role("button", name="搜索", exact=True).click()
    page.wait_for_url(
        lambda url: parse_qs(urlsplit(url).query).get("search") == ["数据 & 50%_ / +"]
    )
    params = parse_qs(urlsplit(page.url).query)
    assert params["status"] == ["draft"] and "page" not in params
    for element in [
        field,
        toolbar.get_by_role("button", name="搜索", exact=True),
        page.locator(".projects-status-filter"),
    ]:
        box = element.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width + 1
    search = toolbar.get_by_role("button", name="搜索", exact=True)
    assert search.bounding_box()["height"] >= (44 if width <= 600 else 32)
    if width <= 600:
        assert search.bounding_box()["width"] >= 44
    field.fill("clear me")
    page.get_by_role("button", name="清除搜索", exact=True).click()
    page.wait_for_url(lambda url: "search" not in parse_qs(urlsplit(url).query))
    assert parse_qs(urlsplit(page.url).query)["status"] == ["draft"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors


def test_filter_and_pagination_preserve_committed_search(catalogue):
    page, visit = catalogue
    query = "Research & 数据"
    library(page, visit, "?search=Research+%26+%E6%95%B0%E6%8D%AE&status=draft&page=2", total=35)
    page.locator(".ant-pagination-next button").click()
    page.wait_for_url(lambda url: parse_qs(urlsplit(url).query).get("page") == ["3"])
    assert parse_qs(urlsplit(page.url).query)["search"] == [query]
    page.locator("#statusFilter").click()
    page.locator(".ant-select-dropdown:visible").get_by_text(
        "已完成", exact=True
    ).click()
    page.wait_for_url(
        lambda url: parse_qs(urlsplit(url).query).get("status") == ["completed"]
    )
    assert parse_qs(urlsplit(page.url).query)["search"] == [query]
    assert "page" not in parse_qs(urlsplit(page.url).query)


@pytest.mark.parametrize("width", [1440, 320])
def test_enter_empty_result_and_refresh_restore_query(catalogue, width):
    page, visit = catalogue
    page.set_viewport_size(dict(width=width, height=900))
    library(page, visit, "?search=no-match", rows=[], total=0)
    field = page.get_by_role("searchbox", name="搜索项目", exact=True)
    expect(page.locator(".ant-empty-description:visible")).to_have_text(
        "没有找到匹配的作品"
    )
    expect(page.get_by_role("button", name="清除筛选", exact=True)).to_be_visible()
    page.reload(wait_until="networkidle")
    expect(field).to_have_value("no-match")
    field.fill("  中文 search  ")
    field.press("Enter")
    page.wait_for_url(
        lambda url: parse_qs(urlsplit(url).query).get("search") == ["中文 search"]
    )
    assert "page" not in parse_qs(urlsplit(page.url).query)


def test_background_refresh_preserves_unsubmitted_search_after_blur(catalogue):
    page, visit = catalogue
    page.clock.install()
    running = asset("landppt", "running", status="in_progress", progress=10, title="生成中", topic="demo")
    library(page, visit, "?search=demo", rows=[running])
    committed_url = page.url
    running["progress"] = 50
    field = page.get_by_role("searchbox", name="搜索项目", exact=True)
    field.fill("unsaved draft")
    field.blur()

    page.clock.fast_forward(31_000)
    expect(page.locator(".project-status:visible").get_by_text("50%", exact=True)).to_be_visible()
    expect(field).to_have_value("unsaved draft")
    assert page.url == committed_url
