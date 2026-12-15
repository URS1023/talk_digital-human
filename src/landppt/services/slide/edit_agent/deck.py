"""Versioned, page-identity-aware operations for the slide editor assistant."""
from __future__ import annotations

import copy
import html
import re
import time
import uuid
from collections import Counter
from typing import Literal

from bs4 import BeautifulSoup
from fastapi import HTTPException
from pydantic import BaseModel, Field, StrictInt
from sqlalchemy import JSON, Float, ForeignKey, Integer, String, delete, func, select, update
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ....database.models import Base, Project, ProjectVersion, SlideData
from ....database.service import DatabaseService
from ...editor_outline_batch_service import _busy, _project_revision
from ...project_agent_service import ProjectAgentService
from ..slide_html_inspection_service import SlideHtmlInspectionService
from .html_safety import compute_slide_html_hash, strip_agent_ids, validate_slide_html
from .schema import ReferenceDocument, SlideEditAgentRequest
from .sessions import ChatSession, append_message, get_history, get_session, page_key, readable_summary


class BatchAttachments(Base):
    """Names only. Reference text and image bytes remain in the editor."""

    __tablename__ = "slide_ai_batch_attachments"

    batch_id: Mapped[str] = mapped_column(ForeignKey("slide_ai_edit_batches.id", ondelete="CASCADE"), primary_key=True)
    names: Mapped[list[str]] = mapped_column(JSON)


class Batch(Base):
    __tablename__ = "slide_ai_edit_batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id: Mapped[str] = mapped_column(ForeignKey("slide_ai_chat_sessions.session_id", ondelete="CASCADE"), index=True)
    version_id: Mapped[int | None] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(12))
    instruction: Mapped[str] = mapped_column(String(8000))
    states: Mapped[dict] = mapped_column(JSON)
    files: Mapped[BatchAttachments | None] = relationship(lazy="joined", cascade="all, delete-orphan")
    rolled_back: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    def public(self):
        now = time.time()
        pages = []
        for index, state in self.states.items():
            page = {k: v for k, v in state.items()
                    if k in ("status", "message", "issues", "title", "changed", "started")}
            if state["status"] == "running" and now - state["started"] >= PAGE_LEASE_SECONDS:
                page.update(status="pending", message="上次处理已中断，可继续未处理页")
            pages.append({"index": int(index), **page})
        return {"id": self.id, "action": self.action, "instruction": self.instruction,
                "rolled_back": self.rolled_back, "snapshot": self.version_id, "pages": pages,
                "attachments": self.files.names if self.files else []}


# Allow a minute to persist a result after the 840-second model timeout.
PAGE_LEASE_SECONDS = 900


class PageLease(Base):
    """Only in-flight calls occupy a slot, shared across sessions and workers."""

    __tablename__ = "slide_ai_page_leases"

    batch_id: Mapped[str] = mapped_column(ForeignKey("slide_ai_edit_batches.id", ondelete="CASCADE"), primary_key=True)
    page_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"), index=True)
    started: Mapped[float] = mapped_column(Float)


async def _reserve_page(db, project_id, batch_id, index, now):
    # lock_project serializes reservations without holding a transaction during inference.
    await db.execute(delete(PageLease).where(
        PageLease.project_id == project_id, PageLease.started <= now - PAGE_LEASE_SECONDS))
    active = await db.scalar(select(func.count()).select_from(PageLease).where(PageLease.project_id == project_id))
    if active >= 2:
        raise HTTPException(429, "当前已有两页在处理，请稍后重试")
    db.add(PageLease(project_id=project_id, batch_id=batch_id, page_index=index, started=now))


class ScopeRequest(BaseModel):
    session_id: str = Field(max_length=36)
    indices: list[StrictInt] = Field(default_factory=list)
    instruction: str = Field(min_length=1, max_length=8000)
    revision: str = Field(min_length=64, max_length=64)


