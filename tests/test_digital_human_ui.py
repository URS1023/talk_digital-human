"""Exercise the real studio interface without sending any speech or image to a provider."""

from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_courseware_workspace_ui import workspace  # noqa: F401


@pytest.mark.parametrize("width", [1440, 390])
def test_review_write_back_and_submit_one_slide(workspace, width):
    page, load = workspace
    page.set_viewport_size({"width": width, "height": 900})
    errors, edits, submissions = [], [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    base = "/api/digital-human/"
    deck = dict(title="课堂实验", version=3, slides=[
        dict(slide_id="open", slide_index=0, script="开场原稿", title="封面"),
        dict(slide_id="stage", slide_index=1, script="实验原稿", title="实验演示"),
    ])
    frame = BytesIO()
    Image.new("RGB", (1280, 720), "#143063").save(frame, "PNG")

    def studio(route):
        req = route.request
        path = urlsplit(req.url).path.removeprefix(base)
        if path == "models":
            route.fulfill(json={"online": True, "models": []})
        elif path == "avatars":
            route.fulfill(json={"items": [dict(id="avatar-a", name="小季", media_type="image", owned=True)]})
        elif path == "voices":
            route.fulfill(json={"items": [dict(id="voice-a", name="文静", tts_provider="voice", owned=True)]})
        elif path == "sources":
            route.fulfill(json={"landppt": [dict(id="one", source_type="landppt", title=deck["title"],
                                                 updated_at=7, slide_count=2)]})
        elif path == "sources/landppt/one/slides":
            route.fulfill(json=deck)
        elif path == "sources/landppt/one/frame":
            assert parse_qs(urlsplit(req.url).query)["slide_id"] == ["stage"]
            route.fulfill(body=frame.getvalue(), content_type="image/png")
        elif path == "jobs" and req.method == "POST":
            submissions.append(req.post_data_json)
            route.fulfill(status=422, json={"detail": "已截获测试输入"})
        else:
            route.fulfill(json={"jobs": []})

    def revise(route):
        edits.append(route.request.post_data_json)
        route.fulfill(json={"version": 4, "slide_id": "stage"})

    page.route("**/api/digital-human/**", studio)
    page.route("**/api/courseware/projects/one/slides/stage", revise)
    load("pages/digital_human/index.html", path="/video-studio?source=landppt&project=one",
         user=dict(username="creator", is_admin=False))
    expect(page.get_by_role("tab", name="模型中心")).to_have_count(0)
    expect(page.get_by_role("link", name="返回课件编辑")).to_have_attribute(
        "href", "/projects/one/edit")
    rows = page.locator(".dh-slide-script-row")
    expect(rows).to_have_count(2)
    expect(rows.nth(1).locator("textarea")).to_have_value("实验原稿")
    rows.nth(0).get_by_role("checkbox").uncheck()
    rows.nth(1).get_by_role("button", name="查看画面", exact=False).click()
    panel = page.get_by_role("dialog")
    panel.get_by_role("textbox", name="本页讲稿").fill("第二页实际讲稿")
    target = panel.locator(".dh-pointer-hit")
    expect(target).to_be_enabled()
    target.scroll_into_view_if_needed()
    rect = target.bounding_box()
    target.click(position={"x": rect["width"] * .4, "y": rect["height"] * .7})
    expect(panel.get_by_text("已标 1 处")).to_be_visible()
    panel.get_by_role("button", name="同时保存到原课件").click()
    expect(panel).to_have_count(0)
    assert edits[0]["version"] == 3 and edits[0]["script"] == "第二页实际讲稿"
    mark = edits[0]["pointer_waypoints"][0]
    assert mark["x"] == pytest.approx(.4, abs=.01) and mark["y"] == pytest.approx(.7, abs=.01)
    page.get_by_role("button", name="生成数字人讲解视频").click()
    expect(page.get_by_text("已截获测试输入")).to_be_visible()
    assert submissions[0]["version"] == 4 and submissions[0]["source_project_id"] == "one"
    assert submissions[0]["pages"] == [
        dict(slide_id="stage", slide_index=1, script="第二页实际讲稿", title="实验演示", waypoints=[mark])
    ]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors


def test_older_job_deep_link_loads_selected_pages_and_rejects_missing_sources(workspace):
    page, load = workspace
    job = dict(id="old", source_type="landppt", source_project_id="one", title="历史任务", status="partial",
               avatar_id="a", voice_id="v", options={"source_version": 3, "presenter_mode": "fast_2d"},
               finished=0, total=1, created_at=8, pages=[dict(position=1, slide_index=4, slide_id="stable",
                   script="仅使用这页改稿", title="第五页", status="failed")])

    def api(route):
        path = urlsplit(route.request.url).path.removeprefix("/api/digital-human/")
        if path == "jobs/old":
            route.fulfill(json={"job": job})
        elif path == "sources/landppt/one/slides":
            route.fulfill(status=404, json={"detail": "该课件不存在或你没有访问权限"})
        elif path == "sources":
            route.fulfill(json={"landppt": [dict(id="one", source_type="landppt", title="资料",
                                                 updated_at=7, slide_count=5)]})
        else:
            route.fulfill(json={"online": False, "models": [], "jobs": []})

    page.route("**/api/digital-human/**", api)
    load("pages/digital_human/index.html", path="/video-studio?job=old",
         user=dict(username="creator", is_admin=False))
    expect(page.locator(".dh-current-job")).to_contain_text("历史任务")
    expect(page.locator(".dh-slide-script-row")).to_have_count(1)
    expect(page.locator(".dh-slide-script-row textarea")).to_have_value("仅使用这页改稿")
    expect(page.locator(".dh-slide-script-row")).to_contain_text("第 5 页")
    page.reload(wait_until="networkidle")
    expect(page.locator(".dh-slide-script-row textarea")).to_have_value("仅使用这页改稿")
    page.get_by_role("button", name="载入当前课件").click()
    expect(page.get_by_text("该课件不存在或你没有访问权限")).to_be_visible()
    expect(page.locator(".dh-slide-script-row")).to_have_count(0)
    expect(page.get_by_role("button", name="生成 2D 讲解视频")).to_be_disabled()


@pytest.mark.parametrize("module, route_path, heading, expected", [
    ("avatars", "/avatars", "数字人形象库", {"avatars"}),
    ("voices", "/voices", "音色工坊", {"voices"}),
    ("my-customizations", "/my-customizations", "我的定制", {"avatars", "voices"}),
    ("model-center", "/admin/model-center", "数字人模型中心", {"models"}),
])
def test_distinct_presenter_pages_only_load_their_own_data(workspace, module, route_path, heading, expected):
    page, load = workspace
    page.set_viewport_size({"width": 390, "height": 844})
    requested = set()

    def media(route):
        resource = urlsplit(route.request.url).path.removeprefix("/api/digital-human/")
        if resource not in {"avatars", "voices", "models", "jobs", "sources"}:
            route.fulfill(status=204)
            return
        requested.add(resource)
        if resource == "avatars":
            route.fulfill(json={"items": [dict(id="a1", name="自制讲师", media_type="image", owned=True,
                                                default_voice_id="v1"), dict(id="a2", name="公共讲师")]})
        elif resource == "voices":
            route.fulfill(json={"items": [dict(id="v1", name="个人音色", owned=True, tts_provider="voice")]})
        else:
            route.fulfill(json={"models": [], "online": True})

    page.route("**/api/digital-human/**", media)
    load("pages/digital_human/index.html", path=route_path + "?source=landppt&project=lesson%2B1&job=t1",
         module_page=module, module_title=heading, user=dict(username="current", is_admin=module == "model-center"))
    expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
    expect(page.locator(".app-sidebar")).to_have_count(int(module != "model-center"))
    if module == "model-center":
        expect(page.get_by_role("link", name="返回创作空间")).to_have_attribute("href", "/dashboard")
    expect(page.locator(".ant-tabs-nav, .dh-video-layout")).to_have_count(0)
    assert requested == expected
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    if module == "my-customizations":
        expect(page.get_by_text("公共讲师")).to_have_count(0)
    if module != "model-center":
        link = page.get_by_role("link", name="用于制片").first
        target = urlsplit(link.get_attribute("href"))
        assert target.path == "/video-studio"
        params = parse_qs(target.query)
        assert params["project"] == ["lesson+1"] and params["job"] == ["t1"]
        assert params["voice"] == ["v1"]
        if module != "voices":
            assert params["avatar"] == ["a1"]


@pytest.mark.parametrize("width", [1440, 390, 320])
def test_video_draft_survives_reload_without_loading_unrelated_jobs(workspace, width):
    page, load = workspace
    page.set_viewport_size({"width": width, "height": 900})
    requested = []

    def offline(route):
        requested.append(urlsplit(route.request.url).path)
        route.fulfill(json={"online": False, "models": []})

    page.route("**/api/digital-human/**", offline)
    load("pages/digital_human/index.html", path="/video-studio?source=custom",
         user=dict(username="creator", is_admin=False))
    expect(page.locator(".app-sidebar, .ant-tabs-nav")).to_have_count(0)
    expect(page.locator("#appMain").get_by_role("link", name="我的视频")).to_have_attribute("href", "/library/videos")
    title = page.get_by_role("textbox", name="视频标题")
    title.fill("制片过程中的标题")
    first = page.locator(".dh-slide-script-row textarea").first
    first.fill("尚未提交的文案")
    page.get_by_role("button", name="新增片段").click()
    page.reload(wait_until="networkidle")
    expect(title).to_have_value("制片过程中的标题")
    expect(first).to_have_value("尚未提交的文案")
    expect(page.locator(".dh-slide-script-row")).to_have_count(2)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert "/api/digital-human/jobs" not in requested
    assert parse_qs(urlsplit(page.url).query) == {"source": ["custom"]}


def test_video_selection_deep_link_does_not_replace_a_missing_presenter(workspace):
    page, load = workspace

    def media(route):
        resource = urlsplit(route.request.url).path.rsplit("/", 1)[-1]
        if resource == "models":
            route.fulfill(json={"online": True, "models": []})
        elif resource == "voices":
            route.fulfill(json={"items": [dict(id="v", name="讲解音色")]})
        elif resource == "avatars":
            route.fulfill(json={"items": [dict(id="a", name="其他形象")]})
        else:
            route.fulfill(json={})

    page.route("**/api/digital-human/**", media)
    load("pages/digital_human/index.html", path="/video-studio?source=custom&avatar=deleted&voice=v")
    expect(page.get_by_text("之前选择的形象或音色已不可用，请重新选择。")).to_be_visible()
    expect(page.get_by_role("button", name="生成数字人讲解视频")).to_be_disabled()


def test_task_actions_keep_the_same_video_and_draft(workspace):
    page, load = workspace
    job = dict(id="history", source_type="custom", title="上一期配音", status="running",
               avatar_id="", voice_id="edge-xiaoxiao", options={"presenter_mode": "fast_2d"},
               finished=0, total=1, created_at=8, pages=[dict(position=1, script="初稿", title="开场", status="running")])
    actions = []

    def api(route):
        req = route.request
        path = urlsplit(req.url).path.removeprefix("/api/digital-human/")
        if path == "jobs/history":
            route.fulfill(json={"job": job})
        elif path == "jobs/history/cancel":
            assert req.method == "POST"
            actions.append(path)
            job.update(status="cancelled")
            route.fulfill(json={"job": job})
        elif path == "jobs/history/retry":
            assert req.method == "POST"
            actions.append(path)
            job.update(status="completed", finished=1, video_url="/api/digital-human/jobs/history/video")
            route.fulfill(json={"job": job})
        else:
            route.fulfill(json={"online": False, "models": []})

    page.route("**/api/digital-human/**", api)
    load("pages/digital_human/index.html", path="/video-studio?job=history")
    script = page.locator(".dh-slide-script-row textarea")
    script.fill("仍在编辑的讲稿")
    page.get_by_role("button", name="取消任务").click()
    page.get_by_role("button", name="继续未完成页").click()
    expect(page.get_by_role("link", name="下载 MP4")).to_have_attribute(
        "href", "/api/digital-human/jobs/history/video?download=true")
    expect(page.get_by_role("link", name="分享与水印")).to_have_attribute("href", "/distribution?kind=video&id=history")
    expect(script).to_have_value("仍在编辑的讲稿")
    assert actions == ["jobs/history/cancel", "jobs/history/retry"]
    assert parse_qs(urlsplit(page.url).query)["job"] == ["history"]


def test_reloaded_video_draft_is_bound_to_the_authorized_source_version(workspace):
    page, load = workspace
    deck = dict(title="课程", version=4, slides=[dict(slide_id="same", slide_index=0, title="封面", script="第四版")])

    def media(route):
        path = urlsplit(route.request.url).path
        if path.endswith("/slides"):
            route.fulfill(json=deck)
        else:
            route.fulfill(json={"online": False})

    page.route("**/api/digital-human/**", media)
    load("pages/digital_human/index.html", path="/video-studio?source=landppt&project=unit")
    script = page.locator(".dh-slide-script-row textarea")
    script.fill("本次制片修订")
    page.reload(wait_until="networkidle")
    expect(script).to_have_value("本次制片修订")
    deck["version"] = 5
    deck["slides"][0]["script"] = "服务器端的新讲稿"
    page.reload(wait_until="networkidle")
    expect(script).to_have_value("服务器端的新讲稿")
    expect(page.get_by_text("原课件已更新，制片页已载入新版。")).to_be_visible()
    page.reload(wait_until="networkidle")
    page.get_by_role("button", name="查看之前的讲稿").click()
    expect(page.get_by_role("dialog").get_by_role("textbox")).to_have_value("封面\n本次制片修订")
