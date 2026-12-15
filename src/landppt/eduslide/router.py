"""Native textbook workflow, backed by the shared identity, models and project library."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import tempfile
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from pydantic import SecretStr

from ..auth.middleware import get_current_user_required
from ..database.models import User
from ..services.db_config_service import get_db_config_service
from ..web.route_modules.support import _apply_no_store_headers, templates
from .course_builder.catalog import TEMPLATES, VOICES
from .course_builder.figures import collect_figures
from .course_builder.media import compose_video
from .course_builder.presentation import build_ppt, write_lesson_json
from .course_builder.web_generation import plan, speech
from .course_builder.web_mineru import import_mineru, mineru_command
from .course_builder.web_models import CourseUnit, Generation, Provider, SplitOptions
from .course_builder.web_sources import inspect_pdf, split_document
from .mineru_http import check_mineru_health, get_mineru_web_url
from .library import list_figures, read_figure
from .courseware import register_lesson
from .delivery import branded_lesson
from .recovery import failure_message, recoverable_lesson, render_saved_lesson

logger = logging.getLogger(__name__)
router = APIRouter()

_STATIC_DIR = Path(__file__).parent / "course_builder" / "static"
_LOCK = RLock()
_ACTIVE_JOBS: set[Tuple[int, str]] = set()
_PARSING_PROJECTS: set[Tuple[int, str]] = set()
_GEN_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="eduslide-gen")
_PARSE_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="eduslide-mineru")


def _storage_root() -> Path:
    custom = os.getenv("LANDPPT_EDUSLIDE_ROOT", "").strip()
    root = Path(custom) if custom else Path("temp/eduslide")
    resolved = root.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _user_root(user_id: int) -> Path:
    base = _storage_root()
    folder = (base / str(user_id)).resolve()
    if not folder.is_relative_to(base):
        raise HTTPException(400, "无效的工作空间路径")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, value: Any) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _project_path(user_id: int, project_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", project_id):
        raise HTTPException(404, "找不到教材项目")
    path = _user_root(user_id) / project_id
    if (not path.resolve().is_relative_to(_user_root(user_id))
            or not (path / "project.json").is_file()):
        raise HTTPException(404, "找不到教材项目")
    return path


def _job_path(user_id: int, project_id: str, job_id: str) -> Path:
    folder = _project_path(user_id, project_id)
    if not re.fullmatch(r"[a-f0-9]{32}", job_id) or not (folder / job_id / "job.json").is_file():
        raise HTTPException(404, "任务不存在")
    return folder / job_id


def _public_project(value: Dict[str, Any]) -> Dict[str, Any]:
    public = {k: v for k, v in value.items() if k != "pages"}
    if public.get("parse"):
        status = public["parse"].get("status")
        public["parse"] = {"status": status, "message": {
            "queued": "教材已提交，等待解析。", "running": "正在识别版面、文字、公式与插图。",
            "completed": "教材解析完成，原文、章节与插图已就绪。",
            "failed": "深度解析失败，可重新解析或使用已提取的文字。",
            "interrupted": "解析中断，请重新解析。",
        }.get(status, "正在读取教材。")}
    return public


def _configured_provider(provider: Provider, defaults: dict, kind: str, admin: bool) -> Provider:
    """Native forms send only creative choices. Read service credentials on the server."""
    if not admin or "base_url" not in provider.model_fields_set:
        return Provider(protocol=defaults[kind + "_protocol"], base_url=defaults[kind + "_url"],
                        model=defaults[kind + "_model"], api_key=SecretStr(defaults[kind + "_key"]),
                        voice=provider.voice, prompt=provider.prompt)
    if not provider.api_key.get_secret_value() and provider.base_url.rstrip("/") == defaults[kind + "_url"]:
        provider.api_key = SecretStr(defaults[kind + "_key"])
    return provider


async def _resolve_user_model_defaults(user_id: int) -> Dict[str, Any]:
    """Read user's LandPPT LLM & Mimo TTS settings so EduSlide works out of the box."""
    cfg_svc = get_db_config_service()
    all_cfg = await cfg_svc.get_all_config(user_id=user_id)

    default_provider = str(all_cfg.get("default_ai_provider") or "openai").strip().lower()
    if default_provider == "anthropic":
        llm_protocol = "anthropic"
        llm_url = str(all_cfg.get("anthropic_base_url") or "https://api.anthropic.com").strip().rstrip("/")
        llm_model = str(all_cfg.get("anthropic_model") or "claude-haiku-4-5-20251001").strip()
        llm_key = str(all_cfg.get("anthropic_api_key") or os.getenv("COURSE_LLM_KEY", "")).strip()
    else:
        llm_protocol = "openai"
        llm_url = str(all_cfg.get("openai_base_url") or os.getenv("COURSE_LLM_URL", "https://api.openai.com/v1")).strip().rstrip("/")
        llm_model = str(all_cfg.get("openai_model") or os.getenv("COURSE_LLM_MODEL", "gpt-4.1")).strip()
        llm_key = str(all_cfg.get("openai_api_key") or os.getenv("COURSE_LLM_KEY", "")).strip()

    mimo_url = str(all_cfg.get("mimo_base_url") or "https://api.xiaomimimo.com/v1").strip().rstrip("/")
    mimo_model = str(all_cfg.get("mimo_tts_model") or "mimo-v2.5-tts").strip()
    mimo_key = str(all_cfg.get("mimo_api_key") or os.getenv("MIMO_API_KEY", "")).strip()

    return {
        "llm_protocol": llm_protocol,
        "llm_url": llm_url,
        "llm_model": llm_model,
        "llm_key": llm_key,
        "tts_protocol": "mimo",
        "tts_url": mimo_url,
        "tts_model": mimo_model,
        "tts_key": mimo_key,
    }