class StartBatch(ScopeRequest):
    action: Literal["review", "edit", "repair", "query"]
    review_id: str | None = Field(default=None, max_length=36)
    issues: dict[str, list[str]] = Field(default_factory=dict)
    attachments: list[str] = Field(default_factory=list, max_length=14)


class PageInput(BaseModel):
    screenshot: str
    html_content: str
    images: list[dict] = Field(default_factory=list, max_length=10)
    references: list[ReferenceDocument] = Field(default_factory=list, max_length=4)
    layout: list[Literal["overflow", "overlap", "whitespace", "alignment"]] = Field(default_factory=list, max_length=4)


class StructureRequest(BaseModel):
    session_id: str = Field(max_length=36)
    instruction: str = Field(min_length=1, max_length=8000)
    revision: str = Field(min_length=64, max_length=64)
    operation: Literal["insert", "move", "delete"]
    source: int = Field(ge=0)
    target: int | None = Field(None, ge=0)
    title: str = Field(default="新建幻灯片", max_length=255)


async def lock_project(db, project_id, owner, *, revision=None, check_busy=True):
    # Acquire the SQLite write lock before reading or modifying shared JSON.
    # No transaction remains open during model calls or screenshot capture.
    filters = [Project.project_id == project_id, Project.user_id == owner]
    if check_busy:
        stage, task = _busy(project_id)
        filters.extend([~stage, ~task])
    result = await db.execute(update(Project).where(*filters).values(updated_at=Project.updated_at)
                              .execution_options(synchronize_session=False))
    project = await ProjectAgentService(db).project(project_id, owner, lock=True)
    if result.rowcount != 1:
        raise HTTPException(409, "项目已有任务运行，请稍后再试")
    if revision and revision != _project_revision(project):
        raise HTTPException(409, "课件已更新，请刷新后重试")
    return project


def page_hash(page):
    return compute_slide_html_hash(page.get("html_content") or "")


def ordered_pages(pages):
    if set(pages) != set(range(len(pages))):
        raise HTTPException(409, "页面尚未生成完整，请等待生成结束")
    return [dict(pages[i]) for i in range(len(pages))]


async def deck_context(db, owner, project_id, session_id):
    chat = await get_session(db, owner, project_id, session_id)
    service = ProjectAgentService(db)
    project = await service.project(project_id, owner)
    pages, _ = await service.pages(project)
    last = await db.scalar(select(Batch).where(Batch.session_id == chat.session_id)
                           .order_by(Batch.created_at.desc()).limit(1))
    undo = await db.scalar(select(Batch).where(Batch.session_id == chat.session_id,
                            Batch.version_id.is_not(None), Batch.rolled_back.is_(False))
                            .order_by(Batch.created_at.desc()).limit(1))
    return {"revision": _project_revision(project), "pages": [
        {"index": i, "title": p.get("title", ""), "id": page_key(p, i), "hash": page_hash(p)}
        for i, p in sorted(pages.items())], "batch": last.public() if last else None,
        "undo": undo.public() if undo and undo != last else None}


async def snapshot(db, project, pages, rows, description):
    version = ProjectVersion(project_id=project.project_id, version=project.version or 1,
                             description=description,
                             data={"slides_data": ordered_pages(pages), "outline": project.outline,
                                   "slides_html": project.slides_html,
                                   "edited": {str(i): row.is_user_edited for i, row in rows.items()}})
    db.add(version)
    await db.flush()
    project.version = (project.version or 1) + 1
    project.updated_at = time.time()
    return version.id


def _inspect(pages, indices):
    service = SlideHtmlInspectionService(None)
    problems = {}
    families = {}
    for i in indices:
        source = pages[i].get("html_content") or ""
        report = service._validate_html_completeness(source)
        issues = []
        if not report["is_complete"]:
            issues.append("页面内容不完整或标签未闭合")
        for problem in report.get("issues", []):
            if problem.get("code") == "duplicate_component_content":
                issues.append("组件内容重复：" + problem["summary"][:120])
        soup = BeautifulSoup(source, "html.parser")
        if not soup.get_text(strip=True) and not soup.find(["img", "svg", "canvas", "video"]):
            issues.append("页面没有可见正文或图片")
        match = re.search(r"font-family\s*:\s*([^,;}]+)", source, re.I)
        if match:
            families[i] = match.group(1).strip(" '\"").lower()
        problems[i] = issues[:10]
    if len(families) >= 3:
        family, count = Counter(families.values()).most_common(1)[0]
        if count >= len(families) * .6:
            for i, other in families.items():
                if other != family:
                    problems[i].append("主字体与整套课件不一致")
    return problems


