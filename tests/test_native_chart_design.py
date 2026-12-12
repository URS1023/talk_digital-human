"""Verify that the same data and orientation reach each chart renderer."""

from io import BytesIO

import pymupdf
import pytest
from pptx import Presentation
from pptx.enum.chart import XL_CHART_TYPE

from ppt_backend.models import Chart, Slide, Template
from ppt_backend.render import _chart_plot, canvas_box, editable_html, render


THEME = Template(id="auto", name="决策", background="#FCFCFC", foreground="#102E34", accent="#00765C")


@pytest.mark.parametrize("categories,values,unit,vertical", [
    (["Q1", "Q2", "Q3", "Q4"], [115, 128, 150, 149], "件", True),
    (["甲组", "乙组", "丙组"], [0, 85.5, 97], "%", True),
    (["2023年", "2024年", "2025年"], [-18, 0, 13], "万元", False),
    (["第一车间包装生产线", "第二车间包装生产线", "原料验收入库"], [35, 22, 43], "%", False),
])
def test_data_and_geometry_survive_all_three_renderers(categories, values, unit, vertical):
    chart = Chart(title="车间生产情况", categories=categories, values=values, unit=unit, source="生产台账")
    slide = Slide(title="产线运行", chart=chart, image_canvas={
        "browser_layout": True, "background": "#FCFCFC", "direction": "生产车间分析图表",
        "texts": [{"field": "title", "x": 32, "y": 30, "w": 760, "h": 115, "size": 28, "color": "#102E34"}],
        "exhibit": {"x": 33, "y": 180, "w": 604, "h": 760}, "photos": [],
    })
    bounds = canvas_box(slide.image_canvas.exhibit, 960)
    labels, marks = _chart_plot(bounds, chart, THEME)
    for obj in labels + marks:
        assert bounds.rect.contains(obj.box.rect)
    html = editable_html(slide, THEME, "16:9", 1)
    assert all(f"{v}{unit}" in html for v in values)
    with pymupdf.open(stream=render([slide], THEME, "16:9", {}, slide.title, "pdf"), filetype="pdf") as pdf:
        text = pdf[0].get_text().replace("\n", "")
        assert all(f"{v}{unit}" in text for v in values)
        drawings = pdf[0].get_drawings()
        for m in marks:
            assert f"left:{m.box.x*4/3:.2f}px" in html
            assert any(abs(draw["rect"].x0 - m.box.x) < .1 and abs(draw["rect"].y0 - m.box.y) < .1
                       for draw in drawings)
    deck = Presentation(BytesIO(render([slide], THEME, "16:9", {}, slide.title, "pptx")))
    native = next(shape.chart for shape in deck.slides[0].shapes if shape.has_chart)
    assert native.chart_type == (XL_CHART_TYPE.COLUMN_CLUSTERED if vertical else XL_CHART_TYPE.BAR_CLUSTERED)
    assert native.plots[0].data_labels.show_value
    assert list(native.series[0].values) == values
    assert native.category_axis.reverse_order is not vertical
    assert len({str(p.format.fill.fore_color.rgb) for p in native.series[0].points}) >= 2
