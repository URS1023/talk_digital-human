"""Publication chooser, source identity and draft protection on the production build."""

import re
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401


def policy(**changes):
    result = dict(watermark_enabled=False, watermark_text="同一条课程", watermark_opacity=.09,
                  watermark_spacing=100, watermark_size=24, pointer_enabled=True, pointer_shape="hand",
                  share_ppt_enabled=False, share_video_enabled=False)
    return {**result, **changes}


def work(key, title, kind="landppt", **changes):
    result = dict(target_id=key, target_kind=kind, title=title, subtitle="课件 · 2 页", page_count=2,
                  has_ppt=True, has_video=kind == "video", policy=policy(), updated_at=123)
    return {**result, **changes}


@pytest.fixture
def distribution(ui_page):
    page, load = ui_page
    targets = [
        work("ordinary", "常规课件"),
        work("converted", "已转图像课件", artwork_id="art"),
        work("draft", "未转图像课件", "banana"),
        work("video", "讲解视频", "video", source_kind="banana", source_id="art",
             policy=policy(share_video_enabled=True, share_video_url="/s/video/example")),
    ]
    writes = []

    def api(route):
        request = route.request
        if request.method == "GET":
            route.fulfill(json={"success": True, "targets": targets})
            return
        writes.append((urlsplit(request.url).path, request.post_data_json))
        target = next(t for t in targets if request.url.endswith("/" + t["target_id"]))
        data = request.post_data_json
        target["policy"].update(data)
        for channel in ("ppt", "video"):
            active = f"share_{channel}_enabled"
            if active in data and not data[active]:
                target["policy"][f"share_{channel}_url"] = None
        route.fulfill(json={"success": True, "policy": target["policy"], "has_video": target["has_video"]})

    page.route("**/api/distribution/**", api)

    def visit(query=""):
        load("pages/distribution/index.html", path="/distribution" + query)

    return page, visit, targets, writes


def query_of(page):
    return parse_qs(urlsplit(page.url).query)


