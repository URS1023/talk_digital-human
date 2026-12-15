"""Exercise native workspace pages with real built assets and isolated API fixtures."""

import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401


@pytest.fixture
def workspace(ui_page):
    page, load = ui_page
    build = os.environ.get("LANDPPT_TEST_ANTD_DIR")
    if build:
        def assets(route):
            target = Path(build) / urlsplit(route.request.url).path.split("/static/antd/")[-1]
            route.fulfill(path=target, content_type="text/css" if target.suffix == ".css" else "application/javascript")
        page.route("**/static/antd/**", assets)
    return page, load


@pytest.mark.parametrize("width", [1440, 390])
def test_native_textbook_keeps_book_and_generated_deck(workspace, width):
    page, load = workspace
    page.set_viewport_size(dict(width=width, height=900))
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    book = dict(id="abc", name="教材章节测试.pdf", chapters=[dict(title="应用基础", start=1, end=6)],
                units=[], jobs=[], page_count=6)
    unit = dict(title="应用基础", start=1, end=6, minutes=35, slide_count=0, instructions="")
    job = dict(id="job1", project_id="abc", status="completed", done=1, total=1, message="已生成",
               results=[dict(title="第一课", slides=3, preview="/preview", pptx="/deck", project_id="deck1")])

    def books(route):
        req = route.request
        path = urlsplit(req.url).path.removeprefix("/api/eduslide/")
        if path == "projects":
            route.fulfill(json=[book])
        elif path == "projects/abc":
            route.fulfill(json=book)
        elif path == "creation-options":
            route.fulfill(json=dict(templates=[dict(id="academic", name="学术蓝")], voices=dict(mimo=[])))
        elif path == "projects/abc/page/1":
            route.fulfill(json=dict(text="可复用教材正文"))
        elif path == "projects/abc/figures":
            route.fulfill(json=dict(items=[], total=0))
        elif path == "projects/abc/split":
            assert req.post_data_json == {"mode": "chapters", "size": 1}
            book.update(units=[unit])
            route.fulfill(json=[unit])
        elif path == "projects/abc/units":
            route.fulfill(json=req.post_data_json)
        elif path == "projects/abc/generate":
            assert req.post_data_json["units"] == [unit]
            assert "llm" not in req.post_data_json
            book.update(jobs=["job1"])
            route.fulfill(json=job)
        elif path == "projects/abc/jobs/job1":
            route.fulfill(json=job)
        else:
            route.fulfill(json={})

    page.route("**/api/eduslide/**", books)
    load("pages/eduslide/index.html", path="/eduslide?project=abc")
    expect(page.get_by_text("可复用教材正文")).to_be_visible()
    assert not page.locator(".book-workspace iframe").count()
    page.get_by_role("button", name="划分课次", exact=True).click()
    page.get_by_role("button", name="生成选中的 1 节课").click()
    expect(page.get_by_role("link", name="精修课件")).to_have_attribute("href", "/projects/deck1/edit?workspace=studio")
    expect(page.get_by_role("link", name="转视频", exact=True)).to_have_attribute("href", "/digital-human?tab=video&source=landppt&project=deck1")
    assert parse_qs(urlsplit(page.url).query) == {"project": ["abc"], "job": ["job1"]}
    page.reload(wait_until="networkidle")
    expect(page.get_by_role("link", name="精修课件")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors
