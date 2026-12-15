"""Exercise the real editor with isolated, deterministic SSE and batch replies."""
import json
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401
from test_antd_editor_ui import HTML, setup


def history_routes(page):
    sessions = {}

    def handle(route):
        req = route.request
        params = parse_qs(urlsplit(req.url).query)
        body = req.post_data_json if req.method == "POST" else {}
        scope = body.get("scope") or params.get("scope", ["slide"])[0]
        key = scope + "-" + str(body.get("index", params.get("index", ["0"])[0]))
        rows = sessions.setdefault(key, [])
        if req.method == "POST":
            rows.insert(0, dict(id=key + "-" + str(len(rows)), title="新会话"))
        active = params.get("session_id", [rows[0]["id"] if rows else None])[0]
        route.fulfill(json=dict(sessions=rows, active=active, messages=[]))
    page.route("**/slide-edit-agent/*/sessions**", handle)
    return sessions


def respond(route, number):
    payload = route.request.post_data_json
    html = payload["slideContent"].replace("原始演示内容" if number == 1 else "第一版", "第一版" if number == 1 else "第二版")
    proposal = dict(proposalId="p" + str(number), changed=True, htmlContent=html,
                    baseHash="base" if number == 1 else "draft", validation={"valid": True}, slideData={})
    events = [
        {"type": "run_started"}, {"type": "thinking_delta", "text": "private reasoning"},
        {"type": "assistant_message", "text": '<html>never display</html>'},
        {"type": "tool_started", "tool": "set_text", "callId": "test", "toolInput": {"hidden": "raw-json"}},
        {"type": "tool_finished", "tool": "set_text", "callId": "test", "ok": True},
        {"type": "draft_updated", "html": html},
        {"type": "run_finished", "status": "completed", "proposal": proposal,
         "summary": '已调整标题：{"params": "raw-json"}'},
    ]
    route.fulfill(content_type="text/event-stream",
                  body="".join("data: " + json.dumps(event, ensure_ascii=False) + "\n\n" for event in events))


def test_visual_queue_reuses_draft_and_original_hash_with_comparison(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    waiting, saved = [], []
    page.route("**/slide-edit-agent/stream", lambda route: waiting.append(route))

    def apply(route):
        saved.append(route.request.post_data_json)
        route.fulfill(json={"success": True, "htmlContent": saved[-1]["htmlContent"]})

    page.route("**/slide-edit-agent/apply", apply)
    editor = page.get_by_role("region", name="AI 编辑助手", exact=True)
    expect(editor.get_by_text("全部页面", exact=True)).to_be_visible()
    expect(editor.get_by_role("button", name="视觉模式")).to_have_count(0)
    page.route("**/slide-edit-agent/references", lambda route: route.fulfill(json={"name": "课前.txt", "text": "导入正文"}))
    editor.locator('input[aria-label="选择参考资料"]').set_input_files(
        dict(name="课前.txt", mimeType="text/plain", buffer="导入正文".encode()))
    expect(editor.get_by_role("button", name="移除资料 课前.txt")).to_be_visible()
    field = editor.get_by_role("textbox", name="AI 编辑指令")
    field.fill("调整标题")
    with page.expect_request("**/slide-edit-agent/stream"):
        field.press("Enter")
    expect(editor.get_by_text("正在分析当前页布局", exact=True)).to_be_visible()
    assert len(waiting) == 1, (state["errors"], editor.inner_text())
    assert waiting[0].request.post_data_json["slideScreenshot"].startswith("data:image/jpeg;base64,")
    assert waiting[0].request.post_data_json["references"][0]["text"] == "导入正文"
    expect(field).to_be_editable()
    field.fill("再加一句说明")
    field.press("Enter")
    expect(editor.get_by_text("排队中 1", exact=True)).to_be_visible()
    with page.expect_request("**/slide-edit-agent/stream"):
        respond(waiting[0], 1)
    page.wait_for_timeout(120)
    assert len(waiting) == 2
    second = waiting[1].request.post_data_json
    assert "第一版" in second["slideContent"] and second["savedBaseHash"] == "base"
    first = waiting[0].request.post_data_json
    assert second["sessionId"] == first["sessionId"] == first["conversation_id"] == second["conversation_id"]
    assert first["runId"] != second["runId"]
    respond(waiting[1], 2)
    expect(editor.get_by_text("已合并至后续草稿")).to_be_visible()
    expect(editor.get_by_text("✓ 已修改文字")).to_have_count(2)
    assert all(s not in editor.inner_text() for s in ("private reasoning", "raw-json", "never display"))
    assert not saved
    editor.get_by_role("button", name="查看改动").click()
    dialog = page.locator(".editor-ant-dialog")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".editor-compare-frame iframe")).to_have_count(2)
    assert "原始演示内容" in dialog.locator('iframe[title="改动前"]').get_attribute("srcdoc")
    assert "第二版" in dialog.locator('iframe[title="改动后"]').get_attribute("srcdoc")
    assert dialog.locator('iframe[title="改动后"]').get_attribute("sandbox") == ""
    dialog.get_by_role("button", name="滑动卷帘").click()
    slider = dialog.get_by_role("slider", name="滑动对比位置")
    expect(slider).to_be_visible()
    slider.press("ArrowRight")
    expect(slider).to_have_value("51")
    dialog.get_by_role("button", name="保留并保存").click()
    expect(editor.get_by_text("✓ 已应用修改")).to_be_visible()
    assert len(saved) == 1 and saved[0]["expectedBaseHash"] == "base"
    assert "第二版" in page.evaluate("slidesData[0].html_content")
    assert not state["errors"]


def test_session_history_switches_by_scope_and_slide(ui_page):
    page, load = ui_page
    state = setup(page, load)
    def sessions(route):
        req = route.request
        params = parse_qs(urlsplit(req.url).query)
        key = params.get("scope", ["slide"])[0] + params.get("index", ["0"])[0]
        if req.method == "POST":
            return route.fulfill(json=dict(sessions=[dict(id="blank", title="新会话")], active="blank", messages=[]))
        active = params.get("session_id", [key])[0]
        route.fulfill(json=dict(sessions=[dict(id=key, title="上次会话"), dict(id="older", title="第一轮")],
                              active=active, messages=[dict(role="user", content="历史提问 " + active),
                                                     dict(role="assistant", content='已读取参考图{"toolInput":"旧技术明细"}')]))
    page.route("**/slide-edit-agent/*/sessions**", sessions)
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(pages=[], revision="r")))
    page.locator(".slide-thumbnail").nth(1).click()
    expect(page.get_by_text("历史提问 slide1", exact=True)).to_be_visible()
    expect(page.get_by_text("已读取参考图", exact=True)).to_be_visible()
    expect(page.get_by_text("旧技术明细")).to_have_count(0)
    assert page.evaluate("cleanAgentSummary('保留 x<y 的情况，且 z>0')") == "保留 x<y 的情况，且 z>0"
    assert page.evaluate("cleanAgentSummary('已改写&lt;section&gt;源码')") == "已改写"
    page.get_by_role("combobox", name="历史会话").click()
    page.get_by_text("第一轮", exact=True).click()
    expect(page.get_by_text("历史提问 older", exact=True)).to_be_visible()
    expect(page.get_by_text("历史提问 slide1", exact=True)).to_have_count(0)
    page.get_by_role("button", name="新建会话").click()
    expect(page.get_by_text("历史提问 older", exact=True)).to_have_count(0)
    page.get_by_text("已选多页", exact=True).click()
    expect(page.get_by_role("combobox", name="选择要编辑的页面")).to_be_visible()
    expect(page.get_by_text("历史提问 selected1", exact=True)).to_be_visible()
    page.get_by_text("全部页面", exact=True).click()
    expect(page.get_by_role("button", name="全页体检")).to_be_visible()
    expect(page.get_by_text("历史提问 all1", exact=True)).to_be_visible()
    assert not state["errors"]


def test_all_page_review_retry_and_restore_controls(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    page.evaluate("Notify.confirm = async () => true")
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(
        pages=[dict(index=i) for i in range(2)], revision="r" * 64)))
    jobs, calls = [], []

    def start(route):
        body = route.request.post_data_json
        jobs.append(body)
        action = body["action"]
        route.fulfill(json=dict(id=action, action=action, snapshot=123 if action == "repair" else None,
             pages=[dict(index=i, title=f"标题 {i}", status="pending") for i in body["indices"]]))

    def respond_page(route):
        i = int(urlsplit(route.request.url).path.split("/")[-1])
        action = urlsplit(route.request.url).path.split("/")[-3]
        calls.append((action, i))
        assert route.request.post_data_json["screenshot"].startswith("data:image/jpeg")
        if action == "review":
            return route.fulfill(json=dict(index=i, status="done", issues=["内容溢出"], message="发现问题"))
        if i == 1 and calls.count((action, i)) == 1:
            return route.fulfill(json=dict(index=i, status="failed", message="可重试"))
        route.fulfill(json=dict(index=i, status="done", changed=True,
                                html_content=HTML.replace("原始演示内容", f"修复页 {i}")))

    page.route("**/slide-edit-agent/*/batches", start)
    page.route("**/slide-edit-agent/*/batches/*/pages/*", respond_page)
    page.get_by_text("全部页面", exact=True).click()
    page.get_by_role("button", name="全页体检").click()
    expect(page.get_by_role("button", name="修复全部问题")).to_be_visible()
    assert jobs[0]["indices"] == [0, 1] and jobs[0]["action"] == "review"
    page.get_by_role("button", name="修复全部问题").click()
    expect(page.get_by_role("button", name="重试本页")).to_be_visible()
    assert jobs[1]["review_id"] == "review"
    assert jobs[1]["issues"] == {"0": ["内容溢出"], "1": ["内容溢出"]}
    page.get_by_role("button", name="重试本页").click()
    expect(page.get_by_text("批量修复 · 已完成 2/2")).to_be_visible()
    expect(page.get_by_role("button", name="整批回滚")).to_be_visible()
    assert calls.count(("repair", 0)) == 1 and calls.count(("repair", 1)) == 2
    assert "修复页 1" in page.evaluate("slidesData[1].html_content")
    assert not state["errors"]


