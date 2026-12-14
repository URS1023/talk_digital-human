"""Tests for inlining local/private LandPPT image URLs for remote multimodal LLMs."""

from __future__ import annotations

import base64
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from openai import AsyncOpenAI
from PIL import Image

from landppt.ai.base import AIMessage, ImageContent, MessageRole, TextContent
from landppt.ai.local_image_resolver import (
    extract_local_image_ref,
    inline_local_image_urls_in_messages,
)
from landppt.ai.providers import AnthropicProvider, GoogleProvider, OpenAIProvider


def _sample_png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (32, 18), (20, 120, 220)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.parametrize(
    "url,expected",
    [
        (
            "http://127.0.0.1:8000/api/image/view/u1_abc123?width=1454px&height=823px",
            ("view", "u1_abc123"),
        ),
        ("http://localhost:8000/api/image/view/img_1", ("view", "img_1")),
        ("http://[::1]:8000/api/image/thumbnail/img_2", ("thumbnail", "img_2")),
        ("http://192.168.1.50:8000/api/image/view/lan_3", ("view", "lan_3")),
        ("/api/image/view/rel_4?width=100px", ("view", "rel_4")),
        ("https://assets.example.com/api/image/view/public_1", None),
        ("https://cdn.test/photo.png", None),
        ("http://127.0.0.1:8000/other/path.png", None),
        ("data:image/png;base64,AAAA", None),
    ],
)
def test_extract_local_image_ref(url, expected):
    assert extract_local_image_ref(url) == expected


@pytest.mark.asyncio
async def test_inline_local_image_urls_keeps_public_and_inlines_loopback(monkeypatch):
    png = _sample_png_bytes()
    monkeypatch.setattr(
        "landppt.ai.local_image_resolver._load_local_image_bytes",
        AsyncMock(return_value=(png, "image/png")),
    )
    local_url = "http://127.0.0.1:8000/api/image/view/u1_test123?width=1454px&height=823px"
    public_url = "https://assets.test/public.png"
    original = [
        AIMessage(
            role=MessageRole.USER,
            content=[
                TextContent(text="请参考图片"),
                ImageContent(image_url={"url": local_url}),
                ImageContent(image_url={"url": public_url}),
            ],
        )
    ]

    resolved = await inline_local_image_urls_in_messages(original)

    # Caller's original message must remain unmutated.
    assert original[0].content[1].image_url["url"] == local_url
    expected_data_url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    assert resolved[0].content[1].image_url["url"] == expected_data_url
    assert resolved[0].content[2].image_url["url"] == public_url


@pytest.mark.asyncio
async def test_openai_stream_collector_inlines_local_image_before_remote_request(monkeypatch):
    png = _sample_png_bytes()
    monkeypatch.setattr(
        "landppt.ai.local_image_resolver._load_local_image_bytes",
        AsyncMock(return_value=(png, "image/png")),
    )
    requests = []

    async def handle(request):
        requests.append(json.loads(request.content))
        chunk1 = {
            "id": "c1",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "deepseek-v4.1-flash",
            "choices": [{"index": 0, "delta": {"content": "<html></html>"}, "finish_reason": None}],
        }
        chunk2 = {
            "id": "c1",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "deepseek-v4.1-flash",
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        }
        body = f"data: {json.dumps(chunk1)}\n\ndata: {json.dumps(chunk2)}\n\ndata: [DONE]\n\n"
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        async with AsyncOpenAI(
            api_key="test", base_url="https://opencode.ai/zen/go/v1", http_client=client
        ) as sdk:
            with patch("openai.AsyncOpenAI", return_value=sdk):
                provider = OpenAIProvider({"model": "deepseek-v4.1-flash", "use_responses_api": False})
            msg = AIMessage(
                role=MessageRole.USER,
                content=[
                    TextContent(text="分析截图"),
                    ImageContent(
                        image_url={
                            "url": "http://127.0.0.1:8000/api/image/view/u1_ae93218e?width=1454px&height=823px"
                        }
                    ),
                ],
            )
            resp = await provider.collect_streamed_chat_completion([msg])

    assert resp.content == "<html></html>"
    sent_img_url = requests[0]["messages"][0]["content"][1]["image_url"]["url"]
    assert sent_img_url.startswith("data:image/png;base64,")
    assert "127.0.0.1" not in sent_img_url


@pytest.mark.asyncio
async def test_anthropic_and_google_receive_inlined_base64_for_local_images(monkeypatch):
    png = _sample_png_bytes()
    b64 = base64.b64encode(png).decode("ascii")
    monkeypatch.setattr(
        "landppt.ai.local_image_resolver._load_local_image_bytes",
        AsyncMock(return_value=(png, "image/png")),
    )
    msg = AIMessage(
        role=MessageRole.USER,
        content=[
            TextContent(text="看图"),
            ImageContent(image_url={"url": "http://127.0.0.1:8000/api/image/view/u1_local"}),
        ],
    )
    resolved = await inline_local_image_urls_in_messages([msg])

    anthropic = AnthropicProvider({"api_key": "test", "model": "claude-test"})
    converted_anthropic = anthropic._convert_message_to_anthropic(resolved[0])
    assert converted_anthropic["content"][1] == {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/png", "data": b64},
    }

    google = GoogleProvider({"api_key": "test", "model": "gemini-test", "base_url": "https://mirror.test"})
    parts = google._user_message_rest_parts(resolved[0])
    assert any(part.get("inlineData") == {"mimeType": "image/png", "data": b64} for part in parts)
