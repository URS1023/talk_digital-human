"""Compose safe, flowing slide HTML and compile its measured boxes to editable objects."""

from __future__ import annotations

from html import escape
from math import ceil

from ppt_backend.browser_layout import measure_page
from ppt_backend.diagram_layouts import render_diagram
from ppt_backend.hero_layouts import EditorialPages
from ppt_backend.models import CanvasBox, CanvasPhoto, CanvasRule, CanvasText, ImageCanvas, PageDesign, Slide
from ppt_backend.render import _tint
from ppt_backend.storyboard import Direction, PageDraft
from ppt_backend.storage import Problem


def dimensions(ratio):
    return (1280 if ratio == "16:9" else 960), 720


def grid_areas(story, with_photo):
    """Accept rectangular CSS grid areas only, with each content block used once."""
    rows = story.region_map
    if not rows or not 2 <= len(rows[0]) <= 12 or any(len(row) != len(rows[0]) for row in rows):
        return ""
    needed = set("ABCDEF"[:len(story.blocks)])
    if with_photo:
        needed.add("P")
    if set("".join(rows)) != needed:
        return ""
    for letter in needed:
        xs, ys = zip(*((x, y) for y, row in enumerate(rows) for x, char in enumerate(row) if char == letter))
        if (max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1) != len(xs):
            return ""
    return " ".join("'" + " ".join(row) + "'" for row in rows)


def _wrap(content, style):
    return f'<div style="{style}">{content}</div>'


def _breaks(value, lines):
    offsets = []
    cursor = 0
    for line in lines[:-1]:
        cursor += len(line)
        if value[cursor:cursor+1] == "\n":
            cursor += 1
        else:
            offsets.append(cursor)
    return offsets


def _bounds(box, width, height, *, text=False):
    # Reserve a few pixels of horizontal slack when the browser's fractional
    # coordinates are rounded to the portable canvas and converted to points.
    x = round(box["x"] * 1000 / width)
    y = round(box["y"] * 1000 / height)
    right = box["x"] + box["w"]
    bottom = box["y"] + box["h"]
    if x < 0 or y < 0 or right > width + 1 or bottom > height + 1:
        raise Problem(422, "outside_page", "内容超过了安全区域，请调整页面结构。")
    w = ceil((box["w"] + 4) * 1000 / width) if text else round(right * 1000 / width) - x
    h = ceil(box["h"] * 1000 / height) if text else round(bottom * 1000 / height) - y
    return dict(x=x, y=y, w=min(1000-x, max(w, 1)), h=min(1000-y, max(h, 1)))


