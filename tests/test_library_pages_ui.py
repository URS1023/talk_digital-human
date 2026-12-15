"""Exercise independent collection pages with fixture data and the production build."""

import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401


@pytest.fixture
def library_ui(ui_page):
    page, load = ui_page
    build = os.environ.get("LANDPPT_TEST_ANTD_DIR")
    if build:
        def serve(route):
            target = Path(build) / urlsplit(route.request.url).path.split("/static/antd/")[-1]
            route.fulfill(path=target, content_type="text/css" if target.suffix == ".css" else "application/javascript")
        page.route("**/static/antd/**", serve)

    return page, load


@pytest.fixture
def catalogue(library_ui):
    page, load = library_ui

    def visit(slug="", query=""):
        load("pages/project/projects_list.html", path=("/library/" + slug if slug else "/projects") + query,
             collection=slug, user={"username": "maker", "is_admin": False})

    return page, visit


def response(rows):
    return dict(success=True, items=rows, total=len(rows), page=1, folders=["第一学期"])


def asset(kind, key, **fields):
    result = dict(kind=kind, id=key, title=key, status="completed", updated_at=1760000000, folder="",
                  href="/courseware/artwork/" + key if kind == "banana" else "/projects/" + key + "/edit")
    return {**result, **fields}


@pytest.mark.parametrize("width", [1440, 390, 320])
def test_collections_have_own_pages_no_tabs_or_duplicate_editors(catalogue, width):
    page, visit = catalogue
    page.set_viewport_size(dict(width=width, height=900))
    page.route("**/api/workspace/collections", lambda r: r.fulfill(json={"counts": {"banana": 3}}))
    visits, errors = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    rows = [
        asset("landppt", "master", source_kind="banana", source_id="original"),
        asset("banana", "ready", ready_pages=2, page_count=2),
        asset("banana", "working", status="in_progress", ready_pages=1, page_count=2),
    ]

    def assets(route):
        visits.append(parse_qs(urlsplit(route.request.url).query))
        route.fulfill(json=response(rows))

    page.route("**/api/workspace/assets?*", assets)
    visit()
    assert visits[-1]["tab"] == ["decks"]
    expect(page.get_by_role("heading", name="我的课件", exact=True)).to_be_visible()
    expect(page.locator(".library-index")).to_have_count(0)
    expect(page.locator(".ac-lib-quick-card")).to_have_count(5)
    expect(page.locator(".cw-asset")).to_have_count(3)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    visit("images")
    assert visits[-1]["tab"] == ["banana"]
    expect(page.locator(".library-browser [role=tab]")).to_have_count(0)
    expect(page.locator(".cw-asset")).to_have_count(3)
    expect(page.locator(".cw-actions").get_by_text("编辑课件", exact=True)).to_have_count(2)
    expect(page.locator(".cw-asset").get_by_text("编辑原图", exact=True)).to_have_count(0)
    expect(page.locator('.cw-asset a[href*="workspace=studio"], .cw-asset a[href*="banana-slides"]')).to_have_count(0)
    master = page.locator(".cw-asset").filter(has_text="master")
    for selector in [".project-cover-link", ".project-title", ".cw-actions a"]:
        expect(master.locator(selector)).to_have_attribute("href", "/projects/master/edit")
    expect(page.locator(".cw-asset").filter(has_text="working").locator(".cw-actions a")).to_have_attribute(
        "href", "/courseware/artwork/working")
    master.get_by_role("button", name="master 更多操作").click()
    expect(page.locator('.ant-dropdown a[href="/video-studio?source=landppt&project=master"]')).to_be_visible()
    expect(page.locator('.ant-dropdown a[href="/distribution?kind=landppt&id=master"]')).to_be_visible()
    expect(page.get_by_role("menuitem", name="重命名")).to_be_visible()
    page.keyboard.press("Escape")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    calls = []

    def convert(route):
        calls.append(route.request.method)
        route.fulfill(json={"edit_url": "/projects/converted/edit"})

    page.route("**/api/courseware/from-image/ready", convert)
    page.route("**/projects/converted/edit", lambda r: r.fulfill(body="done", content_type="text/html"))
    page.locator(".cw-asset").filter(has_text="ready").locator(".cw-actions a").click()
    page.wait_for_url("**/projects/converted/edit")
    assert calls == ["POST"] and not errors


