"""Exercise both the streaming fragment and the exported diagram objects."""

from io import BytesIO

import pytest
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE

from ppt_backend.browser_layout import BrowserUnavailable, measure_page
from ppt_backend.html_author import draft_html
from ppt_backend.html_layout import Layout
from ppt_backend.image_styles import STYLES
from ppt_backend.models import Chart, OutlinePage, ProjectContent, Table, Template
from ppt_backend.render import checks, correct_canvas_contrast, editable_html, render
from ppt_backend.storyboard import Block, PageStory, storyboard


def _example(kind, style):
    name, _, paper, ink, accent = STYLES[style]
    theme = Template(id="auto", name=name, background=paper, foreground=ink, accent=accent)
    page = OutlinePage(title="从鲜果到成品，如何减少加工损耗", composition=kind, bullets=["追踪加工环节"])
    project = ProjectContent(title="果汁生产", generation_mode="image", visual_style=style, outline=[page])
    direction = storyboard(project, theme, {})[page.id]
    story = PageStory(
        eyebrow="鲜果加工与质量控制", subtitle="统一跟踪每批原料，记录交接点的损耗和偏差。",
        blocks=[
            Block(heading="鲜果分级", body="按糖度、成熟度与果皮完整性分级。果汁与鲜切产品使用不同的验收标准。"),
            Block(heading="低温压榨", body="记录压榨温度、出汁率与果渣含水率，判断是否需要调整压力。", emphasis=True),
            Block(heading="密封灌装", body="以灌装量和封盖扭矩的抽检记录定位包装不良，隔离存在异常的批次。"),
        ],
        takeaway="用同批次产出率定位损耗，再安排专项验证。",
        notes="根据各工序实际记录判断成品风味、密封与温度指标是否稳定。",
    )
    if kind in {"comparison", "sequence"}:
        for block in story.blocks:
            block.example = block.heading + "记录"
    return page, theme, direction, story


def _checked(layout, theme, ratio):
    try:
        slide = layout.compile()
        correct_canvas_contrast(slide)
        preview = editable_html(slide, theme, ratio, 1)
        assert not measure_page(preview, layout.width, layout.height)["issues"]
    except BrowserUnavailable as exc:
        if "未找到可用的 Chromium" in str(exc):
            pytest.skip("Local browser unavailable")
        raise
    assert not checks([slide], theme, ratio)
    assert all(text.size >= 16 for text in slide.image_canvas.texts)
    return slide


@pytest.mark.parametrize("style,marker", [("technology", MSO_SHAPE.CHEVRON), ("fresh", MSO_SHAPE.OVAL)])
def test_horizontal_and_vertical_processes_have_native_markers(style, marker):
    page, theme, direction, story = _example("sequence", style)
    partial = draft_html(page, direction, "16:9", {"subtitle": "正在设计"})
    assert page.title in partial and "正在设计" in partial
    slide = _checked(Layout(page, story, direction, "16:9"), theme, "16:9")
    deck = Presentation(BytesIO(render([slide], theme, "16:9", {}, page.title, "pptx")))
    shapes = list(deck.slides[0].shapes)
    assert sum(s.auto_shape_type == marker for s in shapes if not s.has_text_frame or not s.text) >= 3
    copy = "".join(s.text for s in shapes if s.has_text_frame).replace("\n", "")
    assert all(b.body in copy and b.example in copy for b in story.blocks)
    assert copy.index(page.title) < copy.index(story.blocks[0].heading)
    if style == "fresh":
        assert next(s.text for s in shapes if s.name == "title") == "从鲜果到成品，\n如何减少加工损耗"


@pytest.mark.parametrize("region_map", [["CBA"], ["AAB", "AAC"]])
def test_comparison_respects_nonstandard_model_order_and_spans(region_map):
    page, theme, direction, story = _example("comparison", "consulting")
    story.region_map = region_map
    slide = _checked(Layout(page, story, direction, "16:9"), theme, "16:9")
    items = {t.text: t for t in slide.image_canvas.texts}
    a, b, c = (items[block.heading] for block in story.blocks)
    if region_map == ["CBA"]:
        assert a.x > b.x > c.x
    else:
        assert a.w > b.w and b.y < c.y
    assert all(block.example in items for block in story.blocks)


@pytest.mark.parametrize("media,ratio", [("table", "4:3"), ("chart", "16:9")])
def test_evidence_keeps_editable_native_data_and_separate_findings(media, ratio):
    page, theme, direction, story = _example("exhibit", "industrial")
    story.blocks = story.blocks[:1]
    if media == "table":
        story.table = Table(headers=["环节", "指标", "记录人", "核验动作"],
                            rows=[["分拣", "合格果率", "质量主管", "按样本分级"],
                                  ["压榨", "果渣含水率", "制造主管", "称重并复核"]])
    else:
        story.chart = Chart(title="原料利用率", categories=["甲班", "乙班"], values=[81, 85], unit="%")
    slide = _checked(Layout(page, story, direction, ratio), theme, ratio)
    assert slide.image_canvas.exhibit
    assert story.takeaway in [t.text for t in slide.image_canvas.texts]
    deck = Presentation(BytesIO(render([slide], theme, ratio, {}, page.title, "pptx")))
    assert any(getattr(shape, "has_" + media) for shape in deck.slides[0].shapes)


def test_streamed_table_draws_partial_rows_and_escapes_untrusted_cells():
    page, _, direction, _ = _example("comparison", "consulting")
    table = {"headers": ["工序", "记录人"], "rows": [["分选", "班组长"], ["压榨"]]}
    first = draft_html(page, direction, "16:9", {"table": table})
    assert 'data-kind="exhibit"' in first
    assert all(value in first for value in ("分选", "压榨", "班组长", "记录人"))
    table["rows"][1].append('<img src="https://invalid.local/">')
    final = draft_html(page, direction, "16:9", {"table": table})
    assert "<img" not in final and "&lt;img" in final and "分选" in final
    assert 'data-kind="exhibit"' not in draft_html(page, direction, "16:9", {"table": {"rows": [[]]}})


def test_streamed_chart_keeps_pending_labels_without_fabricating_zeroes():
    page, _, direction, _ = _example("exhibit", "technology")
    chart = {"title": "温度变化", "categories": ["甲区", "乙区", "丙区"], "unit": "℃"}
    pending = draft_html(page, direction, "16:9", {"chart": chart})
    assert "甲区" in pending and "丙区" in pending and "0℃" not in pending
    chart.update(values=[-3, 0, None], source="<script>unsafe()</script>")
    partial = draft_html(page, direction, "16:9", {"chart": chart})
    assert "-3℃" in partial and partial.count("0℃") == 1
    assert "<script>" not in partial and "&lt;script&gt;" in partial
    chart["values"][2] = 9
    final = draft_html(page, direction, "16:9", {"chart": chart})
    assert "9℃" in final and "left:25.000%" in final and "width:75.000%" in final
