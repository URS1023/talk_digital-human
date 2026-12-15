"""Focused task pages and embedded design tools with the real built resources."""

import re
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_antd_editor_ui import HTML, open_scene, setup
from test_antd_todo_ui import setup as setup_planning
from editor_palette import contrast


def workspace(page, load):
    return setup(page, load)


@pytest.mark.parametrize("width,height", [(1920, 1080), (1440, 900), (1280, 800), (1024, 768), (1000, 768), (390, 844), (320, 568)])
def test_workspace_panels_and_original_continuous_previews(ui_page, width, height):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": height})
    state = workspace(page, load)
    expect(page.get_by_role("region", name="连续幻灯片预览")).to_have_count(0)
    page.get_by_role("button", name="连续预览", exact=True).click()
    expect(page.get_by_role("region", name="连续幻灯片预览")).to_be_visible()
    expect(page.locator(".continuous-preview iframe")).to_have_count(2)
    assert page.locator(".continuous-preview iframe").first.get_attribute("srcdoc") == HTML
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    rect = page.locator(".continuous-preview").bounding_box()
    assert rect["height"] > 50 and rect["y"] + rect["height"] <= height + 1
    if width >= 1024:
        for selector in (".workspace-assistant", ".workspace-files-host", ".workspace-preview-host"):
            assert page.locator(selector).bounding_box()["width"] >= 210
        rail = page.locator("#slidesSidebar").bounding_box()
        host = page.locator(".workspace-files-host").bounding_box()
        assert rail["width"] <= host["width"] + 1
        expect(page.get_by_role("tablist", name="页面内容")).to_be_visible()
        expect(page.get_by_role("tablist", name="页面内容").get_by_role("tab")).to_have_count(4)
    assert not state["errors"] and not state["writes"]


def test_page_tools_keep_the_document_without_a_second_module_bar(ui_page):
    page, load = ui_page
    state = workspace(page, load)
    original = page.locator("#slideFrame").get_attribute("srcdoc")
    page.evaluate("window.workspaceSentinel = 42")
    expect(page.get_by_label("项目工作区视图")).to_have_count(0)
    expect(page.locator(".app-sidebar, .app-nav, .project-stages")).to_have_count(0)
    page.get_by_role("button", name="连续预览", exact=True).click()
    expect(page.get_by_role("region", name="连续幻灯片预览")).to_be_visible()
    page.get_by_role("button", name="编辑第 2 页").click()
    expect(page.locator("#slideFrame")).to_be_visible()
    assert page.evaluate("window.workspaceSentinel") == 42
    assert page.locator("#slideFrame").get_attribute("srcdoc") == original
    assert not state["errors"] and not state["writes"]


@pytest.mark.parametrize("tool,endpoint", [("project-sources", "source-library"), ("exports", "artifact-library")])
@pytest.mark.parametrize("width", [1440, 390])
def test_file_pages_open_only_the_requested_project_scope(ui_page, tool, endpoint, width):
    page, load = ui_page
    page.set_viewport_size(dict(width=width, height=900))
    reads = []

    def library(route):
        reads.append(urlsplit(route.request.url))
        route.fulfill(json={"projects": [], "files": [], "project": {"id": "ui-editor", "title": "研发协作"},
                            "pagination": {"current_page": 1, "total_count": 0}})

    page.route("**/api/source-library?*", library)
    page.route("**/api/artifact-library?*", library)
    load("pages/project/tools.html", path=f"/{tool}?project=ui-editor", tool_page=tool, tool_title="资料")
    assert reads and all(url.path == "/api/" + endpoint and parse_qs(url.query)["project_id"] == ["ui-editor"] for url in reads)
    expect(page.locator(".app-sidebar, .project-stages, .main-editor, .workspace-assistant-panel")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


def test_assistant_defaults_open_on_editor_entry_and_keeps_the_chat_draft(ui_page):
    page, load = ui_page
    state = workspace(page, load)
    assistant = page.get_by_role("region", name="AI 编辑助手", exact=True)
    expect(assistant).to_be_visible()
    command = page.get_by_role("textbox", name="AI 编辑指令", exact=True)
    command.fill("切换页面后继续编辑这个草稿")
    page.get_by_role("button", name="收起 AI 助手", exact=True).click()
    expect(assistant).not_to_be_visible()
    page.get_by_role("button", name="AI 编辑", exact=True).click()
    expect(assistant).to_be_visible()
    expect(command).to_have_value("切换页面后继续编辑这个草稿")
    assert not state["errors"] and not state["writes"]


def test_mobile_assistant_retains_the_draft_after_reopening(ui_page):
    page, load = ui_page
    page.set_viewport_size({"width": 390, "height": 844})
    state = workspace(page, load)
    assistant = page.get_by_role("dialog", name=re.compile("^AI 编辑助手"))
    expect(assistant).not_to_be_visible()
    page.get_by_role("button", name="AI 编辑", exact=True).click()
    expect(assistant).to_be_visible()
    page.get_by_role("textbox", name="AI 编辑指令", exact=True).fill("手机端的编辑草稿")
    page.keyboard.press("Escape")
    expect(assistant).not_to_be_visible()
    page.get_by_role("button", name="AI 编辑", exact=True).click()
    expect(page.get_by_role("textbox", name="AI 编辑指令", exact=True)).to_have_value("手机端的编辑草稿")
    assert not state["errors"] and not state["writes"]


def test_splitter_drag_and_collapse_keep_native_artwork_and_drafts(ui_page):
    page, load = ui_page
    state = workspace(page, load)
    assistant = page.locator(".workspace-assistant")
    before = assistant.bounding_box()["width"]
    # The assistant is the right-hand rail, so its splitter bar is the last one and widens leftwards.
    bar = page.locator(".project-splitter > .ant-splitter-bar [role=separator]").last.bounding_box()
    x, y = bar["x"] + bar["width"] / 2, bar["y"] + bar["height"] / 4
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - 20, y, steps=4)
    page.mouse.up()
    page.wait_for_function("previous => document.querySelector('.workspace-assistant').getBoundingClientRect().width > previous + 5", arg=before)
    command = page.get_by_role("textbox", name="AI 编辑指令", exact=True)
    command.fill("保留这段编辑要求")
    page.get_by_role("button", name="收起 AI 助手", exact=True).click()
    expect(assistant).not_to_be_visible()
    page.get_by_role("button", name="AI 编辑", exact=True).click()
    expect(command).to_have_value("保留这段编辑要求")
    page.get_by_role("button", name="展开或收起幻灯片列表").click()
    expect(page.locator("#slidesSidebar")).not_to_be_visible()
    page.get_by_role("button", name="展开或收起幻灯片列表").click()
    expect(page.locator("#slidesSidebar")).to_be_visible()
    assert page.locator("#slideFrame").get_attribute("srcdoc") == HTML
    assert not state["errors"] and not state["writes"]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_primary_button_and_secondary_text_have_readable_contrast(ui_page, theme):
    page, load = ui_page
    page.add_init_script(f"localStorage.setItem('landppt-theme', '{theme}')")
    workspace(page, load)
    expect(page.locator("html")).to_have_attribute("data-theme", theme)
    colors = page.evaluate("""() => {
      const tokens = getComputedStyle(document.documentElement);
      return Object.fromEntries(['surface','text','secondary','muted','primary','on-primary'].map(key => [key,tokens.getPropertyValue('--lp-'+key).trim()]));
    }""")

    for foreground in ("text", "secondary", "muted"):
        assert contrast(colors[foreground], colors["surface"]) >= 4.5
    assert contrast(colors["primary"], colors["on-primary"]) >= 4.5


