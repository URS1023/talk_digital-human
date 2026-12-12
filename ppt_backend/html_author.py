"""Produce a browser-measured slide through the portal's existing draft and page events."""

from __future__ import annotations

import base64
from dataclasses import replace

from pydantic import ValidationError

from ppt_backend import image_author, visual_review
from ppt_backend.ai import LAST_MODEL
from ppt_backend.browser_layout import BrowserUnavailable, measure_page
from ppt_backend.html_layout import Layout, dimensions
from ppt_backend.render import checks, correct_canvas_contrast, editable_html
from ppt_backend.storage import Problem
from ppt_backend.storyboard import Block, PageDraft, write_page


def draft_html(page, direction, ratio, partial):
    """Paint partial, validated text into the same HTML grid as the finished page."""
    from ppt_backend.diagram_layouts import attach_exhibit_preview

    blocks = []
    for block in partial.get("blocks") or []:
        if isinstance(block, dict) and block.get("heading"):
            blocks.append(Block.model_validate({**block, "body": block.get("body") or "…"}))
    fields = {key: partial[key] for key in ("eyebrow", "subtitle", "region_map", "takeaway", "photo_subject",
                                            "photo_side", "photo_share") if partial.get(key)}
    story = PageDraft(**fields, blocks=blocks)
    if not direction.with_photo:
        story.photo_subject = ""
    layout = Layout(page, story, direction, ratio)
    attach_exhibit_preview(layout, partial)
    return layout.html()


def _check(slide, theme, ratio):
    correct_canvas_contrast(slide)
    for issue in checks([slide], theme, ratio):
        if issue["severity"] == "error" or issue["code"] == "low_contrast":
            raise Problem(422, issue["code"], issue["message"])


def fit(page, story, direction, ratio, theme):
    """Reflow whole regions first. Never shrink the body below 16pt to fit."""
    if not story.blocks and not story.chart and not story.table and direction.layout != "hero":
        raise Problem(422, "empty_body", "需要补充本页的具体论据。")
    options = [(direction, False, story), (direction, True, story)]
    if story.table or story.chart:
        # A native table with long entries can need the entire page. Retain
        # the observations in speaker notes, leaving the data and takeaway visible.
        insights = "\n".join(f"{b.heading}：{b.body} {b.example}".rstrip() for b in story.blocks)
        detailed = "\n\n".join(filter(None, [story.notes, insights]))
        if story.blocks and len(detailed) <= 4000:
            options.append((direction, True, story.model_copy(update={"blocks": [], "notes": detailed})))
    elif direction.layout in {"sequence", "comparison", "matrix"}:
        options.append((replace(direction, layout="ledger"), True, story))
    for choice, compact, candidate in options:
        try:
            slide = Layout(page, candidate, choice, ratio, compact=compact).compile()
            _check(slide, theme, ratio)
            return slide, compact
        except Problem as error:
            last = error
        except ValidationError:
            last = Problem(422, "layout_invalid", "版面空间不足，请缩短文字并减少分组。")
    raise last


def _render_check(slide, theme, ratio, position, images):
    html = editable_html(slide, theme, ratio, position)
    for asset_id, raw in images.items():
        data = base64.b64encode(raw).decode("ascii")
        html = html.replace(f'src="/local-ppt/asset/{asset_id}"', f'src="data:image/jpeg;base64,{data}"')
    result = measure_page(html, *dimensions(ratio), screenshot=True)
    if result["issues"]:
        issue = result["issues"][0]
        raise Problem(422, issue["code"], issue["message"] + " · " + issue["element"])
    return result["png"]


def _reusable_photo(page, instructions, story, supplied):
    if instructions:
        if story.photo_action == "replace":
            return None
        canvas = getattr(page, "image_canvas", None)
        if canvas and canvas.photos and canvas.photos[0].asset_id:
            photo = canvas.photos[0]
            story.photo_subject = photo.subject
            return photo.asset_id
    return supplied


def author(store, job, project, page, position, theme, direction, sources, chart, instructions, stream, display,
           supplied_photo=None):
    report = {"layout_planned": direction.layout, "passes": [], "vision": "unconfigured"}
    correction = None
    photos = {}
    best = None
    for attempt in range(2):
        if attempt:
            stream.restart()
        try:
            story = write_page(project, page, position, direction, sources, chart, instructions, stream, correction)
            reusable = _reusable_photo(page, instructions, story, supplied_photo) if direction.with_photo else None
            if direction.with_photo and len(story.photo_subject) < 3:
                story.photo_subject = (page.title + " · " + direction.photography)[:180]
            if correction and correction.get("action") == "enlarge_photo":
                story.photo_share = 52
            slide, compact = fit(page, story, direction, project.ratio, theme)
            display(slide, "design")
            if slide.image_canvas.photos:
                photo = slide.image_canvas.photos[0]
                if photos or reusable:
                    photo.asset_id = next(iter(photos), reusable)
                else:
                    image_author.artwork(store, job, slide, project.ratio, position)
                if photo.asset_id not in photos:
                    with store.connection() as db:
                        store.asset(db, job["workspace"], photo.asset_id)
                    photos[photo.asset_id] = (store.root / "assets" / photo.asset_id).read_bytes()
            display(slide, "review")
            screenshot = _render_check(slide, theme, project.ratio, position, photos)
        except BrowserUnavailable as exc:
            if best:
                report["repair_error"] = "browser_unavailable"
                break
            if photos:
                # Avoid buying a second image from the legacy fallback after a successful art request.
                raise Problem(503, "browser_unavailable", "配图已完成，浏览器暂时无法复查版面。") from exc
            raise
        except Problem as exc:
            if exc.payload["code"] in {"lease_lost", "job_cancelled"}:
                raise
            if best:
                report["repair_error"] = exc.payload["code"]
                break
            if attempt or (exc.status != 422 and exc.payload["code"] != "model_invalid_output"):
                raise
            report["passes"].append({"error": exc.payload["code"]})
            correction = {"issue": exc.payload["message"], "instruction":
                          "Remove unsupported figures from every field, including notes. Use qualitative examples."
                          if exc.payload["code"] == "unsupported_number" else
                          "Recompose with shorter headings and body copy. Keep facts, move the details to notes."}
            continue

        record = {"layout": slide.composition, "compact": compact, "browser": "passed"}
        report["passes"].append(record)
        try:
            review = visual_review.review_page(screenshot, slide.title, slide.composition, page.decision)
        except Problem as error:
            report["vision"] = error.payload["code"]
            review = None
        if review:
            report["vision"] = "completed"
            record["review"] = review.model_dump()
        score = review.score if review else 0
        if best is None or score > best[0]:
            best = score, slide
        if not review or (review.action == "accept" and score >= 90):
            break
        correction = review.model_dump()
        if review.action == "reflow" and direction.layout in {"comparison", "matrix", "ledger"}:
            direction = replace(direction, layout="ledger" if direction.layout != "ledger" else "matrix")
    chosen = best[1]
    report["layout"] = chosen.composition
    return {"slide": chosen.model_dump(), "model": LAST_MODEL.get(), "layout_review": report}