def test_structure_requires_confirmation_then_refreshes_thumbnails(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(
        pages=[dict(index=i) for i in range(2)], revision="r" * 64)))
    operations = []

    def structure(route):
        operations.append(route.request.post_data_json)
        pages = [dict(page_number=i + 1, title=title, slide_id=f"s{i}", html_content=HTML.replace("原始演示内容", title))
                 for i, title in enumerate(["封面", "实施计划", "课程总结"])]
        route.fulfill(json=dict(message="已新增第 3 页", current=2, pages=pages, outline=dict(slides=pages)))

    page.route("**/slide-edit-agent/*/structure", structure)
    page.get_by_text("全部页面", exact=True).click()
    field = page.get_by_role("textbox", name="AI 编辑指令")
    page.evaluate("Notify.confirm = async () => false")
    field.fill("删除第 1 页")
    field.press("Enter")
    expect(page.get_by_text("已取消，课件未更改")).to_be_visible()
    assert not operations
    page.evaluate("Notify.confirm = async () => true")
    field.fill("新增一页 课程总结")
    field.press("Enter")
    expect(page.get_by_text("已新增第 3 页")).to_be_visible()
    expect(page.locator(".slide-thumbnail")).to_have_count(3)
    expect(page.locator(".editor-ant-title")).to_contain_text("第 3 / 3 页")
    assert len(operations) == 1 and operations[0]["source"] == 2 and operations[0]["title"] == "课程总结"
    assert page.evaluate("slidesData === window.slidesData && projectOutline === window.projectOutline")
    assert page.evaluate("slidesData.every((p, i) => getInitialSlideState(i) === p.html_content)")
    assert page.evaluate("window.slidesData[2].title === '课程总结' && window.projectOutline.slides.length === 3")
    assert not state["errors"], state["errors"]