class Layout:
    """Only application-owned CSS is executable. All model strings are escaped text."""

    def __init__(self, page, story: PageDraft, direction: Direction, ratio, *, compact=False):
        self.page = page
        self.story = story
        self.direction = direction
        self.width, self.height = dimensions(ratio)
        self.compact = compact
        self.nodes = {}
        self.gap = 14 if compact else 22
        self.body = 16 if compact or self.width < 1100 else direction.body
        self.kind = "exhibit" if story.chart or story.table else direction.layout
        if self.kind == "exhibit" and not (story.chart or story.table):
            self.kind = "ledger"
        if self.kind == "sequence" and (len(story.blocks) > 4 or self.width < 1100 and len(story.blocks) > 3):
            self.kind = "ledger"
        if self.kind == "comparison" and len(story.blocks) > 3:
            self.kind = "matrix"
        if self.kind == "feature" and not story.photo_subject:
            self.kind = "ledger"
        self.areas = ""
        if not compact and self.kind in {"comparison", "matrix", "feature", "panorama"}:
            self.areas = grid_areas(story, self.kind in {"feature", "panorama"} and bool(story.photo_subject))

    def node(self, kind, style, metadata, value=""):
        key = str(len(self.nodes))
        self.nodes[key] = (kind, metadata)
        return f'<div data-node="{key}" data-kind="{kind}" style="{style}">{value}</div>'

    def text(self, value, size, color, *, bold=False, field="text", css=""):
        if not value:
            return ""
        style = (f"font-size:{size * 4/3:.3f}px;color:{color};font-weight:{700 if bold else 400};"
                 f"width:calc(100% - 6px);white-space:pre-wrap;overflow-wrap:anywhere;{css}")
        return self.node("text", style, dict(text=value if field == "text" else "", size=size,
                                           field=field, color=color, bold=bold), escape(value))

    def panel(self, color, style, shape="rect"):
        extra = {
            "round": "border-radius:12px", "ellipse": "border-radius:50%",
            "triangle": "clip-path:polygon(50% 0,100% 100%,0 100%)",
            "arrow": "clip-path:polygon(0 25%,70% 25%,70% 0,100% 50%,70% 100%,70% 75%,0 75%)",
            "chevron": "clip-path:polygon(0 0,80% 0,100% 50%,80% 100%,0 100%,20% 50%)",
        }.get(shape, "")
        return self.node("panel", f"background:{color};{style};{extra}", dict(color=color, shape=shape))

    def slab(self, color, content, style, shape="rect"):
        back = self.panel(color, "position:absolute;inset:0;z-index:-1", shape)
        return _wrap(back + content, "position:relative;isolation:isolate;" + style)

    def picture(self):
        color = _tint(self.direction.accent, self.direction.paper, .32)
        return self.node("photo", f"position:relative;background:{color};min-height:0;overflow:hidden",
                         dict(subject=self.story.photo_subject))

    def html(self):
        self.nodes.clear()
        if self.kind in {"hero", "feature", "ledger", "panorama"}:
            content = EditorialPages(self).compose()
        else:
            content = render_diagram(self)
        font = getattr(self.direction, "font", "Microsoft YaHei")
        if not font or not all(char.isalnum() or char in " -" for char in font):
            font = "Microsoft YaHei"
        style = ("*{box-sizing:border-box;min-width:0}body{margin:0;"
                 f"font-family:'{font}','Microsoft YaHei',sans-serif;"
                 f"line-height:1.27;background:{self.direction.paper};width:{self.width}px;height:720px}}"
                 "[data-kind=text]{position:relative;flex-shrink:0}")
        return f'<!doctype html><meta charset="utf-8"><style>{style}</style><body id="slide">{content}</body>'

    def compile(self):
        measured = measure_page(self.html(), self.width, self.height)
        if measured["issues"]:
            issue = measured["issues"][0]
            raise Problem(422, issue["code"], issue["message"])
        texts, photos, rules = [], [], []
        exhibit = None
        for key, (kind, attrs) in self.nodes.items():
            box = measured["boxes"][key]
            bounds = _bounds(box, self.width, self.height, text=kind == "text")
            if kind == "text":
                field = attrs["field"]
                value = attrs["text"] if field == "text" else self.page.title if field == "title" else self.story.subtitle
                texts.append(CanvasText(**bounds, **attrs, line_breaks=_breaks(value, box["lines"])))
            elif kind == "photo":
                photos.append(CanvasPhoto(**bounds, **attrs))
            elif kind == "panel":
                rules.append(CanvasRule(**bounds, **attrs))
            elif kind == "exhibit":
                exhibit = CanvasBox(**bounds)
        # In HTML a parent slab is behind its markers even when the children
        # were built first. Paint backgrounds before their contained strokes.
        rules.sort(key=lambda rule: rule.w * rule.h, reverse=True)
        canvas = ImageCanvas(background=self.direction.paper, browser_layout=True, texts=texts, photos=photos,
                             direction=f"HTML · {self.kind} · {self.direction.photography}", rules=rules, exhibit=exhibit)
        data = self.page.model_dump()
        data.update(image_canvas=canvas, full_page=None, notes=self.story.notes, subtitle=self.story.subtitle, composition=self.kind,
                    table=self.story.table, chart=self.story.chart, image=None, background_image=None, native_copy=None,
                    design=PageDesign(layout="exhibit", entrance="wipe" if self.kind == "sequence" else "fade"))
        return Slide.model_validate(data)
