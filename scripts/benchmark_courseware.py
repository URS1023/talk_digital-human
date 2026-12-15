"""Offline 12-page benchmark. Exercises the real dispatcher, HTML checks, retry and SQLite writes.

The model and creative planning calls have fixed delays. Results compare queue behavior only.
Run from the repository root with the project's Python interpreter.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
TITLES = ("观察云朵", "水的形态", "阳光与蒸发", "空气里的水", "冷却与凝结", "云的形成",
          "降水的条件", "地表径流", "地下水", "植物蒸腾", "水循环实验", "学习回顾")


async def run_once(limit, delay, folder):
    from landppt.api.models import PPTGenerationRequest
    from landppt.ai.providers import strip_think_content
    from landppt.services.db_project_manager import DatabaseProjectManager
    from landppt.services.slide.creative_design_service import CreativeDesignService
    from landppt.services.slide.generation_timing import elapsed_ms
    from landppt.services.slide.slide_generation_service import SlideGenerationService
    from landppt.services.slide.slide_html_service import SlideHtmlService

    manager = DatabaseProjectManager()
    start = time.perf_counter()
    project = await manager.create_project(PPTGenerationRequest(scenario="general", topic="自然界的水循环"), user_id=1)
    pid = project.project_id
    outline = {"title": project.title, "slides": [{"title": title} for title in TITLES]}
    if not await manager.update_project_data(pid, {"outline": outline, "confirmed_requirements": {"topic": project.topic}}):
        raise RuntimeError("临时大纲未写入")
    outline_ms = elapsed_ms(start)
    calls = [0] * len(TITLES)
    active = peak = 0

    async def response(role, prompt, **kwargs):
        nonlocal active, peak
        i = int(prompt.split()[0]) - 1
        calls[i] += 1
        active += 1
        peak = max(peak, active)
        try:
            await asyncio.sleep(delay / 1000)
            if i == 5 and calls[i] == 1:
                raise ConnectionResetError("controlled retry")
            return SimpleNamespace(content=(
                '<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8"><title>水循环</title></head>'
                f'<body><h1>{TITLES[i]}</h1><p>课程第 {i + 1} 页</p></body></html>'
            ))
        finally:
            active -= 1

    async def fixed_plan(*args, **kwargs):
        await asyncio.sleep(delay / 1000)
        return "统一的课程视觉设计"

    owner = SimpleNamespace(
        project_manager=manager, user_id=None,
        _get_user_generation_config=AsyncMock(return_value={
            "enable_parallel_generation": limit > 1, "parallel_slides_count": limit,
            "enable_per_slide_creative_guidance": False,
        }),
        get_selected_global_template=AsyncMock(return_value={"html_template": "<html><body>固定母版</body></html>"}),
        _text_completion_for_role=response, _strip_think_tags=strip_think_content,
        _inject_anti_overflow_css=lambda html: html,
        _apply_auto_layout_repair=AsyncMock(side_effect=lambda html, *_: html),
        _is_slides_generation_cancelled=AsyncMock(return_value=False),
        _load_prompts_md_system_prompt=lambda: "本地测试",
    )
    creative = CreativeDesignService(owner)
    creative._get_or_extract_style_genes = fixed_plan
    creative._get_or_generate_global_constitution = fixed_plan
    creative._composition_planner.get_or_generate = fixed_plan
    creative._get_or_generate_page_creative_briefs = AsyncMock(return_value={})
    owner._prepare_project_creative_guidance = creative._prepare_project_creative_guidance
    renderer = SlideHtmlService(owner)

    async def generate(slide, requirements, system, page, total, *_):
        return await renderer._generate_html_with_retry(f"{page} {slide['title']}", system, slide, page, total)

    owner._generate_single_slide_html_with_prompts = generate
    owner._combine_slides_to_full_html = lambda *args: renderer._document_service._combine_slides_to_full_html(
        *args, persist_files=False,
    )
    workflow = SlideGenerationService(owner)
    started = time.perf_counter()
    with patch("landppt.services.cache_service.get_cache_service", AsyncMock(return_value=None)):
        events = [json.loads(event.removeprefix("data: ")) async for event in workflow._generate_slides_streaming_impl(pid)]
    total_ms = elapsed_ms(started)
    last = events[-1]
    if last.get("type") != "complete" or last["partial"]:
        raise RuntimeError("生成未完整结束 " + str(last.get("message", "")))
    timing = last["timing"]
    rows = await manager.list_slides(pid, user_id=1)
    if [r["title"] for r in rows] != list(TITLES) or calls != [2 if i == 5 else 1 for i in range(12)]:
        raise RuntimeError("页序、页数或重试次数不符")
    if peak > limit or timing["retries"] != 1:
        raise RuntimeError("并发或重试统计不符")
    export = time.perf_counter()
    path = folder / "sample.html"
    path.write_text(owner._combine_slides_to_full_html(rows, project.title), encoding="utf-8")
    if path.read_text(encoding="utf-8").count("<iframe ") != 12:
        raise RuntimeError("导出页数不符")
    return {
        "user_wait_ms": 0, "fixed_outline_write_ms": outline_ms, "dispatch_and_persist_ms": total_ms,
        "html_export_ms": elapsed_ms(export), "peak_page_calls": peak, "attempts": sum(calls), **timing,
    }


async def benchmark(args, folder):
    from landppt.database.database import SessionLocal, async_engine, engine
    from landppt.database.models import Base, User

    if Path(engine.url.database).resolve() != (folder / "isolated.db").resolve():
        raise RuntimeError("测试库与预期不符，已停止")
    try:
        Base.metadata.create_all(engine)
        with SessionLocal.begin() as db:
            db.add(User(id=1, username="offline-sample", password_hash="disabled"))
        samples = {1: [], args.parallel: []}
        for turn in range(args.repeat):
            for limit in (list(samples) if turn % 2 == 0 else reversed(samples)):
                samples[limit].append(await run_once(limit, args.delay_ms, folder))
        def summarize(items):
            fields = ["fixed_outline_write_ms", "design_ms", "first_page_ms", "dispatch_and_persist_ms",
                      "merge_ms", "html_export_ms", "peak_page_calls", "attempts", "retries"]
            return {key: round(statistics.median(s[key] for s in items), 2) for key in fields}

        return {"mode": "offline fixed-latency model and plans, real HTML checks, SQLite and HTML export",
                "pages": 12, "delay_ms": args.delay_ms, "repeat": args.repeat,
                "median": {n: summarize(items) for n, items in samples.items()}, "runs": samples}
    finally:
        await async_engine.dispose()
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delay-ms", type=int, default=120)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--parallel", type=int, default=3)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.repeat < 1 or args.delay_ms < 0 or not 2 <= args.parallel <= 12:
        parser.error("需要至少一轮、非负延时，且并发在 2 到 12 之间")
    logging.disable(logging.CRITICAL)
    with tempfile.TemporaryDirectory(prefix="landppt-benchmark-") as tmp:
        folder = Path(tmp).resolve()
        # Set before importing the application. Never read or migrate a user's project database.
        os.environ["DATABASE_URL"] = "sqlite:///" + (folder / "isolated.db").as_posix()
        os.environ["LANDPPT_BOOTSTRAP_ADMIN_ENABLED"] = "false"
        result = asyncio.run(benchmark(args, folder))
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "runs"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
