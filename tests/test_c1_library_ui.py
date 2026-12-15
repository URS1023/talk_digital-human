"""The sample player and library controls must work without a compute node."""
from urllib.parse import urlsplit

from playwright.sync_api import expect

from test_app_ui import browser, ui_page  # noqa: F401


def test_local_sample_and_offline_sync(ui_page):
    page, load = ui_page
    calls = []
    voice = dict(id="sample", name="试讲录音", owned=True, tts_provider="xiaomi_mimo_tts",
                 preview_url="/api/digital-human/voices/sample/preview")

    def library(route):
        req = route.request
        path = urlsplit(req.url).path.split("/digital-human/")[-1]
        calls.append((req.method, path))
        if path == "voices":
            route.fulfill(json={"items": [voice]})
        elif path == "voices/sample/preview":
            route.fulfill(body=b"RIFF", content_type="audio/wav")
        elif path == "voices/sample" and req.method == "PATCH":
            voice.update(req.post_data_json)
            route.fulfill(json={"success": True})
        elif path == "library/sync":
            route.fulfill(status=503, json={"detail": "算力节点离线，仍可管理本地素材。"})
        else:
            route.fulfill(status=500)

    page.route("**/api/digital-human/**", library)
    load("pages/digital_human/index.html", path="/voices", module_page="voices",
         user=dict(username="teacher", is_admin=False))
    page.get_by_role("button", name="试听", exact=True).click()
    expect(page.locator("audio")).to_have_attribute("src", voice["preview_url"])
    page.keyboard.press("Escape")
    page.get_by_role("button", name="管理音色 试讲录音").click()
    page.get_by_text("重命名", exact=True).click()
    page.get_by_role("textbox", name="音色名称").fill("物理导论")
    page.get_by_role("textbox", name="音色名称").press("Enter")
    expect(page.get_by_role("button", name="管理音色 物理导论")).to_be_visible()
    page.get_by_role("button", name="同步到本地").click()
    expect(page.get_by_text("算力节点离线，仍可管理本地素材。")).to_be_visible()
    expect(page.get_by_text("物理导论", exact=True)).to_be_visible()
    assert ("POST", "voice-preview") not in calls
    assert ("PATCH", "voices/sample") in calls