def test_source_updates_reach_only_the_matching_planning_page(ui_page):
    page, load = ui_page
    state = setup_planning(page, load, scene="outline")
    alert = page.get_by_text("资料已更新，请重新生成大纲以应用修改。现有页面不会自动更新。", exact=True)
    for project_id in ["other", "ui-todo"]:
        page.evaluate("""id => window.dispatchEvent(new CustomEvent('landppt:project-sources-saved',
            {detail: {projectId: id, summary: {files: ['最新资料.pdf'], urls: []}}}))""", project_id)
        if project_id == "other":
            expect(alert).to_have_count(0)
    expect(alert).to_be_visible()
    assert not state["errors"] and not state["writes"]


def test_empty_workspace_shows_a_project_action_without_an_editable_canvas(ui_page):
    page, load = ui_page
    page.route("**/api/courseware/projects/ui-test", lambda route: route.fulfill(json={"version": 1, "slides": []}))
    load("pages/project/courseware_studio.html", path="/projects/ui-test/edit")
    expect(page.get_by_role("button", name="查看项目详情", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="页面设计", exact=True)).to_be_disabled()
    expect(page.locator(".cw-canvas")).to_have_count(0)


@pytest.mark.parametrize("width", [390, 844])
def test_mobile_files_and_ai_drawers_remain_reachable(ui_page, width):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": 844})
    workspace(page, load)
    page.get_by_role("button", name="展开或收起幻灯片列表").click()
    expect(page.locator("#slidesSidebar")).to_be_visible()
    search = page.get_by_role("textbox", name="搜索项目文件")
    search.fill("实施")
    expect(page.locator(".slide-thumbnail:visible")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator("#slidesSidebar")).not_to_be_visible()
    page.get_by_role("button", name="AI 编辑", exact=True).click()
    expect(page.get_by_role("dialog", name=re.compile("^AI 编辑助手"))).to_be_visible()
    page.get_by_role("textbox", name="AI 编辑指令").fill("保留我的草稿")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="AI 编辑", exact=True).click()
    expect(page.get_by_role("textbox", name="AI 编辑指令")).to_have_value("保留我的草稿")


@pytest.mark.parametrize("scene", ["outline", "speech", "library", "image-preview", "template"])
def test_dark_dialogs_keep_native_fields_usable(ui_page, scene):
    page, load = ui_page
    page.add_init_script("localStorage.setItem('landppt-theme', 'dark')")
    setup(page, load)
    dialog = open_scene(page, scene)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(dialog).to_be_visible()


@pytest.mark.parametrize("template,path", [("pages/home/index.html", "/home"), ("pages/project/project_dashboard.html", "/dashboard"), ("pages/project/projects_list.html", "/projects"), ("pages/auth/login.html", "/auth/login")])
def test_shared_page_palette_is_visible(ui_page, template, path):
    page, load = ui_page
    load(template, path=path)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
