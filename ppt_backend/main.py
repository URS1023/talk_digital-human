"""FastAPI entry point for the standalone PPT authoring backend."""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from ppt_backend.content import (
    BUILTIN_TEMPLATES, MAX_UPLOAD, document_illustrations, is_simple_template, parse_asset, project_theme, template_for, validate_assets,
)
from ppt_backend.ai import engine_status
from ppt_backend.deck_skills import public_skills
from ppt_backend.avatar_video import (
    MIMO_PROVIDER, SAFE_ID, TTS_MODEL, VIDEO_MODEL, AvatarStudio, library_items, mimo_model, public_item, voice_model,
)
from ppt_backend.jobs import Worker, exported_pages, images_for
from ppt_backend.metaso import metaso_key, search_web
from ppt_backend.native_masters import NATIVE_PAGES, master_file, master_preview, sample_file
from ppt_backend.native_deck import build_native, native_editor, slide_preview
from ppt_backend.models import (
    ExportRequest, GenerationConfirmation, GenerationRequest, Identifier, OutlinePage, OutlineRequest,
    Project, ProjectContent, ProjectInput, ProjectUpdate, RevisionInput, Slide, SourceReference, Template,
    AvatarAssetID, AvatarConfiguration, AvatarRemoval, MiMoConfiguration, TemplateInput, VideoRequest, VoicePreview, new_id,
)
from ppt_backend.render import checks, render
from ppt_backend.template_samples import sample_slides
from ppt_backend.storage import INITIAL_CREDITS, TERMINAL, Problem, Store, encode, job_result, timestamp
from ppt_backend.video_composition import check_tools

ROOT = Path(__file__).resolve().parents[1]
BEARER = HTTPBearer(auto_error=False)
IDEMPOTENCY_HEADER = Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)]


def _credentials(directory: Path) -> dict[str, str]:
    raw = os.getenv("PPT_WORKSPACE_TOKENS")
    if raw:
        values = json.loads(raw)
        if (not isinstance(values, dict) or not values
                or any(not isinstance(key, str) or len(key) < 24 or not value or not isinstance(value, str)
                       for key, value in values.items())):
            raise ValueError("PPT_WORKSPACE_TOKENS must map tokens of at least 24 characters to workspace names")
        return values
    path = directory / "local-token.txt"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        token = path.read_text(encoding="ascii").strip()
    else:
        token = secrets.token_urlsafe(32)
        with os.fdopen(fd, "w", encoding="ascii") as file:
            file.write(token + "\n")
    if len(token) < 24:
        raise ValueError("The local token file is invalid")
    return {token: "local"}


def _store(request: Request) -> Store:
    return request.app.state.store


def _workspace(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)]) -> str:
    token = credentials.credentials if credentials else ""
    for stored, workspace in request.app.state.tokens.items():
        if secrets.compare_digest(token.encode(), stored.encode()):
            return workspace
    raise Problem(401, "unauthorized", "A valid workspace bearer token is required")


Database = Annotated[Store, Depends(_store)]
Workspace = Annotated[str, Depends(_workspace)]
router = APIRouter(prefix="/api/v1")


def _project_content(data: dict) -> ProjectContent:
    try:
        return ProjectContent.model_validate(data)
    except ValidationError as error:
        raise Problem(422, "invalid_project", "Project content is invalid",
                      fields=[{"path": list(item["loc"]), "message": item["msg"]} for item in error.errors()]) from error


@router.get("/skills")
def presentation_skills(workspace: Workspace, store: Database) -> dict:
    from ppt_backend import gorden
    return {"skills":[{"id":gorden.SKILL,"name":"GordenPPTSkill","version":gorden.VERSION,
                       "applies_to":"模式 A 按原生样板的页型和容量生成；模式 C 从空白画布原创。"}],
            "sources":[{"name":"GordenPPTSkill-main.zip","role":f"v{gorden.VERSION} · {len(gorden.catalog())} 套内置样板","url":""}]}


@router.get("/research")
def research_topic(q: Annotated[str, Query(min_length=1, max_length=500)], store: Database, workspace: Workspace) -> dict:
    return {"provider": "metaso", "items": search_web(q, metaso_key(store.root))}


@router.get("/templates")
def templates(store: Database, workspace: Workspace, include_simple: bool=False) -> list[Template]:
    from ppt_backend import gorden
    with store.connection() as db:
        rows = db.execute("SELECT content FROM templates WHERE workspace=?", (workspace,))
        available = [*BUILTIN_TEMPLATES.values(), *gorden.themes(include_simple).values(), *(Template.model_validate_json(row["content"]) for row in rows)]
        return [theme for theme in available if (include_simple or not is_simple_template(theme.name))
                and (theme.id not in NATIVE_PAGES or master_file(store.root, theme.id))]


@router.post("/templates", status_code=201)
def create_template(options: TemplateInput, store: Database, workspace: Workspace) -> Template:
    theme = Template(id=new_id(), **options.model_dump())
    with store.connection(write=True) as db:
        db.execute("INSERT INTO templates VALUES(?,?,?)", (theme.id, workspace, theme.model_dump_json()))
    return theme


