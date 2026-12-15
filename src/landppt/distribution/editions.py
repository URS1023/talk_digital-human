"""Create immutable, owner-scoped public editions from approved courseware pages."""

from __future__ import annotations

import html
from hashlib import sha256
import json
import time
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import selectinload

from ..banana_slides.models import BananaProject
from ..banana_slides.service import resolve_project_file
from ..database.models import Project, SpeechScript
from ..digital_human.models import DigitalHumanJob
from ..digital_human.pointer import build_pointer_actions
from .models import PublishedEdition, PublishedMedia
from .narration import deck_recordings, job_recording, store_audio


def verify_target(db, policy):
    """Deleting the original project or job also ends access to its published copies."""
    model, column = {
        "landppt": (Project, Project.project_id),
        "banana": (BananaProject, BananaProject.id),
        "video": (DigitalHumanJob, DigitalHumanJob.id),
    }[policy.target_kind]
    if not db.scalar(select(column).where(column == policy.target_id, model.user_id == policy.user_id)):
        raise HTTPException(404, "作品已删除或不可访问")


def _source(db, user_id, kind, target_id):
    if kind == "landppt":
        project = db.scalar(select(Project).options(selectinload(Project.slides)).where(
            Project.project_id == target_id, Project.user_id == user_id
        ))
        if project:
            return project.title or project.topic, sorted(project.slides, key=lambda item: item.slide_index)
    elif kind == "banana":
        project = db.scalar(select(BananaProject).options(selectinload(BananaProject.pages)).where(
            BananaProject.id == target_id, BananaProject.user_id == user_id
        ))
        if project:
            return project.title, list(project.pages)
    raise HTTPException(404, "原始课件不存在，请检查后再发布")


def _selected_source(pages, spec, kind):
    # A stale stable id must never fall back to the page that now occupies its old index.
    slide_id = spec.get("slide_id")
    if slide_id:
        matches = [p for p in pages if (p.slide_id if kind == "landppt" else p.id) == slide_id]
    elif isinstance(spec.get("slide_index"), int):
        index = spec["slide_index"]
        matches = ([p for p in pages if p.slide_index == index] if kind == "landppt"
                   else pages[index:index + 1] if index >= 0 else [])
    else:
        matches = []
    if len(matches) != 1:
        raise HTTPException(409, "原课件页面已变更，无法确认视频选页。请重新生成视频后再发布。")
    return matches[0]


def _store(db, policy_id, index, kind, path, mime):
    if not path.is_file():
        raise HTTPException(409, "选中页面的媒体文件已丢失，请核对后重新发布")
    if policy_id:
        db.execute(insert(PublishedMedia).values(
            policy_id=policy_id, position=index, kind=kind, mime=mime, content=path.read_bytes()
        ))


def assemble(db, policy, *, persist=False):
    """Only the ordered page list saved with a video may be published from that video."""
    owner = policy.user_id
    kind, target_id = policy.target_kind, policy.target_id
    title, pages, scripts = "", [], {}
    job = None
    if kind == "video":
        job = db.scalar(select(DigitalHumanJob).where(
            DigitalHumanJob.id == target_id, DigitalHumanJob.user_id == owner,
            DigitalHumanJob.status == "completed",
        ))
        if not job:
            raise HTTPException(404, "未找到已完成的讲解视频")
        title = job.title
        kind, target_id = job.source_type, job.source_project_id
        selected = job.get_pages()
    else:
        title, pages = _source(db, owner, kind, target_id)
        if kind == "landppt":
            for script in db.scalars(select(SpeechScript).where(
                SpeechScript.project_id == target_id
            ).order_by((SpeechScript.language == "zh").desc(), SpeechScript.updated_at.desc())):
                scripts.setdefault(script.slide_index, script)
        selected = [{"source": page} for page in pages if kind == "landppt" or page.current_image_path]

    if not selected:
        raise HTTPException(422, "没有可发布的页面，请先完成课件制作")
    recordings = deck_recordings(db, target_id, scripts) if scripts else {}
    slides = []
    media_stamps = []
    for index, spec in enumerate(selected):
        source = spec.get("source") if not job else None
        position = index + 1
        if job and spec.get("position") not in (None, position):
            raise HTTPException(409, "视频片段顺序与选页记录不符，请检查后再发布")
        folder = Path(job.output_path).parent if job and job.output_path else None
        captured = folder / f"slide-{position:02}.png" if folder else None
        image = captured if captured and captured.is_file() else None
        if job and kind != "custom" and not image:
            if not pages:
                _, pages = _source(db, owner, kind, target_id)
            source = _selected_source(pages, spec, kind)

        heading = (spec.get("title") if job else source.title) or f"第 {position} 页"
        markup = None
        notes = None
        if job:
            script = str(spec.get("script") or "").strip()
            points = spec.get("waypoints")
            if kind == "custom" and not image:
                markup = (
                    '<body style="display:grid;align-content:center;text-align:center;'
                    'height:100vh;margin:0;background:#f6f7ff;color:#252a47">'
                    f"<h1>{html.escape(heading)}</h1><p>{html.escape(script)}</p></body>"
                )
        elif kind == "landppt":
            notes = scripts.get(source.slide_index)
            script = (notes.script_content or "").strip() if notes else ""
            points = (source.slide_metadata or {}).get("pointer_waypoints")
        else:
            script = (source.description_text or "").strip() or "。".join(source.get_outline_points())
            points = None
        if source is not None:
            if kind == "landppt":
                markup = source.html_content
            else:
                if not source.current_image_path:
                    raise HTTPException(409, "视频所用图像已不可用，请检查原工程")
                image = resolve_project_file(owner, target_id, source.current_image_path)
        if image:
            _store(db, policy.id if persist else None, index, "image", image, "image/png")
            stat = image.stat()
            media_stamps.append((image.name, stat.st_size, stat.st_mtime_ns))
        audio, cues = (job_recording(folder, position) if folder else
                       recordings.get(notes.slide_index, (None, [])) if notes else (None, []))
        if audio:
            stat = audio.stat()
            media_stamps.append((audio.name, stat.st_size, stat.st_mtime_ns))
            if persist:
                store_audio(db, policy.id, index, audio)
        slides.append({
            "audio": bool(audio), "cues": cues, "language": notes.language if notes else "zh",
            "index": index, "title": heading, "html": markup, "image": bool(image),
            "script": script, "actions": build_pointer_actions(script or heading, points),
        })
    revision = sha256(json.dumps([title, slides, media_stamps], sort_keys=True, ensure_ascii=False)
                      .encode("utf-8")).hexdigest()
    return {"title": title or "云智课件", "slides": slides, "revision": revision}


