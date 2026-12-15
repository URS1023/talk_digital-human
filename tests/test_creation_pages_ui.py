"""Focused creation and 2K continuation in the browser, with all model calls intercepted."""

from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_courseware_workspace_ui import workspace  # noqa: F401


def artwork(complete=False, running=False):
    items = [
        dict(id=f"page{i}", project_id="art", title=f"第{i}课", order_index=i - 1, outline_points=["内容"],
             description_text="", visual_notes="", layout_notes="", status="COMPLETED" if complete else "DRAFT",
             current_version_number=1 if complete else 0, image_url="/static/images/favicon.ico" if complete else None,
             updated_at=10)
        for i in (1, 2)
    ]
    task = dict(status="running", completed=0, total=2, failed=0, current_message="正在绘制") if running else None
    return dict(id="art", title="同一份课件", pages=items, materials=[], aspect_ratio="16:9", resolution="2K", active_task=task)


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


@pytest.mark.parametrize("width", [1360, 390, 320])
def test_creation_chooser_and_single_task(workspace, width):
    page, load = workspace
    page.set_viewport_size(dict(width=width, height=900))
    writes = []
    page.on("request", lambda r: writes.append(r.url) if r.method != "GET" else None)
    load("pages/project/scenarios.html", path="/create", creation_mode="choose")
    expect(page.get_by_role("heading", name="专业 PPT 创作")).to_be_visible()
    choices = page.get_by_role("tablist", name="选择创作方式")
    expect(choices.get_by_role("tab")).to_have_count(4)
    expect(choices.get_by_role("tab", name="输入主题")).to_have_attribute("aria-selected", "true")
    choices.get_by_role("tab", name="上传文档").click()
    expect(page.locator('input[type="file"]')).to_have_count(1)
    choices.get_by_role("tab", name="2K 视觉画册").click()
    expect(page.get_by_role("textbox", name="2K 视觉画册主题")).to_be_visible()
    expect(page.get_by_role("button", name="进入 2K 参数配置")).to_be_visible()
    choices.get_by_role("tab", name="导入 / 拆章").click()
    assert page.locator(".ac-import-jump-card").evaluate_all("(xs) => xs.map(x => x.getAttribute('href'))") == [
        "/create/pptx", "/eduslide", "/video-studio",
    ]
    assert not page.locator(".creation-composer, .banana-studio, .app-sidebar").count()
    check_width(page)
    for mode in ["topic", "document", "pptx"]:
        load("pages/project/scenarios.html", path="/create/" + mode, creation_mode=mode)
        expect(page.locator(".creation-options")).to_have_count(0)
        if mode == "pptx":
            expect(page.locator('input[accept=".pptx"]')).to_have_count(1)
            expect(page.locator('a[href="/video-studio"]')).to_be_visible()
        else:
            expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).to_be_visible()
            expect(page.locator('input[type="file"]')).to_have_count(int(mode == "document"))
            expect(page.locator(".creation-composer .ant-tabs")).to_have_count(0)
        check_width(page)
    assert not writes


@pytest.mark.parametrize("fail", [False, True])
def test_2k_submit_once_and_recover_the_same_draft(workspace, fail):
    page, load = workspace
    page.set_viewport_size(dict(width=360, height=850))
    writes = []

    def api(route):
        req = route.request
        path = urlsplit(req.url).path
        if req.method != "GET":
            writes.append(path)
        if path.endswith("/status"):
            route.fulfill(json=dict(presets=[dict(id="business-simple", name="简约")], image=dict(configured=True)))
        elif path.endswith("/projects"):
            assert req.post_data_json["resolution"] == "2K"
            assert req.post_data_json["idea_prompt"] == "同一份课件"
            route.fulfill(json={"project": {"id": "art"}})
        elif path.endswith("/generate-outline"):
            if fail:
                route.fulfill(status=503, json={"detail": "请稍后重试"})
            else:
                route.fulfill(json={"project": artwork()})
        else:
            raise AssertionError(path)

    page.route("**/api/banana-slides/**", api)
    page.route("**/courseware/artwork/art", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body="<h1>确认原稿</h1>"))
    load("pages/project/scenarios.html", path="/create/image2k", creation_mode="image2k")
    page.get_by_role("textbox", name="2K 视觉课件标题").fill("同一份课件")
    check_width(page)
    page.get_by_role("button", name="生成大纲并确认").click()
    if fail:
        expect(page.get_by_text("大纲生成失败，原稿已保存")).to_be_visible()
        expect(page.get_by_role("button", name="生成大纲并确认")).to_be_disabled()
        page.get_by_role("link", name="打开原稿重试").click()
    expect(page.get_by_role("heading", name="确认原稿")).to_be_visible()
    assert urlsplit(page.url).path == "/courseware/artwork/art"
    assert writes == ["/api/banana-slides/projects", "/api/banana-slides/projects/art/generate-outline"]


