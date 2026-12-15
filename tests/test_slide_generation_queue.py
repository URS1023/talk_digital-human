"""Queue-based slide generation: keep N pages in flight, refill as each finishes."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import landppt.services.slide.slide_generation_service as generation_module
from landppt.services.slide.slide_generation_service import SlideGenerationService


def _make_service(monkeypatch, titles, generate, *, limit=2, parallel=True, cancelled=None, saved=None):
    import landppt.services.cache_service as cache_module
    import landppt.services.db_project_manager as db_module

    saved = {} if saved is None else saved
    project = SimpleNamespace(
        outline={"slides": [{"title": t} for t in titles]},
        slides_data=[],
        title="Deck",
        confirmed_requirements={"topic": "Deck"},
    )

    async def save(pid, idx, data, **kwargs):
        saved[idx] = dict(data)

    db = SimpleNamespace(
        update_stage_status=AsyncMock(),
        update_project_data=AsyncMock(),
        get_single_slide=AsyncMock(side_effect=lambda pid, idx: saved.get(idx)),
        save_single_slide=AsyncMock(side_effect=save),
    )
    monkeypatch.setattr(db_module, "DatabaseProjectManager", lambda: db)
    monkeypatch.setattr(cache_module, "get_cache_service", AsyncMock(return_value=None))
    monkeypatch.setattr(generation_module, "CANCEL_POLL_SECONDS", 0.01)

    async def check_cancel(*args, **kwargs):
        return bool(cancelled and cancelled())

    owner = SimpleNamespace(
        user_id=None,
        project_manager=SimpleNamespace(get_project=AsyncMock(return_value=project)),
        _get_user_generation_config=AsyncMock(
            return_value={"enable_parallel_generation": parallel, "parallel_slides_count": limit}
        ),
        _load_prompts_md_system_prompt=lambda: "system",
        _is_slides_generation_cancelled=check_cancel,
        _prepare_project_creative_guidance=AsyncMock(),
        _generate_single_slide_html_with_prompts=generate,
        _combine_slides_to_full_html=lambda *args: "combined",
    )
    return SlideGenerationService(owner), saved, db


def _parse(event):
    return json.loads(event.removeprefix("data: "))


@pytest.mark.asyncio
async def test_slow_page_does_not_block_refill_and_concurrency_is_capped(monkeypatch):
    release_first = asyncio.Event()
    active, peak, started = 0, 0, []

    async def generate(slide, requirements, system, page, *args):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        started.append(page)
        try:
            if page == 1:
                await release_first.wait()
            else:
                await asyncio.sleep(0)
            return f"<html>{page}</html>"
        finally:
            active -= 1

    service, saved, _ = _make_service(monkeypatch, list("ABCDE"), generate, limit=2)
    events = []
    async for event in service._generate_slides_streaming_impl("project"):
        events.append(_parse(event))
        finished = [e["slide_data"]["page_number"] for e in events if e["type"] == "slide"]
        # Pages 2..5 all finish while page 1 is still running.
        if finished == [2, 3, 4, 5]:
            release_first.set()

    finished = [e["slide_data"]["page_number"] for e in events if e["type"] == "slide"]
    assert finished == [2, 3, 4, 5, 1]
    assert peak == 2
    assert started == [1, 2, 3, 4, 5]
    assert events[-1]["type"] == "complete" and events[-1]["partial"] is False
    assert set(saved) == {0, 1, 2, 3, 4}


@pytest.mark.asyncio
async def test_sequential_mode_runs_one_page_at_a_time(monkeypatch):
    active, peak = 0, 0

    async def generate(slide, requirements, system, page, *args):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0)
        active -= 1
        return "<html></html>"

    service, saved, _ = _make_service(monkeypatch, list("ABC"), generate, limit=3, parallel=False)
    events = [_parse(e) async for e in service._generate_slides_streaming_impl("project")]
    assert peak == 1
    assert [e["slide_data"]["page_number"] for e in events if e["type"] == "slide"] == [1, 2, 3]


@pytest.mark.asyncio
async def test_stop_request_cancels_in_flight_pages_and_dispatches_no_more(monkeypatch):
    stop = False
    started, cancelled_pages = [], []

    async def generate(slide, requirements, system, page, *args):
        nonlocal stop
        started.append(page)
        if page == 1:
            stop = True
            return "<html>1</html>"
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled_pages.append(page)
            raise
        return "<html></html>"

    service, saved, db = _make_service(
        monkeypatch, list("ABCDE"), generate, limit=3, cancelled=lambda: stop
    )
    events = [_parse(e) async for e in service._generate_slides_streaming_impl("project")]

    assert events[-1]["type"] == "error"
    assert started == [1, 2, 3]
    assert cancelled_pages == [2, 3]
    assert set(saved) == {0}
    statuses = [call.args[2] for call in db.update_stage_status.await_args_list]
    assert statuses[-1] == "cancelled"


@pytest.mark.asyncio
async def test_closing_stream_cancels_in_flight_pages(monkeypatch):
    cancelled_pages = []

    async def generate(slide, requirements, system, page, *args):
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled_pages.append(page)
            raise

    service, _, _ = _make_service(monkeypatch, list("ABCD"), generate, limit=3)
    stream = service._generate_slides_streaming_impl("project")
    progress = 0
    async for event in stream:
        if _parse(event)["type"] == "progress":
            progress += 1
        if progress == 3:
            break
    # Closed while announcing page 3 (before it is dispatched), like a disconnect.
    await asyncio.sleep(0)
    await stream.aclose()
    assert sorted(cancelled_pages) == [1, 2]


@pytest.mark.asyncio
async def test_existing_and_failed_pages_keep_skip_and_retry_rules(monkeypatch):
    saved = {
        0: {"page_number": 1, "html_content": "<html>kept</html>"},
        1: {"page_number": 2, "html_content": "<html>user</html>", "is_user_edited": True},
        2: {"page_number": 3, "html_content": "err", "generation_failed": True},
    }
    calls = []

    async def generate(slide, requirements, system, page, *args):
        calls.append(page)
        if page == 4:
            raise RuntimeError("boom")
        return f"<html>{page}</html>"

    service, saved, _ = _make_service(monkeypatch, list("ABCD"), generate, limit=2, saved=saved)
    events = [_parse(e) async for e in service._generate_slides_streaming_impl("project")]

    assert sorted(calls) == [3, 4]
    skipped = [e["current"] for e in events if e["type"] == "slide_skipped"]
    assert skipped == [1, 2]
    assert "generation_failed" not in saved[2]
    assert saved[3]["generation_failed"] is True
    assert saved[3]["generation_error"] == "boom"
    assert events[-1]["partial"] is True and events[-1]["failed_pages"] == [4]


@pytest.mark.asyncio
async def test_page_timings_are_isolated_and_save_failure_is_not_claimed_as_success(monkeypatch):
    from landppt.services.slide.generation_timing import measure_model_attempt

    async def generate(slide, requirements, system, page, *args):
        for _ in range(2 if page == 2 else 1):
            with measure_model_attempt():
                await asyncio.sleep(.002)
        return "<html>private content</html>"

    service, _, db = _make_service(monkeypatch, ["a", "b", "c"], generate)
    db.save_single_slide = AsyncMock(side_effect=lambda pid, idx, data, **kwargs: idx != 2)
    events = [_parse(e) async for e in service._generate_slides_streaming_impl("project")]
    finish = events[-1]
    assert finish["partial"] and finish["failed_pages"] == [3] and finish["succeeded"] == 2
    timing = finish["timing"]
    assert timing["retries"] == 1
    assert [len(p["attempts_ms"]) for p in timing["pages"]] == [1, 2, 1]
    assert 0 < timing["first_page_ms"] <= timing["generation_total_ms"]
    assert timing["pages"][-1]["failed"]
    assert "private content" not in json.dumps(timing)
    assert db.update_stage_status.await_args_list[-1].args[-1]["timing"] == timing


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", [1, 2, 3])
async def test_initial_design_work_is_bounded_and_cached_before_pages(limit):
    from landppt.services.slide.creative_design_service import CreativeDesignService

    owner = SimpleNamespace(
        user_id=None, get_selected_global_template=AsyncMock(return_value={"html_template": "sample"}),
        _get_user_generation_config=AsyncMock(return_value={
            "enable_parallel_generation": limit > 1, "parallel_slides_count": limit,
            "enable_per_slide_creative_guidance": False,
        }),
    )
    design = CreativeDesignService(owner)
    running = peak = 0

    async def plan(*args, **kwargs):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(.002)
        running -= 1
        return "shared"

    design._get_or_extract_style_genes = plan
    design._get_or_generate_global_constitution = plan
    design._composition_planner.get_or_generate = plan
    design._get_or_generate_page_creative_briefs = AsyncMock()
    requirements = {}
    await design._prepare_project_creative_guidance("id", {}, requirements)
    assert peak == limit
    assert requirements["_cached_selected_global_template"]["html_template"] == "sample"
    assert design._get_or_generate_page_creative_briefs.await_args.kwargs["global_constitution"] == "shared"


@pytest.mark.asyncio
async def test_batch_content_limits_concurrency_and_does_not_replay_completed_calls():
    from landppt.services.slide.slide_content_service import SlideContentService

    running, peak, calls = 0, 0, []

    async def content(title, *args):
        nonlocal running, peak
        calls.append(title)
        running += 1
        peak = max(running, peak)
        await asyncio.sleep(.002)
        running -= 1
        if title == "3":
            raise RuntimeError("unavailable")
        return title

    owner = SimpleNamespace(_get_user_generation_config=AsyncMock(return_value={
        "enable_parallel_generation": True, "parallel_slides_count": 2,
    }))
    service = SlideContentService(owner)
    service.generate_slide_content = content
    result = await service.generate_slides_parallel([{"title": str(i)} for i in range(12)], "general", "deck")
    assert peak == 2 and calls == [str(i) for i in range(12)]
    assert result[:3] == ["0", "1", "2"] and result[4:] == [str(i) for i in range(4, 12)]
