"""Turn a generated lesson into editable native slide layers, retaining its source references."""

from __future__ import annotations

import html
import json
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE

from ..courseware.service import artwork, create_deck


def _color(color, fallback: str) -> str:
    try:
        return f"#{color.rgb}"
    except (ValueError, AttributeError, TypeError):
        return fallback


def _slide_html(slide, sx: float, sy: float) -> str:
    background = _color(slide.background.fill.fore_color, "#ffffff")
    layers = [
        '<!doctype html><html lang="zh"><head><meta charset="utf-8"></head><body style="margin:0">'
        '<div class="slide" style="position:relative;width:1280px;height:720px;overflow:hidden;'
        f'background:{background};font-family:Microsoft YaHei,sans-serif">'
    ]
    for shape in slide.shapes:
        pos = (f"position:absolute;left:{shape.left*sx:.2f}px;top:{shape.top*sy:.2f}px;"
               f"width:{shape.width*sx:.2f}px;height:{shape.height*sy:.2f}px;")
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            mime, data = artwork(shape.image.blob)
            layers.append(f'<img alt="教材原图" style="{pos}" src="data:{mime};base64,{data}">')
        elif shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
            fill = _color(shape.fill.fore_color, "transparent")
            special = {MSO_SHAPE.OVAL: "border-radius:50%;",
                       MSO_SHAPE.CHEVRON: "clip-path:polygon(0 0,60% 0,100% 50%,60% 100%,0 100%,40% 50%);"}.get(shape.auto_shape_type, "")
            layers.append(f'<div style="{pos}background:{fill};{special}"></div>')
        elif shape.has_text_frame and shape.text:
            paragraphs = shape.text_frame.paragraphs
            font = paragraphs[0].font
            size = font.size.pt / .75 if font.size else 22
            family = "SimSun,serif" if font.name == "SimSun" else "Microsoft YaHei,sans-serif"
            color = _color(font.color, "#173355")
            text = "<br>".join(html.escape(p.text) for p in paragraphs)
            layers.append(f'<div style="{pos}font-family:{family};font-size:{size:g}px;'
                          f'line-height:{size+9:g}px;color:{color};white-space:pre">{text}</div>')
    return "".join(layers) + "</div></body></html>"


def register_lesson(user_id: int, book_id: str, work: Path, number: int) -> str:
    folder = work / f"lesson-{number:03}"
    plan = json.loads((folder / "lesson.json").read_text(encoding="utf-8"))
    deck = Presentation(folder / "lesson.pptx")
    if not plan["slides"] or len(plan["slides"]) != len(deck.slides):
        raise ValueError("课次讲稿与课件页数不一致")
    sx, sy = 1280 / deck.slide_width, 720 / deck.slide_height
    pages = [
        {"title": spec["title"], "html": _slide_html(slide, sx, sy), "script": spec.get("narration", ""),
         "points": spec.get("bullets") or [], "metadata": {"book_id": book_id, "job_id": work.name,
         "lesson_number": number, "source_pages": spec.get("source_pages") or []}}
        for spec, slide in zip(plan["slides"], deck.slides)
    ]
    return create_deck(user_id, plan["title"], pages, source_kind="textbook",
                       source_id=f"{book_id}:{work.name}:{number}")
