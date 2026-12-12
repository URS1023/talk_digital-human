"""Editable frontispieces, picture stories and concise action registers.

Only the geometry of these grids is compiled. Every mark is a PowerPoint shape,
each line of copy remains a text field, and the photo is a separate asset.
"""

from __future__ import annotations

from functools import lru_cache
import logging
from math import ceil
import re

from ppt_backend.render import _readable, _tint


def _box(content, style):
    return f'<div style="{style}">{content}</div>'


def _units(text):
    return sum(.58 if char.isascii() else 1 for char in text)


@lru_cache(maxsize=384)
def _word_boundaries(title):
    """Prefer complete Chinese words over a mathematically even title split."""
    if not re.search(r"[\u3400-\u9fff]", title):
        return ()
    try:
        import jieba
    except ImportError:
        return ()
    jieba.setLogLevel(logging.WARNING)
    return tuple(end for _, _, end in jieba.tokenize(title) if 0 < end < len(title))


def _title_lines(title, available, size, minimum):
    """Prefer a natural clause boundary to a single dangling Chinese character."""
    units = _units(title)
    capacity = (available - 8) * .735
    if units * size <= capacity or "\n" in title:
        return title, size
    size_for_one = int(capacity / units)
    if size_for_one >= max(minimum, size * .82):
        return title, size_for_one
    options = []
    for split in re.finditer(r"[，：。、；！？｜—]|(?=如何|为何|为什么|走向|推动|驱动|升级为|实现|进入|让|把|从)", title):
        i = split.end()
        first, last = title[:i], title[i:]
        left, right = _units(first), _units(last)
        if min(left, right) < units * .32:
            continue
        fit = int(capacity / max(left, right))
        if fit >= max(size * .75, minimum):
            options.append((bool(split.group()), fit, first, last))
    if options:
        _, fit, first, last = max(options)
        return first + "\n" + last, min(size, fit)
    for split in _word_boundaries(title):
        first, last = title[:split], title[split:]
        if first.endswith(("第", "与", "及", "和", "、", "从", "对", "让", "在", "通过", "把")):
            continue
        if last.startswith(("，", "：", "的", "与", "了", "和", "、", "。")):
            continue
        shorter, longer = sorted((_units(first), _units(last)))
        fit = int(capacity / longer)
        if fit >= max(minimum, size * .76) and shorter >= units * .32:
            options.append((shorter / longer + (.22 if first.endswith("的") else 0), fit, first, last))
    if options:
        _, fit, first, last = max(options)
        return first + "\n" + last, min(size, fit)
    return title, size


