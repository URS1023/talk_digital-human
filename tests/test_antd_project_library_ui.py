"""Library controls keep confirmed writes and the active collection on refresh."""

from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_library_pages_ui import asset, catalogue, library_ui, response  # noqa: F401


@pytest.mark.parametrize("template", ["projects_list", "project_dashboard"])
@pytest.mark.parametrize("width", [1440, 390, 320])
def test_library_menu_failure_retry_and_authoritative_reload(library_ui, template, width):
    page, load = library_ui
    page.set_viewport_size(dict(width=width, height=900))
    errors, writes, pending, reads = [], [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    project = asset("landppt", "deck", is_favorite=True, is_pinned=True)
    dashboard = template == "project_dashboard"

    def read(route):
        reads.append(route.request.url)
        result = response([project])
        result["statuses"] = {"completed": 1, "in_progress": 0, "draft": 0}
        route.fulfill(json=result)

    def write(route):
        writes.append(route.request.post_data_json)
        if len(writes) == 1:
            route.fulfill(status=500, json={"detail": "整理失败，请重试"})
        else:
            pending.append(route)

    page.route("**/api/workspace/assets?*", read)
    page.route("**/api/projects/*/library-preferences", write)
    path = "/dashboard" if dashboard else "/library/courseware"
    load(f"pages/project/{template}.html", path=path, collection="courseware", recent_projects=[])
    target = page.locator(".dashboard-project-item" if dashboard else ".cw-asset")
    if not dashboard:
        expect(target.get_by_label("已置顶", exact=True)).to_be_visible()
        expect(target.get_by_label("已收藏", exact=True)).to_be_visible()
    trigger = target.get_by_role("button", name="deck 更多操作", exact=True)
    trigger.click()
    page.get_by_role("menuitem", name="取消置顶", exact=True).click()
    expect(page.get_by_text("整理失败，请重试", exact=True)).to_be_visible()
    expect(trigger).to_be_enabled()
    trigger.click()
    with page.expect_request("**/api/projects/*/library-preferences"):
        page.get_by_role("menuitem", name="取消置顶", exact=True).click()
    if not dashboard:
        expect(trigger).to_be_disabled()
    assert len(pending) == 1 and writes == [{"is_pinned": False}] * 2
    project["is_pinned"] = False
    with page.expect_response("**/api/workspace/assets?*"):
        pending[0].fulfill(json={"status": "success", "is_favorite": True, "is_pinned": False})
    expect(trigger).to_be_enabled()
    trigger.click()
    expect(page.get_by_role("menuitem", name="置顶", exact=True)).to_be_visible()
    expect(page.get_by_role("menuitem", name="取消收藏", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    assert len(reads) >= 2 and urlsplit(page.url).path == path
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors
    if not dashboard:
        assert trigger.bounding_box()["height"] >= (44 if width < 600 else 32)


@pytest.mark.parametrize("width", [1440, 390, 320])
def test_favorite_page_filter_sort_and_pagination_keep_committed_filters(catalogue, width):
    page, visit = catalogue
    page.set_viewport_size(dict(width=width, height=900))
    queries = []

    def read(route):
        params = parse_qs(urlsplit(route.request.url).query)
        queries.append(params)
        result = response([asset("landppt", "Data", status="draft", is_favorite=True)])
        result.update(total=35, page=int(params.get("page", ["1"])[0]))
        route.fulfill(json=result)

    page.route("**/api/workspace/assets?*", read)
    visit("favorites", "?status=draft&search=Data&sort=updated&page=2")
    expect(page.locator(".library-browser h1")).to_contain_text("我的收藏")
    expect(page.get_by_role("tab")).to_have_count(0)
    page.locator(".ant-pagination-next button").click()
    page.wait_for_url(lambda url: parse_qs(urlsplit(url).query).get("page") == ["3"])
    params = parse_qs(urlsplit(page.url).query)
    assert params == {"sort": ["updated"], "search": ["Data"], "status": ["draft"], "page": ["3"]}
    link = page.get_by_role("link", name="浏览全部作品", exact=True)
    target = urlsplit(link.get_attribute("href"))
    assert target.path == "/library/all"
    assert parse_qs(target.query) == {"sort": ["updated"], "search": ["Data"], "status": ["draft"]}
    page.locator("#projectSort").click()
    page.locator(".ant-select-dropdown:visible").get_by_text("置顶优先", exact=True).click()
    page.wait_for_url(lambda url: "sort" not in parse_qs(urlsplit(url).query))
    assert parse_qs(urlsplit(page.url).query) == {"search": ["Data"], "status": ["draft"]}
    assert queries and all(q["tab"] == ["favorites"] for q in queries)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


def test_empty_favorites_keep_controls_and_list_mode_exposes_organization(catalogue):
    page, visit = catalogue
    page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json=response([])))
    visit("favorites")
    expect(page.locator(".ant-empty-description:visible")).to_have_text("还没有收藏的作品")
    expect(page.get_by_role("link", name="浏览全部作品", exact=True)).to_have_attribute("href", "/library/all")
    page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json=response([asset("landppt", "test")])))
    visit("all")
    page.get_by_role("button", name="列表", exact=True).click()
    page.locator(".cw-assets--list").get_by_role("button", name="test 更多操作").click()
    expect(page.get_by_role("menuitem", name="收藏", exact=True)).to_be_visible()
    expect(page.get_by_role("menuitem", name="置顶", exact=True)).to_be_visible()


