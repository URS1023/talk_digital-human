"""Administrator operations for the shared workspace.

Use the existing task store, template catalogue and credit ledger.  Operations do
not require a renderer, GPU, MinerU or the optional queue service to be running.
"""
from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, PositiveInt
from sqlalchemy import func, or_, select, update

from ...auth.middleware import get_current_user_required
from ...core.config import app_config
from ...database.database import AsyncSessionLocal
from ...database.models import (
    AsyncTask,
    CreditTransaction,
    GlobalMasterTemplate,
    Project,
    TemplatePackageVersion,
    User,
)
from ...tasks.registry import get_handler
from ..background_tasks import get_task_manager
from ..task_store import TaskStore

logger = logging.getLogger(__name__)


async def require_admin(response: Response, user: User = Depends(get_current_user_required)):
    if not user.is_admin:
        raise HTTPException(403, "需要管理员权限")
    response.headers["Cache-Control"] = "private, no-store"
    return user


router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)], tags=["admin"])


@router.get("/assets")
@router.get("/operations")
async def management_page(request: Request, user: User = Depends(require_admin)):
    from ...web.admin_routes import _admin_page

    return _admin_page(request, user, "pages/admin/directory.html")


def _safe_error(error: str | None) -> str:
    """Never return task inputs, raw model responses, credentials or signed URLs."""
    text = (error or "任务未返回详细原因").strip().splitlines()[0] if (error or "").strip() else "任务未返回详细原因"
    text = re.sub(r"(?i)https?://\S+", "[已隐藏地址]", text)
    text = re.sub(r"(?i)\b(?:bearer\s+|sk-)[\w.\-]+", "[已隐藏]", text)
    text = re.sub(
        r"""(?i)(api[_-]?key|authorization|password|secret|token|cookie|session)[\w-]*["']?\s*[:=].*$""",
        r"\1=[已隐藏]", text,
    )
    return text[:300]


# Retain the original terminal record for its owner. Only the operator inbox is
# cleared. A conditional UPDATE claims a failed row once, including on SQLite.
def _unhandled():
    return (
        (AsyncTask.status == "failed")
        & or_(AsyncTask.locked_by.is_(None), ~AsyncTask.locked_by.like("ops:%"))
    )


@router.get("/api/operations/health")
async def health():
    from ...workspace_hub.availability import _avatar, _probe, _renderer, _textbook

    async def counts():
        async with AsyncSessionLocal() as session:
            rows = await session.execute(
                select(AsyncTask.status, func.count()).group_by(AsyncTask.status)
            )
            values = dict(rows.all())
            values["unhandled"] = await session.scalar(
                select(func.count()).select_from(AsyncTask).where(_unhandled())
            )
            return values

    renderer, avatar, mineru, queue = await asyncio.gather(
        _probe(_renderer), _probe(_avatar), _probe(_textbook), counts()
    )
    return {
        "success": True,
        "nodes": {"app": "online", "renderer": renderer, "avatar": avatar, "mineru": mineru},
        "queue": queue,
        "mode": app_config.task_execution_mode,
    }


def _handler(task_type: str):
    try:
        return get_handler(task_type)
    except KeyError:
        return None


@router.get("/api/operations/failures")
async def failures():
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(
            select(AsyncTask.id, AsyncTask.task_type, AsyncTask.error, AsyncTask.updated_at,
                   AsyncTask.user_id, AsyncTask.project_id)
            .where(_unhandled()).order_by(AsyncTask.updated_at.desc()).limit(50)
        )).all()
    return {
        "success": True,
        "items": [
            {"id": r.id, "task_type": r.task_type, "error": _safe_error(r.error),
             "updated_at": r.updated_at, "user_id": r.user_id,
             "retryable": bool(r.project_id and r.user_id and _handler(r.task_type))}
            for r in rows
        ],
    }


@router.delete("/api/operations/failures/{task_id}")
async def dismiss_failure(task_id: str, user: User = Depends(require_admin)):
    async with AsyncSessionLocal() as session, session.begin():
        result = await session.execute(
            update(AsyncTask).where(AsyncTask.id == task_id, _unhandled())
            .values(locked_by=f"ops:dismissed:{user.id}", updated_at=AsyncTask.updated_at)
        )
        if not result.rowcount:
            raise HTTPException(409, "任务已处理或不在失败列表中")
    logger.info("Admin %s dismissed failed task %s", user.id, task_id)
    return {"success": True}


