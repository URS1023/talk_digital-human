"""Monotonic timings for a single page generation run. No prompts or model output are retained."""

from __future__ import annotations

import time
from contextlib import contextmanager
from contextvars import ContextVar


def generation_limit(config: dict) -> int:
    if config.get("enable_parallel_generation") in (False, "false", 0):
        return 1
    try:
        return max(1, min(12, int(config.get("parallel_slides_count", 3))))
    except (TypeError, ValueError):
        return 1


def elapsed_ms(start):
    return round(1000 * (time.perf_counter() - start), 2)


_attempts: ContextVar[list | None] = ContextVar("slide_model_attempt_durations", default=None)


@contextmanager
def measure_page():
    calls = []
    token = _attempts.set(calls)
    try:
        yield calls
    finally:
        _attempts.reset(token)


@contextmanager
def measure_model_attempt():
    """Only page rendering attempts are counted. Planning and layout checks are separate."""
    calls = _attempts.get()
    started = time.perf_counter()
    try:
        yield
    finally:
        if calls is not None:
            calls.append(elapsed_ms(started))
