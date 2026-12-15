"""The 2K second step reuses the first-step inputs, including on narrow phones."""

from urllib.parse import urlencode, urlsplit

import pytest
from playwright.sync_api import expect

from landppt.banana_slides.presets import BUILTIN_STYLE_PRESETS
from test_app_ui import browser, ui_page  # noqa: F401
from test_courseware_workspace_ui import workspace  # noqa: F401


def status():
    return dict(presets=BUILTIN_STYLE_PRESETS, supported_aspect_ratios=["16:9", "9:16", "3:4", "4:3", "1:1"],
                supported_resolutions=["1K", "2K", "4K"], image={"configured": False})


@pytest.mark.parametrize("width", [1440, 390, 320])
def test_2k_topic_pill_preserves_notes_and_advanced_options(workspace, width):
    page, load = workspace
    page.set_viewport_size(dict(width=width, height=880))
    writes, errors = [], []
    page.on("pageerror", lambda err: errors.append(str(err)))

    def api(route):
        path = urlsplit(route.request.url).path
        if path.endswith("/status"):
            route.fulfill(json=status())
        elif path.endswith("/projects"):
            writes.append(route.request.post_data_json)
            route.fulfill(json={"project": {"id": "poster1"}})
        elif path.endswith("/poster1/generate-outline"):
            route.fulfill(json={"project": {"id": "poster1", "pages": []}})
        else:
            raise AssertionError(path)

    initial = "主题 + 课堂 / " + "活动手册" * 13
    query = urlencode({"topic": initial, "brief": "保留 A&B 的备注"})
    page.route("**/api/banana-slides/**", api)
    page.route("**/courseware/artwork/poster1", lambda route: route.fulfill(body="<h1>Poster</h1>", content_type="text/html"))
    load("pages/project/scenarios.html", path="/create/image2k?" + query, creation_mode="image2k")
    title = page.get_by_role("textbox", name="2K 视觉课件标题")
    pill = page.locator(".ac-topic-pill")
    expect(pill).to_contain_text(initial)
    expect(pill).to_have_attribute("aria-expanded", "false")
    expect(title).not_to_be_visible()
    expect(page.get_by_text("图片生成暂不可用", exact=False)).to_be_visible()
    expect(page.get_by_role("spinbutton", name="目标页数")).not_to_be_visible()
    expect(page.get_by_role("radio", name="适中")).to_be_checked()
    for name in ["16:9 横屏演示", "9:16 竖屏宣传册", "3:4 宣传海报", "1:1 社媒方图",
                 "商业宣传手册", "真人写实摄影", "高级信息图", "教学插画"]:
        expect(page.get_by_role("radio", name=name, exact=True)).to_be_enabled()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    submit = page.get_by_role("button", name="生成大纲并确认")
    expect(submit).to_be_in_viewport(ratio=1)
    assert submit.evaluate("""el => {
        const box = el.getBoundingClientRect();
        return el.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2));
    }""")
    pill.click()
    expect(title).to_have_value(initial)
    expect(page.get_by_role("textbox", name="2K 视觉课件内容要求")).to_have_value("保留 A&B 的备注")
    title.fill("新版课程海报")
    pill.click()
    expect(title).not_to_be_visible()
    page.get_by_role("radio", name="3:4 宣传海报").check()
    page.get_by_role("radio", name="教学插画").check()
    page.get_by_role("button", name="更多高级选项").click()
    page.get_by_role("spinbutton", name="目标页数").fill("12")
    page.get_by_role("textbox", name="补充风格要求").fill("暖色")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.get_by_role("button", name="更多高级选项").click()
    assert not writes
    page.get_by_role("button", name="生成大纲并确认").click()
    expect(page.get_by_role("heading", name="Poster")).to_be_visible()
    assert writes == [dict(title="新版课程海报", creation_type="idea", idea_prompt="新版课程海报\n保留 A&B 的备注",
                           outline_text="", description_text="", target_page_count=12, style_preset_id="teaching-illustration",
                           style_prompt="暖色", detail_level="default", language="zh", resolution="2K", aspect_ratio="3:4")]
    assert not errors


