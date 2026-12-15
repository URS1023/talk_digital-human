"""Browser round trips for the same normalized region across the three editor surfaces."""

import base64
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image
from playwright.sync_api import expect

from test_antd_editor_ui import HTML, setup
from test_app_ui import browser, ui_page  # noqa: F401
from test_courseware_workspace_ui import workspace  # noqa: F401
from test_creation_pages_ui import artwork


def picture(color="royalblue", size=(640, 360)):
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def inline(color="royalblue", size=(640, 360)):
    return "data:image/png;base64," + base64.b64encode(picture(color, size)).decode()


def drag(page, source=(.75, .8), target=(.25, .2)):
    stage = page.locator(".region-mask-overlay")
    stage.scroll_into_view_if_needed()
    frame = stage.bounding_box()
    assert frame["width"] > 90 and frame["height"] > 60
    page.mouse.move(frame["x"] + frame["width"] * source[0], frame["y"] + frame["height"] * source[1])
    page.mouse.down()
    page.mouse.move(frame["x"] + frame["width"] * target[0], frame["y"] + frame["height"] * target[1], steps=5)
    page.mouse.up()
    expect(stage.locator(".region-mask-box").first).to_be_visible()
    return frame


@pytest.mark.parametrize("width,linked", [(1440, True), (390, False), (320, True)])
def test_original_region_details_delivery_and_per_page_state(workspace, width, linked):
    page, load = workspace
    page.set_viewport_size({"width": width, "height": 920})
    original = artwork(complete=True)
    original.update(aspect_ratio="3:4", materials=[dict(id="chart", filename="参考图.png", url=inline("white"))])
    if linked:
        original["linked_slides"] = {"page1": {"id": "s1", "version": 1}, "page2": {"id": "s2", "version": 1}}
    for item in original["pages"]:
        item["image_url"] = inline("teal", (300, 400))
    writes, errors = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def edit(route):
        writes.append((urlsplit(route.request.url).path, route.request.post_data_json))
        updated = {**original["pages"][0], "image_url": inline("navy", (300, 400)), "current_version_number": 2}
        route.fulfill(json={"page": updated})

    page.route("**/versions", lambda route: route.fulfill(json={"versions": []}))
    page.route("**/edit-image", edit)
    load("pages/banana_slides/index.html", path="/courseware/artwork/art?source=1&page=page1",
         artwork=original, linked_project="main-ppt" if linked else None)
    kind, pid = ("landppt", "main-ppt") if linked else ("banana", "art")
    expect(page.get_by_role("link", name="转成视频")).to_have_attribute("href", f"/video-studio?source={kind}&project={pid}")
    expect(page.get_by_role("link", name="分享", exact=True)).to_have_attribute("href", f"/distribution?kind={kind}&id={pid}")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    expect(page.get_by_role("radio", name="适中", exact=True)).to_be_checked()
    page.get_by_text("视觉精简", exact=True).click()
    page.get_by_role("button", name="框选局部区域").click()
    area = drag(page)
    assert area["width"] / area["height"] == pytest.approx(.75, abs=.01)
    drag(page, (.05, .05), (.15, .15))
    expect(page.locator(".region-mask-box")).to_have_count(2)
    page.get_by_role("button", name="移除区域 2").click()
    expect(page.locator(".region-mask-box")).to_have_count(1)
    page.get_by_text("替换配图", exact=True).click()
    page.get_by_role("button", name="参考图.png").click()
    assert not writes
    page.get_by_role("button", name="应用配图").click()
    expect(page.locator(".region-mask-box")).to_have_count(0)
    assert len(writes) == 1 and writes[0][0].endswith("/art/pages/page1/edit-image")
    data = writes[0][1]
    assert data["edit_mode"] == "replace" and data["detail_level"] == "concise"
    assert data["version"] == 1 and data["material_ids"] == ["chart"]
    assert data["mask_bboxes"][0] == pytest.approx(dict(x1=.25, x2=.75, y1=.2, y2=.8), abs=.012)
    if linked:
        expect(page.get_by_role("link", name="核对本页原图")).to_have_attribute("href", "/projects/main-ppt/studio?slide=s1")
    page.locator(".banana-thumb-item").last.click()
    expect(page.get_by_role("radio", name="适中", exact=True)).to_be_checked()
    page.wait_for_function("new URLSearchParams(location.search).get('page') === 'page2'")
    if linked:
        assert parse_qs(urlsplit(page.url).query)["slide"] == ["s2"]
    page.locator(".banana-thumb-item").first.click()
    expect(page.get_by_role("radio", name="视觉精简", exact=True)).to_be_checked()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors


@pytest.mark.parametrize("method", ["redraw", "file", "gallery"])
def test_main_vector_region_preview_commit_and_undo(ui_page, method):
    page, load = ui_page
    page.set_viewport_size({"width": 1440 if method == "redraw" else 390, "height": 900})

    def with_ids(template, **kwargs):
        for i, slide in enumerate(kwargs["project"]["slides_data"]):
            slide["slide_id"] = "stable-" + str(i)
        kwargs["path"] = "/projects/ui-editor/edit"
        kwargs["native_tool"] = ""
        return load(template, **kwargs)

    state = setup(page, with_ids)
    writes = []
    path = "/api/courseware/projects/ui-editor/slides/stable-0"
    saved = HTML.replace("原始演示内容", "选区已保存")

    def respond(route):
        req = route.request
        url = urlsplit(req.url).path
        if req.method == "GET":
            assert url == path
            return route.fulfill(json=dict(html=HTML, version=1, digest="a" * 64))
        writes.append((url, req.post_data_json))
        if url.endswith("/redraw"):
            route.fulfill(json={"preview": inline("red")})
        elif url.endswith("/region"):
            route.fulfill(json=dict(html=saved, version=2, digest="b" * 64, slide_id="stable-0"))
        elif req.method == "PATCH":
            route.fulfill(json=dict(version=3, slide_id="stable-0"))
        else:
            raise AssertionError(url)

    page.route("**/api/courseware/projects/**", respond)
    page.get_by_role("button", name="选区编辑").click()
    modal = page.get_by_role("dialog", name="选区编辑")
    expect(modal.get_by_role("button", name="选择画面中央")).to_be_enabled()
    drag(page)
    region = modal.locator(".region-mask-box")
    region.press("ArrowRight")
    region.press("Shift+ArrowDown")
    if method == "redraw":
        modal.get_by_role("textbox", name="局部重绘要求").fill("换成彩色插画")
        modal.get_by_role("button", name="生成局部重绘预览").click()
    elif method == "gallery":
        from test_c4_image_studio_ui import mock_picker, pick
        reads = mock_picker(page)
        pick(page)
        assert any(req.path.endswith("/download/u7_gallery") for req in reads)
    else:
        modal.locator("input[type=file]").set_input_files(dict(name="图.png", mimeType="image/png", buffer=picture("gold")))
    expect(modal.get_by_alt_text("选区修改预览")).to_be_visible()
    assert not any(url.endswith("/region") for url, _ in writes)
    assert "原始演示内容" in page.evaluate("slidesData[0].html_content")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    modal.get_by_role("button", name="对比原页").click()
    expect(modal.get_by_alt_text("选区修改预览")).not_to_be_visible()
    modal.get_by_role("button", name="查看修改").click()
    modal.get_by_role("button", name="应用选区修改").click()
    expect(modal.get_by_role("button", name="撤销上次选区修改")).to_be_visible()
    assert "选区已保存" in page.evaluate("slidesData[0].html_content")
    assert "原始演示内容" in page.evaluate("slidesData[1].html_content")
    path_saved, payload = writes[-1]
    assert path_saved == path + "/region" and payload["version"] == 1 and payload["digest"] == "a" * 64
    assert payload["rect"] == pytest.approx(dict(x=.26, y=.2, w=.5, h=.61), abs=.012)
    assert payload["image"].startswith("data:image/png;base64,")
    if method == "redraw":
        assert writes[0][0] == path + "/redraw" and writes[0][1]["rect"] == payload["rect"]
        with Image.open(BytesIO(base64.b64decode(payload["image"].split(",")[1]))) as crop:
            assert abs(crop.width - 320) < 4 and abs(crop.height - 220) < 4
    else:
        assert len(writes) == 1
    modal.get_by_role("button", name="撤销上次选区修改").click()
    expect(modal.get_by_role("button", name="撤销上次选区修改")).to_have_count(0)
    assert writes[-1] == (path, {"version": 2, "digest": "b" * 64, "restore": 1})
    assert "原始演示内容" in page.evaluate("slidesData[0].html_content")
    modal.get_by_role("button", name="返回编辑器").click()
    expect(modal).not_to_be_visible()
    assert not state["errors"]


@pytest.mark.parametrize("use_gallery", [False, True])
def test_studio_region_does_not_flatten_the_slide_or_discard_script(ui_page, use_gallery):
    page, load = ui_page
    base = "/api/courseware/projects/ui-test"
    rows = [dict(id="p1", index=0, title="课件", script="旧讲稿", kind="vector", digest="a" * 64)]
    writes = []

    def api(route):
        req = route.request
        if req.method != "GET":
            writes.append(req.post_data_json)
            return route.fulfill(json={"html": HTML, "version": 2, "digest": "b" * 64, "slide_id": "p1"})
        if urlsplit(req.url).path == base:
            return route.fulfill(json={"version": 1, "slides": rows})
        route.fulfill(json=dict(html=HTML, version=1, digest=rows[0]["digest"], regions=[], history=[], reference=""))

    page.route("**/api/courseware/projects/**", api)
    load("pages/project/courseware_studio.html", path="/projects/ui-test/studio?slide=p1")
    expect(page.get_by_role("button", name="转成视频")).to_be_visible()
    expect(page.get_by_role("button", name="分享")).to_be_visible()
    script = page.get_by_role("textbox", name="本页讲稿")
    script.fill("不要覆盖的本地讲稿")
    page.get_by_role("button", name="选区编辑").click()
    page.get_by_role("button", name="选择画面中央").click()
    if use_gallery:
        from test_c4_image_studio_ui import mock_picker, pick
        reads = mock_picker(page)
        pick(page)
        assert any(req.path.endswith("/download/u7_gallery") for req in reads)
    else:
        page.locator('input[aria-label="选区配图文件"]').set_input_files(dict(name="img.png", mimeType="image/png", buffer=picture()))
    page.get_by_role("button", name="应用这一版").click()
    expect(page.get_by_text("已保存选区修改")).to_be_visible()
    expect(script).to_have_value("不要覆盖的本地讲稿")
    assert len(writes) == 1 and "replacement" not in writes[0] and "script" not in writes[0]
    assert writes[0]["rect"] == dict(x=.25, y=.25, w=.5, h=.5)
