"""Editable process, comparison, matrix and evidence pages for the HTML author.

Only Layout.text/panel/node create visible objects. CSS arranges those objects
before measuring them; no CSS-only drawing is lost on the way to PowerPoint.
"""

from __future__ import annotations

from html import escape
from math import ceil, isfinite
from typing import NamedTuple

from ppt_backend.render import _readable, _tint


def _box(content, style):
    return f'<div style="{style}">{content}</div>'


def _units(text):
    return sum(.58 if c.isascii() else 1 for c in text)


class _Preview(NamedTuple):
    html: str
    columns: int = 0  # A chart has no table columns.
    rows: int = 0


def _items(value, limit):
    return value[:limit] if isinstance(value, list) else []


def _copy(value, limit=100):
    return escape(str(value)[:limit]) if type(value) in (str, float, int) else ""


def _table_preview(d, table):
    headers = _items(table.get("headers"), 5)
    rows = [_items(r, 5) for r in _items(table.get("rows"), 6) if isinstance(r, list)]
    n = max([len(headers)] + [len(r) for r in rows])
    if not n:
        return None
    cells = []
    for i, row in enumerate([headers, *rows]):
        bg = d.strong if not i else (d.surface if i % 2 else d.paper)
        ink = _readable("#FFFFFF" if not i else d.ink, bg)
        for j in range(n):
            value = _copy(row[j]) if j < len(row) else ""
            cells.append(_box(value, f"display:flex;align-items:center;padding:5px 12px;overflow:hidden;"
                              f"background:{bg};color:{ink};font-weight:{400 if i else 700}"))
    html = _box("".join(cells), f"display:grid;position:absolute;inset:0;gap:1px;overflow:hidden;"
                f"grid-template-columns:repeat({n},minmax(0,1fr));"
                f"grid-template-rows:repeat({max(4, len(rows)+1)},minmax(0,1fr));"
                "font-size:21px;overflow-wrap:anywhere")
    return _Preview(html, n, len(rows))


def _chart_preview(d, chart):
    title = _copy(chart.get("title"))
    unit = _copy(chart.get("unit"), 12)
    source = _copy(chart.get("source"), 180)
    labels = _items(chart.get("categories"), 6)
    values = [v if type(v) in (int, float) and abs(v) <= 1e12 and isfinite(v) else None
              for v in _items(chart.get("values"), 6)]
    if not title and not labels and not values:
        return None
    points = [0] + [v for v in values if v is not None]
    low, high = min(points), max(points)
    if low == 0 and high <= 100 and unit in {"%", "％"}:
        high = 100
    span = (high - low) or 1
    origin = -low / span * 100
    tracks = []
    for i in range(max(len(labels), len(values))):
        label = _copy(labels[i]) if i < len(labels) else ""
        value = values[i] if i < len(values) else None
        bar = caption = ""
        # A label can arrive several stream chunks before its value. Leave the
        # slot open until a real number arrives, including an explicit zero.
        if value is not None:
            delta = value / span * 100
            bar = _box("", f"position:absolute;left:{min(origin, origin+delta):.3f}%;height:100%;"
                       f"width:{abs(delta):.3f}%;background:{d.accent}")
            caption = f"{value:g}{unit}"
        tracks.append(_box(label, "overflow:hidden") +
                      _box(bar, f"position:relative;height:45%;max-height:34px;background:{d.surface}") +
                      _box(caption, "font-weight:700;overflow:hidden"))
    heading = _box(title, "font-size:27px;font-weight:700")
    data = _box("".join(tracks), "display:grid;grid-template-columns:24% 1fr 20%;column-gap:14px;"
                "grid-auto-rows:1fr;align-items:center;min-height:0")
    html = _box(heading + data + _box(source, "font-size:17px"), "display:grid;position:absolute;inset:0;"
                f"grid-template-rows:auto 1fr auto;overflow:hidden;color:{d.ink};font-size:21px;overflow-wrap:anywhere")
    return _Preview(html)


def attach_exhibit_preview(layout, partial):
    """Use the final exhibit slot without forcing incomplete data through Table/Chart."""
    table, chart = partial.get("table"), partial.get("chart")
    preview = _table_preview(layout.direction, table) if isinstance(table, dict) else None
    if not preview and isinstance(chart, dict):
        preview = _chart_preview(layout.direction, chart)
    if preview:
        layout.kind = "exhibit"
        layout.live_exhibit = preview


