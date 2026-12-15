"""Shared creation session, navigation and title covers; isolated HTTP/AI calls."""

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_antd_creation_research_ui import api, select
from test_antd_navigation_ui import navigation_app, open_navigation


def workspace(page, path="/create/topic"):
    state = navigation_app(page)
    state["values"]["selected_scenario"] = "technology"
    calls = api(page)
    page.goto("http://ui.test" + path, wait_until="networkidle")
    expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).to_be_visible()
    return state, calls


def back_to_start(page):
    page.get_by_role("button", name="上一步", exact=True).click()
    expect(page.get_by_role("heading", name="专业 PPT 创作", exact=True)).to_be_visible()


def next_parameters(page, *, document, reveal=True):
    if document:
        page.get_by_role("tab", name="上传文档", exact=False).click()
        page.get_by_role("button", name="下一步：参数配置", exact=True).click()
    else:
        page.get_by_role("tab", name="输入主题", exact=False).click()
        page.get_by_role("button", name="开始创作", exact=True).click()
    expect(page.get_by_text("PPT 参数配置", exact=True)).to_be_visible()
    pill = page.locator(".creation-composer .ac-topic-pill")
    expect(pill).to_have_attribute("aria-expanded", "false")
    if reveal:
        pill.click()
        expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).to_be_visible()


@pytest.mark.parametrize("width", [1440, 390, 320])
def test_creation_directory_and_account_settings_are_separate(ui_page, width):
    page, _ = ui_page
    page.set_viewport_size(dict(width=width, height=900))
    state = navigation_app(page)
    calls = api(page)
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    expect(page.locator(".app-sidebar")).to_have_count(1)
    expect(page.locator(".creation-composer")).to_have_count(0)
    page.get_by_role("button", name="账户菜单").click()
    expect(page.locator('.app-account-menu a[href="/ai-config"]')).to_be_visible()
    page.keyboard.press("Escape")
    open_navigation(page, "/create")
    expect(page.locator(".app-sidebar, .ac-service-dock, .creation-composer")).to_have_count(0)
    expect(page.get_by_role("tablist", name="选择创作方式").get_by_role("tab")).to_have_count(4)
    page.get_by_role("textbox", name="输入 PPT 主题").fill("新课程")
    next_parameters(page, document=False, reveal=False)
    expect(page.locator(".ac-topic-pill")).to_contain_text("新课程")
    expect(page.locator(".ac-advanced-toggle")).to_have_attribute("aria-expanded", "false")
    expect(page.get_by_text("智能决策", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    open_navigation(page, "/dashboard")
    open_navigation(page, "/projects")
    expect(page.locator(".creation-composer")).to_have_count(0)
    assert not calls["writes"] and not state["errors"]


@pytest.mark.parametrize("path", ["/create/topic", "/create/document"])
def test_shared_composer_submits_the_same_defaults_and_preserves_failed_input(
    ui_page, path
):
    page, _ = ui_page
    state, calls = workspace(page, path)
    page.get_by_role("textbox", name="PPT 主题", exact=True).fill("  共同主题  ")
    page.get_by_role("textbox", name="具体需求", exact=True).fill("  完整需求  ")
    page.get_by_role("button", name="开始生成", exact=True).click()
    expect(page.get_by_text("保留草稿供重试", exact=True)).to_be_visible()
    fields, files = calls["writes"][0][3]
    assert fields["topic"] == "共同主题"
    assert fields["requirements"] == "完整需求"
    assert fields["scenario"] == "technology"
    assert fields["audience_type"] == "普通大众"
    assert fields["generation_mode"] == "freeform"
    assert fields["render_mode"] == "html"
    assert fields["content_source"] == "manual"
    assert fields["package_version_id"] == "0"
    assert fields["min_pages"] == "8" and fields["max_pages"] == "15"
    assert not files and not state["errors"]
    expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).to_have_value(
        "  共同主题  "
    )


def test_draft_files_and_advanced_values_survive_both_creation_presentations(ui_page):
    page, _ = ui_page
    state, calls = workspace(page)
    page.get_by_role("textbox", name="PPT 主题", exact=True).fill("会话中的创作")
    page.get_by_role("textbox", name="具体需求", exact=True).fill("保留原始需求")
    select(page, "目标受众", "自定义")
    page.get_by_role("textbox", name="自定义受众描述", exact=True).fill("产品团队")
    select(page, "添加资料", "文件资料")
    page.locator("input[type=file]").set_input_files(
        dict(name="notes.txt", mimeType="text/plain", buffer=b"draft file")
    )
    back_to_start(page)
    next_parameters(page, document=True)
    expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).to_have_value(
        "会话中的创作"
    )
    expect(
        page.get_by_role("textbox", name="自定义受众描述", exact=True)
    ).to_have_value("产品团队")
    expect(
        page.get_by_role("button", name="移除附件 notes.txt", exact=True)
    ).to_be_visible()
    back_to_start(page)
    next_parameters(page, document=False)
    expect(page.get_by_role("textbox", name="具体需求", exact=True)).to_have_value(
        "保留原始需求"
    )
    page.get_by_role("button", name="开始生成", exact=True).click()
    expect(page.get_by_text("保留草稿供重试", exact=True)).to_be_visible()
    fields, files = calls["writes"][0][3]
    assert fields["custom_audience"] == "产品团队"
    assert fields["content_source"] == "file"
    assert files == [("file_upload", "notes.txt", b"draft file")]
    assert not state["errors"]


