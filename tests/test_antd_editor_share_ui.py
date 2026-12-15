"""Verify the editor keeps unsaved work in place and never auto-publishes a project."""

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_antd_editor_ui import setup


@pytest.mark.parametrize("width,height", [(1440, 900), (1024, 768), (390, 844), (320, 568)])
@pytest.mark.parametrize("native", [False, True])
def test_editor_routes_to_the_same_work_without_publishing(ui_page, width, height, native):
    page, load = ui_page
    page.set_viewport_size(dict(width=width, height=height))
    if native:
        page.route("**/static/antd/app.js*", lambda route: route.abort())
    state = setup(page, load, native=native)
    artwork = page.locator("#slideFrame").get_attribute("srcdoc")
    page.evaluate("""() => {
        window.opens = [];
        window.open = (...args) => window.opens.push(args);
    }""")
    if native:
        page.evaluate("() => showShareDialog()")
    else:
        page.get_by_role("button", name="更多工具", exact=True).click()
        page.get_by_role("menuitem", name="分享链接", exact=True).click()
    assert page.evaluate("window.opens") == [["/distribution?kind=landppt&id=ui-editor", "_blank", "noopener"]]
    assert page.locator("#slideFrame").get_attribute("srcdoc") == artwork
    assert not state["errors"] and not state["writes"]
    assert not any(path.endswith("/share/generate") for path in state["reads"])


def _manager(page, load, requested="deck"):
    policy = dict(watermark_enabled=False, watermark_text="示例", watermark_opacity=.09, watermark_spacing=100,
                  watermark_size=24, pointer_enabled=True, pointer_shape="hand",
                  share_ppt_enabled=False, share_video_enabled=False)
    items = [dict(target_kind="landppt", target_id=key, title=title, subtitle="课件 · 3 页", page_count=3,
                  has_ppt=True, has_video=False, updated_at=1, policy=policy,
                  legacy_share_enabled=key == "deck", legacy_share_url="/share/old" if key == "deck" else None)
             for key, title in [("other", "另一份作品"), ("deck", "正在编辑的课件")]]
    writes = []

    def reply(route):
        req = route.request
        if req.method == "GET" and "/preview/" in req.url:
            route.fulfill(json={"success": True, "revision": "r1", "pages": [{"title": "核对页", "script": "核对讲稿"}]})
        elif req.method == "GET":
            route.fulfill(json={"success": True, "targets": items})
        else:
            writes.append((req.method, req.url.split("/api/")[-1], req.post_data_json if req.post_data else None))
            route.fulfill(json={"success": True, "policy": {**policy, "share_ppt_enabled": True,
                          "share_ppt_url": "/s/ppt/test-link", "ppt_page_count": 1, "ppt_published_at": 2},
                          "has_video": False})

    page.route("**/api/distribution/**", reply)
    page.route("**/api/projects/*/share/disable", reply)
    load("pages/distribution/index.html", path="/distribution?kind=landppt&id=" + requested)
    return writes


@pytest.mark.parametrize("width", [1440, 1200, 1024, 768, 390, 320])
def test_publish_requires_review_and_keeps_legacy_separate(ui_page, width):
    page, load = ui_page
    page.set_viewport_size(dict(width=width, height=840))
    writes = _manager(page, load)
    expect(page.get_by_role("heading", name="正在编辑的课件", level=2)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    expect(page.get_by_role("link", name="去制作视频")).to_have_attribute(
        "href", "/video-studio?source=landppt&project=deck")
    page.get_by_role("button", name="核对并发布").click()
    expect(page.get_by_text("核对讲稿", exact=True)).to_be_visible()
    assert writes == []
    page.get_by_role("button", name="确认发布").click()
    expect(page.get_by_label("分享地址").first).to_have_value("http://ui.test/s/ppt/test-link")
    expect(page.get_by_role("button", name="更换链接")).to_be_visible()
    assert writes == [("PUT", "distribution/policy/landppt/deck", {"share_ppt_enabled": True, "expected_ppt_revision": "r1"})]
    page.get_by_role("button", name="撤回旧链接").click()
    page.locator(".ant-modal-confirm .ant-btn-primary").click()
    expect(page.get_by_text("旧版演示链接仍在分享", exact=True)).to_have_count(0)
    assert writes[-1] == ("POST", "projects/deck/share/disable", None)
    expect(page.get_by_role("button", name="更换链接")).to_be_visible()


def test_missing_or_filtered_work_does_not_silently_select_another_project(ui_page):
    page, load = ui_page
    writes = _manager(page, load, "missing")
    expect(page.get_by_text("指定的作品不存在或不可访问，请重新选择。")).to_be_visible()
    expect(page.get_by_role("button", name="核对并发布")).to_have_count(0)
    page.get_by_placeholder("搜索作品名称").fill("另一份")
    expect(page.get_by_text("正在编辑的课件", exact=True)).to_have_count(0)
    expect(page.get_by_text("另一份作品", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="核对并发布")).to_have_count(0)
    assert not writes

@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "[::1]:8000", "192.168.1.9:8000"])
def test_published_address_can_be_copied_even_from_localhost(ui_page, host):
    page, load = ui_page
    writes = _manager(page, load)
    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
        writeText: async text => { window.copied = text; }
    } })""")
    origin = "http://" + host
    page.goto(origin + "/distribution?kind=landppt&id=deck")
    old = page.locator(".dist-legacy")
    expect(old.get_by_label("分享地址")).to_have_value(origin + "/share/old")
    expect(old.get_by_role("link")).to_have_attribute("href", "/share/old")
    expect(page.locator(".dist-share-grid").get_by_label("分享地址")).to_have_count(0)
    old.get_by_role("button", name="复制链接").click()
    assert page.evaluate("window.copied") == origin + "/share/old"
    page.evaluate("Object.defineProperty(navigator, 'clipboard', { value: undefined })")
    old.get_by_role("button", name="复制链接").click()
    expect(page.get_by_text("已选中地址，请手动复制")).to_be_visible()
    assert old.get_by_label("分享地址").evaluate("el => el.selectionEnd - el.selectionStart === el.value.length")
    assert not writes