def test_new_and_restored_chats_use_their_own_conversation_for_provider_requests(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    payloads = []

    def stream(route):
        payloads.append(route.request.post_data_json)
        result = {"type": "run_finished", "status": "completed", "summary": "第%d轮审查已完成" % len(payloads)}
        route.fulfill(content_type="text/event-stream", body="data: " + json.dumps(result, ensure_ascii=False) + "\n\n")

    page.route("**/slide-edit-agent/stream", stream)
    editor = page.get_by_role("region", name="AI 编辑助手", exact=True)
    field = editor.get_by_role("textbox", name="AI 编辑指令")

    def send(message):
        field.fill(message)
        run = len(payloads) + 1
        with page.expect_response("**/slide-edit-agent/stream"):
            field.press("Enter")
        expect(editor.get_by_text("第%d轮审查已完成" % run, exact=True)).to_be_visible()
        assert len(payloads) == run
        assert payloads[-1]["conversation_id"] == payloads[-1]["sessionId"]

    send("检查目录间距")
    with page.expect_response("**/slide-edit-agent/*/sessions"):
        editor.get_by_role("button", name="新建会话").click()
    expect(editor.get_by_text("检查目录间距", exact=True)).to_have_count(0)
    send("检查字体层次")
    assert payloads[0]["sessionId"] != payloads[1]["sessionId"]
    assert "检查目录间距" not in json.dumps(payloads[1]["chatHistory"], ensure_ascii=False)
    editor.get_by_role("combobox", name="历史会话").click()
    # The session response for a new conversation includes both IDs with the default title.
    page.locator(".ant-select-dropdown:visible .ant-select-item-option").last.click()
    expect(editor.get_by_text("检查字体层次", exact=True)).to_have_count(0)
    send("继续检查目录间距")
    assert payloads[2]["sessionId"] == payloads[0]["sessionId"]
    assert len({item["runId"] for item in payloads}) == 3
    assert not state["errors"]


def test_only_the_active_chat_sends_its_documents_and_images(ui_page):
    import base64

    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    editor = page.get_by_role("region", name="AI 编辑助手", exact=True)
    field = editor.get_by_role("textbox", name="AI 编辑指令")
    payloads = []

    def complete(route):
        payloads.append(route.request.post_data_json)
        result = {"type": "run_finished", "status": "completed", "summary": f"已完成第{len(payloads)}轮"}
        route.fulfill(content_type="text/event-stream", body="data: " + json.dumps(result) + "\n\n")

    def send(value):
        field.fill(value)
        number = len(payloads) + 1
        with page.expect_response("**/slide-edit-agent/stream"):
            field.press("Enter")
        expect(editor.get_by_text(f"已完成第{number}轮", exact=True)).to_be_visible()
        return payloads[-1]

    page.route("**/slide-edit-agent/stream", complete)
    page.route("**/api/image/upload", lambda route: route.fulfill(json={"success": True, "image_id": "mine"}))
    page.route("**/api/image/mine/info", lambda route: route.fulfill(json={"success": True, "image_info": {"name": "参考.png"}}))
    page.route("**/slide-edit-agent/references", lambda r: r.fulfill(json={"name": "资料.txt", "text": "只供第一轮参考"}))
    data = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aQukAAAAASUVORK5CYII=")
    page.locator("#aiImageFileInput").set_input_files(dict(name="参考.png", mimeType="image/png", buffer=data))
    editor.locator('input[aria-label="选择参考资料"]').set_input_files(
        dict(name="资料.txt", mimeType="text/plain", buffer="只供第一轮参考".encode()))
    remove = editor.get_by_role("button", name="移除资料 资料.txt")
    preview = page.locator("#aiUploadedImages img")
    expect(remove).to_be_visible()
    expect(preview).to_have_attribute("alt", "参考.png")
    first = send("参考这个例子检查标题")
    assert first["references"][0]["text"] == "只供第一轮参考"
    assert first["images"][0]["url"].startswith("data:image/png;base64,")
    with page.expect_response("**/slide-edit-agent/*/sessions"):
        editor.get_by_role("button", name="新建会话").click()
    expect(remove).to_have_count(0)
    expect(preview).to_have_count(0)
    second = send("单独检查布局")
    assert not second.get("images") and not second.get("references")
    assert first["sessionId"] != second["sessionId"]
    editor.get_by_role("combobox", name="历史会话").click()
    page.locator(".ant-select-dropdown:visible .ant-select-item-option").last.click()
    expect(remove).to_be_visible()
    expect(preview).to_have_attribute("alt", "参考.png")
    page.locator(".slide-thumbnail").nth(1).click()
    expect(remove).to_have_count(0)
    expect(preview).to_have_count(0)
    third = send("新页面")
    assert not third.get("images") and not third.get("references")
    page.locator(".slide-thumbnail").first.click()
    expect(remove).to_be_visible()
    expect(preview).to_have_attribute("alt", "参考.png")
    clear = editor.get_by_role("button", name="移除图片 参考.png")
    assert clear.bounding_box()["width"] >= 24 and clear.bounding_box()["height"] >= 24
    expect(clear).to_have_css("opacity", "1")
    clear.click()
    expect(preview).to_have_count(0)
    expect(page.locator("#imagePreviewOverlay")).not_to_be_visible()
    remove.click()
    last = send("不带附件继续")
    assert last["sessionId"] == first["sessionId"] and not last.get("images") and not last.get("references")
    assert not state["errors"]


def test_delayed_reference_and_upload_stay_on_the_original_page(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    held = {}
    page.route("**/api/image/upload", lambda route: held.update(image=route))
    page.route("**/slide-edit-agent/references", lambda route: held.update(doc=route))
    editor = page.get_by_role("region", name="AI 编辑助手", exact=True)
    with page.expect_request("**/slide-edit-agent/references"):
        editor.locator('input[aria-label="选择参考资料"]').set_input_files(
            dict(name="首屏.txt", mimeType="text/plain", buffer=b"teaching notes"))
    with page.expect_request("**/api/image/upload"):
        page.locator("#aiImageFileInput").set_input_files(
            dict(name="首屏.svg", mimeType="image/svg+xml",
                 buffer=b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"></svg>'))
    page.locator(".slide-thumbnail").nth(1).click()
    expect(editor.get_by_text("本页 · 2", exact=True)).to_be_visible()
    with page.expect_response("**/slide-edit-agent/references"):
        held["doc"].fulfill(json={"name": "首屏.txt", "text": "teaching notes"})
    with page.expect_response("**/api/image/upload"):
        held["image"].fulfill(status=503, json={"success": False, "detail": "离线"})
    expect(editor.get_by_text("提取正文中", exact=True)).to_have_count(0)
    expect(page.locator("#aiUploadedImages img")).to_have_count(0)
    expect(editor.get_by_role("button", name="移除资料 首屏.txt")).to_have_count(0)
    page.locator(".slide-thumbnail").first.click()
    expect(editor.get_by_role("button", name="移除资料 首屏.txt")).to_be_visible()
    expect(page.locator("#aiUploadedImages img")).to_have_attribute("alt", "首屏.svg")
    assert not state["errors"]


def test_svg_and_bmp_are_sent_as_valid_pixels_even_when_gallery_is_offline(ui_page):
    import base64
    from io import BytesIO

    from PIL import Image
    from landppt.services.slide.edit_agent.references import validate_image

    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    uploads, payloads, remote = [], [], []
    page.on("request", lambda req: remote.append(req.url) if "external.invalid" in req.url else None)

    def offline(route):
        uploads.append(route.request.post_data_buffer)
        route.fulfill(status=503, json={"success": False})

    def finish(route):
        payloads.append(route.request.post_data_json)
        data = {"type": "run_finished", "status": "completed", "summary": "已读取两张参考图"}
        route.fulfill(content_type="text/event-stream", body="data: " + json.dumps(data) + "\n\n")

    page.route("**/api/image/upload", offline)
    page.route("**/slide-edit-agent/stream", finish)
    svg = (b'<svg xmlns="http://www.w3.org/2000/svg" width="4000" height="2000">'
           b'<rect width="100%" height="100%" fill="#ff0000"/>'
           b'<image href="https://external.invalid/pixel" width="1" height="1"/></svg>')
    bmp = BytesIO()
    Image.new("RGB", (3, 2), (0, 128, 255)).save(bmp, "BMP")
    page.locator("#aiImageFileInput").set_input_files([
        dict(name="矢量图.svg", mimeType="image/svg+xml", buffer=svg),
        dict(name="教材插图.bmp", mimeType="image/bmp", buffer=bmp.getvalue()),
    ])
    expect(page.locator("#aiUploadedImages img")).to_have_count(2)
    assert len(uploads) == 2 and svg in uploads[0] and bmp.getvalue() in uploads[1]
    field = page.get_by_role("textbox", name="AI 编辑指令")
    field.fill("参考两张图调整标题")
    with page.expect_response("**/slide-edit-agent/stream"):
        field.press("Enter")
    expect(page.get_by_text("已读取两张参考图", exact=True)).to_be_visible()
    images = payloads[0]["images"]
    assert [image["name"] for image in images] == ["矢量图.svg", "教材插图.bmp"]
    for image, size, color in zip(images, [(2048, 1024), (3, 2)], [(255, 0, 0), (0, 128, 255)], strict=True):
        url = validate_image(image["url"])
        assert url.startswith("data:image/png;base64,")
        with Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1]))) as decoded:
            assert decoded.size == size
            assert decoded.convert("RGB").getpixel((1, 1)) == color
    assert not remote and not state["errors"]


