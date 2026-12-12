"""Compose safe, flowing slide HTML and compile its measured boxes to editable objects."""

from __future__ import annotations

from html import escape
from math import ceil

from ppt_backend.browser_layout import measure_page
from ppt_backend.models import CanvasBox, CanvasPhoto, CanvasRule, CanvasText, ImageCanvas, PageDesign, Slide
from ppt_backend.render import _readable, _tint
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
            "arrow": "clip-path:polygon(0 25%,70% 25%,70% 0,100% 50%,70% 100%,70% 75%,0 75%)",
            "chevron": "clip-path:polygon(0 0,80% 0,100% 50%,80% 100%,0 100%,20% 50%)",
        }.get(shape, "")
        return self.node("panel", f"background:{color};{style};{extra}", dict(color=color, shape=shape))

    def slab(self, color, content, style, shape="rect"):
        back = self.panel(color, "position:absolute;inset:0", shape)
        return _wrap(back + content, "position:relative;" + style)

    def picture(self):
        color = _tint(self.direction.accent, self.direction.paper, .32)
        return self.node("photo", f"position:relative;background:{color};min-height:0;overflow:hidden",
                         dict(subject=self.story.photo_subject))

    def heading(self, hero=False):
        d = self.direction
        mark = self.panel(d.accent, "width:44px;height:6px;flex:none")
        label = self.text(self.story.eyebrow, 16, d.accent, bold=True, css="flex:1")
        kicker = _wrap(mark + label, "display:flex;align-items:center;gap:14px")
        size = (37 if self.compact else 43) if hero else (27 if self.compact else d.headline)
        if self.width < 1100 or len(self.page.title) > 34:
            size = max(24, size - 5)
        if hero and self.story.photo_subject:
            # Budget two balanced lines at the chosen photo/text split.
            width = self.width * (100 - self.story.photo_share) / 100 - (78 if self.compact else 118)
            units = sum(.58 if char.isascii() else 1 for char in self.page.title)
            size = max(27, min(size, int(width * 1.43 / max(units, 1))))
        title = self.text(self.page.title, size, d.ink, bold=True, field="title", css="text-wrap:balance")
        sub = self.text(self.story.subtitle, self.body + (2 if hero else 0), d.secondary, field="subtitle",
                        css="text-wrap:balance")
        return _wrap(kicker + title + sub, f"display:grid;gap:{self.gap if hero else 9}px")

    def conclusion(self):
        if not self.story.takeaway:
            return ""
        d = self.direction
        ink = _readable("#FFFFFF", d.strong)
        marker = self.panel(d.accent, "position:absolute;left:0;top:0;bottom:0;width:8px")
        content = self.text(self.story.takeaway, self.body, ink, bold=True)
        return self.slab(d.strong, marker + content, "padding:17px 25px 17px 30px")

    def hero(self):
        share = min(self.story.photo_share, 48) if self.compact else self.story.photo_share
        text = self.heading(True)
        for block in self.story.blocks:
            text += self.text(block.heading + "　" + block.body, self.body, self.direction.secondary)
        text += self.panel(self.direction.accent, "height:4px;width:94px")
        text += self.text(self.story.takeaway, self.body, self.direction.accent, bold=True)
        content = _wrap(text, f"padding:{36 if self.compact else 56}px;display:flex;flex-direction:column;"
                              f"justify-content:center;gap:{self.gap+5}px")
        photo = self.picture() if self.story.photo_subject else ""
        if photo:
            accent = self.panel(self.direction.accent, "width:100%;height:7px")
            photo = _wrap(photo + accent, "display:grid;grid-template-rows:minmax(0,1fr) auto;min-height:0")
        left = self.story.photo_side == "left"
        tracks = f"{share}% 1fr" if left else f"1fr {share}%"
        return _wrap(photo + content if left else content + photo,
                     f"display:grid;height:100%;grid-template-columns:{tracks if photo else '1fr'}")

    def rows(self, blocks):
        d = self.direction
        items = []
        # Reserve a full line for short Chinese labels beside photography. Longer
        # labels share the same bounded column, with balanced lines as needed.
        max_units = max(sum(.6 if c.isascii() else 1 for c in block.heading) for block in blocks)
        label_width = ceil(min(max_units, 7) * (self.body + 1) * 4/3 + 44)
        track = f"clamp(26%,{label_width}px,34%)"
        for block in blocks:
            shade = d.strong if block.emphasis else d.surface
            ink = _readable(d.ink, shade)
            label = self.text(block.heading, self.body + 1, ink, bold=True, css="text-wrap:balance")
            detail = self.text(block.body + ("　" + block.example if block.example else ""), self.body, d.ink,
                               css="text-wrap:balance")
            marker = self.panel(d.accent, "position:absolute;left:0;top:15%;bottom:15%;width:5px")
            head = self.slab(shade, marker + label, "display:flex;align-items:center;padding:10px 14px 10px 20px", d.radius)
            items.append(_wrap(head + _wrap(detail, "align-self:center"),
                               f"display:grid;grid-template-columns:{track} 1fr;gap:{self.gap}px"))
        return _wrap("".join(items), f"display:grid;grid-auto-rows:1fr;gap:{8 if self.compact else 13}px")

    def cards(self, blocks):
        d = self.direction
        flow = self.kind == "sequence"
        columns = len(blocks) if flow or self.kind == "comparison" else (3 if len(blocks) in (3,5,6) else 2)
        if len(blocks) == 1:
            columns = 1
        items = []
        gap = (34 if self.compact else 44) if flow else self.gap
        pad = 16 if self.compact else 24
        for i, block in enumerate(blocks):
            color = d.strong if block.emphasis else d.surface
            ink = _readable(d.ink, color)
            accent = _readable(d.accent, color)
            heading = self.text(block.heading, self.body + 4, ink, bold=True, css="text-wrap:balance")
            detail = self.text(block.body, self.body, ink, css="text-wrap:balance")
            if flow:
                marker = self.text(f"{i+1:02d}", 23, accent, bold=True)
                if i + 1 < len(blocks):
                    marker += self.panel(d.accent, f"position:absolute;right:-{gap-4}px;top:44%;width:{gap-8}px;height:22px", "arrow")
            elif self.kind == "comparison":
                marker = self.panel(d.accent, "height:6px;width:62px")
            else:
                marker = self.panel(d.accent, "position:absolute;left:0;top:12%;height:76%;width:6px")
            extra = ""
            if block.example:
                rule = self.panel(_tint(ink, color, .28), "width:100%;height:2px;flex:none")
                extra = rule + self.text(block.example, 16, accent, bold=True)
            content = marker + heading + detail + extra
            style = (f"padding:{pad}px;display:flex;flex-direction:column;justify-content:center;"
                     f"gap:{10 if self.compact else 16}px")
            if self.areas:
                style += f";grid-area:{'ABCDEF'[i]}"
            elif self.kind == "matrix" and len(blocks) == 5 and i == 0:
                style += ";grid-row:span 2"
            items.append(self.slab(color, content, style, d.radius))
        if self.areas:
            if "P" in self.areas:
                items.append(_wrap(self.picture(), "display:grid;grid-area:P;min-height:0"))
            return _wrap("".join(items), f"display:grid;grid-template-areas:{self.areas};"
                         f"grid-template-columns:repeat({len(self.story.region_map[0])},minmax(0,1fr));"
                         f"grid-template-rows:repeat({len(self.story.region_map)},1fr);gap:{self.gap}px")
        return _wrap("".join(items), f"display:grid;grid-template-columns:repeat({columns},minmax(0,1fr));"
                                     f"grid-auto-rows:1fr;gap:{gap}px")

    def body_region(self):
        blocks = self.story.blocks
        if self.kind == "exhibit":
            exhibit = self.node("exhibit", "min-height:245px", {})
            if not blocks:
                return exhibit
            notes = "".join(self.text(b.heading, self.body+2, self.direction.accent, bold=True) +
                            self.text(b.body, self.body, self.direction.ink) for b in blocks)
            rail = self.slab(self.direction.surface, notes, "display:flex;flex-direction:column;"
                             f"justify-content:center;gap:14px;padding:20px", self.direction.radius)
            return _wrap(exhibit + rail, f"display:grid;grid-template-columns:1fr 30%;gap:{self.gap}px")
        if not blocks:
            return ""
        if self.areas:
            return self.cards(blocks)
        if self.kind == "feature":
            photo = self.picture()
            share = self.story.photo_share if not self.compact else min(34, self.story.photo_share)
            text = self.rows(blocks)
            left = self.story.photo_side == "left"
            tracks = f"{share}% 1fr" if left else f"1fr {share}%"
            return _wrap(photo + text if left else text + photo, f"display:grid;grid-template-columns:{tracks};gap:{self.gap}px")
        if self.kind == "ledger":
            return self.rows(blocks)
        return self.cards(blocks)

    def html(self):
        self.nodes.clear()
        if self.kind == "hero":
            content = self.hero()
        else:
            content = self.heading()
            tracks = "auto "
            if self.kind == "panorama" and self.story.photo_subject and not self.areas:
                content += self.picture()
                tracks += "minmax(120px,1.4fr) "
            content += self.body_region()
            tracks += "1fr"
            if self.story.takeaway:
                content += self.conclusion()
                tracks += " auto"
            padding = "25px 36px" if self.compact else "36px 48px"
            content = _wrap(content, f"display:grid;height:100%;grid-template-rows:{tracks};"
                                     f"gap:{self.gap}px;padding:{padding}")
        style = ("*{box-sizing:border-box;min-width:0}body{margin:0;font-family:'Microsoft YaHei',sans-serif;"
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
        data.update(image_canvas=canvas, notes=self.story.notes, subtitle=self.story.subtitle, composition=self.kind,
                    table=self.story.table, chart=self.story.chart, image=None, background_image=None, native_copy=None,
                    design=PageDesign(layout="exhibit", entrance="wipe" if self.kind == "sequence" else "fade"))
        return Slide.model_validate(data)