async def _reviewed_issues(db, chat, review_id, pages, indices):
    """Resolve the saved report before taking a snapshot of the current deck."""
    if not review_id:
        raise HTTPException(409, "请先重新体检，再按清单修复")
    report = await db.scalar(select(Batch).where(
        Batch.id == review_id, Batch.session_id == chat.session_id,
        Batch.action == "review", Batch.rolled_back.is_(False)))
    if not report:
        raise HTTPException(404, "本次会话中没有找到这份体检报告")
    if any(s["status"] not in ("done", "failed") for s in report.states.values()):
        raise HTTPException(409, "体检尚未完成，请先继续未处理页")
    findings = {}
    for index in indices:
        state = report.states.get(str(index))
        if not state or not state.get("issues"):
            raise HTTPException(409, f"第 {index + 1} 页没有可修复的体检记录，请重新体检")
        if not _same_page(state, pages.get(index), index):
            raise HTTPException(409, "页面内容或顺序已改变，请重新体检")
        findings[index] = list(state["issues"])
    return findings


async def start_batch(db, owner, project_id, body):
    project = await lock_project(db, project_id, owner, revision=body.revision)
    chat = await get_session(db, owner, project_id, body.session_id)
    pages, rows = await ProjectAgentService(db).pages(project)
    indices = sorted(pages) if chat.scope == "all" and body.action != "repair" else body.indices
    if (chat.scope == "slide" or not indices or len(set(indices)) != len(indices)
            or any(i not in pages for i in indices)):
        raise HTTPException(422, "请选择有效页面")
    if any(not (pages[i].get("html_content") or "").strip() for i in indices):
        raise HTTPException(409, "所选页面尚未完成生成")
    review = _inspect(pages, indices) if body.action == "review" else {}
    if body.action == "repair":
        review = await _reviewed_issues(db, chat, body.review_id, pages, indices)
    version_id = None
    if body.action in ("repair", "edit"):
        version_id = await snapshot(db, project, pages, rows, "AI 批量编辑前自动快照")
    states = {}
    for i in indices:
        page = pages[i]
        states[str(i)] = {"status": "pending", "id": page_key(page, i), "base": page_hash(page),
                          "title": page.get("title", ""), "changed": False,
                          "issues": review.get(i, [text[:500] for text in body.issues.get(str(i), [])[:12]])}
    names = [name[:180] for name in body.attachments]
    batch = Batch(session_id=chat.session_id, action=body.action, instruction=body.instruction,
                  version_id=version_id, states=states, files=BatchAttachments(names=names) if names else None)
    db.add(batch)
    append_message(db, chat, "user", body.instruction, body.attachments)
    await db.commit()
    return batch.public()


async def _owned_batch(db, owner, project_id, batch_id, *, allow_rolled_back=False):
    batch = await db.scalar(select(Batch).join(ChatSession).join(Project, Project.project_id == ChatSession.project_id)
                            .where(Batch.id == batch_id, ChatSession.owner_id == owner,
                                   ChatSession.project_id == project_id, Project.user_id == owner))
    if not batch:
        raise HTTPException(404, "批次不存在")
    if batch.rolled_back and not allow_rolled_back:
        raise HTTPException(409, "此批次已回滚")
    return batch


