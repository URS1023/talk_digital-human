"""Collect structured completions over streaming HTTP without accepting partial output."""

import logging
from typing import Dict, Optional

from .base import AIResponse
from .local_image_resolver import inline_local_image_urls_in_messages

logger = logging.getLogger(__name__)


class IncompleteStreamError(ValueError):
    """Raised when a streamed completion ends without a normal stop reason."""

    def __init__(
        self,
        message: str,
        *,
        finish_reason: Optional[str] = None,
        partial_content: str = "",
        model: str = "",
        usage: Optional[Dict[str, int]] = None,
        transport: str = "",
    ):
        super().__init__(message)
        self.finish_reason = finish_reason
        self.partial_content = partial_content
        self.model = model
        self.usage = dict(usage or {})
        self.transport = transport

# 认证/权限/限流错误换成非流式也不会成功，重发只会浪费时间。
_NO_FALLBACK_STATUS = {401, 403, 429}


def _is_fallback_eligible(exc):
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    return status not in _NO_FALLBACK_STATUS


def is_transport_interruption(error: Exception) -> bool:
    """Only classify lost upstream transport, never application or tool errors."""
    import httpx
    from openai import APIConnectionError

    if not _is_fallback_eligible(error):
        return False
    return isinstance(error, (ConnectionError, TimeoutError, httpx.TransportError, APIConnectionError))


def _has_native_stream(provider):
    from .base import AIProvider

    impl = getattr(type(provider), "stream_chat_completion", None)
    return impl is not None and impl is not AIProvider.stream_chat_completion


async def complete_with_stream_fallback(provider, messages, **kwargs):
    """Prefer streaming for long outputs so idle-timeout gateways keep the connection.

    Falls back to one non-streaming request only when the stream failed before
    any data arrived (e.g. the gateway rejects SSE). Once data has arrived the
    error is raised as-is, so callers' own retry logic handles mid-stream cuts.
    """
    if kwargs.get("tools"):
        kwargs.pop("on_chunk", None)
        kwargs.pop("on_first_packet", None)
        return await provider.chat_completion(messages=messages, **kwargs)
    # 没有真流式实现的 provider（基类默认实现内部就是 chat_completion），
    # 失败后再回退只会重复同一个请求。
    if not _has_native_stream(provider):
        return await provider.collect_streamed_chat_completion(messages=messages, **kwargs)

    user_on_chunk = kwargs.pop("on_chunk", None)
    user_on_first_packet = kwargs.pop("on_first_packet", None)
    received = False

    def mark_first_packet():
        nonlocal received
        received = True
        if user_on_first_packet is not None:
            user_on_first_packet()

    async def forward_chunk(text):
        nonlocal received
        received = True
        if user_on_chunk is not None:
            await user_on_chunk(text)

    try:
        return await provider.collect_streamed_chat_completion(
            messages=messages,
            on_chunk=forward_chunk,
            on_first_packet=mark_first_packet,
            **kwargs,
        )
    except Exception as exc:
        if received or not _is_fallback_eligible(exc):
            raise
        logger.warning(
            "Streaming completion failed before first packet (%s: %s); retrying without streaming",
            type(exc).__name__, exc,
        )
        return await provider.chat_completion(messages=messages, **kwargs)


