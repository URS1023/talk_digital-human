"""Fill selected native PowerPoint model pages, retaining their masters and artwork."""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

import pymupdf
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_AUTO_SIZE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Pt

from ppt_backend import pdf_lock
from ppt_backend.models import Slide, Template
from ppt_backend.native_masters import NATIVE_PAGES, ROLES, master_file, powerpoint_pdf
from ppt_backend.render import Box, Text, _add_text, _picture_pptx, _ppt_chart, _ppt_table


@dataclass(frozen=True)
class Slot:
    field: str
    value: str
    box: Box


# The Gorden builder preserves these native shape identifiers. Other packs
# use named placeholders or expose their native carriers by reading order.
GORDEN_SLOTS = {
    0: (68, 67, (21, 29, 25, 19, 23, 27)),
    1: (42, 25, (15, 77, 89)),
    3: (2, None, (147, 3, 10, 22)),
    4: (158, 195, (106, 108, 110, 112)),
    5: (2, 86, (154, 180, 167, 88)),
}
GORDEN_POINT_LABELS = {
    0: (22, 30, 26, 20, 24, 28),
    1: (62, 74, 84),
    3: (148, 4, 11, 23),
    4: (107, 109, 111, 113),
    5: (153, 179, 166, 89),
}
GORDEN_NUMERALS = {3: (149, 5, 12, 24), 5: (47, 83, 81, 79, 44)}