@router.post("/api/operations/failures/{task_id}/retry")
async def retry_failure(task_id: str, user: User = Depends(require_admin)):
    from ...tasks.queue import enqueue_task

    new_id = str(uuid.uuid4())
    claim = f"ops:retry:{new_id}"
    async with AsyncSessionLocal() as session, session.begin():
        claimed = await session.execute(
            update(AsyncTask).where(AsyncTask.id == task_id, _unhandled())
            .values(locked_by=claim, updated_at=AsyncTask.updated_at)
        )
        if not claimed.rowcount:
            raise HTTPException(409, "任务已处理或不在失败列表中")
        original = await session.get(AsyncTask, task_id)
        handler = _handler(original.task_type)
        if not handler:
            raise HTTPException(409, "此任务没有可重放的处理器，请在原作品中重新提交")
        owner = await session.scalar(
            select(Project.user_id).join(User, User.id == Project.user_id)
            .where(Project.project_id == original.project_id,
                   Project.user_id == original.user_id, User.is_active.is_(True))
        )
        if not owner:
            raise HTTPException(409, "原作品已移除或所属账号已停用")
        metadata = dict(original.input_data or {})
        metadata.update(user_id=owner, project_id=original.project_id, retry_of=task_id)
        new = AsyncTask(id=new_id, task_type=original.task_type, status="pending",
                        user_id=owner, project_id=original.project_id, input_data=metadata)
        session.add(new)
        await session.flush()
        task = TaskStore._row_to_background_task(new)

    # The new task and its claim are durable before a worker can receive it.
    if str(app_config.task_execution_mode).lower() == "queue":
        try:
            await enqueue_task(new_id, task.task_type)
        except Exception as exc:
            async with AsyncSessionLocal() as session, session.begin():
                await session.execute(
                    update(AsyncTask).where(AsyncTask.id == new_id, AsyncTask.status == "pending")
                    .values(status="failed", error="任务队列离线，请恢复队列后重试")
                )
            raise HTTPException(503, "任务队列离线，已保留新的失败记录，请恢复后重试") from exc
    else:
        manager = get_task_manager()
        manager.tasks[new_id] = task
        manager.running_tasks[new_id] = asyncio.create_task(
            manager.execute_task(new_id, handler, task)
        )
    logger.info("Admin %s retried failed task %s as %s", user.id, task_id, new_id)
    return {"success": True, "task_id": new_id}


class BatchCredits(BaseModel):
    user_ids: list[PositiveInt] = Field(min_length=1, max_length=100)
    amount: int = Field(ge=-100000000, le=100000000, strict=True)
    description: str = Field(min_length=1, max_length=450)


@router.post("/api/operations/credits")
async def adjust_credits(body: BatchCredits, admin: User = Depends(require_admin)):
    if not app_config.enable_credits_system:
        raise HTTPException(409, "积分系统未启用")
    if not body.amount or not body.description.strip():
        raise HTTPException(422, "请填写非零调整数量和原因")
    ids = sorted(set(body.user_ids))
    async with AsyncSessionLocal() as session, session.begin():
        # Guard and increment in one statement; a missing user or insufficient
        # balance rolls back *every* update and its ledger entries.
        result = await session.execute(
            update(User).where(
                User.id.in_(ids), User.credits_balance + body.amount >= 0,
                User.credits_balance + body.amount <= 2147483647,
            ).values(credits_balance=User.credits_balance + body.amount)
        )
        if result.rowcount != len(ids):
            raise HTTPException(409, "用户不存在、余额不足或超出上限，本次未调整任何账户")
        rows = await session.execute(select(User.id, User.credits_balance).where(User.id.in_(ids)))
        for user_id, balance in rows:
            session.add(CreditTransaction(
                user_id=user_id, amount=body.amount, balance_after=balance,
                transaction_type="admin_adjust", reference_id=f"admin:{admin.id}",
                description=f"管理员批量调整: {body.description.strip()}",
            ))
    return {"success": True, "count": len(ids)}


@router.get("/api/operations/templates")
async def system_templates():
    t, v = GlobalMasterTemplate, TemplatePackageVersion
    async with AsyncSessionLocal() as session:
        templates = (await session.execute(
            select(t.id, t.template_kind, t.template_name, t.description, t.is_default, t.is_active,
                   t.style_config["default_package_version_id"].as_integer().label("default_version_id"))
            .where(t.user_id.is_(None)).order_by(t.is_default.desc(), t.id)
        )).all()
        versions = (await session.execute(
            select(v.id, v.template_id, v.version, v.status)
            .join(t, t.id == v.template_id).where(t.user_id.is_(None)).order_by(v.version.desc())
        )).all()
    by_parent = {}
    for version in versions:
        by_parent.setdefault(version.template_id, []).append(dict(version._mapping))
    return {"success": True, "items": [
        {**row._mapping, "versions": by_parent.get(row.id, [])} for row in templates
    ]}