# ------------------------------------------------------------------
# LandPPT Shell Page & Embedded EduSlide App Assets
# ------------------------------------------------------------------


@router.get("/eduslide/jobs", response_class=HTMLResponse)
@router.get("/eduslide", response_class=HTMLResponse)
async def eduslide_shell_page(
    request: Request,
    user: User = Depends(get_current_user_required),
):
    jobs = request.url.path.endswith("/jobs")
    if not jobs and request.query_params.get("job"):
        return RedirectResponse("/eduslide/jobs?" + request.url.query, status_code=307)
    response = templates.TemplateResponse(
        request,
        "pages/eduslide/index.html",
        {"user": user, "jobs_page": jobs},
    )
    return _apply_no_store_headers(response)


@router.get("/eduslide/app")
async def eduslide_embedded_app(request: Request, user: User = Depends(get_current_user_required)):
    """Legacy bookmarks now enter the same product page."""
    return RedirectResponse("/eduslide" + ("?" + request.url.query if request.url.query else ""), status_code=307)

@router.get("/eduslide/static/{asset_path:path}")
async def eduslide_static_asset(
    asset_path: str,
    user: User = Depends(get_current_user_required),
):
    cleaned = asset_path.replace("\\", "/").lstrip("/")
    if not cleaned or ".." in Path(cleaned).parts:
        raise HTTPException(404, "资源不存在")
    target = (_STATIC_DIR / cleaned).resolve()
    if not target.is_relative_to(_STATIC_DIR.resolve()) or not target.is_file():
        raise HTTPException(404, "资源不存在")

    if cleaned == "app.js":
        # Rewrite standalone /api/ and /static/ endpoints cleanly to LandPPT's /api/eduslide/ prefix
        js = target.read_text(encoding="utf-8")
        js = js.replace("'/api/", "'/api/eduslide/")
        js = js.replace("`/api/", "`/api/eduslide/")
        js = js.replace("'/static/", "'/eduslide/static/")
        js = js.replace('"/static/', '"/eduslide/static/')
        js = js.replace("`/static/", "`/eduslide/static/")
        return Response(
            content=js,
            media_type="application/javascript; charset=utf-8",
            headers={"Cache-Control": "no-store"},
        )

    return FileResponse(str(target))


# ------------------------------------------------------------------
# Status, Config & Voice Preview APIs
# ------------------------------------------------------------------