@pytest.mark.parametrize("width", [1440, 390, 320])
def test_filter_includes_converted_decks_and_returns_to_same_search(distribution, width):
    page, visit, targets, writes = distribution
    page.set_viewport_size(dict(width=width, height=900))
    visit("?type=banana")
    expect(page.locator(".app-sidebar")).to_have_count(1)
    expect(page.locator(".dist-detail, .dist-page [role=tab]")).to_have_count(0)
    expect(page.locator(".dist-target-item")).to_have_count(2)
    expect(page.get_by_text("已转图像课件", exact=True)).to_be_visible()
    expect(page.get_by_text("未转图像课件", exact=True)).to_be_visible()
    search = page.get_by_label("搜索作品")
    search.fill("已转")
    expect(page.locator(".dist-target-item")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.locator(".dist-target-item").click()
    expect(page.get_by_role("heading", name="已转图像课件", level=2)).to_be_visible()
    expect(page.locator(".dist-target-list")).to_have_count(0)
    expect(page.locator(".dist-detail .dist-info").first).to_contain_text("2K 图像课件")
    expect(page.locator(".dist-related")).to_contain_text("讲解视频")
    assert query_of(page) == {"kind": ["landppt"], "id": ["converted"], "type": ["banana"], "q": ["已转"]}
    page.reload(wait_until="networkidle")
    page.get_by_role("link", name="返回作品选择").click()
    expect(search).to_have_value("已转")
    expect(page.locator(".dist-target-item")).to_have_count(1)
    assert query_of(page) == {"type": ["banana"], "q": ["已转"]}
    search.fill("不存在的标题")
    page.get_by_role("button", name="清除筛选").click()
    expect(page.locator(".dist-target-item")).to_have_count(len(targets))
    assert query_of(page) == {} and not writes


@pytest.mark.parametrize("requested", ["?kind=banana&id=missing", "?kind=video", "?id=ordinary", "?kind=bad&id=ordinary"])
def test_bad_deep_link_yields_a_searchable_picker_with_no_publish_controls(distribution, requested):
    page, visit, _, writes = distribution
    visit(requested + "&type=live")
    expect(page.get_by_text("指定的作品不存在或不可访问，请重新选择。")).to_be_visible()
    expect(page.locator(".dist-detail")).to_have_count(0)
    expect(page.locator(".dist-target-item")).to_have_count(1)
    page.get_by_label("搜索作品").fill("讲解")
    page.wait_for_url(lambda url: parse_qs(urlsplit(url).query) == {"type": ["live"], "q": ["讲解"]})
    page.reload(wait_until="networkidle")
    expect(page.get_by_label("搜索作品")).to_have_value("讲解")
    expect(page.locator(".dist-target-item")).to_have_count(1)
    assert not writes


def test_old_artwork_link_chooses_main_deck_but_preserves_a_live_historical_link(distribution):
    page, visit, targets, writes = distribution
    visit("?kind=banana&id=art")
    expect(page.get_by_role("heading", name="已转图像课件", level=2)).to_be_visible()
    assert query_of(page) == {"kind": ["landppt"], "id": ["converted"]}
    targets.append(work("art", "历史原图", "banana", master_id="converted",
                        policy=policy(share_ppt_enabled=True, share_ppt_url="/s/ppt/old")))
    visit("?kind=banana&id=art")
    expect(page.get_by_role("heading", name="历史原图", level=2)).to_be_visible()
    expect(page.get_by_role("button", name="更新发布内容")).to_have_count(0)
    expect(page.get_by_label("分享地址")).to_have_value("http://ui.test/s/ppt/old")
    assert not writes
    page.get_by_role("button", name="撤回", exact=True).click()
    page.locator(".ant-modal-confirm .ant-btn-primary").click()
    expect(page.get_by_label("分享地址")).to_have_count(0)
    expect(page.get_by_text("原图的历史链接已撤回。请在关联的图像课件中发布新版本。")).to_be_visible()
    assert writes == [("/api/distribution/policy/banana/art", {"share_ppt_enabled": False})]
    page.locator(".dist-related").get_by_text("已转图像课件", exact=False).click()
    expect(page.get_by_role("heading", name="已转图像课件", level=2)).to_be_visible()
    assert len(writes) == 1


def test_transient_failure_retries_the_same_target_and_never_opens_an_unrelated_work(distribution):
    page, visit, targets, writes = distribution
    page.route("**/api/distribution/targets", lambda r: r.fulfill(status=503, json={"detail": "请稍后重试"}), times=1)
    visit("?kind=landppt&id=converted")
    expect(page.get_by_text("暂时无法载入作品")).to_be_visible()
    assert query_of(page) == {"kind": ["landppt"], "id": ["converted"]}
    page.get_by_role("button", name="重试").click()
    expect(page.get_by_role("heading", name="已转图像课件", level=2)).to_be_visible()
    assert not writes
    targets.clear()
    visit("?kind=landppt&id=converted")
    expect(page.get_by_text("指定的作品不存在或不可访问，请重新选择。")).to_be_visible()
    expect(page.get_by_text("还没有课件或讲解视频")).to_be_visible()
    assert not writes


def test_unsaved_style_prevents_navigation_and_does_not_enable_either_channel(distribution):
    page, visit, _, writes = distribution
    visit("?kind=landppt&id=converted")
    page.locator(".dist-options summary").click()
    page.get_by_role("switch", name="显示讲解指针").click()
    expect(page.locator(".dist-detail")).to_have_attribute("data-unsaved", "true")
    expect(page.get_by_role("button", name="核对并发布")).to_be_disabled()
    expect(page.locator(".dist-hero .ant-btn")).to_have_class(re.compile("disabled"))
    expect(page.locator(".dist-related .ant-btn").first).to_be_disabled()
    assert page.evaluate("() => !window.dispatchEvent(new Event('beforeunload', {cancelable:true}))")
    assert not writes
    page.get_by_role("button", name="还原", exact=True).click()
    expect(page.locator(".dist-detail")).to_have_attribute("data-unsaved", "false")
    assert page.evaluate("() => window.dispatchEvent(new Event('beforeunload', {cancelable:true}))")
    page.get_by_role("switch", name="显示讲解指针").click()
    page.get_by_role("button", name="保存设置").click()
    expect(page.get_by_text("设置已保存")).to_be_visible()
    expect(page.locator(".dist-detail")).to_have_attribute("data-unsaved", "false")
    expect(page.get_by_role("link", name="返回作品选择")).to_be_visible()
    expect(page.get_by_label("分享地址")).to_have_count(0)
    assert len(writes) == 1 and writes[0][0] == "/api/distribution/policy/landppt/converted"
    assert writes[0][1]["pointer_enabled"] is False
    assert not any(key.startswith("share_") for key in writes[0][1])


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "[::1]:8000", "192.168.1.55:8000"])
def test_loopback_and_lan_offer_both_channel_addresses_and_manual_copy(distribution, host):
    page, visit, targets, writes = distribution
    targets[0]["policy"].update(share_ppt_enabled=True, share_ppt_url="/s/ppt/one",
                                share_video_enabled=True, share_video_url="/s/video/two")
    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
        writeText: async text => { throw Error('clipboard unavailable'); }
    } })""")
    visit("?kind=landppt&id=ordinary")
    origin = "http://" + host
    page.goto(origin + "/distribution?kind=landppt&id=ordinary", wait_until="networkidle")
    local = not host.startswith("192.")
    expect(page.get_by_text("当前地址仅本机可用", exact=True)).to_have_count(1 if local else 0)
    for label, path in [("互动讲解", "/s/ppt/one"), ("讲解视频", "/s/video/two")]:
        section = page.get_by_role("region", name=label)
        field = section.get_by_label("分享地址")
        expect(field).to_have_value(origin + path)
        expect(section.get_by_role("link", name="仅本机预览" if local else "打开链接")).to_have_attribute("href", path)
        section.get_by_role("button", name="复制链接").click()
        expect(field).to_be_focused()
        assert field.evaluate("el => el.selectionStart === 0 && el.selectionEnd === el.value.length")
    assert not writes


def test_retracting_one_channel_removes_only_its_address(distribution):
    page, visit, targets, writes = distribution
    targets[0]["policy"].update(share_ppt_enabled=True, share_ppt_url="/s/ppt/one",
                                share_video_enabled=True, share_video_url="/s/video/two")
    visit("?kind=landppt&id=ordinary")
    ppt = page.get_by_role("region", name="互动讲解")
    video = page.get_by_role("region", name="讲解视频")
    ppt.get_by_role("button", name="撤回", exact=True).click()
    page.locator(".ant-modal-confirm .ant-btn-primary").click()
    expect(ppt.get_by_label("分享地址")).to_have_count(0)
    expect(ppt.get_by_role("button", name="复制链接")).to_have_count(0)
    expect(video.get_by_label("分享地址")).to_have_value("http://ui.test/s/video/two")
    assert writes == [("/api/distribution/policy/landppt/ordinary", {"share_ppt_enabled": False})]


def test_bad_address_keeps_revoke_controls_but_cannot_be_copied(distribution):
    page, visit, targets, writes = distribution
    targets[0]["policy"].update(share_ppt_enabled=True, share_ppt_url="http://[bad",
                                share_video_enabled=True, share_video_url=None)
    visit("?kind=landppt&id=ordinary")
    expect(page.get_by_text("分享地址不可用，请刷新页面后重试。")).to_be_visible()
    expect(page.get_by_text("暂时无法读取分享地址，请刷新页面或更换链接。")).to_be_visible()
    expect(page.get_by_role("button", name="复制链接")).to_have_count(0)
    expect(page.get_by_role("button", name="撤回", exact=True)).to_have_count(2)
    assert not writes
