"""Project library/detail contracts against real templates and built browser assets."""

import json
import re
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, detail_project, ui_page  # noqa: F401
from test_library_pages_ui import asset, response


@pytest.mark.parametrize(
    "template", ["project_dashboard", "projects_list", "project_detail"]
)
@pytest.mark.parametrize("numeric", [True, False])
def test_project_pages_render_real_unix_timestamps_and_datetime(
    ui_page, detail_project, template, numeric
):
    page, load = ui_page
    date = datetime(2026, 10, 2, 9, 30)
    value = date.timestamp() if numeric else date
    project = {
        **detail_project,
        "created_at": value,
        "updated_at": value,
        "todo_board": None,
    }
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    if template == "projects_list":
        updated = value if numeric else value.timestamp()
        row = asset("landppt", "ui-detail", title=project["title"], updated_at=updated)
        page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json=response([row])))
    load(
        f"pages/project/{template}.html",
        project=project,
        projects=[project],
        recent_projects=[project],
        todo_board=None,
        versions=[],
    )
    page.locator("#dashboardRoot, .projects-page, .project-detail-page").wait_for()
    data = json.loads(page.locator("#antdData").text_content())
    if template == "project_detail":
        assert data["project"]["created"] == "2026-10-02 09:30"
    elif template == "projects_list":
        timestamp = page.locator(".cw-asset time")
        expected = page.evaluate("epoch => new Date(epoch * 1000).toLocaleDateString()", date.timestamp())
        expect(timestamp).to_have_text(expected)
        assert "Invalid" not in expected and "2026" in expected
    else:
        assert data["projects"][0]["updated"] == "10-02 09:30"
    assert not errors


@pytest.mark.parametrize(
    "width,height", [(1440, 900), (1024, 768), (390, 844), (320, 568), (844, 390)]
)
@pytest.mark.parametrize("scene", ["empty", "recent", "tasks"])
def test_dashboard_overview_and_tasks_are_usable_without_overflow(
    ui_page, detail_project, width, height, scene
):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": height})
    project = {
        **detail_project,
        "updated_at": detail_project["created_at"],
        "todo_board": None,
    }
    boards = (
        [
            dict(
                task_id="task /中文",
                title="正在生成的项目与当前阶段" * 4,
                stages=[],
                current_stage_index=0,
                overall_progress=0,
            )
        ]
        if scene == "tasks"
        else []
    )
    load(
        "pages/project/project_dashboard.html",
        path="/dashboard",
        total_projects=0 if scene == "empty" else 41,
        completed_projects=40,
        in_progress_projects=1,
        draft_projects=0,
        recent_projects=[] if scene == "empty" else [project],
        active_todo_boards=boards,
    )
    page.get_by_role("heading", name="首页", exact=True).wait_for()
    overview = page.get_by_role("navigation", name="项目概览")
    assert [a.get_attribute("href") for a in overview.get_by_role("link").all()] == [
        "/projects",
        "/projects?status=completed",
        "/projects?status=in_progress",
        "/projects?status=draft",
    ]
    overview.get_by_role("link").first.focus()
    assert overview.get_by_role("link").first.evaluate(
        "e => e === document.activeElement"
    )
    if scene == "empty":
        assert (
            page.get_by_role("link", name="创建第一份演示文稿").get_attribute("href")
            == "/scenarios"
        )
        assert page.get_by_text("还没有项目", exact=True).is_visible()
    else:
        assert (
            page.locator(".dashboard-project-item")
            .get_by_role("link", name=project["title"], exact=True)
            .get_attribute("href")
            == "/projects/ui-detail"
        )
        assert page.get_by_role("button", name="重命名", exact=True).is_visible()
    if scene == "tasks":
        data = json.loads(page.locator("#antdData").text_content())
        assert data["todos"][0]["stage"] == "等待开始"
        assert (
            page.get_by_role("link", name="查看进度", exact=True).get_attribute("href")
            == "/projects/task%20%2F%E4%B8%AD%E6%96%87/todo"
        )
        assert "0%" in page.locator(".dashboard-tasks").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    for item in page.locator(
        ".dashboard-project-item, .dashboard-stat, .dashboard-task-list article"
    ).all():
        assert item.evaluate("e => e.scrollWidth <= e.clientWidth + 1")


