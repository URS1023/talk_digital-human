"""Programmatic duplicate findings should reach deck diagnostics without invalidating HTML."""
import pytest
from bs4 import BeautifulSoup

from landppt.services.slide.edit_agent.deck import _inspect
from landppt.services.slide.slide_html_inspection_service import SlideHtmlInspectionService
from landppt.services.slide.slide_html_validation_service import SlideHtmlValidationService

TEXT = "每周整理项目进度并向全体成员同步里程碑"


def inspect(body):
    source = f"<!doctype html><html><head><title>标题</title></head><body>{body}</body></html>"
    return SlideHtmlValidationService(None)._validate_html_completeness(source)


@pytest.mark.parametrize("tag", ["li", "article", "section", 'div class="feature-card"', 'div role="listitem"'])
def test_duplicate_blocks_produce_selector_summaries_and_keep_valid_structure(tag):
    end = tag.split()[0]
    source = f'<main><{tag}><span>{TEXT}</span></{end}><{tag}>{TEXT}。</{end}></main>'
    report = inspect(source)
    assert report["is_complete"] and not report["errors"]
    assert report["needs_repair"] and len(report["issues"]) == 1
    item = report["issues"][0]
    assert item["code"] == "duplicate_component_content" and item["severity"] == "medium"
    assert item["field"] == "body" and item["similarity"] == 1
    assert "duplicate_component_content" in report["warnings"][0]
    parsed = BeautifulSoup(source, "html.parser")
    nodes = [parsed.select_one(part["selector"]) for part in item["dom"]]
    assert nodes[0] is not nodes[1] and all(TEXT in node.get_text() for node in nodes)
    assert "组件内容重复" in _inspect({0: {"html_content": source}}, [0])[0][0]


def test_titles_can_repeat_with_different_bodies_and_text_can_repeat_under_different_titles():
    first = "<article id='a'><h3>理解光的折射与反射的基本规律</h3><p>定义</p></article>"
    second = "<article id='b'><h3>理解光的折射和反射的基本规律</h3><p>例题</p></article>"
    finding = inspect(first + second)["issues"][0]
    assert finding["field"] == "title" and .85 <= finding["similarity"] < 1
    assert finding["dom"][0]["selector"].startswith("#a > ")
    source = f"<article><h3>信息收集</h3><p>{TEXT}</p></article><article><h3>整理需求</h3><p>{TEXT}</p></article>"
    assert inspect(source)["issues"][0]["field"] == "body"


def test_normalization_supports_fullwidth_latin_whitespace_and_nested_markup():
    source = ('<ul><li>ＡＢＣ <b>Project</b> plan of the week!</li>'
              '<li>abc project plan<br>of the WEEK.</li></ul>')
    assert inspect(source)["issues"][0]["similarity"] == 1


@pytest.mark.parametrize("body", [
    "<ul><li>了解更多</li><li>了解更多</li></ul>",
    f"<div class='card'><div><p><span>{TEXT}</span></p></div></div>",
    f"<p>{TEXT}</p><p hidden>{TEXT}</p>",
    f"<p>{TEXT}</p><article aria-hidden='true'><p>{TEXT}</p></article>",
    f"<p>{TEXT}</p><footer><div>{TEXT}</div></footer>",
    f"<p>{TEXT}</p><div style='display: none !important'>{TEXT}</div>",
    f"<p>{TEXT}</p><script>{TEXT}</script><template><p>{TEXT}</p></template>",
    "<article>确定当前的教学进度并列出考试涉及的重点</article><article>确定明天的活动场地并检查相关的消防设施</article>",
])
def test_hidden_short_nested_and_unrelated_text_never_triggers(body):
    report = inspect(body)
    assert not report["issues"] and not report["needs_repair"] and report["is_complete"]


def test_duplicate_scope_does_not_cross_pages_or_swallow_truncated_input():
    source = f"<article>{TEXT}</article>"
    assert _inspect({0: {"html_content": source}, 1: {"html_content": source}}, [0, 1]) == {0: [], 1: []}
    report = SlideHtmlInspectionService(None)._validate_html_completeness(source + "<div><span>incomplete")
    assert report["errors"] and not report["is_complete"]


def test_repeated_collection_has_bounded_diagnostics():
    report = inspect("<ul>" + (f"<li>{TEXT}</li>" * 500) + "</ul>")
    assert 1 <= len(report["issues"]) <= 20
