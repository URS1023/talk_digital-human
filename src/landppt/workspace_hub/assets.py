"""Owner-scoped catalogue. Read only summary columns, never slide bodies or job options."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, ForeignKey, String, case, func, select
from sqlalchemy.orm import Mapped, mapped_column

from ..auth.middleware import get_current_user_required
from ..banana_slides.models import BananaPage, BananaProject
from ..database.database import SessionLocal
from ..database.models import Base, Project, ProjectLibraryPreference, SlideData, TodoBoard, User
from ..digital_human.models import DigitalHumanJob
from ..web.route_modules.support import _apply_no_store_headers

router = APIRouter()
Kind = Literal["landppt", "banana", "textbook", "video"]
COLLECTIONS = {"vector": "landppt", "banana": "banana", "imports": "pptx",
               "lessons": "lesson", "textbooks": "textbook", "videos": "video"}
DECK_SOURCES = {"banana": "banana", "pptx": "pptx", "textbook": "lesson"}


class WorkspacePlacement(Base):
    """Flat, personal folders. Vector favourites/pins still use existing preferences."""

    __tablename__ = "workspace_placements"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    asset_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    folder: Mapped[str] = mapped_column(String(80), default="")
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)


def inherit_image_placement(db, user_id: int, source_id: str, project_id: str) -> None:
    """Carry organization over once, in the same transaction that creates the editable deck."""
    saved = db.get(WorkspacePlacement, (user_id, "banana", source_id))
    if not saved:
        return
    if saved.folder:
        db.add(WorkspacePlacement(user_id=user_id, kind="landppt", asset_id=project_id, folder=saved.folder))
    if saved.is_pinned or saved.is_favorite:
        db.add(ProjectLibraryPreference(user_id=user_id, project_id=project_id,
                                        is_pinned=saved.is_pinned, is_favorite=saved.is_favorite))


def _book_job(book: Path, job_id: str, user_id: int) -> dict:
    """Read only the latest recorded generation. Never return prompts or provider errors."""
    from ..eduslide.recovery import recoverable_lesson
    from ..eduslide.router import _ACTIVE_JOBS

    if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Invalid generation record")
    folder = book / job_id
    path = folder / "job.json"
    if folder.resolve() != folder or path.resolve() != path:
        raise ValueError("Invalid generation path")
    job = json.loads(path.read_text(encoding="utf-8"))
    if job.get("project_id", book.name) != book.name or job.get("id", job_id) != job_id:
        raise ValueError("Mismatched generation record")
    status = job.get("status")
    total = int(job.get("total") or len(job.get("units") or []))
    done = int(job.get("done", len(job.get("results") or [])))
    if done < 0 or total < done or status not in ("queued", "running", "failed", "interrupted", "completed", "cancelled"):
        raise ValueError("Invalid generation progress")
    # Mirror the jobs endpoint after a restart, but leave the saved file untouched.
    if status in ("queued", "running") and (user_id, book.name) not in _ACTIVE_JOBS:
        status = "interrupted"
    if status == "completed" and done < total:
        status = "interrupted"
    pending_registration = sum(bool(row.get("registration_error")) for row in job.get("results") or [])
    state = "in_progress" if status in ("queued", "running") else status
    if state == "completed" and pending_registration:
        state = "interrupted"
    summary = {
        "status": state, "job_status": status, "job_id": job_id, "job_updated_at": path.stat().st_mtime,
        "job_href": f"/eduslide/jobs?project={quote(book.name, safe='')}&job={job_id}",
        "finished": done, "total": total, "pending_registration": pending_registration,
    }
    if state == "in_progress" and total:
        summary["progress"] = round(100 * done / total)
    if state in ("failed", "interrupted", "cancelled") and done < total and len(job.get("units") or []) == total:
        recoverable = recoverable_lesson(folder, {**job, "status": status, "done": done})
        if recoverable:
            summary["recoverable_lesson"] = recoverable
        else:
            summary["retry_href"] = f"/eduslide?project={quote(book.name, safe='')}&retry={job_id}"
    return summary


def scan_books(user_id: int) -> list[dict]:
    custom = os.getenv("LANDPPT_EDUSLIDE_ROOT", "").strip()
    root = (Path(custom) if custom else Path("temp/eduslide")).resolve() / str(user_id)
    if not root.is_dir():
        return []
    books = []
    for child in root.iterdir():
        try:
            if not child.is_dir() or child.resolve().parent != root:
                continue
            meta = child / "project.json"
            if not meta.is_file():
                meta = child / "meta.json"
            if not meta.is_file() or meta.resolve().parent != child:
                continue
            raw = json.loads(meta.read_text(encoding="utf-8"))
            chapters = raw.get("units") or raw.get("chapters") or []
            pages = raw.get("pages") or []
            parsed = (raw.get("parse") or {}).get("status")
            if parsed in ("queued", "running"):
                from ..eduslide.router import _PARSING_PROJECTS

                if (user_id, child.name) not in _PARSING_PROJECTS:
                    parsed = "interrupted"
            updated = meta.stat().st_mtime
            plan = f"/eduslide?project={quote(child.name, safe='')}"
            stage = {"queued": "in_progress", "running": "in_progress",
                     "failed": "failed", "interrupted": "interrupted"}.get(parsed, "draft")
            row = {
                "id": child.name, "title": str(raw.get("title") or raw.get("name") or child.name),
                "chapters": len(chapters), "pages": int(raw.get("page_count") or
                                                     (len(pages) if isinstance(pages, list) else pages)),
                "mineru_parsed": parsed == "completed" or (not parsed and bool(raw.get("mineru_ready"))),
                "status": stage, "updated_at": updated, "href": plan, "plan_href": plan,
            }
            jobs = raw.get("jobs")
            if isinstance(jobs, list) and jobs:
                try:
                    job = _book_job(child, jobs[-1], user_id)
                except (OSError, ValueError, TypeError, AttributeError, RuntimeError, OverflowError):
                    # Keep the book available for planning if the latest record was
                    # lost. Never substitute an unrelated or earlier successful run.
                    row.update(job_unavailable=True, status="interrupted")
                else:
                    row.update(job, updated_at=max(updated, job["job_updated_at"]), href=job["job_href"])
                    if stage == "in_progress" or (stage in ("failed", "interrupted") and
                                                  updated > job["job_updated_at"] and job["status"] != "in_progress"):
                        # A later re-parse is managed from the book itself.
                        row.update(status=stage, href=plan)
                        row.pop("progress", None)
                        row.pop("retry_href", None)
            books.append(row)
        except (OSError, ValueError, TypeError, AttributeError):
            # Ignore interrupted uploads without hiding other valid books.
            continue
    return sorted(books, key=lambda item: item["updated_at"], reverse=True)


def _summaries(db, user_id: int) -> list[dict]:
    rows = []
    image_sources = set()
    pref = ProjectLibraryPreference
    vectors = select(
        Project.project_id, Project.title, Project.topic, Project.scenario, Project.status,
        Project.updated_at, TodoBoard.overall_progress, pref.is_favorite, pref.is_pinned,
        Project.project_metadata["source_kind"].as_string().label("source_kind"),
        Project.project_metadata["source_id"].as_string().label("source_id"),
    ).outerjoin(TodoBoard, TodoBoard.project_id == Project.project_id).outerjoin(
        pref, (pref.project_id == Project.project_id) & (pref.user_id == user_id)
    ).where(Project.user_id == user_id)
    for p in db.execute(vectors):
        path = f"/projects/{quote(p.project_id, safe='')}"
        if p.source_kind == "banana":
            image_sources.add(p.source_id)
        target = {"completed": "/edit", "in_progress": "/todo"}.get(p.status, "")
        rows.append(dict(kind="landppt", id=p.project_id, title=p.title, topic=p.topic, scenario=p.scenario,
                         source_kind=p.source_kind, source_id=p.source_id,
                         status=p.status, updated_at=p.updated_at, progress=p.overall_progress,
                         href=path + target, cover_url=f"/api{path}/cover" if p.status != "draft" else None,
                         is_favorite=bool(p.is_favorite), is_pinned=bool(p.is_pinned)))
    # A generation batch may finish after successfully drawing only some of its
    # pages. Derive the work status before pagination/filtering (including home
    # counts), without loading slide text or checking individual files here.
    images = select(
        BananaProject.id, BananaProject.title, BananaProject.updated_at, BananaProject.status,
        func.count(BananaPage.id).label("pages"),
        func.count(case((BananaPage.current_image_path != "", 1))).label("ready"),
        func.count(case((BananaPage.status == "GENERATING", 1))).label("drawing"),
        func.count(case((BananaPage.status == "FAILED", 1))).label("failed"),
    ).outerjoin(BananaPage, BananaPage.project_id == BananaProject.id).where(
        BananaProject.user_id == user_id
    ).group_by(BananaProject.id, BananaProject.title, BananaProject.updated_at, BananaProject.status)
    for p in db.execute(images):
        if p.id in image_sources:
            continue
        if p.drawing:
            status = "in_progress"
        elif p.pages and p.ready == p.pages:
            status = "completed"
        elif p.failed or p.status == "FAILED":
            status = "failed"
        else:
            status = "draft"
        rows.append(dict(kind="banana", id=p.id, title=p.title, updated_at=p.updated_at,
                         ready_pages=p.ready, page_count=p.pages, cover_url=None,
                         status=status, href=f"/courseware/artwork/{quote(p.id, safe='')}"))
    for book in scan_books(user_id):
        rows.append(dict(kind="textbook", **book))
    job = DigitalHumanJob
    for j in db.execute(select(job.id, job.title, job.created_at, job.updated_at, job.status, job.total_count, job.finished_count,
                               job.output_path.is_not(None).label("has_video"), job.source_type,
                               job.source_project_id).where(job.user_id == user_id)):
        rows.append(dict(kind="video", id=j.id, title=j.title, created_at=j.created_at, updated_at=j.updated_at, job_status=j.status,
                         status="in_progress" if j.status in ("queued", "running") else j.status,
                         source_type=j.source_type, source_project_id=j.source_project_id,
                         total=j.total_count, finished=j.finished_count, href=f"/video-studio?job={quote(j.id, safe='')}",
                         video_url=f"/api/digital-human/jobs/{j.id}/video" if j.status == "completed" and j.has_video else None))
    placements = {(r.kind, r.asset_id): r for r in db.scalars(
        select(WorkspacePlacement).where(WorkspacePlacement.user_id == user_id))}
    for row in rows:
        row["category"] = DECK_SOURCES.get(row.get("source_kind"), row["kind"])
        saved = placements.get((row["kind"], row["id"]))
        row["folder"] = saved.folder if saved else ""
        if row["kind"] != "landppt":
            row.update(is_favorite=bool(saved and saved.is_favorite), is_pinned=bool(saved and saved.is_pinned))
    return rows


def _add_covers(db, page: list[dict]) -> None:
    masters = {r["id"]: r for r in page if r["kind"] == "landppt" and r.get("source_kind") == "banana"}
    if masters:
        counts = dict(db.execute(select(SlideData.project_id, func.count()).where(
            SlideData.project_id.in_(masters)).group_by(SlideData.project_id)).all())
        for project_id, row in masters.items():
            row.update(page_count=counts.get(project_id, 0), ready_pages=counts.get(project_id, 0))
    images = {r["id"]: r for r in page if r["kind"] == "banana"}
    if not images:
        return
    for project_id, image in db.execute(select(BananaPage.project_id, BananaPage.current_image_path)
                                       .where(BananaPage.project_id.in_(images), BananaPage.current_image_path != "")
                                       .order_by(BananaPage.order_index)):
        row = images[project_id]
        if not row["cover_url"]:
            row["cover_url"] = f"/api/banana-slides/files/{project_id}/{image}"


def _collection_counts(rows: list[dict]) -> dict[str, int]:
    counts = {key: sum(r["category"] == kind for r in rows) for key, kind in COLLECTIONS.items()}
    counts.update(
        all=len(rows),
        decks=sum(r["kind"] in ("landppt", "banana") for r in rows),
        favorites=sum(r["is_favorite"] for r in rows),
    )
    return counts


@router.get("/api/workspace/collections")
def collection_counts(response: Response, user: User = Depends(get_current_user_required)):
    """The library landing page only needs counts. No covers, titles or job payloads."""
    _apply_no_store_headers(response)
    with SessionLocal() as db:
        return {"success": True, "counts": _collection_counts(_summaries(db, user.id))}


@router.get("/api/workspace/assets")
def list_assets(
    response: Response,
    tab: Literal["all", "decks", "favorites", "vector", "banana", "imports", "lessons", "textbooks", "videos"] = "all",
    search: str = Query("", max_length=255), status: str = Query("", max_length=50),
    folder: str = Query("", max_length=80), sort: Literal["pinned", "updated"] = "pinned",
    page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100),
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    with SessionLocal() as db:
        rows = _summaries(db, user.id)
        folders = sorted({r["folder"] for r in rows if r["folder"]}, key=str.casefold)
        term = search.strip().casefold()
        rows = [r for r in rows if (not folder or r["folder"] == folder) and (not status or r["status"] == status)
                and (not term or any(term in str(r.get(k) or "").casefold() for k in ("title", "topic", "id", "source_id", "job_id")))]
        counts = _collection_counts(rows)
        statuses = {key: sum(r["status"] == key for r in rows) for key in ("completed", "in_progress", "draft")}
        if tab == "favorites":
            rows = [r for r in rows if r["is_favorite"]]
        elif tab == "decks":
            rows = [r for r in rows if r["kind"] in ("landppt", "banana")]
        elif tab != "all":
            rows = [r for r in rows if r["category"] == COLLECTIONS[tab]]
        rows.sort(key=lambda r: (sort == "pinned" and r["is_pinned"], r["updated_at"], r["kind"], r["id"]), reverse=True)
        page = min(page, max(1, (len(rows) + page_size - 1) // page_size))
        items = rows[(page - 1) * page_size:page * page_size]
        _add_covers(db, items)
        return dict(success=True, page=page, page_size=page_size, total=len(rows), items=items,
                    counts=counts, statuses=statuses, folders=folders)


class AssetKey(BaseModel):
    kind: Kind
    id: str = Field(min_length=1, max_length=128)


class Organization(BaseModel):
    items: list[AssetKey] = Field(min_length=1, max_length=100)
    folder: str | None = Field(default=None, max_length=80)
    is_favorite: bool | None = None
    is_pinned: bool | None = None


@router.patch("/api/workspace/assets")
def organize_assets(body: Organization, user: User = Depends(get_current_user_required)):
    fields = body.model_dump(exclude={"items"}, exclude_none=True)
    if not fields:
        raise HTTPException(400, "请选择整理方式。")
    if "folder" in fields:
        fields["folder"] = fields["folder"].strip()
    keys = {(a.kind, a.id) for a in body.items}
    with SessionLocal() as db:
        # Authorize the entire batch first, including filesystem-backed books.
        for kind, pk, owner in (("landppt", Project.project_id, Project.user_id),
                                ("banana", BananaProject.id, BananaProject.user_id),
                                ("video", DigitalHumanJob.id, DigitalHumanJob.user_id),
                                ("textbook", None, None)):
            ids = {i for k, i in keys if k == kind}
            if not ids:
                continue
            owned = ({b["id"] for b in scan_books(user.id)} if pk is None else
                     set(db.scalars(select(pk).where(owner == user.id, pk.in_(ids)))))
            if not ids.issubset(owned):
                raise HTTPException(404, "所选作品已失效或无权访问，请刷新后重试。")
        for kind, asset_id in keys:
            if kind == "landppt" and fields.keys() & {"is_favorite", "is_pinned"}:
                pref = db.get(ProjectLibraryPreference, (user.id, asset_id))
                if pref is None:
                    pref = ProjectLibraryPreference(user_id=user.id, project_id=asset_id)
                    db.add(pref)
                for field in ("is_favorite", "is_pinned"):
                    if field in fields:
                        setattr(pref, field, fields[field])
            if kind != "landppt" or "folder" in fields:
                record = db.get(WorkspacePlacement, (user.id, kind, asset_id))
                if record is None:
                    record = WorkspacePlacement(user_id=user.id, kind=kind, asset_id=asset_id)
                    db.add(record)
                for field, value in fields.items():
                    if kind != "landppt" or field == "folder":
                        setattr(record, field, value)
        db.commit()
    return {"success": True, "changed": len(keys)}