@pytest.mark.parametrize("width", [1440, 390])
def test_cross_collection_search_folders_retry_and_refresh(catalogue, width):
    page, visit = catalogue
    page.set_viewport_size(dict(width=width, height=900))
    requests, writes = [], []
    rows = [asset("landppt", "课件记录"), asset("video", "视频记录", href="/video-studio?job=clip")]

    def assets(route):
        params = parse_qs(urlsplit(route.request.url).query)
        if "tab" not in params:
            route.fulfill(json=response([]))
            return
        requests.append(params)
        if len(requests) == 1:
            route.fulfill(status=503, json={"detail": "请求未完成"})
            return
        filtered = [row for row in rows if params.get("search", [""])[0] in row["title"]]
        route.fulfill(json=response(filtered))

    def update(route):
        writes.append(route.request.post_data_json)
        route.fulfill(json={"success": True})

    page.route("**/api/workspace/assets?*", assets)
    page.route("**/api/workspace/assets", update)
    visit("all", "?folder=第一学期&sort=updated&status=completed&page=4")
    page.locator(".library-browser").get_by_role("button", name="重试").click()
    expect(page.locator(".cw-asset")).to_have_count(2)
    assert "page" not in parse_qs(urlsplit(page.url).query)
    page.get_by_role("checkbox", name="本页全选").check()
    page.get_by_role("button", name="移入文件夹").click()
    page.get_by_label("目标文件夹").fill("第三章")
    page.get_by_role("button", name="移动", exact=True).click()
    expect(page.get_by_text("作品整理已保存")).to_be_visible()
    assert writes == [{"items": [{"kind": "landppt", "id": "课件记录"}, {"kind": "video", "id": "视频记录"}],
                       "folder": "第三章"}]
    search = page.locator(".library-browser").get_by_role("searchbox")
    search.fill("视频")
    search.press("Enter")
    expect(page.locator(".cw-asset")).to_have_count(1)
    page.get_by_role("button", name="列表", exact=True).click()
    page.reload(wait_until="networkidle")
    expect(search).to_have_value("视频")
    expect(page.locator(".cw-assets--list .project-title")).to_have_attribute("href", "/video-studio?job=clip")
    assert parse_qs(urlsplit(page.url).query) == {
        "search": ["视频"], "folder": ["第一学期"], "status": ["completed"], "sort": ["updated"], "view": ["list"],
    }
    assert requests[-1]["tab"] == ["all"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


@pytest.mark.parametrize("width", [1440, 390])
def test_textbook_entries_retain_the_job_plan_and_remaining_lessons(catalogue, width):
    page, visit = catalogue
    page.set_viewport_size(dict(width=width, height=900))
    job = "/eduslide/jobs?project=book&job=recent"
    plan = "/eduslide?project=book"
    rows = [
        asset("textbook", "book", title="本学期教材", status="failed", href=job, job_href=job, plan_href=plan,
              retry_href=plan + "&retry=recent", pages=30, finished=1, total=4),
        asset("textbook", "next", title="可恢复课次", status="interrupted", href=job, job_href=job, plan_href=plan,
              recoverable_lesson=2, pages=30, finished=1, total=4),
    ]
    writes = []
    page.on("request", lambda req: writes.append(req.url) if req.method != "GET" else None)
    page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json=response(rows)))
    visit("textbooks")
    card = page.locator(".cw-asset").filter(has_text="本学期教材")
    expect(card.locator(".cw-detail")).to_contain_text("已生成 1 / 4 课")
    expect(card.locator(".cw-status")).to_contain_text("失败")
    expect(card.get_by_role("link", name="查看生成记录")).to_have_attribute("href", job)
    expect(card.locator(".project-cover-link")).to_have_attribute("href", job)
    card.get_by_role("button", name="本学期教材 更多操作").click()
    expect(page.get_by_role("link", name="编排课次")).to_have_attribute("href", plan)
    expect(page.get_by_role("link", name="核对剩余 3 课")).to_have_attribute("href", plan + "&retry=recent")
    page.keyboard.press("Escape")
    recoverable = page.locator(".cw-asset").filter(has_text="可恢复课次")
    expect(recoverable.get_by_role("link", name="查看恢复方案")).to_have_attribute("href", job)
    expect(recoverable.locator(".cw-detail")).to_contain_text("第 2 课可恢复")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not writes
