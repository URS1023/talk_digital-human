"""Split MinerU output into chapter-based lesson inputs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def safe_name(value: str, fallback: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" ._")
    return value[:80] or fallback


def markdown_sections(markdown: str, max_lessons: int | None) -> list[tuple[str, str]]:
    """Split textbook Markdown using chapter headings."""
    lines = markdown.splitlines()
    sections: list[tuple[str, list[str]]] = []
    current_title = "课程导读"
    current: list[str] = []
    pattern = re.compile(r"^#{1,2}\s+(?:第\s*\d+\s*章|Chapter\s+\d+|CHAPTER\s+\d+|\d+\.)?\s*(.+?)\s*$")
    for line in lines:
        match = pattern.match(line)
        title = match.group(1).strip() if match else ""
        if match and ("第" in line and "章" in line or re.search(r"chapter|^#\s*\d+\.", line, re.I)):
            if current:
                sections.append((current_title, current))
            current_title, current = title, [line]
        else:
            current.append(line)
    if current:
        sections.append((current_title, current))
    result = [
        (title, "\n".join(body).strip())
        for title, body in sections
        if len("\n".join(body).strip()) > 300
    ]
    return result[:max_lessons] if max_lessons else result


def chapter_number(text: str) -> int | None:
    match = re.search(r"(?:第\s*|chapter\s+)(\d{1,2})\s*(?:章)?", text, re.I)
    return int(match.group(1)) if match else None


def content_list_sections(
    source: Path,
    pages_per_lesson: int,
    max_lessons: int | None,
) -> list[tuple[str, str]]:
    """Build lesson input from MinerU's page-indexed content list."""
    content_path = source.with_name(f"{source.stem}_content_list.json")
    if not content_path.is_file():
        return []
    try:
        items = json.loads(content_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    by_page: dict[int, list[dict[str, Any]]] = {}
    for item in items:
        page = item.get("page_idx")
        if isinstance(page, int):
            by_page.setdefault(page, []).append(item)

    groups: list[tuple[int, list[str]]] = []
    chapter: int | None = None
    texts: list[str] = []
    for page in sorted(by_page):
        page_items = by_page[page]
        marker_text = "\n".join(
            str(item.get("text", ""))
            for item in page_items
            if item.get("type") in {"header", "title"}
        )
        found_chapter = chapter_number(marker_text)
        if found_chapter is not None and (chapter is None or found_chapter > chapter):
            if chapter is not None and texts:
                groups.append((chapter, texts))
            chapter, texts = found_chapter, []
        if chapter is None:
            continue
        page_parts = [
            str(item.get("text", "")).strip()
            for item in page_items
            if item.get("type") in {"text", "title", "equation", "table"}
            and str(item.get("text", "")).strip()
        ]
        page_parts.extend(
            "[教材图片: "
            + str(item.get("img_path"))
            + (
                " 图注: " + " ".join(str(value) for value in item.get("image_caption", []))
                if item.get("image_caption")
                else ""
            )
            for item in page_items
            if item.get("type") == "image" and item.get("img_path")
        )
        page_text = "\n".join(page_parts)
        if page_text:
            texts.append(f"[教材第 {page + 1} 页]\n{page_text}")
    if chapter is not None and texts:
        groups.append((chapter, texts))

    lessons: list[tuple[str, str]] = []
    for number, pages in groups:
        chunk_size = pages_per_lesson if pages_per_lesson > 0 else len(pages)
        chunk_count = (len(pages) + chunk_size - 1) // chunk_size
        for index in range(chunk_count):
            chunk = pages[index * chunk_size : (index + 1) * chunk_size]
            suffix = f"（{index + 1}/{chunk_count}）" if chunk_count > 1 else ""
            lessons.append((f"第{number}章{suffix}", "\n\n".join(chunk)))
    return lessons[:max_lessons] if max_lessons else lessons


def lesson_sections(
    source: Path,
    markdown: str,
    pages_per_lesson: int,
    max_lessons: int | None,
) -> list[tuple[str, str]]:
    return content_list_sections(source, pages_per_lesson, max_lessons) or markdown_sections(
        markdown,
        max_lessons,
    )


__all__ = [
    "chapter_number",
    "content_list_sections",
    "lesson_sections",
    "markdown_sections",
    "safe_name",
]