@pytest.mark.parametrize("dashboard", [False, True])
def test_refresh_failure_keeps_saved_flags_and_unsubmitted_search(library_ui, dashboard):
    page, load = library_ui
    writes = []
    item = asset("landppt", "deck")

    def save(route):
        writes.append(route.request.post_data_json)
        route.fulfill(json={"status": "success", "is_favorite": True, "is_pinned": False})

    page.route("**/api/projects/*/library-preferences", save)
    page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json={**response([item]), "statuses": {}}))
    if dashboard:
        load("pages/project/project_dashboard.html", path="/dashboard", recent_projects=[])
    else:
        load("pages/project/projects_list.html", path="/library/all", collection="all")
        field = page.get_by_role("searchbox", name="搜索项目")
        field.fill("尚未提交的搜索")
    page.route("**/api/workspace/assets?*", lambda route: route.fulfill(status=503, body="unavailable"))
    trigger = page.get_by_role("button", name="deck 更多操作")
    trigger.click()
    page.get_by_role("menuitem", name="收藏", exact=True).click()
    if dashboard:
        expect(page.get_by_text("整理已保存，暂时无法刷新作品列表。", exact=True)).to_be_visible()
    else:
        expect(page.get_by_text("作品库刷新失败，已保留上次结果", exact=True)).to_be_visible()
        expect(page.get_by_label("已收藏", exact=True)).to_be_visible()
        expect(field).to_have_value("尚未提交的搜索")
    trigger.click()
    expect(page.get_by_role("menuitem", name="取消收藏", exact=True)).to_be_visible()
    assert writes == [{"is_favorite": True}]


@pytest.mark.parametrize("width", [1440, 320])
def test_creator_deck_filter_survives_reload_and_clears_old_page(catalogue, width):
    page, visit = catalogue
    page.set_viewport_size(dict(width=width, height=844))
    requests = []

    def read(route):
        params = parse_qs(urlsplit(route.request.url).query)
        requests.append(params)
        tab = params["tab"][0]
        row = asset("banana" if tab == "banana" else "landppt", f"作品-{tab}", page_count=4, ready_pages=1)
        result = response([row])
        result.update(page=int(params["page"][0]), total=42, counts={tab: 42})
        route.fulfill(json=result)

    page.route("**/api/workspace/assets?*", read)
    visit("", "?collection=decks&page=3&status=draft&search=课程&view=list")
    expect(page.locator(".cw-assets--list .project-title")).to_have_text("作品-decks")
    page.get_by_role("tab", name="2K 视觉").click()
    expect(page.locator(".cw-assets--list .project-title")).to_have_text("作品-banana")
    assert requests[-1]["page"] == ["1"]
    assert parse_qs(urlsplit(page.url).query) == {
        "collection": ["images"], "status": ["draft"], "search": ["课程"], "view": ["list"],
    }
    count = len(requests)
    page.reload(wait_until="networkidle")
    expect(page.get_by_role("tab", name="2K 视觉")).to_have_attribute("aria-selected", "true")
    expect(page.locator(".cw-assets--list .project-title")).to_have_text("作品-banana")
    assert len(requests) == count + 1 and requests[-1]["tab"] == ["banana"]
    page.get_by_role("tab", name="我的收藏").click()
    expect(page.locator(".cw-assets--list .project-title")).to_have_text("作品-favorites")
    expect(page.get_by_role("link", name="新建课件", exact=True)).to_have_attribute("href", "/create")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
