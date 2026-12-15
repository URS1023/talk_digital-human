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
