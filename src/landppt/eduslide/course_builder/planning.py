"""Create and normalize lesson plans."""

from __future__ import annotations

import json
import re
import sys
import time
from typing import Any

from landppt.eduslide.course_builder import api, config
from landppt.eduslide.course_builder.models import Lesson, Slide
from landppt.eduslide.course_builder.sections import safe_name

DISPLAY_LAYOUTS = {
    "cover",
    "concept",
    "visual",
    "steps",
    "compare",
    "example",
    "focus",
    "summary",
}
SOURCE_MARKER_RE = re.compile(
    r"\[教材第\s*\d+\s*页\]|\[教材图片:\s*[^\]]+\]|\[IMAGE:[^\]]+\]",
    re.I,
)


def extract_json(text: str) -> Any:
    text = text.strip()
    fence = chr(96) * 3
    if text.startswith(fence):
        text = text.split("\n", 1)[-1]
    if text.endswith(fence):
        text = text.rsplit(fence, 1)[0].strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    start = min(
        (index for index in (text.find("["), text.find("{")) if index >= 0),
        default=-1,
    )
    if start < 0:
        raise ValueError("LongCat did not return JSON")
    decoder = json.JSONDecoder()
    return decoder.raw_decode(text[start:])[0]


def clean_display_text(value: str) -> str:
    """Remove parser metadata and OCR fragments that must not reach a slide."""
    value = SOURCE_MARKER_RE.sub(" ", value)
    value = re.sub(r"\[[A-Za-z][A-Za-z\s._-]*\d{4}[A-Za-z\s._-]*\]", " ", value)
    value = re.sub(r"\s+", " ", value).strip(" \t\r\n-—:：,，;；")
    return value


def usable_projection_text(value: str, minimum: int = 5) -> bool:
    value = clean_display_text(value)
    letters = len(re.findall(r"[\u4e00-\u9fffA-Za-z]", value))
    chinese = len(re.findall(r"[\u4e00-\u9fff]", value))
    if letters < minimum:
        return False
    if re.search(r"\\(?:begin|end|mathrm|mathbf|frac|text)|[{}_^]{2,}", value) and chinese < 8:
        return False
    return True


def shorten_display_text(value: str, limit: int, suffix: str = "") -> str:
    value = clean_display_text(value)
    if len(value) <= limit:
        return value.rstrip("，、；：。！？")
    candidates = [
        match.end()
        for match in re.finditer(r"[，、；：。！？）)]", value[: limit + 1])
        if match.end() >= max(8, int(limit * 0.55))
    ]
    if candidates:
        value = value[: candidates[-1]].rstrip("，、；：。！？")
    else:
        value = value[:limit].rstrip("（(、，；：。！？ ")
    value = re.sub(r"[（(][^）)]*$", "", value).rstrip()
    value = re.sub(r"\s+[A-Za-z][A-Za-z0-9/-]{0,3}$", "", value).rstrip("，、；：。！？ ")
    return value + suffix if value else clean_display_text(value)[:limit]


def display_title(value: str, fallback: str) -> str:
    lines = [
        clean_display_text(line)
        for line in re.split(r"[\r\n]+", SOURCE_MARKER_RE.sub("", value))
    ]
    lines = [line for line in lines if usable_projection_text(line, 4)]
    lines = [
        line
        for line in lines
        if not re.match(r"^(历史事件|资料|注释|图注|图\s*\d+|表\s*\d+|\d{4}\]?研发)", line)
    ]
    cleaned = lines[0] if lines else clean_display_text(value)
    sentences = [
        clean_display_text(part)
        for part in re.split(r"(?<=[。！？])|[\r\n]+", cleaned)
    ]
    sentences = [
        part
        for part in sentences
        if len(re.findall(r"[\u4e00-\u9fffA-Za-z]", part)) >= 5
    ]
    candidate = sentences[0] if sentences else clean_display_text(fallback)
    candidate = re.sub(
        r"^(如前面讨论的那样|前面的讨论已经|我们再考虑|在前面的内容中|你也许现在要试着|你也许会发现|让我们(?:先)?|我们可以)[，,：:\s]*",
        "",
        candidate,
    )
    candidate = re.sub(r"^\d+(?:\.\d+)*[.、]?\s*", "", candidate)
    candidate = re.sub(r"[（(][A-Za-z][^）)]*[）)]", "", candidate)
    candidate = re.split(r"[。！？；]", candidate, maxsplit=1)[0]
    return shorten_display_text(candidate, 24) or shorten_display_text(fallback, 24) or "本页核心概念"


