"""AI image studio, gallery selection and browser recovery on the real production build."""

from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_antd_images_ui import studio_api, studio_job
from test_app_ui import browser, ui_page  # noqa: F401
from test_c4_regions_ui import inline, picture
from test_courseware_workspace_ui import workspace  # noqa: F401
from test_creation_pages_ui import artwork


def load_studio(page, load, jobs=(), configured=True):
    state = studio_api(page)
    state["jobs"] = list(jobs)
    if not configured:
        state["settings"].update(configured=False, references=False, reason="绘图尚未开通")
    load("pages/image/image_studio.html", path="/image-studio", user=dict(username="creator", is_admin=False))
    expect(page.get_by_role("heading", name="AI 生图台")).to_be_visible()
    expect(page.locator("#appMain")).to_have_attribute("aria-busy", "false")
    return state


def mock_picker(page):
    reads = []

    def get(route):
        url = urlsplit(route.request.url)
        reads.append(url)
        if url.path.endswith("/list"):
            return route.fulfill(json=dict(images=[dict(image_id="u7_gallery", title="已保存的课程插画")],
                                           pagination=dict(total_count=1)))
        route.fulfill(body=picture("navy"), content_type="image/png")
    page.route("**/api/image/**", get)
    return reads


def pick(page, studio_link=True):
    page.get_by_role("button", name="从图床选择").click()
    dialog = page.get_by_role("dialog", name="选择图床图片")
    if studio_link:
        expect(dialog.get_by_role("link", name="AI 生图台")).to_have_attribute("href", "/image-studio")
    else:
        expect(dialog.get_by_role("link", name="AI 生图台")).to_have_count(0)
    dialog.get_by_role("button", name="使用图片 已保存的课程插画").click()
    expect(dialog).not_to_be_visible()