class EditorialPages:
    def __init__(self, layout):
        self.l = layout
        self.d = layout.direction
        self.s = layout.story
        self.style = getattr(self.d, "style", "consulting")
        self.gold = getattr(self.d, "highlight", self.d.accent)
        self.book = self.style in {"editorial", "heritage", "fresh"}
        self.compact = layout.compact
        self.narrow = layout.width < 1100
        self.margin = 30 if self.compact else 38 if self.narrow else 54
        self.gap = 11 if self.compact else 17
        self.size = layout.body
        self.hairline = _tint(self.d.ink, self.d.paper, .24)
        self.left = self.s.photo_side == "left"
        self.share = self.s.photo_share
        self.photo = bool(self.s.photo_subject)

    def compose(self):
        if self.l.kind == "hero":
            return self.cover()
        if not self.photo or self.l.kind == "ledger":
            return self.register()
        if self.l.areas:
            # A full-height photo column can use the magazine composition
            # while preserving the author's placement and crop ratio.
            rows = self.s.region_map
            width = len(rows[0])
            indices = [i for i, name in enumerate(rows[0]) if name == "P"]
            is_split = (len(rows) == len(self.s.blocks) and indices and
                        (indices[0] == 0 or indices[-1] == width - 1) and all(
                            [i for i, c in enumerate(row) if c == "P"] == indices and
                            set(row) == {"P", chr(65 + j)} for j, row in enumerate(rows)))
            if is_split:
                self.left = indices[0] == 0
                self.share = round(100 * len(indices) / width)
            else:
                return self.free_grid()
        if self.compact and self.narrow and len(self.s.blocks) > 4:
            return self.dense_feature()
        if self.l.kind == "panorama" and not self.compact and 1 <= len(self.s.blocks) <= 3:
            return self.panorama()
        return self.feature()

    def _line(self, color=None, height=2):
        return self.l.panel(color or self.hairline, f"height:{height}px;width:100%;flex:none")

    def _label(self, paper=None, ink=None):
        """Optical punctuation to identify a section without another filled strip."""
        paper = paper or self.d.paper
        ink = ink or _readable(self.d.accent, paper)
        shape = "ellipse" if self.style in {"education", "fresh", "heritage"} else "rect"
        if self.style in {"technology", "industrial"}:
            mark = "".join(self.l.panel(color, f"width:{width}px;height:16px;flex:none", "chevron")
                           for width, color in ((15, self.gold), (15, self.d.accent)))
        else:
            mark = self.l.panel(self.gold, "height:16px;width:16px;flex:none", shape)
        label = self.l.text(self.s.eyebrow, 16, ink, css="flex:0 1 auto;width:auto;text-wrap:balance", bold=True)
        rule = self.l.panel(_tint(ink, paper, .4), "height:2px;flex:1;min-width:26px")
        return _box(mark + label + rule, "display:flex;align-items:center;gap:10px;position:relative")

    def _heading(self, available, *, cover=False, ink=None, sub=None):
        ink = ink or self.d.ink
        sub = sub or self.d.secondary
        units = max(1, _units(self.l.page.title))
        if cover:
            limit = 46 if self.compact else 57 if self.book else 53
            line_count = 3 if units > 23 and available < 680 else 2
            size = max(27, min(limit, int((available - 10) * .72 * line_count / units)))
        else:
            limit = 26 if self.compact else self.d.headline
            size = max(24, min(limit, int((available - 10) * 1.43 / units)))
        title_copy, size = _title_lines(self.l.page.title, available, size, 27 if cover else 24)
        title = self.l.text(title_copy, size, ink, bold=True, field="title", css="text-wrap:balance")
        subtitle = self.l.text(self.s.subtitle, self.size + (2 if cover else 0), sub,
                               field="subtitle", css="text-wrap:balance")
        return _box(title + subtitle, f"display:grid;align-content:center;gap:{self.gap if cover else 7}px")

    def _recap(self, *, ink=None, vertical=False):
        if not self.s.takeaway:
            return ""
        ink = ink or _readable(self.d.accent, self.d.paper)
        takeaway = self.l.text(self.s.takeaway, self.size, ink, bold=True, css="text-wrap:balance")
        if vertical:
            line = self.l.panel(self.gold, "height:5px;width:70px")
            return _box(line + takeaway, f"display:grid;gap:{self.gap}px;align-content:center")
        line = self.l.panel(self.gold, "width:6px;align-self:stretch")
        return _box(line + takeaway, "display:grid;grid-template-columns:6px 1fr;gap:16px;align-items:center")

    def _art(self):
        """A vector plate when the author requested no photography."""
        d = self.d
        marks = []
        def mark(x, y, w, h, color, shape="rect"):
            marks.append(self.l.panel(color, f"position:absolute;left:{x}%;top:{y}%;width:{w}%;height:{h}%", shape))

        if self.style == "heritage":
            mark(45, 9, 42, 42, self.gold, "ellipse")
            for x, y, w, level in [(7, 33, 85, .22), (32, 47, 66, .51), (0, 58, 65, .74)]:
                mark(x, y, w, 90-y, _tint(d.accent, d.paper, level), "triangle")
            for i, length in enumerate((75, 59, 40)):
                mark(100-length, 91+i*3, length, .55, _tint(d.accent, d.paper, .8-i*.2))
        elif self.style == "executive":
            # A portico in warm metal, set on two shallow steps.
            mark(2, 9, 96, 22, self.gold, "triangle")
            mark(6, 33, 88, 3, self.gold)
            for i in range(6):
                x = 10 + 14.6*i
                mark(x, 40, 7, 40, _tint(self.gold, d.paper, .85))
                mark(x-1, 38, 9, 2, self.gold)
                mark(x-1, 80, 9, 2, self.gold)
            mark(6, 84, 88, 3, self.gold)
            mark(2, 89, 96, 2, self.gold)
        elif self.style == "industrial":
            # Technical section view with registration marks and a machined bore.
            for size, shade in ((80, d.surface), (77, d.paper), (61, d.accent), (50, d.paper),
                                (44, d.surface), (34, d.paper), (25, self.gold)):
                start = (100-size)/2
                mark(start, start, size, size, shade, "ellipse")
            for x, y in ((12, 12), (83, 12), (83, 83), (12, 83)):
                mark(x, y, 5, 5, self.gold, "ellipse")
            for start in (0, 64):
                mark(start, 49.7, 36, .6, d.accent)
                mark(49.7, start, .6, 36, d.accent)
        elif self.style == "cinematic":
            mark(4, 4, 92, 92, self.gold, "ellipse")
            mark(6, 6, 88, 88, d.paper, "ellipse")
            mark(14, 14, 72, 72, _tint(self.gold, d.paper, .75), "ellipse")
            for i in range(9):
                mark(11, 51+i*4.5, 78, 1.2+i*.32, d.paper)
        elif self.style == "technology":
            # Alternating rings are portable to PowerPoint, PDF and HTML.
            for i, level in enumerate((.13, .21, .34, .48, .7)):
                diameter = 98 - i*16
                inset = (100 - diameter)/2
                mark(inset, inset, diameter, diameter, _tint(d.accent, d.paper, level), "ellipse")
                pad = .48 if i < 3 else 1.4
                mark(inset+pad, inset+pad, diameter-2*pad, diameter-2*pad, d.paper, "ellipse")
            for x, y, size in [(48, 7, 4), (18, 31, 4), (68, 60, 6), (46, 46, 8)]:
                mark(x, y, size, size, self.gold, "ellipse")
        elif self.style == "fresh":
            mark(47, 14, 3, 31, d.ink)
            mark(18, 8, 29, 18, self.gold, "ellipse")
            mark(50, 0, 36, 24, d.accent, "ellipse")
            for x, y, color in ((10, 32, self.gold), (47, 32, d.accent), (29, 62, d.ink)):
                mark(x, y, 36, 36, color, "ellipse")
                mark(x+10, y+8, 8, 5, d.paper, "ellipse")
        elif self.style == "editorial":
            mark(3, 3, 76, 90, d.ink)
            mark(7, 7, 68, 82, d.paper)
            mark(33, 25, 65, 65, d.accent, "ellipse")
            for i in range(7):
                mark(15, 17+i*9, 31-i*2, 3, d.ink)
        elif self.style == "education":
            for x, y, w, color in [(0, 0, 46, d.accent), (48, 0, 24, self.gold), (74, 0, 24, d.ink),
                                   (48, 26, 50, d.surface), (0, 48, 46, self.gold), (74, 78, 20, d.accent)]:
                mark(x, y, w, w, color, "ellipse")
            mark(12, 12, 22, 22, d.paper, "ellipse")
            mark(57, 35, 32, 32, d.accent, "ellipse")
        else:
            for i in range(6):
                mark(i*16, 65-i*11, 14, 28+i*11, _tint(d.accent, d.paper, .25+i*.13))
                mark(i*16, 61-i*11, 14, 2, self.gold)
        return _box("".join(marks), "position:relative;width:92%;aspect-ratio:1;align-self:center;justify-self:center")

    def _photo(self, *, framed=False):
        picture = self.l.picture()
        if framed:
            # The offset matte is a separate shape, not baked into the photograph.
            matte = self.l.panel(self.gold, "position:absolute;right:0;bottom:0;width:74%;height:58%")
            return _box(matte + picture, "display:grid;position:relative;min-height:0;padding:0 17px 17px 0")
        return _box(picture, "display:grid;min-height:0")

    def _split(self, copy, plate, share):
        cols = f"{share}% 1fr" if self.left else f"1fr {share}%"
        layers = plate + copy if self.left else copy + plate
        return _box(layers, f"display:grid;height:100%;grid-template-columns:{cols}")

    def cover(self):
        if (self.photo and not self.compact and not self.s.blocks and
                self.style in {"cinematic", "executive", "heritage"}):
            return self.wide_cover()
        d, m = self.d, self.margin
        share = min(self.share, 42 if self.compact else 54) if self.photo else 37
        if self.photo and self.book:
            share = max(41, share)
        width = self.l.width * (100-share)/100 - 2*m
        title = self._heading(width, cover=True)
        for block in self.s.blocks:
            title += self.l.text(block.heading + "　" + block.body, self.size, d.secondary)
        if self.style in {"industrial", "technology"}:
            # Graduated, editable registration marks from an engineering drawing.
            ticks = "".join(self.l.panel(d.accent if i % 4 == 0 else self.hairline,
                                          f"width:3px;height:{16 if i % 4 == 0 else 8}px")
                            for i in range(17))
            title += _box(ticks, "display:flex;align-items:flex-end;gap:9px")
        title = _box(title, f"display:grid;align-content:center;gap:{self.gap+7}px")
        copy = self._label() + title + self._recap(vertical=self.book)
        copy = _box(copy, f"display:grid;grid-template-rows:auto 1fr auto;padding:{m}px;gap:{self.gap}px")
        if self.photo:
            if self.book or self.style == "education":
                plate = _box(self._photo(framed=True),
                             f"display:grid;padding:{m}px {m if not self.left else 0}px {m}px {m if self.left else 0}px")
            else:
                band = self.l.panel(self.gold, "width:7px")
                plate = _box(self._photo() + band if self.left else band + self._photo(),
                             "display:grid;grid-template-columns:" + ("1fr 7px" if self.left else "7px 1fr"))
        else:
            plate = _box(self._art(), f"display:grid;padding-right:{m}px")
        return self._split(copy, plate, share)

    def wide_cover(self):
        m = self.margin
        left = self._label() + self._heading((self.l.width - 2*m) * .69, cover=True)
        left = _box(left, f"display:grid;gap:{self.gap}px")
        text = _box(left + self._recap(vertical=True),
                    f"display:grid;grid-template-columns:1fr 27%;gap:30px;padding:{m-12}px {m}px")
        bar = self._line(self.gold, 7)
        if self.style == "cinematic":
            elements, columns = self._photo() + bar + text, "minmax(216px,1fr) auto auto"
        else:
            elements, columns = text + bar + self._photo(), "auto auto minmax(216px,1fr)"
        return _box(elements, f"height:100%;display:grid;grid-template-rows:{columns}")

    def _item(self, index, block, *, columns=False, dense=False, broad=False):
        """A numbered annotation with a clear label and a single body paragraph."""
        d = self.d
        color = _readable(d.accent, d.paper)
        heading_color = color if block.emphasis else d.ink
        num_size = 17 if dense else 22 if columns else 20
        number = self.l.text(f"{index+1:02d}", num_size, color, bold=True)
        heading = self.l.text(block.heading, self.size + (1 if dense else 2), heading_color, bold=True,
                              css="text-wrap:balance")
        text = block.body + ("　" + block.example if block.example else "")
        detail = self.l.text(text, self.size, d.secondary, css="text-wrap:pretty")
        rule = self._line(self.gold, 4) if block.emphasis else self._line()
        ncol = ceil(num_size * 2.2)
        if columns:
            label = _box(number + heading, f"display:grid;grid-template-columns:{ncol}px 1fr;gap:9px;align-items:center")
            contents = label + detail
            style = "align-content:start;gap:10px"
        elif broad:
            contents = number + heading + detail
            style = f"grid-template-columns:{ncol}px 24% 1fr;align-items:center;gap:14px"
        else:
            body = _box(heading + detail, "display:grid;gap:4px")
            contents = number + body
            style = f"grid-template-columns:{ncol}px 1fr;align-items:start;gap:9px"
        body = _box(contents, "display:grid;" + style)
        return _box(rule + body, f"display:grid;align-content:start;gap:{7 if dense else 12}px")

    def _list(self, *, broad=False):
        dense = self.compact or self.narrow or len(self.s.blocks) > 3
        items = "".join(self._item(i, b, dense=dense, broad=broad) for i, b in enumerate(self.s.blocks))
        return _box(items, f"display:grid;gap:{8 if dense else 13}px;align-content:space-evenly")

    def feature(self):
        m = self.margin if not self.compact else 24
        share = max(28, min(34 if self.compact else 48, self.share))
        width = self.l.width * (100-share)/100 - 2*m
        heading = self._heading(width)
        heading = _box(self._label() + heading, f"display:grid;gap:{5 if self.compact else 10}px")
        stack = heading + self._list() + self._recap()
        text = _box(stack, f"display:grid;grid-template-rows:auto 1fr auto;gap:{self.gap}px;"
                           f"padding:{m-6}px {m}px")
        plate = self._photo(framed=self.book)
        if self.book:
            plate = _box(plate, f"display:grid;padding:{m}px {m if not self.left else 0}px {m}px {m if self.left else 0}px")
        return self._split(text, plate, share)

    def dense_feature(self):
        """On a crowded 4:3 page give the photo its own space beside the headline."""
        width = self.l.width - 2*self.margin
        heading = self._label() + self._heading(width * .74 - 20)
        header = _box(heading, "display:grid;align-content:center;gap:5px;min-height:132px")
        photo = self._photo()
        masthead = _box(photo + header if self.left else header + photo,
                        "display:grid;gap:20px;grid-template-columns:" + ("26% 1fr" if self.left else "1fr 26%"))
        return _box(masthead + self._list(broad=True) + self._recap(),
                    f"display:grid;grid-template-rows:auto 1fr auto;gap:10px;height:100%;padding:21px {self.margin}px")

    def panorama(self):
        m = self.margin
        lead = self._label() + self._heading(self.l.width * .49 - 2*m)
        lead = _box(lead, f"display:grid;align-content:center;gap:{self.gap}px;padding:{m}px")
        photo = self._photo()
        top = _box(photo + lead if self.left else lead + photo, "display:grid;grid-template-columns:1fr 1fr")
        cols = "".join(self._item(i, block, columns=True) for i, block in enumerate(self.s.blocks))
        cols = _box(cols, f"display:grid;grid-template-columns:repeat({len(self.s.blocks)},1fr);gap:32px")
        bottom = _box(cols + self._recap(), f"display:grid;gap:{self.gap}px;padding:{m-15}px {m}px")
        return _box(top + bottom, "height:100%;display:grid;grid-template-rows:minmax(212px,1fr) auto")

    def free_grid(self):
        """Respect a free-form, validated model map instead of flattening it to columns."""
        m = self.margin
        header = self._label() + self._heading(self.l.width - 2*m)
        nodes = [_box(self._photo(), "grid-area:P;display:grid;min-height:0")]
        for i, block in enumerate(self.s.blocks):
            item = self._item(i, block, dense=True)
            nodes.append(_box(item, f"grid-area:{chr(65+i)};display:grid;align-content:center"))
        grid = _box("".join(nodes), f"display:grid;grid-template-areas:{self.l.areas};"
                    f"grid-template-columns:repeat({len(self.s.region_map[0])},1fr);"
                    f"grid-template-rows:repeat({len(self.s.region_map)},1fr);gap:{self.gap}px")
        return _box(header + grid + self._recap(), f"display:grid;height:100%;grid-template-rows:auto auto 1fr auto;"
                    f"gap:{self.gap}px;padding:{m-12}px {m}px")

    def register(self):
        d, m = self.d, self.margin
        if self.compact or self.narrow or len(self.s.blocks) > 4:
            title = _box(self._label() + self._heading(self.l.width - 2*m), "display:grid;gap:6px")
            return _box(title + self._list(broad=True) + self._recap(),
                        f"display:grid;grid-template-rows:auto 1fr auto;gap:12px;height:100%;padding:28px {m}px")
        # An editorial introduction and a separate register for the actions.
        paper = d.strong
        ink = _readable("#FFFFFF", paper)
        label = self._label(paper, ink)
        title = self._heading(.36*self.l.width - 84, ink=ink, sub=_readable(_tint(ink, paper, .83), paper))
        intro = label + title + self._recap(ink=ink, vertical=True)
        rail = self.l.slab(paper, intro, "display:grid;grid-template-rows:auto 1fr auto;gap:23px;padding:44px 42px")
        text = _box(self._list(), f"display:grid;padding:32px {m}px")
        return _box(rail + text, "display:grid;grid-template-columns:36% 1fr;height:100%")
