"""Smart narration pointer engine ported from ai_talk and calibrated for 1080p broadcast stages.

Features:
- 6 vector pointer shapes (default: enlarged white-fill black-outline pointing hand)
- Automatic light/dark slide luminance detection for crisp contrast
- Smooth quadratic Bezier arc glides between focus waypoints inside the slide frame
- Pure ASS vector drawing overlay (zero PNG frame sequences, blazingly fast FFmpeg burn-in)
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from io import BytesIO
from math import hypot
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image

STAGE_W, STAGE_H = 1920, 1080

SHAPES: Dict[str, Tuple[Tuple[float, float], ...]] = {
    # Enlarged pointing hand cursor traced cleanly for crisp 1080p rendering
    "hand": (
        (1, 1), (0, 1), (0, 3), (9, 18), (9, 19), (7, 21), (2, 21),
        (1, 22), (1, 23), (2, 24), (8, 26), (11, 26), (12, 27),
        (18, 27), (21, 26), (25, 23), (27, 18), (28, 14), (26, 9),
        (22, 2), (20, 2), (18, 3), (22, 8), (21, 9), (19, 8),
        (17, 3), (16, 3), (14, 3), (13, 4), (13, 5), (17, 10),
        (16, 11), (14, 10), (11, 4), (10, 4), (8, 5), (8, 6),
        (13, 14), (12, 15), (10, 13), (4, 1), (2, 0),
    ),
    "arrow": ((0, 0), (18, 7), (11, 12), (6, 22)),
    "diamond": ((0, 10), (9, 0), (18, 10), (9, 20)),
    "pin": ((9, 0), (13, 1), (16, 5), (18, 10), (15, 15), (9, 24), (3, 15), (0, 10), (2, 5), (5, 1)),
    "dot": ((9, 0), (14, 2), (17, 6), (18, 9), (16, 14), (13, 17), (9, 18), (4, 16), (1, 13), (0, 9), (2, 4), (5, 1)),
    "crosshair": ((7, 0), (11, 0), (11, 7), (18, 7), (18, 11), (11, 11), (11, 18), (7, 18), (7, 11), (0, 11), (0, 7), (7, 7)),
}

FACETS: Dict[str, Tuple[Tuple[float, float], ...]] = {
    "arrow": ((0, 0), (11, 12), (6, 22)),
    "diamond": ((9, 0), (18, 10), (9, 20), (12, 10)),
    "pin": ((9, 5), (13, 9), (9, 13), (5, 9)),
}

# Scale up slightly from 720p base so the pointer reads effortlessly at 1080p
_POINTER_SCALE = 1.45


def auto_pointer_color(slide_png: Optional[bytes]) -> str:
    """Detect whether the slide background is dark or light and pick a high-contrast pointer fill."""
    if not slide_png:
        return "#ffffff"
    try:
        with Image.open(BytesIO(slide_png)) as img:
            sample = img.convert("RGB").resize((64, 36), Image.Resampling.BILINEAR)
            pixels = list(sample.getdata())
        avg_luma = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in pixels) / max(len(pixels), 1)
        return "#ffffff" if avg_luma < 138 else "#111827"
    except Exception:
        return "#ffffff"


def resolve_pointer_visual(
    shape: str = "hand",
    color: str = "auto",
    slide_png: Optional[bytes] = None,
) -> Dict[str, Any]:
    clean_shape = shape if shape in SHAPES else "hand"
    if color == "auto" or not re.fullmatch(r"#[0-9a-fA-F]{6}", color or ""):
        fill = auto_pointer_color(slide_png)
    else:
        fill = color.lower()
    outline = "#0f172a" if fill in {"#ffffff", "#f8fafc", "#fef08a"} else "#ffffff"
    scaled_vertices = tuple((x * _POINTER_SCALE, y * _POINTER_SCALE) for x, y in SHAPES[clean_shape])
    raw_facet = FACETS.get(clean_shape)
    scaled_facet = tuple((x * _POINTER_SCALE, y * _POINTER_SCALE) for x, y in raw_facet) if raw_facet else None
    return {
        "shape": clean_shape,
        "color": fill,
        "outline": outline,
        "stroke": 3.0 if clean_shape == "hand" else 2.6,
        "vertices": scaled_vertices,
        "facet": scaled_facet,
    }


def match_narration(script: str, regions: Sequence[dict]) -> List[Dict[str, float]]:
    """Anchor each clause to actual recognized text; leave unrelated clauses unpointed."""
    def clean(text: str) -> str:
        return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())

    lines = []
    for box in regions[:500]:
        try:
            words = clean(str(box.get("text") or ""))[:300]
            if len(words) < 2 or float(box.get("confidence", 1)) < 0.45:
                continue
            x, y = float(box["x"]) + float(box["w"]) / 2, float(box["y"]) + float(box["h"]) / 2
            if 0 <= x <= 1 and 0 <= y <= 1:
                lines.append((words, x, y))
        except (AttributeError, ValueError, KeyError, TypeError):
            continue

    result = []
    for clause in re.finditer(r"[^，。！？；,.!?;\n]+", script[:4000]):
        text = clean(clause[0])
        if len(text) < 2:
            continue
        best = None
        for words, x, y in lines:
            length = SequenceMatcher(None, text, words, autojunk=False).find_longest_match().size
            if length < 2 or (length < 4 and length / min(len(text), len(words)) < 0.5):
                continue
            score = length + length / len(words)
            if best is None or score > best[0]:
                best = (score, x, y)
        if not best:
            continue
        _, x, y = best
        if result and (result[-1]["x"], result[-1]["y"]) == (x, y):
            continue
        result.append({"x": x, "y": y, "at": clause.start() / max(len(script), 1)})
        if len(result) >= 64:
            break
    return result


def build_pointer_actions(
    script: str,
    waypoints: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Build timed pointer actions in normalized slide coordinates (0..1, 0..1).

    If manual/OCR waypoints are provided (`[{"x": 0.25, "y": 0.4, "at": 0.15}, ...]`),
    use them; otherwise synthesize natural reading-order focus stops scaled to script clauses
    so the pointer glides purposefully across key slide zones while staying inside bounds.
    """
    if waypoints is not None and not waypoints:
        return []
    stops: List[Tuple[float, Tuple[float, float]]] = []
    if waypoints:
        n = len(waypoints)
        for idx, wp in enumerate(waypoints):
            try:
                x = max(0.0, min(1.0, float(wp.get("x", 0.3))))
                y = max(0.0, min(1.0, float(wp.get("y", 0.35))))
                at = wp.get("at")
                t = float(at) if at is not None else (idx / max(n, 1))
                t = max(0.0, min(1.0, t))
                stops.append((t, (x, y)))
            except (TypeError, ValueError):
                continue

    if not stops:
        clauses = [
            c.strip()
            for c in re.findall(r"[^，。！？；,.!?;]+[，。！？；,.!?;]*", (script or "").strip())
            if c.strip()
        ]
        # Natural presentation scanning cadence: title -> left-upper -> center -> right/lower focus
        presets = [
            (0.22, 0.20),
            (0.20, 0.48),
            (0.50, 0.48),
            (0.76, 0.50),
            (0.32, 0.72),
            (0.68, 0.72),
        ]
        count = max(2, min(len(presets), max(2, len(clauses))))
        total_len = sum(len(c) for c in clauses[:count]) or count
        acc = 0
        for i in range(count):
            t = 0.0 if i == 0 else min(0.9, acc / total_len)
            stops.append((t, presets[i]))
            acc += len(clauses[i]) if i < len(clauses) else 1

    stops.sort(key=lambda item: item[0])
    actions: List[Dict[str, Any]] = []
    for start, (x, y) in stops:
        if actions:
            prev = actions[-1]
            ox, oy = prev["x"], prev["y"]
            dist = hypot((x - ox) * 1280, (y - oy) * 720)
            if dist < 14 or start <= prev["start"]:
                continue
            prev["end"] = start
            travel = min(0.58, 0.18 + dist / 1500.0)
        else:
            ox, oy = x, y
            travel = 0.0
        actions.append(
            {
                "start": start,
                "end": 1.0,
                "x": x,
                "y": y,
                "origin": (ox, oy),
                "travel": travel,
            }
        )

    # Add gentle curved Bezier mid-point so cross-region glides feel organic
    for act in actions:
        fx, fy = act["origin"]
        tx, ty = act["x"], act["y"]
        dx, dy = (tx - fx) * 1280, (ty - fy) * 720
        dist = hypot(dx, dy)
        if dist < 42:
            continue
        bend = min(22.0, dist * 0.11) / dist
        bend = -bend if dx > 0 else bend
        vx = max(0.05, min(0.92, (fx + tx) / 2 - dy * bend / 1280))
        vy = max(0.08, min(0.88, (fy + ty) / 2 + dx * bend / 720))
        act["via"] = (vx, vy)
    return actions