def test_2k_failed_style_load_can_retry_and_back_keeps_the_draft(workspace):
    page, load = workspace
    calls = []

    def settings(route):
        calls.append(1)
        if len(calls) == 1:
            route.fulfill(status=503, json={"detail": "风格暂不可用"})
        else:
            route.fulfill(json=status())

    page.route("**/api/banana-slides/status", settings)
    load("pages/project/scenarios.html", path="/create/image2k?topic=Demo&brief=Intro", creation_mode="image2k")
    expect(page.get_by_role("button", name="生成大纲并确认")).to_be_disabled()
    page.get_by_role("button", name="重新读取风格").click()
    expect(page.get_by_role("radio", name="商业宣传手册")).to_be_checked()
    page.locator(".ac-topic-pill").click()
    page.get_by_role("textbox", name="2K 视觉课件标题").fill("返回时保留此标题")
    page.get_by_role("button", name="上一步").click()
    expect(page.get_by_role("tab", name="2K 视觉画册")).to_have_attribute("aria-selected", "true")
    expect(page.get_by_role("textbox", name="2K 视觉画册主题")).to_have_value("返回时保留此标题")
    expect(page.get_by_role("textbox", name="画面风格与要点说明")).to_have_value("Intro")


def start_image_wizard(page, *, notes="课程要点"):
    from test_antd_navigation_ui import navigation_app

    state = navigation_app(page)
    page.route("**/api/banana-slides/status", lambda route: route.fulfill(json=status()))
    page.goto("http://ui.test/create", wait_until="networkidle")
    page.get_by_role("tab", name="2K 视觉画册").click()
    page.get_by_role("textbox", name="2K 视觉画册主题").fill("原主题")
    page.get_by_role("textbox", name="画面风格与要点说明").fill(notes)
    page.get_by_role("button", name="进入 2K 参数配置").click()
    expect(page.get_by_role("radio", name="商业宣传手册")).to_be_checked()
    return state


@pytest.mark.parametrize("width,via_browser", [(1440, True), (320, False)])
def test_2k_draft_round_trip_preserves_parameters_and_submits_only_once(ui_page, width, via_browser):
    from test_antd_creation_research_ui import select

    page, _ = ui_page
    page.set_viewport_size(dict(width=width, height=820))
    notes = "第一章：可编辑课程大纲\n" + "案例分析及课堂练习\n" * 185
    state = start_image_wizard(page, notes=notes)
    assert "brief=" not in page.url and len(page.url) < 160
    page.locator(".ac-topic-pill").click()
    expect(page.get_by_role("textbox", name="2K 视觉课件内容要求")).to_have_value(notes.strip())
    page.get_by_role("textbox", name="2K 视觉课件标题").fill("修改后的主题")
    select(page, "已有内容", "分页大纲")
    page.locator(".ac-topic-pill").click()
    page.get_by_role("radio", name="3:4 宣传海报").check()
    page.get_by_role("radio", name="高级信息图").check()
    page.get_by_role("radio", name="内容充实").check()
    page.get_by_role("button", name="更多高级选项", exact=True).click()
    page.get_by_role("spinbutton", name="目标页数").fill("18")
    select(page, "分辨率", "1K")
    select(page, "语言", "English")
    page.get_by_role("textbox", name="补充风格要求").fill("保留暖色和手绘图解")
    if via_browser:
        page.go_back()
    else:
        page.get_by_role("button", name="上一步", exact=True).click()
    expect(page.get_by_role("tab", name="2K 视觉画册")).to_have_attribute("aria-selected", "true")
    expect(page.get_by_role("textbox", name="2K 视觉画册主题")).to_have_value("修改后的主题")
    expect(page.get_by_role("textbox", name="画面风格与要点说明")).to_have_value(notes.strip())
    page.get_by_role("button", name="进入 2K 参数配置").click()
    expect(page.get_by_role("radio", name="高级信息图")).to_be_checked()
    expect(page.get_by_role("radio", name="3:4 宣传海报")).to_be_checked()
    expect(page.get_by_role("radio", name="内容充实")).to_be_checked()
    expect(page.get_by_role("spinbutton", name="目标页数")).to_have_value("18")
    expect(page.get_by_role("textbox", name="补充风格要求")).to_have_value("保留暖色和手绘图解")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not page.evaluate("""() => [localStorage, sessionStorage].some(storage =>
        Object.values(storage).some(text => text.includes('修改后的主题') || text.includes('手绘图解')))""")

    writes = []

    def submit(route):
        writes.append(route.request.post_data_json)
        route.fulfill(json={"project": {"id": "draft-art"}})

    page.route("**/api/banana-slides/projects", submit)
    page.route("**/api/banana-slides/projects/draft-art/generate-outline",
               lambda route: route.fulfill(status=503, json={"detail": "节点暂不可用"}))
    page.get_by_role("button", name="生成大纲并确认").click()
    expect(page.get_by_role("link", name="打开原稿重试")).to_be_visible()
    page.get_by_role("button", name="上一步", exact=True).click()
    page.get_by_role("button", name="进入 2K 参数配置").click()
    expect(page.get_by_role("link", name="打开原稿重试")).to_have_attribute("href", "/courseware/artwork/draft-art")
    expect(page.get_by_role("button", name="生成大纲并确认")).to_be_disabled()
    assert writes == [dict(title="修改后的主题", creation_type="outline", idea_prompt="", outline_text=notes.strip(),
                           description_text="", target_page_count=18, style_preset_id="premium-infographic",
                           style_prompt="保留暖色和手绘图解", detail_level="detailed", language="en",
                           resolution="1K", aspect_ratio="3:4")]
    assert not state["errors"]