def publish(db, policy, channel, *, video_path=None, expected_revision=None):
    """Replace an edition atomically. A failed publish leaves the previous copy available."""
    db.flush()
    edition = db.get(PublishedEdition, (policy.id, channel))
    if not edition:
        edition = PublishedEdition(policy_id=policy.id, channel=channel)
    if channel == "ppt":
        db.execute(delete(PublishedMedia).where(PublishedMedia.policy_id == policy.id))
        edition.content = assemble(db, policy, persist=True)
        if expected_revision and expected_revision != edition.content["revision"]:
            raise HTTPException(409, "核对后课件内容已变动，请重新核对页面再发布")
        edition.page_count = len(edition.content["slides"])
    else:
        job = db.scalar(select(DigitalHumanJob).where(
            DigitalHumanJob.user_id == policy.user_id,
            DigitalHumanJob.status == "completed",
            (DigitalHumanJob.id == policy.target_id) if policy.target_kind == "video"
            else ((DigitalHumanJob.source_type == policy.target_kind) &
                  (DigitalHumanJob.source_project_id == policy.target_id)),
        ).order_by(DigitalHumanJob.created_at.desc()))
        if not job or not job.output_path or Path(job.output_path) != video_path or not video_path.is_file():
            raise HTTPException(422, "当前作品没有可发布的成片")
        if expected_revision and expected_revision != job.id:
            raise HTTPException(409, "最新成片已变动，请刷新后重新核对")
        stat = video_path.stat()
        edition.content = {"job_id": job.id, "title": job.title, "size": stat.st_size,
                           "modified": stat.st_mtime_ns}
        edition.page_count = job.total_count
    edition.published_at = time.time()
    db.add(edition)
    db.flush()
    return edition


def revoke(db, policy, channel):
    if not policy.id:
        return
    if channel == "ppt":
        db.execute(delete(PublishedMedia).where(PublishedMedia.policy_id == policy.id))
    db.execute(delete(PublishedEdition).where(
        PublishedEdition.policy_id == policy.id, PublishedEdition.channel == channel
    ))


def resolved_video(db, policy):
    verify_target(db, policy)
    edition = db.get(PublishedEdition, (policy.id, "video"))
    if not edition:
        return None
    stamp = edition.content
    job = db.scalar(select(DigitalHumanJob).where(
        DigitalHumanJob.id == stamp["job_id"], DigitalHumanJob.user_id == policy.user_id,
        DigitalHumanJob.status == "completed",
    ))
    path = Path(job.output_path) if job and job.output_path else None
    if path and path.is_file():
        stat = path.stat()
        if stat.st_size == stamp["size"] and stat.st_mtime_ns == stamp["modified"]:
            return stamp["title"], path
    raise HTTPException(404, "已发布的成片已移除或更改，请联系作者重新发布")


def describe(policy, editions):
    result = policy.to_dict()
    for edition in editions:
        result[f"{edition.channel}_published_at"] = edition.published_at
        result[f"{edition.channel}_page_count"] = edition.page_count
    return result
