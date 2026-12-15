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
    expect(page.get_by_role("textbox", name="输入 PPT 主题")).to_have_value("返回时保留此标题")
    page.get_by_role("tab", name="2K", exact=False).first.click()
    expect(page.get_by_role("textbox", name="画面风格与要点说明")).to_have_value("Intro")
