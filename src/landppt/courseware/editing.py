"""Transactions for mixed slides, page-level history and synchronized narration."""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import time
import uuid
from difflib import get_close_matches
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import defer

from ..database.database import SessionLocal
from ..database.models import NarrationAudio, Project, SlideData, SpeechScript
from .models import PageRevision
from .service import add_script, artwork, embedded_frame, image_html


def project(db, uid: int, pid: str, version: int | None = None):
    if version is not None:
        # Compare and swap inside the same transaction as every dependent write.
        saved = db.execute(update(Project).where(Project.project_id == pid, Project.user_id == uid,
                           Project.version == version).values(version=version + 1, updated_at=time.time()))
        if not saved.rowcount:
            project(db, uid, pid)
            raise HTTPException(409, "课件已更新，请刷新后核对最新版本")
    item = db.scalar(select(Project).filter_by(project_id=pid, user_id=uid))
    if not item:
        raise HTTPException(404, "课件不存在或无权访问")
    return item


def page(db, pid, sid):
    row = db.scalar(select(SlideData).filter_by(project_id=pid, slide_id=sid))
    if not row:
        raise HTTPException(404, "此页已移除，请刷新课件")
    return row


def scripts(db, pid):
    result = {}
    for item in db.scalars(select(SpeechScript).filter_by(project_id=pid).order_by(
            (SpeechScript.language == "zh").desc(), SpeechScript.updated_at.desc(), SpeechScript.id.desc())):
        result.setdefault(item.slide_index, item)
    return result


def hash_markup(markup):
    return hashlib.sha256(markup.encode()).hexdigest()


def digest(row):
    return hash_markup(row.html_content)


def overview(uid, pid):
    with SessionLocal() as db:
        p = project(db, uid, pid)
        notes = scripts(db, pid)
        rows = db.scalars(select(SlideData).filter_by(project_id=pid).order_by(SlideData.slide_index))
        slides = []
        for s in rows:
            md = s.slide_metadata or {}
            slides.append(dict(id=s.slide_id, index=s.slide_index, title=s.title, digest=digest(s),
                               kind=md.get("slide_kind", "vector"),
                               script=notes[s.slide_index].script_content if s.slide_index in notes else "",
                               pointer_waypoints=md.get("pointer_waypoints") or []))
        return dict(project_id=pid, title=p.title, version=p.version, slides=slides)


def textbook_excerpt(uid, metadata):
    """Only use cited pages from the author's own textbook, not the entire volume."""
    if metadata.get("source_kind") != "textbook" or not metadata.get("book_id"):
        return ""
    numbers = [n for n in metadata.get("source_pages") or [] if isinstance(n, int) and n > 0]
    if not numbers:
        return ""
    from ..eduslide.router import _project_path

    try:
        book = _project_path(uid, metadata["book_id"])
        pages = json.loads((book / "project.json").read_text(encoding="utf-8")).get("pages") or []
        return "\n".join(f"第 {n} 页\n{str(pages[n - 1])[:4000]}" for n in numbers[:6] if n <= len(pages))
    except (HTTPException, OSError, ValueError, TypeError, KeyError):
        return ""  # Removing the original book must never make its saved lessons unreadable.


def artwork_change(db, uid, deck, md):
    """A revised source is an offer to update, never permission to overwrite work."""
    if md.get("source_kind") != "banana" or not md.get("source_page_id"):
        return None
    from ..banana_slides.models import BananaPage, BananaProject

    source = md.get("source_id") or (deck.project_metadata or {}).get("source_id")
    item = db.scalar(select(BananaPage).join(BananaProject).where(
        BananaProject.user_id == uid, BananaPage.project_id == source, BananaPage.id == md["source_page_id"]))
    if not item or not item.current_image_path or item.current_version_number == md.get("source_version"):
        return None
    return {"source": source, "version": item.current_version_number, "image": item.image_url(source)}


