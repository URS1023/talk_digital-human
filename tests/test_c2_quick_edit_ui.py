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
    # A double-click must not schedule the old drag debounce while the user is thinking.
    page.wait_for_timeout(380)
    assert not writes and page.evaluate("saveQuickEditTimeout === null")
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
               ["quick-edit-", "resize-handle", "direct-editing", "contenteditable", "image-selection-styles",
                "image-selectable", "position: relative"])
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


def test_quick_edit_selection_is_transient_and_actual_drag_is_saved(ui_page, monkeypatch):
    page, load = ui_page
    monkeypatch.setattr(editor, "HTML", """<html><head><style>.pin{position:absolute;left:84px;top:290px}</style></head>
        <body style="width:1280px;height:720px;margin:0;padding:60px">
        <h2 style="font-size:38px">课程标题</h2>
        <div class="pin" style="width:220px;height:100px;background:teal">保留定位</div>
        <img width="100" height="100" data-image-index="author" alt="封面图"
          style="cursor:zoom-in;outline:3px solid red;box-shadow:2px 3px 4px black;transform:rotate(4deg)"
          src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==">
        </body></html>""")
    state = editor.setup(page, load)
    page.get_by_role("button", name="快速编辑", exact=True).click()
    frame = page.frame_locator("#slideFrame")
    title = frame.locator("h2")
    picture = frame.locator("img")
    pin = frame.locator(".pin")
    expect(title).to_have_class(re.compile("quick-edit-highlight"))
    expect(picture).to_have_class(re.compile("image-selectable"))
    original_image_style = picture.get_attribute("style")
    picture.hover()
    pin.click()
    expect(pin).to_have_css("position", "absolute")
    expect(pin).to_have_css("left", "84px")
    title.click()
    title.click()
    page.wait_for_timeout(380)
    assert not state["writes"]
    clean = page.evaluate("getCleanSlideHtmlForQuickEdit()")
    assert '<h2 style="font-size:38px">课程标题</h2>' in clean
    assert 'class="pin" style="width:220px;height:100px;background:teal"' in clean
    assert 'data-image-index="author"' in clean and original_image_style in clean
    assert not any(marker in clean for marker in ("quick-edit-", "resize-handle", "image-selectable",
                                                  "image-selection-styles", "data-image-selectable"))
    box = title.bounding_box()
    x, y = box["x"] + 35, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 38, y + 20, steps=5)
    with page.expect_request("**/slides/0/save") as persisted:
        page.mouse.up()
    updated = persisted.value.post_data_json["html_content"]
    assert "position: relative" in updated and "left:" in updated and "top:" in updated
    assert original_image_style in updated
    assert "quick-edit-" not in updated and "resize-handle" not in updated
    page.get_by_role("button", name="退出快速编辑", exact=True).click()
    expect(picture).not_to_have_class(re.compile("image-selectable"))
    assert picture.get_attribute("style") == original_image_style
    assert len(state["writes"]) == 1 and not state["errors"]


def test_reorder_waits_for_inline_save_and_stops_if_it_failed(ui_page):
    from test_c2_conversation_ui import history_routes

    page, load = ui_page
    state = editor.setup(page, load)
    history_routes(page)
    page.evaluate("""() => {
        window.confirmations = [];
        Notify.confirm = async question => { window.confirmations.push(question); return false; };
    }""")
    writes, reads = [], []

    def deck(route):
        reads.append(route.request.method)
        route.fulfill(json=dict(pages=[dict(index=i) for i in range(2)], revision="r" * 64))

    page.route("**/slide-edit-agent/*/deck**", deck)
    page.route("**/slides/0/save", lambda route: writes.append(route))
    page.get_by_role("button", name="快速编辑", exact=True).click()
    heading = page.frame_locator("#slideFrame").locator("h1")
    expect(heading).to_have_class(re.compile("quick-edit-highlight"))
    heading.dblclick()
    heading.fill("改完标题立刻调序")
    with page.expect_request("**/slides/0/save"):
        page.get_by_role("button", name="退出快速编辑", exact=True).click()
    page.get_by_text("全部页面", exact=True).click()
    field = page.get_by_role("textbox", name="AI 编辑指令")
    field.fill("将第 1 页移到第 2 页")
    field.press("Enter")
    expect(page.locator("#aiChatMessages").get_by_text("将第 1 页移到第 2 页", exact=True)).to_be_visible()
    page.wait_for_timeout(200)
    assert not reads and not page.evaluate("window.confirmations")
    assert "改完标题立刻调序" in writes[0].request.post_data_json["html_content"]
    writes[0].fulfill(status=503, json={"detail": "保存服务暂不可用"})
    expect(page.get_by_text("快速编辑尚未保存，请先保存第 1 页再试", exact=True)).to_be_visible()
    assert not reads and not page.evaluate("window.confirmations")
    with page.expect_request("**/slides/0/save"):
        page.get_by_role("button", name="保存", exact=True).first.click()
    page.wait_for_timeout(50)
    assert "改完标题立刻调序" in writes[1].request.post_data_json["html_content"]
    writes[1].fulfill(json={"success": True})
    expect(page.get_by_role("button", name="保存", exact=True).first).to_be_enabled()
    field.fill("将第 1 页移到第 2 页")
    field.press("Enter")
    expect(page.get_by_text("已取消，课件未更改", exact=True)).to_be_visible()
    assert len(page.evaluate("window.confirmations")) == 1 and reads == ["GET"]
    assert len(writes) == 2 and not state["errors"]
