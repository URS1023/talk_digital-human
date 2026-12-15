"""Real project cards keep a stable fallback while authenticated thumbnails load."""

import pytest
from playwright.sync_api import expect

from test_app_ui import browser, detail_project, ui_page  # noqa: F401
from test_library_pages_ui import library_ui, response  # noqa: F401

COVER = "/api/projects/ui-detail/cover?v=" + "a" * 64
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360"><rect width="640" height="360" fill="#17263e"/><text x="40" y="160" fill="white" font-size="40">Saved first slide</text></svg>'


def assert_title_art(link):
    art = link.locator("img.project-title-cover__bg")
    expect(art).to_have_count(1)
    expect(art).to_have_attribute("alt", "")
    assert art.evaluate("async image => { await image.decode(); return image.naturalWidth > 0; }")


def project_values(project):
    return dict(project, updated_at=project["created_at"], cover_url=COVER)


def open_deck(page, load, project, template="projects_list"):
    dashboard = template == "project_dashboard"
    row = dict(project, kind="landppt", id=project["project_id"], folder="")
    result = dict(response([row]), statuses={"completed": 1, "draft": 0, "in_progress": 0})
    page.route("**/api/workspace/assets?*", lambda route: route.fulfill(json=result))
    load(f"pages/project/{template}.html", path="/dashboard" if dashboard else "/library/courseware",
         collection="courseware", recent_projects=[])