def test_unreadable_or_oversized_images_do_not_block_the_next_upload(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    uploads = []

    def save(route):
        uploads.append(route.request.post_data_buffer)
        route.fulfill(json={"success": True, "image_id": "survivor"})

    page.route("**/api/image/upload", save)
    page.route("**/api/image/survivor/info", lambda r: r.fulfill(json={"success": True, "image_info": {"title": "徽标"}}))
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="30" height="30"><circle r="10"/></svg>'
    page.locator("#aiImageFileInput").set_input_files([
        dict(name="损坏.bmp", mimeType="image/bmp", buffer=b"invalid"),
        dict(name="超大.svg", mimeType="image/svg+xml", buffer=svg.replace(b'="30"', b'="30000"')),
        dict(name="徽标.svg", mimeType="image/svg+xml", buffer=svg),
    ])
    expect(page.locator('#aiUploadedImages img[alt="徽标.svg"]')).to_be_visible()
    expect(page.locator("#aiUploadedImages img")).to_have_count(1)
    assert len(uploads) == 1 and svg in uploads[0]
    assert not state["errors"]


def test_gallery_picker_reopen_search_and_late_response_keep_one_selection(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    queries, pending, sent = [], [], []
    first = {"image_id": "poster", "title": "海报 <2026> & 原稿", "filename": "poster.webp"}
    second = {"image_id": "illustration", "title": "示意图", "filename": "chart.png"}

    def gallery(route):
        params = parse_qs(urlsplit(route.request.url).query)
        search = params.get("search", [""])[0]
        queries.append((search, int(params["per_page"][0])))
        if search == "旧":
            pending.append(route)
            return
        if search == "问题":
            route.fulfill(status=503, json={"detail": "服务忙"})
            return
        rows = [second] if search == "新" else [] if search == "无" else [first, second]
        route.fulfill(json={"success": True, "images": rows, "pagination": {
            "current_page": 1, "total_pages": 1, "total_count": len(rows),
        }})

    def complete(route):
        sent.append(route.request.post_data_json)
        result = {"type": "run_finished", "status": "completed", "summary": "已完成素材审查"}
        route.fulfill(content_type="text/event-stream", body="data: " + json.dumps(result) + "\n\n")

    page.route("**/api/image/gallery/list?*", gallery)
    page.route("**/api/image/thumbnail/*", lambda r: r.fulfill(body=b"", status=404))
    page.route("**/api/image/view/*", lambda r: r.fulfill(body=b"", status=404))
    page.route("**/slide-edit-agent/stream", complete)
    for attempt in range(3):
        page.evaluate("showImageLibrary()")
        overlay = page.locator(".editor-ant-dialog:visible")
        expect(overlay.locator("#imageLibraryGrid .image-library-item")).to_have_count(2)
        if attempt < 2:
            page.keyboard.press("Escape")
            expect(overlay).to_have_count(0)

    assert queries == [("", 24)] * 3
    pick = overlay.get_by_role("button", name=first["title"], exact=True)
    expect(pick).to_be_visible()
    pick.focus()
    page.keyboard.press("Space")
    expect(pick).to_have_attribute("aria-pressed", "true")
    search = overlay.get_by_role("textbox", name="搜索图片...")
    with page.expect_request("**/api/image/gallery/list?*"):
        search.fill("旧")
    with page.expect_response("**/api/image/gallery/list?*"):
        search.fill("新")
    expect(overlay.locator(".image-library-item")).to_have_count(1)
    assert len(pending) == 1 and queries[3:] == [("旧", 24), ("新", 24)]
    pending[0].fulfill(json={"success": True, "images": [first]})
    expect(overlay.get_by_role("button", name="示意图", exact=True)).to_be_visible()
    search.fill("无")
    expect(overlay.get_by_text("没有匹配的图片", exact=True)).to_be_visible()
    expect(overlay.locator(".image-library-item:visible")).to_have_count(0)
    search.fill("问题")
    expect(overlay.get_by_text("图床暂时不可用，请重试", exact=True)).to_be_visible()
    search.fill("")
    expect(pick).to_have_attribute("aria-pressed", "true")
    expect(overlay.locator("#imageLibraryEmpty")).to_be_hidden()
    overlay.get_by_role("button", name="确认选择 (1)", exact=True).click()
    expect(overlay).to_have_count(0)
    expect(page.locator("#aiUploadedImages img")).to_have_attribute("alt", first["title"])
    field = page.get_by_role("textbox", name="AI 编辑指令")
    field.fill("检查这张海报")
    with page.expect_response("**/slide-edit-agent/stream"):
        field.press("Enter")
    assert sent[0]["images"][0]["url"] == "/api/image/view/poster"
    assert sent[0]["images"][0]["name"] == first["title"]
    assert not state["errors"]


def test_gallery_picker_limits_references_and_converts_owned_vector(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    rows = [dict(image_id=f"ref-{i}", title=f"插画 {i}", filename=f"sample-{i}.svg" if not i else f"sample-{i}.webp")
            for i in range(11)]
    page.route("**/api/image/gallery/list?*", lambda r: r.fulfill(json={"success": True, "images": rows}))
    requests = []

    def read(route):
        requests.append(route.request.url)
        route.fulfill(content_type="image/svg+xml",
                      body='<svg xmlns="http://www.w3.org/2000/svg" width="5" height="4"><circle r="3"/></svg>')

    page.route("**/api/image/download/*", read)
    page.evaluate("showImageLibrary()")
    overlay = page.locator(".editor-ant-dialog:visible")
    for row in rows:
        overlay.get_by_role("button", name=row["title"], exact=True).click()
    expect(overlay.get_by_role("button", name="插画 10", exact=True)).to_have_attribute("aria-pressed", "false")
    overlay.get_by_role("button", name="确认选择 (10)", exact=True).click()
    expect(page.locator("#aiUploadedImages img")).to_have_count(10)
    prepared = page.evaluate("getAllUploadedImages()")
    assert prepared[0]["url"].startswith("data:image/png;base64,")
    assert prepared[-1]["url"] == "/api/image/view/ref-9"
    assert len(requests) == 1 and requests[0].endswith("/api/image/download/ref-0")
    assert not state["errors"]


def test_gallery_picker_keeps_checks_across_pages_and_retries_on_a_small_phone(ui_page):
    page, load = ui_page
    page.set_viewport_size({"width": 320, "height": 568})
    state = setup(page, load)
    history_routes(page)
    reads = []

    def serve(route):
        query = parse_qs(urlsplit(route.request.url).query)
        number = int(query["page"][0])
        reads.append(number)
        if reads == [1, 2]:
            return route.fulfill(status=503, json={"detail": "稍后再试"})
        rows = [dict(image_id=str(n), title=f"第 {n} 张课件插图", filename=f"figure-{n}.webp")
                for n in (range(1, 25) if number == 1 else [25])]
        route.fulfill(json={"success": True, "images": rows,
                            "pagination": {"current_page": number, "total_pages": 2, "total_count": 25}})

    page.route("**/api/image/gallery/list?*", serve)
    page.evaluate("showImageLibrary()")
    dialog = page.locator(".editor-ant-dialog:visible")
    first = dialog.get_by_role("button", name="第 1 张课件插图", exact=True)
    first.click()
    dialog.get_by_role("button", name="下一页", exact=True).click()
    expect(dialog.get_by_text("图床暂时不可用，请重试", exact=True)).to_be_visible()
    dialog.get_by_role("button", name="重试", exact=True).click()
    last = dialog.get_by_role("button", name="第 25 张课件插图", exact=True)
    last.click()
    expect(dialog.get_by_role("button", name="下一页", exact=True)).to_be_disabled()
    dialog.get_by_role("button", name="上一页", exact=True).click()
    expect(first).to_have_attribute("aria-pressed", "true")
    expect(dialog.get_by_role("button", name="上一页", exact=True)).to_be_disabled()
    assert reads == [1, 2, 2, 1]
    assert dialog.locator(".image-library-content").evaluate("e => e.scrollWidth <= e.clientWidth + 1")
    dialog.get_by_role("button", name="确认选择 (2)", exact=True).click()
    expect(page.locator("#aiUploadedImages img")).to_have_count(2)
    assert page.evaluate("getAllUploadedImages().map(i => i.url)") == ["/api/image/view/1", "/api/image/view/25"]
    assert not state["errors"]


def test_unsent_instructions_follow_their_slide_scope_and_session(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    page.route("**/slide-edit-agent/*/deck**", lambda route: route.fulfill(json={"pages": [], "revision": "r"}))
    panel = page.get_by_role("region", name="AI 编辑助手", exact=True)
    field = panel.get_by_role("textbox", name="AI 编辑指令")
    new_chat = panel.get_by_role("button", name="新建会话")
    with page.expect_response("**/slide-edit-agent/*/sessions"):
        new_chat.click()
    field.fill("只改封面标题，先不要发送")
    page.locator(".slide-thumbnail").nth(1).click()
    expect(field).to_have_value("")
    field.fill("只改第二页正文")
    panel.get_by_text("全部页面", exact=True).click()
    expect(field).to_have_value("")
    field.fill("全套统一字体")
    panel.get_by_text("当前页", exact=True).click()
    expect(field).to_have_value("只改第二页正文")
    page.locator(".slide-thumbnail").first.click()
    expect(field).to_have_value("只改封面标题，先不要发送")
    with page.expect_response("**/slide-edit-agent/*/sessions"):
        new_chat.click()
    expect(field).to_have_value("")
    field.fill("新会话独立指令")
    panel.get_by_role("combobox", name="历史会话").click()
    page.locator(".ant-select-dropdown:visible .ant-select-item-option").last.click()
    expect(field).to_have_value("只改封面标题，先不要发送")
    panel.get_by_text("全部页面", exact=True).click()
    expect(field).to_have_value("全套统一字体")
    assert not state["errors"]


def test_ime_confirmation_and_shift_enter_do_not_submit_a_paid_turn(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    turns = []

    def finish(route):
        turns.append(route.request.post_data_json)
        result = {"type": "run_finished", "status": "completed", "summary": "指令已执行"}
        route.fulfill(content_type="text/event-stream", body="data: " + json.dumps(result) + "\n\n")

    page.route("**/slide-edit-agent/stream", finish)
    field = page.get_by_role("textbox", name="AI 编辑指令")
    field.fill("稿件")
    for composing in [{"isComposing": True}, {"keyCode": 229}]:
        assert field.evaluate(
            """(e, flags) => e.dispatchEvent(new KeyboardEvent('keydown',
               {key:'Enter', code:'Enter', ...flags, bubbles:true, cancelable:true}))""", composing,
        )
        expect(field).to_have_value("稿件")
    field.press("End")
    field.press("Shift+Enter")
    field.press_sequentially("abc")
    expect(field).to_have_value("稿件\nabc")
    assert not turns
    with page.expect_response("**/slide-edit-agent/stream"):
        field.press("Enter")
    expect(page.get_by_text("指令已执行", exact=True)).to_be_visible()
    assert [turn["userRequest"] for turn in turns] == ["稿件\nabc"]
    expect(field).to_have_value("")
    page.locator(".slide-thumbnail").nth(1).click()
    page.locator(".slide-thumbnail").first.click()
    expect(field).to_have_value("")
    assert not state["errors"]


def test_restored_inflight_batch_recovers_after_network_error_without_resubmitting(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)["all-0"] = [dict(id="current", title="上次批量编辑")]
    page.evaluate("slidesData[0].slide_id = 'same-slide'")
    job = dict(id="resume", action="edit", snapshot=12, pages=[
        dict(index=0, title="封面", status="running", started=page.evaluate("Date.now() / 1000")),
        dict(index=1, title="第二页", status="pending")])
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(batch=job)))
    requests = []

    def poll(route):
        req = route.request
        requests.append((req.method, parse_qs(urlsplit(req.url).query)))
        if len(requests) == 1:
            return route.fulfill(status=503, json={"detail": "短暂断线"})
        job["pages"][0].update(status="done", changed=True, slide_id="same-slide",
            html_content=HTML.replace("原始演示内容", "恢复后的页面"))
        route.fulfill(json=job)

    page.route("**/slide-edit-agent/*/batches/resume**", poll)
    page.get_by_text("全部页面", exact=True).click()
    expect(page.get_by_text("处理中…", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="继续未处理页")).to_have_count(0)
    expect(page.get_by_text("批量编辑 · 已完成 1/2")).to_be_visible(timeout=10000)
    expect(page.get_by_role("button", name="继续未处理页")).to_be_visible()
    expect(page.get_by_role("button", name="整批回滚")).to_be_visible()
    assert "恢复后的页面" in page.evaluate("slidesData[0].html_content")
    assert requests == [("GET", {"watch": ["0"]})] * 2
    assert not state["errors"]


def test_restored_progress_does_not_overwrite_a_newer_local_edit(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)["all-0"] = [dict(id="current", title="上次批量编辑")]
    page.evaluate("slidesData[0].slide_id = 'slide-0'")
    job = dict(id="resume", action="edit", snapshot=12, pages=[
        dict(index=0, title="封面", status="running", started=page.evaluate("Date.now() / 1000"))])
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(batch=job)))
    held = []
    page.route("**/slide-edit-agent/*/batches/resume**", lambda r: held.append(r))
    with page.expect_request("**/slide-edit-agent/*/batches/resume**", timeout=5000):
        page.get_by_text("全部页面", exact=True).click()
    page.wait_for_timeout(60)
    page.evaluate("slidesData[0].html_content = '正在编辑的内容'")
    job["pages"][0].update(status="done", changed=True, slide_id="slide-0", html_content="之前的结果")
    held[0].fulfill(json=job)
    expect(page.get_by_text("批量编辑 · 已完成 1/1")).to_be_visible()
    assert page.evaluate("slidesData[0].html_content") == "正在编辑的内容"
    expect(page.get_by_text("已保留当前编辑，请核对最新版本", exact=False)).to_be_visible()
    assert not state["errors"]


def test_lost_batch_write_response_reconciles_without_second_edit_or_charge(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    page.evaluate("Notify.confirm = async () => true")
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(
        pages=[dict(index=0)], revision="r" * 64)))
    job = dict(id="lost", action="edit", snapshot=44, pages=[dict(index=0, title="封面", status="pending")])
    page.route("**/slide-edit-agent/*/batches", lambda r: r.fulfill(json=job))
    calls = []

    def handle(route):
        calls.append(route.request.method)
        if route.request.method == "POST":
            job["pages"][0].update(status="done", changed=True, slide_id="index:0",
                html_content=HTML.replace("原始演示内容", "仅保存一次"))
            return route.abort()
        route.fulfill(json=job)

    page.route("**/slide-edit-agent/*/batches/lost**", handle)
    page.get_by_text("全部页面", exact=True).click()
    field = page.get_by_role("textbox", name="AI 编辑指令")
    field.fill("调整标题")
    field.press("Enter")
    expect(page.get_by_text("批量编辑 · 已完成 1/1")).to_be_visible(timeout=7000)
    expect(page.get_by_role("button", name="整批回滚")).to_be_visible()
    expect(page.get_by_role("button", name="重试本页")).to_have_count(0)
    assert "仅保存一次" in page.evaluate("slidesData[0].html_content")
    assert calls == ["POST", "GET"] and not state["errors"]


