"""Proofreading uses the real editor bundle and isolated, deterministic page data."""
import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401


@pytest.mark.parametrize("width,height", [(1440, 900), (1024, 768), (390, 844), (320, 568)])
def test_mixed_studio_preserves_page_identity_and_layout(ui_page, width, height):
    page, load = ui_page
    page.set_viewport_size({"width": width, "height": height})
    base = "/api/courseware/projects/ui-test"
    slides = [dict(id="first", index=0, title="引言", script="开头", kind="vector", digest="first"),
              dict(id="second", index=1, title="第 2 章 细胞的结构与功能", script="第二稿", kind="image", digest="second")]
    writes, errors = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def respond(route):
        req = route.request
        pathname = urlsplit(req.url).path
        if req.method == "PATCH":
            writes.append((pathname, req.post_data_json))
            return route.fulfill(json={"version": len(writes) + 1})
        if pathname == base:
            return route.fulfill(json={"project_id": "ui-test", "title": "示例项目", "version": len(writes) + 1,
                                       "slides": slides})
        sid = pathname.split("/")[-1]
        markup = ('<html><body style="margin:0;background:#e9f4fc;width:1280px;height:720px">'
                  '<h1 style="font:60px sans-serif;position:absolute;left:128px;top:90px">细胞的结枸</h1>'
                  '<script>parent.document.title="untrusted"</script></body></html>')
        route.fulfill(json={"html": markup, "version": len(writes) + 1, "digest": sid,
                            "reference": "细胞的结构", "history": [], "regions": [
                                dict(x=.1, y=.18, w=.3, h=.12, confidence=.74,
                                     text="细胞的结枸", suggestion="细胞的结构")]})

    page.route("**/api/courseware/projects/**", respond)
    load("pages/project/courseware_studio.html", path="/projects/ui-test/edit?slide=second")
    expect(page.get_by_role("textbox", name="本页讲稿")).to_have_value("第二稿")
    assert page.title() != "untrusted"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    frame = page.locator(".cw-canvas").bounding_box()
    assert frame and frame["width"] > 250 and abs(frame["width"] / frame["height"] - 16 / 9) < .02
    page.get_by_role("button", name="定位 细胞的结枸").click()
    page.get_by_role("button", name="采用原文 · 细胞的结构").click()
    expect(page.get_by_role("textbox", name="校对文字")).to_have_value("细胞的结构")
    page.get_by_role("button", name="应用校对").click()
    expect(page.get_by_text("编辑课件 · v2", exact=True)).to_be_visible()
    assert writes[0][0] == base + "/slides/second"
    assert writes[0][1]["layer"]["text"] == "细胞的结构"
    assert writes[0][1]["layer"]["rect"] == dict(x=.1, y=.18, w=.3, h=.12)
    page.get_by_role("button", name="第 1 页 引言").click()
    expect(page.get_by_role("textbox", name="本页讲稿")).to_have_value("开头")
    assert "slide=first" in page.url
    assert not errors

@pytest.mark.parametrize("width,height", [(1440, 900), (1280, 720), (390, 844), (844, 390)])
def test_embedded_design_and_export_keep_the_selected_page(ui_page, width, height):
    from urllib.parse import parse_qs
    from test_app_ui import ROOT, template_environment

    page, load = ui_page
    page.set_viewport_size({"width": width, "height": height})
    errors, writes, tools = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    pages = [dict(slide_id=sid, title=name, page_number=i + 1, render_mode="html",
                  html_content=f'<html><body style="margin:0;width:1280px;height:720px">{name}</body></html>')
             for i, (sid, name) in enumerate([("first", "引言"), ("second", "应用")])]
    project = dict(project_id="ui-test", title="示例项目", topic="示例", scenario="general", status="completed", slides_data=pages,
                   project_metadata={}, outline=dict(slides=[dict(title=p["title"]) for p in pages]))
    slides = [dict(id=p["slide_id"], title=p["title"], index=i, script=p["title"], kind="vector", digest=p["slide_id"])
              for i, p in enumerate(pages)]
    template = template_environment(ROOT / "src/landppt/web/templates").get_template("pages/project/project_slides_editor.html")

    def host(route):
        query = parse_qs(urlsplit(route.request.url).query)
        tools.append(query)
        route.fulfill(content_type="text/html", body=template.render(
            project=project, user=dict(username="ui-test", is_admin=False), native_tool=query["tool"][0],
            has_speech_scripts=False, narration_languages=[], enable_auto_layout_repair=False,
            narration_video_tools_enabled=False))

    def api(route):
        path = urlsplit(route.request.url).path
        if route.request.method != "GET":
            writes.append(path)
        if path.endswith("/courseware/projects/ui-test"):
            return route.fulfill(json=dict(slides=slides, version=1, title="示例项目"))
        if "/courseware/projects/ui-test/slides/" in path:
            sid = path.split("/")[-1]
            return route.fulfill(json=dict(html=pages[int(sid == "second")]["html_content"], version=1,
                                           digest=sid, reference="", regions=[], history=[]))
        if path.endswith("/template-package"):
            return route.fulfill(status=404, json=dict(detail="没有模板包"))
        route.fulfill(json=dict(success=True, status="success", project=project, scripts=[], images=[],
                                notifications=[], unread_count=0, enabled=False, templates=[], template=None, run=None))

    page.route("**/projects/ui-test/page-tools?*", host)
    page.route("**/api/**", api)
    load("pages/project/courseware_studio.html", path="/projects/ui-test/edit?slide=second", project=project)
    script = page.get_by_role("textbox", name="本页讲稿")
    expect(script).to_have_value("应用")
    page.get_by_role("button", name="更多课件操作").click()
    expect(page.get_by_role("menuitem", name="课件大纲")).to_have_count(0)
    page.keyboard.press("Escape")
    script.fill("暂存")
    page.get_by_role("button", name="页面设计").click()
    expect(page.locator(".cw-native-dialog")).to_have_count(0)
    script.fill("应用")
    for label, tool in [("页面设计", "design"), ("导出", "export")]:
        page.get_by_role("button", name=label, exact=True).click()
        dialog = page.locator(".cw-native-dialog")
        frame = dialog.frame_locator("iframe")
        if tool == "design":
            expect(frame.get_by_role("button", name="保存", exact=True)).to_be_visible()
            expect(frame.locator("#slideFrame")).to_have_attribute("srcdoc", re.compile("应用"))
            expect(frame.locator("html")).to_have_attribute("data-slide", "second")
            expect(frame.locator(".project-stages")).to_have_count(0)
        else:
            expect(frame.get_by_role("region", name="导出格式")).to_be_visible()
            expect(frame.get_by_role("button", name="图片形式 PPTX")).to_be_enabled()
            expect(frame.get_by_role("button", name="导出 PDF")).to_be_enabled()
            expect(frame.get_by_role("button", name="保存", exact=True)).not_to_be_visible()
        assert tools[-1] == {"slide": ["second"], "tool": [tool]}
        assert frame.locator("html").evaluate("e => e.scrollWidth <= e.clientWidth + 1")
        assert dialog.locator(".ant-modal-body").evaluate("node => node.scrollHeight <= node.clientHeight + 1")
        frame_box = dialog.locator("iframe").bounding_box()
        assert frame_box["y"] > 0 and frame_box["y"] + frame_box["height"] <= height + 1
        dialog.locator(".ant-modal-close").click()
        expect(dialog).to_have_count(0)
        expect(script).to_have_value("应用")
        assert page.url.endswith("/edit?slide=second")
    assert not writes and not errors
