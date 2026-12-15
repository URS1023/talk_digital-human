"""Real iframe navigation must preserve the selected slide and editing focus."""
import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_antd_editor_ui import setup


@pytest.mark.parametrize("width,height", [(1440, 900), (1024, 720), (390, 844), (320, 568)])
def test_visual_workspace_header_tabs_and_zoom(ui_page, width, height):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": height})
    state = setup(page, load)
    expect(page.get_by_label("编辑视图")).to_have_count(0)
    expect(page.get_by_role("link", name="转成视频")).to_have_attribute(
        "href", "/video-studio?source=landppt&project=ui-editor")
    expect(page.get_by_role("button", name="分享", exact=True)).to_be_visible()
    assert page.locator(".editor-ant-header").evaluate("n => n.scrollWidth <= n.clientWidth + 1")
    workspace = page.locator(".workspace-native-root > .editor-container")
    assert workspace.evaluate("el => Math.abs(el.getBoundingClientRect().height - innerHeight) <= 1")
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1")
    frame = page.locator("#slideFrame")
    expect(frame).to_be_visible()
    page.wait_for_function("""() => {
        const el = document.querySelector('#slideFrame');
        const r = el.getBoundingClientRect(), p = el.parentNode.getBoundingClientRect();
        return Math.abs(r.width - p.width) < 3 && Math.abs(r.height - p.height) < 3 && r.width > 100;
    }""")
    if width < 1024:
        page.get_by_role("button", name="展开或收起幻灯片列表").click()
    tabs = page.get_by_role("tablist", name="页面内容")
    expect(tabs.get_by_role("tab")).to_have_text(["幻灯片", "目录", "大纲", "多语言讲稿"])
    assert tabs.evaluate("el => [...el.children].every(b => b.offsetTop === el.firstChild.offsetTop && b.scrollWidth <= b.clientWidth + 1)")
    tabs.get_by_role("tab", name="幻灯片").press("ArrowRight")
    expect(tabs.get_by_role("tab", name="目录")).to_have_attribute("aria-selected", "true")
    expect(page.get_by_role("textbox", name="搜索项目文件")).to_have_count(0)
    expect(page.get_by_role("textbox", name="搜索文稿目录")).to_be_visible()
    expect(page.locator(".editor-outline-batch-toggle button")).to_have_count(2)
    assert page.locator(".editor-outline-batch-toggle").evaluate(
        "e => e.scrollWidth <= e.clientWidth && [...e.querySelectorAll('button')].every(b => b.scrollWidth <= b.clientWidth + 1)"
    )
    assert not state["writes"] and not state["errors"]


def test_iframe_wheel_throttle_and_inline_input_guard(ui_page):
    page, load = ui_page
    state = setup(page, load, slide_count=3)
    page.wait_for_function("() => document.getElementById('slideFrame').contentDocument?.body?.textContent")
    page.evaluate("""() => {
      const frame = document.getElementById('slideFrame');
      const doc = frame.contentDocument;
      const input = doc.createElement('textarea');
      doc.body.append(input);
      input.focus();
      window.fireWheel = (node, deltaY, extra = {}) => node.dispatchEvent(new WheelEvent(
        'wheel', {deltaY, bubbles:true, cancelable:true, ...extra}));
      fireWheel(input, 100); fireWheel(doc.body, 100);
      input.remove();
      fireWheel(doc.body, 100, {ctrlKey:true});
      fireWheel(doc.body, 5, {deltaX:10});
    }""")
    assert page.evaluate("currentSlideIndex") == 0
    page.evaluate("""() => {
      const doc = document.getElementById('slideFrame').contentDocument;
      fireWheel(doc.body, 45); fireWheel(doc.body, 70);
      fireWheel(document.getElementById('slideFrameWrapper'), 6);
    }""")
    expect(page.locator(".editor-ant-title")).to_contain_text("第 2 / 3 页")
    expect(page.locator(".slide-thumbnail.selected")).to_have_attribute("data-slide-index", "1")
    page.wait_for_timeout(280)
    page.evaluate("fireWheel(document.getElementById('slideFrame').contentDocument.body, -4)")
    expect(page.locator(".editor-ant-title")).to_contain_text("第 1 / 3 页")
    assert not state["errors"] and not state["writes"]