async def batch_status(db, owner, project_id, batch_id, watch):
    """Read progress without replaying requests or returning the whole slide deck."""
    batch = await _owned_batch(db, owner, project_id, batch_id, allow_rolled_back=True)
    result = batch.public()
    changed = [p for p in result["pages"] if p["index"] in watch and p["changed"]]
    if batch.rolled_back or not changed:
        return result
    service = ProjectAgentService(db)
    pages, _ = await service.pages(await service.project(project_id, owner))
    for output in changed:
        index = output["index"]
        state = batch.states[str(index)]
        if _same_page(state, pages.get(index), index):
            output.update(slide_id=state["id"], html_content=pages[index]["html_content"])
        else:
            output["stale"] = True
    return result


def _same_page(state, page, index):
    return (page and page_key(page, index) == state["id"]
            and page_hash(page) == state.get("after", state["base"]))


LAYOUT = {"overflow": "内容溢出画布或容器", "overlap": "文本组件异常重叠",
          "whitespace": "内容过于集中，画面留白过多", "alignment": "相邻卡片未对齐"}


async def claim_page(db, owner, project_id, batch_id, index, body):
    project = await lock_project(db, project_id, owner)
    batch = await _owned_batch(db, owner, project_id, batch_id)
    chat = await get_session(db, owner, project_id, batch.session_id)
    states = copy.deepcopy(batch.states)
    state = states.get(str(index))
    if not state:
        raise HTTPException(404, "本次未选择该页")
    now = time.time()
    for item in states.values():
        if item["status"] == "running" and now - item["started"] >= PAGE_LEASE_SECONDS:
            item.update(status="failed", message="任务中断，请重试")
    if state["status"] not in ("failed", "pending"):
        raise HTTPException(409, "该页已处理或正在处理中")
    pages, _ = await ProjectAgentService(db).pages(project)
    page = pages.get(index)
    if not _same_page(state, page, index) or state["base"] != compute_slide_html_hash(body.html_content):
        raise HTTPException(409, "页面内容或顺序已改变，请刷新后重新检查")
    if batch.files:
        supplied = [str(image.get("name") or "参考图")[:180] for image in body.images]
        supplied.extend(ref.name for ref in body.references)
        if Counter(supplied) != Counter(batch.files.names):
            raise HTTPException(409, "请重新挂载本次批量操作的原附件，再继续处理")
    await _reserve_page(db, project_id, batch_id, index, now)
    state.update(status="running", started=now, message="")
    if batch.action == "review":
        state["issues"] = list(dict.fromkeys([*state["issues"], *(LAYOUT[code] for code in body.layout)]))
    batch.states = states
    history = await get_history(db, chat, limit=12)
    info = {"title": project.title, "topic": project.topic, "scenario": project.scenario,
            "page_count": len(pages), "deck_titles": [p.get("title") for _, p in sorted(pages.items())],
            "layout_findings": state["issues"]}
    request = SlideEditAgentRequest(projectId=project_id, slideIndex=index + 1,
        slideContent=page["html_content"], slideTitle=page.get("title"), slideScreenshot=body.screenshot,
        images=body.images, references=body.references, visionEnabled=True, projectInfo=info,
        userRequest=batch.instruction, conversation_id=f"{chat.session_id}-{index}",
        chatHistory=history[:-1] if history and history[-1]["role"] == "user" else history)
    await db.commit()
    return request, now


def _write_page(project, rows, index, source, edited):
    if index in rows:
        rows[index].html_content = source
        rows[index].is_user_edited = edited
    legacy = copy.deepcopy(project.slides_data or [])
    if index < len(legacy) and isinstance(legacy[index], dict):
        legacy[index].update(html_content=source, is_user_edited=edited)
        project.slides_data = legacy
    project.slides_html = None
    project.updated_at = time.time()


