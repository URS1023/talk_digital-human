"""Shared HTTP error handling and retry behavior."""

from __future__ import annotations

import sys
import time
from typing import Any

import requests

from landppt.eduslide.course_builder import config


def api_error(response: requests.Response, service: str) -> None:
    if response.ok:
        return
    message = response.text[:1000]
    try:
        payload = response.json()
        error = payload.get("error", payload)
        if isinstance(error, dict):
            message = str(error.get("message") or error.get("code") or error)
    except (ValueError, AttributeError):
        pass
    raise RuntimeError(f"{service} API returned HTTP {response.status_code}: {message}")


def post_with_retries(service: str, url: str, **kwargs: Any) -> requests.Response:
    """Retry transient API failures without logging bodies or credentials."""
    transient_statuses = {408, 425, 429, 500, 502, 503, 504}
    last_error: requests.RequestException | None = None
    for attempt in range(1, config.API_ATTEMPTS + 1):
        try:
            response = requests.post(url, **kwargs)
        except (requests.Timeout, requests.ConnectionError) as error:
            last_error = error
            if attempt == config.API_ATTEMPTS:
                raise RuntimeError(
                    f"{service} request failed after {config.API_ATTEMPTS} attempts: {error}"
                ) from error
        else:
            if response.status_code not in transient_statuses or attempt == config.API_ATTEMPTS:
                return response
        delay = min(config.RETRY_BASE_SECONDS * (2 ** (attempt - 1)), 30.0)
        print(
            f"{service} request attempt {attempt} failed transiently; retrying in {delay:g}s.",
            file=sys.stderr,
        )
        time.sleep(delay)
    raise RuntimeError(f"{service} request failed") from last_error


__all__ = ["api_error", "post_with_retries"]
