"""Owner-scoped editor conversations. Never persist screenshots or model traces."""
from __future__ import annotations

import re
import time
import uuid
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import JSON, Float, ForeignKey, Index, Integer, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from ....database.models import Base
from ...project_agent_service import ProjectAgentService
from .html_safety import compute_slide_html_hash

Scope = Literal["slide", "selected", "all"]


class ChatSession(Base):
    __tablename__ = "slide_ai_chat_sessions"
    __table_args__ = (Index("ix_slide_chat_lookup", "owner_id", "project_id", "scope", "slide_id", "updated_at"),)

    session_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[int] = mapped_column(Integer)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.project_id", ondelete="CASCADE"))
    scope: Mapped[str] = mapped_column(String(12))
    slide_id: Mapped[str] = mapped_column(String(100), default="")
    title: Mapped[str] = mapped_column(String(100), default="新会话")
    slide_html_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time)

    def public(self):
        return {"id": self.session_id, "title": self.title, "scope": self.scope,
                "slide_id": self.slide_id, "updated_at": self.updated_at}


class ChatMessage(Base):
    __tablename__ = "slide_ai_chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("slide_ai_chat_sessions.session_id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    attachments: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)

    def public(self):
        content = readable_summary(self.content) if self.role == "assistant" else self.content
        return {"id": self.id, "role": self.role, "content": content,
                "attachments": self.attachments, "created_at": self.created_at}


class ChatScope(BaseModel):
    scope: Scope = "slide"
    index: int = Field(default=0, ge=0)


def readable_summary(value, fallback="本轮处理已完成"):
    text = re.sub(r"\x60{3}[\s\S]*?(?:\x60{3}|$)", "", str(value or ""))
    # Providers often concatenate tool JSON to Chinese prose without a space.
    text = re.sub(r"(?:<|&lt;)(?:/?[a-z][\w-]*\s*/?(?:>|&gt;)|/?[a-z][\w-]*\s+[a-z_:][\w:.-]*\s*=|/?(?:html|head|body|style|script|main|article|section|div|span|svg|img|table|iframe)\b|!doctype|!--)[\s\S]*", "", text, flags=re.I)
    text = re.sub(r"[{\[]\s*(?:[{\[]|[\"']|\w+\s*:)[\s\S]*", "", text)
    text = re.sub(r"(?i)(?:https?://)?(?:localhost|127\.0\.0\.1)(?::\d+)?/\S+", "", text).strip()
    return text[:8000] or fallback


def page_key(page, index):
    return str(page.get("slide_id") or f"index:{index}")[:100]


async def scope_key(db, owner, project_id, scope, index):
    service = ProjectAgentService(db)
    project = await service.project(project_id, owner)
    if scope != "slide":
        return ""
    pages, _ = await service.pages(project)
    if index not in pages:
        raise HTTPException(404, "页面不存在或尚未生成")
    return page_key(pages[index], index)


async def get_session(db, owner, project_id, session_id):
    await ProjectAgentService(db).project(project_id, owner)
    chat = await db.scalar(select(ChatSession).where(
        ChatSession.session_id == session_id, ChatSession.project_id == project_id,
        ChatSession.owner_id == owner))
    if not chat:
        raise HTTPException(404, "会话不存在")
    return chat


async def get_history(db, chat, *, limit=None):
    query = select(ChatMessage).where(ChatMessage.session_id == chat.session_id)
    if limit:
        result = await db.scalars(query.order_by(ChatMessage.id.desc()).limit(limit))
        return [row.public() for row in reversed(result.all())]
    return [row.public() for row in await db.scalars(query.order_by(ChatMessage.id))]


async def conversation(db, owner, project_id, query, *, create=False, session_id=None):
    key = await scope_key(db, owner, project_id, query.scope, query.index)
    if create:
        chat = ChatSession(project_id=project_id, owner_id=owner, scope=query.scope, slide_id=key)
        db.add(chat)
        await db.commit()
        session_id = chat.session_id
    rows = list(await db.scalars(select(ChatSession).where(
        ChatSession.owner_id == owner, ChatSession.project_id == project_id,
        ChatSession.scope == query.scope, ChatSession.slide_id == key,
    ).order_by(ChatSession.updated_at.desc())))
    active = next((row for row in rows if not session_id or row.session_id == session_id), None)
    if session_id and active is None:
        raise HTTPException(404, "此页面下找不到该会话")
    return {"sessions": [row.public() for row in rows], "active": active.session_id if active else None,
            "messages": await get_history(db, active) if active else []}


def append_message(db, chat, role, content, attachments=()):
    if role == "user" and chat.title == "新会话":
        chat.title = " ".join(content.split())[:36] or chat.title
    chat.updated_at = time.time()
    db.add(ChatMessage(session_id=chat.session_id, role=role, content=content,
                       attachments=[str(name)[:180] for name in attachments][:14]))


async def prepare_turn(db, owner, request, *, write=True):
    chat = await get_session(db, owner, request.projectId, request.sessionId)
    project = await ProjectAgentService(db).project(request.projectId, owner)
    pages, _ = await ProjectAgentService(db).pages(project)
    index = request.slideIndex - 1
    if chat.scope != "slide" or index not in pages or chat.slide_id != page_key(pages[index], index):
        raise HTTPException(409, "会话与当前页面不一致，请刷新后重试")
    saved_hash = compute_slide_html_hash(pages[index].get("html_content") or "")
    if request.savedBaseHash and request.savedBaseHash != saved_hash:
        raise HTTPException(409, "原页已被修改，请刷新后重新编辑")
    request._memory_hit = (chat.slide_html_hash == compute_slide_html_hash(request.slideContent or "")
                           and (request.savedBaseHash or chat.slide_html_hash) == saved_hash)
    request.conversation_id = chat.session_id
    request.chatHistory = await get_history(db, chat, limit=12)
    if write:
        append_message(db, chat, "user", request.userRequest, request.attachment_names)
        await db.commit()


async def complete_turn(db, owner, request, final):
    chat = await get_session(db, owner, request.projectId, request.sessionId)
    done = final.get("status") in ("completed", "max_iterations")
    proposal = final.get("proposal") or {}
    valid = proposal.get("changed") and (proposal.get("validation") or {}).get("valid", True)
    if done:
        html = proposal.get("htmlContent") if valid else request.slideContent
        chat.slide_html_hash = compute_slide_html_hash(html or "")
    text = readable_summary(final.get("summary"), "本轮处理已完成" if done else "本轮未完成，请重试")
    append_message(db, chat, "assistant", text)
    await db.commit()