async def finish_page(db, owner, project_id, batch_id, index, started, *, result=None, error=None):
    project = await lock_project(db, project_id, owner, check_busy=False)
    batch = await _owned_batch(db, owner, project_id, batch_id)
    states = copy.deepcopy(batch.states)
    state = states[str(index)]
    if (state.get("started") != started or state["status"] != "running"
            or time.time() - started >= PAGE_LEASE_SECONDS):
        raise HTTPException(409, "该页任务已过期")
    await db.execute(delete(PageLease).where(
        PageLease.batch_id == batch_id, PageLease.page_index == index, PageLease.started == started))
    pages, rows = await ProjectAgentService(db).pages(project)
    page = pages.get(index)
    if not _same_page(state, page, index):
        error = "页面已更新，已保留最新内容"
    elif not result or result.status not in ("completed", "max_iterations"):
        error = error or "编辑未完成，请重试"
    if not error and batch.version_id:
        await lock_project(db, project_id, owner)
        proposal = result.proposal
        if not proposal or not proposal.changed:
            if batch.action == "repair":
                error = "没有生成有效修改，请重试"
        elif proposal.base_hash != state["base"]:
            error = "草稿与原页不匹配"
        else:
            checked = validate_slide_html(strip_agent_ids(proposal.html_content),
                                          baseline_html=page["html_content"])
            if not checked.valid or not proposal.validation.valid:
                error = "修改未通过页面校验，原页已保留"
            else:
                _write_page(project, rows, index, checked.sanitized_html, True)
                state.update(changed=True, after=compute_slide_html_hash(checked.sanitized_html))
    text = error or readable_summary(result.summary, "已完成")
    if not error and batch.action == "review":
        if text not in ("已完成", "未发现问题", "未发现明显问题", "没有发现问题") and not re.match(
                r"^(?:本页|当前页)?(?:未发现|没有发现|暂无|无明显)", text):
            state["issues"].append(text[:500])
    state.update(status="failed" if error else "done", message=text)
    batch.states = states
    if all(s["status"] in ("done", "failed") for s in states.values()):
        chat = await get_session(db, owner, project_id, batch.session_id)
        lines = [f"第 {int(i) + 1} 页 · " + ("、".join(s["issues"]) if batch.action == "review" and s["issues"]
                                          else s["message"]) for i, s in states.items()]
        append_message(db, chat, "assistant", "\n".join(lines))
    await db.commit()
    output = next(p for p in batch.public()["pages"] if p["index"] == index)
    if state["changed"]:
        output["html_content"] = checked.sanitized_html
    return output


async def rollback_batch(db, owner, project_id, batch_id):
    project = await lock_project(db, project_id, owner)
    batch = await _owned_batch(db, owner, project_id, batch_id)
    if not batch.version_id or any(s["status"] == "running" and time.time() - s["started"] < PAGE_LEASE_SECONDS
                                   for s in batch.states.values()):
        raise HTTPException(409, "该批次未完成或没有快照")
    version = await db.scalar(select(ProjectVersion).where(ProjectVersion.id == batch.version_id,
                                                            ProjectVersion.project_id == project_id))
    if not version:
        raise HTTPException(409, "版本快照不存在")
    pages, rows = await ProjectAgentService(db).pages(project)
    changed = [(int(i), state) for i, state in batch.states.items() if state["changed"]]
    if any(not _same_page(s, pages.get(i), i) for i, s in changed):
        raise HTTPException(409, "批次后已有页面被再次编辑，已取消整批回滚")
    for i, state in changed:
        old = version.data["slides_data"][i]
        edited = version.data["edited"].get(str(i), bool(old.get("is_user_edited")))
        _write_page(project, rows, i, old["html_content"], edited)
    batch.rolled_back = True
    project.version = (project.version or 1) + 1
    chat = await get_session(db, owner, project_id, batch.session_id)
    append_message(db, chat, "assistant", f"已回滚本批修改，共恢复 {len(changed)} 页")
    await db.commit()
    return {"success": True, "restored": len(changed)}


