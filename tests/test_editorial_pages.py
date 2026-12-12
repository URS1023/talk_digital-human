"""Exercise the illustrated and photo-free editorial pages through the real layout compiler."""

import pytest

from ppt_backend.browser_layout import BrowserUnavailable
from ppt_backend.hero_layouts import _title_lines
from ppt_backend.html_author import fit
from ppt_backend.image_styles import STYLES
from ppt_backend.models import OutlinePage, ProjectContent, Template
from ppt_backend.render import checks
from ppt_backend.storyboard import Block, PageStory, storyboard


def _page(style, kind, *, illustrated=True, count=3, ratio="16:9", areas=None):
    _, _, background, foreground, accent = STYLES[style]
    theme = Template(id="auto", name=style, background=background, foreground=foreground, accent=accent)
    page = OutlinePage(title="从冷链到餐桌，守住每一颗蓝莓的品质", composition=kind,
                       layout="cover" if kind == "hero" else "content", bullets=["视觉分选"])
    project = ProjectContent(title=page.title, outline=[page], visual_style=style,
                             illustration="many" if illustrated else "none", generation_mode="image")
    d = storyboard(project, theme, {})[page.id]
    headings = ["标准样果", "校准果径", "检查色差", "剔除破损", "复核误差", "记录批次"]
    story = PageStory(
        eyebrow="分选工艺", subtitle="按批次检验色差、果径和表面损伤",
        blocks=[] if kind == "hero" else [
            Block(heading=h, body=f"在{h}环节，现场抽检同一批原料，确认相机视野和剔除时机，记录处置结果。",
                  emphasis=i == 1) for i, h in enumerate(headings[:count])
        ],
        photo_subject="蓝莓视觉分选工作站" if illustrated else "",
        photo_share=46, region_map=areas or [], takeaway="记录每一批次的实际出品情况。",
        notes="结合一批蓝莓的验收流程，分析产线工作站如何识别破损和错剔。",
    )
    try:
        slide, _ = fit(page, story, d, ratio, theme)
    except BrowserUnavailable as error:
        if "未找到可用的 Chromium" in str(error):
            pytest.skip("Local browser unavailable")
        raise
    assert not checks([slide], theme, ratio)
    assert slide.title == page.title
    assert all(t.size >= 16 for t in slide.image_canvas.texts)
    assert len(slide.image_canvas.photos) == int(illustrated)
    assert {s.body for s in story.blocks} <= {s.text for s in slide.image_canvas.texts}
    return slide.image_canvas


def test_preserve_chinese_clause_when_resizing_cover_title():
    title, size = _title_lines("从冷链到餐桌，守住每一颗蓝莓的品质", 580, 48, 27)
    assert title == "从冷链到餐桌，\n守住每一颗蓝莓的品质"
    assert 27 <= size <= 48


def test_cover_art_direction_changes_the_crop_and_keeps_the_title_editable():
    print_cover = _page("editorial", "hero")
    cinema = _page("cinematic", "hero")
    assert print_cover.photos[0].h > print_cover.photos[0].w
    assert cinema.photos[0].w == 1000 and cinema.photos[0].h < 700
    assert [t.field for t in cinema.texts].count("title") == 1


@pytest.mark.parametrize(("style", "shape"), [("technology", "ellipse"), ("heritage", "triangle")])
def test_photo_free_covers_have_editable_artwork(style, shape):
    result = _page(style, "hero", illustrated=False)
    assert sum(r.shape == shape for r in result.rules) >= 3


@pytest.mark.parametrize(("kind", "count", "illustrated"), [
    ("panorama", 3, True), ("feature", 6, True), ("ledger", 5, False),
])
def test_tall_chinese_copy_uses_measured_register_when_space_is_limited(kind, count, illustrated):
    _page("industrial", kind, count=count, illustrated=illustrated, ratio="4:3")


def test_feature_photo_can_be_placed_on_the_left_by_the_page_author():
    canvas = _page("industrial", "feature", areas=["PPAAA", "PPBBB", "PPCCC"])
    assert canvas.photos[0].x == 0
    assert all(t.x >= canvas.photos[0].w for t in canvas.texts)