def test_late_progress_from_parked_chat_waits_and_rechecks_rollback_when_reopened(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)["all-0"] = [dict(id="current", title="上次批量编辑")]
    job = dict(id="parked", action="edit", snapshot=12, pages=[
        dict(index=0, title="封面", status="running", started=page.evaluate("Date.now() / 1000"))])
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(batch=job)))
    held = []
    page.route("**/slide-edit-agent/*/batches/parked**", lambda r: held.append(r))
    with page.expect_request("**/slide-edit-agent/*/batches/parked**", timeout=5000):
        page.get_by_text("全部页面", exact=True).click()
    page.get_by_text("当前页", exact=True).click()
    job["pages"][0].update(status="done", changed=True, slide_id="index:0", html_content="迟到的结果")
    held[0].fulfill(json=job)
    page.wait_for_timeout(120)
    assert "原始演示内容" in page.evaluate("slidesData[0].html_content")
    with page.expect_request("**/slide-edit-agent/*/batches/parked**", timeout=5000):
        page.get_by_text("全部页面", exact=True).click()
    page.wait_for_timeout(60)
    held[1].fulfill(json={**job, "rolled_back": True})
    expect(page.get_by_text("此批次已回滚")).to_be_visible()
    assert "原始演示内容" in page.evaluate("slidesData[0].html_content")
    assert len(held) == 2 and not state["errors"]