def _shapes(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _shapes(shape.shapes)
        else:
            yield shape


def _box(shape) -> Box:
    return Box(shape.left.pt, shape.top.pt, shape.width.pt, shape.height.pt)


def _clone(prs, source):
    result = prs.slides.add_slide(source.slide_layout)
    src, dst = source._element.cSld, result._element.cSld
    # add_slide has already initialized the shape collection against this tree.
    # Keep its root so subsequent edits affect the XML that will be saved.
    dst.spTree[:] = [deepcopy(shape) for shape in src.spTree]
    background = src.find(qn("p:bg"))
    if background is not None:
        dst.insert(0, deepcopy(background))
    rels = {}
    for old, rel in source.part.rels.items():
        if rel.reltype not in {RT.SLIDE_LAYOUT, RT.NOTES_SLIDE}:
            rels[old] = result.part.relate_to(rel.target_ref, rel.reltype, is_external=True) if rel.is_external else (
                result.part.relate_to(rel.target_part, rel.reltype))
    namespace = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    for node in result._element.iter():
        for key, value in list(node.attrib.items()):
            if key.startswith(namespace) and value in rels:
                node.set(key, rels[value])
    return result


def _replace(shape, value: str) -> None:
    frame = shape.text_frame
    first = frame.paragraphs[0]
    run = first.runs[0] if first.runs else first.add_run()
    for previous in first.runs[1:]:
        previous.text = ""
    for paragraph in frame.paragraphs[1:]:
        parent = paragraph._p.getparent()
        parent.remove(paragraph._p)
    run.text = value.replace("\n", "  ")
    frame.word_wrap = True
    if value:
        frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE


def _prototype(prs, theme: Template, slide: Slide):
    position = NATIVE_PAGES[theme.id][ROLES.index(slide.layout)] - 1
    if slide.layout == "content" and not (slide.chart or slide.table) and theme.id in {
        "style-cyber-consulting", "style-pengyuyan-consulting", "style-pengyuyan-matrix",
    } and len(prs.slides) >= 4:
        position = 3  # Native qualitative evidence page from the same master.
    if theme.id == "style-gorden-native" and slide.layout == "content":
        position = 1 if slide.visual in {"steps", "timeline"} else 3 if len(slide.bullets) >= 4 else 4
    elif theme.id == "style-ppt-master" and slide.layout == "content":
        position = {"timeline": 13, "steps": 13, "cards": 11, "split": 3, "focus": 10}.get(slide.visual, 1)
        if slide.chart or slide.table:
            position = 18 if slide.chart else 19
    elif theme.id == "style-ppt-master-report" and slide.layout == "content":
        position = {"timeline": 9, "steps": 9, "cards": 5, "split": 4}.get(slide.visual, 3)
        if slide.chart or slide.table:
            position = 7 if slide.chart else 8
    elif theme.id == "style-ppt-master-editorial" and slide.layout == "content" and slide.visual == "split":
        position = 3
    return position, prs.slides[position]


def _extract_slots(shapes, theme: Template, position: int, width: float, height: float):
    candidates = [shape for shape in shapes if shape.has_text_frame and shape.text.strip()]
    by_name = {shape.name.casefold(): shape for shape in candidates}
    by_id = {shape.shape_id: shape for shape in candidates}
    if theme.id == "style-gorden-native" and position in GORDEN_SLOTS:
        title, subtitle, points = GORDEN_SLOTS[position]
        return by_id.get(title), by_id.get(subtitle), [by_id[i] for i in points if i in by_id]
    title = by_name.get("title") or next((s for s in candidates if "title-slot" in s.name and "left" not in s.name
                                         and "right" not in s.name), None)
    subtitle = by_name.get("subtitle") or next((s for s in candidates if any(
        tag in s.name for tag in ("subtitle-slot", "contact-slot", "desc-slot"))), None)
    if not title and candidates:
        title = min(candidates, key=lambda s: (round(s.top.pt / 18), -s.width.pt, s.left.pt))
    points = [shape for name, shape in by_name.items() if re.fullmatch(r"bullet\d+", name)]
    if not points:
        points = [shape for shape in candidates if shape is not title and shape is not subtitle and shape.width.pt > width * .14
                  and shape.height.pt >= 15 and shape.top.pt < height * .89]
        points.sort(key=lambda s: (round(s.top.pt / 20), s.left.pt))
    return title, subtitle, points[:6]


def _footer(page, model: Slide, width: float, height: float, theme: Template) -> None:
    if model.web_references:
        strip = page.shapes.add_textbox(Pt(0), Pt(height - 14), Pt(width), Pt(14))
        strip.fill.solid()
        strip.fill.fore_color.rgb = RGBColor(248, 249, 252)
    for index, ref in enumerate(model.web_references[:2]):
        host = urlsplit(ref.url).hostname or ""
        x = width * (.04 + index * .46)
        source = f"{ref.title[:25]} · {host[:27]}"
        _add_text(page, Text(Box(x, height - 12, width * .42, 10), [source], 8, "#193955", link=ref.url), theme.font)


def _gorden_labels(model: Slide, position: int, details: list[str]) -> dict[int, tuple[str, str]]:
    labels = []
    for index, value in enumerate(details, 1):
        first = re.split(r"[：:，,。；;]", value, maxsplit=1)[0].strip()
        labels.append(first if 2 <= len(first) <= 9 else f"{index:02d}")
    values = dict(zip(GORDEN_POINT_LABELS.get(position, ()), labels))
    values.update({shape_id: str(index) for index, shape_id in enumerate(GORDEN_NUMERALS.get(position, ()), 1)})
    if position == 0:
        values[2] = "主题概览" if model.layout == "cover" else "议题概览"
        values[69] = "主要议题"
        if len(details) > 3:
            values[70] = "延伸议题"
    elif position == 1:
        values.update({14: "演进阶段" if model.visual == "timeline" else "关键要点", 23: "页内小结"})
    elif position == 4:
        values[196] = "关键判断"
        values.update(zip((372, 376, 380, 384), [f"要点 {index:02d}" for index in range(1, len(details) + 1)]))
    elif position == 5:
        values[203] = "结论与建议"
        values[87] = "本页结论"
        if model.decision:
            values.update({211: "行动建议", 214: model.decision})
    return {shape_id: ("", value) for shape_id, value in values.items()}


def _fill(page, model: Slide, theme: Template, position: int, width: float, height: float,
          images: dict[str, bytes]) -> list[Slot]:
    shapes = list(_shapes(page.shapes))
    title, subtitle, points = _extract_slots(shapes, theme, position, width, height)
    picture_slot = next((shape for shape in shapes if "picture-slot" in shape.name), None) if model.image else None
    exhibit = next((_box(shape) for shape in shapes if shape.has_chart or shape.has_table), None)
    if picture_slot is not None:
        exhibit = _box(picture_slot)
    if not exhibit and (model.chart or model.table or model.image):
        exhibit = Box(width * .55, height * .30, width * .39, height * .53)
        points = [shape for shape in points if shape.left.pt + shape.width.pt <= exhibit.x + 1]
    fields = {}
    if title is not None:
        fields[title.shape_id] = ("title", model.title)
    if subtitle is not None and model.subtitle:
        fields[subtitle.shape_id] = ("subtitle", model.subtitle)
    details = list(model.bullets)
    if title is None or (not subtitle and model.subtitle) or len(points) < len(details):
        free = exhibit or Box(width * .07, height * .26, width * .86, height * .62)
        if exhibit and (model.chart or model.table or model.image):
            free = Box(width * .06, height * .33, width * .43, height * .52)
        if not points and details:
            row_height = min(43, free.height / len(details))
            for i, value in enumerate(details):
                point_box = Box(free.x, free.y + i * row_height, free.width, row_height - 2)
                box = page.shapes.add_textbox(Pt(point_box.x), Pt(point_box.y), Pt(point_box.width), Pt(point_box.height))
                box.text_frame.paragraphs[0].add_run().font.size = Pt(16)
                points.append(box)
                shapes.append(box)
    used = min(len(details), len(points))
    for i, shape in enumerate(points[:used]):
        value = "\n".join(details[i:]) if i == used - 1 else details[i]
        fields[shape.shape_id] = (f"bullet{i}", value)
    if theme.id == "style-gorden-native":
        fields.update(_gorden_labels(model, position, details))
        if position == 1:
            remove = {27, 117, 118, 119, 120, 121, 122, 123}
            for shape in list(shapes):
                if shape.shape_id in remove:
                    shape._element.getparent().remove(shape._element)
                    shapes.remove(shape)
    slots = []
    for shape in shapes:
        if shape.has_chart or shape.has_table:
            shape._element.getparent().remove(shape._element)
        elif shape.has_text_frame:
            field, text = fields.get(shape.shape_id, ("", ""))
            if text or shape.text:
                _replace(shape, text)
            if field:
                area = _box(shape)
                if field.startswith("bullet") and "\n" in text:
                    lines = text.splitlines()
                    row = area.height / len(lines)
                    offset = int(field.removeprefix("bullet"))
                    slots.extend(Slot(f"bullet{offset + i}", line, Box(area.x, area.y + row * i, area.width, row))
                                 for i, line in enumerate(lines))
                else:
                    slots.append(Slot(field, text, area))
    if title is None:
        area = Box(width * .06, height * .05, width * .88, height * .16)
        _add_text(page, Text(area, [model.title], 32, theme.foreground, bold=True), theme.font)
        slots.append(Slot("title", model.title, area))
    if subtitle is None and model.subtitle:
        area = Box(width * .06, height * .184, width * .88, height * .06)
        _add_text(page, Text(area, [model.subtitle], 14, theme.foreground), theme.font)
        slots.append(Slot("subtitle", model.subtitle, area))
    if exhibit and model.chart:
        _ppt_chart(page, exhibit, model.chart, theme)
    elif exhibit and model.table:
        _ppt_table(page, exhibit, model.table, theme)
    elif exhibit and model.image:
        _picture_pptx(page, exhibit, images[model.image.asset_id], model)
        if picture_slot is not None:
            picture_slot._element.addnext(page.shapes[-1]._element)
    _footer(page, model, width, height, theme)
    return slots


def build_native(root: Path, models: list[Slide], theme: Template, images: dict[str, bytes], title: str,
                 include_notes: bool = True) -> tuple[bytes, list[list[Slot]]]:
    source = master_file(root, theme.id)
    prs = Presentation(source)
    width, height = prs.slide_width.pt, prs.slide_height.pt
    original = list(prs.slides._sldIdLst)
    regions = []
    prs.core_properties.title = title
    from ppt_backend import gorden,gorden_native
    for number,model in enumerate(models,1):
        if theme.id in gorden.catalog():
            selected=gorden.select_page(theme.id,model,number)
            index=selected["slide_number"]-1
            prototype=prs.slides[index]
        else:
            index, prototype = _prototype(prs, theme, model)
        target = _clone(prs, prototype)
        if theme.id in gorden.catalog():
            regions.append(gorden_native.fill(target,model,theme,number,width,height,images))
        else:
            regions.append(_fill(target, model, theme, index, width, height, images))
        if include_notes:
            refs = "\n".join(ref.url for ref in model.web_references)
            target.notes_slide.notes_text_frame.text = "\n\n".join(filter(None, (model.notes, refs)))
    for item in original:
        prs.part.drop_rel(item.rId)
        prs.slides._sldIdLst.remove(item)
    active = {item.rId for item in prs.slides._sldIdLst}
    for rid, relation in list(prs.part.rels.items()):
        if relation.reltype == RT.SLIDE and rid not in active:
            prs.part.drop_rel(rid)
    output = BytesIO()
    prs.save(output)
    return output.getvalue(), regions


@lru_cache(maxsize=18)
def _native_png(pdf: bytes) -> tuple[bytes, float, float]:
    with pdf_lock, pymupdf.open(stream=pdf, filetype="pdf") as document:
        page = document[0]
        w, h = page.rect.width, page.rect.height
        scale = 1280 / w
        return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png"), w, h


def native_png(pptx: bytes) -> bytes:
    return _native_png(powerpoint_pdf(pptx))[0]


def slide_preview(root: Path, master: Path, model: Slide, theme: Template, images: dict[str, bytes]) -> bytes:
    key = sha256(f"7/{master.stat().st_mtime_ns}/{theme.id}/{model.model_dump_json()}".encode()).hexdigest()
    cache = root / "native-skill-masters" / theme.id / "previews" / f"{key}.png"
    if cache.is_file():
        return cache.read_bytes()
    pptx, _ = build_native(root, [model], theme, images, model.title, False)
    preview = native_png(pptx)
    cache.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=cache.parent, suffix=".png", delete=False) as pending:
        pending.write(preview)
    try:
        Path(pending.name).replace(cache)
    finally:
        Path(pending.name).unlink(missing_ok=True)
    return preview


def native_editor(slots: list[Slot], image_url: str) -> str:
    elements = []
    for slot in slots:
        b = slot.box
        css = f"left:{b.x * 4 / 3:.1f}px;top:{b.y * 4 / 3:.1f}px;width:{b.width * 4 / 3:.1f}px;height:{b.height * 4 / 3:.1f}px"
        element = "h1" if slot.field == "title" else "p"
        elements.append(f'<{element} data-slide-text="{slot.field}" style="{css}">{escape(slot.value)}</{element}>')
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>'
            'html,body{margin:0;width:1280px;height:720px}body{position:relative;overflow:hidden}'
            'img{position:absolute;width:100%;height:100%;pointer-events:none}'
            'h1,p{position:absolute;color:transparent;cursor:text;margin:0;overflow-wrap:anywhere;font:20px "Microsoft YaHei",sans-serif}'
            'h1{z-index:1}[contenteditable="true"]{z-index:2;background:#fff;color:#142128;outline:2px solid #345aae}</style></head>'
            f'<body><img src="{escape(image_url, quote=True)}" alt="原生 PPTX 幻灯片">{"".join(elements)}</body></html>')
