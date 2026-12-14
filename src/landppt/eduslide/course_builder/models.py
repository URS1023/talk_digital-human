"""Course plan data models."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Slide:
    title: str
    bullets: list[str]
    narration: str
    image: str | None = None
    layout: str | None = None
    key_message: str = ''
    source_pages: list[int] = field(default_factory=list)
    visual_items: list[dict] = field(default_factory=list)


@dataclass
class Lesson:
    slug: str
    title: str
    slides: list[Slide]


__all__ = ["Lesson", "Slide"]