def test_restored_pending_page_waits_for_original_files_and_sends_reselected_content(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)["all-0"] = [dict(id="current", title="附带教案")]
    job = dict(id="files", action="review", attachments=["教案.txt"], pages=[
        dict(index=0, title="封面", status="pending")])
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(batch=job)))
    page.route("**/slide-edit-agent/references", lambda r: r.fulfill(json=dict(name="教案.txt", text="新的课堂内容")))
    sent = []

    def run_page(route):
        sent.append(route.request.post_data_json)
        route.fulfill(json=dict(index=0, status="done", issues=[], message="未发现问题"))

    page.route("**/slide-edit-agent/*/batches/files/pages/0", run_page)
    page.get_by_text("全部页面", exact=True).click()
    action = page.get_by_role("button", name="继续未处理页")
    expect(action).to_be_visible()
    action.click()
    expect(page.get_by_text("请重新挂载原附件：教案.txt", exact=True).first).to_be_visible()
    assert not sent
    page.locator('input[aria-label="选择参考资料"]').set_input_files(
        dict(name="教案.txt", mimeType="text/plain", buffer="新的课堂内容".encode()))
    expect(page.get_by_role("button", name="移除资料 教案.txt")).to_be_visible()
    action.click()
    expect(page.get_by_text("页面体检 · 已完成 1/1")).to_be_visible()
    assert len(sent) == 1 and sent[0]["references"] == [dict(name="教案.txt", text="新的课堂内容")]
    assert not state["errors"]