@pytest.mark.parametrize("width", [1360, 390, 320])
def test_original_artwork_keeps_page_and_never_triggers_generation(workspace, width):
    page, load = workspace
    page.set_viewport_size(dict(width=width, height=900))
    writes = []
    page.on("request", lambda r: writes.append(r.url) if r.method != "GET" else None)
    page.route("**/versions", lambda r: r.fulfill(json={"versions": []}))
    load("pages/banana_slides/index.html", path="/courseware/artwork/art?source=1&page=page2&slide=main-page",
         artwork=artwork(complete=True), linked_project="deck")
    expect(page.locator(".banana-thumb-item.is-active")).to_contain_text("第2课")
    expect(page.get_by_role("button", name="返回课件")).to_be_visible()
    expect(page.locator(".banana-step-nav, .banana-project-grid")).to_have_count(0)
    check_width(page)
    page.locator(".banana-thumb-item").first.click()
    page.reload(wait_until="networkidle")
    expect(page.locator(".banana-thumb-item.is-active")).to_contain_text("第1课")
    query = parse_qs(urlsplit(page.url).query)
    assert query["source"] == ["1"] and query["page"] == ["page1"] and query["step"] == ["studio"]
    assert writes == []
    page.route("**/projects/deck/edit?slide=main-page", lambda r: r.fulfill(body="editor", content_type="text/html"))
    page.get_by_role("button", name="返回课件").click()
    expect(page).to_have_url("http://ui.test/projects/deck/edit?slide=main-page")


@pytest.mark.parametrize("running", [False, True])
def test_only_finished_artwork_continues_to_the_unified_deck(workspace, running):
    page, load = workspace
    writes = []
    page.on("request", lambda r: writes.append(urlsplit(r.url).path) if r.method != "GET" else None)
    page.route("**/versions", lambda r: r.fulfill(json={"versions": []}))
    page.route("**/tasks/latest", lambda r: r.fulfill(json={"project": artwork(complete=True), "task": {"status": "completed"}}))
    page.route("**/api/courseware/from-image/art", lambda r: r.fulfill(json={"edit_url": "/projects/deck/edit"}))
    page.route("**/projects/deck/edit", lambda r: r.fulfill(content_type="text/html; charset=utf-8", body="<h1>统一编辑课件</h1>"))
    load("pages/banana_slides/index.html", path="/courseware/artwork/art", artwork=artwork(complete=not running, running=running))
    expect(page.get_by_role("heading", name="统一编辑课件")).to_be_visible(timeout=10000)
    assert urlsplit(page.url).path == "/projects/deck/edit"
    assert writes == ["/api/courseware/from-image/art"]


@pytest.mark.parametrize("step", ["config", "outline", "descriptions"])
def test_draft_step_is_refreshable_and_never_pays_for_a_model_on_load(workspace, step):
    page, load = workspace
    page.set_viewport_size(dict(width=320, height=900))
    writes = []
    page.on("request", lambda r: writes.append(r.url) if r.method != "GET" else None)
    page.route("**/api/banana-slides/status", lambda r: r.fulfill(json={"presets": [dict(id="a", name="示例")]}))
    load("pages/banana_slides/index.html", path=f"/courseware/artwork/art?step={step}", artwork=artwork())
    expected = {"config": "保存设置", "outline": "生成逐页描述", "descriptions": "开始绘制页面"}[step]
    expect(page.get_by_role("button", name=expected)).to_be_visible()
    check_width(page)
    page.reload(wait_until="networkidle")
    expect(page.get_by_role("button", name=expected)).to_be_visible()
    assert not writes


def test_failed_autosave_blocks_drawing_and_keeps_changes_for_retry(workspace):
    page, load = workspace
    calls = []

    def save(route):
        calls.append((route.request.method, route.request.post_data_json))
        if len(calls) == 1:
            route.fulfill(status=503, json={"detail": "暂时无法写入"})
        else:
            changed = artwork()["pages"][0]
            changed.update(route.request.post_data_json)
            route.fulfill(json={"page": changed})

    page.route("**/api/banana-slides/projects/art/pages/page1", save)
    requests = []
    page.on("request", lambda r: requests.append(r.method) if r.method != "GET" else None)
    load("pages/banana_slides/index.html", path="/courseware/artwork/art?step=outline", artwork=artwork())
    page.get_by_placeholder("页面标题").first.fill("修改的课题")
    page.get_by_role("button", name="直接绘制缺失页").click()
    expect(page.get_by_text("1 页修改未保存，请重试后再继续。")).to_be_visible()
    assert requests == ["PATCH"]
    page.get_by_role("button", name="重试保存").click()
    expect(page.get_by_text("1 页修改未保存，请重试后再继续。")).not_to_be_visible()
    assert calls == [("PATCH", {"title": "修改的课题"})] * 2
    assert requests == ["PATCH", "PATCH"]

def test_completed_linked_artwork_does_not_trap_browser_back(workspace):
    page, load = workspace
    writes = []
    page.on("request", lambda r: writes.append(r.url) if r.method != "GET" else None)
    page.route("**/library/images", lambda r: r.fulfill(body="<h1>Library</h1>", content_type="text/html"))
    page.goto("http://ui.test/library/images")
    page.route("**/projects/deck/edit?slide=main-page", lambda r: r.fulfill(body="<h1>Editor</h1>", content_type="text/html"))
    load("pages/banana_slides/index.html", path="/courseware/artwork/art?slide=main-page",
         artwork=artwork(complete=True), linked_project="deck")
    expect(page).to_have_url("http://ui.test/projects/deck/edit?slide=main-page")
    page.go_back(wait_until="networkidle")
    expect(page).to_have_url("http://ui.test/library/images")
    assert not writes
