"""Exercise real cross-frame pointer and keyboard events on one card."""
import re
from playwright.sync_api import expect
import test_antd_editor_ui as editor
from test_app_ui import browser, ui_page  # noqa: F401


def test_switch_text_without_exiting_or_replacing_newer_writes(ui_page, monkeypatch):
    page, load = ui_page
    monkeypatch.setattr(editor, "HTML", """<html><body style="width:1280px;height:720px;margin:0">
        <section style="padding:80px;display:grid;font-size:36px">
        <h2 style="background-color:#eeeeee">课程标题</h2>
        <p>第一个要点</p><p>第二个要点</p></section></body></html>""")
    state = editor.setup(page, load)
    writes = []
    page.route("**/slides/0/save", lambda route: writes.append(route))
    page.get_by_role("button", name="快速编辑", exact=True).click()
    frame = page.frame_locator("#slideFrame")
    title = frame.locator("h2")
    first, second = frame.locator("p").nth(0), frame.locator("p").nth(1)
    expect(title).to_have_class(re.compile("quick-edit-highlight"))
    title.dblclick()
    expect(title).to_be_editable()
    title.fill("修改后的标题")
    title.click()
    expect(title).to_be_focused()
    assert not writes
    first.click()
    expect(first).to_be_focused()
    expect(first).to_be_editable()
    first.fill("修改后的要点")
    second.click()
    expect(second).to_be_focused()
    page.wait_for_timeout(180)
    assert page.evaluate("quickEditMode && currentInlineEditor.element === document.getElementById('slideFrame').contentDocument.activeElement")
    assert len(writes) == 1
    writes[0].fulfill(json={"success": True, "canvas_digest": "saved-one"})
    for _ in range(40):
        if len(writes) > 1:
            break
        page.wait_for_timeout(50)
    assert len(writes) == 2
    saved = writes[1].request.post_data_json
    assert saved["slide_data"]["canvas_digest"] == "saved-one"
    assert "修改后的标题" in saved["html_content"] and "修改后的要点" in saved["html_content"]
    assert "background-color" in saved["html_content"]
    assert all(token not in saved["html_content"] for token in
               ["quick-edit-", "resize-handle", "direct-editing", "contenteditable"])
    writes[1].fulfill(json={"success": True})
    second.fill("取消本次修改")
    second.press("Escape")
    expect(second).to_have_text("第二个要点")
    assert page.evaluate("!quickEditMode && !currentInlineEditor")
    assert not state["errors"]


def test_explicit_exit_from_canvas_or_toolbar(ui_page):
    page, load = ui_page
    state = editor.setup(page, load)
    frame = page.frame_locator("#slideFrame")
    for exit_by in ("canvas", "toolbar"):
        page.get_by_role("button", name="快速编辑", exact=True).click()
        heading = frame.locator("h1")
        expect(heading).to_have_class(re.compile("quick-edit-highlight"))
        heading.dblclick()
        expect(heading).to_be_editable()
        if exit_by == "canvas":
            frame.locator("body").click(position={"x": 300, "y": 390})
        else:
            page.get_by_role("button", name="退出快速编辑", exact=True).click()
        assert page.evaluate("!quickEditMode && !currentInlineEditor")
    assert not state["errors"]
