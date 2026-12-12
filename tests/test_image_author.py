import io

import pymupdf
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from ppt_backend.image_author import PageProposal, apply_proposal
from ppt_backend.models import OutlinePage, Template
from ppt_backend.render import checks, correct_canvas_contrast, render


def test_image_canvas_keeps_text_pictures_and_table_editable():
    theme = Template(id="auto", name="原创", background="#FFFFFF", foreground="#12304A", accent="#007AA8")
    asset_id = "f" * 32
    page = OutlinePage(title="分选工作站")
    proposal = PageProposal(
        notes="检查工作站的进料和复核出口，记录是否符合本次试机范围。",
        canvas={
            "background": "#FFFFFF", "direction": "工业产品手册风格",
            "texts": [
                {"field": "title", "x": 40, "y": 40, "w": 700, "h": 140, "size": 38, "color": "#F3F3F3"},
                {"text": "现场点检", "x": 40, "y": 850, "w": 460, "h": 100, "size": 18, "color": "#12304A"},
            ],
            "photos": [{"x": 690, "y": 220, "w": 265, "h": 600, "subject": "不锈钢输送线"}],
            "rules": [{"x": 39, "y": 187, "w": 500, "h": 2, "color": "#007AA8"}],
            "exhibit": {"x": 40, "y": 260, "w": 590, "h": 480},
        },
        table={"headers": ["工位", "核对项"], "rows": [["进料", "导轨"], ["出料", "复核箱"]]},
    )
    slide = apply_proposal(page, proposal)
    slide.image_canvas.photos[0].asset_id = asset_id
    correct_canvas_contrast(slide)
    assert not [issue for issue in checks([slide], theme, "16:9") if issue["severity"] == "error"]
    image = io.BytesIO()
    Image.new("RGB", (200, 300), "#37738B").save(image, format="JPEG")
    images = {asset_id: image.getvalue()}
    raw = render([slide], theme, "16:9", images, page.title, "pptx")
    ppt = Presentation(io.BytesIO(raw)).slides[0]
    assert any(shape.has_text_frame and shape.text == page.title for shape in ppt.shapes)
    assert any(shape.shape_type == MSO_SHAPE_TYPE.PICTURE for shape in ppt.shapes)
    assert next(shape.table for shape in ppt.shapes if shape.has_table).cell(2, 1).text == "复核箱"
    assert ppt.notes_slide.notes_text_frame.text == proposal.notes
    with pymupdf.open(stream=render([slide], theme, "16:9", images, page.title, "pdf"), filetype="pdf") as pdf:
        assert page.title in pdf[0].get_text()
        assert pdf[0].get_images()
