from io import BytesIO

import pymupdf
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR

from portal_ppt import SlideText
from ppt_backend.models import CanvasBox, Slide, Table, Template
from ppt_backend.render import _contrast, checks, editable_html, render


THEME = Template(id="auto", name="工业", background="#FFFFFF", foreground="#12304A", accent="#007AA8")


def browser_slide():
    kinds = ["rect", "round", "ellipse", "arrow", "chevron", "triangle"]
    return Slide(title="从计划到交付", layout="cover", image_canvas={
        "browser_layout": True, "background": "#FFFFFF", "direction": "工业设备流程图",
        "texts": [
            {"field": "title", "x": 32, "y": 40, "w": 560, "h": 160,
             "size": 28, "bold": True, "color": "#12304A", "line_breaks": [3]},
            {"text": "订单驱动采购\n库存预留", "x": 32, "y": 260, "w": 560, "h": 160,
             "size": 18, "color": "#12304A", "line_breaks": [2]},
        ],
        "rules": [{"x": 32 + i * 155, "y": 500, "w": 130, "h": 115,
                   "shape": kind, "color": "#007AA8"} for i, kind in enumerate(kinds)],
        "photos": [],
    })


def test_browser_lines_and_vector_shapes_survive_editable_export():
    slide = browser_slide()
    assert not checks([slide], THEME, "16:9")
    html = editable_html(slide, THEME, "16:9", 1)
    parser = SlideText()
    parser.feed(html)
    assert parser.fields == {"title": slide.title, "canvas-1": "订单驱动采购\n库存预留"}
    assert '<body id="slide">' in html
    assert 'data-node="canvas-1" data-kind="text"' in html
    assert html.count('data-kind="panel"') == 6
    assert "white-space:pre-wrap" in html
    assert html.count("clip-path:polygon") == 3 and "border-radius:50%" in html

    pptx = render([slide], THEME, "16:9", {}, slide.title, "pptx")
    shapes = list(Presentation(BytesIO(pptx)).slides[0].shapes)
    assert [s.auto_shape_type for s in shapes[:6]] == [
        MSO_SHAPE.RECTANGLE, MSO_SHAPE.ROUNDED_RECTANGLE, MSO_SHAPE.OVAL,
        MSO_SHAPE.RIGHT_ARROW, MSO_SHAPE.CHEVRON, MSO_SHAPE.ISOSCELES_TRIANGLE,
    ]
    assert shapes[6].text == "从计划\n到交付"
    assert shapes[7].text == "订单\n驱动采购\n库存预留"
    assert all(p.runs[0].font.size.pt == 18 for p in shapes[7].text_frame.paragraphs)

    pdf = render([slide], THEME, "16:9", {}, slide.title, "pdf")
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        page = document[0]
        assert len(page.get_drawings()) == 7  # Six components plus the slide background.
        assert not page.get_images()
        assert page.get_text().splitlines() == ["从计划", "到交付", "订单", "驱动采购", "库存预留"]


def test_edit_overflow_is_reported_without_shrinking_body_to_tiny_text():
    slide = browser_slide()
    paragraph = slide.image_canvas.texts[1]
    paragraph.line_breaks = None
    paragraph.text = "仓库按订单预留可售库存。" * 12
    assert any(issue["code"] == "text_overflow" for issue in checks([slide], THEME, "4:3"))
    html = editable_html(slide, THEME, "4:3", 1)
    assert paragraph.text in html and "font-size:21.33px" in html
    assert render([slide], THEME, "4:3", {}, slide.title, "preview").startswith(b"\x89PNG")


def test_browser_table_uses_shared_rows_and_reports_overflow_at_readable_size():
    slide = browser_slide()
    slide.image_canvas.rules = []
    slide.image_canvas.background = "#10172F"
    slide.image_canvas.texts = [slide.image_canvas.texts[0]]
    slide.image_canvas.texts[0].color = "#FFFFFF"
    slide.image_canvas.exhibit = CanvasBox(x=28, y=218, w=650, h=644)
    slide.table = Table(headers=["方案", "交期", "换线次数", "设备占用"],
                        rows=[["方案A", "最短", "2次", "高"], ["方案B", "中等", "1次", "中"],
                              ["方案C", "最长", "0次", "低"]])
    theme = Template(id="auto", name="科技", background="#10172F", foreground="#F3F5FF", accent="#7DDDF4")
    assert not checks([slide], theme, "16:9")
    html = editable_html(slide, theme, "16:9", 1)
    parser = SlideText()
    parser.feed(html)
    assert parser.fields["cell-2-2"] == "1次"
    assert html.count("vertical-align:middle") == 16
    assert 'data-node="cell-0-0" data-kind="text"' in html

    pptx = render([slide], theme, "16:9", {}, slide.title, "pptx")
    table = Presentation(BytesIO(pptx)).slides[0].shapes[-1].table
    header = table.cell(0, 0)
    font = header.text_frame.paragraphs[0].font
    assert font.bold and font.size.pt >= 16
    fills = ["#" + str(row.cells[0].fill.fore_color.rgb) for row in table.rows]
    assert _contrast(fills[0], "#" + str(font.color.rgb)) >= 4.5
    assert _contrast(fills[0], slide.image_canvas.background) >= 3
    assert fills[1] != fills[2] and fills[1] == fills[3]
    assert all(f"background:{color.lower()}" in html.lower() for color in fills)
    assert table.cell(1, 2).vertical_anchor == MSO_ANCHOR.MIDDLE
    assert table.cell(1, 2).margin_left.pt > 6

    pdf = render([slide], theme, "16:9", {}, slide.title, "pdf")
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        page = document[0]
        cells = page.get_drawings()[1:]
        assert ["#" + bytes(round(c * 255) for c in cell["fill"]).hex().upper()
                for cell in cells[::4]] == fills
        word = next(item for item in page.get_text("words") if item[4] == "方案A")
        bounds = cells[4]["rect"]
        assert abs((word[1] + word[3] - bounds.y0 - bounds.y1) / 2) < 1

    slide.table.rows[1][1] = "多个客户交付节点同时变更" * 5
    assert any(issue["code"] == "table_text_overflow" and issue["severity"] == "error"
               for issue in checks([slide], theme, "16:9"))