@pytest.mark.parametrize("template", ["project_dashboard", "projects_list"])
@pytest.mark.parametrize("width", [1440, 390, 320])
def test_saved_cover_keeps_ratio_links_actions_and_responsive_bounds(
    library_ui, detail_project, template, width
):
    page, load = library_ui
    page.set_viewport_size(dict(width=width, height=900))
    writes, errors, requests = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request", lambda req: writes.append(req.url) if req.method != "GET" else None
    )

    def cover(route):
        requests.append(route.request.url)
        route.fulfill(body=SVG, content_type="image/svg+xml")

    page.route("**/api/projects/*/cover?*", cover)
    project = project_values(detail_project)
    open_deck(page, load, project, template)
    link = page.locator(".project-cover-link:visible")
    link.scroll_into_view_if_needed()
    expect(link.locator(".project-cover--loaded")).to_be_visible()
    assert_title_art(link)
    image = link.locator("img.project-cover-image")
    expect(image).to_have_count(1)
    expect(image).to_have_attribute("src", COVER)
    expect(image).to_have_css("object-fit", "contain")
    expect(link.locator(".project-title-cover")).not_to_be_visible()
    assert image.evaluate("e => e.complete && e.naturalWidth === 640")
    bounds = image.bounding_box()
    assert abs(bounds["width"] / bounds["height"] - 16 / 9) < 0.02
    assert link.get_attribute("href") == "/projects/ui-detail/edit"
    assert link.get_attribute("aria-label") == "打开项目 " + project["title"]
    page.get_by_role("button", name=project["title"] + " 更多操作").click()
    expect(page.get_by_role("menuitem", name="重命名", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    assert len(requests) == 1 and not errors and not writes
    assert page.locator("iframe").count() == 0
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    if template == "projects_list":
        page.get_by_role("button", name="列表", exact=True).click()
        expect(link).to_have_count(0)
        page.get_by_role("button", name="封面", exact=True).click()
        expect(link).to_have_count(1)
        assert len(requests) == 1


@pytest.mark.parametrize("status", [204, 404, 409, 503])
def test_cover_failure_keeps_title_and_card_actions_without_error_dialog(
    library_ui, detail_project, status
):
    page, load = library_ui
    page.route(
        "**/api/projects/*/cover?*", lambda route: route.fulfill(status=status, body="")
    )
    project = project_values(detail_project)
    open_deck(page, load, project)
    link = page.locator(".project-cover-link:visible")
    link.scroll_into_view_if_needed()
    assert_title_art(link)
    expect(link.locator("img.project-cover-image")).to_have_count(0)
    expect(link.locator(".project-cover--loaded")).to_have_count(0)
    expect(link.locator(".project-title-cover strong")).to_have_text(project["title"])
    assert page.get_by_role("dialog").count() == 0
    assert page.locator(".ant-message-notice").count() == 0
    page.get_by_role("button", name=project["title"] + " 更多操作").click()
    expect(page.get_by_role("menuitem", name="重命名", exact=True)).to_be_enabled()


def test_loading_does_not_replace_title_until_image_arrives_or_shift_card(
    library_ui, detail_project
):
    page, load = library_ui
    pending, state = [], {"pause": False}

    def cover(route):
        if state["pause"]:
            pending.append(route)
        else:
            route.fulfill(status=404, body="")

    page.route("**/api/projects/*/cover?*", cover)
    open_deck(page, load, project_values(detail_project))
    state["pause"] = True
    page.reload(wait_until="domcontentloaded")
    link = page.locator(".project-cover-link:visible")
    link.scroll_into_view_if_needed()
    assert_title_art(link)
    thumbnail = link.locator("img.project-cover-image")
    expect(thumbnail).to_have_count(1)
    expect(thumbnail).to_have_attribute("src", COVER)
    assert not thumbnail.evaluate("image => image.complete")
    before = link.bounding_box()
    assert not link.locator(".project-cover--loaded").count()
    expect(link.locator(".project-title-cover")).to_be_visible()
    expect(link.locator(".project-title-cover strong")).to_have_text(
        detail_project["title"]
    )
    assert len(pending) == 1
    pending[0].fulfill(body=SVG, content_type="image/svg+xml")
    expect(link.locator(".project-cover--loaded")).to_be_visible()
    after = link.bounding_box()
    assert before == after


def test_draft_without_first_slide_uses_title_without_thumbnail_requests(
    library_ui, detail_project
):
    page, load = library_ui
    requests = []
    page.on(
        "request",
        lambda req: requests.append(req.url) if "/cover?" in req.url else None,
    )
    project = dict(project_values(detail_project), cover_url=None, status="draft")
    open_deck(page, load, project)
    expect(
        page.locator(".project-cover-link:visible .project-title-cover")
    ).to_be_visible()
    assert not page.locator(".project-cover-image").count() and not requests


def test_direct_list_route_does_not_load_hidden_covers(library_ui, detail_project):
    page, load = library_ui
    requests = []
    page.on("request", lambda request: requests.append(request.url) if "/cover?" in request.url else None)
    project = dict(project_values(detail_project), kind="landppt", id="ui-detail", folder="")
    page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json=response([project])))
    load("pages/project/projects_list.html", path="/library/courseware?view=list", collection="courseware")
    expect(page.locator(".cw-assets--list .project-title")).to_have_text(project["title"])
    assert not page.locator(".project-cover-image").count() and not requests


@pytest.mark.parametrize(("width", "height"), [(900, 1600), (900, 1200), (900, 900)])
def test_image_deck_cover_fits_the_entire_original_format(library_ui, width, height):
    page, load = library_ui
    url = "/api/banana-slides/files/poster/cover.webp"
    row = dict(kind="banana", id="poster", title="宣传海报", folder="", status="completed",
               page_count=1, ready_pages=1, updated_at=1760000000, cover_url=url,
               href="/courseware/artwork/poster")
    page.route("**/api/workspace/assets?*", lambda r: r.fulfill(json=response([row])))
    page.route("**" + url, lambda r: r.fulfill(
        body=f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"></svg>',
        content_type="image/svg+xml",
    ))
    load("pages/project/projects_list.html", path="/projects?collection=images")
    link = page.locator(".cw-asset .project-cover-link")
    link.scroll_into_view_if_needed()
    image = link.locator(".project-cover--loaded img.project-cover-image")
    expect(image).to_be_visible()
    expect(image).to_have_css("object-fit", "contain")
    assert image.evaluate("e => [e.naturalWidth, e.naturalHeight]") == [width, height]
    expect(link.locator(".project-title-cover")).to_be_hidden()
    expect(link).to_have_attribute("href", "/courseware/artwork/poster")
