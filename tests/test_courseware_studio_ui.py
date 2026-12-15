"""Proofreading uses the real editor bundle and isolated, deterministic page data."""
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
    load("pages/project/courseware_studio.html", path="/projects/ui-test/edit?workspace=studio&slide=second")
    expect(page.get_by_role("textbox", name="本页讲稿")).to_have_value("第二稿")
    assert page.title() != "untrusted"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    frame = page.locator(".cw-canvas").bounding_box()
    assert frame and frame["width"] > 250 and abs(frame["width"] / frame["height"] - 16 / 9) < .02
    page.get_by_role("button", name="定位 细胞的结枸").click()
    page.get_by_role("button", name="采用原文 · 细胞的结构").click()
    expect(page.get_by_role("textbox", name="校对文字")).to_have_value("细胞的结构")
    page.get_by_role("button", name="应用校对").click()
    expect(page.get_by_text("精修与混排 · v2", exact=True)).to_be_visible()
    assert writes[0][0] == base + "/slides/second"
    assert writes[0][1]["layer"]["text"] == "细胞的结构"
    assert writes[0][1]["layer"]["rect"] == dict(x=.1, y=.18, w=.3, h=.12)
    page.get_by_role("button", name="第 1 页 引言").click()
    expect(page.get_by_role("textbox", name="本页讲稿")).to_have_value("开头")
    assert "slide=first" in page.url
    assert not errors
