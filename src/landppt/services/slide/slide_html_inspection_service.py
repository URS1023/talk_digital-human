import asyncio
import base64
import json
import logging
import os
import re
import shutil
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from ...api.models import (
    PPTGenerationRequest,
    PPTOutline,
    EnhancedPPTOutline,
    SlideContent,
    PPTProject,
    TodoBoard,
    FileOutlineGenerationResponse,
)
from ...ai import get_ai_provider, get_role_provider, AIMessage, MessageRole
from ...ai.base import TextContent, ImageContent
from ...core.config import ai_config, app_config
from ..runtime.ai_execution import ExecutionContext
from ..prompts import prompts_manager
from ..research.enhanced_research_service import EnhancedResearchService
from ..research.enhanced_report_generator import EnhancedReportGenerator
from ..pyppeteer_pdf_converter import get_pdf_converter
from ..image.image_service import ImageService
from ..image.adapters.ppt_prompt_adapter import PPTSlideContext
from ...utils.thread_pool import run_blocking_io, to_thread


logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from .slide_html_validation_service import SlideHtmlValidationService

_COMPONENT = re.compile(r"(?:^|[-_\s])(?:card|item|feature|panel|tile|step|point|box|column|block)(?:$|[-_\s\d])", re.I)
_HEADING = re.compile(r"(?:^|[-_\s])(?:title|heading|headline|label)(?:$|[-_\s])", re.I)
_INVISIBLE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?![.\d]))", re.I)


class _DuplicateDetector:
    """Find similar visible text across independent components on a single slide."""

    def _classes(self, tag):
        return " ".join(tag.get("class") or [])

    def _component(self, tag):
        return (tag.name in ("article", "li", "section") or tag.get("role") == "listitem"
                or tag.has_attr("data-component") or bool(_COMPONENT.search(self._classes(tag))))

    def _heading(self, tag):
        return tag.name in ("h1", "h2", "h3", "h4", "h5", "h6", "dt") or bool(_HEADING.search(self._classes(tag)))

    def _dom_path(self, node):
        path = []
        while node and node.name not in ("[document]", "html", "body") and len(path) < 6:
            position = 1 + sum(1 for _ in node.find_previous_siblings(node.name))
            item = f"{node.name}:nth-of-type({position})"
            if node.get("id") and re.fullmatch(r"[^\W\d][\w-]*", str(node["id"])):
                path.append("#" + str(node["id"])[:80])
                break
            names = [name for name in node.get("class", []) if re.fullmatch(r"[^\W\d][\w-]*", name)]
            if names:
                item = node.name + "." + names[0][:48] + item[len(node.name):]
            path.append(item)
            node = node.parent
        return " > ".join(reversed(path))

    def _text_similarity(self, left, right):
        from difflib import SequenceMatcher

        if left == right:
            return 1.0
        if 2 * min(len(left), len(right)) < .85 * (len(left) + len(right)):
            return 0.0
        # Character pairs work for both Chinese and languages with word boundaries.
        for value in (left, right):
            if value not in self._pairs:
                self._pairs[value] = {value[i:i+2] for i in range(len(value)-1)}
        a, b = self._pairs[left], self._pairs[right]
        jaccard = len(a & b) / len(a | b)
        if jaccard >= .85 or jaccard < .4 or max(len(left), len(right)) > 400:
            return jaccard
        # A one-character change in a short Chinese heading affects two adjacent pairs.
        matcher = SequenceMatcher(None, left, right, autojunk=False)
        return matcher.ratio() if matcher.quick_ratio() >= .85 else jaccard

    def inspect(self, soup):
        import unicodedata

        def excluded(tag):
            return (tag.name in {"script", "style", "noscript", "template", "footer", "nav", "head", "defs"}
                    or tag.has_attr("hidden") or str(tag.get("aria-hidden", "")).lower() == "true"
                    or _INVISIBLE.search(tag.get("style") or ""))

        self._pairs = {}
        candidates = []
        roots = set()
        # Inspect rendered text only. Avoid matching a parent against its own child,
        # or reporting the same repeated pair once per nested formatting element.
        for tag in soup.find_all(True):
            if len(candidates) >= 180:
                break
            is_component = self._component(tag)
            heading = self._heading(tag)
            if not (heading or is_component or tag.name in ("p", "dd", "text", "blockquote") or
                    (tag.name == "div" and not tag.find(["div", "p", "article", "section", "ul", "ol"]))):
                continue
            if any(excluded(node) for node in (tag, *tag.parents)):
                continue
            parent = next((node for node in tag.parents if self._component(node)
                           and (node.name != "section" or _COMPONENT.search(self._classes(node)))), None)
            root = tag if is_component else (parent or tag)
            parts = []
            for string in tag.find_all(string=True):
                if type(string).__name__ != "NavigableString":
                    continue
                ancestors = []
                for ancestor in string.parents:
                    if ancestor is tag:
                        break
                    ancestors.append(ancestor)
                if any(excluded(node) or (is_component and (self._heading(node) or self._component(node))) for node in ancestors):
                    continue
                parts.append(str(string))
            visible = " ".join(" ".join(parts).split())
            normalized = "".join(c for c in unicodedata.normalize("NFKC", visible).casefold() if c.isalnum())
            if len(normalized) < 12 or len(normalized) > 4096:
                continue
            field = "title" if heading else "body"
            token = (id(root), field, normalized)
            if token in roots:
                continue
            roots.add(token)
            candidates.append((root, tag, field, normalized, visible[:96]))

        issues, pairs = [], set()
        for i, (root, node, field, text, preview) in enumerate(candidates):
            for other_root, other, other_field, other_text, other_preview in candidates[:i]:
                pair = (id(other_root), id(root))
                if field != other_field or root is other_root or pair in pairs:
                    continue
                if any(parent is node for parent in other.parents) or any(parent is other for parent in node.parents):
                    continue
                similarity = self._text_similarity(text, other_text)
                if similarity < .85:
                    continue
                paths = [self._dom_path(other), self._dom_path(node)]
                pairs.add(pair)
                issues.append({
                    "code": "duplicate_component_content", "severity": "medium", "field": field,
                    "similarity": round(similarity, 4),
                    "dom": [{"selector": paths[0], "text": other_preview}, {"selector": paths[1], "text": preview}],
                    "summary": f"{'标题' if field == 'title' else '正文'}「{preview}」与另一组件高度重复（{similarity:.0%}）",
                })
                if len(issues) >= 20:
                    return issues
                break
        return issues


