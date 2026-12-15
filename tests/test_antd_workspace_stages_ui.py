"""Only show actions that apply to the current task and the saved project state."""

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_antd_home_generator_ui import setup_workspace, start
from test_antd_todo_ui import setup as setup_todo


def test_planning_page_without_outline_only_offers_planning(ui_page):
    page, load = ui_page
    state = setup_todo(page, load, scene="pending")
    expect(page.locator(".project-stages")).to_have_count(0)
    expect(page.locator('a[href*="/template-selection"]')).to_have_count(0)
    expect(page.get_by_role("link", name="返回项目详情")).to_have_attribute("href", "/projects/ui-todo")
    assert not state["writes"] and not state["errors"]


def test_confirmed_outline_links_to_existing_design_route(ui_page):
    page, load = ui_page
    setup_todo(page, load, scene="outline")
    design = page.get_by_role("link", name="下一步：选择模板", exact=True)
    expect(design).to_have_attribute("href", "/projects/ui-todo/template-selection")
    expect(page.get_by_role("link", name="快速模式设置", exact=True)).to_have_attribute(
        "href", "/projects/ui-todo/template-selection?mode=package"
    )
    with page.expect_navigation():
        design.click()
    assert page.url.endswith("/projects/ui-todo/template-selection")


@pytest.mark.parametrize("width", [1440, 390])
def test_generator_locks_design_while_running(ui_page, width):
    page, load = ui_page
    page.set_viewport_size(dict(width=width, height=900))
    state = setup_workspace(page, load, mode="global")
    expect(page.locator(".project-stages")).to_have_count(0)
    start(page)
    page.get_by_role("button", name="生成设置", exact=True).click()
    expect(page.get_by_role("link", name="查看大纲")).to_be_visible()
    expect(page.locator('a[href*="/template-selection"]')).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not [write for write in state["writes"] if "template" in write[0]]


def test_completed_generator_reaches_editor(ui_page):
    page, load = ui_page
    setup_workspace(page, load, mode="global", completed=True)
    with page.expect_navigation():
        page.get_by_role("button", name="打开编辑器", exact=True).click()
    assert page.url.endswith("/projects/ui-generator/edit")


def test_task_record_lists_generation_progress_in_a_drawer(ui_page):
    page, load = ui_page
    setup_workspace(page, load, mode="global")
    start(page)
    trigger = page.get_by_role("button", name="任务记录")
    trigger.click()
    drawer = page.get_by_role("dialog", name="任务记录")
    expect(drawer).to_be_visible()
    expect(drawer.locator(".ant-timeline-item")).not_to_have_count(0)
    page.keyboard.press("Escape")
    expect(drawer).not_to_be_visible()


def test_generation_stage_can_return_to_the_explicit_planning_view(ui_page):
    page, load = ui_page
    setup_workspace(page, load, mode="global", completed=True)
    page.get_by_role("button", name="生成设置", exact=True).click()
    with page.expect_navigation():
        page.get_by_role("link", name="查看大纲", exact=True).click()
    assert page.url.endswith("/projects/ui-generator/todo?view=planning")
