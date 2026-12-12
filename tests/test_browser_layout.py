from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from PIL import Image

from ppt_backend.browser_layout import BrowserUnavailable, measure_page


pytest.importorskip("playwright.sync_api")


def measure(content, screenshot=False):
    html = """<!doctype html><style>
        body { margin: 0 }
        #slide { width: 960px; height: 720px; position: relative; overflow: auto }
        [data-node] { position: absolute; font: 20px/1.2 "Microsoft YaHei", sans-serif;
                      width: 200px; white-space: pre-wrap }
        </style><div id="slide">""" + content + "</div>"
    try:
        return measure_page(html, 960, 720, screenshot=screenshot)
    except BrowserUnavailable as error:
        if "未找到可用的 Chromium" in str(error):
            pytest.skip("No local browser installed")
        raise


def test_concurrent_layout_preserves_wrapping_and_blocks_page_scripts():
    def slide(i):
        return measure(f"""
          <div data-node="panel" data-kind="panel" style="height:200px"></div>
          <div data-node="heading" data-kind="text" style="left:{i}px;width:49px">生产管理
编号
{i}</div>
          <script>document.getElementById('slide').replaceChildren()</script>
        """, screenshot=i == 1)

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(slide, range(1, 4)))
    for index, result in enumerate(results, 1):
        assert result["issues"] == []
        text = result["boxes"]["heading"]
        assert text["font"] == 20
        assert text["x"] == index
        assert text["lines"] == ["生产", "管理", "编号", str(index)]
        assert result["boxes"]["panel"]["lines"] == []
    assert Image.open(BytesIO(results[0]["png"])).size == (960, 720)
    assert results[1]["png"] is None


def test_line_boundaries_survive_br_and_inline_elements():
    result = measure('<div data-node="title" data-kind="text">工业<b>制造</b><br>智能分选</div>')
    assert result["boxes"]["title"]["lines"] == ["工业制造", "智能分选"]
    assert not result["issues"]


def test_detects_clipping_scroll_and_text_collisions_with_independent_issues():
    result = measure("""
        <div data-node="outer" data-kind="text" style="left:950px">出界</div>
        <div data-node="tiny" data-kind="text" style="height:26px;overflow:hidden">标题
内容</div>
        <div data-node="duplicate" data-kind="text">重叠</div>
        <div data-node="formula" data-kind="text" style="top:100px">$$x$$</div>
        <div data-node="icon" data-kind="text" style="top:150px">&#xE000;</div>
        <img data-node="image" data-kind="photo" src="https://blocked.invalid/image.png">
    """)
    assert {(issue["code"], issue["element"]) for issue in result["issues"]} == {
        ("outside_page", "outer"), ("page_overflow", "slide"), ("text_overflow", "tiny"),
        ("text_overlap", "duplicate"), ("formula_unrendered", "formula"),
        ("missing_icon_glyph", "icon"), ("missing_image", "image"),
    }
