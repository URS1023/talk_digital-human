"""Orchestrate lesson planning, rendering, narration, and manifests."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from landppt.eduslide.course_builder.media import compose_video, synthesize
from landppt.eduslide.course_builder.models import Lesson, Slide
from landppt.eduslide.course_builder.planning import fallback_lesson, longcat_lesson
from landppt.eduslide.course_builder.presentation import (
    build_ppt,
    reusable_slide_renders,
    write_lesson_json,
)
from landppt.eduslide.course_builder.sections import lesson_sections, safe_name
from landppt.eduslide.course_builder.sources import parse_pdf


def _load_lesson(path: Path) -> Lesson:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Lesson(
        raw["slug"],
        raw["title"],
        [Slide(**slide) for slide in raw["slides"]],
    )


def _write_script(lesson: Lesson, path: Path) -> None:
    path.write_text(
        "\n\n".join(
            f"[{index + 1}] {slide.title}\n{slide.narration}"
            for index, slide in enumerate(lesson.slides)
        ),
        encoding="utf-8",
    )


def run(args: argparse.Namespace) -> None:
    input_path = Path(args.input).resolve()
    if not input_path.is_file():
        raise FileNotFoundError(input_path)
    output = Path(args.output).resolve()
    source = (
        parse_pdf(
            input_path,
            output,
            args.mineru_command,
            args.resume,
        )
        if input_path.suffix.lower() == ".pdf"
        else input_path
    )
    if source.suffix.lower() != ".md":
        raise ValueError("Input must be a MinerU Markdown file or a PDF.")

    text = source.read_text(encoding="utf-8")
    sections = lesson_sections(
        source,
        text,
        args.pages_per_lesson,
        args.max_lessons,
    )
    if not sections:
        raise ValueError("No usable lesson sections were found in the Markdown.")

    longcat_key = os.getenv("LONGCAT_API_KEY")
    mimo_key = os.getenv("MIMO_API_KEY")
    if not args.draft and not longcat_key:
        raise RuntimeError("Set LONGCAT_API_KEY, or use --draft for an offline outline.")
    if args.video and not mimo_key:
        raise RuntimeError("Set MIMO_API_KEY before creating narrated videos.")

    manifest: list[dict[str, str]] = []
    for position, (title, section) in enumerate(sections, 1):
        lesson_dir = output / f"{position:02d}_{safe_name(title, 'lesson')}"
        lesson_dir.mkdir(parents=True, exist_ok=True)
        plan_path = lesson_dir / "lesson.json"
        if args.resume and plan_path.exists():
            lesson = _load_lesson(plan_path)
        else:
            lesson = (
                fallback_lesson(title, section)
                if args.draft
                else longcat_lesson(title, section, longcat_key, args.longcat_model)
            )
            write_lesson_json(lesson, plan_path)

        pptx_path = lesson_dir / "lesson.pptx"
        slides_dir = lesson_dir / "slides"
        slides = (
            reusable_slide_renders(pptx_path, slides_dir, len(lesson.slides))
            if args.resume
            else []
        )
        if not slides:
            slides = build_ppt(lesson, pptx_path, source.parent, slides_dir)
        _write_script(lesson, lesson_dir / "script.txt")

        video_path = lesson_dir / "lesson.mp4"
        if args.video:
            audio_dir = lesson_dir / "audio"
            audio_dir.mkdir(exist_ok=True)
            audios: list[Path] = []
            for index, slide in enumerate(lesson.slides, 1):
                audio = audio_dir / f"{index:03}.wav"
                if not (args.resume and audio.is_file() and audio.stat().st_size > 0):
                    synthesize(
                        slide.narration,
                        audio,
                        mimo_key,
                        args.mimo_model,
                        args.voice,
                        args.voice_prompt,
                    )
                audios.append(audio)
            if not (args.resume and video_path.is_file() and video_path.stat().st_size > 0):
                compose_video(slides, audios, video_path, lesson_dir)

        manifest.append(
            {
                "title": lesson.title,
                "directory": str(lesson_dir),
                "pptx": str(pptx_path),
                "video": str(video_path) if args.video else "",
            }
        )
    output.mkdir(parents=True, exist_ok=True)
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


__all__ = ["run"]