def test_reorder_keeps_unsent_slide_draft_and_resets_baselines_by_page_identity(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    page.evaluate("""() => {
        Notify.confirm = async () => true;
        slidesData.forEach((p, i) => {p.slide_id = 's' + i});
    }""")
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(
        pages=[dict(index=i, id=f"s{i}") for i in range(2)], revision="r" * 64)))
    pages = [dict(page_number=index + 1, title=title, slide_id=f"s{1-index}",
                  html_content=HTML.replace("原始演示内容", title))
             for index, title in enumerate(["实施计划", "封面"])]
    page.route("**/slide-edit-agent/*/structure", lambda r: r.fulfill(json=dict(
        message="已将第 2 页移到第 1 页", current=0, pages=pages, outline=dict(slides=pages))))
    page.locator(".slide-thumbnail").nth(1).click()
    field = page.get_by_role("textbox", name="AI 编辑指令")
    field.fill("第二张的未发草稿")
    page.get_by_text("全部页面", exact=True).click()
    field.fill("将第 2 页移到第 1 页")
    field.press("Enter")
    expect(page.get_by_text("已将第 2 页移到第 1 页", exact=True)).to_be_visible()
    page.get_by_text("当前页", exact=True).click()
    expect(field).to_have_value("第二张的未发草稿")
    assert page.evaluate("window.slidesData[0].slide_id") == "s1"
    assert "实施计划" in page.evaluate("getInitialSlideState(0)")
    assert "封面" in page.evaluate("getInitialSlideState(1)")
    page.locator(".slide-thumbnail").nth(1).click()
    expect(field).to_have_value("")
    assert not state["errors"]


def test_external_reorder_blocks_stale_page_numbers_before_destructive_confirmation(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    page.evaluate("""() => {
        window.confirmations = 0;
        Notify.confirm = async () => { window.confirmations++; return true };
        slidesData.forEach((p, i) => {p.slide_id = 's' + i});
    }""")
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(
        pages=[dict(index=i, id=f"s{1-i}") for i in range(2)], revision="r" * 64)))
    attempted = []
    page.route("**/slide-edit-agent/*/structure", lambda r: (
        attempted.append(r.request.method), r.fulfill(status=409, json={"detail": "已发送过期操作"})))
    page.get_by_text("全部页面", exact=True).click()
    field = page.get_by_role("textbox", name="AI 编辑指令")
    field.fill("删除第 1 页")
    field.press("Enter")
    expect(page.get_by_text("课件页序已变化，请刷新后重试", exact=True)).to_be_visible()
    assert page.evaluate("window.confirmations") == 0
    assert not attempted and not state["errors"]


def test_selected_scope_never_edits_a_replacement_page_at_the_previous_index(ui_page):
    page, load = ui_page
    state = setup(page, load)
    history_routes(page)
    page.evaluate("""() => {
        window.confirmations = 0;
        Notify.confirm = async () => { window.confirmations++; return true };
        slidesData.forEach((p, i) => {p.slide_id = 's' + i});
    }""")
    page.route("**/slide-edit-agent/*/deck**", lambda r: r.fulfill(json=dict(
        pages=[dict(index=0, id="replacement"), dict(index=1, id="s1")], revision="r" * 64)))
    attempts = []
    page.route("**/slide-edit-agent/*/batches", lambda r: (
        attempts.append(r.request.method), r.fulfill(status=409, json={"detail": "过期请求"})))
    page.get_by_text("已选多页", exact=True).click()
    page.get_by_role("combobox", name="选择要编辑的页面").click()
    # The active thumbnail is already selected. Add the second page from the dropdown.
    page.locator(".ant-select-dropdown:visible .ant-select-item-option").filter(has_text="第 2 页 实施计划").click()
    page.keyboard.press("Escape")
    field = page.get_by_role("textbox", name="AI 编辑指令")
    field.fill("重写所选页面标题")
    assert page.evaluate("editorSelectedPages") == [0, 1]
    field.press("Enter")
    expect(page.get_by_text("课件页序已变化，请刷新后重试", exact=True)).to_be_visible()
    assert page.evaluate("window.confirmations") == 0
    assert not state["errors"] and not attempts