def fallback_title(block: str, fallback: str) -> str:
    """Pick the first real idea on a page, not a later heading or caption."""
    caption_match = re.search(r"图注:\s*([^\r\n]+)", block)
    if caption_match:
        caption = clean_display_text(caption_match.group(1))
        caption = re.sub(r"^(?:图|表)?\s*\d+(?:[-－]\d+)*\s*", "", caption)
        if usable_projection_text(caption):
            return display_title(caption, fallback)
    raw = SOURCE_MARKER_RE.sub("", block)
    for raw_line in raw.splitlines():
        line = clean_display_text(raw_line)
        if not line or re.match(
            r"^(历史事件|资料|注释|图注|图\s*\d+|表\s*\d+|\d{4}\]?研发)",
            line,
        ):
            continue
        if usable_projection_text(line):
            return display_title(line, fallback)
    return display_title(raw, fallback)


def normalize_slide(
    item: dict[str, Any],
    index: int,
    count: int,
    used_images: set[str],
) -> Slide:
    raw_bullets = item.get("bullets", [])
    bullets = [
        shorten_display_text(str(value), 30)
        for value in raw_bullets
        if clean_display_text(str(value))
    ]
    bullets = [value for value in bullets if value][:4]
    narration = clean_display_text(str(item.get("narration", "")))
    title = display_title(
        str(item.get("title", "")),
        bullets[0] if bullets else "本页核心概念",
    )
    image = clean_display_text(str(item.get("image", ""))) if item.get("image") else None
    if image in used_images:
        image = None
    if image:
        used_images.add(image)
    requested_layout = str(item.get("layout", "")).strip().lower()
    layout = requested_layout if requested_layout in DISPLAY_LAYOUTS else None
    if index == 0:
        layout = "cover"
    elif index == count - 1:
        layout = "summary"
    elif image:
        layout = "visual"
    elif layout == "visual":
        # The model can request an illustration without a matching source figure.
        layout = "concept"
    elif not layout:
        layout = (
            "compare"
            if len(bullets) >= 4
            else "steps"
            if len(bullets) == 3
            else "focus"
            if len(bullets) <= 1
            else "concept"
        )
    return Slide(
        title=title,
        bullets=bullets,
        narration=narration or title,
        image=image,
        layout=layout,
    )


