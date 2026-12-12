"""Preserve an image-authored slide through the ordinary portal export pipeline."""

from io import BytesIO
from zipfile import ZipFile

import pymupdf
import pytest
from PIL import Image
from pptx import Presentation
from pydantic import ValidationError

from ppt_backend.jobs import exported_pages
from ppt_backend.models import ImagePlacement, PageDesign, ProjectContent, Slide, Template
from ppt_backend.render import checks, editable_html, render


THEME = Template(id="auto", name="图版", background="#FFFFFF", foreground="#111111", accent="#134F62")
ART = ImagePlacement(asset_id="a" * 32, alt_text='工作站 "设备" & 工艺')


def bitmap(size=(1600, 900), fmt="PNG"):
    image = Image.new("RGB", size, "#334455")
    image.putpixel((0, 0), (255, 0, 0))
    image.putpixel((size[0]-1, size[1]-1), (0, 0, 255))
    buffer = BytesIO()
    image.save(buffer, fmt)
    return buffer.getvalue()


def test_fullpage_html_keeps_one_asset_and_no_editable_heading():
    slide = Slide(title="元数据标题", subtitle="元数据副标题", bullets=["原来的正文"], full_page=ART)
    html = editable_html(slide, THEME, "16:9", 1, "https://invalid.test", playback=True)
    assert html.count("<img ") == 1 and f'src="/local-ppt/asset/{ART.asset_id}"' in html
    assert 'alt="工作站 &quot;设备&quot; &amp; 工艺"' in html
    assert "data-slide-text" not in html and "<h1" not in html
    assert "元数据标题" not in html and "原来的正文" not in html
    assert "animation:turn" in html and "animation:enter" not in html
    assert checks([slide], THEME, "16:9") == []


@pytest.mark.parametrize(("ratio", "size", "fmt"), [
    ("16:9", (1920, 1080), "PNG"), ("4:3", (1600, 1200), "JPEG"),
])
def test_fullpage_is_embedded_without_resampling_and_keeps_notes(ratio, size, fmt):
    raw = bitmap(size, fmt)
    slide = Slide(title="合成页", full_page=ART, notes="此处提供讲解。", layout="cover",
                  design=PageDesign(layout="exhibit", transition="push"))
    args = ([slide], THEME, ratio, {ART.asset_id: raw}, "样稿")
    preview = render(*args, "preview")
    assert Image.open(BytesIO(preview)).size == size
    if fmt == "PNG":
        assert preview == raw
    with ZipFile(BytesIO(render(*args, "png"))) as package:
        assert package.read("slide-01.png") == preview
    pptx = render(*args, "pptx")
    deck = Presentation(BytesIO(pptx))
    page = deck.slides[0]
    assert len(page.shapes) == 1
    picture = page.shapes[0]
    assert picture.image.blob == raw
    assert (picture.left, picture.top, picture.width, picture.height) == (0, 0, deck.slide_width, deck.slide_height)
    assert picture.crop_top == picture.crop_right == picture.crop_bottom == picture.crop_left == 0
    assert page.notes_slide.notes_text_frame.text == slide.notes
    with ZipFile(BytesIO(pptx)) as package:
        xml = package.read("ppt/slides/slide1.xml")
        assert b"<p:push" in xml and b"<p:timing" not in xml
    with pymupdf.open(stream=render(*args, "pdf"), filetype="pdf") as doc:
        assert len(doc) == 1 and not doc[0].get_text()
        image, = doc[0].get_image_info()
        assert (image["width"], image["height"]) == size
        assert pymupdf.Rect(image["bbox"]) == doc[0].rect


def test_fullpage_hidden_and_editable_slides_can_share_a_project():
    hidden = Slide(title="隐藏", hidden=True, full_page=ART)
    normal = Slide(title="正文标题", bullets=["原生文字"], notes="正文讲稿")
    project = ProjectContent(title="混合", slides=[hidden, normal])
    assert exported_pages(project, {}) == [normal]
    visible = exported_pages(project, {"include_hidden": True})
    deck = Presentation(BytesIO(render(visible, THEME, "16:9", {ART.asset_id: bitmap()}, "混合", "pptx")))
    assert deck.slides[0]._element.get("show") == "0"
    assert any(shape.has_text_frame and shape.text == normal.title for shape in deck.slides[1].shapes)


@pytest.mark.parametrize("other", [
    {"image": ART}, {"background_image": ART}, {"chart": {"title": "指标", "categories": ["甲"], "values": [2]}},
    {"table": {"headers": ["月份"], "rows": [["五月"]]}},
    {"native_copy": {"template_id": "auto", "page": 1, "original_title": "原始标题"}},
    {"image_canvas": {"browser_layout": True, "background": "#FFFFFF", "direction": "页面编辑图层",
                      "texts": [{"field": "title", "size": 24, "color": "#000000",
                                 "x": 50, "y": 50, "w": 900, "h": 120}], "photos": []}},
    {"design": {"layout": "exhibit", "formula": "x+y"}},
])
def test_fullpage_cannot_be_combined_with_a_second_visual_layer(other):
    with pytest.raises(ValidationError, match="full-page image"):
        Slide(title="混合图层", full_page=ART, **other)
