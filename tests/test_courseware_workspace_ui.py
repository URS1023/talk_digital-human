"""Exercise native workspace pages with real built assets and isolated API fixtures."""

import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401


@pytest.fixture
def workspace(ui_page):
    page, load = ui_page
    build = os.environ.get("LANDPPT_TEST_ANTD_DIR")
    if build:
        def assets(route):
            target = Path(build) / urlsplit(route.request.url).path.split("/static/antd/")[-1]
            route.fulfill(path=target, content_type="text/css" if target.suffix == ".css" else "application/javascript")
        page.route("**/static/antd/**", assets)
    return page, load


@pytest.mark.parametrize("width", [1440, 390])
def test_native_textbook_keeps_book_and_generated_deck(workspace, width):
    page, load = workspace
    page.set_viewport_size(dict(width=width, height=900))
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    book = dict(id="abc", name="教材章节测试.pdf", chapters=[dict(title="应用基础", start=1, end=6)],
                units=[], jobs=[], page_count=6)
    unit = dict(title="应用基础", start=1, end=6, minutes=35, slide_count=0, instructions="")
    job = dict(id="job1", project_id="abc", status="completed", done=1, total=1, message="已生成",
               results=[dict(title="第一课", slides=3, preview="/preview", pptx="/deck", project_id="deck1")])

    def books(route):
        req = route.request
        path = urlsplit(req.url).path.removeprefix("/api/eduslide/")
        if path == "projects":
            route.fulfill(json=[book])
        elif path == "projects/abc":
            route.fulfill(json=book)
        elif path == "creation-options":
            route.fulfill(json=dict(templates=[dict(id="academic", name="学术蓝")], voices=dict(mimo=[])))
        elif path == "projects/abc/page/1":
            route.fulfill(json=dict(text="可复用教材正文"))
        elif path == "projects/abc/figures":
            route.fulfill(json=dict(items=[], total=0))
        elif path == "projects/abc/split":
            assert req.post_data_json == {"mode": "chapters", "size": 1}
            book.update(units=[unit])
            route.fulfill(json=[unit])
        elif path == "projects/abc/units":
            route.fulfill(json=req.post_data_json)
        elif path == "projects/abc/generate":
            assert req.post_data_json["units"] == [unit]
            assert "llm" not in req.post_data_json
            book.update(jobs=["job1"])
            route.fulfill(json=job)
        elif path == "projects/abc/jobs/job1":
            route.fulfill(json=job)
        else:
            route.fulfill(json={})

    page.route("**/api/eduslide/**", books)
    load("pages/eduslide/index.html", path="/eduslide?project=abc")
    expect(page.get_by_text("可复用教材正文")).to_be_visible()
    assert not page.locator(".book-workspace iframe").count()
    page.get_by_role("button", name="划分课次", exact=True).click()
    page.get_by_role("button", name="生成选中的 1 节课").click()
    expect(page.get_by_role("link", name="精修课件")).to_have_attribute("href", "/projects/deck1/edit?workspace=studio")
    expect(page.get_by_role("link", name="转视频", exact=True)).to_have_attribute("href", "/digital-human?tab=video&source=landppt&project=deck1")
    assert parse_qs(urlsplit(page.url).query) == {"project": ["abc"], "job": ["job1"]}
    page.reload(wait_until="networkidle")
    expect(page.get_by_role("link", name="精修课件")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors


@pytest.mark.parametrize("width", [1440, 390])
def test_video_tab_does_not_remount_the_current_draft(workspace, width):
    page, load = workspace
    page.set_viewport_size(dict(width=width, height=900))
    page.route("**/api/digital-human/**", lambda r: r.fulfill(json={"online": False, "models": [], "jobs": []}))
    load("pages/digital_human/index.html", path="/digital-human?tab=video&source=custom")
    expect(page.locator(".app-sidebar")).to_have_count(0)
    expect(page.locator('.cw-back a[href="/projects"]')).to_be_visible()
    title = page.locator(".ant-input-group-wrapper").filter(has_text="视频标题").locator("input")
    title.fill("沉浸制片中正在修改的标题")
    page.get_by_role("tab", name="我的定制", exact=True).click()
    expect(page.locator(".app-sidebar")).to_have_count(1)
    page.get_by_role("tab", name="视频制片", exact=True).click()
    expect(title).to_have_value("沉浸制片中正在修改的标题")
    expect(page.locator(".app-sidebar")).to_have_count(0)
    assert parse_qs(urlsplit(page.url).query)["tab"] == ["video"]


def test_portal_access_and_status_retry(workspace):
    page, load = workspace
    page.route("**/api/workspace/availability", lambda r: r.fulfill(status=503, json={}))
    load("pages/project/projects_list.html", path="/projects", user={"username": "creator", "is_admin": False})
    assert not page.locator('aside a[href="/ai-config"]').count()
    expect(page.locator('aside a[href="/projects?tab=textbooks"]')).to_be_visible()
    expect(page.locator('aside a[href="/digital-human?tab=custom"]')).to_be_visible()
    page.get_by_role("button", name="查看创作工具状态").click()
    expect(page.get_by_text("暂时无法读取状态。")).to_be_visible()
    page.route("**/api/workspace/availability", lambda r: r.fulfill(json={"tools": {
        "renderer": "online", "textbook": "offline", "presenter": "online", "tts": "configured", "llm": "unconfigured"}}))
    page.get_by_role("button", name="重新检查").click()
    expect(page.locator(".cw-availability").get_by_text("在线", exact=True)).to_have_count(2)
    assert not page.locator('.cw-availability a[href="/ai-config"]').count()
    load("pages/project/scenarios.html", path="/scenarios")
    expect(page.locator(".app-sidebar")).to_have_count(0)
    expect(page.locator('.cw-back a[href="/dashboard"]')).to_be_visible()


@pytest.mark.parametrize("width", [1440, 390])
def test_all_work_types_on_home_and_library(workspace, width):
    page, load = workspace
    page.set_viewport_size(dict(width=width, height=900))
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    rows = [
        dict(kind="landppt", id="deck", href="/projects/deck", title="课件名称"),
        dict(kind="video", id="clip", href="/digital-human?tab=video&job=clip", title="讲解录像"),
        dict(kind="textbook", id="book", href="/eduslide?project=book", title="已有课本"),
        dict(kind="banana", id="image", href="/banana-slides?project=image", title="图像原稿", ready_pages=1, page_count=2),
    ]
    for r in rows:
        r.update(status="completed", updated_at=1760000000)
    batches = []

    def assets(route):
        req = route.request
        if req.method == "PATCH":
            batches.append(req.post_data_json)
            route.fulfill(json={"success": True})
            return
        params = parse_qs(urlsplit(req.url).query)
        result = rows if "search" not in params else [r for r in rows if params["search"][0] in r["title"]]
        route.fulfill(json=dict(items=result, page=1, total=len(result), statuses=dict(completed=4, draft=0, in_progress=0),
                                counts=dict(all=4, favorites=0, vector=1, banana=1, textbooks=1, videos=1), folders=[]))

    page.route("**/api/workspace/assets?*", assets)
    page.route("**/api/workspace/assets", assets)
    load("pages/project/project_dashboard.html", path="/dashboard")
    expect(page.locator(".dashboard-stat").first).to_contain_text("4")
    expect(page.locator('.dashboard-project-item a[href="/eduslide?project=book"]').first).to_be_visible()
    expect(page.locator('.dashboard-project-item a[href="/digital-human?tab=video&job=clip"]').first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    load("pages/project/projects_list.html", path="/projects")
    expect(page.locator(".cw-asset")).to_have_count(4)
    expect(page.locator('.cw-asset a[href="/digital-human?tab=video&source=landppt&project=deck"]')).to_be_visible()
    page.get_by_role("checkbox", name="本页全选").check()
    page.get_by_role("button", name="批量收藏").click()
    expect(page.get_by_text("作品整理已保存")).to_be_visible()
    assert len(batches[0]["items"]) == 4 and batches[0]["is_favorite"]
    query = page.get_by_role("searchbox", name="搜索项目")
    query.fill("已有课本")
    query.press("Enter")
    expect(page.locator(".cw-asset")).to_have_count(1)
    expect(page.locator(".cw-asset .project-title")).to_have_attribute("href", "/eduslide?project=book")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors
