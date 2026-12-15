"""Main navigation reuses the shell while reading actual Jinja route responses."""

from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import ROOT, browser, detail_project, template_environment, ui_page  # noqa: F401

ROUTES = {
    "/home": ("pages/home/index.html", "让想法， 成为好演示。", "home"),
    "/dashboard": ("pages/project/project_dashboard.html", "创作空间", "dashboard"),
    "/projects": ("pages/project/projects_list.html", "我的课件", "projects"),
    "/create": ("pages/project/scenarios.html", "专业 PPT 创作", "create-project"),
    "/create/topic": ("pages/project/scenarios.html", "主题一键生成", "create-project"),
    "/create/document": ("pages/project/scenarios.html", "导入文档 / 文本", "create-project"),
    "/create/image2k": ("pages/project/scenarios.html", "2K 视觉生图 PPT", "create-project"),
    "/create/pptx": ("pages/project/scenarios.html", "导入已有 PPTX", "create-project"),
    "/admin": ("pages/admin/directory.html", "系统总览", "admin-directory"),
    "/admin/assets": ("pages/admin/directory.html", "公共资产与模板", "admin-directory"),
    "/admin/operations": ("pages/admin/directory.html", "运维日志", "admin-directory"),
    "/resources": ("pages/project/tools.html", "设计与资料", "resources"),
    "/presenters": ("pages/project/tools.html", "数字人与声音", "presenters"),
    "/avatars": ("pages/digital_human/index.html", "数字人形象库", "avatars"),
    "/voices": ("pages/digital_human/index.html", "音色工坊", "voices"),
    "/my-customizations": ("pages/digital_human/index.html", "我的定制", "my-customizations"),
    "/video-studio": ("pages/digital_human/index.html", "视频制作", "video-studio"),
    "/admin/model-center": ("pages/digital_human/index.html", "数字人模型中心", "model-center"),
    "/scenarios": ("pages/project/scenarios.html", "主题一键生成", "create-project"),
    "/global-master-templates": (
        "pages/template/global_master_templates.html",
        "模板管理",
        "templates",
    ),
    "/image-gallery": (
        "pages/image/image_gallery.html",
        "本地图床",
        "image-gallery",
    ),
    "/ai-config": ("pages/settings/ai_config.html", "系统配置管理", "settings"),
    "/projects/ui-detail": ("pages/project/project_detail.html", "项目工作区体验优化与下一阶段计划", "project-detail"),
    "/auth/profile": ("pages/account/profile.html", "个人资料", "profile"),
    "/credits": ("pages/account/user_credits.html", "我的积分", "credits"),
    "/admin/users": ("pages/admin/users.html", "用户管理", "admin-users"),
    "/admin/smtp": ("pages/admin/smtp.html", "邮件服务设置", "admin-settings"),
    "/admin/oauth": ("pages/admin/oauth.html", "OAuth 设置", "admin-settings"),
    "/admin/credits": ("pages/admin/credits.html", "积分管理", "admin-credits"),
    "/admin/community": ("pages/admin/community.html", "运营设置", "admin-community"),
    "/research": ("pages/project/research_status.html", "深度研究", "research"),
    "/image-generation-test": ("pages/image/image_generation_test.html", "AI 生图台", "image-generation"),
    "/image-studio": ("pages/image/image_studio.html", "AI 生图台", "image-studio"),
    "/sponsors": ("pages/community/sponsor_thanks.html", "赞助感谢", "sponsor-thanks"),
}
PATHS = [
    "/home", "/dashboard", "/projects", "/dashboard",
    "/global-master-templates", "/dashboard",
    "/avatars", "/voices", "/my-customizations", "/ai-config", "/dashboard",
    "/admin", "/admin/users", "/admin/operations", "/admin/assets", "/admin", "/dashboard",
]
SIZES = [(1920, 1080), (1440, 900), (1024, 768), (390, 844), (320, 568), (844, 390)]


def navigation_app(page, env=None):
    env = env or template_environment(ROOT / "src/landppt/web/templates")
    user = dict(id=1, username="nav-user", is_admin=True)
    state = dict(
        reads=[],
        errors=[],
        overrides={},
        handlers={},
        values=dict(
            user=user,
            request=SimpleNamespace(state=SimpleNamespace(user=user)),
            credits_enabled=True,
            projects=[],
            recent_projects=[],
            page=1,
            page_size=20,
            total=0,
            status_filter=None,
            current_config={},
            current_provider="openai",
            provider_status={},
            ai_provider="openai",
            scenarios=[
                dict(id="general", name="通用"),
                dict(id="technology", name="科技技术"),
            ],
            selected_scenario="general",
            template_options=[],
            unattended_defaults=None,
            versions=[],
            todo_board=None,
        ),
    )
    page.on("pageerror", lambda error: state["errors"].append(str(error)))

    def render(path, **values):
        merged = {**state["values"], **state["overrides"].get(path, {}), **values}
        _, title, page_id = ROUTES[path]
        if path in ("/resources", "/presenters"):
            merged.update(tool_page=page_id, tool_title=title)
        if page_id in {"avatars", "voices", "my-customizations", "video-studio", "model-center"}:
            merged.update(module_page=page_id, module_title=title)
        if path == "/create" or path.startswith("/create/"):
            merged.setdefault("creation_mode", "choose" if path == "/create" else path.split("/")[-1])
        merged["request"] = SimpleNamespace(state=SimpleNamespace(user=merged["user"]))
        return env.get_template(ROUTES[path][0]).render(**merged)

    def serve(route):
        req = route.request
        path = urlsplit(req.url).path
        if path not in ROUTES and path != "/auth/login":
            route.fallback()
            return
        assert req.method == "GET"
        state["reads"].append(dict(path=path, kind=req.resource_type, url=req.url))
        if path in state["handlers"]:
            state["handlers"][path](route)
        elif path == "/auth/login":
            route.fulfill(
                body="<!doctype html><title>登录</title><h1>登录</h1>",
                content_type="text/html; charset=utf-8",
            )
        else:
            route.fulfill(body=render(path), content_type="text/html; charset=utf-8")

    page.route("http://ui.test/**", serve)
    page.route("**/admin/api/operations/**", lambda route: route.fulfill(json=(
        {"success": True, "nodes": {"app": "online", "avatar": "offline", "mineru": "offline", "renderer": "unverified"},
         "queue": {"pending": 1, "unhandled": 2}}
        if urlsplit(route.request.url).path.endswith("/health") else {"success": True, "items": []}
    )))
    page.route("**/api/digital-human/admin/library/**", lambda route: route.fulfill(json={"success": True, "items": []}))
    state["render"] = render
    return state


def open_navigation(page, path):
    """Follow visible sidebar, mobile drawer, or account menu links."""
    def visible_link(target):
        return page.locator(f'.app-shell a[href="{target}"]').filter(visible=True).first

    if page.locator(".lp-admin").count():
        link = page.locator(f'.lp-admin a[href="{path}"]').filter(visible=True).first
        if not link.count():
            page.get_by_role("combobox", name="切换管理页面").click()
            link = page.get_by_role("option", name=ROUTES[path][1], exact=True)
    elif path in {"/admin", "/ai-config", "/auth/profile", "/credits", "/admin/model-center"} and not visible_link(path).count():
        page.get_by_role("button", name="账户菜单", exact=True).click()
        link = page.locator(f'.app-account-menu a[href="{path}"]').filter(visible=True).first
    elif visible_link(path).count():
        link = visible_link(path)
    else:
        menu_btn = page.locator('.mobile-menu').filter(visible=True).first
        if menu_btn.count():
            menu_btn.click()
            drawer_link = page.locator(f'.ant-drawer a[href="{path}"]').filter(visible=True).first
            if drawer_link.count():
                link = drawer_link
            else:
                page.keyboard.press("Escape")
                if path != "/dashboard" and urlsplit(page.url).path != "/dashboard":
                    open_navigation(page, "/dashboard")
                link = visible_link(path)
        else:
            if path != "/dashboard" and urlsplit(page.url).path != "/dashboard":
                open_navigation(page, "/dashboard")
            link = visible_link(path)
    link.click()
    expect(page.get_by_role("heading", name=ROUTES[path][1], exact=True)).to_be_visible()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "false")


@pytest.mark.parametrize("width,height", SIZES)
def test_project_detail_navigation_keeps_shell_and_reads_fresh_metadata(ui_page, detail_project, width, height):
    page, _ = ui_page
    state = navigation_app(page)
    state["values"].update(project=detail_project, recent_projects=[
        {**detail_project, "status": "draft", "updated_at": detail_project["created_at"], "todo_board": None}
    ], total=1)
    page.set_viewport_size(dict(width=width, height=height))
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    page.evaluate("() => {window.navHeader=document.querySelector('.app-header');window.navMarker='detail';}")
    page.locator('.project-title:visible').first.click()
    expect(page.get_by_role("heading", name=detail_project["title"], exact=True)).to_be_visible()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "false")
    assert page.evaluate("window.navHeader===document.querySelector('.app-header')")
    expect(page.locator(".app-sidebar, .ac-service-dock")).to_have_count(0)
    expect(page.locator('.cw-back a[href="/projects"]')).to_be_visible()
    expect(page.locator('.cw-back a[href="/dashboard"]')).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    page.get_by_role("link", name="返回项目列表", exact=True).click()
    expect(page.get_by_role("heading", name="我的课件", exact=True)).to_be_visible()
    state["overrides"]["/projects/ui-detail"] = dict(project={**detail_project, "topic": "后退时重新获取的主题"})
    page.go_back()
    expect(page.get_by_text("后退时重新获取的主题", exact=True)).to_be_visible()
    assert page.evaluate("window.navMarker") == "detail"
    assert sum(read["kind"] == "document" for read in state["reads"]) == 1
    assert sum(read["path"] == "/projects/ui-detail" for read in state["reads"]) == 2
    assert not state["errors"]


@pytest.mark.parametrize("path", ["/auth/profile", "/credits", "/admin/users", "/admin/smtp", "/admin/oauth", "/admin/credits", "/admin/community", "/research", "/image-generation-test", "/sponsors"])
def test_ordinary_shell_pages_share_navigation_from_detail(ui_page, detail_project, path):
    page, _ = ui_page
    state = navigation_app(page)
    state["values"].update(project=detail_project)
    page.goto("http://ui.test/projects/ui-detail", wait_until="networkidle")
    page.evaluate("window.navMarker='detail-start'")
    page.evaluate("path => {const a=document.createElement('a');a.href=path;a.textContent='打开目标页';document.getElementById('appMain').prepend(a)}", path)
    page.get_by_role("link", name="打开目标页", exact=True).click()
    expect(page.get_by_role("heading", name=ROUTES[path][1], exact=True)).to_be_visible()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "false")
    assert page.evaluate("window.navMarker") == "detail-start"
    assert sum(read["kind"] == "document" for read in state["reads"]) == 1
    if path == "/image-generation-test":
        page.wait_for_url("**/image-studio")
        expect(page.locator(".app-sidebar, .app-header")).to_have_count(0)
        expect(page.get_by_role("link", name="本地图床")).to_have_attribute("href", "/image-gallery")
        page.go_back()
        expect(page.get_by_role("heading", name=detail_project["title"], exact=True)).to_be_visible()
        assert page.evaluate("window.navMarker") == "detail-start"
        assert not state["errors"]
        return
    if path == "/admin/community":
        assert page.locator("#communityBlueprint").count() == 1
    if path.startswith("/admin/"):
        expect(page.locator(".app-shell")).to_have_count(0)
        expect(page.get_by_role("link", name="返回创作空间")).to_have_attribute("href", "/dashboard")
        open_navigation(page, "/dashboard")
        assert page.evaluate("window.navMarker") == "detail-start"
        assert sum(read["kind"] == "document" for read in state["reads"]) == 1
        expect(page.locator(".lp-admin")).to_have_count(0)
    open_navigation(page, "/projects")
    assert page.locator("#communityBlueprint").count() == 0
    assert not state["errors"]