@pytest.mark.parametrize("change", ["account", "role", "topic"])
def test_new_topic_or_account_does_not_inherit_2k_settings(ui_page, change):
    page, _ = ui_page
    state = start_image_wizard(page)
    page.get_by_role("radio", name="真人写实摄影").check()
    page.get_by_role("radio", name="1:1 社媒方图").check()
    page.get_by_role("button", name="更多高级选项").click()
    page.get_by_role("textbox", name="补充风格要求").fill("旧主题的设置")
    if change != "topic":
        state["values"]["user"] = dict(username="other-user" if change == "account" else "nav-user", is_admin=False)
    page.get_by_role("button", name="上一步", exact=True).click()
    page.get_by_role("tab", name="2K 视觉画册").click()
    title = page.get_by_role("textbox", name="2K 视觉画册主题")
    if change != "topic":
        expect(title).to_have_value("")
        expect(page.get_by_role("textbox", name="画面风格与要点说明")).to_have_value("")
    title.fill("新的课程")
    page.get_by_role("button", name="进入 2K 参数配置").click()
    expect(page.get_by_role("radio", name="商业宣传手册")).to_be_checked()
    expect(page.get_by_role("radio", name="16:9 横屏演示")).to_be_checked()
    expect(page.get_by_role("button", name="更多高级选项")).to_have_attribute("aria-expanded", "false")
    page.get_by_role("button", name="更多高级选项").click()
    expect(page.get_by_role("textbox", name="补充风格要求")).to_have_value("")
    assert not state["errors"]


def test_2k_browser_forward_restores_changed_title_and_options(ui_page):
    page, _ = ui_page
    state = start_image_wizard(page)
    page.locator(".ac-topic-pill").click()
    page.get_by_role("textbox", name="2K 视觉课件标题").fill("参数页改过的标题")
    page.get_by_role("textbox", name="2K 视觉课件内容要求").fill("修改后的要点")
    page.locator(".ac-topic-pill").click()
    page.get_by_role("radio", name="教学插画").check()
    page.get_by_role("radio", name="3:4 宣传海报").check()
    page.go_back()
    expect(page.get_by_role("textbox", name="2K 视觉画册主题")).to_have_value("参数页改过的标题")
    page.go_forward()
    expect(page.locator(".ac-topic-pill")).to_contain_text("参数页改过的标题")
    expect(page.get_by_role("radio", name="教学插画")).to_be_checked()
    expect(page.get_by_role("radio", name="3:4 宣传海报")).to_be_checked()
    page.locator(".ac-topic-pill").click()
    expect(page.get_by_role("textbox", name="2K 视觉课件内容要求")).to_have_value("修改后的要点")
    assert not state["errors"]