def test_collapsed_required_field_reopens_before_focusing_validation_error(ui_page):
    page, _ = ui_page
    _, calls = workspace(page)
    page.get_by_role("textbox", name="PPT 主题", exact=True).fill("需要受众")
    select(page, "目标受众", "自定义")
    select(page, "语言", "English")
    page.locator(".ac-topic-pill").click()
    expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).not_to_be_visible()
    expect(page.locator(".ac-select-val").get_by_text("English", exact=True)).to_be_visible()
    page.get_by_role("button", name="开始生成", exact=True).click()
    expect(
        page.get_by_role("textbox", name="自定义受众描述", exact=True)
    ).to_be_focused()
    assert not calls["writes"]


def test_pending_submit_stays_locked_when_switching_to_create(ui_page):
    page, _ = ui_page
    state, _ = workspace(page)
    pending = []
    page.route("**/projects/create-and-confirm", lambda route: pending.append(route))
    page.get_by_role("textbox", name="PPT 主题", exact=True).fill("仅创建一次")
    page.get_by_role("button", name="开始生成", exact=True).click()
    expect(page.get_by_role("button", name="开始生成", exact=True)).to_be_disabled()
    back_to_start(page)
    next_parameters(page, document=True)
    expect(page.get_by_role("button", name="开始生成", exact=True)).to_be_disabled()
    page.keyboard.press("Control+Enter")
    assert len(pending) == 1
    pending[0].fulfill(status=500, json={"status": "error", "message": "可以继续重试"})
    expect(page.get_by_text("可以继续重试", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="开始生成", exact=True)).to_be_enabled()
    expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).to_have_value(
        "仅创建一次"
    )
    assert not state["errors"]


def test_ime_composition_does_not_submit_creation(ui_page):
    page, _ = ui_page
    _, calls = workspace(page)
    field = page.get_by_role("textbox", name="PPT 主题", exact=True)
    field.fill("中文输入中")
    field.dispatch_event(
        "keydown", dict(key="Enter", code="Enter", ctrlKey=True, isComposing=True)
    )
    assert not calls["writes"]


def test_dashboard_never_reads_or_renders_a_different_accounts_creation_settings(ui_page):
    page, _ = ui_page
    state = navigation_app(page)
    state["handlers"]["/create/topic"] = lambda route: route.fulfill(
        body='<script id="antdData" type="application/json">{"page":"create-project","user":{"username":"another"}}</script>',
        content_type="text/html",
    )
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    assert [item["path"] for item in state["reads"]] == ["/dashboard"]
    assert page.get_by_role("button", name="开始生成", exact=True).count() == 0
    del state["handlers"]["/create/topic"]
    open_navigation(page, "/create")
    page.get_by_role("textbox", name="输入 PPT 主题").fill("本账号的主题")
    next_parameters(page, document=False)
    expect(page.get_by_role("textbox", name="PPT 主题", exact=True)).to_have_value("本账号的主题")


@pytest.mark.parametrize("role_change", [True, False])
def test_account_or_role_change_discards_in_memory_creation_draft(ui_page, role_change):
    page, _ = ui_page
    state, _ = workspace(page)
    page.get_by_role("textbox", name="PPT 主题", exact=True).fill("不得进入另一个账户")
    state["values"]["user"] = dict(
        username="nav-user" if role_change else "another-user", is_admin=False
    )
    back_to_start(page)
    expect(page.get_by_role("textbox", name="输入 PPT 主题")).to_have_value("")
    expect(page.get_by_role("textbox", name="补充说明")).to_have_value("")
    page.get_by_role("tab", name="上传文档", exact=False).click()
    expect(page.get_by_placeholder("可选：自定义课件标题", exact=False)).to_have_value("")
    expect(page.locator(".create-file")).to_have_count(0)


@pytest.mark.parametrize("width", [1440, 390, 320])
def test_title_covers_and_list_view_keep_actions_and_never_request_images(
    ui_page, width
):
    page, load = ui_page
    page.set_viewport_size(dict(width=width, height=844))
    requests = []
    page.on("request", lambda req: requests.append(req))
    row = dict(kind="landppt", id="one", title="标题封面", status="completed", updated_at=1760000000, folder="")
    page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json=dict(items=[row], page=1, folders=[], total=1)))
    load("pages/project/projects_list.html", path="/library/courseware", collection="courseware")
    expect(page.locator(".project-cover-link:visible")).to_have_count(1)
    page.get_by_role("button", name="列表", exact=True).click()
    expect(page.locator(".project-cover-link:visible")).to_have_count(0)
    page.get_by_role("button", name="标题封面 更多操作").click()
    expect(page.get_by_role("menuitem", name="重命名", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("button", name="封面", exact=True).click()
    expect(page.locator(".project-cover-link:visible")).to_have_count(1)
    assert not any(
        req.resource_type == "image" and "/projects/" in req.url for req in requests
    )
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