@router.get("/api/eduslide/status")
async def eduslide_status(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    defaults = await _resolve_user_model_defaults(user.id)
    mineru_health = await asyncio.to_thread(check_mineru_health)
    if not user.is_admin:
        return {"success": True, "mineru": {key: bool(mineru_health.get(key)) for key in ("configured", "reachable")},
                "llm": {"configured": bool(defaults["llm_key"])}, "tts": {"configured": bool(defaults["tts_key"])}}
    return {
        "success": True,
        "mineru": mineru_health,
        "llm": {
            "configured": bool(defaults["llm_key"]),
            "protocol": defaults["llm_protocol"],
            "model": defaults["llm_model"],
            "base_url": defaults["llm_url"],
        },
        "tts": {
            "configured": bool(defaults["tts_key"]),
            "protocol": defaults["tts_protocol"],
            "model": defaults["tts_model"],
        },
    }


@router.get("/api/eduslide/config")
async def eduslide_config(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    defaults = await _resolve_user_model_defaults(user.id)
    if not user.is_admin:
        return {"llm_key_saved": bool(defaults["llm_key"]), "tts_key_saved": bool(defaults["tts_key"])}
    return {
        "llm_url": defaults["llm_url"],
        "llm_model": defaults["llm_model"],
        "llm_protocol": defaults["llm_protocol"],
        "llm_key_saved": bool(defaults["llm_key"]),
        "tts_url": defaults["tts_url"],
        "tts_model": defaults["tts_model"],
        "tts_key_saved": bool(defaults["tts_key"]),
        "mineru_url": get_mineru_web_url(),
    }


@router.get("/api/eduslide/creation-options")
async def eduslide_creation_options(user: User = Depends(get_current_user_required)):
    return {"templates": TEMPLATES, "voices": VOICES}


@router.post("/api/eduslide/voice-preview")
async def eduslide_voice_preview(
    provider: Provider,
    user: User = Depends(get_current_user_required),
):
    if provider.protocol not in ("mimo", "openai"):
        raise HTTPException(400, "请选择 Mimo 或 OpenAI 语音协议")
    defaults = await _resolve_user_model_defaults(user.id)
    provider = _configured_provider(provider, defaults, "tts", user.is_admin)
    if not provider.api_key.get_secret_value():
        raise HTTPException(400, "配音服务还未启用，请联系管理员。")

    def _run_preview() -> bytes:
        with tempfile.TemporaryDirectory(prefix="eduslide-voice-") as directory:
            output = Path(directory) / "preview.wav"
            speech(
                "一个好的解释，不只是给出答案，还要说明为什么。接下来，我们用教材中的例子把这个问题讲清楚。",
                output,
                provider,
            )
            return output.read_bytes()

    try:
        audio_bytes = await asyncio.to_thread(_run_preview)
        return Response(audio_bytes, media_type="audio/wav", headers={"Cache-Control": "no-store"})
    except Exception:
        raise HTTPException(502, "试听失败，请更换音色或稍后重试。")


# ------------------------------------------------------------------
# Projects, MinerU Parse, Syllabus Split & Units
# ------------------------------------------------------------------


@router.get("/api/eduslide/projects")
async def eduslide_list_projects(
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    root = _user_root(user.id)
    result = []
    with _LOCK:
        for path in root.glob("*/project.json"):
            try:
                value = _read_json(path)
                result.append({k: value[k] for k in ("id", "name", "page_count", "created")})
            except (OSError, ValueError, KeyError):
                continue
    return sorted(result, key=lambda p: p["created"], reverse=True)


@router.post("/api/eduslide/projects")
async def eduslide_upload_project(
    file: UploadFile = File(...),
    parser: str = Form("mineru"),
    user: User = Depends(get_current_user_required),
):
    if parser not in ("fast", "mineru"):
        raise HTTPException(400, "解析方式无效")
    if parser == "mineru" and not mineru_command():
        raise HTTPException(400, "深度解析暂未启用，请改用快速提取或联系管理员。")
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "请上传 PDF 教材")

    project_id = uuid.uuid4().hex
    folder = _user_root(user.id) / project_id
    folder.mkdir(parents=True, exist_ok=True)
    pdf_path = folder / "source.pdf"

    try:
        size = 0
        with pdf_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > 150 * 1024 * 1024:
                    raise ValueError("PDF 不能超过 150 MB")
                out.write(chunk)
        doc = await asyncio.to_thread(inspect_pdf, pdf_path)
    except Exception as error:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(
            400,
            str(error) if isinstance(error, ValueError) else "无法解析 PDF，请检查文件是否损坏。",
        ) from None

    value = dict(
        doc,
        id=project_id,
        name=Path(file.filename).name,
        created=datetime.now(timezone.utc).isoformat(),
        units=[],
        jobs=[],
    )
    _save_json(folder / "project.json", value)

    if parser == "mineru":
        _enqueue_parse(user.id, project_id, folder)
        value = _read_json(folder / "project.json")
    return _public_project(value)


@router.get("/api/eduslide/projects/{project_id}")
async def eduslide_get_project(
    project_id: str,
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    key = (user.id, project_id)
    with _LOCK:
        path = _project_path(user.id, project_id) / "project.json"
        value = _read_json(path)
        if value.get("parse", {}).get("status") in ("queued", "running") and key not in _PARSING_PROJECTS:
            value["parse"] = {
                "status": "interrupted",
                "message": "服务重启中断了解析，请点击重新使用 MinerU 解析。",
            }
            _save_json(path, value)
    return _public_project(value)


@router.delete("/api/eduslide/projects/{project_id}")
async def eduslide_delete_project(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    key = (user.id, project_id)
    folder = _project_path(user.id, project_id)
    with _LOCK:
        if key in _PARSING_PROJECTS or key in _ACTIVE_JOBS:
            raise HTTPException(409, "当前教材仍有任务在运行，请等待结束或先取消任务。")
    await asyncio.to_thread(shutil.rmtree, folder, True)
    return {"success": True}


def _enqueue_parse(user_id: int, project_id: str, folder: Path) -> Dict[str, Any]:
    key = (user_id, project_id)
    mineru_url = get_mineru_web_url()
    with _LOCK:
        if key in _PARSING_PROJECTS or key in _ACTIVE_JOBS:
            raise HTTPException(409, "当前教材正在解析或生成，请等待任务结束。")
        value = _read_json(folder / "project.json")
        value["parse"] = {
            "status": "queued",
            "message": f"已提交到 MinerU（{mineru_url or '本地 CLI'}），等待开始解析…",
        }
        _save_json(folder / "project.json", value)
        _PARSING_PROJECTS.add(key)
    _PARSE_POOL.submit(_parse_worker, user_id, project_id, folder)
    return value["parse"]


def _parse_worker(user_id: int, project_id: str, folder: Path) -> None:
    key = (user_id, project_id)
    path = folder / "project.json"
    mineru_url = get_mineru_web_url()
    try:
        with _LOCK:
            value = _read_json(path)
            value["parse"] = {
                "status": "running",
                "message": f"MinerU（{mineru_url or '本地'}）正在执行版面识别、OCR、公式与教材原图提取…",
            }
            _save_json(path, value)
        parsed = import_mineru(folder / "source.pdf", folder, value)
        with _LOCK:
            value = _read_json(path)
            value.update(parsed)
            value["parse"] = {
                "status": "completed",
                "message": "MinerU 解析完成，原文、章节与教材原图已就绪。",
            }
            _save_json(path, value)
    except Exception as error:
        msg = str(error) if isinstance(error, ValueError) else f"MinerU 解析失败：{error}"
        with _LOCK:
            value = _read_json(path)
            value["parse"] = {"status": "failed", "message": msg[:500]}
            _save_json(path, value)
    finally:
        with _LOCK:
            _PARSING_PROJECTS.discard(key)


@router.post("/api/eduslide/projects/{project_id}/parse")
async def eduslide_start_parse(
    project_id: str,
    user: User = Depends(get_current_user_required),
):
    folder = _project_path(user.id, project_id)
    if not mineru_command():
        raise HTTPException(400, "深度解析暂未启用，请联系管理员。")
    return _public_project({"parse": _enqueue_parse(user.id, project_id, folder)})["parse"]


@router.post("/api/eduslide/projects/{project_id}/split")
async def eduslide_split_project(
    project_id: str,
    options: SplitOptions,
    user: User = Depends(get_current_user_required),
):
    key = (user.id, project_id)
    path = _project_path(user.id, project_id) / "project.json"
    with _LOCK:
        value = _read_json(path)
        if key in _PARSING_PROJECTS:
            raise HTTPException(409, "请等待 MinerU 解析完成后再划分课次。")
        try:
            value["units"] = split_document(value, options)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        _save_json(path, value)
    return value["units"]


@router.get("/api/eduslide/projects/{project_id}/page/{number}")
async def eduslide_get_page(
    project_id: str,
    number: int,
    user: User = Depends(get_current_user_required),
):
    value = _read_json(_project_path(user.id, project_id) / "project.json")
    if not 1 <= number <= value["page_count"]:
        raise HTTPException(404, "页码不存在")
    return {"text": value["pages"][number - 1]}


@router.get("/api/eduslide/projects/{project_id}/figures")
async def eduslide_figures(
    project_id: str, response: Response, page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100), q: str = Query("", max_length=160),
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    return await asyncio.to_thread(list_figures, user.id, project_id, page, page_size, q)


@router.get("/api/eduslide/projects/{project_id}/figures/{figure_id}")
async def eduslide_figure(
    project_id: str, figure_id: str, user: User = Depends(get_current_user_required),
):
    path = await asyncio.to_thread(read_figure, user.id, project_id, figure_id)
    return FileResponse(path, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.put("/api/eduslide/projects/{project_id}/units")
async def eduslide_save_units(
    project_id: str,
    units: List[CourseUnit],
    user: User = Depends(get_current_user_required),
):
    path = _project_path(user.id, project_id) / "project.json"
    with _LOCK:
        value = _read_json(path)
        if not 1 <= len(units) <= 300 or any(
            u.start > u.end or u.end > value["page_count"] or u.slide_count == 1 for u in units
        ):
            raise HTTPException(400, "请检查课次数量、起止页码和 PPT 页数（0 或 2–80）。")
        value["units"] = [u.model_dump() for u in units]
        _save_json(path, value)
    return value["units"]


# ------------------------------------------------------------------
# Course Generation Jobs & Artifact Downloads
# ------------------------------------------------------------------


@router.post("/api/eduslide/projects/{project_id}/generate")
async def eduslide_generate(
    project_id: str,
    body: Generation,
    user: User = Depends(get_current_user_required),
):
    folder = _project_path(user.id, project_id)
    if any(u.slide_count == 1 for u in body.units):
        raise HTTPException(400, "PPT 页数应为 0（自适应）或 2–80 页。")

    defaults = await _resolve_user_model_defaults(user.id)
    body.llm = _configured_provider(body.llm, defaults, "llm", user.is_admin and "llm" in body.model_fields_set)
    body.tts = _configured_provider(body.tts, defaults, "tts", user.is_admin and "tts" in body.model_fields_set)

    # Re-validate after injecting SecretStr defaults
    body = Generation.model_validate(body.model_dump())

    if not body.draft and not body.llm.api_key.get_secret_value():
        raise HTTPException(400, "智能编写暂未启用，请勾选本地草稿或联系管理员。")
    if body.video and not body.tts.api_key.get_secret_value():
        raise HTTPException(400, "配音服务暂未启用，请取消配音视频或联系管理员。")
    if body.video and body.tts.protocol == "anthropic":
        raise HTTPException(400, "TTS 请选择 Mimo 或 OpenAI 语音协议")

    key = (user.id, project_id)
    with _LOCK:
        project = _read_json(folder / "project.json")
        if key in _PARSING_PROJECTS:
            raise HTTPException(409, "请等待 MinerU 解析完成后再生成课程。")
        for unit in body.units:
            if unit.start > unit.end or unit.end > project["page_count"]:
                raise HTTPException(400, f"《{unit.title}》页码范围不正确")
            if len("".join(project["pages"][unit.start - 1 : unit.end]).strip()) < 50:
                raise HTTPException(400, f"《{unit.title}》没有足够可提取文字，请先使用 MinerU 解析。")
        if key in _ACTIVE_JOBS:
            raise HTTPException(409, "这个教材还有任务运行中，请等待完成或取消。")

        job_id = uuid.uuid4().hex
        work = folder / job_id
        work.mkdir()
        state = {
            "id": job_id,
            "project_id": project_id,
            "status": "queued",
            "message": "等待生成",
            "done": 0,
            "total": len(body.units),
            "cancel_requested": False,
            "results": [],
            "units": [u.model_dump() for u in body.units],
            "options": {
                "template": body.template,
                "draft": body.draft, "video": body.video,
                "subtitles": body.subtitles,
                "teaching_style": body.teaching_style,
                "voice": body.tts.voice,
                "use_figures": body.use_figures,
            },
        }
        _save_json(work / "job.json", state)
        project["jobs"].append(job_id)
        _save_json(folder / "project.json", project)
        _ACTIVE_JOBS.add(key)

    _GEN_POOL.submit(_generate_worker, user.id, project, body, work, folder)
    return state


def _generate_worker(
    user_id: int,
    project: Dict[str, Any],
    body: Generation,
    work: Path,
    project_folder: Path,
) -> None:
    key = (user_id, project["id"])
    state_path = work / "job.json"

    def update(**fields: Any) -> None:
        with _LOCK:
            state = _read_json(state_path)
            state.update(fields)
            _save_json(state_path, state)

    def progress(msg: str) -> None:
        with _LOCK:
            if _read_json(state_path)["cancel_requested"]:
                raise InterruptedError()
        update(message=msg)

    results = []
    stage, number = "准备教材", 1
    try:
        update(status="running")
        for i, unit in enumerate(body.units):
            stage, number = "准备教材", i + 1
            lesson_dir = work / f"lesson-{i + 1:03}"
            lesson_dir.mkdir()
            progress(f"第 {i + 1} 课：准备教材")
            source = "\n\n".join(
                f"[教材第 {p + 1} 页]\n{project['pages'][p]}" for p in range(unit.start - 1, unit.end)
            )
            figures = (
                collect_figures(project_folder, unit.start, unit.end, lesson_dir / "figures", work)
                if body.use_figures
                else []
            )
            stage = "编写课件"
            lesson = plan(
                unit,
                source,
                body.llm,
                body.draft,
                lambda msg: progress(f"第 {i + 1} 课：{msg}"),
                teaching_style=body.teaching_style,
                figures=figures,
                review=True,
                outline_checkpoint=lambda pages: _save_json(lesson_dir / "outline.json", pages),
            )
            write_lesson_json(lesson, lesson_dir / "lesson.json")
            (lesson_dir / "script.txt").write_text(
                "\n\n".join(f"{s.title}\n{s.narration}" for s in lesson.slides),
                encoding="utf-8",
            )
            stage = "渲染课件"
            progress(f"第 {i + 1} 课：渲染 PPT 与画面")
            images = build_ppt(lesson, lesson_dir / "lesson.pptx", work, lesson_dir / "slides", template=body.template)
            duration = 0.0
            captions = []
            if body.video:
                stage = "合成配音"
                audios = []
                for n, slide in enumerate(lesson.slides):
                    progress(f"第 {i + 1} 课：配音 {n + 1}/{len(lesson.slides)}")
                    audio = lesson_dir / f"audio-{n + 1:03}.wav"
                    cues = [] if body.subtitles else None
                    seconds = speech(
                        slide.narration,
                        audio,
                        body.tts,
                        cues=cues,
                        progress=lambda msg: progress(f"第 {i + 1} 课，第 {n + 1} 页：{msg}"),
                    )
                    if cues is not None:
                        captions.extend(dict(c, start=c["start"] + duration, end=c["end"] + duration) for c in cues)
                    duration += seconds
                    audios.append(audio)
                stage = "合成视频"
                progress(f"第 {i + 1} 课：合成视频")
                compose_video(images, audios, lesson_dir / "lesson.mp4", lesson_dir, cues=captions if body.subtitles else None)

            base = f"/api/eduslide/projects/{project['id']}/jobs/{work.name}/files/{lesson_dir.name}"
            result = {
                "title": unit.title,
                "slides": len(lesson.slides),
                "seconds": round(duration, 1),
                "target_minutes": unit.minutes,
                "pptx": base + "/lesson.pptx",
                "script": base + "/script.txt",
                "plan": base + "/lesson.json",
                "video": base + "/lesson.mp4" if body.video else "",
                "preview": base + "/slides/slide-01.png",
                "draft": body.draft,
                "template": body.template,
                "voice": body.tts.voice,
                "figure_count": sum(bool(s.image) for s in lesson.slides),
                "subtitles": base + "/subtitles.srt" if body.video and body.subtitles else "",
            }
            if duration and unit.minutes and abs(duration / 60 - unit.minutes) > unit.minutes * 0.15:
                result["warning"] = "实际时长偏离目标超过 15%，可调整讲稿要求或 PPT 页数后单课重生成。"
            try:
                result["project_id"] = register_lesson(user_id, project["id"], work, i + 1)
            except Exception as exc:
                # Preserve all generated deliverables even when the catalogue is temporarily unavailable.
                logger.warning("Courseware registration failed (%s)", type(exc).__name__)
                result["registration_error"] = "课件已生成，暂未存入作品库。请稍后重试。"
            results.append(result)
            update(done=i + 1, results=results)

        stage = "打包文件"
        progress("打包课程文件")
        with zipfile.ZipFile(work / "course.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for path in work.glob("lesson-*/**/*"):
                if path.is_file() and (
                    path.name in ("lesson.pptx", "lesson.mp4", "script.txt", "lesson.json", "subtitles.srt", "subtitles.ass")
                    or path.parent.name == "figures"
                ):
                    archive.write(path, path.relative_to(work).as_posix())
        update(
            status="completed",
            message="课程文件已生成",
            archive=f"/api/eduslide/projects/{project['id']}/jobs/{work.name}/files/course.zip",
        )
    except InterruptedError:
        update(status="cancelled", message="已取消，已完成课件仍可下载")
    except Exception as error:
        saved = (work / f"lesson-{number:03}" / "lesson.json").is_file()
        logger.warning("Textbook job %s lesson %d %s failed (%s)", work.name, number, stage, type(error).__name__)
        update(status="failed", failed_lesson=number, failed_stage=stage,
               message=failure_message(error, stage, number, saved))
    finally:
        with _LOCK:
            _ACTIVE_JOBS.discard(key)


@router.get("/api/eduslide/projects/{project_id}/jobs/{job_id}")
async def eduslide_get_job(
    project_id: str,
    job_id: str,
    response: Response,
    user: User = Depends(get_current_user_required),
):
    _apply_no_store_headers(response)
    key = (user.id, project_id)
    path = _job_path(user.id, project_id, job_id) / "job.json"
    with _LOCK:
        value = _read_json(path)
        if value["status"] in ("queued", "running") and key not in _ACTIVE_JOBS:
            value.update(status="interrupted", message="服务重启中断了任务，请重新生成；已完成结果仍可下载。")
            _save_json(path, value)
        value["recoverable_lesson"] = recoverable_lesson(path.parent, value)
        if value["recoverable_lesson"] and not value.get("failed_stage") and value["status"] == "failed":
            # Older jobs recorded no failure stage. Report the known checkpoint only.
            value["message"] = f"第 {value['recoverable_lesson']} 课已写好讲稿，课件尚未完成。"
    return value


@router.post("/api/eduslide/projects/{project_id}/jobs/{job_id}/recover/{number}")
def recover_lesson(project_id: str, job_id: str, number: int, user: User = Depends(get_current_user_required)):
    """Explicitly recover one cached lesson. Never start a model request or replace a completed result."""
    work = _job_path(user.id, project_id, job_id)
    key = (user.id, project_id)
    with _LOCK:
        state = _read_json(work / "job.json")
        if key in _PARSING_PROJECTS or key in _ACTIVE_JOBS or recoverable_lesson(work, state) != number:
            raise HTTPException(409, "当前任务无法恢复此课，请刷新后查看最新记录。")
        _ACTIVE_JOBS.add(key)
    try:
        try:
            result = render_saved_lesson(work, state, number)
        except Exception as exc:
            logger.warning("Textbook recovery %s failed (%s)", job_id, type(exc).__name__)
            raise HTTPException(422, failure_message(exc, "渲染课件", number, True)) from None
        try:
            result["project_id"] = register_lesson(user.id, project_id, work, number)
        except Exception as exc:
            logger.warning("Recovered lesson registration failed (%s)", type(exc).__name__)
            result["registration_error"] = "课件已恢复，请重试存入作品库。"
        with _LOCK:
            state = _read_json(work / "job.json")
            state["results"].append(result)
            remaining = state["total"] - number
            state.update(done=number, status="interrupted" if remaining else "completed",
                         message=f"第 {number} 课已从讲稿恢复。" + (f"还有 {remaining} 课未生成。" if remaining else "全部课件可单独下载。"))
            state.pop("failed_lesson", None)
            state.pop("failed_stage", None)
            _save_json(work / "job.json", state)
        return {"success": True, "done": number}
    finally:
        with _LOCK:
            _ACTIVE_JOBS.discard(key)


@router.post("/api/eduslide/projects/{project_id}/jobs/{job_id}/lessons/{number}/register")
def eduslide_register_lesson(
    project_id: str, job_id: str, number: int, user: User = Depends(get_current_user_required),
):
    """Backfill an old lesson or restore a removed deck without overwriting later edits."""
    work = _job_path(user.id, project_id, job_id)
    path = work / "job.json"
    with _LOCK:
        state = _read_json(path)
        if state["status"] in ("queued", "running"):
            raise HTTPException(409, "请等待课次生成任务结束。")
        if not 1 <= number <= len(state.get("results") or []):
            raise HTTPException(404, "找不到这节课。")
    try:
        pid = register_lesson(user.id, project_id, work, number)
    except Exception as exc:
        logger.warning("Courseware registration retry failed (%s)", type(exc).__name__)
        raise HTTPException(422, "暂时无法保存，请确认这节课的原稿和讲稿完整后重试。") from None
    with _LOCK:
        state = _read_json(path)
        result = state["results"][number - 1]
        result["project_id"] = pid
        result.pop("registration_error", None)
        _save_json(path, state)
    return {"success": True, "project_id": pid}


@router.post("/api/eduslide/projects/{project_id}/jobs/{job_id}/cancel")
async def eduslide_cancel_job(
    project_id: str,
    job_id: str,
    user: User = Depends(get_current_user_required),
):
    path = _job_path(user.id, project_id, job_id) / "job.json"
    with _LOCK:
        value = _read_json(path)
        value["cancel_requested"] = True
        _save_json(path, value)
    return {"message": "将在当前模型请求或渲染步骤完成后取消"}


@router.get("/api/eduslide/projects/{project_id}/jobs/{job_id}/files/{name:path}")
async def eduslide_download_artifact(
    project_id: str,
    job_id: str,
    name: str,
    request: Request,
    user: User = Depends(get_current_user_required),
):
    root = _job_path(user.id, project_id, job_id)
    path = (root / name).resolve()
    allowed = re.fullmatch(
        r"(?:course\.zip|lesson-\d{3}/(?:lesson\.(?:pptx|mp4|json)|script\.txt|subtitles\.(?:srt|ass)|slides/slide-\d+\.png))",
        name,
    )
    if not allowed or not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, "文件不存在")

    if path.suffix in (".zip", ".pptx", ".mp4"):
        state = await asyncio.to_thread(_read_json, root / "job.json")
        delivery = await asyncio.to_thread(branded_lesson, root, name, user.id, state.get("results") or [])
        if isinstance(delivery, Response):
            return delivery
        if isinstance(delivery, Path):
            path = delivery

    byte_range = request.headers.get("range")
    if byte_range and path.suffix == ".mp4":
        size = path.stat().st_size
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", byte_range)
        if not match or not any(match.groups()):
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        first, last = match.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(int(last), size - 1) if first and last else size - 1
        if start >= size or start > end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})

        def _chunks():
            with path.open("rb") as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        return StreamingResponse(
            _chunks(),
            status_code=206,
            media_type="video/mp4",
            headers={
                "Accept-Ranges": "bytes",
                "Content-Range": f"bytes {start}-{end}/{size}",
                "Content-Length": str(end - start + 1),
                "Cache-Control": "private, no-store",
            },
        )

    return FileResponse(
        str(path),
        headers={"Cache-Control": "private, no-store"},
        filename=path.name if path.suffix in (".zip", ".pptx", ".txt", ".json", ".srt", ".ass") else None,
    )