class SlideHtmlInspectionService:
    """Inspect document structure and flag repairable content without altering HTML."""

    def __init__(self, service: 'SlideHtmlValidationService'):
        self._service = service

    def __getattr__(self, name: str):
        return getattr(self._service, name)

    def _extract_style_info(self, html_content: str) -> List[str]:
        """Extract style information from HTML content for consistency reference"""
        import re
        style_info = []
        try:
            bg_colors = re.findall('background[^:]*:\\s*([^;]+)', html_content, re.IGNORECASE)
            if bg_colors:
                style_info.append(f'背景色调：{bg_colors[0][:50]}')
            colors = re.findall('color[^:]*:\\s*([^;]+)', html_content, re.IGNORECASE)
            if colors:
                unique_colors = list(set(colors[:3]))
                style_info.append(f"主要颜色：{', '.join(unique_colors)}")
            fonts = re.findall('font-family[^:]*:\\s*([^;]+)', html_content, re.IGNORECASE)
            if fonts:
                style_info.append(f'字体：{fonts[0][:50]}')
            font_sizes = re.findall('font-size[^:]*:\\s*([^;]+)', html_content, re.IGNORECASE)
            if font_sizes:
                unique_sizes = list(set(font_sizes[:3]))
                style_info.append(f"字体大小：{', '.join(unique_sizes)}")
            border_radius = re.findall('border-radius[^:]*:\\s*([^;]+)', html_content, re.IGNORECASE)
            if border_radius:
                style_info.append(f'圆角样式：{border_radius[0]}')
            box_shadow = re.findall('box-shadow[^:]*:\\s*([^;]+)', html_content, re.IGNORECASE)
            if box_shadow:
                style_info.append(f'阴影效果：{box_shadow[0][:50]}')
            if 'display: flex' in html_content:
                style_info.append('布局方式：Flexbox布局')
            elif 'display: grid' in html_content:
                style_info.append('布局方式：Grid布局')
            paddings = re.findall('padding[^:]*:\\s*([^;]+)', html_content, re.IGNORECASE)
            if paddings:
                style_info.append(f'内边距：{paddings[0]}')
        except Exception as e:
            logger.warning(f'Error extracting style info: {e}')
        return style_info[:8]

    def _validate_html_completeness(self, html_content: str) -> Dict[str, Any]:
        """
                    Validate HTML format correctness and tag closure using BeautifulSoup and lxml.
        
                    This validator checks for:
                    1. Presence of essential elements (<!DOCTYPE>, <html>, <head>, <body>) as warnings
                    2. Correct structural order (<head> before <body>) as a warning
                    3. Well-formedness and tag closure using strict parsing, reported as errors
                    4. Unescaped special characters ('<' or '>') in text content as a warning
        
                    Returns:
                        Dict with 'is_complete', 'errors', 'warnings', 'missing_elements' keys
                    """
        from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning
        import warnings
        validation_result = {'is_complete': False, 'errors': [], 'warnings': [], 'missing_elements': [],
                             'issues': [], 'needs_repair': False}
        if not html_content or not html_content.strip():
            validation_result['errors'].append('HTML内容为空或仅包含空白字符')
            return validation_result
        self._check_html_well_formedness(html_content, validation_result)
        try:
            with warnings.catch_warnings():
                warnings.filterwarnings('ignore', category=MarkupResemblesLocatorWarning)
                try:
                    soup = BeautifulSoup(html_content, 'lxml')
                except:
                    soup = BeautifulSoup(html_content, 'html.parser')
            if not html_content.strip().lower().startswith('<!doctype'):
                validation_result['missing_elements'].append('doctype')
            essential_tags = {'html', 'head', 'body'}
            for tag_name in essential_tags:
                if not soup.find(tag_name):
                    validation_result['missing_elements'].append(tag_name)
            head_tag = soup.find('head')
            body_tag = soup.find('body')
            if head_tag and body_tag:
                if not body_tag.find_previous_sibling('head'):
                    validation_result['warnings'].append('HTML结构顺序不正确：<body>标签出现在<head>标签之前')
            text_content = soup.get_text()
            if '<' in text_content or '>' in text_content:
                validation_result['warnings'].append("文本内容中可能包含未转义的特殊字符（'<'或'>'）")
            issues = _DuplicateDetector().inspect(soup)
            validation_result['issues'] = issues
            validation_result['needs_repair'] = bool(issues)
            for issue in issues:
                selectors = " / ".join(item["selector"] for item in issue["dom"])
                validation_result['warnings'].append(
                    f"{issue['code']}: {issue['summary']} [{selectors}]"
                )
        except Exception as e:
            validation_result['errors'].append(f'BeautifulSoup解析过程中发生意外错误: {e}')
        validation_result['is_complete'] = len(validation_result['errors']) == 0
        return validation_result

    def _check_html_well_formedness(self, html_content: str, validation_result: Dict[str, Any]) -> None:
        """
                    Check tag closure and truncation with an HTML5-aware parser.

                    Deliberately does NOT use lxml's strict parser: libxml2 only knows
                    HTML 4.0, so it rejects <header>/<section>/<svg>/<canvas> — which the
                    generation prompts explicitly ask for — while accepting documents
                    truncated mid-sentence. Modifies validation_result in place.
                    """
        from .html_structure import analyze_html_structure, describe_structure_errors

        try:
            report = analyze_html_structure(html_content)
            validation_result['errors'].extend(describe_structure_errors(report))
            validation_result['is_truncated'] = report.is_truncated
        except Exception as e:
            logger.warning(f'HTML structure analysis failed: {e}')
            self._basic_html_syntax_check(html_content, validation_result)

    def _auto_fix_html_with_parser(self, html_content: str) -> str:
        """
                    Close tags that were left open, without re-serialising the document.

                    A previous version round-tripped through lxml's recovery parser. That
                    lowercased camelCase SVG attributes (viewBox -> viewbox, breaking
                    scaling) and re-flowed whitespace, so the output always differed from
                    the input — which callers then mistook for "the fix worked".

                    Returns the repaired HTML, or the original when nothing can be fixed.
                    """
        from .html_structure import analyze_html_structure

        try:
            report = analyze_html_structure(html_content)
            if report.is_well_formed:
                logger.debug('HTML 已经是有效的，无需修复')
                return html_content

            # Only unclosed tags are mechanically repairable: append the missing
            # end tags in reverse order. Stray end tags and mid-tag truncation
            # need a regeneration, so leave those for the caller to retry.
            if report.trailing_fragment or report.stray_end_tags or not report.unclosed_tags:
                return html_content

            fixed_html = html_content.rstrip()
            for tag in report.unclosed_tags:
                fixed_html += f'</{tag}>'

            repaired_report = analyze_html_structure(fixed_html)
            if not repaired_report.is_well_formed:
                logger.info('自动补全标签后仍不合法，保留原始 HTML')
                return html_content

            logger.info(
                '自动补全了 %d 个未闭合标签: %s',
                len(report.unclosed_tags), report.unclosed_tags
            )
            return fixed_html
        except Exception as e:
            logger.warning(f'解析器自动修复失败: {str(e)}')
            return html_content

    def _basic_html_syntax_check(self, html_content: str, validation_result: Dict[str, Any]) -> None:
        """
                    Basic HTML syntax checking when lxml is not available.
                    Uses regex patterns to detect common HTML syntax errors.
                    """
        import re
        from collections import Counter
        malformed_tags = re.findall('<[^>]*<[^>]*>', html_content)
        if malformed_tags:
            validation_result['errors'].append('发现格式错误的标签')
        critical_tags = {'html', 'head', 'body', 'div', 'p', 'span'}
        open_tags = re.findall('<([a-zA-Z][a-zA-Z0-9]*)[^>]*>', html_content)
        close_tags = re.findall('</([a-zA-Z][a-zA-Z0-9]*)>', html_content)
        self_closing_tags = {'meta', 'link', 'img', 'br', 'hr', 'input', 'area', 'base', 'col', 'embed', 'source', 'track', 'wbr'}
        open_tags_filtered = [tag.lower() for tag in open_tags if tag.lower() in critical_tags and tag.lower() not in self_closing_tags]
        close_tags_lower = [tag.lower() for tag in close_tags if tag.lower() in critical_tags]
        open_tag_counts = Counter(open_tags_filtered)
        close_tag_counts = Counter(close_tags_lower)
        unclosed_critical_tags = []
        for tag, open_count in open_tag_counts.items():
            close_count = close_tag_counts.get(tag, 0)
            if open_count > close_count:
                unclosed_critical_tags.append(f'{tag}({open_count - close_count}个未闭合)')
        if unclosed_critical_tags:
            validation_result['errors'].append(f"未闭合的关键HTML标签: {', '.join(unclosed_critical_tags)}")
