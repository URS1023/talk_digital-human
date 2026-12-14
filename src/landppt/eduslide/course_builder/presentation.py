"""Render lesson plans as PPTX and slide images."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path

from landppt.eduslide.course_builder.models import Lesson


def artifact_runtime() -> tuple[Path, Path]:
    node_override = os.getenv("ARTIFACT_TOOL_NODE")
    setup_override = os.getenv("ARTIFACT_TOOL_SETUP")
    node = (
        Path(node_override)
        if node_override
        else Path.home()
        / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe"
    )
    if not node.is_file():
        found = shutil.which("node")
        if found:
            node = Path(found)
    if setup_override:
        setup = Path(setup_override)
    else:
        candidates = sorted(
            (Path.home() / ".codex/plugins/cache/openai-primary-runtime/presentations").glob(
                "*/skills/presentations/container_tools/setup_artifact_tool_workspace.mjs"
            )
        )
        setup = candidates[-1] if candidates else Path(__file__).with_name('setup_runtime.mjs')
    if not node.is_file() or not setup.is_file():
        raise RuntimeError(
            "The presentation runtime is unavailable. Run this project from Codex "
            "or set ARTIFACT_TOOL_NODE and ARTIFACT_TOOL_SETUP."
        )
    return node, setup


def build_ppt(
    lesson: Lesson,
    pptx_path: Path,
    source_root: Path,
    slides_dir: Path,
    template: str | None = None,
) -> list[Path]:
    """Create the PPTX and exact video slide renders from one model."""
    if template is not None or os.getenv('COURSE_PPT_RENDERER') == 'portable':
        from landppt.eduslide.course_builder.portable_presentation import build_portable_ppt
        return build_portable_ppt(lesson, pptx_path, source_root, slides_dir, template or 'academic')
    node, setup = artifact_runtime()
    builder = Path(__file__).with_name("presentation_builder.mjs")
    if not builder.is_file():
        raise FileNotFoundError(builder)
    pptx_path.parent.mkdir(parents=True, exist_ok=True)
    slides_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="course-presentation-") as temporary:
        workspace = Path(temporary)
        node_env = os.environ.copy()
        node_env["HOME"] = str(Path.home())
        node_env["USERPROFILE"] = str(Path.home())
        subprocess.run(
            [str(node), str(setup), "--workspace", str(workspace)],
            check=True,
            env=node_env,
        )
        runtime_builder = workspace / builder.name
        shutil.copy2(builder, runtime_builder)
        config_path = workspace / "lesson-input.json"
        config_path.write_text(
            json.dumps(
                {
                    "lesson": asdict(lesson),
                    "imagesRoot": str(source_root.resolve()),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        subprocess.run(
            [
                str(node),
                str(runtime_builder),
                str(config_path),
                str(pptx_path.resolve()),
                str(slides_dir.resolve()),
            ],
            cwd=workspace,
            check=True,
            env=node_env,
        )
    inspect_sidecar = pptx_path.with_name(pptx_path.name + ".inspect.ndjson")
    inspect_sidecar.unlink(missing_ok=True)
    slides = sorted(slides_dir.glob("slide-*.png"))
    if len(slides) != len(lesson.slides):
        raise RuntimeError("Presentation render count does not match the lesson slide count.")
    return slides


def reusable_slide_renders(
    pptx_path: Path,
    slides_dir: Path,
    expected_count: int,
) -> list[Path]:
    """Return complete existing renders, or an empty list when rebuilding."""
    slides = sorted(slides_dir.glob("slide-*.png"))
    if (
        not pptx_path.is_file()
        or pptx_path.stat().st_size == 0
        or len(slides) != expected_count
    ):
        return []
    if any(slide.stat().st_size == 0 for slide in slides):
        return []
    return slides


def write_lesson_json(lesson: Lesson, path: Path) -> None:
    path.write_text(
        json.dumps(asdict(lesson), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


__all__ = [
    "artifact_runtime",
    "build_ppt",
    "reusable_slide_renders",
    "write_lesson_json",
]
