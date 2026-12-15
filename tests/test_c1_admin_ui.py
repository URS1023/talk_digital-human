from playwright.sync_api import expect
from test_app_ui import browser, ui_page  # noqa: F401


def test_admin_workspace_is_separate_and_offline_safe(ui_page):
    page, load = ui_page
    page.route("**/admin/api/operations/health", lambda route: route.fulfill(json={
        "nodes": {"app": "online", "renderer": "unverified", "avatar": "offline", "mineru": "offline"},
        "queue": {"pending": 3, "running": 1, "unhandled": 2},
    }))
    load("pages/project/projects_list.html")
    expect(page.get_by_role("link", name="进入管理后台")).to_have_attribute("href", "/admin")
    load("pages/admin/directory.html", path="/admin")
    expect(page.get_by_role("heading", name="系统总览")).to_be_visible()
    expect(page.get_by_text("算力节点离线，不影响本地管理")).to_be_visible()
    expect(page.locator(".app-sidebar, .ac-service-dock")).to_have_count(0)
    expect(page.get_by_role("link", name="返回创作空间")).to_have_attribute("href", "/dashboard")
    expect(page.get_by_role("link", name="公共资产与模板")).to_have_attribute("href", "/admin/assets")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator(".lp-admin-mobile")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


def test_incomplete_health_can_recover_without_unmounting_the_admin_page(ui_page):
    page, load = ui_page
    reads = []

    def read(route):
        reads.append(route.request.method)
        return route.fulfill(json={} if len(reads) == 1 else {
            "nodes": {"app": "online", "renderer": "online", "avatar": "offline", "mineru": "offline"},
            "queue": {"pending": 4, "running": 1, "unhandled": 2},
        })

    page.route("**/admin/api/operations/health", read)
    load("pages/admin/directory.html", path="/admin")
    expect(page.get_by_text("服务返回的数据不完整，请重新读取。")).to_be_visible()
    expect(page.get_by_role("link", name="打开系统配置")).to_be_visible()
    page.get_by_role("button", name="重试").click()
    expect(page.get_by_text("算力节点离线，不影响本地管理")).to_be_visible()
    expect(page.get_by_role("region", name="后台任务队列").get_by_text("4", exact=True)).to_be_visible()
    assert reads == ["GET", "GET"]