def describe(uid, pid, sid):
    with SessionLocal() as db:
        p = project(db, uid, pid)
        row = page(db, pid, sid)
        md = row.slide_metadata or {}
        outline = (p.outline or {}).get("slides") or []
        entry = outline[row.slide_index] if row.slide_index < len(outline) else {}
        reference = str(md.get("source_text") or "")
        if not reference:
            reference = "\n".join([row.title, *map(str, entry.get("content_points") or [])])
        excerpt = textbook_excerpt(uid, md)
        if excerpt:
            reference = excerpt + "\n" + reference
        history = db.scalars(select(PageRevision).options(defer(PageRevision.snapshot))
                             .filter_by(project_id=pid, slide_id=sid).order_by(PageRevision.id.desc()).limit(30))
        return dict(html=row.html_content, version=p.version, digest=digest(row), reference=reference,
                    artwork_change=artwork_change(db, uid, p, md),
                    artwork_id=(md.get("source_id") or (p.project_metadata or {}).get("source_id"))
                    if md.get("source_kind") == "banana" else None,
                    artwork_page=md.get("source_page_id"),
                    book_id=md.get("book_id"), source_pages=md.get("source_pages") or [],
                    regions=md.get("ocr_regions") or [], history=[
                        dict(version=r.version, label=r.label, created=r.created_at) for r in history])


def frame(markup: str, title: str) -> bytes:
    from ..digital_human.video_composition import render_html_slide_to_png
    return embedded_frame(markup) or render_html_slide_to_png(markup, title)


def identify(uid, pid, sid, version, expected):
    from .vision import recognize

    with SessionLocal() as db:
        project(db, uid, pid)
        row = page(db, pid, sid)
        original, title = row.html_content, row.title
        previous = digest(row)
    if expected and previous != expected:
        raise HTTPException(409, "当前页已有修改，请重新载入")
    lines = recognize(frame(original, title))
    source = describe(uid, pid, sid)["reference"][:12000]
    candidates = [s.strip() for s in re.split(r"[\n。！？]", source) if 2 <= len(s.strip()) <= 280]
    for line in lines:
        similar = get_close_matches(line["text"][:280], candidates, n=1, cutoff=0.55)
        if similar and similar[0] != line["text"]:
            line["suggestion"] = similar[0]
    with SessionLocal() as db:
        p = project(db, uid, pid, version)
        row = page(db, pid, sid)
        if digest(row) != previous:
            raise HTTPException(409, "识别时页面已更新，请重试")
        row.slide_metadata = {**(row.slide_metadata or {}), "ocr_regions": lines}
        sync(db, p)
        db.commit()
    return {"version": version + 1, "regions": lines}


def sync(db, p):
    db.flush()
    rows = list(db.scalars(select(SlideData).filter_by(project_id=p.project_id).order_by(SlideData.slide_index)))
    if sum(len(r.html_content) for r in rows) > 100_000_000:
        raise HTTPException(413, "课件超过容量限制，请按章节拆分")
    if p.slides_data is not None:
        before = {s.get("slide_id"): s for s in p.slides_data if isinstance(s, dict)}
        p.slides_data = [{**before.get(r.slide_id, {}), "slide_id": r.slide_id, "title": r.title,
                          "content_type": r.content_type, "html_content": r.html_content,
                          "metadata": r.slide_metadata, "page_number": r.slide_index + 1,
                          "is_user_edited": r.is_user_edited} for r in rows]
    p.slides_html = None
    p.updated_at = time.time()


def check_image(data: bytes):
    if not data or len(data) > 16 * 1024 * 1024:
        raise HTTPException(422, "请选择 16 MB 内的图片")
    try:
        with Image.open(BytesIO(data)) as im:
            if im.format not in {"PNG", "JPEG", "WEBP"} or im.width * im.height > 25_000_000:
                raise HTTPException(422, "仅支持 2500 万像素内的 PNG、JPG 或 WebP")
            im.verify()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "图片不完整或无法识别") from exc
    return data


def decode_image(value: str):
    try:
        return check_image(base64.b64decode(value.split(",", 1)[-1], validate=True))
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, "图片数据无效") from exc


