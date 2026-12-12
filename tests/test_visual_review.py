import base64
import json

import httpx
import pytest

from ppt_backend.storage import Problem
from ppt_backend.visual_review import Review, review_page


@pytest.fixture
def vision(monkeypatch):
    monkeypatch.setenv("PPT_VISION_URL", "https://review.invalid/v1/chat/completions")
    monkeypatch.setenv("PPT_VISION_MODEL", "visual-review-test")
    monkeypatch.setenv("PPT_VISION_KEY", "review-test-key")
    monkeypatch.setenv("PPT_MODEL_KEY", "unrelated")
    requests = []

    def respond(request):
        requests.append(request)
        if isinstance(reply[0], Exception):
            raise reply[0]
        return reply[0]

    reply = []
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(httpx, "stream", client.stream)
        yield requests, reply


def test_vision_requires_explicit_configuration(monkeypatch, vision):
    requests, _ = vision
    for name in ("PPT_VISION_KEY", "PPT_VISION_MODEL", "PPT_VISION_URL"):
        monkeypatch.delenv(name)
    assert review_page(b"png", "标题", "流程", "") is None
    monkeypatch.setenv("PPT_VISION_MODEL", "visual-review-test")
    monkeypatch.setenv("PPT_VISION_URL", "https://review.invalid/v1/chat/completions")
    with pytest.raises(Problem) as caught:
        review_page(b"png", "标题", "流程", "")
    assert caught.value.payload["code"] == "vision_configuration"
    assert not requests


def test_vision_sends_actual_image_and_reads_stream(vision):
    requests, reply = vision
    chunks = ['{"score":75,"action":"enlarge_photo",', '"issues":["右侧设备主体过小"]}']
    stream = "".join("data: " + json.dumps({"choices": [{"delta": {"content": part}}]}) + "\n\n"
                     for part in chunks)
    reply.append(httpx.Response(200, headers={"content-type": "text/event-stream"}, text=stream + "data: [DONE]\n\n"))
    review = review_page(b"image-bytes", "分选机", "产品详情", "辨认设备的关键位置")
    assert review == Review(score=75, issues=["右侧设备主体过小"], action="enlarge_photo")
    request, = requests
    assert request.headers["authorization"] == "Bearer review-test-key"
    body = json.loads(request.content)
    assert body["model"] == "visual-review-test" and body["stream"]
    text, image = body["messages"][1]["content"]
    assert json.loads(text["text"])["context"] == "辨认设备的关键位置"
    assert base64.b64decode(image["image_url"]["url"].split(",")[1]) == b"image-bytes"


@pytest.mark.parametrize("value, expected", [
    (httpx.ReadTimeout("slow"), "vision_timeout"),
    (httpx.Response(503), "vision_failed"),
    (httpx.Response(200, json={"choices": []}), "vision_invalid_output"),
    (httpx.Response(200, json={"choices": [{"message": {"content": '{"score":101,"issues":[],"action":"accept"}'}}]}),
     "vision_invalid_output"),
])
def test_vision_reports_recoverable_errors(vision, value, expected):
    _, reply = vision
    reply.append(value)
    with pytest.raises(Problem) as caught:
        review_page(b"png", "标题", "对比", "")
    assert caught.value.payload["code"] == expected
