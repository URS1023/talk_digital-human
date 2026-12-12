"""Generate and download a full-image deck in an isolated API workspace."""

from io import BytesIO
from itertools import count

import pymupdf
import pytest
from PIL import Image
from pptx import Presentation

import test_ppt_workflow as workflow
from ppt_backend import image_author, jobs


@pytest.fixture
def api():
    case = workflow.PptWorkflowTests()
    try:
        case.setUp()
        yield case
    finally:
        case.doCleanups()


def test_full_page_generation_persists_one_asset_per_page_and_exports(api, monkeypatch):
    prefix = workflow.API
    titles = ["从果园到分选线", "识别受损蓝莓", "复查出料批次"]
    notes = "请观察同一批蓝莓的收料记录、样果和分选结果，留意二次复查发生在哪个工位。"
    prompts, pictures = [], []
    serial = count(1)

    def plan(schema, *args, **kwargs):
        assert schema is image_author.IllustratedPage
        return schema(subtitle="逐批确认原料品质", bullets=["记录果径及色差", "按批次留存复核结果"],
                      visual_plan="以工厂分选线和蓝莓特写为主视觉，用清晰的标签标明各个现场检查动作。",
                      notes=notes)

    def draw(prompt, ratio, source=None):
        assert ratio == "16:9"
        prompts.append(prompt)
        out = BytesIO()
        Image.new("RGB", (1600, 900), (30, next(serial) * 40, 95)).save(out, "JPEG")
        raw = out.getvalue()
        pictures.append(raw)
        return raw

    monkeypatch.setattr(jobs, "model_settings", lambda: ("mock", "fixture"))
    monkeypatch.setattr(image_author, "model_json", plan)
    monkeypatch.setattr(image_author, "_generate", draw)
    monkeypatch.setattr(image_author.aipais, "enabled", lambda: True)
    project = api.response("POST", f"{prefix}/projects", 201, json={
        "title": "蓝莓分选线", "template_id": "auto", "generation_mode": "image",
        "full_page_image": True, "page_count": len(titles),
    }).json()
    path = f"{prefix}/projects/{project['id']}"
    project = api.response("PATCH", path, json={
        "revision": project["revision"],
        "outline": [{"title": title, "layout": layout, "bullets": ["复核现场记录"]}
                    for title, layout in zip(titles, ("cover", "content", "summary"))],
    }).json()
    quote = api.response("POST", f"{path}/generation-quotes", 201,
                         json={"revision": project["revision"], "replace": True}).json()
    job = api.response("POST", f"{path}/generation-jobs", 202, json={"quote_id": quote["id"]}).json()
    result = api.wait_job(job)
    assert result["status"] == "completed", result
    assert result["result"]["engine"] == "full_page_image"
    assert len(prompts) == len(titles)
    assert all(any(title in prompt for prompt in prompts) for title in titles)

    saved = api.response("GET", path).json()
    assert [slide["title"] for slide in saved["slides"]] == titles
    originals = []
    for slide in saved["slides"]:
        assert slide["notes"] == notes
        assert not any(slide[k] for k in ("image_canvas", "native_copy", "image", "background_image", "chart", "table"))
        asset = slide["full_page"]["asset_id"]
        originals.append(api.response("GET", f"{prefix}/assets/{asset}/download").content)
        preview = api.response("GET", f"{path}/slides/{slide['id']}/preview")
        with Image.open(BytesIO(preview.content)) as image:
            assert image.size == (1600, 900)
    assert len(set(originals)) == len(titles)
    assert set(originals) == set(pictures)

    deck = Presentation(BytesIO(api.export(path, saved["revision"], "pptx")))
    assert len(deck.slides) == len(titles)
    for slide, raw in zip(deck.slides, originals):
        assert len(slide.shapes) == 1 and slide.shapes[0].image.blob == raw
        assert slide.notes_slide.notes_text_frame.text == notes
    with pymupdf.open(stream=api.export(path, saved["revision"], "pdf"), filetype="pdf") as pdf:
        assert len(pdf) == len(titles)
        assert all(len(page.get_images()) == 1 and not page.get_text() for page in pdf)