def layer(markup, rect, image=None, text=None, color="#17253c", background="#ffffff"):
    x, y, width, height = [rect[k] for k in ("x", "y", "w", "h")]
    if x + width > 1.0001 or y + height > 1.0001:
        raise HTTPException(422, "请把插入内容放在画面内")
    style = (f"position:absolute;left:{x*1280:.2f}px;top:{y*720:.2f}px;width:{width*1280:.2f}px;"
             f"height:{height*720:.2f}px;z-index:9999;box-sizing:border-box;overflow:hidden;")
    if image:
        mime, encoded = artwork(image)
        node = (f'<img data-courseware-layer="image" alt="插图" style="{style}object-fit:contain" '
                f'src="data:{mime};base64,{encoded}">')
    else:
        size = max(6, min(height * 720 * .88, width * 1280 / max(len(text), 1)))
        node = (f'<div data-courseware-layer="text" style="{style}color:{color};background:{background};'
                f'font:bold {size:.2f}px/1.05 sans-serif;display:flex;align-items:center;white-space:nowrap">'
                f'{html.escape(text)}</div>')
    # Keep authored HTML and its CSS byte-for-byte intact, including SVG content.
    body = list(re.finditer(r"</body\s*>", markup, re.I))
    offset = body[-1].start() if body else len(markup)
    return markup[:offset] + node + markup[offset:]


def revise(uid, pid, sid, payload):
    version = payload["version"]
    with SessionLocal() as db:
        p = project(db, uid, pid, version)
        r = page(db, pid, sid)
        if payload.get("digest") and digest(r) != payload["digest"]:
            raise HTTPException(409, "本页已被其他编辑窗口修改，请重新载入")
        notes = scripts(db, pid).get(r.slide_index)
        old_script = notes.script_content if notes else ""
        md = dict(r.slide_metadata or {})
        old = {"html": r.html_content, "metadata": dict(md), "script": old_script}
        next_script = payload.get("script", old_script)
        action = "修改讲稿或标点"
        if "restore" in payload:
            rev = db.scalar(select(PageRevision).filter_by(project_id=pid, slide_id=sid, version=payload["restore"]))
            if not rev:
                raise HTTPException(404, "找不到这一页的历史版本")
            r.html_content, md, next_script = (rev.snapshot[k] for k in ("html", "metadata", "script"))
            action = f"恢复到 v{rev.version}"
        elif "source_version" in payload:
            change = artwork_change(db, uid, p, md)
            if not change or change["version"] != payload["source_version"]:
                raise HTTPException(409, "原图版本已变化，请重新核对")
            _, markup, _, origin = next(image_pages(db, uid, change["source"], [md["source_page_id"]]))
            r.html_content = markup
            md.update(origin, ocr_regions=[], pointer_waypoints=[])
            action = "更新原图"
        elif "replacement" in payload:
            image = decode_image(payload["replacement"])
            r.html_content = image_html(image, r.title, lossless=True)
            md.update(slide_kind="image", ocr_regions=[], pointer_waypoints=[])
            action = "替换整页画面"
        elif "layer" in payload:
            spec = payload["layer"]
            data = None
            if "figure_id" in spec and "book_id" in spec:
                from ..eduslide.library import read_figure
                data = check_image(read_figure(uid, spec["book_id"], spec["figure_id"]).read_bytes())
            elif "image" in spec:
                data = decode_image(spec["image"])
            if not data and not spec.get("text", "").strip():
                raise HTTPException(422, "请先选择插图或输入校对文字")
            r.html_content = layer(r.html_content, spec["rect"], data, spec.get("text"),
                                   spec["color"], spec["background"])
            md.update(ocr_regions=[], slide_kind="mixed")
            action = "添加插图" if data else "校对文字"
        if "pointer_waypoints" in payload:
            md["pointer_waypoints"] = payload["pointer_waypoints"]
        if next_script != old_script:
            language = notes.language if notes else "zh"
            if notes:
                notes.script_content = next_script
                notes.updated_at = time.time()
            else:
                add_script(db, pid, r.slide_index, r.title, next_script)
            db.execute(delete(NarrationAudio).filter_by(project_id=pid, slide_index=r.slide_index, language=language))
        db.add(PageRevision(project_id=pid, slide_id=sid, version=version, snapshot=old, label=action))
        r.slide_metadata, r.is_user_edited = md, True
        sync(db, p)
        db.commit()
    return {"version": version + 1, "slide_id": sid}


