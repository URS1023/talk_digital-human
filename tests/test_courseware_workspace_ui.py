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
    expect(page.get_by_role("heading", name="编排课次")).to_be_visible()
    expect(page.get_by_text("上传新教材")).to_have_count(0)
    expect(page.get_by_text("可复用教材正文")).to_have_count(0)
    page.get_by_role("button", name="查阅原文与插图").click()
    expect(page.get_by_text("可复用教材正文")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_text("可复用教材正文")).to_have_count(0)
    assert not page.locator(".book-workspace iframe").count()
    page.get_by_role("button", name="划分课次", exact=True).click()
    expect(page.get_by_text("生成设置", exact=True)).to_have_count(0)
    page.get_by_role("button", name="核对生成设置").click()
    expect(page.get_by_role("heading", name="核对生成范围")).to_be_visible()
    expect(page.get_by_text("课次安排", exact=True)).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.reload(wait_until="networkidle")
    page.get_by_role("button", name="生成选中的 1 节课").click()
    page.wait_for_url("**/eduslide/jobs?project=abc&job=job1")
    load("pages/eduslide/index.html", path="/eduslide/jobs?project=abc&job=job1", jobs_page=True)
    expect(page.get_by_role("heading", name="生成记录")).to_be_visible()
    expect(page.get_by_text("生成设置", exact=True)).to_have_count(0)
    expect(page.get_by_role("link", name="编辑课件")).to_have_attribute("href", "/projects/deck1/edit")
    expect(page.get_by_role("link", name="转视频", exact=True)).to_have_attribute("href", "/video-studio?source=landppt&project=deck1")
    assert parse_qs(urlsplit(page.url).query) == {"project": ["abc"], "job": ["job1"]}
    page.reload(wait_until="networkidle")
    expect(page.get_by_role("link", name="编辑课件")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors


def test_portal_access_and_status_retry(workspace):
    page, load = workspace
    page.route("**/api/workspace/availability", lambda r: r.fulfill(status=503, json={}))
    load("pages/project/project_dashboard.html", path="/dashboard", user={"username": "creator", "is_admin": False})
    assert not page.locator('aside a[href="/ai-config"]').count()
    expect(page.locator('.app-sidebar')).to_have_count(1)
    expect(page.locator('.app-sidebar a[href="/avatars"]')).to_be_visible()
    expect(page.locator('.app-sidebar a[href="/projects"]')).to_be_visible()
    expect(page.locator('.app-sidebar a[href="/library/textbooks"]')).to_be_visible()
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
        dict(kind="video", id="clip", href="/video-studio?job=clip", title="讲解录像"),
        dict(kind="textbook", id="book", href="/eduslide?project=book", title="已有课本"),
        dict(kind="banana", id="image", href="/courseware/artwork/image", title="图像原稿", ready_pages=1, page_count=2),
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
    expect(page.locator('.dashboard-project-item a[href="/video-studio?job=clip"]').first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    load("pages/project/projects_list.html", path="/library/all", collection="all")
    expect(page.locator(".cw-asset")).to_have_count(4)
    expect(page.locator('.cw-asset .cw-actions a[href="/projects/deck/edit"]')).to_be_visible()
    page.get_by_role("button", name="课件名称 更多操作").click()
    expect(page.locator('a[href="/video-studio?source=landppt&project=deck"]')).to_be_visible()
    page.keyboard.press("Escape")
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

@pytest.mark.parametrize("width", [1440, 390])
def test_book_recovery_and_review_keep_completed_lessons_out_of_new_jobs(workspace, width):
    page, load = workspace
    page.set_viewport_size(dict(width=width, height=900))
    units = [dict(title=f"章节{i}", start=i, end=i, minutes=30, slide_count=0, instructions="") for i in range(1, 10)]
    book = dict(id="abc", name="分课测试", chapters=[], units=units, jobs=["j1"], page_count=9)
    job = dict(id="j1", project_id="abc", status="failed", done=0, total=9, results=[], units=units,
               options=dict(draft=True), recoverable_lesson=1, message="未完成")
    writes = []

    def api(route):
        req = route.request
        path = urlsplit(req.url).path.removeprefix("/api/eduslide/")
        if req.method != "GET":
            writes.append(path)
        if path == "projects/abc":
            route.fulfill(json=book)
        elif path == "projects/abc/jobs/j1":
            route.fulfill(json=job)
        elif path == "projects/abc/jobs/j1/recover/1":
            job.update(done=1, recoverable_lesson=None, status="interrupted", message="已恢复第 1 课",
                       results=[dict(title="章节1", slides=23, preview="/preview", pptx="/deck", project_id="deck1")])
            route.fulfill(json=job)
        elif path == "creation-options":
            route.fulfill(json=dict(templates=[dict(id="academic", name="学术蓝")], voices=dict(mimo=[])))
        else:
            route.fulfill(json={})

    page.route("**/api/eduslide/**", api)
    load("pages/eduslide/index.html", path="/eduslide?project=abc")
    link = page.get_by_role("link", name="查看恢复方案")
    expect(link).to_have_attribute("href", "/eduslide/jobs?project=abc&job=j1")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    load("pages/eduslide/index.html", path="/eduslide/jobs?project=abc&job=j1", jobs_page=True)
    expect(page.get_by_text("核对剩余", exact=False)).to_have_count(0)
    assert not writes
    page.get_by_role("button", name="从讲稿恢复课件").click()
    expect(page.get_by_role("link", name="核对剩余 8 课")).to_have_attribute("href", "/eduslide?project=abc&retry=j1")
    load("pages/eduslide/index.html", path="/eduslide?project=abc&retry=j1")
    expect(page.get_by_text("选中 8 / 8 课")).to_be_visible()
    expect(page.get_by_text("章节1 · 第 1–1 页")).to_have_count(0)
    page.get_by_role("checkbox", name="选择第 1 课").uncheck()
    page.get_by_role("button", name="核对生成设置").click()
    expect(page.get_by_role("button", name="生成选中的 7 节课")).to_be_enabled()
    expect(page.get_by_role("checkbox", name="本地草稿")).to_be_checked()
    expect(page.locator(".book-summary li")).to_have_count(7)
    expect(page.locator(".book-summary li").first).to_contain_text("章节3")
    page.get_by_role("button", name="返回编排").click()
    expect(page.get_by_text("选中 7 / 8 课")).to_be_visible()
    assert writes == ["projects/abc/jobs/j1/recover/1"]
