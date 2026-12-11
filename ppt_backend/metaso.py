"""Search public sources by topic through the Metaso Search API."""

from __future__ import annotations

import os
import re
from html import unescape
from pathlib import Path

import httpx
from pydantic import ValidationError

from ppt_backend.models import WebResult
from ppt_backend.storage import Problem

SEARCH_URL = "https://metaso.cn/api/v1/search"


def metaso_key(directory: Path) -> str:
    configured = os.getenv("PPT_METASO_API_KEY", "").strip()
    if configured:
        return configured
    try:
        return (directory / "metaso-key.txt").read_text(encoding="utf-8-sig").strip()
    except OSError:
        return ""


def _plain(value, limit: int) -> str:
    return " ".join(re.sub(r"<[^>]*>", " ", unescape(str(value or ""))).split())[:limit]


def search_web(topic: str, key: str) -> list[WebResult]:
    if not key:
        raise Problem(503, "research_not_configured", "尚未配置秘塔搜索。")
    try:
        response = httpx.post(
            SEARCH_URL,
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            json={"q": topic[:500], "scope": "webpage", "size": "10", "includeSummary": False,
                  "includeRawContent": False, "conciseSnippet": False},
            timeout=httpx.Timeout(22, connect=6),
        )
        response.raise_for_status()
        pages = response.json()["webpages"]
        if not isinstance(pages, list):
            raise ValueError("Malformed search results")
    except httpx.HTTPStatusError as error:
        code = error.response.status_code
        message = "秘塔搜索凭据不可用。" if code in (401, 403) else "秘塔搜索暂不可用。"
        raise Problem(502, "research_upstream", message) from error
    except (httpx.RequestError, ValueError, KeyError, TypeError) as error:
        raise Problem(502, "research_upstream", "秘塔搜索未返回可用的结果。") from error
    results = {}
    for page in pages[:10]:
        if not isinstance(page, dict):
            continue
        try:
            source = WebResult(title=_plain(page.get("title"), 140), url=page.get("link"),
                               snippet=_plain(page.get("snippet"), 1200), date=_plain(page.get("date"), 32))
        except ValidationError:
            continue
        results.setdefault(source.url, source)
    return list(results.values())