def image_pages(db, uid, source, ids):
    from ..banana_slides.models import BananaProject
    from ..banana_slides.service import resolve_project_file

    deck = db.scalar(select(BananaProject).filter_by(id=source, user_id=uid))
    if not deck:
        raise HTTPException(404, "找不到图像课件")
    pages = {item.id: item for item in deck.pages}
    for key in ids:
        pg = pages.get(key)
        if not pg or not pg.current_image_path:
            raise HTTPException(422, "所选图片页未完成或已移除")
        path = resolve_project_file(uid, source, pg.current_image_path)
        if not path.is_file():
            raise HTTPException(404, "所选页面的原图已移除")
        points = pg.get_outline_points()
        yield (pg.title, image_html(check_image(path.read_bytes()), pg.title), "。".join(points),
               {"source_kind": "banana", "source_id": source, "source_page_id": key,
                "source_version": pg.current_version_number, "slide_kind": "image",
                "source_text": "\n".join([pg.title, *points, pg.description_text or ""])})


def additions(db, uid, data):
    if data.get("source_id") and data.get("page_ids"):
        return list(image_pages(db, uid, data["source_id"], data["page_ids"]))
    title, body = data.get("title") or "新页面", data.get("body", "")
    if data.get("image"):
        content = image_html(decode_image(data["image"]), title)
        return [(title, content, "", {"slide_kind": "image", "source_kind": "upload"})]
    content = ('<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8"></head><body style="margin:0">'
               '<section class="slide" style="width:1280px;height:720px;box-sizing:border-box;padding:84px;'
               'background:linear-gradient(125deg,#f5fbff,#e2ecff);position:relative;overflow:hidden;'
               'font-family:sans-serif;color:#163666"><div style="width:68px;height:8px;background:#3675ee"></div>'
               f'<h1 style="font-size:56px;margin:28px 0">{html.escape(title)}</h1>'
               f'<p style="font-size:30px;line-height:1.65;white-space:pre-wrap">{html.escape(body)}</p>'
               '</section></body></html>')
    return [(title, content, body, {"slide_kind": "vector", "source_text": title + "\n" + body})]


def insert(uid, pid, data):
    with SessionLocal() as db:
        p = project(db, uid, pid, data["version"])
        rows = list(db.scalars(select(SlideData).filter_by(project_id=pid).order_by(SlideData.slide_index)))
        position = page(db, pid, data["after"]).slide_index + 1 if data.get("after") else len(rows)
        batch = additions(db, uid, data)
        if len(rows) + len(batch) > 200:
            raise HTTPException(422, "单份课件最多 200 页，请按章节拆分")
        if [s.slide_index for s in rows] != list(range(len(rows))):
            raise HTTPException(409, "课件仍有未完成的页面，请完成生成后再插页")
        outline = dict(p.outline or {})
        entries = list(outline.get("slides") or [])
        if len(entries) > len(rows):
            raise HTTPException(409, "大纲还有待生成的页面，请完成生成后再插页")
        for r in rows[len(entries):]:
            entries.append({"title": r.title, "slide_id": r.slide_id})
        for r in rows[position:]:
            r.slide_index += len(batch)
        for model in (SpeechScript, NarrationAudio):
            shifted = list(db.scalars(select(model).filter_by(project_id=pid).where(model.slide_index >= position)))
            original = [(row, row.slide_index) for row in shifted]
            for row, _ in original:
                row.slide_index = -row.id - 1
            db.flush()
            for row, index in original:
                row.slide_index = index + len(batch)
        ids = []
        for offset, (title, markup, script, md) in enumerate(batch):
            i, sid = position + offset, str(uuid.uuid4())
            ids.append(sid)
            entries.insert(i, {"title": title, "slide_id": sid, "content_type": "content",
                               "content_points": script.splitlines()})
            db.add(SlideData(project_id=pid, slide_id=sid, slide_index=i, title=title,
                             content_type="content", html_content=markup, slide_metadata=md, is_user_edited=True))
            add_script(db, pid, i, title, script)
        outline.update(slides=[{**entry, "page_number": i + 1} for i, entry in enumerate(entries)],
                       total_slides=len(entries))
        p.outline = outline
        p.confirmed_requirements = {**(p.confirmed_requirements or {}), "page_count": len(entries)}
        sync(db, p)
        db.commit()
    return {"version": data["version"] + 1, "slide_id": ids[0], "inserted": ids}