@router.post("/api/operations/templates/builtin")
async def install_builtin(admin: User = Depends(require_admin)):
    from ..template_package.builtin import load_builtin_package

    manifest = await asyncio.to_thread(load_builtin_package)
    async with AsyncSessionLocal() as session, session.begin():
        existing = await session.scalar(
            select(GlobalMasterTemplate.id).where(
                GlobalMasterTemplate.user_id.is_(None),
                GlobalMasterTemplate.created_by == "system:editorial",
            )
        )
        if existing is not None:
            raise HTTPException(409, "内置模板包已在审核列表中")
        template = GlobalMasterTemplate(
            template_name=manifest.name, template_kind="package", description=manifest.description,
            html_template="", created_by="system:editorial", is_active=False,
        )
        session.add(template)
        await session.flush()
        session.add(TemplatePackageVersion(
            template_id=template.id, version=manifest.version, status="draft",
            manifest=manifest.model_dump(mode="json"), content_hash=manifest.content_hash(),
        ))
    logger.info("Admin %s installed built-in package for review", admin.id)
    return {"success": True}


class TemplateDecision(BaseModel):
    action: Literal["approve", "disable", "default"]
    version_id: PositiveInt | None = None


@router.post("/api/operations/templates/{template_id}")
async def review_template(template_id: int, body: TemplateDecision, admin: User = Depends(require_admin)):
    from ..template_package.schemas import TemplatePackage
    from ..template_package.service import validate_package

    t, v = GlobalMasterTemplate, TemplatePackageVersion
    async with AsyncSessionLocal() as session, session.begin():
        # Serialize catalogue changes before checking a version. In SQLite the
        # no-op write acquires the writer lock before the SELECT.
        if body.action == "default":
            await session.execute(
                update(t).where(t.user_id.is_(None)).values(is_default=t.is_default, updated_at=t.updated_at)
            )
        row = await session.scalar(
            select(t).where(t.id == template_id, t.user_id.is_(None)).with_for_update()
        )
        if not row:
            raise HTTPException(404, "系统模板不存在")
        if body.action == "disable":
            row.is_active = row.is_default = False
            if row.template_kind == "package":
                row.style_config = {k: val for k, val in (row.style_config or {}).items()
                                    if k != "default_package_version_id"}
        elif body.action == "default":
            if not row.is_active:
                raise HTTPException(409, "请先审核并启用模板")
            if row.template_kind == "package":
                chosen = await session.scalar(
                    select(v.id).where(v.template_id == row.id, v.id == body.version_id, v.status == "published")
                )
                if not chosen:
                    raise HTTPException(409, "请选择此模板包已发布的版本")
                previous = await session.scalars(select(t).where(
                    t.user_id.is_(None), t.template_kind == "package", t.id != row.id,
                    t.style_config["default_package_version_id"].as_integer().is_not(None),
                ))
                for template in previous:
                    template.style_config = {k: val for k, val in template.style_config.items()
                                             if k != "default_package_version_id"}
                row.style_config = {**(row.style_config or {}), "default_package_version_id": chosen}
            else:
                await session.execute(
                    update(t).where(t.user_id.is_(None), t.is_default.is_(True), t.id != row.id)
                    .values(is_default=False)
                )
                row.is_default = True
        else:
            if row.template_kind == "package":
                version = await session.scalar(
                    select(v).where(v.template_id == row.id, v.id == body.version_id).with_for_update()
                )
                if not version or version.status not in {"draft", "validated", "published"}:
                    raise HTTPException(409, "请选择可审核的模板包版本")
                try:
                    manifest = TemplatePackage.model_validate(version.manifest)
                    report = await asyncio.to_thread(validate_package, manifest)
                except ValueError as exc:
                    raise HTTPException(422, "模板包未通过组件或示例校验，请修正后重试") from exc
                if version.content_hash != report["content_hash"]:
                    raise HTTPException(409, "模板包内容已变化，请刷新后重试")
                version.status = "published"
                version.validation_report = report
            elif not row.html_template.strip():
                raise HTTPException(422, "母版没有可用内容")
            row.is_active = True
    logger.info("Admin %s applied %s to system template %s", admin.id, body.action, template_id)
    return {"success": True}
