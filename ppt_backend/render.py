"""Render one structured presentation model to editable PPTX and fixed-layout formats."""

from __future__ import annotations

import io
import os
import re
import base64
from functools import lru_cache
from dataclasses import dataclass, replace
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

import pymupdf
from PIL import Image, ImageOps
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_DATA_LABEL_POSITION, XL_TICK_MARK
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt

from ppt_backend import pdf_lock
from ppt_backend.deck_skills import CYBER_STYLE, GORDEN_STYLE, MASTER_STYLE, PENGYUYAN_STYLE, SKILL_STYLES
from ppt_backend.models import CanvasText, Chart, Ratio, Slide, Table, Template
from ppt_backend.storage import Problem

FONT = pymupdf.Font("cjk")
# Two CSS pixels cover rounding when converting measured DOM rectangles to
# normalized slide coordinates, then to PDF or PowerPoint points.
CANVAS_TOLERANCE = 1.5
MIME_TYPES = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf": "application/pdf", "png": "application/zip", "notes": "text/plain; charset=utf-8",
}
EXTENSIONS = {"pptx": "pptx", "pdf": "pdf", "png": "zip", "notes": "txt", "mp4": "mp4"}


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    width: float
    height: float

    @property
    def rect(self) -> pymupdf.Rect:
        return pymupdf.Rect(self.x, self.y, self.x + self.width, self.y + self.height)


@dataclass(frozen=True)
class Text:
    box: Box
    lines: list[str]
    size: float
    color: str
    bold: bool = False
    field: str = ""
    value: str = ""
    link: str = ""


@dataclass(frozen=True)
class Panel:
    box: Box
    color: str
    shape: str = "rect"

    @property
    def radius(self) -> float:
        return min(9, min(self.box.width, self.box.height) * .16)

    @property
    def arrow_depth(self) -> float:
        return min(self.box.width * .3, self.box.height * .5)

    def polygon(self) -> list[tuple[float, float]]:
        """Use the same vertices in CSS and PDF as the editable PowerPoint shapes."""
        if self.shape == "triangle":
            return [(.5, 0), (1, 1), (0, 1)]
        inset = self.arrow_depth / self.box.width
        if self.shape == "chevron":
            return [(0, 0), (1 - inset, 0), (1, .5), (1 - inset, 1), (0, 1), (inset, .5)]
        return [(0, .25), (1 - inset, .25), (1 - inset, 0), (1, .5),
                (1 - inset, 1), (1 - inset, .75), (0, .75)]

    def css(self, scale: float) -> str:
        if self.shape == "rect":
            return ""
        if self.shape == "round":
            return f";border-radius:{self.radius * scale:.2f}px"
        if self.shape == "ellipse":
            return ";border-radius:50%"
        points = ", ".join(f"{x * 100:.3f}% {y * 100:.3f}%" for x, y in self.polygon())
        return f";clip-path:polygon({points})"