def _ass_path(points: Sequence[Tuple[float, float]]) -> str:
    first, *rest = points
    return f"m {round(first[0])} {round(first[1])} l " + " ".join(f"{round(x)} {round(y)}" for x, y in rest)


def _ass_time(seconds: float) -> str:
    cs = round(max(0.0, seconds) * 100)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, frac = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{frac:02d}"


def _ass_color(hex_color: str, alpha: str = "00") -> str:
    r, g, b = hex_color[1:3], hex_color[3:5], hex_color[5:7]
    return f"&H{alpha}{b}{g}{r}"


def write_pointer_ass(
    path: Path,
    actions: List[Dict[str, Any]],
    duration: float,
    visual: Dict[str, Any],
    *,
    slide_box: Tuple[int, int, int, int] = (76, 104, 1392, 783),
    hold: float = 0.0,
) -> Path:
    """Write a 1920x1080 ASS vector animation mapping normalized slide points onto `slide_box`."""
    bx, by, bw, bh = slide_box
    fill = _ass_color(visual["color"])
    outline = _ass_color(visual["outline"], "15")
    facet_fill = _ass_color(visual["outline"], "A6")
    border = float(visual.get("stroke", 2.8)) / 2.0

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {STAGE_W}",
        f"PlayResY: {STAGE_H}",
        "ScaledBorderAndShadow: yes",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Pointer,Arial,24,{fill},{fill},{outline},&H00000000,0,0,0,0,100,100,0,0,1,{border:.2f},0,7,0,0,0,1",
        f"Style: Facet,Arial,24,{facet_fill},{facet_fill},{outline},&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    vertices = visual["vertices"]
    glyph = _ass_path((*vertices, vertices[0]))
    facet = visual.get("facet")
    facet_glyph = ""
    inset_x = inset_y = 0.0
    if facet:
        inset_x = min(x for x, _ in facet)
        inset_y = min(y for _, y in facet)
        inset = [(x - inset_x, y - inset_y) for x, y in facet]
        facet_glyph = _ass_path((*inset, inset[0]))

    def emit(t0: float, t1: float, p0: Tuple[int, int], p1: Optional[Tuple[int, int]] = None) -> None:
        st, et = _ass_time(t0), _ass_time(t1)
        if st == et:
            return
        if p1 is not None:
            tag = f"move({p0[0]},{p0[1]},{p1[0]},{p1[1]})"
        else:
            tag = f"pos({p0[0]},{p0[1]})"
        lines.append(f"Dialogue: 0,{st},{et},Pointer,,0,0,0,,{{\\an7\\{tag}\\p1}}{glyph}")
        if facet_glyph:
            ox, oy = round(inset_x), round(inset_y)
            if p1 is not None:
                ftag = f"move({p0[0] + ox},{p0[1] + oy},{p1[0] + ox},{p1[1] + oy})"
            else:
                ftag = f"pos({p0[0] + ox},{p0[1] + oy})"
            lines.append(f"Dialogue: 1,{st},{et},Facet,,0,0,0,,{{\\an7\\{ftag}\\p1}}{facet_glyph}")

    for act in actions:
        start = act["start"] * duration
        end = act["end"] * duration
        moving = min(float(act.get("travel") or 0.0), max(0.0, (end - start) * 0.65))
        fx, fy = act["origin"]
        tx, ty = act["x"], act["y"]
        vx, vy = act.get("via", ((fx + tx) / 2, (fy + ty) / 2))

        def eval_pos(progress: float) -> Tuple[int, int]:
            eased = progress * progress * (3 - 2 * progress)
            rem = 1.0 - eased
            nx = rem * rem * fx + 2 * rem * eased * vx + eased * eased * tx
            ny = rem * rem * fy + 2 * rem * eased * vy + eased * eased * ty
            return (round(bx + nx * bw), round(by + ny * bh))

        if moving > 0.02:
            steps = max(2, round(moving * 24))
            for s in range(steps):
                a, b = s / steps, (s + 1) / steps
                emit(start + a * moving, start + b * moving, eval_pos(a), eval_pos(b))
        emit(start + moving, end + (hold if act["end"] >= 0.999 else 0.0), eval_pos(1.0))

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
