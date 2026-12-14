"""Environment-backed runtime settings."""

from __future__ import annotations

import os

LONGCAT_BASE_URL = os.getenv("LONGCAT_BASE_URL", "https://api.longcat.chat/anthropic")
MIMO_TTS_URL = os.getenv("MIMO_TTS_URL", "https://api.xiaomimimo.com/v1/chat/completions")
API_ATTEMPTS = max(1, int(os.getenv("COURSE_API_ATTEMPTS", "3")))
RETRY_BASE_SECONDS = max(0.0, float(os.getenv("COURSE_RETRY_BASE_SECONDS", "5")))
LONGCAT_TIMEOUT_SECONDS = max(30, int(os.getenv("LONGCAT_TIMEOUT_SECONDS", "300")))
MIMO_TIMEOUT_SECONDS = max(30, int(os.getenv("MIMO_TIMEOUT_SECONDS", "240")))

__all__ = [
    "API_ATTEMPTS",
    "LONGCAT_BASE_URL",
    "LONGCAT_TIMEOUT_SECONDS",
    "MIMO_TIMEOUT_SECONDS",
    "MIMO_TTS_URL",
    "RETRY_BASE_SECONDS",
]