def _wrap(text: str, width: float, size: float, *, balance: bool = False) -> list[str]:
    lines = []
    for paragraph in text.splitlines() or [""]:
        first = len(lines)
        line = ""
        for token in re.findall(r"[A-Za-z0-9_./-]+|.", paragraph):
            if FONT.text_length(line + token, fontsize=size) > width and line:
                line = line.rstrip()
                carry = ""
                if len(line) > 1 and (token in "，。！？、；：）】》」』”’％" or line[-1] in "（【《「『“‘"):
                    line, carry = line[:-1], line[-1]
                lines.append(line)
                line = carry
            if FONT.text_length(token, fontsize=size) > width:
                for char in token:
                    if FONT.text_length(line + char, fontsize=size) > width:
                        lines.append(line)
                        line = ""
                    line += char
            else:
                line += token if line else token.lstrip()
        lines.append(line.rstrip())
        if len(lines) > first + 1 and len(lines[-1]) <= 2:
            previous, last = lines[-2:]
            take = min(len(previous) // 2, max(0, (len(previous) - len(last)) // 2))
            if take and re.search(r"[\u3400-\u9fff]", previous[-take:]):
                lines[-2:] = [previous[:-take], previous[-take:] + last]
        if balance and len(lines) == first + 2 and len(lines[-1]) < len(lines[-2]) * .6:
            previous, last = lines[-2:]
            joined = previous + last
            if re.fullmatch(r"[\u3400-\u9fff\s：、，]+", joined):
                middle = len(joined) // 2
                lines[-2:] = [joined[:middle].rstrip(), joined[middle:].lstrip()]
    return lines


def _text(box: Box, value: str, preferred: float, color: str, bold: bool = False) -> Text:
    size = preferred
    balance = bold and preferred >= 35
    lines = _wrap(value, box.width * 0.94, size, balance=balance)
    while size > 6 and len(lines) * size * 1.27 > box.height:
        size -= 1
        lines = _wrap(value, box.width * 0.94, size, balance=balance)
    if len(lines) * size * 1.27 > box.height:
        raise Problem(422, "text_overflow", "Some text does not fit. Shorten the slide or split it into pages.")
    return Text(box, lines, size, color, bold)


def _canvas_text(box: Box, value: str, item: CanvasText) -> Text:
    """Keep browser line breaks for export, without inserting them into editable copy."""
    size = item.size
    if item.line_breaks is not None:
        offsets = [i for i in sorted(set(item.line_breaks))
                   if 0 < i < len(value) and value[i - 1] not in "\r\n" and value[i] not in "\r\n"]
        cuts = [0, *offsets, len(value)]
        lines = [line for start, end in zip(cuts, cuts[1:]) for line in value[start:end].splitlines()]
    else:
        # Edits invalidate the original offsets. Leave irreducible overflow visible to QA.
        minimum = min(size, 24 if item.field == "title" else 16)
        lines = _wrap(value, box.width * .98, size)
        while size > minimum and len(lines) * size * 1.27 > box.height + CANVAS_TOLERANCE:
            size -= 1
            lines = _wrap(value, box.width * .98, size)
    return Text(box, lines, size, item.color, item.bold)


def _tint(color: str, background: str, amount: float) -> str:
    channels = [round(f * amount + b * (1 - amount)) for f, b in zip(_hex(color), _hex(background))]
    return "#" + "".join(f"{channel:02x}" for channel in channels)


def _contrast(left: str, right: str) -> float:
    def luminance(color):
        rgb = (value / 255 for value in _hex(color))
        linear = (value / 12.92 if value < .04045 else ((value + .055) / 1.055) ** 2.4 for value in rgb)
        return sum(value * weight for value, weight in zip(linear, (.2126, .7152, .0722)))

    dark, light = sorted((luminance(left), luminance(right)))
    return (light + .05) / (dark + .05)


def _readable(preferred: str, background: str) -> str:
    if _contrast(preferred, background) >= 4.5:
        return preferred
    return max(("#141923", "#FFFFFF"), key=lambda color: _contrast(color, background))


def _paper(theme: Template) -> str:
    if _contrast("#192820", theme.background) >= 4.5:
        return theme.background
    return _tint(theme.background, "#F8F7F3", .035)


def _slide_ink(theme: Template) -> str:
    return _readable(theme.foreground, _paper(theme))


def _brand(theme: Template) -> str:
    paper = _paper(theme)
    if paper != theme.background:
        return theme.background
    return _readable(theme.accent, paper)


def _layout(slide: Slide, theme: Template, width: float, index: int) -> tuple[list[Text], Box | None, list[Panel]]:
    if slide.full_page:
        # The image already contains the entire design, including type and diagrams.
        return [], None, []
    if canvas := slide.image_canvas:
        texts = []
        for i, item in enumerate(canvas.texts):
            value = item.text if item.field == "text" else getattr(slide, item.field)
            if not value:
                continue
            field = f"canvas-{i}" if item.field == "text" else item.field
            box = canvas_box(item, width)
            text = (_canvas_text(box, value, item) if canvas.browser_layout
                    else _text(box, value, item.size, item.color, item.bold))
            texts.append(replace(text, field=field, value=value))
        media = canvas_box(canvas.exhibit, width) if canvas.exhibit else None
        panels = [Panel(canvas_box(rule, width), rule.color, rule.shape) for rule in canvas.rules]
        return texts, media, panels
    """Use the same editorial layout for browser, PDF, and editable PowerPoint."""
    if slide.design:
        from ppt_backend.designed_layout import compose
        return compose(slide, theme, width, index)
    paper, ink, brand = _paper(theme), _slide_ink(theme), _brand(theme)
    muted = _readable(_tint(ink, paper, .72), paper)
    rule = _tint(brand, paper, .20)
    mist = _tint(brand, paper, .085)
    margin = 52 if width >= 800 else 40
    right = width - margin
    usable = right - margin
    texts: list[Text] = []
    panels: list[Panel] = []
    media_box = None

    def text(box, value, size, color=ink, *, bold=False, field="", link=""):
        if not value:
            return box.y
        item = replace(_text(box, value, size, color, bold), field=field, value=value, link=link)
        texts.append(item)
        return box.y + len(item.lines) * item.size * 1.27

    def panel(x, y, w, h, color):
        panels.append(Panel(Box(x, y, w, h), color))

    def point(item, box, position, size=21):
        label, separator, detail = item.replace("：", ":", 1).partition(":")
        if separator and 0 < len(label.strip()) <= 18 and detail.strip() and box.height >= 45:
            label_end = text(Box(box.x, box.y, box.width, min(size * 2.54, box.height * .45)), label.strip(), size,
                             brand, bold=True, field=f"bullet{position}-label")
            detail_top = label_end + 5
            text(Box(box.x, detail_top, box.width, box.y + box.height - detail_top), detail.strip(),
                 max(16, size - 3), ink, field=f"bullet{position}-body")
        else:
            text(box, item, size, field=f"bullet{position}")

    if slide.layout in {"cover", "section"} and not (slide.table or slide.chart):
        photo = bool(slide.image)
        if theme.id in SKILL_STYLES and not photo:
            divide = round(width * (.54 if theme.id == GORDEN_STYLE else .58))
            light = theme.id == PENGYUYAN_STYLE
            sidebar = mist if light else brand
            sidebar_text = _readable(ink if light else "#FFFFFF", sidebar)
            panel(divide, 0, width - divide, 540, sidebar)
            panel(margin, 108, 52, 4, brand)
            title_end = text(Box(margin, 139, divide - margin - 30, 187), slide.title,
                             48 if width >= 800 else 41, ink, bold=True, field="title")
            text(Box(margin, title_end + 23, divide - margin - 32, 93), slide.subtitle, 21, muted, field="subtitle")
            x = divide + 27
            row = min(110, 363 / max(1, len(slide.bullets)))
            for i, value in enumerate(slide.bullets):
                y = 92 + i * row
                panel(x, y, right - x, 1, _tint(sidebar_text, sidebar, .35))
                text(Box(x, y + 12, right - x, row - 17), value, 20, sidebar_text, field=f"bullet{i}")
            return texts, None, panels
        divide = round(width * (.54 if theme.composition == "sidebar" else .50))
        if photo:
            media_box = Box(divide, 0, width - divide, 540)
            line_width = divide - margin * 1.75
        else:
            line_width = usable * .78
            panel(width * .79, 0, width * .21, 540, mist)
        panel(margin, 72, 45, 3, brand)
        title_end = text(Box(margin, 104, line_width, 173), slide.title, 52 if photo else 62,
                         ink, bold=True, field="title")
        subtitle_y = max(title_end + 16, 210)
        subtitle_end = text(Box(margin, subtitle_y, line_width, 74), slide.subtitle, 22,
                            muted, field="subtitle")
        details_y = max(subtitle_end + 29, 350)
        items = slide.bullets
        if items:
            row_h = min(45, (483 - details_y) / len(items))
            for i, item in enumerate(items):
                text(Box(margin, details_y + row_h * i, line_width, row_h - 2), item, 17, brand, field=f"bullet{i}")
        if not photo:
            text(Box(right - 29, 502, 29, 20), str(index).zfill(2), 11, muted)
        return texts, media_box, panels

    title_end = text(Box(margin, 43, usable, 104), slide.title, 40, ink, bold=True, field="title")
    subtitle_end = text(Box(margin, title_end + 9, usable, 59), slide.subtitle, 20, muted, field="subtitle")
    top, bottom = max(subtitle_end + 29, 139), 483
    count = len(slide.bullets)
    visual = slide.visual
    if slide.layout == "agenda":
        visual = "timeline"
    if slide.layout == "summary" and visual in {"list", "steps", "timeline"}:
        visual = "cards" if count == 4 else "steps"

    start, body_w = margin, usable
    if slide.chart:
        fraction = .56 if width < 800 else .64 if theme.id == CYBER_STYLE else .60
        graph_w = usable if not count else round(usable * fraction)
        media_box = Box(margin, top, graph_w, bottom - top)
        start, body_w = margin + graph_w + 30, usable - graph_w - 30
        if theme.id == CYBER_STYLE and count:
            panel(start - 10, top - 10, body_w + 14, bottom - top + 10, mist)
    elif slide.image or slide.table:
        if count:
            body_w = round(usable * .43)
            media_box = Box(margin + body_w + 25, top, usable - body_w - 25, bottom - top)
        else:
            media_box = Box(margin, top, usable, bottom - top)

    if count:
        available = bottom - top
        if (not media_box and theme.id in SKILL_STYLES and width >= 800 and count in {3, 4}
                and visual in {"steps", "timeline"} and available >= 190):
            cell_w = (usable - 18 * (count - 1)) / count
            line_y = top + 47
            panel(margin, line_y, usable, 2, rule)
            for i, item in enumerate(slide.bullets):
                x = margin + i * (cell_w + 18)
                text(Box(x, line_y - 37, cell_w, 34), f"{i + 1:02d}", 23, brand, bold=True)
                panel(x, line_y - 1, 22, 4, brand)
                panel(x, line_y + 22, cell_w, bottom - line_y - 32, mist)
                point(item, Box(x + 13, line_y + 38, cell_w - 26, bottom - line_y - 57), i, 22)
        elif not media_box and visual == "focus" and count >= 2:
            feature_w = round(usable * .44)
            panel(margin, top, feature_w, available, mist)
            point(slide.bullets[0], Box(margin + 20, top + 23, feature_w - 40, available - 46), 0, 30)
            x = margin + feature_w + 42
            gap = 14
            height = (available - gap * (count - 2)) / (count - 1)
            for i, item in enumerate(slide.bullets[1:], 1):
                point(item, Box(x, top + (i - 1) * (height + gap), right - x, height), i)
        elif not media_box and visual in {"split", "cards"} and 2 <= count <= 6:
            columns = 3 if visual == "cards" and count == 3 and width >= 800 else 2
            rows = (count + columns - 1) // columns
            consulting_grid = theme.id in {GORDEN_STYLE, PENGYUYAN_STYLE, CYBER_STYLE} and visual == "cards"
            gap, pad = (24, 15) if consulting_grid else (32, 19)
            cell_w = (usable - gap * (columns - 1)) / columns
            height = (available - pad * (rows - 1)) / rows
            for i, item in enumerate(slide.bullets):
                x = margin + (i % columns) * (cell_w + gap)
                y = top + (i // columns) * (height + pad)
                if rows == 1 and height >= 225:
                    inset = 21
                    block_y = y + 31
                    block_h = min(height - 43, 222)
                    if visual == "split" or consulting_grid:
                        panel(x, block_y, cell_w, block_h, mist)
                    panel(x, block_y, cell_w, 2, brand if consulting_grid else rule)
                    point(item, Box(x + inset, block_y + 24, cell_w - inset * 2, block_h - 37), i, 28)
                else:
                    panel(x, y, cell_w, 1, brand if consulting_grid else rule)
                    point(item, Box(x, y + 13, cell_w, height - 15), i, 23)
        else:
            gap = 9 if count >= 5 else 14
            height = min(105, (available - gap * (count - 1)) / count)
            numbered = not media_box and visual in {"timeline", "steps"} and count <= 5
            for i, item in enumerate(slide.bullets):
                y = top + i * (height + gap)
                if numbered:
                    text(Box(start, y + 1, 43, 40), str(i + 1).zfill(2), 25, brand, bold=True)
                    if i < count - 1 and height > 45:
                        panel(start + 12, y + 39, 1, height - 34, rule)
                elif i:
                    panel(start, y - 8, body_w, 1, rule)
                offset = 64 if numbered else 0
                point(item, Box(start + offset, y, body_w - offset, height), i)
    panel(margin, 498, usable, 1, rule)
    for i, source in enumerate(slide.web_references[:2]):
        cell = (usable - 44) / 2
        host = urlsplit(source.url).hostname or ""
        text(Box(margin + i * cell, 505, cell - 12, 23),
             f"资料 {i + 1} · {source.title[:24]} · {host[:26]}", 10, muted, link=source.url)
    text(Box(right - 29, 506, 29, 18), str(index).zfill(2), 11, muted)
    return texts, media_box, panels


@lru_cache(maxsize=128)
def formula_image(expression):
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import math_to_image
    try:
        out = io.BytesIO()
        math_to_image("$" + expression.strip().strip("$") + "$", out, format="png",
                      dpi=155, prop=FontProperties(size=24))
        return out.getvalue()
    except (ValueError, RuntimeError, OverflowError) as err:
        raise Problem(422, "formula_unrendered", "公式排版失败，请修订公式表达式。") from err


def formula_placement(model, width):
    raw = formula_image(model.design.formula)
    return _image_box(Box(32,150,width-64,55), raw), raw


@dataclass(frozen=True)
class TableGrid:
    rows: list[list[Text]]
    fills: list[str]
    border: str
    inset: float
    overflow: bool


def _measured_table(slide: Slide, box: Box, theme: Template) -> TableGrid | None:
    """Fit a single type scale to the entire table before drawing any cells."""
    if not slide.image_canvas or not slide.image_canvas.browser_layout or not slide.table:
        return None
    background = slide.image_canvas.background
    table = slide.table
    header = theme.accent
    if _contrast(header, background) < 3:
        header = _readable(theme.foreground, background)
    header_ink = _readable("#FFFFFF", header)
    if _contrast(header_ink, header) < 4.5:
        header_ink = "#000000"
    stripe = _tint(_brand(theme), "#FFFFFF", .08)
    body_ink = _readable(theme.foreground, stripe)
    border = _tint(body_ink, "#FFFFFF", .16)
    fills = [header] + ["#FFFFFF" if i % 2 == 0 else stripe for i in range(len(table.rows))]
    width = box.width / len(table.headers)
    height = box.height / len(fills)
    inset = min(14, max(6, width * .085))
    inner_width = max(1, width - 2 * inset)
    for size in (18, 17, 16):
        rows = []
        overflow = False
        for r, values in enumerate([table.headers, *table.rows]):
            row = []
            for c, value in enumerate(values):
                cell = Box(box.x + c * width, box.y + r * height, width, height)
                lines = _wrap(value, inner_width * .94, size)
                if (len(lines) * size * 1.27 + 6 > height + CANVAS_TOLERANCE
                        or any(FONT.text_length(line, fontsize=size) > inner_width for line in lines)):
                    overflow = True
                row.append(Text(cell, lines, size, header_ink if r == 0 else body_ink,
                                bold=r == 0, field=f"cell-{r}-{c}", value=value))
            rows.append(row)
        if not overflow:
            break
    return TableGrid(rows, fills, border, inset, overflow)


def _html_table_rows(grid: TableGrid, scale: float) -> str:
    rows = []
    for fill, row in zip(grid.fills, grid.rows, strict=True):
        cells = []
        for item in row:
            style = (f"background:{fill};color:{item.color};border:1px solid {grid.border};"
                     f"padding:{3 * scale:.2f}px {grid.inset * scale:.2f}px;vertical-align:middle;"
                     f"font-size:{item.size * scale:.2f}px;font-weight:{700 if item.bold else 400};"
                     "line-height:1.27;white-space:pre-wrap;text-align:left")
            cells.append(f'<td data-slide-text="{item.field}" data-node="{item.field}" data-kind="text"'
                         f' style="{style}">{escape(item.value)}</td>')
        rows.append(f'<tr style="height:{row[0].box.height * scale:.2f}px">{"".join(cells)}</tr>')
    return "".join(rows)


def editable_html(slide: Slide, theme: Template, ratio: Ratio, index: int, image_url: str = "", *, playback=False) -> str:
    """Render the editable elements consumed by the saved portal's iframe editor."""
    width, height = _size(ratio)
    with pdf_lock:
        texts, media, panels = _layout(slide, theme, width, index)
        grid = _measured_table(slide, media, theme) if media and slide.table else None
        if media and slide.chart:
            chart_texts, chart_panels = _chart_plot(media, slide.chart, theme)
            texts.extend(chart_texts)
            panels.extend(chart_panels)
    scale = 4 / 3
    browser_layout = slide.image_canvas and slide.image_canvas.browser_layout
    measured_fields = {
        f"canvas-{index}" if obj.field == "text" else obj.field
        for index, obj in enumerate(slide.image_canvas.texts) if obj.line_breaks
    } if browser_layout else set()
    body = '<body id="slide">' if browser_layout or slide.full_page else '<body>'
    wrapping = ('body>[data-slide-text]{white-space:pre-wrap}'
                'body>h1,body>[data-slide-text="subtitle"]{text-wrap:balance}'
                if browser_layout
                else 'body>h1{text-wrap:balance}body>p{text-wrap:pretty}')

    def node(key, kind):
        return f' data-node="{key}" data-kind="{kind}"' if browser_layout else ""

    def geometry(b):
        return ";".join(f"{k}:{v * scale:.2f}px" for k, v in
                        zip(("left", "top", "width", "height"), (b.x, b.y, b.width, b.height)))

    layers = [
        f'<div aria-hidden="true"{node(f"panel-{i}", "panel")}'
        f' style="{geometry(panel.box)};background:{panel.color}{panel.css(scale)}"></div>'
        for i, panel in enumerate(panels)
    ]
    if slide.full_page:
        alt = escape(slide.full_page.alt_text, quote=True)
        layers.append(f'<img src="/local-ppt/asset/{slide.full_page.asset_id}" alt="{alt}" '
                      'style="inset:0;width:100%;height:100%;object-fit:fill;display:block">')
    if slide.background_image:
        alt=escape(slide.background_image.alt_text,quote=True)
        opacity=.96 if slide.layout=="cover" and slide.design else .37
        layers.insert(0,f'<img alt="{alt}" src="/local-ppt/asset/{slide.background_image.asset_id}" style="inset:0;width:100%;height:100%;object-fit:cover;opacity:{opacity}">')
    if slide.image_canvas:
        for i, photo in enumerate(slide.image_canvas.photos):
            if photo.asset_id:
                alt = escape(photo.subject, quote=True)
                layers.append(f'<img{node(f"photo-{i}", "photo")} alt="{alt}" src="/local-ppt/asset/{photo.asset_id}"'
                              f' style="{geometry(canvas_box(photo, width))};object-fit:cover">')
    for i, item in enumerate(texts):
        attr = f' data-slide-text="{item.field}"' if item.field else ""
        attr += node(item.field or f"chart-{i}", "text")
        tag = "h1" if item.field == "title" else "p"
        weight = 700 if item.bold else 400
        box = (f"{geometry(item.box)};color:{item.color};font-size:{item.size * scale:.2f}px;"
               f"font-weight:{weight};line-height:1.27")
        value = escape(item.value)
        if (item.field in measured_fields and len(item.lines) > 1 and "\n" not in item.value
                and "".join(item.lines) == item.value):
            # Match the measured line breaks without embedding newlines in the editable text.
            value = "<br>".join(escape(part) for part in item.lines)
        if item.link:
            value = f'<a href="{escape(item.link, quote=True)}" target="_blank" rel="noopener noreferrer" style="color:inherit">{value}</a>'
        layers.append(f'<{tag}{attr} style="{box}">{value}</{tag}>')
    if media and slide.image and image_url:
        size_mode = "cover" if slide.layout in {"cover", "section"} else "contain"
        layers.append(f'<img src="{escape(image_url, quote=True)}" style="{geometry(media)};object-fit:{size_mode}"'
                      f' alt="{escape(slide.image.alt_text, quote=True)}">')
    if media and slide.table:
        if grid:
            body_rows = _html_table_rows(grid, scale)
        else:
            rows = [slide.table.headers, *slide.table.rows]
            cells = []
            for i,row in enumerate(rows):
                color = "#FFFFFF" if i==0 else _slide_ink(theme)
                bg = _brand(theme) if i==0 else _tint(_brand(theme),_paper(theme),.07 if i%2 else .02)
                cells.append("<tr>"+"".join(
                    f'<td data-slide-text="cell-{i}-{j}" style="background:{bg};color:{color}">{escape(value)}</td>'
                    for j, value in enumerate(row))+"</tr>")
            body_rows = "".join(cells)
        layers.append(f'<table style="{geometry(media)}"><tbody>{body_rows}</tbody></table>')
    if slide.design and slide.design.formula:
        b,raw = formula_placement(slide,width)
        uri = base64.b64encode(raw).decode()
        layers.append(f'<img alt="{escape(slide.design.formula, quote=True)}" src="data:image/png;base64,{uri}" style="{geometry(b)}">')
    motion = ""
    if playback and (slide.design or slide.full_page):
        effect = slide.design.transition if slide.design else "fade"
        start = {"push":"transform:translateX(4%)","fade":"opacity:0","wipe":"clip-path:inset(0 100% 0 0)"}[effect]
        motion = "@media(prefers-reduced-motion:no-preference){@keyframes turn{from{"+start+"}}body{animation:turn .4s both}"
        if not slide.full_page:
            entrance = {"appear":"visibility:hidden","fade":"opacity:0","wipe":"clip-path:inset(0 100% 0 0)"}[slide.design.entrance]
            motion += "@keyframes enter{from{"+entrance+"}}" + "".join(
                f"body>[data-slide-text]:nth-of-type({i}){{animation:enter .24s {min(i,12)*.08:.2f}s backwards}}"
                for i in range(1,32))
        motion += "}"
    return (f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>'
            f'html,body{{margin:0;width:{width * scale:.0f}px;height:{height * scale:.0f}px}}'
            f'body{{position:relative;overflow:hidden;background:{page_background(slide, theme)};font-family:'
            f'"{escape(theme.font, quote=True)}","Microsoft YaHei",sans-serif}}'
            f'body>div,body>h1,body>p,body>img{{position:absolute;margin:0;overflow-wrap:anywhere}}'
            f'{wrapping}'
            f'html{{overflow:hidden}}table{{position:absolute;table-layout:fixed;border-collapse:collapse;font-size:16px}}td{{padding:3px;overflow-wrap:anywhere}}{motion}'
            f'</style></head>{body}{"".join(layers)}</body></html>')


def _size(ratio: Ratio) -> tuple[float, float]:
    return (960 if ratio == "16:9" else 720), 540


def _page_image(raw: bytes, *, png=False) -> bytes:
    """Keep the full raster and original JPEG/PNG bytes whenever the target accepts them."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n") or (not png and raw.startswith(b"\xff\xd8")):
        return raw
    with Image.open(io.BytesIO(raw)) as image:
        output = io.BytesIO()
        image.convert("RGBA" if "A" in image.getbands() else "RGB").save(output, format="PNG")
        return output.getvalue()


def canvas_box(item, width):
    return Box(item.x * width / 1000, item.y * .54, item.w * width / 1000, item.h * .54)


def canvas_photos(model, width, images):
    if not model.image_canvas:
        return
    for photo in model.image_canvas.photos:
        raw = images.get(photo.asset_id)
        if raw is None:
            continue
        box = canvas_box(photo, width)
        with Image.open(io.BytesIO(raw)) as image:
            cropped = ImageOps.fit(image.convert("RGB"), (round(box.width * 2), round(box.height * 2)))
            buffer = io.BytesIO()
            cropped.save(buffer, format="JPEG", quality=93)
        yield box, buffer.getvalue(), photo.subject


def page_background(slide, theme):
    return slide.image_canvas.background if slide.image_canvas else _paper(theme)


def correct_canvas_contrast(slide):
    canvas = slide.image_canvas
    for text in canvas.texts:
        if any(photo.x <= text.x < photo.x + photo.w and photo.y <= text.y < photo.y + photo.h
               for photo in canvas.photos):
            continue
        background = next((rule.color for rule in reversed(canvas.rules)
                           if rule.x <= text.x < rule.x + rule.w and rule.y <= text.y < rule.y + rule.h),
                          canvas.background)
        text.color = _readable(text.color, background)


def _hex(color: str) -> tuple[int, int, int]:
    raw = bytes.fromhex(color.removeprefix("#"))
    return raw[0], raw[1], raw[2]


def _pdf_color(color: str) -> tuple[float, ...]:
    return tuple(value / 255 for value in _hex(color))


def _add_text(slide, item: Text, font: str) -> None:
    b = item.box
    shape = slide.shapes.add_textbox(Pt(b.x), Pt(b.y), Pt(b.width), Pt(b.height))
    if item.field:
        shape.name = item.field
    frame = shape.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.word_wrap = False
    for index, line in enumerate(item.lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.line_spacing = Pt(item.size * 1.27)
        paragraph.space_before = paragraph.space_after = Pt(0)
        run = paragraph.add_run()
        run.text = line
        run.font.name, run.font.size, run.font.bold = font, Pt(item.size), item.bold
        run.font.color.rgb = RGBColor(*_hex(item.color))
        if item.link:
            run.hyperlink.address = item.link
        east_asian = OxmlElement("a:ea")
        east_asian.set("typeface", font)
        run._r.get_or_add_rPr().append(east_asian)


def _image_box(box: Box, raw: bytes) -> Box:
    with Image.open(io.BytesIO(raw)) as image:
        factor = min(box.width / image.width, box.height / image.height)
        width, height = image.width * factor, image.height * factor
    return Box(box.x + (box.width - width) / 2, box.y + (box.height - height) / 2, width, height)


def _picture_pptx(slide, box: Box, raw: bytes, model: Slide) -> None:
    if model.layout in {"cover", "section"}:
        picture = slide.shapes.add_picture(io.BytesIO(raw), Pt(box.x), Pt(box.y), Pt(box.width), Pt(box.height))
        with Image.open(io.BytesIO(raw)) as source:
            scale = (source.width / source.height) / (box.width / box.height)
        if scale > 1:
            picture.crop_left = picture.crop_right = (1 - 1 / scale) / 2
        elif scale < 1:
            picture.crop_top = picture.crop_bottom = (1 - scale) / 2
    else:
        frame = _image_box(box, raw)
        picture = slide.shapes.add_picture(io.BytesIO(raw), Pt(frame.x), Pt(frame.y), Pt(frame.width), Pt(frame.height))
    picture._element.nvPicPr.cNvPr.set("descr", model.image.alt_text)


def _picture_pdf(page, box: Box, raw: bytes, model: Slide) -> None:
    if model.layout in {"cover", "section"}:
        with Image.open(io.BytesIO(raw)) as image:
            cropped = ImageOps.fit(image.convert("RGB"), (round(box.width * 2), round(box.height * 2)),
                                   method=Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            cropped.save(buffer, format="JPEG", quality=90, optimize=True)
        page.insert_image(box.rect, stream=buffer.getvalue())
    else:
        page.insert_image(_image_box(box, raw).rect, stream=raw)


def _chart_header(box: Box, chart: Chart, theme: Template) -> tuple[Box, list[Text]]:
    ink = _slide_ink(theme)
    head_h = min(55, max(26, box.height * .19))
    title = _text(Box(box.x, box.y, box.width, head_h), chart.title, 21, ink, True)
    top = len(title.lines) * title.size * 1.27 + 10
    labels = [replace(title, value=chart.title)]
    bottom = 0
    if chart.source:
        footer = _text(Box(box.x, 0, box.width, min(36, box.height * .15)), chart.source, 13, ink)
        height = len(footer.lines) * footer.size * 1.27
        bottom = height + 8
        labels.append(replace(footer, box=Box(box.x, box.y+box.height-height, box.width, height), value=chart.source))
    return Box(box.x, box.y + top, box.width, box.height - top - bottom), labels


def _value_scale(chart: Chart) -> tuple[float, float]:
    low = min(0, *chart.values)
    high = max(0, *chart.values)
    if chart.unit in {"%", "％"} and 0 <= low <= high <= 100:
        high = 100
    return low, high if high > low else low + 1


def _chart_caption(value: float, unit: str) -> str:
    return f"{int(value) if value.is_integer() else value}{unit}"


def _use_columns(chart: Chart, plot: Box) -> bool:
    """Keep long labels and signed series on horizontal axes."""
    n = len(chart.values)
    if (not 3 <= n <= 5 or min(chart.values) < 0 or plot.height < 138
            or any(FONT.text_length(c, fontsize=1) > 6 for c in chart.categories)):
        return False
    period = r"(?:\d{4}年?|[一二三四五六七八九十\d]+(?:年|月份?|季度|周|日|月度)|(?:\d{4}[-年 /]?)?Q[1-4]|[0-9]{4}[-./][0-9]{1,2})"
    is_period = all(re.fullmatch(period, cat, re.I) for cat in chart.categories)
    if not is_period and chart.unit not in {"%", "％"} and not re.search("比例|占比|份额|百分比", chart.title):
        return False
    words = chart.categories + [_chart_caption(v, chart.unit) for v in chart.values]
    return all("\n" not in s and len(s) <= 10 and FONT.text_length(s, fontsize=17) + 12 <= plot.width / n
               for s in words)


def _series_colors(chart: Chart, theme: Template, vertical: bool) -> list[str]:
    """One palette shared by the browser, PDF and native PowerPoint series."""
    paper, ink = _paper(theme), _slide_ink(theme)
    primary = theme.accent
    if _contrast(primary, paper) < 2.2:
        primary = _tint(primary, "#000000", .82)
    # Use the ink scale for supporting columns, reserving the accent for
    # the largest observation. Mixing amber into navy produces muddy browns.
    support = [_tint(ink, paper, strength) for strength in (.94, .72, .54, .81)]
    top = max(chart.values)
    colors = []
    for i, value in enumerate(chart.values):
        if value == top:
            color = primary
        elif vertical:
            color = support[i % len(support)]
        else:
            color = _tint(primary, paper, .66)
        colors.append(color)
    return colors


def _column_plot(plot: Box, chart: Chart, theme: Template) -> tuple[list[Text], list[Panel]]:
    ink, paper = _slide_ink(theme), _paper(theme)
    _, ceiling = _value_scale(chart)
    colors = _series_colors(chart, theme, True)
    slot = plot.width / len(chart.values)
    baseline = plot.y + plot.height - 32
    usable = plot.height - 67
    marks = [Panel(Box(plot.x, baseline, plot.width, 1.1), _tint(ink, paper, .29))]
    labels = []
    for i, (category, value) in enumerate(zip(chart.categories, chart.values, strict=True)):
        center = plot.x + (i + .5) * slot
        width = min(84, slot * .56)
        height = usable * value / ceiling
        if value:
            marks.append(Panel(Box(center-width/2, baseline-height, width, height), colors[i]))
        for words, y, size, bold in (
            (_chart_caption(value, chart.unit), baseline-height-29, 17, True),
            (category, baseline+7, 16, False),
        ):
            left = center - FONT.text_length(words, fontsize=size) / 2
            bounds = Box(left, y, center + slot/2 - left - 1, 24)
            labels.append(replace(_text(bounds, words, size, ink, bold), value=words))
    return labels, marks


def _chart_plot(box: Box, chart: Chart, theme: Template) -> tuple[list[Text], list[Panel]]:
    plot, labels = _chart_header(box, chart, theme)
    if _use_columns(chart, plot):
        columns, marks = _column_plot(plot, chart, theme)
        return labels + columns, marks
    ink, brand, paper = _slide_ink(theme), _brand(theme), _paper(theme)
    low, high = _value_scale(chart)
    captions = [_chart_caption(v, chart.unit) for v in chart.values]
    label_w = min(plot.width * .39, max(plot.width * .21,
                  max(FONT.text_length(c, fontsize=17) for c in chart.categories) * 1.1 + 8))
    value_w = min(plot.width * .30, max(52, max(FONT.text_length(c, fontsize=17) for c in captions) * 1.13))
    track_w = plot.width - label_w - value_w - 9
    x = plot.x + label_w
    zero = x - low / (high - low) * track_w
    row_h = plot.height / len(chart.values)
    highlight = max(range(len(chart.values)), key=chart.values.__getitem__)
    colors = _series_colors(chart, theme, False)
    marks = []
    for row, (label, value) in enumerate(zip(chart.categories, chart.values, strict=True)):
        y = plot.y + row * row_h
        mid = y + row_h / 2
        bar_h = min(31, row_h * .48)
        end = zero + value / (high - low) * track_w
        marks.append(Panel(Box(x, mid - bar_h / 2, track_w, bar_h), _tint(brand, paper, .09)))
        if value:
            marks.append(Panel(Box(min(end, zero), mid - bar_h / 2, abs(end - zero), bar_h), colors[row]))
        for bounds, words in (
            (Box(plot.x, y, label_w - 8, row_h - 2), label),
            (Box(plot.x + plot.width - value_w, y, value_w, row_h - 2), captions[row]),
        ):
            text = _text(bounds, words, 17, ink, row == highlight)
            h = len(text.lines) * text.size * 1.27
            labels.append(replace(text, box=replace(bounds, y=mid-h/2, height=h), value=words))
    return labels, marks


def _ppt_chart(slide, box: Box, chart: Chart, theme: Template) -> None:
    plot, headers = _chart_header(box, chart, theme)
    ink = _slide_ink(theme)
    for header in headers:
        _add_text(slide, header, theme.font)
    data = CategoryChartData()
    data.categories = chart.categories
    data.add_series(chart.title, chart.values)
    vertical = _use_columns(chart, plot)
    kind = XL_CHART_TYPE.COLUMN_CLUSTERED if vertical else XL_CHART_TYPE.BAR_CLUSTERED
    native = slide.shapes.add_chart(kind, Pt(plot.x), Pt(plot.y), Pt(plot.width),
                                    Pt(plot.height), data).chart
    groups = native.plots[0]
    native.has_title = False
    native.has_legend = False
    groups.gap_width = 78 if vertical else 92
    groups.has_data_labels = True
    groups.data_labels.show_value = True
    groups.data_labels.position = XL_DATA_LABEL_POSITION.OUTSIDE_END
    pattern = "0" if all(v.is_integer() for v in chart.values) else "0.##########"
    groups.data_labels.number_format = pattern + ('"' + chart.unit.replace('"', '""') + '"' if chart.unit else '')
    groups.data_labels.number_format_is_linked = False
    groups.data_labels.font.name = theme.font
    groups.data_labels.font.size = Pt(15)
    groups.data_labels.font.color.rgb = RGBColor(*_hex(ink))
    native.category_axis.reverse_order = not vertical
    native.category_axis.major_tick_mark = XL_TICK_MARK.NONE
    native.category_axis.minor_tick_mark = XL_TICK_MARK.NONE
    native.category_axis.tick_labels.font.name = theme.font
    native.category_axis.tick_labels.font.size = Pt(15)
    native.category_axis.tick_labels.font.color.rgb = RGBColor(*_hex(ink))
    native.value_axis.visible = False
    native.value_axis.has_major_gridlines = False
    low, high = _value_scale(chart)
    native.value_axis.minimum_scale = low - (.10 * (high - low) if low < 0 else 0)
    native.value_axis.maximum_scale = high + .16 * (high - low)
    colors = _series_colors(chart, theme, vertical)
    for i, point in enumerate(groups.series[0].points):
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = RGBColor(*_hex(colors[i]))


def _ppt_grid(target, grid: TableGrid, font: str) -> None:
    target.first_row = target.horz_banding = False
    for r, row in enumerate(grid.rows):
        for c, item in enumerate(row):
            cell = target.cell(r, c)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Pt(grid.inset)
            cell.margin_top = cell.margin_bottom = Pt(3)
            # Native PowerPoint tables inherit borders from the document theme.
            properties = cell._tc.get_or_add_tcPr()
            for side in ("lnL", "lnR", "lnT", "lnB"):
                edge = OxmlElement(f"a:{side}")
                edge.set("w", str(Pt(.6)))
                solid = OxmlElement("a:solidFill")
                rgb = OxmlElement("a:srgbClr")
                rgb.set("val", grid.border[1:].upper())
                solid.append(rgb)
                edge.append(solid)
                properties.append(edge)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor(*_hex(grid.fills[r]))
            cell.text = "\n".join(item.lines)
            cell.text_frame.word_wrap = False
            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.LEFT
                paragraph.line_spacing = Pt(item.size * 1.27)
                paragraph.space_before = paragraph.space_after = Pt(0)
                paragraph.font.name = font
                paragraph.font.size = Pt(item.size)
                paragraph.font.bold = item.bold
                paragraph.font.color.rgb = RGBColor(*_hex(item.color))
                east_asian = OxmlElement("a:ea")
                east_asian.set("typeface", font)
                paragraph.font._element.append(east_asian)


def _ppt_table(slide, box: Box, table: Table, theme: Template, *, grid: TableGrid | None = None) -> None:
    target = slide.shapes.add_table(len(table.rows) + 1, len(table.headers),
                                    Pt(box.x), Pt(box.y), Pt(box.width), Pt(box.height)).table
    if grid:
        _ppt_grid(target, grid, theme.font)
        return
    for idx, values in enumerate([table.headers, *table.rows]):
        for col, value in enumerate(values):
            cell = target.cell(idx, col)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor(*_hex(_brand(theme) if idx == 0 else _paper(theme)))
            cell.margin_top = cell.margin_bottom = Pt(3)
            cell.margin_left = cell.margin_right = Pt(5)
            box_text = Box(0, 0, box.width / len(values) - 10, box.height / (len(table.rows) + 1) - 8)
            ink = _readable("#FFFFFF", _brand(theme)) if idx == 0 else _slide_ink(theme)
            text = _text(box_text, value, 18, ink)
            cell.text = "\n".join(text.lines)
            for paragraph in cell.text_frame.paragraphs:
                paragraph.font.name = theme.font
                paragraph.font.size = Pt(text.size)
                paragraph.font.color.rgb = RGBColor(*_hex(text.color))


def background_plate(raw,width,height,paper,opacity):
    with Image.open(io.BytesIO(raw)) as source:
        rgb=ImageOps.fit(source.convert("RGB"),(round(width*1.6),round(height*1.6)),method=Image.Resampling.LANCZOS)
        rgb=Image.blend(Image.new("RGB",rgb.size,paper),rgb,opacity)
        out=io.BytesIO()
        rgb.save(out,format="JPEG",quality=90)
        return out.getvalue()


PANEL_SHAPES = {
    "rect": MSO_SHAPE.RECTANGLE,
    "round": MSO_SHAPE.ROUNDED_RECTANGLE,
    "ellipse": MSO_SHAPE.OVAL,
    "arrow": MSO_SHAPE.RIGHT_ARROW,
    "chevron": MSO_SHAPE.CHEVRON,
    "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,
}


def _ppt_panel(slide, panel: Panel) -> None:
    box = panel.box
    shape = slide.shapes.add_shape(PANEL_SHAPES[panel.shape], Pt(box.x), Pt(box.y),
                                   Pt(box.width), Pt(box.height))
    short_side = min(box.width, box.height)
    if panel.shape == "round":
        shape.adjustments[0] = panel.radius / short_side
    elif panel.shape in {"arrow", "chevron"}:
        shape.adjustments[1 if panel.shape == "arrow" else 0] = panel.arrow_depth / short_side
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(*_hex(panel.color))
    shape.line.fill.background()
    style = shape._element.find(qn("p:style"))
    if style is not None:
        shape._element.remove(style)


def _pptx(slides: list[Slide], theme: Template, ratio: Ratio, images: dict[str, bytes],
          title: str, include_notes: bool) -> bytes:
    deck = Presentation()
    width, height = _size(ratio)
    deck.slide_width, deck.slide_height = Pt(width), Pt(height)
    deck.core_properties.title = title
    for index, model in enumerate(slides, 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(*_hex(page_background(model, theme)))
        if model.full_page:
            raw = _page_image(images[model.full_page.asset_id])
            picture = slide.shapes.add_picture(io.BytesIO(raw), 0, 0, Pt(width), Pt(height))
            picture._element.nvPicPr.cNvPr.set("descr", model.full_page.alt_text)
            if model.hidden:
                slide._element.set("show", "0")
        if model.background_image:
            raw=background_plate(images[model.background_image.asset_id],width,height,_paper(theme),.96 if model.layout=="cover" and model.design else .37)
            bg=slide.shapes.add_picture(io.BytesIO(raw),0,0,Pt(width),Pt(height))
            bg._element.nvPicPr.cNvPr.set("descr",model.background_image.alt_text)
        texts, media, panels = _layout(model, theme, width, index)
        for panel in panels:
            _ppt_panel(slide, panel)
        for box, raw, subject in canvas_photos(model, width, images):
            picture = slide.shapes.add_picture(io.BytesIO(raw), Pt(box.x), Pt(box.y), Pt(box.width), Pt(box.height))
            picture._element.nvPicPr.cNvPr.set("descr", subject)
        animation_targets = []
        for text in texts:
            _add_text(slide, text, theme.font)
            if text.field == "title" or text.field.startswith(("bullet", "canvas-")):
                animation_targets.append(slide.shapes[-1].shape_id)
        if media and model.image:
            _picture_pptx(slide, media, images[model.image.asset_id], model)
        elif media and model.table:
            grid = _measured_table(model, media, theme)
            _ppt_table(slide, media, model.table, theme, grid=grid)
        elif media and model.chart:
            _ppt_chart(slide, media, model.chart, theme)
        if model.full_page:
            # A flattened page has a native slide transition but no individual text animations.
            effect = model.design.transition if model.design else "fade"
            transition = OxmlElement("p:transition")
            transition.append(OxmlElement(f"p:{effect}"))
            slide._element.insert_element_before(transition, "p:extLst")
        elif model.design:
            from ppt_backend.powerpoint_motion import add_motion
            if media:
                animation_targets.append(slide.shapes[-1].shape_id)
            if model.design.formula:
                b, raw = formula_placement(model,width)
                shape=slide.shapes.add_picture(io.BytesIO(raw),Pt(b.x),Pt(b.y),Pt(b.width),Pt(b.height))
                animation_targets.append(shape.shape_id)
            add_motion(slide, model.design, animation_targets)
        if include_notes and (model.notes or model.web_references):
            sources = "\n".join(f"{ref.title} — {ref.url}" for ref in model.web_references)
            slide.notes_slide.notes_text_frame.text = "\n\n".join(filter(None, (model.notes, sources)))
    output = io.BytesIO()
    deck.save(output)
    return output.getvalue()


def _pdf_panel(page: pymupdf.Page, panel: Panel) -> None:
    box, color = panel.box, _pdf_color(panel.color)
    if panel.shape == "rect":
        page.draw_rect(box.rect, color=None, fill=color)
    elif panel.shape == "round":
        radius = panel.radius / min(box.width, box.height)
        page.draw_rect(box.rect, color=None, fill=color, radius=radius)
    elif panel.shape == "ellipse":
        page.draw_oval(box.rect, color=None, fill=color)
    else:
        points = [(box.x + x * box.width, box.y + y * box.height) for x, y in panel.polygon()]
        page.draw_polyline(points, color=None, fill=color, closePath=True)


@lru_cache(maxsize=4)
def _pdf_font(name: str, bold: bool):
    """Prefer the same CJK face used by Chromium and PowerPoint, with a portable fallback."""
    filename = {"SimSun": "simsun.ttc", "Microsoft YaHei": "msyhbd.ttc" if bold else "msyh.ttc"}.get(name)
    if filename:
        path = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts" / filename
        if path.is_file():
            try:
                return pymupdf.Font(fontfile=str(path))
            except (RuntimeError, ValueError):
                pass
    return FONT


def _pdf_text(page: pymupdf.Page, item: Text, family="") -> None:
    writer = pymupdf.TextWriter(page.rect)
    font = _pdf_font(family, item.bold) if family else FONT
    for index, line in enumerate(item.lines):
        writer.append((item.box.x, item.box.y + (index * 1.27 + 1.03) * item.size),
                      line, font=font, fontsize=item.size)
    writer.write_text(page, color=_pdf_color(item.color), render_mode=2 if item.bold and not font.is_bold else 0)
    if item.link:
        page.insert_link({"kind": pymupdf.LINK_URI, "from": item.box.rect, "uri": item.link})


def _pdf_table(page: pymupdf.Page, box: Box, table: Table, theme: Template, *, grid: TableGrid | None = None) -> None:
    if grid:
        for fill, row in zip(grid.fills, grid.rows, strict=True):
            for item in row:
                cell = item.box
                page.draw_rect(cell.rect, color=_pdf_color(grid.border), fill=_pdf_color(fill), width=.6)
                text_height = len(item.lines) * 1.27 * item.size
                content = Box(cell.x + grid.inset, cell.y + max(3, (cell.height - text_height) / 2),
                              cell.width - 2 * grid.inset, text_height)
                _pdf_text(page, replace(item, box=content), theme.font)
        return
    column_width = box.width / len(table.headers)
    row_height = box.height / (len(table.rows) + 1)
    for row, values in enumerate([table.headers, *table.rows]):
        for col, value in enumerate(values):
            x, y = box.x + col * column_width, box.y + row * row_height
            cell = Box(x, y, column_width, row_height)
            page.draw_rect(cell.rect, color=_pdf_color(_tint(_brand(theme), _paper(theme), .22)),
                           fill=_pdf_color(_brand(theme) if row == 0 else _paper(theme)), width=0.45)
            ink = _readable("#FFFFFF", _brand(theme)) if row == 0 else _slide_ink(theme)
            _pdf_text(page, _text(Box(x + 5, y + 5, column_width - 10, row_height - 9), value, 18, ink))


def _pdf_chart(page: pymupdf.Page, box: Box, chart: Chart, theme: Template) -> None:
    labels, marks = _chart_plot(box, chart, theme)
    for mark in marks:
        page.draw_rect(mark.box.rect, color=None, fill=_pdf_color(mark.color))
    for label in labels:
        _pdf_text(page, label)


def _pdf(slides: list[Slide], theme: Template, ratio: Ratio, images: dict[str, bytes], title: str,
         first_page_number: int = 1) -> bytes:
    width, height = _size(ratio)
    with pymupdf.open() as doc:
        doc.set_metadata({"title": title})
        for index, model in enumerate(slides, first_page_number):
            page = doc.new_page(width=width, height=height)
            if model.full_page:
                raw = _page_image(images[model.full_page.asset_id])
                page.insert_image(page.rect, stream=raw, keep_proportion=False)
                continue
            page.draw_rect(page.rect, color=None, fill=_pdf_color(page_background(model, theme)))
            if model.background_image:
                raw=background_plate(images[model.background_image.asset_id],width,height,_paper(theme),.96 if model.layout=="cover" and model.design else .37)
                page.insert_image(page.rect,stream=raw)
            texts, media, panels = _layout(model, theme, width, index)
            for panel in panels:
                _pdf_panel(page, panel)
            for box, raw, _ in canvas_photos(model, width, images):
                page.insert_image(box.rect, stream=raw)
            for text in texts:
                _pdf_text(page, text, theme.font if model.image_canvas and model.image_canvas.browser_layout else "")
            if media and model.image:
                _picture_pdf(page, media, images[model.image.asset_id], model)
            elif media and model.table:
                grid = _measured_table(model, media, theme)
                _pdf_table(page, media, model.table, theme, grid=grid)
            elif media and model.chart:
                _pdf_chart(page, media, model.chart, theme)
            if model.design and model.design.formula:
                b, raw = formula_placement(model,width)
                page.insert_image(b.rect,stream=raw)
        doc.subset_fonts()
        return doc.tobytes(deflate=True, garbage=4)


def render(slides: list[Slide], theme: Template, ratio: Ratio, images: dict[str, bytes],
           title: str, format: str, include_notes: bool = True, *, first_page_number: int = 1) -> bytes:
    """Use the same document data and geometry for all export formats."""
    if format == "notes":
        return ("\n\n".join(f"{index}. {slide.title}\n{slide.notes}" for index, slide in enumerate(slides, 1))).encode()
    if format == "preview" and slides and slides[0].full_page:
        return _page_image(images[slides[0].full_page.asset_id], png=True)
    with pdf_lock:
        if format == "pptx":
            return _pptx(slides, theme, ratio, images, title, include_notes)
        pdf = _pdf(slides, theme, ratio, images, title, first_page_number)
        if format == "pdf":
            return pdf
        if format in {"preview", "video_frame"}:
            with pymupdf.open(stream=pdf, filetype="pdf") as doc:
                scale = 2 if format == "video_frame" else 1
                return doc[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
        output = io.BytesIO()
        with pymupdf.open(stream=pdf, filetype="pdf") as doc, ZipFile(output, "w", ZIP_DEFLATED) as package:
            for index, page in enumerate(doc, 1):
                art = slides[index-1].full_page
                pixels = (_page_image(images[art.asset_id], png=True) if art else
                          page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5)).tobytes("png"))
                package.writestr(f"slide-{index:02d}.png", pixels)
        return output.getvalue()


def checks(slides: list[Slide], theme: Template, ratio: Ratio) -> list[dict]:
    """Review rendered text geometry and presentation structure by stable page ID."""
    width, height = _size(ratio)
    issues = []
    titles = set()
    for index, slide in enumerate(slides, 1):
        if slide.hidden or slide.full_page:
            continue
        def record(code: str, severity: str, message: str) -> None:
            issues.append({"slide_id": slide.id, "page": index, "code": code, "severity": severity, "message": message})

        try:
            with pdf_lock:
                texts, media, panels = _layout(slide, theme, width, index)
                visible = [text for text in texts if text.field]
                bounds = pymupdf.Rect(0, 0, width, height)
                frames = [*([media] if media else []), *(text.box for text in texts), *(p.box for p in panels)]
                if slide.image_canvas:
                    frames.extend(canvas_box(photo, width) for photo in slide.image_canvas.photos)
                    grid = _measured_table(slide, media, theme) if media and slide.table else None
                    if grid and grid.overflow:
                        record("table_text_overflow", "error", "表格无法以 16 磅完整显示，请加宽表格或精简单元格。")
                    elif media and slide.table and not grid:
                        for row in [slide.table.headers, *slide.table.rows]:
                            for value in row:
                                cell = Box(0, 0, media.width / len(row) - 10,
                                           media.height / (len(slide.table.rows) + 1) - 9)
                                if min(cell.width, cell.height) < 18 or _text(cell, value, 18, theme.foreground).size < 10:
                                    record("table_text_overflow", "error", "表格空间不足，请加宽表格或缩短单元格。")
                                    break
                if slide.design and slide.design.formula:
                    frames.append(formula_placement(slide,width)[0])
                displayed = "\n".join([*(t.value for t in texts), *(v for row in ([slide.table.headers,*slide.table.rows] if slide.table else []) for v in row)])
                if re.search(r"[\ue000-\uf8ff\U000f0000-\U000ffffd\U00100000-\U0010fffd]",displayed):
                    record("missing_icon_glyph","error","图标依赖缺失的私用字体，请改为具名图形或普通文字。")
                if re.search(r"<(?:svg|foreignObject|iframe)\b|overflow:\s*(?:auto|scroll)",displayed,re.I):
                    record("svg_overflow","error","应将嵌套滚动画布转为固定视口的原生图形。")
                if re.search(r"\$\$.+?\$\$|\\\(|\\\[|\\(?:frac|sqrt)\b",displayed,re.S):
                    record("formula_unrendered","error","正文存在未排版的公式，请使用独立公式区域。")
                if any(b.x < -.01 or b.y < -.01 or b.width < 0 or b.height < 0 or
                       b.x+b.width > width+.01 or b.y+b.height > height+.01 for b in frames):
                    record("outside_page", "error", "有页面内容超出了画布。")
                text_regions = []
                for text in visible:
                    frame = text.box
                    # Chromium may hang a trailing full-width space outside its line box.
                    # It has no ink and must not trigger an unnecessary page regeneration.
                    face = (_pdf_font(theme.font, text.bold)
                            if slide.image_canvas and slide.image_canvas.browser_layout else FONT)
                    line_width = max((face.text_length(line.rstrip(), fontsize=text.size)
                                      for line in text.lines), default=0)
                    block_height = len(text.lines) * text.size * 1.27
                    if slide.image_canvas and slide.image_canvas.browser_layout and (
                        block_height > frame.height + CANVAS_TOLERANCE
                        or line_width > frame.width + CANVAS_TOLERANCE
                    ):
                        record("text_overflow", "error", f"文本框 {text.field} 空间不足，请缩短文案或扩大区域。")
                    region = pymupdf.Rect(frame.x, frame.y, frame.x + min(frame.width, line_width),
                                          frame.y + block_height)
                    text_regions.append(region)
                if any(region.intersects(other) for i, region in enumerate(text_regions)
                       for other in text_regions[i + 1:]):
                    record("text_overlap", "error" if slide.image_canvas else "warning", "部分文字区域重叠。")
                if slide.image_canvas and media and any(region.intersects(media.rect) for region in text_regions):
                    record("exhibit_overlap", "error", "正文与图表区域重叠，请给展项留出独立位置。")
                for text in visible:
                    sample = pymupdf.Point(text.box.x + 1, text.box.y + 1)
                    background = next((p.color for p in reversed(panels) if p.box.rect.contains(sample)),
                                      page_background(slide, theme))
                    if slide.image_canvas and any(canvas_box(photo, width).rect.contains(sample)
                                                  for photo in slide.image_canvas.photos):
                        continue
                    if _contrast(text.color, background) < (3 if text.size >= 24 else 4.5):
                        record("low_contrast", "warning", "部分文字与背景的对比度偏低。")
                        break
            if any(text.size < 16 for text in texts if text.field):
                record("small_text", "warning", "部分正文小于 16 磅，可精简页面或改用宽版式。")
        except Problem as exc:
            record(exc.payload["code"], "error", exc.payload["message"])
        if slide.image and not slide.image.alt_text:
            record("missing_alt_text", "warning", "Provide alternative text for the image")
        if slide.layout == "content" and not (slide.bullets or slide.subtitle or slide.image or slide.table or slide.chart):
            record("empty_slide_body", "warning", "This slide has a title but no body content")
        title = " ".join(slide.title.casefold().split())
        if title in titles:
            record("duplicate_title", "warning", "此页标题与前页重复。")
        titles.add(title)
        bullets = {" ".join(bullet.casefold().split()) for bullet in slide.bullets}
        if len(bullets) != len(slide.bullets):
            record("repeated_point", "warning", "本页有重复要点。")
        if slide.layout == "content" and not slide.notes:
            record("missing_notes", "warning", "此内容页缺少讲稿。")
    return issues


def fit_generated_page(slide: Slide, theme: Template, ratio: Ratio) -> Slide:
    """Try a wider readable treatment before relying on smaller body text."""
    if slide.visual == "list" or slide.layout == "cover":
        return slide
    issues = checks([slide], theme, ratio)
    layout_issues = {"small_text", "text_overlap", "text_overflow", "outside_page"}
    before = sum(issue["code"] in layout_issues for issue in issues)
    if not before:
        return slide
    candidate = slide.model_copy(update={"visual": "list"})
    after = sum(issue["code"] in layout_issues for issue in checks([candidate], theme, ratio))
    return candidate if after < before else slide


def validate_export(raw: bytes, format: str, expected_pages: int) -> None:
    """Reopen the final bytes before publishing the artifact."""
    if format not in {"pptx", "pdf"}:
        return
    try:
        if format == "pptx":
            with ZipFile(io.BytesIO(raw)) as package:
                if package.testzip() or "ppt/presentation.xml" not in package.namelist():
                    raise ValueError("Unusable PPTX package")
            actual = len(Presentation(io.BytesIO(raw)).slides)
        else:
            with pdf_lock, pymupdf.open(stream=raw, filetype="pdf") as document:
                actual = document.page_count
                if any(page.rect.is_empty for page in document):
                    raise ValueError("Empty PDF page geometry")
        if actual != expected_pages:
            raise ValueError("Exported page count differs from selection")
    except (ValueError, BadZipFile, pymupdf.FileDataError) as error:
        raise Problem(500, "invalid_export", "导出文件未通过打开或页数校验，请重试。") from error


def export_filename(title: str, format: str) -> str:
    """Return a display name independent of the on-disk artifact identifier."""
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", title).strip(" .-")[:90] or "presentation"
    return f"{safe}.{EXTENSIONS[format]}"