@router.get("/templates/{template_id}/preview")
def template_preview(template_id: str, workspace: Workspace, store: Database,
                     layout: Literal["cover", "agenda", "section", "content", "summary"] = "content") -> Response:
    with store.connection() as db:
        theme = template_for(db, workspace, template_id)
    preview = master_preview(store.root, theme.id, layout)
    if preview is None:
        example = next(page for page in sample_slides(theme) if page.layout == layout)
        preview = render([example], theme, "16:9", {}, example.title, "preview")
    return Response(preview,
                    media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get("/templates/{template_id}/native/{number}/{media}.png")
def native_draft_image(template_id:str,number:int,media:Literal["chart","table","image","none"],workspace:Workspace):
    from ppt_backend import gorden,gorden_native
    if template_id not in gorden.catalog():
        raise Problem(404,"unknown_template","样板不存在。")
    try:
        image=gorden_native.draft_image(template_id,number,media)
    except ValueError as exc:
        raise Problem(404,"unknown_layout","样板内没有该页型。") from exc
    return Response(image,media_type="image/png",headers={"Cache-Control":"private, max-age=86400"})


@router.get("/templates/{template_id}/sample.pptx")
def template_presentation(template_id: str, workspace: Workspace, store: Database) -> Response:
    if not (file := sample_file(store.root, template_id)):
        raise Problem(404, "template_sample_not_found", "该版式没有技能样稿。")
    with store.connection() as db:
        theme = template_for(db, workspace, template_id)
    return Response(file.read_bytes(), media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    headers={"Content-Disposition": f'attachment; filename="{theme.id}.pptx"'})


@router.post("/assets", status_code=201)
def upload_asset(
    store: Database, workspace: Workspace, file: Annotated[UploadFile, File()],
    ocr_language: Annotated[str | None, Query(pattern=r"^[A-Za-z_]+(?:\+[A-Za-z_]+){0,2}$")] = None,
) -> dict:
    filename = Path((file.filename or "upload").replace("\\", "/")).name[:240]
    try:
        data = file.file.read(MAX_UPLOAD + 1)
    finally:
        file.file.close()
    kind, mime, payload, metadata = parse_asset(filename, data, ocr_language)
    asset_id = new_id()
    path = store.root / "assets" / asset_id
    derived = [(new_id(), data, size) for data, size in document_illustrations(filename, payload)]
    if derived:
        metadata["illustration_ids"] = [image_id for image_id, _, _ in derived]
    written = [path]
    try:
        path.write_bytes(payload)
        for image_id, image_data, _ in derived:
            image_path = store.root / "assets" / image_id
            written.append(image_path)
            image_path.write_bytes(image_data)
        with store.connection(write=True) as db:
            db.execute(
                "INSERT INTO assets VALUES(?,?,?,?,?,?,?,?)",
                (asset_id, workspace, filename, kind, mime, len(payload), encode(metadata), timestamp()),
            )
            db.executemany("INSERT INTO assets VALUES(?,?,?,?,?,?,?,?)", [
                (image_id, workspace, f"{Path(filename).stem} · 配图 {index}.png", "image", "image/png",
                 len(image_data), encode({**size, "source_document": asset_id}), timestamp())
                for index, (image_id, image_data, size) in enumerate(derived, 1)
            ])
            return store.asset(db, workspace, asset_id)
    except BaseException:
        for target in written:
            target.unlink(missing_ok=True)
        raise


@router.get("/assets")
def list_assets(store: Database, workspace: Workspace, limit: Annotated[int, Query(ge=1, le=100)] = 30,
                offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    with store.connection() as db:
        rows = db.execute(
            """SELECT id, filename, kind, content_type, size, created_at FROM assets
               WHERE workspace=? ORDER BY created_at DESC,id LIMIT ? OFFSET ?""", (workspace, limit, offset),
        )
        return {"items": [dict(row) for row in rows], "offset": offset, "limit": limit}


@router.get("/assets/{asset_id}")
def get_asset(asset_id: Identifier, store: Database, workspace: Workspace) -> dict:
    with store.connection() as db:
        return store.asset(db, workspace, asset_id)


@router.get("/assets/{asset_id}/download")
def download_asset(asset_id: Identifier, store: Database, workspace: Workspace) -> FileResponse:
    with store.connection() as db:
        item = store.asset(db, workspace, asset_id)
    filename = item["filename"]
    if item["kind"] == "image":
        filename = f"{Path(filename).stem}.png"
    return FileResponse(store.root / "assets" / asset_id, media_type=item["content_type"], filename=filename,
                        headers={"Cache-Control": "private, no-store"})


@router.post("/projects", status_code=201)
def create_project(data: ProjectInput, store: Database, workspace: Workspace) -> Project:
    content = ProjectContent(**data.model_dump())
    if content.generation_mode == "image":
        content.template_id = "auto"
        content.author_skill = "auto"
    with store.connection(write=True) as db:
        validate_assets(store, db, workspace, content)
        return store.create_project(db, workspace, content)


@router.get("/projects")
def list_projects(
    store: Database, workspace: Workspace, trash: bool = False,
    generation_mode: Literal["classic", "image"] | None = None,
    q: Annotated[str, Query(max_length=140)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 30, offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    deleted = "IS NOT NULL" if trash else "IS NULL"
    where = f"workspace=? AND deleted_at {deleted} AND instr(lower(json_extract(content,'$.title')),lower(?)) > 0"
    parameters = (workspace, q)
    if generation_mode:
        where += " AND coalesce(json_extract(content,'$.generation_mode'),'classic')=?"
        parameters += (generation_mode,)
    with store.connection() as db:
        total = db.execute(f"SELECT count(*) FROM projects WHERE {where}", parameters).fetchone()[0]
        rows = db.execute(
            f"""SELECT id,revision,created_at,updated_at,deleted_at,json_extract(content,'$.title') AS title,
                json_array_length(content,'$.slides') AS slide_count FROM projects WHERE {where}
            ORDER BY updated_at DESC,id LIMIT ? OFFSET ?""", (*parameters, limit, offset),
        )
        return {"items": [dict(row) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/projects/{project_id}")
def get_project(project_id: Identifier, store: Database, workspace: Workspace) -> Project:
    with store.connection() as db:
        return store.project(db, workspace, project_id)


def _browser_texts(content: ProjectContent):
    """Key each editable run by its source field and measured wrapping inputs."""
    for slide in content.slides:
        canvas = slide.image_canvas
        if not canvas or not canvas.browser_layout:
            continue
        for index, item in enumerate(canvas.texts):
            value = item.text if item.field == "text" else getattr(slide, item.field)
            key = (slide.id, index, item.field, value, content.ratio, item.w, item.h, item.size, item.bold)
            yield key, item


@router.patch("/projects/{project_id}")
def edit_project(project_id: Identifier, update: ProjectUpdate, store: Database, workspace: Workspace) -> Project:
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        store.check_revision(project, update.revision)
        original = project.model_dump(include=set(ProjectContent.model_fields))
        edits = update.model_dump(exclude={"revision"}, exclude_unset=True)
        content = _project_content(original | edits)
        if "slides" in edits or content.ratio != project.ratio:
            # Only the server's measured offsets are valid, even when a client submits a full slide.
            measurements = {key: item.line_breaks for key, item in _browser_texts(project)}
            for key, item in _browser_texts(content):
                item.line_breaks = measurements.get(key)
        if original == content.model_dump():
            return project
        validate_assets(store, db, workspace, content)
        return store.save_project(db, workspace, project, content, "edited")


@router.post("/projects/{project_id}/import-pptx")
def import_slides(
    project_id: Identifier, asset_id: Identifier, revision: RevisionInput, store: Database, workspace: Workspace,
) -> Project:
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        store.check_revision(project, revision.revision)
        asset = store.asset(db, workspace, asset_id)
        pages = asset["data"].get("slides")
        if not pages:
            raise Problem(422, "not_pptx", "Select an imported PPTX file")
        if len(project.slides) + len(pages) > 50:
            raise Problem(422, "page_limit", "A project supports up to 50 slides")
        locators = {source["locator"] for source in asset["data"]["chunks"]}
        new_pages = [Slide(
            **page, layout="cover" if index == 1 and not project.slides else "content",
            references=[SourceReference(asset_id=asset_id, locator=f"slide:{index}")] if f"slide:{index}" in locators else [],
        ) for index, page in enumerate(pages, 1)]
        data = project.model_dump(include=set(ProjectContent.model_fields))
        data["source_ids"] = list(dict.fromkeys([*project.source_ids, asset_id]))
        data["slides"] = project.slides + new_pages
        data["outline"] = project.outline + [
            OutlinePage(**page.model_dump(include=set(OutlinePage.model_fields))) for page in new_pages
        ]
        content = _project_content(data)
        validate_assets(store, db, workspace, content)
        return store.save_project(db, workspace, project, content, "imported_pptx")


@router.delete("/projects/{project_id}", status_code=204)
def trash_project(project_id: Identifier, revision: Annotated[int, Query(ge=1)], store: Database,
                  workspace: Workspace) -> Response:
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        store.check_revision(project, revision)
        now = timestamp()
        db.execute("UPDATE projects SET deleted_at=?,updated_at=? WHERE id=?", (now, now, project.id))
    return Response(status_code=204)


@router.post("/projects/{project_id}/restore")
def restore_project(project_id: Identifier, store: Database, workspace: Workspace) -> Project:
    with store.connection(write=True) as db:
        store.project(db, workspace, project_id, deleted=True)
        db.execute("UPDATE projects SET deleted_at=NULL,updated_at=? WHERE id=? AND deleted_at IS NOT NULL",
                   (timestamp(), project_id))
        return store.project(db, workspace, project_id)


@router.get("/projects/{project_id}/revisions")
def revisions(project_id: Identifier, store: Database, workspace: Workspace,
              limit: Annotated[int, Query(ge=1, le=100)] = 30, offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    with store.connection() as db:
        store.project(db, workspace, project_id)
        rows = db.execute(
            """SELECT revision,created_at,reason FROM revisions WHERE project_id=?
               ORDER BY revision DESC LIMIT ? OFFSET ?""", (project_id, limit, offset),
        )
        return {"items": [dict(row) for row in rows], "offset": offset, "limit": limit}


@router.get("/projects/{project_id}/revisions/{version}")
def revision_detail(project_id: Identifier, version: int, store: Database, workspace: Workspace) -> ProjectContent:
    with store.connection() as db:
        store.project(db, workspace, project_id)
        return store.revision(db, project_id, version)


@router.post("/projects/{project_id}/revisions/{version}/restore")
def restore_revision(
    project_id: Identifier, version: int, data: RevisionInput, store: Database, workspace: Workspace,
) -> Project:
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        store.check_revision(project, data.revision)
        content = store.revision(db, project_id, version)
        return store.save_project(db, workspace, project, content, f"restored:{version}")


def _prior_job(db: sqlite3.Connection, workspace: str, project_id: str, kind: str, key: str | None,
               revision: int, options: dict) -> sqlite3.Row | None:
    if not key:
        return None
    job = db.execute("SELECT * FROM jobs WHERE workspace=? AND project_id=? AND kind=? AND idem_key=?",
                     (workspace, project_id, kind, key)).fetchone()
    if job is not None:
        saved_options = json.loads(job["options"])
        if kind == "video":
            saved_options.pop("tts_model_id", None)
        if job["revision"] != revision or saved_options != options:
            raise Problem(409, "idempotency_conflict", "This idempotency key was used with a different request")
    return job


@router.post("/projects/{project_id}/outline-jobs", status_code=202)
def create_outline(
    project_id: Identifier, data: OutlineRequest, store: Database, workspace: Workspace,
    idempotency_key: IDEMPOTENCY_HEADER = None,
) -> dict:
    options = {"replace": data.replace, "detailed": data.detailed}
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        if prior := _prior_job(db, workspace, project_id, "outline", idempotency_key, data.revision, options):
            return job_result(prior)
        store.check_revision(project, data.revision)
        if project.outline and not data.replace:
            raise Problem(409, "outline_exists", "Confirm replacement before regenerating the existing outline")
        return job_result(store.add_job(db, workspace, project, "outline", options,
                                        project.page_count if data.detailed else 1, idem_key=idempotency_key))


@router.post("/projects/{project_id}/generation-quotes", status_code=201)
def quote_generation(project_id: Identifier, data: GenerationRequest, store: Database, workspace: Workspace) -> dict:
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        store.check_revision(project, data.revision)
        target = set(data.page_ids or [page.id for page in project.outline])
        eligible = project.slides if data.instructions else project.outline
        if target - {page.id for page in eligible}:
            raise Problem(422, "unknown_outline_page", "The request contains an unknown outline page")
        if not data.replace:
            target -= {page.id for page in project.slides}
        if not target:
            raise Problem(422, "nothing_to_generate", "Add outline pages or explicitly select pages to regenerate")
        replaces_deck = data.replace and target == {page.id for page in project.outline}
        if not replaces_deck and len(target | {page.id for page in project.slides}) > 50:
            raise Problem(422, "page_limit", "A project supports up to 50 slides")
        ordered = [page.id for page in eligible if page.id in target]
        options = {"page_ids": ordered, "replace": data.replace, "instructions": data.instructions}
        quote_id, expires = new_id(), time.time() + 300
        db.execute("INSERT INTO quotes VALUES(?,?,?,?,?,?,?,NULL)",
                   (quote_id, workspace, project_id, data.revision, encode(options), len(ordered), expires))
        balance = store.balance(db, workspace)
        return {"id": quote_id, "revision": data.revision, "page_ids": ordered, "credits": len(ordered),
                "balance": balance, "affordable": balance >= len(ordered), "expires_at_unix": expires}


@router.post("/projects/{project_id}/generation-jobs", status_code=202)
def confirm_generation(
    project_id: Identifier, data: GenerationConfirmation, store: Database, workspace: Workspace,
) -> dict:
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        quote = db.execute("SELECT * FROM quotes WHERE id=? AND workspace=? AND project_id=?",
                           (data.quote_id, workspace, project_id)).fetchone()
        if not quote:
            raise Problem(404, "quote_not_found", "Quote not found")
        if quote["job_id"]:
            return job_result(store.job(db, workspace, quote["job_id"]))
        if quote["expires"] <= time.time():
            raise Problem(409, "quote_expired", "Create a new quote")
        store.check_revision(project, quote["revision"])
        balance = store.balance(db, workspace)
        if balance < quote["units"]:
            raise Problem(409, "insufficient_credits", "The workspace has insufficient local credits",
                          balance=balance, required=quote["units"])
        job = store.add_job(db, workspace, project, "generate", json.loads(quote["options"]),
                            quote["units"], reserved=quote["units"])
        db.execute("UPDATE quotes SET job_id=? WHERE id=?", (job["id"], quote["id"]))
        return job_result(job)


@router.get("/projects/{project_id}/checks")
def validate_slides(project_id: Identifier, store: Database, workspace: Workspace) -> dict:
    with store.connection() as db:
        project = store.project(db, workspace, project_id)
        theme = project_theme(db,workspace,project)
    return {"revision": project.revision, "issues": checks(project.slides, theme, project.ratio)}


@router.get("/projects/{project_id}/slides/{slide_id}/preview")
def preview_slide(project_id: Identifier, slide_id: Identifier, store: Database, workspace: Workspace) -> Response:
    with store.connection() as db:
        project = store.project(db, workspace, project_id)
        slide = next((slide for slide in project.slides if slide.id == slide_id), None)
        if not slide:
            raise Problem(404, "slide_not_found", "Slide not found")
        theme = project_theme(db,workspace,project)
        images = images_for(store, db, workspace, [slide])
    return _render_slide_preview(store, project, slide, theme, images)


def _render_slide_preview(store, project, slide, theme, images) -> Response:
    master = master_file(store.root, theme.id) if project.ratio == "16:9" else None
    raw = slide_preview(store.root, master, slide, theme, images) if master else render(
        [slide], theme, project.ratio, images, project.title, "preview")
    return Response(raw,
                    media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get("/jobs/{job_id}/slides/{slide_id}/preview")
def preview_generated_slide(job_id: Identifier, slide_id: Identifier, store: Database, workspace: Workspace) -> Response:
    with store.connection() as db:
        job = _visible_job(store, db, workspace, job_id)
        unit = json.loads(job["result"]).get("units", {}).get(slide_id) if job["kind"] == "generate" else None
        if not unit or "slide" not in unit:
            raise Problem(404, "slide_not_ready", "当前页还未生成。")
        slide = Slide.model_validate(unit["slide"])
        project = store.revision(db, job["project_id"], job["revision"])
        theme = project_theme(db,workspace,project)
        images = images_for(store, db, workspace, [slide])
    return _render_slide_preview(store, project, slide, theme, images)


@router.get("/projects/{project_id}/slides/{slide_id}/native-editor")
def native_slide_editor(project_id: Identifier, slide_id: Identifier, store: Database, workspace: Workspace) -> dict:
    with store.connection() as db:
        project = store.project(db, workspace, project_id)
        slide = next((slide for slide in project.slides if slide.id == slide_id), None)
        if not slide:
            raise Problem(404, "slide_not_found", "Slide not found")
        theme = project_theme(db,workspace,project)
        if project.ratio != "16:9" or not master_file(store.root, theme.id):
            return {"html": ""}
        images = images_for(store, db, workspace, [slide])
    _, regions = build_native(store.root, [slide], theme, images, project.title, False)
    preview = f"/local-ppt/projects/{project_id}/{slide_id}/preview.png?revision={project.revision}"
    return {"html": native_editor(regions[0], preview)}


@router.post("/projects/{project_id}/exports", status_code=202)
def create_export(
    project_id: Identifier, data: ExportRequest, store: Database, workspace: Workspace,
    idempotency_key: IDEMPOTENCY_HEADER = None,
) -> dict:
    options = data.model_dump(exclude={"revision"})
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        if prior := _prior_job(db, workspace, project_id, "export", idempotency_key, data.revision, options):
            return job_result(prior)
        version = store.revision(db, project_id, data.revision)
        pages = exported_pages(version, options)
        snapshot = project.model_copy(update={"revision": data.revision})
        return job_result(store.add_job(db, workspace, snapshot, "export", options, len(pages), idem_key=idempotency_key))


@router.get("/jobs")
def list_jobs(store: Database, workspace: Workspace, project_id: Identifier | None = None,
              kind: Literal["outline", "generate", "export", "video"] | None = None,
              status: Literal["queued", "running", "completed", "partial", "failed", "cancelled"] | None = None,
              limit: Annotated[int, Query(ge=1, le=100)] = 30, offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    with store.connection() as db:
        scoped = """FROM jobs JOIN projects ON projects.id=jobs.project_id
                    WHERE jobs.workspace=? AND projects.deleted_at IS NULL
                    AND (? IS NULL OR jobs.project_id=?) AND (? IS NULL OR jobs.kind=?)
                    AND (? IS NULL OR jobs.status=?)"""
        params = (workspace, project_id, project_id, kind, kind, status, status)
        total = db.execute("SELECT COUNT(*) " + scoped, params).fetchone()[0]
        rows = db.execute("SELECT jobs.*,json_extract(projects.content,'$.title') AS project_title " + scoped
                          + " ORDER BY jobs.created_at DESC,jobs.id LIMIT ? OFFSET ?", (*params, limit, offset))
        return {"items": [dict(job_result(row), project_title=row["project_title"]) for row in rows],
                "offset": offset, "limit": limit, "total": total}


def _visible_job(store: Store, db: sqlite3.Connection, workspace: str, job_id: str) -> sqlite3.Row:
    job = store.job(db, workspace, job_id)
    store.project(db, workspace, job["project_id"])
    return job


def _owned_library(store: Store, workspace: str, kind: str) -> set[str]:
    with store.connection() as db:
        return {row["asset_id"] for row in db.execute(
            "SELECT asset_id FROM avatar_library_assets WHERE workspace=? AND kind=?", (workspace, kind),
        )}


def _workspace_library(studio: AvatarStudio, store: Store, workspace: str, kind: str,
                       *, include_deleted: bool = False) -> list[dict]:
    items = library_items(studio, kind, _owned_library(store, workspace, kind))
    if kind != "avatars":
        return items
    with store.connection() as db:
        settings = {row["asset_id"]: row for row in db.execute(
            "SELECT asset_id,configuration,deleted_at FROM avatar_library_settings WHERE workspace=?", (workspace,),
        )}
    visible = []
    for item in items:
        row = settings.get(item["id"])
        if row and row["deleted_at"] and not include_deleted:
            continue
        if row:
            item.update(json.loads(row["configuration"]))
        visible.append(item)
    return visible


def _library_item(studio: AvatarStudio, store: Store, workspace: str, kind: str, item_id: str) -> dict:
    if SAFE_ID.fullmatch(item_id):
        for item in _workspace_library(studio, store, workspace, kind):
            if item["id"] == item_id:
                return item
    raise Problem(404, "avatar_item_missing", "找不到此工作区可用的形象或音色。")


@router.get("/avatar-studio/models")
def avatar_models(_workspace_id: Workspace) -> dict:
    with AvatarStudio() as studio:
        health, models = studio.get("health"), studio.get("models")
    mimo = mimo_model(models)
    supported_ids = {TTS_MODEL, VIDEO_MODEL, mimo["id"] if mimo else ""}
    selected = [public_item(row, ("id", "name", "category", "provider", "enabled", "is_default",
                                  "model_name", "has_api_key"))
                for row in models if row["id"] in supported_ids]
    return {"online": health.get("status") == "ok", "models": selected}


@router.patch("/avatar-studio/models/mimo")
def configure_mimo(data: MiMoConfiguration, _workspace_id: Workspace) -> dict:
    with AvatarStudio() as studio:
        model = mimo_model(studio.get("models"))
        if not model:
            raise Problem(404, "mimo_missing", "数字人服务尚未配置 MiMo TTS。")
        if data.enabled and not model["has_api_key"]:
            raise Problem(409, "mimo_key_missing", "请先在数字人服务中配置 MiMo API 密钥。")
        updated = studio.request(f"models/{model['id']}", "PUT", json=data.model_dump()).json()
    return public_item(updated, ("id", "enabled", "has_api_key", "model_name"))


@router.get("/avatar-studio/{kind}")
def avatar_library(kind: Literal["avatars", "voices"], store: Database, workspace: Workspace) -> list[dict]:
    with AvatarStudio() as studio:
        items = _workspace_library(studio, store, workspace, kind)
        if kind == "voices":
            mimo = mimo_model(studio.get("models"))
            if not mimo or not mimo["enabled"] or not mimo["has_api_key"]:
                return [item for item in items if item["tts_provider"] != MIMO_PROVIDER]
        return items


@router.patch("/avatar-studio/avatars/{item_id}")
def configure_avatar(item_id: AvatarAssetID, data: AvatarConfiguration, store: Database, workspace: Workspace) -> dict:
    with AvatarStudio() as studio:
        item = _library_item(studio, store, workspace, "avatars", item_id)
        if data.default_voice_id:
            _library_item(studio, store, workspace, "voices", data.default_voice_id)
    settings = data.model_dump()
    with store.connection(write=True) as db:
        updated = db.execute("""
            INSERT INTO avatar_library_settings(workspace,asset_id,configuration) VALUES(?,?,?)
            ON CONFLICT(workspace,asset_id) DO UPDATE SET configuration=excluded.configuration
            WHERE avatar_library_settings.deleted_at IS NULL
        """, (workspace, item_id, encode(settings)))
        if not updated.rowcount:
            raise Problem(404, "avatar_item_missing", "此形象已从工作区删除。")
    return dict(item, **settings)


@router.delete("/avatar-studio/avatars", status_code=204)
def remove_avatars(data: AvatarRemoval, store: Database, workspace: Workspace) -> Response:
    with AvatarStudio() as studio:
        visible = {item["id"] for item in _workspace_library(studio, store, workspace, "avatars", include_deleted=True)}
    if set(data.ids) - visible:
        raise Problem(404, "avatar_item_missing", "有形象已不可用，请刷新形象库。")
    with store.connection(write=True) as db:
        db.executemany("""
            INSERT INTO avatar_library_settings(workspace,asset_id,deleted_at) VALUES(?,?,?)
            ON CONFLICT(workspace,asset_id) DO UPDATE SET deleted_at=excluded.deleted_at
            WHERE avatar_library_settings.deleted_at IS NULL
        """, ((workspace, item_id, timestamp()) for item_id in dict.fromkeys(data.ids)))
    return Response(status_code=204)


@router.get("/avatar-studio/{kind}/{item_id}/preview")
def library_preview(kind: Literal["avatars", "voices"], item_id: str, store: Database, workspace: Workspace) -> Response:
    with AvatarStudio() as studio:
        _library_item(studio, store, workspace, kind, item_id)
        suffix = "preview" if kind == "avatars" else "audio"
        raw = studio.request(f"{kind}/{item_id}/{suffix}")
    return Response(raw.content, media_type=raw.headers.get("content-type"),
                    headers={"Cache-Control": "private, no-store"})


@router.get("/avatar-studio/avatars/{item_id}/video")
def avatar_video_preview(item_id: str, store: Database, workspace: Workspace) -> Response:
    with AvatarStudio() as studio:
        item = _library_item(studio, store, workspace, "avatars", item_id)
        if item["media_type"] != "video":
            raise Problem(404, "avatar_video_missing", "这个数字人形象使用照片素材。")
        raw = studio.request(f"avatars/{item_id}/video")
    return Response(raw.content, media_type=raw.headers.get("content-type"),
                    headers={"Cache-Control": "private, no-store"})


@router.post("/avatar-studio/{kind}/upload", status_code=201)
def upload_library_asset(
    kind: Literal["avatars", "voices"], store: Database, workspace: Workspace,
    file: UploadFile = File(...), name: str = Form(min_length=1, max_length=80),
    ref_text: str = Form("", max_length=1000), authorized: bool = Form(False),
    description: str = Form("", max_length=240), gender: Literal["", "男", "女"] = Form(""),
    default_voice_id: AvatarAssetID | Literal[""] = Form(""), green_screen: bool | None = Form(None),
) -> dict:
    if not authorized:
        raise Problem(422, "asset_permission_required", "请确认你有权使用该形象或声音。")
    suffix = Path(file.filename or "").suffix.lower()
    extensions = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov"} if kind == "avatars" else {
        ".wav", ".mp3", ".m4a", ".flac",
    }
    if suffix not in extensions or kind == "voices" and not ref_text.strip():
        raise Problem(422, "invalid_avatar_asset", "请选择受支持的素材，音色样本需要填写录音原文。")
    raw = file.file.read(MAX_UPLOAD + 1)
    if not raw or len(raw) > MAX_UPLOAD:
        raise Problem(413, "file_too_large", "素材必须小于 20 MiB。")
    if not name.strip():
        raise Problem(422, "invalid_avatar_asset", "请输入素材名称。")
    fields = {"name": name.strip()}
    settings = None
    if kind == "avatars":
        fields["animate_image"] = "false"
        settings = AvatarConfiguration(
            name=name, gender=gender, description=description, default_voice_id=default_voice_id,
            green_screen=green_screen if green_screen is not None else "绿幕" in name,
        )
    else:
        fields.update(source_type="cloned", ref_text=ref_text.strip())
    with AvatarStudio() as studio:
        if settings and settings.default_voice_id:
            _library_item(studio, store, workspace, "voices", settings.default_voice_id)
        result = studio.request(f"{kind}/upload", "POST", data=fields,
                                files={"file": (f"source{suffix}", raw)}).json()
    with store.connection(write=True) as db:
        db.execute("INSERT INTO avatar_library_assets(kind,asset_id,workspace) VALUES(?,?,?)",
                   (kind, result["id"], workspace))
        if settings:
            db.execute("INSERT INTO avatar_library_settings(workspace,asset_id,configuration) VALUES(?,?,?)",
                       (workspace, result["id"], encode(settings.model_dump())))
    return public_item(result, ("id", "name"))


@router.post("/avatar-studio/voice-preview")
def synthesize_preview(data: VoicePreview, store: Database, workspace: Workspace) -> Response:
    with AvatarStudio() as studio:
        voice = _library_item(studio, store, workspace, "voices", data.voice_id)
        preview = studio.request("voices/preview", "POST",
                                 json={**data.model_dump(), "tts_model_id": voice_model(studio, voice)})
    return Response(preview.content, media_type="audio/wav", headers={"Cache-Control": "private, no-store"})


@router.post("/projects/{project_id}/video-jobs", status_code=202)
def create_video_job(project_id: Identifier, data: VideoRequest, store: Database, workspace: Workspace,
                     idempotency_key: IDEMPOTENCY_HEADER = None) -> dict:
    options = data.model_dump(exclude={"revision"})
    check_tools()
    with store.connection() as db:
        store.project(db, workspace, project_id)
        if prior := _prior_job(db, workspace, project_id, "video", idempotency_key, data.revision, options):
            return job_result(prior)
        content = store.revision(db, project_id, data.revision)
        pages = exported_pages(content, options)
        missing = [page.id for page in pages if not page.notes.strip()]
        if missing:
            raise Problem(422, "video_missing_notes", "所选页面需要填写演讲稿。", page_ids=missing)
    with AvatarStudio() as studio:
        _library_item(studio, store, workspace, "avatars", data.avatar_id)
        voice = _library_item(studio, store, workspace, "voices", data.voice_id)
        tts_model = voice_model(studio, voice)
    with store.connection(write=True) as db:
        project = store.project(db, workspace, project_id)
        if prior := _prior_job(db, workspace, project_id, "video", idempotency_key, data.revision, options):
            return job_result(prior)
        snapshot = project.model_copy(update={"revision": data.revision})
        job = store.add_job(db, workspace, snapshot, "video", dict(options, tts_model_id=tts_model), len(pages),
                            idem_key=idempotency_key)
        db.executemany("INSERT INTO video_pages(job_id,page_id,position) VALUES(?,?,?)",
                       ((job["id"], page.id, index) for index, page in enumerate(pages, 1)))
    return job_result(job)


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry_video_job(job_id: Identifier, store: Database, workspace: Workspace) -> dict:
    with store.connection(write=True) as db:
        job = _visible_job(store, db, workspace, job_id)
        if job["kind"] != "video" or job["status"] not in {"partial", "failed"}:
            raise Problem(409, "video_retry_unavailable", "只有失败或部分完成的视频任务可以重试。")
        db.execute("UPDATE video_pages SET status='queued',attempt=attempt+1 WHERE job_id=? AND status='failed'",
                   (job_id,))
        db.execute("UPDATE jobs SET status='queued',error=NULL,updated_at=? WHERE id=?", (timestamp(), job_id))
        store.event(db, job_id, "queued", {"total": job["total"]})
        return job_result(store.job(db, workspace, job_id))


@router.get("/jobs/{job_id}")
def get_job(job_id: Identifier, store: Database, workspace: Workspace) -> dict:
    with store.connection() as db:
        return job_result(_visible_job(store, db, workspace, job_id))


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: Identifier, store: Database, workspace: Workspace) -> dict:
    with store.connection(write=True) as db:
        job = _visible_job(store, db, workspace, job_id)
        if job["status"] == "queued":
            store.finish(db, job, "cancelled", {}, None, 0)
        elif job["status"] == "running" and not job["cancel_requested"]:
            db.execute("UPDATE jobs SET cancel_requested=1,updated_at=? WHERE id=?", (timestamp(), job_id))
            store.event(db, job_id, "cancel_requested", {})
        return job_result(store.job(db, workspace, job_id))


@router.get("/jobs/{job_id}/events")
async def job_events(
    job_id: Identifier, store: Database, workspace: Workspace,
    after: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> StreamingResponse:
    def poll(cursor: int) -> tuple[list[dict], bool]:
        with store.connection() as db:
            job = _visible_job(store, db, workspace, job_id)
            rows = db.execute(
                "SELECT seq,event,data FROM job_events WHERE job_id=? AND seq>? ORDER BY seq LIMIT 100",
                (job_id, cursor),
            )
            return [dict(row) for row in rows], job["status"] in TERMINAL

    await asyncio.to_thread(poll, max(after, last_event_id or 0))

    async def events():
        cursor = max(after, last_event_id or 0)
        for _ in range(50):
            try:
                rows, terminal = await asyncio.to_thread(poll, cursor)
            except Problem:
                return
            for row in rows:
                cursor = row["seq"]
                yield f"id: {cursor}\nevent: {row['event']}\ndata: {row['data']}\n\n"
            if terminal and len(rows) < 100:
                return
            if not rows:
                yield ": heartbeat\n\n"
                await asyncio.sleep(0.5)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/jobs/{job_id}/download")
def download_export(job_id: Identifier, store: Database, workspace: Workspace) -> FileResponse:
    with store.connection() as db:
        job = _visible_job(store, db, workspace, job_id)
        if job["kind"] not in {"export", "video"} or job["status"] != "completed":
            raise Problem(409, "export_not_ready", "Wait for the export job to complete")
        result = json.loads(job["result"])
    path = store.root / "exports" / result["artifact"]
    if not path.is_file():
        raise Problem(404, "artifact_missing", "The local file is missing. Submit a new export.")
    return FileResponse(path, media_type=result["media_type"], filename=result["filename"],
                        headers={"Cache-Control": "private, no-store"})


@router.get("/jobs/{job_id}/video-pages/{position}")
def preview_video_page(job_id: Identifier, position: int, store: Database, workspace: Workspace) -> FileResponse:
    with store.connection() as db:
        _visible_job(store, db, workspace, job_id)
        page = db.execute("SELECT 1 FROM video_pages WHERE job_id=? AND position=? AND status='completed'",
                          (job_id, position)).fetchone()
    path = store.root / "exports" / f"video-{job_id}" / f"page-{position:02}.mp4"
    if page is None or not path.is_file():
        raise Problem(404, "video_page_not_ready", "此页讲解视频还未生成。")
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})


@router.get("/credits")
def credits(store: Database, workspace: Workspace, limit: Annotated[int, Query(ge=1, le=100)] = 30,
            offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    with store.connection() as db:
        balance = store.balance(db, workspace)
        rows = db.execute("SELECT job_id,delta,event,created_at FROM ledger WHERE workspace=? ORDER BY id DESC LIMIT ? OFFSET ?",
                          (workspace, limit, offset))
        reserved, charged = db.execute(
            """SELECT COALESCE(SUM(CASE WHEN status IN ('queued','running') THEN reserved ELSE 0 END),0),
                      COALESCE(SUM(charged),0) FROM jobs WHERE workspace=?""", (workspace,),
        ).fetchone()
        return {"initial": INITIAL_CREDITS, "available": balance, "reserved": reserved, "charged": charged,
                "entries": [dict(row) for row in rows]}


def create_app(data_dir: Path | None = None) -> FastAPI:
    """Create the local API with its persistent worker."""
    directory = data_dir or Path(os.getenv("PPT_DATA_DIR", ROOT / ".ppt-backend-data"))

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.store = Store(directory)
        application.state.tokens = _credentials(directory)
        stopping = asyncio.Event()
        worker = asyncio.create_task(Worker(application.state.store).serve(stopping))
        exporter = asyncio.create_task(Worker(application.state.store,exports=True).serve(stopping))
        video_worker = asyncio.create_task(Worker(application.state.store, video=True).serve(stopping))
        try:
            yield
        finally:
            stopping.set()
            await asyncio.gather(worker, video_worker, exporter)

    application = FastAPI(title="PPT 制作后端", version="1.0.0", lifespan=lifespan)

    @application.exception_handler(Problem)
    async def handle_problem(_request: Request, error: Problem) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else {}
        return JSONResponse(error.payload, status_code=error.status, headers=headers)

    @application.get("/", include_in_schema=False)
    def index() -> dict:
        return {"service": "PPT 制作后端", "studio": "/studio/", "docs": "/docs", "health": "/health"}

    @application.get("/health")
    def health(request: Request) -> dict:
        with request.app.state.store.connection() as db:
            db.execute("SELECT 1")
        from ppt_backend import aipais, gorden
        return {"status":"ok","authoring_skill":gorden.SKILL,"authoring_mode":"original","authoring_modes":["original","template"],
                "native_template_count":len(gorden.catalog()),"skill_version":gorden.VERSION,
                "image_provider":"aipais" if aipais.enabled() else None,"image_model":aipais.MODEL if aipais.enabled() else None,"web_research": "metaso" if metaso_key(request.app.state.store.root) else None,
                **engine_status()}

    application.include_router(router)
    application.mount("/studio", StaticFiles(directory=Path(__file__).with_name("studio"), html=True), name="studio")
    application.mount("/manage", StaticFiles(directory=Path(__file__).with_name("manage"), html=True), name="manage")
    return application


app = create_app()