def test_account_popup_link_uses_same_document(ui_page, detail_project):
    page, _ = ui_page
    state = navigation_app(page)
    state["values"].update(project=detail_project)
    page.goto("http://ui.test/projects/ui-detail", wait_until="networkidle")
    page.evaluate("window.navMarker='account-popup'")
    page.get_by_role("button", name="账户菜单", exact=True).click()
    page.locator('.app-account-menu').get_by_role("link", name="个人资料", exact=True).click()
    expect(page.get_by_role("heading", name="个人资料", exact=True)).to_be_visible()
    assert page.evaluate("window.navMarker") == "account-popup"
    assert not state["errors"]


def test_navigation_refreshes_public_notices_without_exposing_admin_links(ui_page):
    page, _ = ui_page
    public = {"sponsor_page_enabled": False, "site_notice": None}
    page.route("**/api/community/public-settings", lambda route: route.fulfill(json=public))
    state = navigation_app(page)
    state["values"]["user"] = dict(username="notice-reader", is_admin=False)
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    expect(page.get_by_role("heading", name="创作空间", exact=True)).to_be_visible()
    expect(page.locator(".app-announcement")).to_have_count(0)
    page.evaluate("window.noticeHeader = document.querySelector('.app-header')")
    for path, text in [("/projects", "更新公告"), ("/create", None), ("/dashboard", "第二次更新")]:
        public.update(sponsor_page_enabled=bool(text), site_notice={"active": True, "title": text} if text else None)
        open_navigation(page, path)
        if text:
            expect(page.locator(".app-announcement")).to_have_text(text)
        else:
            expect(page.locator(".app-announcement")).to_have_count(0)
        page.get_by_role("button", name="账户菜单").click()
        menu = page.locator(".app-account-menu")
        expect(menu).to_be_visible()
        expect(menu.locator('a[href="/sponsors"], a[href="/admin"], a[href="/ai-config"]')).to_have_count(0)
        page.keyboard.press("Escape")
        expect(menu).not_to_be_visible()
    assert page.evaluate("window.noticeHeader === document.querySelector('.app-header')")
    assert not state["errors"]


@pytest.mark.parametrize("suffix", ["edit", "todo", "fullscreen", "select-template"])
def test_project_workspaces_keep_native_navigation(ui_page, detail_project, suffix):
    page, _ = ui_page
    state = navigation_app(page)
    state["values"].update(project=detail_project)
    page.route(f"**/projects/ui-detail/{suffix}", lambda route: route.fulfill(body='<meta charset="utf-8"><h1>独立工作区</h1>', content_type="text/html; charset=utf-8"))
    page.goto("http://ui.test/projects/ui-detail", wait_until="networkidle")
    page.evaluate("window.navMarker='ordinary-page'")
    page.evaluate("href => {const a=document.createElement('a');a.href=href;a.textContent='打开工作区';document.getElementById('appMain').prepend(a)}", f"/projects/ui-detail/{suffix}")
    page.get_by_role("link", name="打开工作区", exact=True).click()
    expect(page.get_by_role("heading", name="独立工作区", exact=True)).to_be_visible()
    assert page.evaluate("window.navMarker===undefined")


@pytest.mark.parametrize("width,height", SIZES)
def test_navigation_reuses_shell_across_all_main_pages(ui_page, width, height):
    page, _ = ui_page
    page.set_viewport_size(dict(width=width, height=height))
    state = navigation_app(page)
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    expect(page.get_by_role("heading", name="创作空间", exact=True)).to_be_visible()
    page.evaluate(
        "() => {window.navHeader=document.querySelector('.app-header');window.navMarker='same-document';}"
    )
    expect(page.locator(".app-brand:visible")).to_have_text("云智课件")
    expect(page.locator(".app-sidebar")).to_have_count(1)
    expect(page.locator(".app-sidebar .app-nav")).to_have_count(1)
    was_admin = False
    for path in PATHS:
        open_navigation(page, path)
        admin = path.startswith("/admin") or path == "/ai-config"
        header = ".lp-admin-header" if admin else ".app-header"
        expect(page.locator(header)).to_be_visible()
        expect(page.locator(".app-header" if admin else ".lp-admin-header")).to_have_count(0)
        assert page.evaluate("window.navMarker") == "same-document"
        assert page.evaluate("sel => window.navHeader === document.querySelector(sel)", header) == (admin == was_admin)
        page.evaluate("sel => window.navHeader = document.querySelector(sel)", header)
        was_admin = admin
        if path == "/admin":
            expect(page.get_by_text("算力节点离线，不影响本地管理", exact=True)).to_be_visible()
        assert urlsplit(page.url).path == path
        assert (
            page.evaluate(
                "JSON.parse(document.getElementById('antdData').textContent).page"
            )
            == ROUTES[path][2]
        )
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    assert sum(item["kind"] == "document" for item in state["reads"]) == 1
    assert [item["path"] for item in state["reads"]] == ["/dashboard", *PATHS]
    assert not state["errors"]