async def structure(db, owner, project_id, body):
    project = await lock_project(db, project_id, owner, revision=body.revision)
    chat = await get_session(db, owner, project_id, body.session_id)
    if chat.scope != "all":
        raise HTTPException(422, "请先切换到全部页面")
    pages, rows = await ProjectAgentService(db).pages(project)
    items = ordered_pages(pages)
    count = len(items)
    op, src, dest = body.operation, body.source, body.target
    if src >= count + (op == "insert") or (op == "move" and (dest is None or dest >= count)):
        raise HTTPException(422, "指定页码超出范围")
    if op == "delete" and count <= 1:
        raise HTTPException(422, "请至少保留一页")
    outline = copy.deepcopy(project.outline or {})
    blocks = outline.get("slides") or []
    if len(blocks) > count:
        raise HTTPException(409, "大纲仍有页面尚未生成，请完成后再调整页序")
    blocks = [dict(blocks[i]) if i < len(blocks) and isinstance(blocks[i], dict)
              else {"title": p.get("title"), "slide_type": p.get("slide_type", "content")}
              for i, p in enumerate(items)]
    order = list(range(count))
    await snapshot(db, project, pages, rows, "AI 调整页序前自动快照")
    if op == "insert":
        title = body.title.strip() or "新建幻灯片"
        key = f"slide-{uuid.uuid4()}"
        source = ('<!doctype html><html lang="zh"><head><meta charset="utf-8"><style>'
                  'body{margin:0;font-family:system-ui,sans-serif;color:#123867}'
                  'main{box-sizing:border-box;padding:96px;width:1280px;height:720px;'
                  'background:linear-gradient(135deg,#fff,#eef6ff);display:grid;align-items:center}'
                  'h1{font-size:60px;overflow-wrap:anywhere}</style></head><body><main>'
                  f'<h1>{html.escape(title)}</h1></main></body></html>')
        block = {"slide_id": key, "title": title, "slide_type": "content", "content_points": []}
        blocks.insert(src, block)
        items.insert(src, {**block, "html_content": source, "is_user_edited": True})
        order.insert(src, None)
        message = f"已新增第 {src + 1} 页「{title}」"
    elif op == "delete":
        items.pop(src)
        blocks.pop(src)
        order.pop(src)
        if src in rows:
            await db.delete(rows[src])
        message = f"已删除第 {src + 1} 页"
    else:
        for collection in (items, blocks, order):
            collection.insert(dest, collection.pop(src))
        message = f"已将第 {src + 1} 页移到第 {dest + 1} 页"
    # Legacy-only projects gain stable IDs while their page-specific chats stay attached.
    for i, (page, old_index) in enumerate(zip(items, order)):
        row = rows.get(old_index)
        key = str(page.get("slide_id") or f"slide-{uuid.uuid4()}")[:100]
        if old_index is not None and not page.get("slide_id"):
            await db.execute(update(ChatSession).where(ChatSession.project_id == project_id,
                ChatSession.owner_id == owner, ChatSession.slide_id == f"index:{old_index}")
                .values(slide_id=key))
        if row is None:
            row = SlideData(project_id=project_id, slide_index=i, slide_id=key,
                            title=page.get("title") or f"第 {i+1} 页",
                            content_type=page.get("slide_type") or page.get("content_type") or "content",
                            html_content=page.get("html_content") or "",
                            slide_metadata=page.get("metadata") or {}, is_user_edited=bool(page.get("is_user_edited")))
            db.add(row)
        row.slide_index = i
        page.update(slide_index=i, page_number=i + 1, slide_id=row.slide_id)
        blocks[i].update(page_number=i + 1, slide_id=row.slide_id)
        if "slide_index" in blocks[i]:
            blocks[i]["slide_index"] = i
    await DatabaseService(db)._remap_page_documents(project_id, op, src, dest)
    outline["slides"] = blocks
    for field in ("total_pages", "page_count", "total_slides"):
        if field in outline:
            outline[field] = len(blocks)
    project.outline, project.slides_data, project.slides_html = outline, items, None
    append_message(db, chat, "user", body.instruction)
    append_message(db, chat, "assistant", message)
    await db.commit()
    return {"success": True, "message": message, "pages": items, "outline": outline,
            "current": min(dest if op == "move" else src, len(items) - 1)}
