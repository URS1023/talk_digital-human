"""Stream OpenCode Go results with an explicitly priced fallback policy."""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable
from pathlib import Path
from threading import Lock
from uuid import uuid4

import httpx

from ppt_backend.storage import Problem

GO_PROVIDER = "opencode-go-free"
GO_ENDPOINT = "https://opencode.ai/inference/go"
GO_MODEL = "deepseek-v4.1-flash"
GO_FALLBACK = "subq-savant-1.4-free"
FREE_TEXT_MODELS = {GO_FALLBACK, "muse-ember-1.1-free"}
_PRICE_LOCK = Lock()
_price_cache: tuple[float, set[str]] = (0, set())


def go_key() -> str:
    if key := os.getenv("PPT_MODEL_KEY") or os.getenv("OPENCODE_GO_API_KEY"):
        return key
    profile = os.getenv("PPT_OPENCODE_GO_PROFILE")
    config_root = Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / "opencode"
    for path in (config_root / "opencode.json", config_root / "opencode.jsonc"):
        try:
            config = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        providers = config.get("provider", {})
        if profile:
            configs = [providers.get(profile, {})]
        else:
            configs = [p for p in providers.values() if "deepseek-v4.1-flash" in p.get("models", {})]
            if not configs:
                configs = [providers.get("opencode-go", {})]
        for provider in configs:
            options = provider.get("options", {})
            if options.get("baseURL", "").rstrip("/") != "https://opencode.ai/zen/go/v1":
                continue
            candidate = options.get("apiKey", "")
            if match := re.fullmatch(r"\{env:(\w+)\}", candidate):
                candidate = os.getenv(match[1], "")
            if candidate:
                return candidate
    raise Problem(503, "model_configuration", "找不到现有 OpenCode Go 凭据。")


def verify_free_model(model: str) -> None:
    global _price_cache
    if model not in FREE_TEXT_MODELS:
        raise Problem(503, "model_configuration", "当前 OpenCode Go 配置只支持已确认的免费文本模型。")
    with _PRICE_LOCK:
        when, free = _price_cache
        if time.monotonic() - when >= 300 or not when:
            try:
                response = httpx.get(GO_ENDPOINT + "/v1/models", timeout=12)
                response.raise_for_status()
                catalog = response.json()["data"]
            except (httpx.HTTPError, KeyError, ValueError, TypeError) as error:
                raise Problem(503, "model_catalog", "暂时无法核实 OpenCode Go 模型的免费状态。") from error
            free = set()
            for item in catalog:
                text_cost = item.get("cost", {}).get("text", {})
                if item["id"] in FREE_TEXT_MODELS and all(
                    text_cost.get(channel, {}).get("price") == 0
                    and not text_cost.get(channel, {}).get("overrides") for channel in ("input", "output")
                ) and text_cost.get("input", {}).get("cache", {}).get("read", 0) == 0:
                    free.add(item["id"])
            _price_cache = (time.monotonic(), free)
        if model not in free:
            raise Problem(503, "model_not_free", "OpenCode Go 目录中该模型目前未标记为免费。")


def collect_output(response: httpx.Response, on_text: Callable[[str], None] | None = None) -> str:
    """Read only answer text from Chat Completions and Responses streams."""
    if "text/event-stream" not in response.headers.get("content-type", ""):
        message = json.loads(response.read())
        if "choices" in message:
            choice = message["choices"][0]
            if choice.get("finish_reason") == "length":
                raise Problem(502, "model_truncated", "AI 输出达到了长度限制，请重试。")
            return choice["message"]["content"]
        return "".join(part.get("text", "") for item in message.get("output", [])
                       if item.get("type") == "message" for part in item.get("content", [])
                       if part.get("type") == "output_text")
    chunks = []
    for line in response.iter_lines():
        if not line.startswith("data: "):
            continue
        if line == "data: [DONE]":
            break
        event = json.loads(line[6:])
        choice = next(iter(event.get("choices", [])), {})
        if choice.get("finish_reason") == "length" or event.get("type") == "response.incomplete":
            raise Problem(502, "model_truncated", "AI 输出达到了长度限制，请重试。")
        if event.get("error") or event.get("type") == "response.failed":
            raise Problem(502, "model_failed", "AI 返回了生成错误，请重试。")
        delta = (event.get("delta") if event.get("type") == "response.output_text.delta"
                 else (choice.get("delta") or {}).get("content"))
        if delta:
            chunks.append(delta)
            if on_text:
                on_text(delta)
    return "".join(chunks)


def generate_go(model: str, instructions: str, brief: dict, schema: dict, tokens: int,
                on_text: Callable[[str], None] | None = None) -> str:
    if model != GO_MODEL:
        verify_free_model(model)
    headers = {"Authorization": f"Bearer {go_key()}", "User-Agent": "local-ppt-workspace/1.0",
               "x-opencode-session": uuid4().hex}
    prompt = instructions + "\nReturn one JSON object that satisfies this schema.\n" + json.dumps(schema, ensure_ascii=False)
    request = json.dumps(brief, ensure_ascii=False)
    if model == GO_MODEL:
        suffix = "chat/completions"
        payload = {"model": model, "messages": [{"role": "system", "content": prompt},
                                                {"role": "user", "content": request}],
                   "max_tokens": max(tokens, 2000), "thinking": {"type": "disabled"},
                   "response_format": {"type": "json_object"}}
    elif model == "muse-ember-1.1-free":
        suffix = "responses"
        payload = {"model": model, "instructions": prompt, "input": request, "max_output_tokens": max(tokens, 2600)}
    else:
        suffix = "chat/completions"
        payload = {"model": model, "messages": [{"role": "system", "content": instructions},
                                                {"role": "user", "content": request}],
                   "max_tokens": max(tokens, 3200), "reasoning_effort": "low",
                   "response_format": {"type": "json_schema", "json_schema": {
                       "name": "ppt_content", "strict": True, "schema": strict_schema(schema, schema.get("$defs", {})),
                   }}}
    base = "https://opencode.ai/zen/go/v1" if model == GO_MODEL else f"{GO_ENDPOINT}/openai/v1"
    url = f"{base}/{suffix}"
    payload["stream"] = True
    for attempt in range(2):
        try:
            with httpx.stream("POST", url, headers=headers, json=payload, timeout=httpx.Timeout(70, connect=10)) as response:
                if response.status_code == 429:
                    raise Problem(429, "free_model_limit" if model != GO_MODEL else "model_limited",
                                  f"OpenCode Go 的 {model} 暂时达到了请求限制。")
                if response.status_code in (400, 401, 402, 403, 404):
                    raise Problem(503, "model_configuration", f"当前 OpenCode Go 凭据无法调用 {model}。")
                if response.status_code not in {502, 503, 504} or attempt:
                    response.raise_for_status()
                    return collect_output(response, on_text)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            if attempt:
                raise
        time.sleep(1)
    raise Problem(502, "model_failed", "OpenCode Go 未能完成流式生成。")


def strict_schema(node: dict, definitions: dict) -> dict:
    """Translate Pydantic schema references and defaults for strict structured output."""
    if reference := node.get("$ref"):
        return strict_schema(definitions[reference.rsplit("/", 1)[-1]], definitions)
    result = {key: value for key, value in node.items() if key not in {"$defs", "title", "default"}}
    if "properties" in result:
        result["properties"] = {key: strict_schema(value, definitions)
                                for key, value in result["properties"].items()}
        result["required"] = list(result["properties"])
    if "items" in result:
        result["items"] = strict_schema(result["items"], definitions)
    return result