def test_navigation_reads_fresh_data_and_supports_back_forward(ui_page):
    page, _ = ui_page
    state = navigation_app(page)
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    page.evaluate("window.navMarker='same-document'")
    open_navigation(page, "/ai-config")
    page.locator("#field-openai_api_key").fill("discarded-on-page-exit")
    open_navigation(page, "/dashboard")
    state["overrides"]["/ai-config"] = dict(
        current_config=dict(openai_api_key="fresh-server-value")
    )
    page.go_back()
    expect(page.get_by_role("heading", name="系统配置管理", exact=True)).to_be_visible()
    expect(page.locator("#field-openai_api_key")).to_have_value("fresh-server-value")
    page.go_forward()
    expect(page.get_by_role("heading", name="创作空间", exact=True)).to_be_visible()
    assert page.evaluate("window.navMarker") == "same-document"
    assert sum(item["path"] == "/ai-config" for item in state["reads"]) == 2
    assert not state["errors"]


def test_navigation_last_click_wins_and_current_link_cancels_pending(ui_page):
    page, _ = ui_page
    state = navigation_app(page)
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    page.evaluate(
        """() => {
      const original=fetch;window.pendingPages=[];
      window.fetch=(...args)=>new URL(args[0],location.href).pathname==='/projects'
        ? new Promise(resolve=>window.pendingPages.push(resolve)) : original(...args);
    }"""
    )
    page.locator('.app-sidebar a[href="/projects"]').click()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "true")
    open_navigation(page, "/create")
    page.evaluate(
        "html => window.pendingPages[0](new Response(html))",
        state["render"]("/projects"),
    )
    expect(page.get_by_role("heading", name="专业 PPT 创作", exact=True)).to_be_visible()
    assert urlsplit(page.url).path == "/create"
    open_navigation(page, "/dashboard")
    page.locator('.app-sidebar a[href="/projects"]').click()
    # While the next page is pending, selecting the current URL must cancel it.
    page.evaluate("""() => {
      const a = document.createElement('a'); a.href = location.href; a.textContent = '保留当前页面';
      document.getElementById('appMain').prepend(a);
    }""")
    page.get_by_role("link", name="保留当前页面").click()
    page.evaluate(
        "html => window.pendingPages[1](new Response(html))",
        state["render"]("/projects"),
    )
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "false")
    assert urlsplit(page.url).path == "/dashboard"
    assert not state["errors"]