@pytest.mark.parametrize("phase", ["create", "outline", "failure"])
def test_2k_browser_forward_rejoins_the_inflight_submission(ui_page, phase):
    page, _ = ui_page
    state = start_image_wizard(page)
    pending, calls = [], []

    def submit(route):
        creating = urlsplit(route.request.url).path.endswith("/projects")
        calls.append("create" if creating else "outline")
        if creating == (phase == "create"):
            pending.append(route)
        else:
            route.fulfill(json={"project": {"id": "only-once"}})

    page.route("**/api/banana-slides/projects", submit)
    page.route("**/api/banana-slides/projects/only-once/generate-outline", submit)
    page.route("**/courseware/artwork/only-once", lambda route: route.fulfill(
        body="<h1>同一份原稿</h1>", content_type="text/html; charset=utf-8"))
    with page.expect_request(lambda req: req.url.endswith("/projects" if phase == "create" else "/generate-outline")):
        page.get_by_role("button", name="生成大纲并确认").click()
    page.go_back()
    expect(page.get_by_role("textbox", name="2K 视觉画册主题")).to_have_value("原主题")
    assert len(pending) == 1
    if phase == "failure":
        pending.pop().fulfill(status=503, json={"detail": "生成服务暂时不可用"})
        page.go_forward()
        expect(page.get_by_role("link", name="打开原稿重试")).to_have_attribute("href", "/courseware/artwork/only-once")
        expect(page.get_by_role("button", name="生成大纲并确认")).to_be_disabled()
    else:
        page.go_forward()
        expect(page.get_by_role("radio", name="商业宣传手册")).to_be_checked()
        expect(page.get_by_role("button", name="正在生成大纲")).to_be_disabled()
        pending.pop().fulfill(json={"project": {"id": "only-once"}})
        expect(page.get_by_role("heading", name="同一份原稿")).to_be_visible()
    assert calls == ["create", "outline"]
    assert not state["errors"]


def test_2k_failed_creation_unblocks_explicit_retry_without_replaying_on_forward(ui_page):
    page, _ = ui_page
    state = start_image_wizard(page)
    writes = []

    def submit(route):
        writes.append(route.request.post_data_json)
        if len(writes) == 1:
            route.fulfill(status=503, json={"detail": "暂时无法保存原稿"})
        else:
            route.fulfill(json={"project": {"id": "after-retry"}})

    page.route("**/api/banana-slides/projects", submit)
    page.route("**/api/banana-slides/projects/after-retry/generate-outline",
               lambda route: route.fulfill(json={"project": {"id": "after-retry"}}))
    page.route("**/courseware/artwork/after-retry", lambda route: route.fulfill(
        body="<h1>重试已成功</h1>", content_type="text/html; charset=utf-8"))
    generate = page.get_by_role("button", name="生成大纲并确认")
    generate.click()
    expect(page.get_by_text("暂时无法保存原稿")).to_be_visible()
    expect(generate).to_be_enabled()
    page.go_back()
    expect(page.get_by_role("textbox", name="2K 视觉画册主题")).to_have_value("原主题")
    page.go_forward()
    expect(generate).to_be_enabled()
    assert len(writes) == 1
    generate.click()
    expect(page.get_by_role("heading", name="重试已成功")).to_be_visible()
    assert len(writes) == 2 and writes[0] == writes[1]
    assert not state["errors"]


def test_2k_late_completion_cannot_redirect_a_different_draft(ui_page):
    page, _ = ui_page
    state = start_image_wizard(page)
    held = []
    page.route("**/api/banana-slides/projects", lambda route: route.fulfill(json={"project": {"id": "first"}}))
    page.route("**/api/banana-slides/projects/first/generate-outline", lambda route: held.append(route))
    with page.expect_request("**/api/banana-slides/projects/first/generate-outline"):
        page.get_by_role("button", name="生成大纲并确认").click()
    page.go_back()
    page.get_by_role("textbox", name="2K 视觉画册主题").fill("另一个作品")
    page.get_by_role("button", name="进入 2K 参数配置").click()
    expect(page.get_by_role("radio", name="商业宣传手册")).to_be_checked()
    with page.expect_response("**/api/banana-slides/projects/first/generate-outline"):
        held.pop().fulfill(json={"project": {"id": "first"}})
    page.locator(".ac-topic-pill").click()
    expect(page.get_by_role("textbox", name="2K 视觉课件标题")).to_have_value("另一个作品")
    expect(page.get_by_role("button", name="生成大纲并确认")).to_be_enabled()
    assert not state["errors"]