async def collect_openai_completion(provider, messages, **kwargs):
    if not provider.client:
        raise RuntimeError("OpenAI client not available")
    on_chunk = kwargs.pop("on_chunk", None)
    on_first_packet = kwargs.pop("on_first_packet", None)
    config = provider._merge_config(**kwargs)
    if config.get("tools"):
        raise ValueError("Structured streaming completion does not support tool calls")

    messages = await inline_local_image_urls_in_messages(messages)

    if provider._should_use_responses_api(config):
        request = provider._build_responses_request(
            config, [provider._convert_message_to_responses_input(m) for m in messages]
        )
        async with provider.client.responses.stream(**request) as stream:
            if on_chunk is not None or on_first_packet is not None:

                async def text_chunks():
                    nonlocal on_first_packet
                    async for event in stream:
                        if on_first_packet is not None:
                            on_first_packet()
                            on_first_packet = None
                        if event.type == "response.output_text.delta":
                            yield event.delta

                async for text in provider._filter_think_chunks(text_chunks()):
                    if on_chunk is not None:
                        await on_chunk(text)
            response = await stream.get_final_response()
        content = response.output_text or ""
        model = getattr(response, "model", None) or config.get("model") or provider.model
        raw_usage = getattr(response, "usage", None)
        usage = (
            provider._extract_usage(
                raw_usage,
                prompt_key="input_tokens",
                completion_key="output_tokens",
                total_key="total_tokens",
            )
            if raw_usage is not None
            else {}
        )
        if response.status != "completed":
            incomplete_reason = getattr(
                getattr(response, "incomplete_details", None), "reason", None
            )
            normalized_reason = (
                "length"
                if incomplete_reason == "max_output_tokens"
                else (incomplete_reason or response.status)
            )
            partial_content = provider._filter_think_content(content)
            logger.warning(
                "Streamed responses completion incomplete model=%s status=%s finish_reason=%s partial_len=%d usage=%s",
                model,
                response.status,
                normalized_reason,
                len(partial_content),
                usage,
            )
            raise IncompleteStreamError(
                f"模型流式响应未完成：{response.status}",
                finish_reason=normalized_reason,
                partial_content=partial_content,
                model=model,
                usage=usage,
                transport="responses",
            )
        transport = "responses"
    else:
        request = provider._build_chat_completions_request(
            config,
            [provider._convert_message_to_openai(m) for m in messages],
            stream=True,
        )
        request["stream_options"] = {"include_usage": True}
        stream = await provider.client.chat.completions.create(**request)
        parts, usage, finish_reason = [], {}, None
        model = config.get("model") or provider.model

        async def text_chunks():
            nonlocal model, usage, finish_reason, on_first_packet
            async for chunk in stream:
                if on_first_packet is not None:
                    on_first_packet()
                    on_first_packet = None
                model = getattr(chunk, "model", None) or model
                raw_usage = getattr(chunk, "usage", None)
                if raw_usage is not None:
                    usage = provider._extract_usage(
                        raw_usage,
                        prompt_key="prompt_tokens",
                        completion_key="completion_tokens",
                        total_key="total_tokens",
                    )
                for choice in chunk.choices:
                    if choice.index != 0:
                        continue
                    if choice.delta.content:
                        parts.append(choice.delta.content)
                        yield choice.delta.content
                    if choice.finish_reason is not None:
                        finish_reason = choice.finish_reason

        # close() runs on success, provider errors, timeout and task cancellation.
        try:
            async for text in provider._filter_think_chunks(text_chunks()):
                if on_chunk is not None:
                    await on_chunk(text)
            if finish_reason != "stop":
                partial_content = provider._filter_think_content("".join(parts))
                logger.warning(
                    "Streamed chat completion incomplete model=%s finish_reason=%s partial_len=%d usage=%s",
                    model,
                    finish_reason,
                    len(partial_content),
                    usage,
                )
                raise IncompleteStreamError(
                    f"模型流式响应未完整结束：{finish_reason or '连接提前关闭'}",
                    finish_reason=finish_reason,
                    partial_content=partial_content,
                    model=model,
                    usage=usage,
                    transport="chat_completions",
                )
        finally:
            await stream.close()
        content = "".join(parts)
        transport = "chat_completions"

    content = provider._filter_think_content(content)
    if not content.strip():
        raise ValueError("模型流式响应为空")
    return AIResponse(
        content=content,
        model=model,
        usage=usage,
        finish_reason="stop",
        metadata={
            "provider": "openai",
            "transport": transport,
            "streamed": True,
            "usage_available": bool(usage),
        },
    )