@pytest.mark.parametrize(
    "width,height", [(1600, 900), (1440, 900), (1180, 800), (1024, 768), (768, 1024), (390, 844)]
)
def test_dashboard_recent_projects_fill_whole_card_rows(
    ui_page, detail_project, width, height
):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": height})
    candidates = [
        {
            **detail_project,
            "project_id": f"recent-{index}",
            "title": f"最近项目 {index}",
            "updated_at": detail_project["created_at"] + index,
            "todo_board": None,
        }
        for index in range(8)
    ]
    load(
        "pages/project/project_dashboard.html",
        path="/dashboard",
        total_projects=len(candidates),
        completed_projects=len(candidates),
        in_progress_projects=0,
        draft_projects=0,
        recent_projects=candidates,
    )
    page.locator(".dashboard-project-item").first.wait_for()
    # The grid tracks decide the card count, so every rendered card must belong
    # to a complete row instead of a lone leftover beneath the last full row.
    columns = page.evaluate(
        "() => getComputedStyle(document.querySelector('.dashboard-projects ul'))"
        ".gridTemplateColumns.split(' ').filter(Boolean).length"
    )
    cards = page.locator(".dashboard-project-item")
    count = cards.count()
    rows = -(-count // columns)
    assert count == min(len(candidates), columns * -(-4 // columns))
    assert count % columns == 0
    tops = [round(cards.nth(index).bounding_box()["y"]) for index in range(count)]
    for row in range(rows):
        assert len(set(tops[row * columns : (row + 1) * columns])) == 1
    assert page.get_by_role(
        "link", name=candidates[count - 1]["title"], exact=True
    ).is_visible()
    assert page.get_by_role(
        "link", name=candidates[count]["title"], exact=True
    ).count() == 0


def detail(page, load, project, **values):
    load(
        "pages/project/project_detail.html",
        path="/projects/ui-detail",
        project=project,
        todo_board=None,
        versions=[],
        **values,
    )
    page.get_by_role("heading", name=project["title"], exact=True).wait_for()


def test_project_filter_and_pagination_preserve_route_query(ui_page):
    page, load = ui_page
    queries = []

    def serve(route):
        query = parse_qs(urlsplit(route.request.url).query)
        queries.append(query)
        number = int(query["page"][0])
        row = asset("landppt", f"page-{number}", status=query["status"][0])
        route.fulfill(json=dict(response([row]), page=number, total=35))

    page.route("**/api/workspace/assets?*", serve)
    load("pages/project/projects_list.html", path="/projects?status=completed&page=2")
    expect(page.locator(".cw-asset .project-title")).to_have_text("page-2")
    page.locator(".ant-pagination-next button").click()
    expect(page.locator(".cw-asset .project-title")).to_have_text("page-3")
    query = parse_qs(urlsplit(page.url).query)
    assert query["page"] == ["3"] and query["status"] == ["completed"]
    page.locator("#statusFilter").click()
    page.locator(".ant-select-dropdown:visible").get_by_text("草稿", exact=True).click()
    expect(page.locator(".cw-asset .project-title")).to_have_text("page-1")
    assert parse_qs(urlsplit(page.url).query) == {"status": ["draft"], "collection": ["decks"]}
    assert [(q["page"][0], q["status"][0]) for q in queries] == [
        ("2", "completed"), ("3", "completed"), ("1", "draft")
    ]


@pytest.mark.parametrize(
    "width,height", [(1440, 900), (390, 844), (320, 568), (844, 390)]
)
def test_empty_filtered_library_retains_controls_and_bounds(ui_page, width, height):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def serve(route):
        query = parse_qs(urlsplit(route.request.url).query)
        rows = [] if query.get("status") == ["archived"] else [asset("landppt", "restored")]
        route.fulfill(json=response(rows))

    page.route("**/api/workspace/assets?*", serve)
    load("pages/project/projects_list.html", path="/projects?status=archived")
    expect(page.locator("#statusFilter")).to_be_visible()
    expect(page.get_by_text("没有符合当前筛选的作品", exact=True)).to_be_visible()
    clear = page.get_by_role("button", name="清除筛选", exact=True)
    expect(clear).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    clear.click()
    expect(page.locator(".cw-asset .project-title")).to_have_text("restored")
    assert "status=" not in page.url
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert not errors


@pytest.mark.parametrize("progress", [None, 0])
def test_library_does_not_turn_missing_progress_into_zero(ui_page, progress):
    page, load = ui_page
    page.set_viewport_size({"width": 390, "height": 844})
    row = asset("landppt", "active", status="in_progress", progress=progress)
    page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json=response([row])))
    load("pages/project/projects_list.html")
    status = page.locator(".library-browser .cw-asset .project-status")
    expect(page.get_by_role("heading", name="我的课件", exact=True)).to_be_visible()
    expect(status.get_by_text("进行中", exact=True)).to_be_visible()
    expect(status.get_by_role("progressbar")).to_have_count(int(progress is not None))
    if progress == 0:
        expect(status.get_by_role("progressbar")).to_have_attribute("aria-valuenow", "0")
        assert "0%" in status.inner_text()
    else:
        assert "0%" not in status.inner_text()


def test_library_updates_progress_in_place_and_polls_only_while_visible(ui_page):
    page, load = ui_page
    page.clock.install()
    requests = []

    def respond(route):
        requests.append((route.request.url, route.request.resource_type))
        if len(requests) == 3:
            route.fulfill(status=503, json={"detail": "暂不可用"})
            return
        active = len(requests) <= 2
        progress = 10 if len(requests) == 1 else 55
        row = asset("landppt", "ui-detail", title="示例",
                    status="in_progress" if active else "completed",
                    progress=progress if active else None)
        route.fulfill(json=response([row]))

    page.route("**/api/workspace/assets?*", respond)
    load("pages/project/projects_list.html", path="/projects?search=示例&sort=updated")
    status = page.locator(".library-browser .cw-asset .project-status")
    expect(status.get_by_text("10%", exact=True)).to_be_visible()
    page.evaluate("window.projectPageMarker = true")
    list_button = page.get_by_role("button", name="列表", exact=True)
    list_button.click()
    original_url = page.url
    search = page.get_by_role("searchbox", name="搜索项目")
    search.fill("尚未提交的查询")

    page.clock.fast_forward(15_100)
    expect(status.get_by_text("55%", exact=True)).to_be_visible()
    api_url = requests[0][0]
    query = parse_qs(urlsplit(api_url).query)
    assert query["search"] == ["示例"] and query["sort"] == ["updated"]
    assert requests == [(api_url, "fetch")] * 2
    expect(search).to_have_value("尚未提交的查询")
    expect(search).to_be_focused()
    expect(list_button).to_have_attribute("aria-pressed", "true")

    page.evaluate(
        """() => {
            Object.defineProperty(document, 'hidden', { configurable: true, value: true });
            document.dispatchEvent(new Event('visibilitychange'));
        }"""
    )
    page.clock.fast_forward(61_000)
    assert len(requests) == 2

    with page.expect_response(lambda result: result.url == api_url) as resume:
        page.evaluate(
            """() => {
                delete document.hidden;
                document.dispatchEvent(new Event('visibilitychange'));
            }"""
        )
    assert resume.value.status == 503
    failure = page.get_by_text("作品库刷新失败，已保留上次结果", exact=True)
    expect(failure).to_be_visible()
    expect(status.get_by_text("55%", exact=True)).to_be_visible()
    page.clock.fast_forward(15_100)
    expect(status.get_by_text("已完成", exact=True)).to_be_visible()
    expect(failure).not_to_be_visible()
    expect(page.locator(".cw-asset").get_by_role("link", name="编辑课件")).to_have_attribute(
        "href", "/projects/ui-detail/edit"
    )
    page.clock.fast_forward(61_000)
    assert requests == [(api_url, "fetch")] * 4
    assert page.url == original_url
    assert page.evaluate("window.projectPageMarker") is True
    expect(list_button).to_have_attribute("aria-pressed", "true")
    expect(search).to_have_value("尚未提交的查询")
    expect(search).to_be_focused()


def test_library_does_not_poll_an_unknown_or_already_pending_result(ui_page):
    page, load = ui_page
    page.clock.install()
    calls = []

    def respond(route):
        calls.append(route)
        if len(calls) == 1:
            route.fulfill(status=503, json={"detail": "首次加载失败"})

    page.route("**/api/workspace/assets?*", respond)
    load("pages/project/projects_list.html")
    expect(page.get_by_text("无法载入作品", exact=True)).to_be_visible()
    page.clock.fast_forward(61_000)
    assert len(calls) == 1
    with page.expect_request("**/api/workspace/assets?*"):
        page.get_by_role("button", name="重试", exact=True).click()
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.clock.fast_forward(61_000)
    assert len(calls) == 2
    calls[-1].fulfill(json=response([asset("landppt", "done")]))
    expect(page.locator(".cw-asset .project-title")).to_have_text("done")
    page.clock.fast_forward(61_000)
    assert len(calls) == 2


@pytest.mark.parametrize("template", ["project_dashboard", "projects_list"])
def test_project_rename_failure_retains_text_and_retry_updates_row(ui_page, template):
    page, load = ui_page
    writes = []

    def respond(route):
        writes.append(route.request.post_data_json)
        route.fulfill(
            status=500 if len(writes) == 1 else 200,
            json=(
                {"detail": "暂时无法保存"}
                if len(writes) == 1
                else {"status": "success"}
            ),
        )

    def serve(route):
        title = writes[-1]["title"] if len(writes) == 2 else "原有项目"
        route.fulfill(json=response([asset("landppt", "rename-me", title=title)]))

    page.route("**/api/workspace/assets?*", serve)
    page.route("**/api/projects/rename-me/rename", respond)
    load(f"pages/project/{template}.html", path="/dashboard" if template == "project_dashboard" else "/projects")
    page.get_by_role("button", name="原有项目 更多操作", exact=True).click()
    page.get_by_role("menuitem", name="重命名", exact=True).click()
    dialog = page.get_by_role("dialog", name="重命名项目")
    field = dialog.get_by_role("textbox", name="项目名称")
    field.fill("  <新的项目名称>  ")
    dialog.get_by_role("button", name="保存", exact=True).click()
    page.get_by_text("暂时无法保存", exact=True).wait_for()
    assert field.input_value() == "  <新的项目名称>  "
    dialog.get_by_role("button", name="保存", exact=True).click()
    page.wait_for_function(
        "!document.querySelector('.ant-modal-wrap:not([style*=\"display: none\"])')"
    )
    expect(page.locator(".project-title:visible")).to_have_text("<新的项目名称>")
    page.reload(wait_until="networkidle")
    expect(page.locator(".project-title:visible")).to_have_text("<新的项目名称>")
    assert writes == [{"title": "<新的项目名称>"}] * 2


def test_detail_delete_keeps_two_confirmations_and_cancel_is_read_only(
    ui_page, detail_project
):
    page, load = ui_page
    detail(page, load, detail_project)
    page.get_by_role("button", name="项目更多操作", exact=True).click()
    page.get_by_role("menuitem", name="删除项目", exact=True).click()
    first = page.get_by_role("dialog", name="确认删除项目", exact=True)
    first.get_by_role("button", name="继续", exact=True).click()
    final = page.get_by_role("dialog", name="再次确认删除项目", exact=True)
    final.get_by_role("button", name="取消", exact=True).click()
    assert not final.is_visible()
    assert page.get_by_role("button", name="项目更多操作", exact=True).evaluate("e => e === document.activeElement")
    # The fixture rejects every non-GET request unless explicitly intercepted.
    page.get_by_role("button", name="项目更多操作", exact=True).click()
    page.get_by_role("menuitem", name="归档项目", exact=True).click()
    page.get_by_role("dialog", name="归档项目", exact=True).get_by_role(
        "button", name="取消", exact=True
    ).click()


def test_outline_move_failure_leaves_order_and_sends_existing_operation(
    ui_page, detail_project
):
    page, load = ui_page
    writes = []

    def respond(route):
        writes.append(route.request.post_data_json)
        route.fulfill(status=500, json={"detail": "排序保存失败"})

    page.route("**/projects/*/update-outline", respond)
    project = {
        **detail_project,
        "outline": {
            "metadata": {"language": "zh"},
            "slides": [{"title": "A", "custom": 7}, {"title": "B"}],
        },
    }
    detail(page, load, project)
    page.get_by_role("button", name="第 1 页更多操作", exact=True).click()
    page.get_by_role("menuitem", name="下移", exact=True).click()
    page.get_by_text("排序保存失败", exact=True).wait_for()
    assert page.locator("#compactView h3").all_text_contents() == ["A", "B"]
    payload = writes[0]
    assert payload["operation"] == {"type": "move", "slide_index": 0, "to_index": 1}
    outline = json.loads(payload["outline_content"])
    assert [slide["title"] for slide in outline["slides"]] == ["B", "A"]
    assert [slide["page_number"] for slide in outline["slides"]] == [1, 2]
    assert outline["slides"][1]["custom"] == 7


def test_outline_drag_and_delete_send_synchronizing_operations(ui_page, detail_project):
    page, load = ui_page
    writes = []

    def respond(route):
        writes.append(route.request.post_data_json)
        route.fulfill(status=500, json={"detail": "写入失败"})

    page.route("**/projects/*/update-outline", respond)
    detail(page, load, detail_project)
    cards = page.locator("#compactView .outline-slide-card")
    cards.first.drag_to(cards.nth(1))
    page.get_by_text("写入失败", exact=True).wait_for()
    assert writes[0]["operation"] == {"type": "move", "slide_index": 0, "to_index": 1}
    page.get_by_role("button", name="第 1 页更多操作", exact=True).click()
    page.get_by_role("menuitem", name="删除此页", exact=True).click()
    dialog = page.get_by_role("dialog", name="删除大纲页面")
    dialog.get_by_role("button", name="取消", exact=True).click()
    assert len(writes) == 1
    assert page.get_by_role("button", name="第 1 页更多操作", exact=True).evaluate("e => e === document.activeElement")
    page.get_by_role("button", name="第 1 页更多操作", exact=True).click()
    page.get_by_role("menuitem", name="删除此页", exact=True).click()
    with page.expect_response("**/projects/*/update-outline") as response:
        dialog.get_by_role("button", name="删除", exact=True).click()
    assert response.value.status == 500
    assert writes[1]["operation"] == {"type": "delete", "slide_index": 0}
    outline = json.loads(writes[1]["outline_content"])
    assert len(outline["slides"]) == 2
    assert len(cards.all()) == 3  # The failed deletion leaves the visible state intact.


@pytest.mark.parametrize("has_slides", [True, False])
def test_detail_copy_navigates_to_created_project(ui_page, detail_project, has_slides):
    page, load = ui_page
    writes = []

    def respond(route):
        writes.append((route.request.method, route.request.url))
        route.fulfill(json={"status": "success", "project_id": "created-project"})

    page.route("**/api/projects/*/duplicate", respond)
    detail(page, load, detail_project if has_slides else dict(detail_project, status="draft", slides_html=""))
    expect(page.get_by_role("link", name="返回项目列表", exact=True)).to_have_attribute("href", "/projects")
    expect(page.get_by_role("link", name="打开编辑器", exact=True)).to_have_count(int(has_slides))
    page.get_by_role("button", name="项目更多操作", exact=True).click()
    page.get_by_role("menuitem", name="复制项目", exact=True).click()
    page.wait_for_url("**/projects/created-project" + ("/edit" if has_slides else ""))
    assert writes == [("POST", "http://ui.test/api/projects/ui-detail/duplicate")]


def test_single_page_optimization_is_draft_until_saved(ui_page, detail_project):
    page, load = ui_page
    writes = []

    def optimize(route):
        writes.append(("optimize", route.request.post_data_json))
        route.fulfill(
            json={
                "success": True,
                "optimized_content": json.dumps(
                    {
                        "title": "改进后的标题",
                        "slide_type": "content",
                        "content_points": ["优化要点"],
                    }
                ),
            }
        )

    def save(route):
        writes.append(("save", route.request.post_data_json))
        route.fulfill(status=500, json={"detail": "保存失败，请重试"})

    page.route("**/api/ai/optimize-outline", optimize)
    page.route("**/projects/*/update-outline", save)
    project = {
        **detail_project,
        "outline": {
            "title": "完整大纲",
            "metadata": {
                "language": "en",
                "target_audience": "自定义",
                "custom_audience": "研发团队",
            },
            "slides": [
                {
                    "title": "原始标题",
                    "custom": {"keep": True},
                    "content_points": ["原始要点"],
                }
            ],
        },
    }
    detail(page, load, project)
    page.get_by_role("button", name="编辑此页", exact=True).click()
    editor = page.get_by_role("dialog", name="编辑第 1 页", exact=True)
    editor.get_by_role("button", name="AI 优化", exact=True).click()
    optimizer = page.get_by_role("dialog", name="AI 优化第 1 页", exact=True)
    optimizer.get_by_role("textbox", name="优化要求").fill("简化内容")
    optimizer.get_by_role("button", name="开始优化").click()
    editor.get_by_role("textbox", name="标题", exact=True).wait_for()
    page.wait_for_function(
        "document.querySelector('.slide-edit-form input')?.value === '改进后的标题'"
    )
    assert len(writes) == 1
    payload = writes[0][1]
    assert payload["optimization_type"] == "single" and payload["slide_index"] == 0
    assert payload["language"] == "en"
    assert payload["project_info"]["target_audience"] == "研发团队"
    assert editor.get_by_role("button", name="AI 优化", exact=True).evaluate(
        "e => e === document.activeElement"
    )
    editor.get_by_role("button", name="保存修改", exact=True).click()
    editor.get_by_text("保存失败，请重试", exact=True).wait_for()
    saved = json.loads(writes[1][1]["outline_content"])
    assert saved["slides"][0]["title"] == "改进后的标题"
    assert saved["slides"][0]["custom"] == {"keep": True}
    assert saved["metadata"] == project["outline"]["metadata"]
    assert (
        editor.get_by_role("textbox", name="标题", exact=True).input_value()
        == "改进后的标题"
    )


def test_full_outline_invalid_json_and_nested_modal_cancel_keep_edits(
    ui_page, detail_project
):
    page, load = ui_page
    detail(page, load, detail_project)
    page.get_by_role("button", name="编辑大纲", exact=True).click()
    editor = page.get_by_role("dialog", name="编辑 PPT 大纲", exact=True)
    field = editor.get_by_role("textbox", name="大纲 JSON")
    field.fill("{bad json")
    editor.get_by_role("button", name="保存修改").click()
    editor.get_by_text(re.compile("JSON 格式错误")).wait_for()
    assert field.input_value() == "{bad json"
    value = json.dumps(detail_project["outline"], ensure_ascii=False)
    field.fill(value)
    trigger = editor.get_by_role("button", name="优化大纲", exact=True)
    trigger.click()
    optimizer = page.get_by_role("dialog", name="AI 优化大纲", exact=True)
    optimizer.get_by_role("textbox", name="优化要求").fill("优化结构")
    for _ in range(8):
        page.keyboard.press("Tab")
        assert optimizer.evaluate("e => e.contains(document.activeElement)")
    page.keyboard.press("Escape")
    assert not optimizer.is_visible()
    assert trigger.evaluate("e => e === document.activeElement")
    assert field.input_value() == value


def test_restore_failure_preserves_version_and_allows_retry(ui_page, detail_project):
    page, load = ui_page
    writes = []

    def respond(route):
        writes.append((route.request.method, route.request.url))
        route.fulfill(status=500, json={"detail": "无法恢复此版本"})

    page.route("**/api/projects/*/versions/*/restore", respond)
    load(
        "pages/project/project_detail.html",
        path="/projects/ui-detail",
        project=detail_project,
        todo_board=None,
        versions=[
            {
                "version": 2,
                "description": "历史版本",
                "timestamp": detail_project["created_at"],
            }
        ],
    )
    page.get_by_role("button", name="恢复此版本").click()
    dialog = page.get_by_role("dialog", name="恢复到 v2")
    dialog.get_by_role("button", name="恢复", exact=True).click()
    page.get_by_text("无法恢复此版本", exact=True).wait_for()
    assert dialog.is_visible()
    assert writes == [
        ("POST", "http://ui.test/api/projects/ui-detail/versions/2/restore")
    ]
    dialog.get_by_role("button", name="取消", exact=True).click()