@pytest.mark.parametrize("reason", ["auth", "identity", "assets", "invalid", "error"])
def test_navigation_uses_native_server_response_when_required(ui_page, reason):
    page, _ = ui_page
    state = navigation_app(page)
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    page.evaluate("window.navMarker='old-document'")
    if reason == "auth":
        # Route interception only handles the first URL of a redirect chain.
        # Model fetch's final response; the native login request uses the real handler.
        page.evaluate(
            """() => {
          const original=fetch;
          window.fetch=(...args)=>{
            if(new URL(args[0],location.href).pathname!=='/projects') return original(...args);
            const response=new Response('<h1>登录</h1>');
            Object.defineProperty(response,'url',{value:location.origin+'/auth/login'});
            return Promise.resolve(response);
          };
        }"""
        )
    elif reason == "identity":
        state["overrides"]["/projects"] = dict(
            user=dict(username="another-user", is_admin=False)
        )
    elif reason == "assets":
        state["handlers"]["/projects"] = lambda route: route.fulfill(
            body=state["render"]("/projects").replace(
                "/static/antd/app.css?v=", "/static/antd/app.css?v=changed-release-"
            ),
            content_type="text/html; charset=utf-8",
        )
    elif reason == "invalid":
        state["handlers"]["/projects"] = lambda route: route.fulfill(
            body="<h1>服务器页面</h1>", content_type="text/html; charset=utf-8"
        )
    else:
        state["handlers"]["/projects"] = lambda route: route.fulfill(
            status=500,
            body="<h1>服务器错误</h1>",
            content_type="text/html; charset=utf-8",
        )
    page.locator('.app-sidebar a[href="/projects"]').click()
    expected = (
        "登录"
        if reason == "auth"
        else (
            "服务器页面"
            if reason == "invalid"
            else "服务器错误" if reason == "error" else "我的课件"
        )
    )
    expect(page.get_by_role("heading", name=expected, exact=True)).to_be_visible()
    assert page.evaluate("window.navMarker") is None
    assert sum(item["kind"] == "document" for item in state["reads"]) >= 2


def test_navigation_does_not_execute_page_scripts_or_prefetch_data(ui_page):
    page, _ = ui_page
    state = navigation_app(page)
    state["handlers"]["/projects"] = lambda route: route.fulfill(
        body=state["render"]("/projects")
        + "<script>window.extraScriptRan=true</script>",
        content_type="text/html; charset=utf-8",
    )
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    reads_before_hover = list(state["reads"])
    page.locator('.app-sidebar a[href="/projects"]').hover()
    page.wait_for_timeout(1200)
    assert state["reads"] == reads_before_hover
    assert [read["path"] for read in state["reads"]] == ["/dashboard"]
    open_navigation(page, "/projects")
    assert page.evaluate("window.extraScriptRan") is None
    assert not state["errors"]


def test_navigation_keeps_notification_poller_and_same_page_link_stable(ui_page):
    page, _ = ui_page
    state = navigation_app(page)
    unread = []

    def count(route):
        unread.append(route.request.url)
        route.fulfill(json=dict(unread_count=0))

    page.route("**/notifications/unread-count", count)
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    page.evaluate("window.navMarker='same-document'")
    open_navigation(page, "/credits")
    initial_reads = list(state["reads"])
    page.get_by_role("button", name="账户菜单").click()
    page.locator('.app-account-menu a[href="/credits"]').click()
    assert state["reads"] == initial_reads
    for path in ["/projects", "/create", "/ai-config"]:
        open_navigation(page, path)
    assert len(unread) == 1
    expect(page.locator("#navNotificationBell")).to_have_count(0)
    with page.expect_response("**/notifications/unread-count"):
        open_navigation(page, "/dashboard")
    open_navigation(page, "/projects")
    assert len(unread) == 2
    expect(page.locator("#navNotificationBell")).to_have_count(1)
    assert page.evaluate("window.navMarker") == "same-document"
    assert not state["errors"]


def test_navigation_keeps_modified_click_and_new_tab_native(ui_page):
    page, _ = ui_page
    navigation_app(page)
    page.goto("http://ui.test/dashboard", wait_until="networkidle")
    with page.context.expect_page() as opening:
        page.locator('.app-sidebar a[href="/projects"]').click(
            modifiers=["Control"]
        )
    popup = opening.value
    popup.wait_for_url("**/projects")
    popup.wait_for_load_state()
    assert urlsplit(popup.url).path == "/projects"
    assert urlsplit(page.url).path == "/dashboard"
    popup.close()


def test_credits_link_is_not_highlighted_outside_its_page(ui_page):
    page, load = ui_page
    load("pages/project/project_dashboard.html", path="/dashboard", credits_enabled=True)
    page.get_by_role("button", name="账户菜单").click()
    credits = page.locator('.app-account-menu a[href="/credits"]')
    expect(credits).to_be_visible()
    expect(credits).not_to_have_attribute("aria-current", "page")
    assert credits.evaluate("e => getComputedStyle(e).backgroundColor") == "rgba(0, 0, 0, 0)"
