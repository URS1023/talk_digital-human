"""Recover a completed lesson plan locally, without repeating AI or audio requests."""
import json
from pathlib import Path

from .course_builder.models import Lesson, Slide
from .course_builder.presentation import build_ppt


def recoverable_lesson(work: Path, state: dict) -> int | None:
    if state.get("status") not in ("failed", "cancelled", "interrupted"):
        return None
    number = len(state.get("results") or []) + 1
    if number > len(state.get("units") or []) or number != state["done"] + 1:
        return None
    folder = work / f"lesson-{number:03}"
    if (folder / "lesson.json").is_file() and not (folder / "lesson.mp4").exists():
        return number
    return None


def render_saved_lesson(work: Path, state: dict, number: int) -> dict:
    folder = work / f"lesson-{number:03}"
    data = json.loads((folder / "lesson.json").read_text(encoding="utf-8"))
    slides = [Slide(**row) for row in data["slides"]]
    if not slides or len(slides) > 80:
        raise ValueError("没有完整的讲稿")
    lesson = Lesson(data["slug"], data["title"], slides)
    options = state.get("options") or {}
    template = options.get("template", "academic")
    temporary = folder / "recovering.pptx"
    build_ppt(lesson, temporary, work, folder / "slides", template=template)
    temporary.replace(folder / "lesson.pptx")
    (folder / "script.txt").write_text(
        "\n\n".join(f"{s.title}\n{s.narration}" for s in slides), encoding="utf-8"
    )
    base = f"/api/eduslide/projects/{state['project_id']}/jobs/{work.name}/files/{folder.name}"
    return {
        "title": state["units"][number - 1]["title"], "slides": len(slides), "seconds": 0,
        "target_minutes": state["units"][number - 1]["minutes"], "template": template,
        "pptx": base + "/lesson.pptx", "script": base + "/script.txt", "plan": base + "/lesson.json",
        "preview": base + "/slides/slide-01.png", "video": "", "subtitles": "",
        "figure_count": sum(bool(s.image) for s in slides), "draft": options.get("draft", False),
        "warning": "已从原讲稿恢复课件。需要配音或视频时可从这份课件继续制作。",
    }


def failure_message(error: Exception, stage: str, number: int, saved: bool) -> str:
    """Keep raw exceptions, file locations and provider responses out of the UI."""
    reason = {
        "准备教材": "请检查所选页码和原书插图。",
        "编写课件": "请检查模型可用性，或缩小本课页码范围后重试。",
        "渲染课件": "请检查本课插图和页面内容。",
        "合成配音": "请检查音色和配音服务。",
        "合成视频": "请检查媒体服务和可用磁盘空间。",
        "打包文件": "已完成的课件仍可单独下载。",
    }.get(stage, "请稍后重试。")
    if isinstance(error, PermissionError):
        reason = "请关闭正在占用课件文件的程序后重试。"
    elif isinstance(error, OSError) and error.errno == 28:
        reason = "请释放磁盘空间后重试。"
    elif isinstance(error, ValueError) and str(error).startswith("页面文字过密"):
        reason = "页面文字过密，请增加课件页数或减少单页内容。"
    elif isinstance(error, ValueError) and str(error).startswith("教材配图文件"):
        reason = "教材配图不可用，请检查原书插图或取消使用原书插图后重试。"
    elif stage == "编写课件" and isinstance(error, ValueError):
        reason = "模型返回的内容不完整或格式有误，请缩小本课页码范围后重试。"
    return f"第 {number} 课{stage}失败。{reason}" + (" 本课讲稿已保留。" if saved else "")
