"""Regression coverage for optional illustrations and local render recovery."""
import json
from pathlib import Path

import pytest
from pptx import Presentation

from landppt.eduslide.course_builder.models import Lesson, Slide
from landppt.eduslide.course_builder.planning import normalize_slide
from landppt.eduslide.course_builder.presentation import build_ppt, write_lesson_json


def test_missing_optional_figure_in_new_and_previously_saved_plans(tmp_path):
    item = {"layout": "visual", "title": "无图讲解", "bullets": ["要点一", "要点二"], "narration": "讲稿保留"}
    assert normalize_slide(item, 1, 3, set()).layout == "concept"
    assert normalize_slide({**item, "image": "a.png"}, 1, 3, {"a.png"}).layout == "concept"
    plan = Lesson("example", "示例", [Slide("开场", ["内容"], "一"), Slide(**item), Slide("结论", ["回顾"], "三")])
    pptx = tmp_path / "lesson.pptx"
    images = build_ppt(plan, pptx, tmp_path, tmp_path / "slides", "academic")
    saved = Presentation(pptx)
    assert len(images) == len(saved.slides) == 3
    assert "讲稿保留" in saved.slides[1].notes_slide.notes_text_frame.text
    assert "要点二" in "".join(shape.text for shape in saved.slides[1].shapes if shape.has_text_frame)
    plan.slides[1].image = "../outside.png"
    with pytest.raises(ValueError, match="教材配图文件不存在或路径无效"):
        build_ppt(plan, pptx, tmp_path, tmp_path / "slides", "academic")

def test_recovery_is_explicit_local_and_preserves_completed_lessons(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    from importlib import import_module
    routes = import_module("landppt.eduslide.router")
    from landppt.eduslide.recovery import recoverable_lesson, failure_message

    monkeypatch.setenv("LANDPPT_EDUSLIDE_ROOT", str(tmp_path))
    user = SimpleNamespace(id=7)
    book, job = "a" * 32, "b" * 32
    work = tmp_path / "7" / book / job
    lesson = work / "lesson-002"
    lesson.mkdir(parents=True)
    (work.parent / "project.json").write_text("{}")
    state = {"id": job, "project_id": book, "status": "failed", "done": 1, "total": 3,
             "results": [{"project_id": "keep"}], "units": [{"minutes": 5, "title": "课程"}] * 3}
    routes._save_json(work / "job.json", state)
    assert recoverable_lesson(work, state) is None
    write_lesson_json(Lesson("lesson", "测试", [Slide("讲解", ["要点"], "保留讲稿")]), lesson / "lesson.json")
    monkeypatch.setattr(routes, "register_lesson", lambda *a: "restored")
    monkeypatch.setattr(routes, "plan", lambda *a, **kw: pytest.fail("unexpected AI request"))
    assert recoverable_lesson(work, state) == 2
    import asyncio
    from fastapi import Response
    public = asyncio.run(routes.eduslide_get_job(book, job, Response(), user))
    assert "第 2 课已写好讲稿" in public["message"]
    assert json.loads((work / "job.json").read_text(encoding="utf-8")) == state
    assert routes.recover_lesson(book, job, 2, user)["done"] == 2
    after = json.loads((work / "job.json").read_text(encoding="utf-8"))
    assert [row["project_id"] for row in after["results"]] == ["keep", "restored"]
    assert "保留讲稿" in (lesson / "script.txt").read_text(encoding="utf-8")
    assert (lesson / "lesson.pptx").is_file() and after["status"] == "interrupted"
    with pytest.raises(HTTPException) as conflict:
        routes.recover_lesson(book, job, 2, user)
    assert conflict.value.status_code == 409
    with pytest.raises(HTTPException) as missing:
        routes.recover_lesson(book, job, 2, SimpleNamespace(id=8))
    assert missing.value.status_code == 404
    message = failure_message(RuntimeError("private upstream details"), "渲染课件", 3, True)
    assert "第 3 课" in message and "private" not in message and "讲稿已保留" in message
