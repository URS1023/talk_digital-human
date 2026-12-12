"""Durable outline, page-generation, and export workers."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import asyncio
import json
import logging
import sqlite3
import time
from pathlib import Path

from pydantic_core import from_json

from ppt_backend.ai import LAST_MODEL, detail_outline_page, enrich_slide, model_settings, review_slide
from ppt_backend import aipais, gorden, html_author, image_author
from ppt_backend.browser_layout import BrowserUnavailable
from ppt_backend.storyboard import storyboard
from ppt_backend.deck_skills import AUTHOR_SKILLS, SKILL_STYLES
from ppt_backend.avatar_video import AvatarStudio
from ppt_backend.content import create_outline, document_sources, slide_from_outline, project_theme
from ppt_backend.metaso import metaso_key, search_web
from ppt_backend.models import ImagePlacement, PageDesign, ProjectContent, Slide
from ppt_backend.native_deck import build_native
from ppt_backend.native_masters import master_file, powerpoint_pdf
from ppt_backend.render import MIME_TYPES, checks, correct_canvas_contrast, editable_html, export_filename, fit_generated_page, render, validate_export
from ppt_backend.storage import Problem, Store, encode, timestamp
from ppt_backend.video_composition import compose_page, join_pages
from ppt_backend.visual_evidence import chart_matches, charts_from_document

LOG = logging.getLogger(__name__)


def exported_pages(content: ProjectContent, options: dict) -> list[Slide]:
    """Select export pages in document order from a fixed revision."""
    explicit = set(options.get("page_ids", []))
    if explicit - {page.id for page in content.slides}:
        raise Problem(422, "unknown_slide", "The export selection contains an unknown slide")
    selected = [page for page in content.slides if (not explicit or page.id in explicit)
                and (options.get("include_hidden") or not page.hidden)]
    if not selected:
        raise Problem(422, "empty_export", "There are no visible slides in that selection")
    return selected


def images_for(store: Store, db: sqlite3.Connection, workspace: str, slides: list[Slide]) -> dict[str, bytes]:
    """Load the local image bytes required by a revision."""
    images = {}
    for image_id in {image.asset_id for slide in slides for image in
                     (slide.image, slide.background_image, slide.full_page, *(slide.image_canvas.photos if slide.image_canvas else []))
                     if image and image.asset_id}:
        store.asset(db, workspace, image_id)
        images[image_id] = (store.root / "assets" / image_id).read_bytes()
    return images


class Worker:
    """Claim jobs using a renewable database lease while rendering outside transactions."""

    def __init__(self, store: Store, *, video: bool = False, exports: bool = False) -> None:
        self.store = store
        self.video = video
        self.exports = exports

    async def serve(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                job = await asyncio.to_thread(self.store.claim, self.video, self.exports)
                if job is not None:
                    await self._run_with_heartbeat(job)
                    continue
            except Exception:
                LOG.exception("Presentation worker could not claim a job")
            try:
                await asyncio.wait_for(stop.wait(), timeout=0.35)
            except TimeoutError:
                pass

    async def _run_with_heartbeat(self, job: sqlite3.Row) -> None:
        work = asyncio.create_task(asyncio.to_thread(self.run, job))
        while not work.done():
            done, _ = await asyncio.wait({work}, timeout=5)
            if not done:
                try:
                    await asyncio.to_thread(self.store.heartbeat, job)
                except sqlite3.Error:
                    LOG.exception("Could not renew presentation job lease")
        await work

    def run(self, job: sqlite3.Row) -> None:
        artifact = None
        workspace, project_id = job["workspace"], job["project_id"]
        try:
            with self.store.connection() as db:
                current = self.store.job(db, workspace, job["id"])
                self.store.guard(current, job)
                content = self.store.revision(db, project_id, job["revision"])
            options = json.loads(job["options"])
            if job["kind"] == "outline":
                self._outline(job, content, options)
            elif job["kind"] == "generate":
                self._generate(job, content, options)
            elif job["kind"] == "export":
                artifact = self.store.root / "exports" / f"{job['id']}-{job['lease']}"
                self._export(job, content, options, artifact)
            elif job["kind"] == "video":
                artifact = self.store.root / "exports" / f"{job['id']}-{job['lease']}.mp4"
                self._video(job, content, options, artifact)
        except Exception as err:
            if artifact is not None:
                artifact.unlink(missing_ok=True)
            if not isinstance(err, Problem):
                LOG.exception("Presentation job %s failed", job["id"])
                err = Problem(500, "job_failed", "The job failed. Check inputs or retry.")
            with self.store.connection(write=True) as db:
                current = self.store.job(db, workspace, job["id"])
                if current["lease"] == job["lease"] and current["status"] == "running":
                    cancelled = bool(current["cancel_requested"])
                    result = json.loads(current["result"])
                    if job["kind"] in {"outline", "generate"} and any(model_settings()):
                        result.setdefault("engine", "configured_model")
                        result.setdefault("model", model_settings()[1])
                    status = "cancelled" if cancelled else "failed"
                    self.store.finish(db, current, status, result, None if cancelled else err.payload, 0)

    def _draft_stream(self, job, position, page, phase, theme=None, ratio=None, native_preview=None, direction=None):
        text = ""
        last = 0.0
        previous = None

        def receive(chunk, *, final=False):
            nonlocal text, last, previous
            text += chunk
            now = time.monotonic()
            if not final and now - last < .35:
                return
            try:
                partial = from_json(text.lstrip().removeprefix("```json").lstrip(), allow_partial="trailing-strings")
            except ValueError:
                return
            if not isinstance(partial, dict):
                return
            fields = {key: value for key, value in partial.items() if key in
                      {"subtitle", "bullets", "notes", "visual_plan", "decision", "transition", "design", "table", "chart", "visual", "findings", "revision", "pages","texts","canvas"}}
            if direction:
                fields.update({key: partial[key] for key in ("eyebrow", "blocks", "region_map", "takeaway", "photo_side",
                                                             "photo_subject", "photo_share") if key in partial})
            if not fields or fields == previous:
                return
            last = now
            previous = fields
            snapshot = {}
            if direction:
                try:
                    snapshot = {"html": html_author.draft_html(page, direction, ratio, fields), "ratio": ratio}
                except (ValueError, TypeError):
                    return  # An incomplete token may still be arriving from the stream.
            elif native_preview and isinstance(fields.get("texts"),dict):
                snapshot={"html":native_preview(fields["texts"]),"ratio":"16:9"}
            elif theme:
                delta = fields.get("revision",fields) if phase=="review" else fields
                if isinstance(delta,dict):
                    working = page.model_dump()
                    for key in ("subtitle","bullets","notes","visual"):
                        if delta.get(key):
                            working[key]=delta[key]
                    if isinstance(delta.get("design"),dict):
                        working["design"]={"layout":"brief",**delta["design"]}
                    elif not working.get("design"):
                        working["design"]=PageDesign(layout="brief").model_dump()
                    for key in ("chart","table"):
                        if isinstance(delta.get(key),dict):
                            working.update(chart=None,table=None,image=None)
                            working[key]=delta[key]
                            break
                    try:
                        temporary=Slide.model_validate(working)
                        url="/local-ppt/asset/"+temporary.image.asset_id if temporary.image else ""
                        snapshot={"html":editable_html(temporary,theme,ratio,position,url),"ratio":ratio}
                    except (ValueError,Problem):
                        pass  # The next chunk can complete an unfinished design token or exhibit.
            with self.store.connection(write=True) as db:
                self.store.guard(self.store.job(db, job["workspace"], job["id"]), job)
                self.store.event(db, job["id"], "draft", {"position": position, "page_id": page.id, "phase": phase,
                                                         "title": page.title, "fields": fields, "model": LAST_MODEL.get(), **snapshot})

        def restart():
            nonlocal text,last,previous
            text,last,previous="",0.0,None
            return receive
        receive.restart=restart
        receive.flush=lambda:receive("",final=True)
        return receive

    def _outline(self, job: sqlite3.Row, content: ProjectContent, options: dict) -> None:
        workspace = job["workspace"]
        research = {"status": "off", "sources": 0}
        if content.web_research and (key := metaso_key(self.store.root)):
            try:
                found = search_web(content.topic or content.title, key)
                content = content.model_copy(update={"research_sources": found})
                research = {"status": "completed", "sources": len(found)}
            except Problem as error:
                research = {"status": "failed", "sources": len(content.research_sources),
                            "message": error.payload["message"]}
        elif content.web_research:
            research["status"] = "unconfigured"
        with self.store.connection() as db:
            sources = document_sources(self.store, db, workspace, content)
        outline, engine = create_outline(content, sources, self._draft_stream(job,0,Slide(title=content.title),"story"))
        result = {"engine": engine, "pages": len(outline), "research": research}
        if engine == "configured_model":
            result["model"] = LAST_MODEL.get() or model_settings()[1]
            if not content.uses_storyboard():
                result["skill"] = gorden.NAME if content.author_skill in {"auto",gorden.SKILL} else AUTHOR_SKILLS[content.author_skill][0]
        if options.get("detailed"):
            expanded = []
            warnings = []
            for position, page in enumerate(outline):
                with self.store.connection() as db:
                    self.store.guard(self.store.job(db, workspace, job["id"]), job)
                if engine == "configured_model":
                    try:
                        page = detail_outline_page(content, outline, position, sources,
                                                   self._draft_stream(job, position + 1, page, "outline"))
                    except Problem as error:
                        warnings.append({"page": position + 1, **error.payload})
                expanded.append(page)
                with self.store.connection(write=True) as db:
                    self.store.guard(self.store.job(db, workspace, job["id"]), job)
                    self.store.event(db, job["id"], "outline_page", {"position": position + 1, "page": page.model_dump()})
                    db.execute("UPDATE jobs SET finished=?,updated_at=? WHERE id=?",
                               (len(expanded), timestamp(), job["id"]))
            outline = expanded
            if warnings:
                result["detail_warnings"] = warnings
        with self.store.connection(write=True) as db:
            current = self.store.job(db, workspace, job["id"])
            self.store.guard(current, job)
            project = self.store.project(db, workspace, job["project_id"])
            self.store.check_revision(project, job["revision"])
            data = content.model_dump()
            data["outline"] = [p.model_dump() for p in outline]
            updated = self.store.save_project(db, workspace, project, ProjectContent.model_validate(data), "outline")
            result["revision"] = updated.revision
            db.execute("UPDATE jobs SET finished=total WHERE id=?", (job["id"],))
            self.store.finish(db, current, "completed", result, None, 0)

    def _video_guard(self, db: sqlite3.Connection, job: sqlite3.Row) -> sqlite3.Row:
        current = self.store.job(db, job["workspace"], job["id"])
        self.store.guard(current, job)
        return current

    def _video_status(self, db: sqlite3.Connection, job: sqlite3.Row) -> dict:
        rows = db.execute(
            "SELECT page_id,position,status,detail,duration FROM video_pages WHERE job_id=? ORDER BY position",
            (job["id"],),
        ).fetchall()
        pages = [dict(row) for row in rows]
        result = {"pages": pages}
        finished = sum(page["status"] == "completed" for page in pages)
        db.execute("UPDATE jobs SET result=?,finished=?,updated_at=? WHERE id=?",
                   (encode(result), finished, timestamp(), job["id"]))
        self.store.event(db, job["id"], "progress", {"finished": finished, "total": len(pages), **result})
        return result

    def _video_page(self, studio: AvatarStudio, job: sqlite3.Row, page: Slide, part: sqlite3.Row,
                    options: dict, background: bytes, directory: Path, segment: Path) -> None:
        params = (job["id"], page.id)
        title = f"PPT-{job['id']}-{part['position']}-{part['attempt']}"
        raw = directory / f"presenter-{part['position']:02}.mp4"
        remote_id = part["remote_id"]
        if part["status"] == "submitting":
            remote_id = studio.find_submission(title)
            if not remote_id:
                raise Problem(502, "video_submit_unknown", "上游提交结果无法确认，请重试此页。")
        elif not remote_id and part["attempt"]:
            previous_title = f"PPT-{job['id']}-{part['position']}-{part['attempt'] - 1}"
            previous_id = studio.find_submission(previous_title)
            if previous_id and studio.get(f"videos/jobs/{previous_id}")["status"] != "failed":
                remote_id = previous_id
        if not remote_id:
            with self.store.connection(write=True) as db:
                self._video_guard(db, job)
                db.execute("UPDATE video_pages SET status='submitting',detail=NULL WHERE job_id=? AND page_id=?", params)
                self._video_status(db, job)
            remote_id = studio.submit(title, page.notes, options)
        with self.store.connection(write=True) as db:
            self._video_guard(db, job)
            db.execute("UPDATE video_pages SET status='rendering',remote_id=?,detail=NULL WHERE job_id=? AND page_id=?",
                       (remote_id, *params))
            self._video_status(db, job)
        deadline = time.monotonic() + 600
        while True:
            with self.store.connection() as db:
                self._video_guard(db, job)
            remote = studio.get(f"videos/jobs/{remote_id}")
            if remote["status"] == "completed":
                break
            if remote["status"] == "failed":
                code = "video_model_memory" if "out of memory" in str(remote.get("error", "")).lower() else "video_model_failed"
                message = "数字人服务的 GPU 显存不足。" if code == "video_model_memory" else "配音或人物渲染失败。"
                raise Problem(502, code, message)
            if time.monotonic() >= deadline:
                raise Problem(504, "video_model_timeout", "数字人服务暂未完成，可重试继续查询。")
            time.sleep(2)
        if not raw.is_file():
            studio.download(remote_id, raw)
        duration = compose_page(directory, background, raw, segment, page.notes,
                                options["background"] == "green", options["subtitles"])
        with self.store.connection(write=True) as db:
            self._video_guard(db, job)
            db.execute("UPDATE video_pages SET status='completed',duration=?,detail=NULL WHERE job_id=? AND page_id=?",
                       (duration, *params))
            self._video_status(db, job)

    def _video(self, job: sqlite3.Row, content: ProjectContent, options: dict, artifact: Path) -> None:
        directory = self.store.root / "exports" / f"video-{job['id']}"
        directory.mkdir(exist_ok=True)
        pages = exported_pages(content, options)
        page_numbers = {page.id: index for index, page in enumerate(content.slides, 1)}
        with self.store.connection() as db:
            theme = project_theme(db,job["workspace"],content)
            images = images_for(self.store, db, job["workspace"], pages)
            parts = db.execute("SELECT * FROM video_pages WHERE job_id=? ORDER BY position", (job["id"],)).fetchall()
        segments = [directory / f"page-{part['position']:02}.mp4" for part in parts]
        with AvatarStudio() as studio:
            for page, part, segment in zip(pages, parts, segments, strict=True):
                if part["status"] == "completed" and segment.is_file():
                    continue
                try:
                    background = render([page], theme, content.ratio, images, content.title, "video_frame",
                                        first_page_number=page_numbers[page.id])
                    self._video_page(studio, job, page, part, options, background, directory, segment)
                except Problem as exc:
                    if exc.payload["code"] in {"lease_lost", "job_cancelled"}:
                        raise
                    with self.store.connection(write=True) as db:
                        self._video_guard(db, job)
                        reset = exc.payload["code"] in {"video_model_failed", "video_model_memory", "avatar_item_missing"}
                        db.execute("""UPDATE video_pages SET status='failed',detail=?,
                                      remote_id=CASE WHEN ? THEN NULL ELSE remote_id END
                                      WHERE job_id=? AND page_id=?""",
                                   (exc.payload["message"], reset, job["id"], page.id))
                        self._video_status(db, job)
        with self.store.connection() as db:
            self._video_guard(db, job)
            failures = db.execute("SELECT COUNT(*) FROM video_pages WHERE job_id=? AND status!='completed'",
                                  (job["id"],)).fetchone()[0]
        if not failures:
            join_pages(directory, segments, artifact)
        with self.store.connection(write=True) as db:
            current = self._video_guard(db, job)
            result = json.loads(current["result"])
            if failures:
                status = "partial" if current["finished"] else "failed"
                self.store.finish(db, current, status, result, {
                    "code": "video_pages_failed", "message": "有页面未生成，可以重试失败页。",
                }, 0)
            else:
                result.update(artifact=artifact.name, filename=export_filename(content.title, "mp4"),
                              media_type="video/mp4", bytes=artifact.stat().st_size)
                self.store.finish(db, current, "completed", result, None, 0)

    def _generate(self, job: sqlite3.Row, content: ProjectContent, options: dict) -> None:
        uses_model = any(model_settings())
        image_mode = content.uses_storyboard() and uses_model
        full = content.full_page_image and content.template_id == "auto"
        if (content.generation_mode == "image" or full) and not uses_model:
            raise Problem(503, "model_configuration", "请先配置大纲与页面设计模型。")
        workspace = job["workspace"]
        with self.store.connection() as db:
            theme = project_theme(db,workspace,content)
            sources = document_sources(self.store, db, workspace, content)
            documents = [self.store.asset(db, workspace, asset_id) for asset_id in content.source_ids]
        charts = chart_matches(content.outline, (
            chart for doc in documents for chart in charts_from_document(doc["filename"], doc["data"].get("tables", []))
        ))
        images = list(dict.fromkeys([*content.illustration_ids, *(
            asset_id for doc in documents for asset_id in doc["data"].get("illustration_ids", [])
        )]))
        photo_pages = [p.id for p in content.outline if p.layout == "cover" and p.id not in charts]
        if content.illustration == "many":
            photo_pages.extend(p.id for p in content.outline if p.layout == "content" and p.id not in charts)
        elif not photo_pages:
            photo_pages = [p.id for p in content.outline if p.layout == "content" and p.id not in charts][:1]
        photo_map = dict(zip(photo_pages, images)) if content.illustration != "none" else {}
        selected = set(options["page_ids"])
        instructions = options.get("instructions", "")
        if instructions and not any(model_settings()):
            raise Problem(503, "model_configuration", "请先配置 AI 模型，再编辑当前页。")
        source_pages = content.slides if instructions else content.outline
        pages = [page for page in source_pages if page.id in selected]
        replacing_deck = not instructions and options.get("replace") and len(pages) == len(content.outline)
        previous = {slide.id: slide for slide in content.slides if not replacing_deck or slide.id in selected}
        result = json.loads(job["result"])
        result["template"] = theme.name
        if style_skill := SKILL_STYLES.get(theme.id):
            result["style_skill"] = style_skill
        result["engine"] = "html_author" if image_mode else "configured_model" if uses_model else "outline_copy"
        if full:
            result.update(engine="full_page_image", image_model=image_author.MODEL, template=None)
        elif image_mode:
            result["image_model"] = image_author.MODEL
            directions = storyboard(content, theme, charts, pages=source_pages)
            result["visual_style"] = directions[pages[0].id].style
            photo_map = dict(zip((key for key, d in directions.items() if d.with_photo), images))
        elif uses_model:
            result["model"] = model_settings()[1]
            result["skill"] = gorden.NAME if content.author_skill in {"auto",gorden.SKILL} else AUTHOR_SKILLS[content.author_skill][0]
            if content.author_skill in {"auto",gorden.SKILL}:
                native=theme.id in gorden.catalog()
                result["authoring"]={"id":gorden.SKILL,"version":gorden.VERSION,"mode":"template" if native else "original"}
                if native:result["skill"]="GordenPPTSkill · 模式 A 原生样板"
        units = result.setdefault("units", {})
        positions = {p.id: i for i, p in enumerate(source_pages, 1)}
        eligible=[p.id for p in source_pages if p.layout not in {"agenda","section","summary"} and p.id not in charts]
        if content.illustration=="few":
            eligible=eligible[:2]

        def make_art(slide,position):
            if not slide.design:
                return
            change=slide.design.image_action if instructions else "keep"
            if change=="remove":
                slide.background_image=slide.image=None
                return
            if change!="replace" and (content.illustration=="none" or slide.id not in eligible or slide.image or slide.background_image):
                return
            if not aipais.enabled():
                if change=="replace":
                    raise Problem(503,"image_configuration","更换配图需要配置 Aipais。")
                return
            role=slide.design.image_role
            if role=="none":
                if change!="replace" and slide.layout!="cover" and (slide.chart or slide.table):
                    return
                role="background" if slide.layout=="cover" else "illustration"
            if role=="illustration" and (slide.table or slide.chart):
                return
            prompt=slide.design.image_prompt or slide.title
            with self.store.connection(write=True) as db:
                self.store.guard(self.store.job(db,workspace,job["id"]),job)
                self.store.event(db,job["id"],"artwork",{"position":position,"role":role,"status":"generating","model":aipais.MODEL})
            picture=aipais.artwork(self.store,job,slide,role,prompt)
            if change=="replace":
                slide.background_image=slide.image=None
            if role=="background":
                slide.background_image=picture
            else:
                slide.image=picture
            slide.design.image_role=role
            with self.store.connection(write=True) as db:
                self.store.guard(self.store.job(db,workspace,job["id"]),job)
                self.store.event(db,job["id"],"artwork",{"position":position,"role":role,"status":"ready","asset_id":picture.asset_id})

        def author(page):
            position = positions[page.id]
            with self.store.connection() as db:
                self.store.guard(self.store.job(db, workspace, job["id"]), job)
            try:
                if full:
                    return image_author.full_page(
                        self.store, job, content, page, position, sources, charts.get(page.id), instructions,
                        self._draft_stream(job, position, page, "design"), photo_map.get(page.id),
                    )
                if image_mode:
                    def display(slide, phase):
                        html = editable_html(slide, theme, content.ratio, position)
                        with self.store.connection(write=True) as db:
                            self.store.guard(self.store.job(db, workspace, job["id"]), job)
                            self.store.event(db, job["id"], "draft", {
                                "position": position, "page_id": slide.id, "title": slide.title, "phase": phase,
                                "html": html, "ratio": content.ratio, "model": LAST_MODEL.get(),
                                "fields": {"notes": slide.notes, "subtitle": slide.subtitle},
                            })

                    direction = directions[page.id]
                    stream = self._draft_stream(job, position, page, "design", ratio=content.ratio,
                                                direction=direction)
                    try:
                        return html_author.author(self.store, job, content, page, position, theme, direction,
                                                  sources, charts.get(page.id), instructions, stream, display,
                                                  photo_map.get(page.id))
                    except BrowserUnavailable as exc:
                        if content.illustration == "none":
                            raise Problem(503, "browser_unavailable", "无图排版需要可用的 Chromium 浏览器。") from exc
                        LOG.warning("Browser unavailable, using the previous image layout for page %s", position)

                    def validate_layout(slide):
                        correct_canvas_contrast(slide)
                        issues = checks([slide], theme, content.ratio)
                        for issue in issues:
                            if issue["severity"] == "error" or issue["code"] == "low_contrast":
                                raise Problem(422, issue["code"], issue["message"])

                    slide = image_author.plan_page(content, page, position, charts.get(page.id), instructions,
                                                   self._draft_stream(job, position, page, "design"), validate_layout)
                    image_author.artwork(self.store, job, slide, content.ratio, position)
                    return {"slide": slide.model_dump(), "model": LAST_MODEL.get(),
                            "layout_review": {"layout": "legacy", "browser": "unavailable"}}
                slide = slide_from_outline(page, previous.get(page.id))
                if not any((slide.image, slide.table, slide.chart)):
                    if page.id in charts:
                        slide.chart = charts[page.id]
                    elif page.id in photo_map:
                        slide.image = ImagePlacement(asset_id=photo_map[page.id], alt_text=page.title)
                if uses_model:
                    slide = enrich_slide(content, slide, theme, sources, instructions=instructions,
                                         on_text=self._draft_stream(job, position, slide, "revision" if instructions else "slide",theme,content.ratio))
                if uses_model:
                    slide = fit_generated_page(slide, theme, content.ratio)
                    make_art(slide,position)
                findings = []
                if uses_model and slide.design:
                    slide, findings = review_slide(content, slide, theme, sources,
                                                  self._draft_stream(job, position, slide, "review",theme,content.ratio))
                    if slide.background_image:
                        slide.design.image_role="background"
                    elif slide.image:
                        slide.design.image_role="illustration"
                if uses_model and theme.id in gorden.catalog():
                    from ppt_backend.gorden_native import live_layout
                    live=live_layout(theme.id,slide,position)
                    slide=gorden.fit_native(slide,theme.id,position,self._draft_stream(job,position,slide,"template",native_preview=live))
                issues = [issue for issue in checks([slide], theme, content.ratio) if issue["severity"] == "error"]
                if issues:
                    raise Problem(422, issues[0]["code"], issues[0]["message"])
                return {"slide":slide.model_dump(), "model":LAST_MODEL.get() if uses_model else None, "review":findings}
            except Problem as error:
                if error.payload["code"] in {"lease_lost", "job_cancelled"}:
                    raise
                return {"error": error.payload}
            except Exception:
                LOG.exception("Page %s could not be authored",position)
                return {"error":{"code":"page_failed","message":f"第 {position} 页生成失败，可单独重试。"}}

        pending = [p for p in pages if p.id not in units]
        with ThreadPoolExecutor(max_workers=max(1,len(pending)), thread_name_prefix="ppt-page") as pool:
            futures = {pool.submit(author,p): p for p in pending}
            for future in as_completed(futures):
                page = futures[future]
                units[page.id] = future.result()
                with self.store.connection(write=True) as db:
                    self.store.guard(self.store.job(db, workspace, job["id"]), job)
                    db.execute("UPDATE jobs SET result=?,finished=?,updated_at=? WHERE id=?",
                               (encode(result), len(units), timestamp(), job["id"]))
                    self.store.event(db, job["id"], "page", {"id":page.id,"position":positions[page.id],
                                                           "finished":len(units),"total":len(pages),**units[page.id]})
        completed = {page_id: Slide.model_validate(unit["slide"]) for page_id, unit in units.items() if "slide" in unit}
        failed = [{"id": page_id, **unit["error"]} for page_id, unit in units.items() if "error" in unit]
        result.update({"generated": list(completed), "failed": failed})
        if models := list(dict.fromkeys(unit["model"] for unit in units.values() if unit.get("model"))):
            result["model"] = models[0]
            result["models"] = models
        by_id = previous | completed
        ordering = dict.fromkeys(list(previous) if instructions else [page.id for page in content.outline] + list(previous))
        final_slides = [by_id[page_id] for page_id in ordering if page_id in by_id]
        if completed:
            result["quality"] = checks(final_slides, theme, content.ratio)
        if image_mode and not full:
            result["layout_reviews"] = {key: unit["layout_review"] for key, unit in units.items()
                                        if "layout_review" in unit}
        with self.store.connection(write=True) as db:
            current = self.store.job(db, workspace, job["id"])
            self.store.guard(current, job)
            if not completed:
                error = failed[0] if failed else {"code":"pages_failed","message":"没有可生成的页面。"}
                self.store.finish(db, current, "failed", result, error, 0)
                return
            project = self.store.project(db, workspace, job["project_id"])
            self.store.check_revision(project, job["revision"])
            data = content.model_dump()
            data["slides"] = [slide.model_dump() for slide in final_slides]
            updated = self.store.save_project(db, workspace, project, ProjectContent.model_validate(data), "generate")
            result["revision"] = updated.revision
            self.store.finish(db, current, "partial" if failed else "completed", result, None, len(completed))

    def _export(self, job: sqlite3.Row, content: ProjectContent, options: dict, artifact: Path) -> None:
        workspace = job["workspace"]
        pages = exported_pages(content, options)
        with self.store.connection() as db:
            theme = project_theme(db,workspace,content)
            images = images_for(self.store, db, workspace, pages)
        format = options["format"]
        if format in {"pptx", "pdf"} and content.ratio == "16:9" and master_file(self.store.root, theme.id):
            raw, _ = build_native(self.store.root, pages, theme, images, content.title, options["include_notes"])
            if format == "pdf":
                raw = powerpoint_pdf(raw)
        else:
            raw = render(pages, theme, content.ratio, images, content.title, format, options["include_notes"])
        validate_export(raw, format, len(pages))
        artifact.write_bytes(raw)
        result = {
            "artifact": artifact.name, "filename": export_filename(content.title, format),
            "media_type": MIME_TYPES[format], "bytes": len(raw), "pages": len(pages),
            "file_verified": format in {"pptx", "pdf"},
        }
        with self.store.connection(write=True) as db:
            current = self.store.job(db, workspace, job["id"])
            self.store.guard(current, job)
            self.store.project(db, workspace, job["project_id"])
            db.execute("UPDATE jobs SET finished=total WHERE id=?", (job["id"],))
            self.store.finish(db, current, "completed", result, None, 0)
