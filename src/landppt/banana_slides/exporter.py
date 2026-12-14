"""Exporters for Banana Slides (high-resolution full-bleed PPTX & PDF)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Iterable, Tuple

from PIL import Image
from pptx import Presentation
from pptx.util import Inches


ASPECT_RATIO_INCHES = {
    "16:9": (13.333, 7.5),
    "4:3": (10.0, 7.5),
    "9:16": (7.5, 13.333),
    "1:1": (10.0, 10.0),
}


def build_pptx_bytes(
    *,
    slides: Iterable[Tuple[Path, str, str]],
    aspect_ratio: str = "16:9",
) -> bytes:
    """Create a full-bleed high-res PPTX from `(image_path, title, notes_text)` tuples."""
    width_in, height_in = ASPECT_RATIO_INCHES.get(aspect_ratio or "16:9", (13.333, 7.5))
    prs = Presentation()
    prs.slide_width = Inches(width_in)
    prs.slide_height = Inches(height_in)
    blank_layout = prs.slide_layouts[6]

    count = 0
    for image_path, title, notes_text in slides:
        if not image_path.is_file():
            continue
        slide = prs.slides.add_slide(blank_layout)
        # Fit full bleed preserving image aspect centered inside slide bounds
        with Image.open(image_path) as im:
            img_w, img_h = im.size
        slide_ratio = width_in / height_in
        img_ratio = img_w / img_h if img_h else slide_ratio

        if abs(img_ratio - slide_ratio) < 0.03:
            left, top, pic_w, pic_h = 0.0, 0.0, width_in, height_in
        elif img_ratio > slide_ratio:
            pic_w = width_in
            pic_h = width_in / img_ratio
            left = 0.0
            top = (height_in - pic_h) / 2.0
        else:
            pic_h = height_in
            pic_w = height_in * img_ratio
            top = 0.0
            left = (width_in - pic_w) / 2.0

        slide.shapes.add_picture(
            str(image_path),
            Inches(left),
            Inches(top),
            width=Inches(pic_w),
            height=Inches(pic_h),
        )

        # Attach page title & text into PowerPoint speaker notes for presenter reference
        note_body = "\n".join(part for part in (title.strip(), notes_text.strip()) if part).strip()
        if note_body:
            notes_slide = slide.notes_slide
            notes_slide.notes_text_frame.text = note_body
        count += 1

    if count == 0:
        raise ValueError("当前项目尚无已生成的幻灯片图片，请先生成图片后再导出 PPTX。")

    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def build_pdf_bytes(*, image_paths: Iterable[Path]) -> bytes:
    """Create a crisp multi-page PDF directly from slide images."""
    rgb_images = []
    for path in image_paths:
        if not path.is_file():
            continue
        with Image.open(path) as im:
            rgb_images.append(im.convert("RGB"))

    if not rgb_images:
        raise ValueError("当前项目尚无已生成的幻灯片图片，请先生成图片后再导出 PDF。")

    buf = BytesIO()
    first, rest = rgb_images[0], rgb_images[1:]
    first.save(buf, format="PDF", resolution=150.0, save_all=True, append_images=rest)
    for im in rgb_images:
        im.close()
    return buf.getvalue()
