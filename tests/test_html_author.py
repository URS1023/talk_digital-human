"""Regressions for the original portal's HTML-to-editable generation path."""

import io
from dataclasses import replace

import pytest
from pptx import Presentation

from ppt_backend import html_author, visual_review
from ppt_backend.browser_layout import BrowserUnavailable
from ppt_backend.html_layout import Layout, grid_areas
from ppt_backend.models import Chart, OutlinePage, ProjectContent, Table, Template
from ppt_backend.render import checks, render
from ppt_backend.storage import Problem
from ppt_backend.storyboard import Block, PageStory, _check_figures, storyboard


@pytest.fixture
def example():
    page = OutlinePage(title="订单如何驱动生产计划", composition="sequence", bullets=["以订单驱动计划"])
    project = ProjectContent(title="业务流程", generation_mode="image", outline=[page])
    theme = Template(id="auto", name="自动", background="#FFFFFF", foreground="#132033", accent="#03689B")
    direction = storyboard(project, theme, {})[page.id]
    story = PageStory(
        eyebrow="生产管理", subtitle="从承诺日期倒排到物料与工序",
        blocks=[
            Block(heading="确认订单", body="销售核实产品型号和交货时间，向客户确认数量。"),
            Block(heading="核算能力", body="工厂依据物料清单与工序工时，检查关键设备的可用能力。", emphasis=True),
            Block(heading="发放工单", body="车间按班次安排生产，将计划下达到具体工位。"),
        ],
        takeaway="计划员对齐物料和产能后再确认交付承诺。",
        notes="请追踪一张实际的生产订单，逐步说明三个环节如何相互制约。",
    )
    return page, project, theme, direction, story


def test_custom_region_map_and_untrusted_draft(example):
    page, _, _, direction, story = example
    story.region_map = ["AAB", "AAC"]
    assert grid_areas(story, False) == "'A A B' 'A A C'"
    for invalid in (["AAB", "ACC"], ["ABC", "AB"], ["ABA"], ["AAB"], ["A;B"], ['A"B']):
        story.region_map = invalid
        assert not grid_areas(story, False)
    text = '<img src="http://invalid.local">'
    draft = html_author.draft_html(page, direction, "16:9", {"blocks": [{"heading": text}]})
    assert text not in draft and "&lt;img" in draft


def test_real_grid_can_reflow_without_losing_a_block(example):
    page, _, theme, direction, story = example
    story.region_map = ["AAB", "AAC"]
    direction = replace(direction, layout="matrix")
    try:
        slide = Layout(page, story, direction, "16:9").compile()
    except BrowserUnavailable as error:
        if "未找到可用的 Chromium" in str(error):
            pytest.skip("Local browser unavailable")
        raise
    texts = {t.text: t for t in slide.image_canvas.texts}
    first, second, third = [texts[block.heading] for block in story.blocks]
    assert first.w > second.w and first.x < second.x == third.x and second.y < third.y
    assert not checks([slide], theme, "16:9")
    assert all(item.size >= 16 for item in texts.values())
    ppt = Presentation(io.BytesIO(render([slide], theme, "16:9", {}, page.title, "pptx")))
    copy = "".join(shape.text for shape in ppt.slides[0].shapes if shape.has_text_frame).replace("\n", "")
    assert all(block.body in copy for block in story.blocks)


def test_visual_repair_keeps_better_rendered_version(example, monkeypatch):
    page, project, theme, direction, story = example
    drafts, seen = [], []

    def write(*args):
        drafts.append(args[-1])
        draft = story.model_copy(deep=True)
        if args[-1]:
            draft.subtitle = "第二版效果较差"
        return draft

    def review(image, *args):
        assert image.startswith(b"\x89PNG")
        seen.append(image)
        return visual_review.Review(score=80 if len(seen) == 1 else 60, issues=["检查重点"], action="simplify")

    monkeypatch.setattr(html_author, "write_page", write)
    monkeypatch.setattr(visual_review, "review_page", review)
    stream = type("Stream", (), {"restart": lambda self: None})()
    try:
        result = html_author.author(None, None, project, page, 1, theme, direction,
                                    [], None, "", stream, lambda *args: None)
    except BrowserUnavailable as error:
        if "未找到可用的 Chromium" in str(error):
            pytest.skip("Local browser unavailable")
        raise
    assert drafts == [None, {"score": 80, "issues": ["检查重点"], "action": "simplify"}]
    assert len(result["layout_review"]["passes"]) == 2
    assert seen[0] != seen[1]
    assert result["slide"]["subtitle"] == story.subtitle
    assert result["slide"]["image_canvas"]["browser_layout"]
    assert not result["slide"]["image_canvas"]["photos"]


def test_figures_in_notes_copy_table_and_chart_require_support(example):
    *_, story = example
    story.blocks[0].example = "标准模块上线约2周"
    story.notes += "定制开发三个月。"
    story.table = Table(headers=["交期", "数量"], rows=[["3 天", "1200"]])
    story.chart = Chart(title="交付", categories=["一季度"], values=[65], unit="%")
    with pytest.raises(Problem) as exc:
        _check_figures(story, ["交付率为 165%，周期为 12周"], None)
    assert exc.value.payload["code"] == "unsupported_number"
    for missing in ("2周", "三个月", "3天", "1200", "65%"):
        assert missing in exc.value.payload["message"]
    evidence = ["交期为3天，数量为1,200，周期为 2 周，定制开发三个月。"]
    _check_figures(story, evidence + ["交付率为 65％"], None)
    _check_figures(story, evidence, story.chart)


def test_text_revision_keeps_the_existing_photo_until_replacement(example):
    from types import SimpleNamespace

    *_, story = example
    photo = SimpleNamespace(asset_id="current", subject="智能工厂现场")
    page = SimpleNamespace(image_canvas=SimpleNamespace(photos=[photo]))
    assert html_author._reusable_photo(page, "", story, "upload") == "upload"
    assert html_author._reusable_photo(page, "润色文字", story, "upload") == "current"
    assert story.photo_subject == photo.subject
    story.photo_action = "replace"
    assert html_author._reusable_photo(page, "更换配图", story, "upload") is None


def test_art_direction_respects_portal_image_preferences(example):
    _, project, theme, _, _ = example
    project.outline = [OutlinePage(title="工厂", layout="cover")] + [
        OutlinePage(title="设备", composition=kind) for kind in ("feature", "panorama", "feature")]
    for mode, expected in (("none", 0), ("few", 2), ("many", 4)):
        project.illustration = mode
        directions = storyboard(project, theme, {})
        assert sum(d.with_photo for d in directions.values()) == expected