def longcat_lesson(title: str, source: str, api_key: str, model: str) -> Lesson:
    prompt = f"""你是一位擅长教学叙事和演示文稿设计的大学教师。请依据下面教材内容制作一节面向本科生的中文课程。
课程标题：{title}
教学目标：学生在本节结束时能说清核心概念、关键关系和一个实际应用或类比。
叙事要求：按“问题导入 -> 建立整体模型 -> 分解关键概念 -> 解释机制或案例 -> 总结迁移”的顺序组织，前后页面必须连贯。
页面要求：8到10页；第一页 layout 必须是 cover，最后一页必须是 summary；中间按内容选择 concept、visual、steps、compare、example、focus。每页只表达一个主要结论。
文案要求：title 是适合直接投影的结论式标题，18个汉字左右，禁止出现教材页码、制作说明、半截单词和机械章节名；bullets 为2到4个短要点，每个不超过22个汉字；讲稿自然、准确、适合朗读，120到220字；不编造教材未支持的事实。
输出严格 JSON 数组，不要 Markdown。字段为 title、bullets（字符串数组）、narration、layout、image（可选）。仅当教材内容中出现“[教材图片: 路径]”且图片确实有助于当前结论时，image 才能填写其中的原样路径；同一图片最多使用一次，禁止虚构路径。
教材内容：
{source[:30000]}"""
    last_error: Exception | None = None
    for plan_attempt in range(1, config.API_ATTEMPTS + 1):
        response = api.post_with_retries(
            "LongCat",
            f"{config.LONGCAT_BASE_URL.rstrip('/')}/v1/messages",
            headers={
                "Authorization": f"Bearer {api_key}",
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 10000,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=config.LONGCAT_TIMEOUT_SECONDS,
        )
        api.api_error(response, "LongCat")
        try:
            payload = response.json()
            content = payload.get("content", [])
            text = "".join(
                item.get("text", "")
                for item in content
                if item.get("type") == "text"
            )
            raw_slides = extract_json(text)
            if not isinstance(raw_slides, list) or not raw_slides:
                raise ValueError("LongCat returned an empty slide list")
            if not all(
                isinstance(item, dict) and item.get("title") and item.get("narration")
                for item in raw_slides
            ):
                raise ValueError("LongCat returned incomplete slide objects")
            used_images: set[str] = set()
            slides = [
                normalize_slide(item, index, len(raw_slides), used_images)
                for index, item in enumerate(raw_slides)
            ]
            return Lesson(slug=safe_name(title, "lesson"), title=title, slides=slides)
        except (ValueError, TypeError, AttributeError, KeyError) as error:
            last_error = error
            if plan_attempt == config.API_ATTEMPTS:
                break
            delay = min(config.RETRY_BASE_SECONDS * (2 ** (plan_attempt - 1)), 30.0)
            print(
                f"LongCat lesson plan attempt {plan_attempt} returned invalid JSON; retrying in {delay:g}s.",
                file=sys.stderr,
            )
            time.sleep(delay)
    raise RuntimeError(
        f"LongCat returned invalid lesson JSON after {config.API_ATTEMPTS} attempts"
    ) from last_error


def fallback_lesson(title: str, source: str) -> Lesson:
    page_blocks = [
        block.strip()
        for block in re.split(r"(?=\[教材第\s*\d+\s*页\])", source)
        if block.strip()
    ]
    if not page_blocks:
        page_blocks = [source]
    target_pages = min(7, len(page_blocks))
    if target_pages == 1:
        selected = [page_blocks[0]]
    else:
        selected = [
            page_blocks[round(index * (len(page_blocks) - 1) / (target_pages - 1))]
            for index in range(target_pages)
        ]

    slides: list[Slide] = []
    used_images: set[str] = set()
    layout_cycle = ["cover", "concept", "concept", "example", "steps", "compare", "focus"]
    for index, block in enumerate(selected):
        image_match = re.search(r"\[教材图片:\s*([^\]\s]+)", block)
        caption_match = re.search(r"图注:\s*([^\r\n]+)", block)
        image = (
            image_match.group(1)
            if image_match and caption_match and image_match.group(1) not in used_images
            else None
        )
        if image:
            used_images.add(image)
        raw = SOURCE_MARKER_RE.sub("", block)
        cleaned = clean_display_text(raw)
        sentences: list[str] = []
        for raw_line in raw.splitlines():
            line = clean_display_text(raw_line)
            if not line or re.match(r"^(历史事件|资料|注释|图注|图\s*\d+|表\s*\d+)$", line):
                continue
            if re.match(r"^\d+(?:\.\d+)*[.、]?\s*[^。！？]{1,22}$", line):
                continue
            for value in re.split(r"(?<=[。！？；])", line):
                value = clean_display_text(value)
                value = re.sub(r"^\d+(?:\.\d+)*[.、]?\s*", "", value)
                if usable_projection_text(value, 8):
                    sentences.append(value)
        has_caption = bool(caption_match)
        slide_title = (
            fallback_title(block, sentences[0] if sentences else title)
            if has_caption
            else display_title(sentences[0] if sentences else block, title)
        )
        bullets = [shorten_display_text(value, 30) for value in sentences if value]
        bullets = [
            value
            for value in bullets
            if value and value != slide_title and slide_title not in value and value not in slide_title
        ][:4]
        if not bullets and sentences:
            bullets = [shorten_display_text(sentences[0], 28)]
        layout = "visual" if image and index > 0 else layout_cycle[min(index, len(layout_cycle) - 1)]
        slides.append(
            Slide(
                slide_title,
                bullets,
                shorten_display_text(cleaned, 500),
                image,
                layout,
            )
        )

    summary_titles = [slide.title for slide in slides[1:] if slide.title][-4:] or [slides[0].title]
    slides.append(
        Slide(
            title="把核心关系带走",
            bullets=summary_titles,
            narration=(
                "本节课围绕"
                + "、".join(summary_titles)
                + "建立了整体认识。请尝试用自己的语言解释这些概念之间的关系，并说明它们如何共同支撑教材中的系统。"
            ),
            layout="summary",
        )
    )
    slides[0].layout = "cover"
    return Lesson(slug=safe_name(title, "lesson"), title=title, slides=slides)


__all__ = [
    "DISPLAY_LAYOUTS",
    "clean_display_text",
    "display_title",
    "extract_json",
    "fallback_lesson",
    "fallback_title",
    "longcat_lesson",
    "normalize_slide",
    "shorten_display_text",
    "usable_projection_text",
]