@pytest.mark.parametrize("width,height", [(1440, 900), (1200, 800), (1024, 768), (768, 940), (390, 844), (320, 568)])
def test_result_preview_download_continue_save_and_reopen(ui_page, width, height):
    page, load = ui_page
    page.set_viewport_size(dict(width=width, height=height))
    state = load_studio(page, load)
    assert not page.locator(".app-sidebar, .app-header, [href*='ai-config']").count()
    assert not state["writes"] and page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    if width >= 1024:
        cta = page.get_by_role("button", name="生成图片").bounding_box()
        assert cta["y"] + cta["height"] <= height + 1
    if width in (1200, 390):
        page.get_by_role("button", name="切换到深色模式").click()
        expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.get_by_role("button", name="自然科学").click()
    page.get_by_role("radio", name="2", exact=True).check()
    page.get_by_role("button", name="生成图片").click()
    page.get_by_text("已生成 2 张", exact=True).wait_for()
    page.get_by_role("button", name="第 2 张", exact=True).click()
    result = page.get_by_alt_text("生成结果 2")
    expect(result).to_be_visible()
    assert result.get_attribute("src").endswith("/images/1")
    page.get_by_role("button", name="放大预览").click()
    expect(page.locator(".ant-image-preview-img")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(".ant-image-preview-img")).not_to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("button", name="下载图片", exact=True).click()
    assert download.value.suggested_filename == "studio.png"
    page.get_by_role("button", name="保存到图床").click()
    expect(page.get_by_role("button", name="已存入图床")).to_be_disabled()
    assert state["writes"][-1][0].endswith("/images/1/save")
    assert len(state["writes"]) == 2
    page.get_by_role("button", name="以图继续").click()
    expect(page.get_by_alt_text("参考图 1")).to_be_visible()
    expect(page.get_by_role("radio", name="1", exact=True)).to_be_checked()
    page.get_by_label("正向提示词", exact=True).fill("保留构图，改为剪纸插画")
    page.get_by_role("button", name="生成图片").click()
    expect(page.get_by_text("已生成 1 张", exact=True)).to_be_visible()
    assert len(state["writes"][-1][2]) == 1 and len(state["writes"]) == 3
    assert state["writes"][-1][1]["request_id"] != state["writes"][0][1]["request_id"]
    page.reload(wait_until="networkidle")
    expect(page.get_by_label("正向提示词", exact=True)).to_have_value("保留构图，改为剪纸插画")
    assert not page.get_by_alt_text("参考图 1").count()
    assert len(state["writes"]) == 3 and not state["errors"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")


def test_four_uploads_gallery_and_error_recovery(ui_page):
    page, load = ui_page
    state = load_studio(page, load)
    reads = mock_picker(page)
    file = page.locator('input[aria-label="上传参考图"]')
    local = [dict(name=f"{c}.png", mimeType="image/png", buffer=picture(c)) for c in ("red", "blue", "green", "lime")]
    file.set_input_files(local + [local[0]])
    expect(page.get_by_text("一次最多使用 4 张参考图，请先移除部分图片。")).to_be_visible()
    file.set_input_files([dict(name="bad.png", mimeType="image/png", buffer=b"broken")])
    expect(page.get_by_text("参考图无法读取，请更换图片。")).to_be_visible()
    file.set_input_files(local)
    expect(page.get_by_alt_text("参考图 4")).to_be_visible()
    expect(page.get_by_role("button", name="从图床选择")).to_be_disabled()
    page.get_by_role("button", name="移除参考图 2").click()
    pick(page, studio_link=False)
    expect(page.get_by_alt_text("参考图 4")).to_be_visible()
    assert any(r.path.endswith("/download/u7_gallery") for r in reads)
    assert not state["writes"]
    page.get_by_label("正向提示词", exact=True).fill("保留四张参考的色彩")
    page.get_by_role("button", name="生成图片").click()
    page.get_by_text("已生成 1 张", exact=True).wait_for()
    assert state["writes"][0][2] == [local[i]["buffer"] for i in (0, 2, 3)] + [picture("navy")]


def test_running_job_recovers_after_reload_failure_and_partial_response(ui_page):
    page, load = ui_page
    args = {**studio_job()["options"], "count": 2}
    item = studio_job(running=True, results=[], options=args)
    state = load_studio(page, load, jobs=[item])
    expect(page.get_by_role("button", name="生成图片")).to_be_disabled()
    page.reload(wait_until="domcontentloaded")
    page.route("**/api/image-studio/jobs/" + item["id"], lambda r: r.fulfill(status=503, json={}), times=1)
    expect(page.get_by_text("进度连接暂时中断，正在重新连接。请勿重复提交。")).to_be_visible()
    item.update(running=False, results=[dict(index=0, error="暂时繁忙"), dict(index=1, width=100, height=80)])
    page.get_by_role("button", name="刷新进度").click()
    expect(page.get_by_text("成功 1 张，未生成 1 张")).to_be_visible()
    expect(page.get_by_alt_text("生成结果 2")).to_be_visible()
    page.get_by_role("button", name="第 1 张 未生成").click()
    expect(page.get_by_text("暂时繁忙")).to_be_visible()
    assert not state["writes"] and not state["errors"]


def test_offline_user_can_download_history_without_changing_admin_settings(ui_page):
    page, load = ui_page
    state = load_studio(page, load, jobs=[studio_job()], configured=False)
    expect(page.get_by_text("绘图尚未开通")).to_be_visible()
    expect(page.get_by_role("button", name="生成图片")).to_be_disabled()
    expect(page.get_by_role("link", name="系统配置")).to_have_count(0)
    expect(page.get_by_role("button", name="下载图片")).to_be_enabled()
    assert not state["writes"]


def test_pick_in_artwork_transfers_image_and_uses_only_selected_page(workspace):
    page, load = workspace
    page.set_viewport_size(dict(width=390, height=860))
    original = artwork(complete=True)
    for item in original["pages"]:
        item["image_url"] = inline("teal")
    reads = mock_picker(page)
    writes = []

    def upload(route):
        assert picture("navy") in route.request.post_data_buffer
        writes.append(urlsplit(route.request.url).path)
        route.fulfill(json=dict(material=dict(id="picked", filename="画面.png", url=inline("navy"))))

    def edit(route):
        writes.append((urlsplit(route.request.url).path, route.request.post_data_json))
        route.fulfill(json=dict(page=original["pages"][0]))

    page.route("**/versions", lambda route: route.fulfill(json={"versions": []}))
    page.route("**/materials", upload)
    page.route("**/edit-image", edit)
    load("pages/banana_slides/index.html", path="/courseware/artwork/art?source=1&page=page1", artwork=original)
    page.get_by_role("button", name="框选局部区域").click()
    from test_c4_regions_ui import drag
    drag(page)
    page.get_by_text("替换配图", exact=True).click()
    pick(page)
    expect(page.get_by_role("button", name="画面.png")).to_have_attribute("aria-pressed", "true")
    assert len(writes) == 1 and writes[0].endswith("/art/materials")
    assert any(parse_qs(r.query).get("sort") == ["created_desc"] for r in reads)
    page.get_by_role("button", name="应用配图").click()
    expect(page.locator(".region-mask-box")).to_have_count(0)
    assert writes[1][0].endswith("/art/pages/page1/edit-image")
    assert writes[1][1]["edit_mode"] == "replace" and writes[1][1]["material_ids"] == ["picked"]
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")


def test_lost_submit_response_refreshes_finished_image_without_another_post(ui_page):
    page, load = ui_page
    state = load_studio(page, load)
    attempts = []

    def disconnected(route):
        attempts.append(route.request.method)
        state["jobs"] = [studio_job()]
        route.abort()

    page.route("**/api/image-studio/jobs", disconnected, times=1)
    page.get_by_label("正向提示词", exact=True).fill("之前的图片")
    page.get_by_role("button", name="生成图片").click()
    expect(page.get_by_text("提交连接中断，请先刷新进度。原样重试会核对已有记录。")).to_be_visible()
    page.get_by_role("button", name="刷新进度").click()
    expect(page.get_by_alt_text("生成结果 1")).to_be_visible()
    assert attempts == ["POST"] and not state["writes"]


@pytest.mark.parametrize("entry", ["/image-gallery", "/resources"])
@pytest.mark.parametrize("width", [1440, 320])
def test_creator_can_open_the_studio_directly_from_assets(ui_page, entry, width):
    from test_antd_navigation_ui import navigation_app

    page, _ = ui_page
    page.set_viewport_size(dict(width=width, height=850))
    state = navigation_app(page)
    state["values"]["user"] = dict(id=9, username="creator", is_admin=False)
    studio_api(page)
    page.goto("http://ui.test" + entry, wait_until="networkidle")
    link = page.locator("#appMain").get_by_role("link", name="AI 生图台")
    expect(link).to_be_visible()
    expect(link).to_have_attribute("href", "/image-studio")
    expect(page.locator('a[href="/image-generation-test"]')).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    link.click()
    expect(page).to_have_url("http://ui.test/image-studio")
    expect(page.get_by_role("heading", name="AI 生图台", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="本地图床")).to_have_attribute("href", "/image-gallery")
    assert not state["errors"]


def test_standalone_image_link_preserves_unsent_2k_brief(ui_page):
    from test_antd_navigation_ui import navigation_app

    page, _ = ui_page
    page.set_viewport_size(dict(width=320, height=800))
    state = navigation_app(page)
    page.context.route("**/image-studio", lambda route: route.fulfill(
        content_type="text/html; charset=utf-8", body=state["render"]("/image-studio")
    ) if route.request.resource_type == "document" else route.fallback())
    page.goto("http://ui.test/create", wait_until="networkidle")
    page.get_by_role("tab", name="2K 视觉画册").click()
    topic = page.get_by_role("textbox", name="2K 视觉画册主题")
    topic.fill("尚未提交的课程")
    link = page.get_by_role("link", name="打开 AI 生图台")
    expect(link).to_have_attribute("href", "/image-studio")
    expect(link).to_have_attribute("target", "_blank")
    expect(link).to_have_attribute("rel", "noopener")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    with page.context.expect_page() as opening:
        link.click()
    other = opening.value
    other.wait_for_url("**/image-studio")
    assert urlsplit(other.url).query == ""
    expect(other.get_by_role("heading", name="AI 生图台")).to_be_visible()
    assert other.evaluate("window.opener === null")
    other.close()
    expect(topic).to_have_value("尚未提交的课程")