class _Diagram:
    def __init__(self, layout):
        self.l = layout
        self.d = layout.direction
        self.s = layout.story
        self.blocks = self.s.blocks
        self.n = len(self.blocks)
        self.style = getattr(self.d, "style", "auto")
        self.highlight = getattr(self.d, "highlight", self.d.accent)
        self.focus = next((i for i, b in enumerate(self.blocks) if b.emphasis), None)
        self.narrow = layout.width < 1100
        self.tight = layout.compact
        self.gap = 12 if self.tight else 20
        self.size = layout.body
        self.fine = _tint(self.d.ink, self.d.paper, .23)
        self.trim = 26 if self.tight else 42
        self.soft = self.style in {"education", "fresh", "heritage"}
        self.vertical_route = (layout.kind == "sequence" and not self.tight and not self.narrow
                               and self.n in {2, 3, 4} and self.style in {"heritage", "editorial", "fresh", "education"})
        # The compilation order becomes the native entrance-animation order.
        self.masthead = "" if self.vertical_route else self.header()

    def text(self, value, size, color, *, bold=False, field="text"):
        return self.l.text(value, size, color, bold=bold, field=field, css="text-wrap:balance")

    def _eyebrow(self, paper):
        if not self.s.eyebrow:
            return ""
        accent = _readable(self.d.accent, paper)
        square = "ellipse" if self.soft else "rect"
        mark = self.l.panel(self.highlight, "width:13px;height:13px;flex:none", square)
        label = self.text(self.s.eyebrow, 16, accent, bold=True)
        return _box(mark + _box(label, "flex:1"), "display:flex;align-items:center;gap:12px")

    def header(self):
        d = self.d
        width = _units(self.l.page.title)
        size = 26 if self.tight else min(d.headline, 31 if self.narrow else 36)
        if width > (22 if self.narrow else 29):
            size = min(size, 27)
        split = (not self.tight and not self.narrow and self.s.subtitle and width < 16
                 and _units(self.s.subtitle) < 26 and self.l.kind in {"matrix", "comparison"})
        if split:
            size = min(size, int((self.l.width - 2*self.trim) * .6 * .72 / max(width, 1)))
        kicker = self._eyebrow(d.paper)
        title = self.text(self.l.page.title, size, d.ink, bold=True, field="title")
        sub = self.text(self.s.subtitle, self.size, d.secondary, field="subtitle")
        if split:
            # A separate deck line to the right leaves room for two full rows.
            left = _box(kicker + title, "display:grid;gap:8px")
            line = self.l.panel(self.fine, "width:2px;height:100%")
            return _box(left + line + sub, "display:grid;grid-template-columns:60% 2px 1fr;"
                        "gap:24px;align-items:center")
        return _box(kicker + title + sub, f"display:grid;gap:{5 if self.tight else 9}px")

    def takeaway(self):
        if not self.s.takeaway:
            return ""
        d = self.d
        ink = _readable(d.accent, d.paper)
        size = self.size if self.tight or self.narrow else self.size + 1
        text = self.text(self.s.takeaway, size, d.ink, bold=True)
        if self.l.kind in {"comparison", "matrix"}:
            mark = self.l.panel(self.highlight, "width:7px;align-self:stretch")
            return _box(mark + text, "display:grid;grid-template-columns:7px 1fr;gap:14px;align-items:center")
        mark = self.l.panel(ink, "width:31px;height:20px", "arrow")
        body = _box(mark + text, "display:grid;grid-template-columns:32px 1fr;gap:14px;align-items:center")
        rule = self.l.panel(self.fine, "height:2px")
        return _box(rule + body, f"display:grid;gap:{10 if self.tight else 16}px")

    def frame(self, body, *, include_takeaway=True):
        foot = self.takeaway() if include_takeaway else ""
        padding = "24px 32px" if self.tight else f"32px {self.trim}px"
        return _box(self.masthead + body + foot,
                    f"display:grid;height:100%;padding:{padding};gap:{self.gap}px;"
                    f"grid-template-rows:auto 1fr{' auto' if foot else ''}")

    def spine(self):
        """An editorial chapter lead and a continuous vertical route beside it."""
        d = self.d
        ink = _readable("#FFFFFF", d.strong)
        accent = _readable(self.highlight, d.strong)
        lead = self._eyebrow(d.strong)
        title = self.l.page.title
        units = max(1, _units(title))
        line_length = ceil(units / (3 if units > 18 else 2))
        if 10 <= units <= 18 and "\n" not in title:
            # The browser measures a deliberate phrase break. Compilation keeps
            # the title field unchanged and stores only its wrapping offset.
            splits = [i+1 for i, ch in enumerate(title) if ch in "，：、"]
            if splits:
                split = min(splits, key=lambda k: abs(_units(title[:k]) - units / 2))
                longest = max(_units(title[:split]), _units(title[split:]))
                if longest <= units * .62:
                    title = title[:split] + "\n" + title[split:]
                    line_length = ceil(longest)
        size = max(26, min(35, int((self.l.width * .32 - 80) * .72 / line_length)))
        lead += self.text(title, size, ink, bold=True, field="title")
        lead += self.text(self.s.subtitle, self.size, _tint(ink, d.strong, .88), field="subtitle")
        if self.s.takeaway:
            lead += self.l.panel(self.highlight, "height:6px;width:85px;margin-top:auto;flex:none")
            lead += self.text(self.s.takeaway, self.size, accent, bold=True)
        lead = self.l.slab(d.strong, lead, "display:flex;flex-direction:column;gap:24px;padding:48px 36px")
        rows = []
        for i, b in enumerate(self.blocks):
            focus = i == self.focus
            fill = d.strong if focus else self.fine
            marker = self.l.panel(fill, "position:absolute;top:50%;left:1px;width:22px;height:22px;"
                                  "margin-top:-11px", "ellipse")
            number = self.text(f"{i+1:02d}", 28, _readable(d.accent, d.paper), bold=True)
            head = self.text(b.heading, self.size+4, d.ink, bold=True)
            if b.example:
                example = self.text(b.example, 16, _readable(d.accent, d.paper), bold=True)
                head = _box(head + example, "display:grid;grid-template-columns:1fr 46%;gap:16px;align-items:center")
            detail = self.text(b.body, self.size, d.secondary)
            copy = _box(head + detail, "display:grid;gap:10px")
            rows.append(_box(marker + number + copy, "position:relative;display:grid;align-items:center;"
                             "grid-template-columns:74px 1fr;gap:12px;padding:12px 0 12px 42px"))
        inset = 50 / self.n
        line = self.l.panel(self.fine, f"position:absolute;left:10px;top:{inset}%;bottom:{inset}%;width:4px")
        route = _box(line + "".join(rows), "display:grid;position:relative;grid-auto-rows:1fr;margin:36px 40px 36px 32px")
        return _box(lead + route, "display:grid;height:100%;grid-template-columns:32% 1fr")

    def sequence(self):
        """Align a connected arrow band, descriptions and outputs on shared rows."""
        d = self.d
        if self.vertical_route:
            return self.spine()
        items = []
        dense = self.tight or self.n == 4 or self.narrow
        for i, b in enumerate(self.blocks):
            focus = i == (self.focus if self.focus is not None else self.n - 1)
            fill = d.accent if focus else _tint(d.ink, d.paper, .12 + i * .075)
            number = self.text(f"{i+1:02d}", 32 if dense else 43, _readable(d.accent, d.paper), bold=True)
            line = self.l.panel(self.fine, "height:2px;flex:1")
            dot = self.l.panel(self.highlight if focus else d.accent, "height:12px;width:12px", "ellipse")
            keys = _box(_box(number, f"width:{76 if dense else 95}px") + line + dot,
                        "display:flex;align-items:center;padding-right:22px")
            # The bevel of a native PowerPoint chevron can be half its height.
            # Keep the text outside that notch, including when it spans two lines.
            label = self.text(b.heading, 19 if dense else 23, _readable(d.ink, fill), bold=True)
            ribbon = self.l.slab(fill, label, "display:flex;align-items:center;min-height:78px;"
                                 "padding:10px 19% 10px 21%", "chevron")
            desc = self.text(b.body, self.size, d.ink)
            example = ""
            if b.example:
                tick = self.l.panel(d.accent, "width:5px;align-self:stretch")
                caption = self.text(b.example, 16, _readable(d.accent, d.paper), bold=True)
                example = _box(tick + caption, "display:grid;grid-template-columns:5px 1fr;gap:12px")
            for track, content in enumerate((keys, ribbon, desc, example), 1):
                if content:
                    pad = "padding:0 16px 0 4px;" if track > 2 else ""
                    items.append(_box(content, f"display:grid;grid-column:{i+1};grid-row:{track};{pad}"))
        body = _box("".join(items), f"display:grid;grid-template-columns:repeat({self.n},minmax(0,1fr));"
                    f"align-content:center;row-gap:{12 if dense else 20}px;column-gap:5px")
        return self.frame(body)

    def comparison(self):
        """Align options horizontally or vertically following the supplied plan."""
        d = self.d
        if self.l.areas:
            standard = "".join(k * (len(self.s.region_map[0]) // self.n) for k in "ABC"[:self.n])
            if any(row != standard for row in self.s.region_map):
                return self.matrix()
        rowwise = not self.l.areas and self.n >= 2 and (
            self.narrow or self.style in {"industrial", "consulting", "executive"})
        examples = any(b.example for b in self.blocks)
        pad = 16 if self.tight or self.narrow else 23
        options = []
        for i, b in enumerate(self.blocks):
            emphasis = i == self.focus
            background = d.strong if emphasis else _tint(d.accent, d.paper, .07 + i * .045)
            ink = _readable(d.ink, background)
            accent = _readable(self.highlight if emphasis else d.accent, background)
            heading = self.text(b.heading, self.size + (3 if rowwise else 6), ink, bold=True)
            body = self.text(b.body, self.size, ink)
            example = self.text(b.example, 16, accent, bold=True)
            if rowwise:
                widths = "23% 1fr 23%" if examples else "26% 1fr"
                bar = self.l.panel(self.highlight if emphasis else d.accent,
                                   "position:absolute;left:0;top:0;bottom:0;width:7px")
                columns = heading + body + (_box(example, "") if examples else "")
                options.append(self.l.slab(background, bar + columns, f"display:grid;grid-template-columns:{widths};"
                                           f"align-items:center;gap:{self.gap}px;padding:{pad}px {pad+7}px"))
            else:
                mark = self.l.panel(self.highlight if emphasis else d.accent, "width:55px;height:6px")
                lead = _box(mark + heading, "display:grid;gap:16px;align-content:start")
                tail = ""
                if examples:
                    rule = self.l.panel(_tint(ink, background, .3), "height:2px") if example else ""
                    tail = _box(rule + example, "display:grid;gap:12px;align-content:start")
                tracks = 3 if examples else 2
                options.append(self.l.slab(background, lead + body + tail,
                                           f"display:grid;grid-row:span {tracks};grid-template-rows:subgrid;"
                                           f"padding:{pad+7}px {pad}px"))
        style = "grid-auto-rows:1fr" if rowwise else (
            f"grid-template-columns:repeat({self.n},1fr);grid-template-rows:auto 1fr{' auto' if examples else ''}")
        body = _box("".join(options), f"display:grid;row-gap:{8 if rowwise else self.gap}px;column-gap:6px;{style}")
        return self.frame(body)

    def matrix(self):
        """Draw the block map as a single editorial mosaic with one focal region."""
        d = self.d
        n = self.n
        if self.l.areas:
            cols = len(self.s.region_map[0])
            grid = f"grid-template-areas:{self.l.areas};grid-template-rows:repeat({len(self.s.region_map)},1fr)"
        else:
            cols = 3 if n in {5, 6} else min(n, 2)
            grid = "grid-auto-rows:1fr"
        focus = self.focus if self.focus is not None else 0
        pad = 14 if self.tight or self.narrow or n > 4 else 22
        items = []
        for i, b in enumerate(self.blocks):
            area = f"grid-area:{'ABCDEF'[i]}" if self.l.areas else ""
            if not self.l.areas and n in {3, 5} and i == focus:
                area = "grid-area:1/1/3/2"
            bg = d.strong if i == focus else _tint(d.accent, d.paper, (.06, .13, .09)[i % 3])
            ink = _readable(d.ink, bg)
            accent = _readable(self.highlight if i == focus else d.accent, bg)
            shape = "ellipse" if self.soft else "rect"
            # The locator shows the actual regions, including asymmetric plans.
            big = False
            if self.l.areas:
                rows = self.s.region_map
                cells = sum(row.count(chr(65+i)) for row in rows)
                big = n > 1 and len(rows) > 1 and cells > (cols * len(rows) * .45)
            glyph_width = 110 if big else (40 if n in {3, 5, 6} else 30)
            glyph_height = 65 if big else 26
            key = ""
            for j in range(n):
                position = f"grid-area:{chr(65+j)}" if self.l.areas else ""
                key += self.l.panel(accent if i == j else _tint(ink, bg, .22), position,
                                    "rect" if self.l.areas else shape)
            glyph = _box(key, f"display:grid;grid-template-columns:repeat({cols},minmax(0,1fr));"
                         f"width:{glyph_width}px;height:{glyph_height}px;gap:{5 if big else 2}px;{grid}")
            title = self.text(b.heading, self.size + (11 if big else 3 if n > 4 else 5), ink, bold=True)
            header = (_box(glyph + title, "display:grid;gap:24px") if big else
                      _box(glyph + title, f"display:grid;grid-template-columns:{glyph_width}px 1fr;gap:13px;"
                            "align-items:center"))
            body = self.text(b.body, self.size + (2 if big else 0), ink)
            example = self.text(b.example, 16, accent, bold=True)
            items.append(self.l.slab(bg, header + body + example, f"display:grid;align-content:center;"
                                      f"gap:{8 if self.tight else 12}px;padding:{pad}px;{area}"))
        mosaic = _box("".join(items), f"display:grid;grid-template-columns:repeat({cols},minmax(0,1fr));"
                      f"gap:{6 if self.tight else 10}px;{grid}")
        return self.frame(mosaic)

    def exhibit(self):
        """Reserve the data region before sizing annotations; no baked-in table image."""
        d = self.d
        preview = getattr(self.l, "live_exhibit", None)
        exhibit = self.l.node("exhibit", "min-height:250px;position:relative", {},
                              preview.html if preview else "")
        if not self.blocks:
            return self.frame(exhibit)
        # Wide tables benefit from full-width columns; use the lower margin for notes.
        cols = preview.columns if preview else len(self.s.table.headers) if self.s.table else 0
        rows = preview.rows if preview else len(self.s.table.rows) if self.s.table else 0
        if cols and (self.narrow or cols >= 5) and self.n <= 2 and rows <= 4:
            findings = []
            for b in self.blocks:
                heading = self.text(b.heading, self.size+1, _readable(d.accent, d.paper), bold=True)
                copy = self.text(b.body, self.size, d.ink)
                findings.append(_box(heading + copy, "display:grid;grid-template-columns:24% 1fr;gap:10px"))
            lower = _box("".join(findings), f"display:grid;grid-template-columns:repeat({self.n},1fr);gap:20px")
            body = _box(exhibit + lower, f"display:grid;grid-template-rows:1fr auto;gap:{self.gap}px")
            return self.frame(body)
        ink = _readable("#FFFFFF", d.strong)
        accent = _readable(self.highlight, d.strong)
        notes = []
        for b in self.blocks:
            if notes:
                notes.append(self.l.panel(_tint(ink, d.strong, .3), "height:2px"))
            notes.append(self.text(b.heading, self.size + (5 if self.n == 1 else 2), ink, bold=True))
            notes.append(self.text(b.body, self.size, _tint(ink, d.strong, .91)))
        embedded = self.n == 1 and not self.narrow and bool(self.s.takeaway)
        if embedded:
            notes.append(self.l.panel(self.highlight, "width:52px;height:6px;margin-top:12px"))
            notes.append(self.text(self.s.takeaway, self.size, accent, bold=True))
        rail = self.l.slab(d.strong, "".join(notes), "display:grid;align-content:center;"
                           f"padding:{16 if self.tight or self.narrow else 25}px;gap:{9 if self.tight else 15}px")
        share = 30 if cols else 34
        if not cols and self.style in {"editorial", "cinematic", "heritage"}:
            body, widths = rail + exhibit, f"{share}% 1fr"
        else:
            body, widths = exhibit + rail, f"1fr {share}%"
        return self.frame(_box(body, f"display:grid;grid-template-columns:{widths};gap:{self.gap}px"),
                          include_takeaway=not embedded)


def render_diagram(layout) -> str:
    """Return a full-height fragment for both incomplete drafts and final pages."""
    drawing = _Diagram(layout)
    if not drawing.n and layout.kind != "exhibit":
        return drawing.frame("<div></div>")
    return {"matrix": drawing.matrix, "sequence": drawing.sequence,
            "comparison": drawing.comparison, "exhibit": drawing.exhibit}[layout.kind]()
