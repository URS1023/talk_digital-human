"""Unit and end-to-end tests for the standalone Digital Human module in LandPPT."""

from __future__ import annotations

import asyncio
import io
import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from landppt.digital_human.client import (
    MIMO_PROVIDER,
    TTS_MODEL,
    VIDEO_MODEL,
    DigitalHumanError,
    filter_library_items,
    find_mimo_model,
    get_avatar_service_url,
    resolve_voice_tts_model,
)
from landppt.digital_human.fast_2d import FAST_2D_AVATARS, compose_fast_2d_page, extract_mouth_states
from landppt.digital_human.pointer import auto_pointer_color, build_pointer_actions, resolve_pointer_visual, write_pointer_ass
from landppt.digital_human.video_composition import (
    build_ass_subtitles,
    check_ffmpeg_tools,
    compose_page,
    join_pages,
    probe_presenter_duration,
)


def _make_sample_wav(dest: Path, duration: float = 1.0) -> Path:
    check_ffmpeg_tools()
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration}:sample_rate=22050",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(dest),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return dest


def _make_sample_slide_png() -> bytes:
    img = Image.new("RGB", (1280, 720), (242, 246, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([48, 48, 1232, 160], fill=(30, 64, 175))
    draw.rectangle([48, 200, 1232, 650], fill=(255, 255, 255), outline=(203, 213, 225), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_sample_presenter_mp4(dest: Path, *, green: bool = True, duration: float = 1.2) -> Path:
    check_ffmpeg_tools()
    color = "0x16B856" if green else "0x1E293B"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=512x640:r=25:d={duration}",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r=44100:cl=stereo:d={duration}",
            "-shortest",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            str(dest),
        ],
        check=True,
        capture_output=True,
    )
    return dest


class _FakeStudioResponse:
    def __init__(self, *, json_data: Any = None, content: bytes = b"", content_type: str = "application/octet-stream"):
        self._json_data = json_data
        self.content = content
        self.headers = {"content-type": content_type}

    def json(self) -> Any:
        return self._json_data


class _FakeStudioState:
    def __init__(self, sample_mp4: Path, *, sample_wav: Path | None = None, fail_second_page_once: bool = False):
        self.sample_mp4 = sample_mp4
        self.sample_wav = sample_wav
        self.mimo_enabled = True
        self.fail_second_page_once = fail_second_page_once
        self.failed_once = False
        self.submitted_titles: List[str] = []
        self.remote_jobs: Dict[str, Dict[str, Any]] = {}
        self.avatars: List[Dict[str, Any]] = [
            {
                "id": "avatar-preset-video",
                "name": "绿幕女主播",
                "media_type": "video",
                "source_type": "builtin",
                "gender": "女",
                "description": "预设绿幕视频形象",
                "default_voice_id": "voice-qwen-1",
            },
            {
                "id": "avatar-preset-photo",
                "name": "演播室男主播",
                "media_type": "image",
                "source_type": "cloud_download",
                "gender": "男",
                "description": "预设照片形象",
                "default_voice_id": "voice-mimo-1",
            },
            {
                "id": "avatar-other-user",
                "name": "他人上传形象",
                "media_type": "image",
                "source_type": "uploaded",
            },
        ]
        self.voices: List[Dict[str, Any]] = [
            {
                "id": "voice-qwen-1",
                "name": "温润女声",
                "source_type": "system_clone",
                "tts_provider": "qwen3_tts_local",
                "language": "zh",
                "gender": "女",
                "duration_sec": 6.2,
                "description": "Qwen 3 TTS 本地音色",
            },
            {
                "id": "voice-mimo-1",
                "name": "MiMo 播音男声",
                "source_type": "api_preset",
                "tts_provider": MIMO_PROVIDER,
                "language": "zh",
                "gender": "男",
                "duration_sec": 0.0,
                "description": "MiMo TTS 预置音色",
            },
            {
                "id": "voice-other-user",
                "name": "他人克隆音色",
                "source_type": "cloned",
                "tts_provider": "qwen3_tts_local",
            },
        ]

    def models(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": TTS_MODEL,
                "name": "Qwen 3 TTS (本地)",
                "category": "tts",
                "provider": "qwen3_tts",
                "enabled": True,
                "is_default": True,
                "model_name": "qwen3-tts",
                "has_api_key": False,
            },
            {
                "id": VIDEO_MODEL,
                "name": "QuickTalk HD (本地)",
                "category": "video",
                "provider": "quicktalk",
                "enabled": True,
                "is_default": True,
                "model_name": "quicktalk-hd",
                "has_api_key": False,
            },
            {
                "id": "tts_mimo_001",
                "name": "MiMo TTS",
                "category": "tts",
                "provider": MIMO_PROVIDER,
                "enabled": self.mimo_enabled,
                "is_default": False,
                "model_name": "mimo-v2.5-tts",
                "has_api_key": True,
            },
            {
                "id": "unrelated-legacy-model",
                "name": "Should Be Filtered Out",
                "category": "video",
                "provider": "other",
                "enabled": True,
            },
        ]


def _make_fake_client_cls(state: _FakeStudioState):
    class _FakeAvatarStudioClient:
        def __init__(self, base_url: str | None = None):
            self.base_url = base_url or "http://192.168.1.229:8600"

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return None

        def get_json(self, path: str) -> Any:
            clean = path.lstrip("/")
            if clean == "health":
                return {"status": "ok", "gpu": "GPU 1", "version": "3.0.0"}
            if clean == "models":
                return state.models()
            if clean == "avatars":
                return list(state.avatars)
            if clean == "voices":
                return list(state.voices)
            if clean.startswith("videos/jobs/"):
                rid = clean.split("/")[-1]
                return state.remote_jobs[rid]
            raise AssertionError(f"Unexpected GET {path}")

        def request(self, path: str, method: str = "GET", **kwargs) -> _FakeStudioResponse:
            clean = path.lstrip("/")
            if method == "PUT" and clean == "models/tts_mimo_001":
                state.mimo_enabled = bool((kwargs.get("json") or {}).get("enabled"))
                mimo = [m for m in state.models() if m["id"] == "tts_mimo_001"][0]
                return _FakeStudioResponse(json_data=mimo)
            if method == "POST" and clean == "avatars/upload":
                new_id = f"avatar-up-{uuid.uuid4().hex[:6]}"
                name = (kwargs.get("data") or {}).get("name", "Uploaded")
                state.avatars.append(
                    {
                        "id": new_id,
                        "name": name,
                        "media_type": "image",
                        "source_type": "uploaded",
                    }
                )
                return _FakeStudioResponse(json_data={"id": new_id, "name": name})
            if method == "POST" and clean == "voices/upload":
                new_id = f"voice-up-{uuid.uuid4().hex[:6]}"
                name = (kwargs.get("data") or {}).get("name", "Cloned")
                state.voices.append(
                    {
                        "id": new_id,
                        "name": name,
                        "source_type": "cloned",
                        "tts_provider": "qwen3_tts_local",
                    }
                )
                return _FakeStudioResponse(json_data={"id": new_id, "name": name})
            if method == "GET" and clean.endswith("/preview"):
                return _FakeStudioResponse(content=_make_sample_slide_png(), content_type="image/png")
            if method == "GET" and clean.endswith("/audio"):
                return _FakeStudioResponse(content=state.sample_wav.read_bytes(), content_type="audio/wav")
            if method == "GET" and clean.endswith("/video"):
                return _FakeStudioResponse(content=state.sample_mp4.read_bytes(), content_type="video/mp4")
            if method == "POST" and clean == "voices/preview":
                wav_bytes = state.sample_wav.read_bytes() if state.sample_wav else b"RIFF\x24\x00\x00\x00WAVEfmt "
                return _FakeStudioResponse(content=wav_bytes, content_type="audio/wav")
            raise AssertionError(f"Unexpected {method} {path}")

        def submit_video(self, title: str, script: str, settings: Dict[str, Any]) -> str:
            state.submitted_titles.append(title)
            rid = f"remote-{len(state.submitted_titles)}"
            if state.fail_second_page_once and "-2-0" in title and not state.failed_once:
                state.failed_once = True
                state.remote_jobs[rid] = {"id": rid, "status": "failed", "error": "transient error"}
            else:
                state.remote_jobs[rid] = {"id": rid, "status": "completed"}
            return rid

        def download_video(self, remote_id: str, dest: Path) -> None:
            dest.write_bytes(state.sample_mp4.read_bytes())

    return _FakeAvatarStudioClient


def test_client_url_and_filtering(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("LANDPPT_AVATAR_URL", raising=False)
    monkeypatch.delenv("PPT_AVATAR_URL", raising=False)
    assert get_avatar_service_url() == "http://192.168.1.229:8600"

    monkeypatch.setenv("LANDPPT_AVATAR_URL", "http://10.0.0.8:8600/")
    assert get_avatar_service_url() == "http://10.0.0.8:8600"

    sample_mp4 = _make_sample_presenter_mp4(tmp_path / "p.mp4")
    state = _FakeStudioState(sample_mp4)
    fake_cls = _make_fake_client_cls(state)
    with fake_cls() as studio:
        avatars = filter_library_items(studio, "avatars", set())
        ids = [a["id"] for a in avatars]
        assert ids == ["avatar-preset-video", "avatar-preset-photo"]
        assert avatars[0]["green_screen"] is True
        assert avatars[1]["green_screen"] is False

        mimo = find_mimo_model(studio.get_json("models"))
        assert mimo is not None and mimo["id"] == "tts_mimo_001"
        assert resolve_voice_tts_model(studio, state.voices[0]) == TTS_MODEL
        assert resolve_voice_tts_model(studio, state.voices[1]) == "tts_mimo_001"

        state.mimo_enabled = False
        with pytest.raises(DigitalHumanError) as exc_info:
            resolve_voice_tts_model(studio, state.voices[1])
        assert exc_info.value.code == "mimo_unavailable"


def test_ass_subtitles_and_ffmpeg_composition(tmp_path: Path):
    ass_text = build_ass_subtitles("大家好，欢迎收看今天的课程！这是一段测试字幕。", 4.0)
    assert "[Script Info]" in ass_text
    assert "Dialogue:" in ass_text
    assert "Microsoft YaHei" in ass_text

    presenter = _make_sample_presenter_mp4(tmp_path / "presenter.mp4", green=True, duration=1.2)
    slide_png = _make_sample_slide_png()

    # 1. Keyed PPT + green-screen presenter + captions
    seg1 = tmp_path / "page-01.mp4"
    dur1 = compose_page(
        tmp_path,
        slide_png,
        presenter,
        seg1,
        "第一页讲解：展示 PPT 与绿幕数字人抠像合成。",
        keyed=True,
        captions=True,
    )
    assert seg1.is_file() and seg1.stat().st_size > 10_000
    assert 0.8 <= dur1 <= 2.5

    # 2. Standalone talking-head mode (no PPT slide)
    seg2 = tmp_path / "page-02.mp4"
    dur2 = compose_page(
        tmp_path,
        None,
        presenter,
        seg2,
        "第二页自由口播模式。",
        keyed=False,
        captions=True,
    )
    assert seg2.is_file() and seg2.stat().st_size > 10_000
    assert 0.8 <= dur2 <= 2.5

    # 3. Concat both 1080p segments
    final_mp4 = tmp_path / "final.mp4"
    join_pages(tmp_path, [seg1, seg2], final_mp4)
    assert final_mp4.is_file()
    total_dur = probe_presenter_duration(tmp_path, final_mp4)
    assert total_dur >= (dur1 + dur2) * 0.85


def test_pointer_anchor_matches_original_aspect_and_absolute_narration_time(tmp_path):
    from landppt.digital_human.pointer import match_narration
    from landppt.digital_human.video_composition import _stage_png

    raw = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(raw, "PNG")
    for keyed, width in [(True, 1392), (False, 1296)]:
        x, y, w, h = _stage_png(raw.getvalue(), tmp_path / "stage.png", keyed)
        assert (x, y) == (76 + (width - w) // 2, 104 + (806 - h) // 2)
        assert w / h == pytest.approx(4 / 3, rel=0.002)
    words = "开场介绍。小麦发芽。"
    points = match_narration(words, [{"text": "小麦发芽", "x": .8, "y": .9, "w": .1, "h": .08}])
    assert len(points) == 1
    action = build_pointer_actions(words, points)[0]
    assert action["start"] == pytest.approx(0.5)
    assert action["y"] == pytest.approx(.94)
    assert build_pointer_actions(words, []) == []


def test_smart_pointer_and_fast_2d_composition(tmp_path: Path):
    light_png = _make_sample_slide_png()
    dark_img = Image.new("RGB", (640, 360), (15, 23, 42))
    dark_buf = io.BytesIO()
    dark_img.save(dark_buf, format="PNG")
    dark_png = dark_buf.getvalue()

    assert auto_pointer_color(light_png) == "#111827"
    assert auto_pointer_color(dark_png) == "#ffffff"

    visual = resolve_pointer_visual(shape="hand", color="auto", slide_png=dark_png)
    assert visual["shape"] == "hand"
    assert visual["color"] == "#ffffff"
    assert len(visual["vertices"]) >= 20

    actions = build_pointer_actions("首先看整体架构，其次分析数据流，最后总结落地收益。")
    assert len(actions) >= 2
    assert actions[0]["start"] == 0.0
    assert actions[1]["travel"] > 0.0
    assert "via" in actions[1]

    ass_path = tmp_path / "pointer.ass"
    write_pointer_ass(ass_path, actions, 2.4, visual)
    ass_text = ass_path.read_text(encoding="utf-8")
    assert "[Events]" in ass_text
    assert "\\p1" in ass_text

    # 1. QuickTalk HD composition with Smart Hand Pointer enabled
    presenter = _make_sample_presenter_mp4(tmp_path / "ptr_presenter.mp4", green=True, duration=1.1)
    ptr_mp4 = tmp_path / "page_with_pointer.mp4"
    dur_ptr = compose_page(
        tmp_path,
        light_png,
        presenter,
        ptr_mp4,
        "这一页展示智能手势讲解指针如何自动跟随重点区域滑动。",
        keyed=True,
        captions=True,
        pointer_enabled=True,
        pointer_shape="hand",
        pointer_color="auto",
    )
    assert ptr_mp4.is_file() and ptr_mp4.stat().st_size > 12_000
    assert 0.8 <= dur_ptr <= 2.5

    # 2. Fast 2D lip-sync track (no GPU video needed)
    wav_path = _make_sample_wav(tmp_path / "narration.wav", duration=1.0)
    states = extract_mouth_states(wav_path)
    assert len(states) >= 10
    assert set(FAST_2D_AVATARS.keys()) == {"girl", "pro", "boy", "robot"}

    fast_mp4 = tmp_path / "fast2d_page.mp4"
    dur_fast = compose_fast_2d_page(
        tmp_path,
        light_png,
        wav_path,
        fast_mp4,
        "大家好，我是极速 2D 讲师小雅，无需 GPU 也能秒出讲解成片。",
        avatar_key="girl",
        captions=True,
        pointer_enabled=True,
        pointer_shape="arrow",
        pointer_color="#f43f5e",
    )
    assert fast_mp4.is_file() and fast_mp4.stat().st_size > 12_000
    assert 0.8 <= dur_fast <= 2.0


def test_digital_human_http_end_to_end(tmp_path: Path, monkeypatch):
    from landppt.auth.auth_service import get_auth_service
    from landppt.banana_slides.models import BananaPage, BananaProject
    from landppt.courseware.models import PageRevision
    from landppt.database.database import SessionLocal, init_db
    from landppt.database.models import Project, SlideData, SpeechScript, User, UserMetrics, UserSession
    from landppt.digital_human.models import DigitalHumanAsset, DigitalHumanAvatarSetting, DigitalHumanJob
    from landppt.main import app

    monkeypatch.setenv("LANDPPT_DIGITAL_HUMAN_DIR", str(tmp_path / "dh_store"))
    monkeypatch.setenv("LANDPPT_DIGITAL_HUMAN_LIBRARY_DIR", str(tmp_path / "library"))
    asyncio.run(init_db(bootstrap_admin=True))

    with SessionLocal() as db:
        user = db.query(User).first()
        assert user is not None
        user_id = user.id

    sample_mp4 = _make_sample_presenter_mp4(tmp_path / "studio_presenter.mp4", green=True, duration=1.0)
    sample_wav = _make_sample_wav(tmp_path / "studio_voice.wav", duration=1.0)
    state = _FakeStudioState(sample_mp4, sample_wav=sample_wav, fail_second_page_once=True)
    fake_cls = _make_fake_client_cls(state)

    # Seed a temporary LandPPT project with 2 slides + 1 speech script
    seed_project_id = f"dh-test-proj-{uuid.uuid4().hex[:8]}"
    converted_id, native_id = str(uuid.uuid4()), str(uuid.uuid4())
    with SessionLocal() as db:
        for key in (converted_id, native_id):
            source = BananaProject(id=key, user_id=user_id, title="同名的图像课件")
            source.pages.append(BananaPage(title="原图页", current_image_path="pages/page.png"))
            db.add(source)
        proj = Project(
            project_id=seed_project_id,
            user_id=user_id,
            title="数字人联调测试课件",
            project_metadata={"source_kind": "banana", "source_id": converted_id},
            scenario="general",
            topic="测试主题",
            status="completed",
        )
        db.add(proj)
        db.flush()
        db.add(
            SlideData(
                project_id=seed_project_id,
                slide_id="sl-1",
                slide_index=0,
                title="封面页",
                content_type="title",
                slide_metadata={"ocr_regions": [{"text": "合成口型", "x": 0.2, "y": 0.1, "w": 0.2, "h": 0.1}]},
                html_content="<html><body style='background:#1e3a8a;color:#fff'><h1>封面页</h1></body></html>",
            )
        )
        db.add(
            SlideData(
                project_id=seed_project_id,
                slide_id="sl-2",
                slide_index=1,
                title="核心原理",
                content_type="content",
                html_content="<html><body style='background:#f8fafc;color:#0f172a'><h2>核心原理</h2></body></html>",
            )
        )
        db.add(
            SpeechScript(
                project_id=seed_project_id,
                slide_index=0,
                slide_title="封面页",
                script_content="大家好，这是封面页的默认讲稿。",
                generation_type="single",
                tone="professional",
                target_audience="general",
                language_complexity="medium",
                speaking_pace="normal",
            )
        )
        db.commit()

    auth_service = get_auth_service()
    with SessionLocal() as db:
        session_id = auth_service.create_session(db, user)

    created_job_ids: List[str] = []
    try:
        with (
            patch("landppt.digital_human.service.AvatarStudioClient", fake_cls),
            patch(
                "landppt.digital_human.frames.render_html_slide_to_png",
                return_value=_make_sample_slide_png(),
            ),
            patch("landppt.digital_human.service.render_html_slide_to_png", return_value=_make_sample_slide_png()),
            TestClient(app) as client,
        ):
            # 1. Auth enforcement
            assert client.get("/api/digital-human/models").status_code == 401
            assert client.get("/api/digital-human/avatars").status_code == 401
            assert client.get("/api/digital-human/jobs").status_code == 401

            client.cookies.set("session_id", session_id)

            # Each authenticated tool has its own reloadable URL. Old bookmarks keep context.
            for tab, path in (
                ("avatars", "/avatars"),
                ("voices", "/voices"),
                ("custom", "/my-customizations"),
                ("video", "/video-studio"),
                ("models", "/admin/model-center"),
            ):
                shell = client.get(f"/digital-human?tab={tab}&project=course%2B1&job=task&source=landppt")
                assert shell.status_code == 200
                assert shell.url.path == path
                assert dict(shell.url.params) == {"project": "course+1", "job": "task", "source": "landppt"}
                assert f'"page": "{path.split("/")[-1]}"' in shell.text
                assert "no-store" in shell.headers["cache-control"]
            assert client.get("/digital-human").url.path == "/avatars"
            assert client.get("/digital-human?job=video-1").url.path == "/video-studio"

            # Only administrators can discover infrastructure or edit shared engines.
            with SessionLocal() as db:
                creator = User(username=f"dh-creator-{uuid.uuid4().hex[:8]}", password_hash="disabled")
                db.add(creator)
                db.commit()
                creator_session = auth_service.create_session(db, creator)
                creator_id = creator.id
            try:
                client.cookies.set("session_id", creator_session)
                assert client.get("/api/digital-human/models").json() == {
                    "success": True, "online": True, "models": []
                }
                assert client.get("/admin/model-center").status_code == 403
                assert client.get("/digital-human?tab=models").status_code == 403
                assert client.patch("/api/digital-human/models/mimo", json={"enabled": False}).status_code == 403
                assert client.get(f"/api/digital-human/sources/landppt/{seed_project_id}/slides").status_code == 404
                assert client.get(f"/api/digital-human/sources/landppt/{seed_project_id}/frame?slide_id=sl-1").status_code == 404
            finally:
                client.cookies.set("session_id", session_id)
                with SessionLocal() as db:
                    db.query(UserSession).filter(UserSession.session_id == creator_session).delete()
                    db.query(UserMetrics).filter(UserMetrics.user_id == creator_id).delete()
                    db.query(User).filter(User.id == creator_id).delete()
                    db.commit()

            # 3. Model Center (only Qwen 3 TTS, QuickTalk HD, MiMo TTS)
            models_resp = client.get("/api/digital-human/models")
            assert models_resp.status_code == 200
            models_body = models_resp.json()
            assert models_body["online"] is True
            assert len(models_body["models"]) == 3
            assert {m["id"] for m in models_body["models"]} == {TTS_MODEL, VIDEO_MODEL, "tts_mimo_001"}

            # 4. A node toggle affects inference only. Cached media remains available offline.
            sync = client.post("/api/digital-human/library/sync")
            assert sync.status_code == 200 and sync.json()["imported"] == 4, sync.text
            assert client.patch("/api/digital-human/models/mimo", json={"enabled": False}).status_code == 200
            voices_no_mimo = client.get("/api/digital-human/voices").json()["items"]
            assert [v["id"] for v in voices_no_mimo] == ["voice-qwen-1", "voice-mimo-1"]
            assert client.get("/api/digital-human/voices/voice-mimo-1/preview").content == sample_wav.read_bytes()
            assert client.post("/api/digital-human/voice-preview", json={"voice_id": "voice-mimo-1"}).status_code == 409

            assert client.patch("/api/digital-human/models/mimo", json={"enabled": True}).status_code == 200
            voices_with_mimo = client.get("/api/digital-human/voices").json()["items"]
            assert [v["id"] for v in voices_with_mimo] == ["voice-qwen-1", "voice-mimo-1"]

            # 5. Avatar library: list, preview, video, config override, upload, batch soft-delete
            avatars = client.get("/api/digital-human/avatars").json()["items"]
            assert [a["id"] for a in avatars] == ["avatar-preset-video", "avatar-preset-photo"]

            assert client.get("/api/digital-human/avatars/avatar-preset-video/preview").status_code == 200
            video_prev = client.get("/api/digital-human/avatars/avatar-preset-video/video")
            assert video_prev.status_code == 200
            assert video_prev.headers["content-type"].startswith("video/mp4")
            assert client.get("/api/digital-human/avatars/avatar-preset-photo/video").status_code == 404

            cfg_resp = client.patch(
                "/api/digital-human/avatars/avatar-preset-video",
                json={
                    "name": "自定义演播室女主",
                    "gender": "女",
                    "description": "高清绿幕口播",
                    "default_voice_id": "voice-mimo-1",
                    "green_screen": True,
                },
            )
            assert cfg_resp.status_code == 200
            assert cfg_resp.json()["item"]["name"] == "自定义演播室女主"

            # Upload without authorization must fail 422
            bad_up = client.post(
                "/api/digital-human/avatars/upload",
                data={"name": "未授权形象", "authorized": "false"},
                files={"file": ("face.png", _make_sample_slide_png(), "image/png")},
            )
            assert bad_up.status_code == 422

            ok_up = client.post(
                "/api/digital-human/avatars/upload",
                data={"name": "测试上传形象", "authorized": "true", "gender": "女"},
                files={"file": ("face.png", _make_sample_slide_png(), "image/png")},
            )
            assert ok_up.status_code == 201
            uploaded_id = ok_up.json()["item"]["id"]

            uploaded = client.get("/api/digital-human/avatars").json()["items"]
            assert [row["id"] for row in uploaded if row["owned"]] == [uploaded_id]
            del_resp = client.request("DELETE", "/api/digital-human/avatars", json={"ids": [uploaded_id]})
            assert del_resp.status_code == 200
            assert del_resp.json()["removed"] == 1
            remaining_ids = [a["id"] for a in client.get("/api/digital-human/avatars").json()["items"]]
            assert uploaded_id not in remaining_ids

            # 6. Voice preview WAV synthesis
            wav_resp = client.post(
                "/api/digital-human/voice-preview",
                json={"voice_id": "voice-mimo-1", "text": "你好，这是测试音色。"},
            )
            assert wav_resp.status_code == 200
            assert wav_resp.content.startswith(b"RIFF")

            # 7. PPT sources discovery (verifies /sources is not shadowed!)
            sources_resp = client.get("/api/digital-human/sources")
            assert sources_resp.status_code == 200
            lp_sources = sources_resp.json()["landppt"]
            assert any(p["id"] == seed_project_id for p in lp_sources)
            images = {item["id"] for item in sources_resp.json()["banana"]}
            assert converted_id not in images and native_id in images
            original = client.get(f"/api/digital-human/sources/banana/{converted_id}/slides")
            assert original.status_code == 200 and original.json()["slides"][0]["title"] == "原图页"

            slides_resp = client.get(f"/api/digital-human/sources/landppt/{seed_project_id}/slides")
            assert slides_resp.status_code == 200
            slides_data = slides_resp.json()["slides"]
            assert len(slides_data) == 2
            assert "封面页的默认讲稿" in slides_data[0]["script"]

            assert slides_data[1]["script"] == ""
            base = f"/api/digital-human/sources/landppt/{seed_project_id}"
            assert client.get(f"{base}/frame?slide_id=sl-1").content == _make_sample_slide_png()
            points = client.post(f"{base}/locate", json={"slide_id": "sl-1", "script": "首先合成口型。"}).json()
            assert points["waypoints"][0]["x"] == pytest.approx(0.3)
            assert client.post(f"{base}/locate", json={"slide_id": "sl-1", "script": "无关文字"}).json()["waypoints"] == []
            assert client.post("/api/digital-human/jobs", json={"voice_id": "voice-qwen-1", "pages": [
                {"script": "边界", "waypoints": [{"x": 1.2, "y": 0.3, "at": 0}]}]}).status_code == 422
            for page_id, page_index in [("no-longer-there", 0), ("sl-1", 1)]:
                stale = client.post("/api/digital-human/jobs", json={
                    "source_type": "landppt", "source_project_id": seed_project_id,
                    "voice_id": "voice-mimo-1", "avatar_id": "avatar-preset-video",
                    "pages": [{"slide_id": page_id, "slide_index": page_index, "script": "原文"}],
                })
                assert stale.status_code == 409

            # 8. Create 2-page video job -> page 1 succeeds, page 2 fails once -> retry finishes cleanly!
            create_resp = client.post(
                "/api/digital-human/jobs",
                json={
                    "source_type": "landppt",
                    "source_project_id": seed_project_id,
                    "title": "端到端联调讲解",
                    "avatar_id": "avatar-preset-video",
                    "voice_id": "voice-mimo-1",
                    "background": "green",
                    "speech_rate": 1.0,
                    "subtitles": True,
                    "pages": [
                        {"slide_index": 0, "slide_id": "sl-1", "title": "封面页", "script": "第一页讲解测试。"},
                        {"slide_index": 1, "slide_id": "sl-2", "title": "核心原理", "script": "第二页讲解测试。"},
                    ],
                },
            )
            assert create_resp.status_code == 202
            job_id = create_resp.json()["job"]["id"]
            created_job_ids.append(job_id)

            # Poll until partial failure
            deadline = time.monotonic() + 30
            job_state: Dict[str, Any] = {}
            while time.monotonic() < deadline:
                job_state = client.get(f"/api/digital-human/jobs/{job_id}").json()["job"]
                if job_state["status"] in ("partial", "completed", "failed"):
                    break
                time.sleep(0.2)
            assert job_state["status"] == "partial"
            assert job_state["finished"] == 1
            assert job_state["pages"][1]["slide_id"] == "sl-2"
            assert job_state["pages"][1]["script"] == "第二页讲解测试。"
            assert job_state["pages"][0]["status"] == "completed"
            assert job_state["pages"][1]["status"] == "failed"

            captures = tmp_path / "dh_store" / str(user_id) / job_id
            assert (captures / "slide-01.png").read_bytes() == _make_sample_slide_png()
            frozen = (captures / "slide-02.png").stat().st_mtime_ns
            # Retry should reuse page 1 and only submit page 2
            submitted_before_retry = len(state.submitted_titles)
            retry_resp = client.post(f"/api/digital-human/jobs/{job_id}/retry")
            assert retry_resp.status_code == 200

            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                job_state = client.get(f"/api/digital-human/jobs/{job_id}").json()["job"]
                if job_state["status"] in ("completed", "failed", "partial"):
                    break
                time.sleep(0.2)
            assert job_state["status"] == "completed"
            assert job_state["finished"] == 2
            assert (captures / "slide-02.png").stat().st_mtime_ns == frozen
            assert len(state.submitted_titles) == submitted_before_retry + 1

            # Download final MP4 and per-page MP4
            dl_resp = client.get(f"/api/digital-human/jobs/{job_id}/video?download=1")
            assert dl_resp.status_code == 200
            assert dl_resp.headers["content-type"].startswith("video/mp4")
            assert "attachment;" in dl_resp.headers.get("content-disposition", "")
            assert len(dl_resp.content) > 15_000

            seg_resp = client.get(f"/api/digital-human/jobs/{job_id}/pages/1/video")
            assert seg_resp.status_code == 200
            assert len(seg_resp.content) > 10_000

            # The original is kept private even if the caller omits the download flag.
            with patch("landppt.digital_human.router.watermark_video", return_value=sample_mp4) as mark:
                for suffix in ("/video", "/video?download=true", "/pages/1/video"):
                    response = client.get(f"/api/digital-human/jobs/{job_id}{suffix}")
                    assert response.content == sample_mp4.read_bytes()
                    assert mark.call_args.args[1:] == (user_id, "video", job_id)
                assert mark.call_count == 3

            # Jobs list endpoint & delete
            list_jobs = client.get("/api/digital-human/jobs").json()["jobs"]
            assert any(j["id"] == job_id for j in list_jobs)

            del_job = client.delete(f"/api/digital-human/jobs/{job_id}")
            assert del_job.status_code == 200
            created_job_ids.remove(job_id)

            # Write back only page two via the common editor, then re-enter the studio.
            edit_url = f"/api/courseware/projects/{seed_project_id}"
            original_version = slides_resp.json()["version"]
            points = [{"x": .42, "y": .81, "at": 0}, {"x": .64, "y": .12, "at": .5}]
            revision = {"version": original_version, "script": "这是修改后的第二页讲稿。", "pointer_waypoints": points}
            saved = client.patch(f"{edit_url}/slides/sl-2", json=revision)
            assert saved.status_code == 200, saved.text
            assert client.patch(f"{edit_url}/slides/sl-2", json=revision).status_code == 409
            deck = client.get(edit_url).json()
            assert deck["version"] == original_version + 1 == saved.json()["version"]
            assert deck["slides"][1]["pointer_waypoints"] == points
            revised = client.get(f"{base}/slides").json()
            assert revised["version"] == deck["version"]
            assert revised["slides"][0]["script"] == slides_data[0]["script"]
            assert revised["slides"][1]["script"] == revision["script"]
            assert revised["slides"][1]["waypoints"] == points
            stale_render = client.post("/api/digital-human/jobs", json={
                "source_type": "landppt", "source_project_id": seed_project_id, "version": original_version,
                "presenter_mode": "fast_2d", "voice_id": "voice-qwen-1", "pages": [revised["slides"][1]],
            })
            assert stale_render.status_code == 409

            # 9. End-to-end Fast 2D + Smart Hand Pointer job (no avatar_id required!)
            fast_resp = client.post(
                "/api/digital-human/jobs",
                json={
                    "source_type": "landppt",
                    "source_project_id": seed_project_id,
                    "title": "极速 2D 智能指针联调",
                    "version": revised["version"],
                    "presenter_mode": "fast_2d",
                    "fast_2d_avatar": "robot",
                    "voice_id": "voice-qwen-1",
                    "speech_rate": 1.0,
                    "subtitles": True,
                    "pointer_enabled": True,
                    "pointer_shape": "hand",
                    "pointer_color": "auto",
                    "pages": [
                        {"slide_index": 0, "slide_id": "sl-1", "title": "封面页", "script": "极速 2D 模式下自动合成口型与手势指针。"},
                        revised["slides"][1],
                    ],
                },
            )
            assert fast_resp.status_code == 202
            fast_job_id = fast_resp.json()["job"]["id"]
            created_job_ids.append(fast_job_id)
            assert fast_resp.json()["job"]["options"]["presenter_mode"] == "fast_2d"
            assert fast_resp.json()["job"]["options"]["pointer_enabled"] is True

            deadline = time.monotonic() + 30
            fast_state: Dict[str, Any] = {}
            while time.monotonic() < deadline:
                fast_state = client.get(f"/api/digital-human/jobs/{fast_job_id}").json()["job"]
                if fast_state["status"] in ("completed", "failed", "partial"):
                    break
                time.sleep(0.2)
            assert fast_state["status"] == "completed", f"fast_2d job failed: {fast_state}"
            assert fast_state["pages"][0]["waypoints"][0]["x"] == pytest.approx(0.3)
            assert fast_state["options"]["source_version"] == saved.json()["version"]
            assert fast_state["pages"][1]["waypoints"] == points
            assert fast_state["pages"][1]["script"] == revision["script"]
            assert fast_state["pages"][1]["slide_id"] == "sl-2"
            fast_dl = client.get(f"/api/digital-human/jobs/{fast_job_id}/video")
            assert fast_dl.status_code == 200
            assert len(fast_dl.content) > 12_000
            assert client.delete(f"/api/digital-human/jobs/{fast_job_id}").status_code == 200
            created_job_ids.remove(fast_job_id)
    finally:
        with SessionLocal() as db:
            for jid in created_job_ids:
                row = db.get(DigitalHumanJob, jid)
                if row:
                    db.delete(row)
            from landppt.digital_human.models import LocalAvatar, LocalVoice
            db.query(LocalAvatar).filter(LocalAvatar.id.in_(["avatar-preset-video", "avatar-preset-photo"])).delete()
            db.query(LocalVoice).filter(LocalVoice.id.in_(["voice-qwen-1", "voice-mimo-1"])).delete()
            if "uploaded_id" in locals():
                db.query(LocalAvatar).filter_by(id=uploaded_id, owner_user_id=user_id).delete()
            db.query(DigitalHumanAvatarSetting).filter(
                DigitalHumanAvatarSetting.user_id == user_id,
                DigitalHumanAvatarSetting.asset_id.in_(["avatar-preset-video"])
                | DigitalHumanAvatarSetting.asset_id.like("avatar-up-%"),
            ).delete(synchronize_session=False)
            db.query(DigitalHumanAsset).filter(
                DigitalHumanAsset.user_id == user_id,
                DigitalHumanAsset.asset_id.like("avatar-up-%"),
            ).delete(synchronize_session=False)
            db.query(BananaPage).filter(BananaPage.project_id.in_([converted_id, native_id])).delete()
            db.query(BananaProject).filter(BananaProject.id.in_([converted_id, native_id])).delete()
            db.query(PageRevision).filter(PageRevision.project_id == seed_project_id).delete()
            db.query(SpeechScript).filter(SpeechScript.project_id == seed_project_id).delete()
            db.query(SlideData).filter(SlideData.project_id == seed_project_id).delete()
            db.query(Project).filter(Project.project_id == seed_project_id).delete()
            db.query(UserSession).filter(UserSession.session_id == session_id).delete()
            db.commit()

def test_bounded_page_queue_and_cancellation(tmp_path, monkeypatch):
    from threading import Barrier, Event, Lock

    from landppt.digital_human.service import DigitalHumanService

    service = DigitalHumanService()
    gate, unblock, started = Barrier(3), Event(), Event()
    lock = Lock()
    running = peak = 0
    finished = []

    def render(page, folder):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        if page["position"] <= 3:
            gate.wait(timeout=5)
        time.sleep(.01 * (4 - page["position"] % 3))
        with lock:
            finished.append(page["position"])
            running -= 1
        return {**page, "status": "completed"}

    def blocked():
        started.set()
        unblock.wait(timeout=10)

    monkeypatch.setattr(service, "_render_fast_page", render)
    service._pool.submit(blocked)
    assert started.wait(timeout=2)
    try:
        pages = [dict(position=n, status="queued") for n in range(1, 13)]
        future = service._fast_queue.submit(service._render_fast_pages, "test", pages, tmp_path, lambda: False)
        assert not future.result(timeout=5)
        assert peak == 3 and sorted(finished) == list(range(1, 13))
        assert [row["position"] for row in pages] == list(range(1, 13))
        assert all(row["status"] == "completed" for row in pages)
        assert not unblock.is_set()

        finished.clear()
        cancelled = []
        def stop(**kwargs):
            if kwargs.get("extra_status"):
                cancelled.append(kwargs["extra_status"])
            return bool(finished)

        second = [dict(position=n, status="queued") for n in range(1, 13)]
        assert service._render_fast_pages("cancel", second, tmp_path, stop)
        assert 1 <= len(finished) <= 3
        assert cancelled == ["cancelled"]
        assert all(row["status"] in ("completed", "cancelled") for row in second)
    finally:
        unblock.set()
        for pool in (service._pool, service._fast_queue, service._fast_pages):
            pool.shutdown(wait=True)

def test_edge_voice_is_an_explicit_choice_and_accepts_no_studio(tmp_path):
    from landppt.digital_human.service import DigitalHumanService

    service = DigitalHumanService()
    wav = _make_sample_wav(tmp_path / "voice.wav", 0.4).read_bytes()
    source = {"voice_id": "voice-qwen-1", "speech_rate": 1.0, "tts_model_id": TTS_MODEL}
    page = dict(script="配音测试", position=1)
    unavailable = DigitalHumanError(503, "offline", "工作区配音不可用")
    with (
        patch("landppt.digital_human.service.AvatarStudioClient", side_effect=unavailable) as studio,
        patch("landppt.digital_human.service.edge_audio", return_value=wav) as online,
        patch("landppt.digital_human.service.compose_fast_2d_page", return_value=0.4),
    ):
        assert service.synthesize_voice_preview(1, "edge-yunxi", "试听", 1.05) == wav
        studio.assert_not_called()
        online.reset_mock()
        with pytest.raises(DigitalHumanError):
            service._render_fast_page(page.copy(), tmp_path, 1, "custom", None, {}, source)
        online.assert_not_called()
        result = service._render_fast_page(page.copy(), tmp_path, 1, "custom", None,
                                           {"edge_fallback": "edge-xiaoxiao"}, source)
        assert result["status"] == "completed" and "备用" in result["detail"]
        online.assert_called_once_with("配音测试", "edge-xiaoxiao", 1.0)
        assert (tmp_path / "audio-01.wav").read_bytes() == wav


def test_edge_speech_decodes_to_wav_and_sanitizes_failures(tmp_path):
    from landppt.digital_human.speech import edge_audio

    mp3 = tmp_path / "sample.mp3"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=duration=0.25", str(mp3)],
                   capture_output=True, check=True)

    class Stub:
        def __init__(self, **kwargs):
            assert kwargs == {"text": "测试", "voice": "zh-CN-YunxiNeural", "rate": "+15%"}

        async def save(self, path):
            Path(path).write_bytes(mp3.read_bytes())

    with patch("edge_tts.Communicate", Stub):
        assert edge_audio("测试", "edge-yunxi", 1.15).startswith(b"RIFF")
    with patch("edge_tts.Communicate", side_effect=RuntimeError("private endpoint")):
        with pytest.raises(DigitalHumanError) as failure:
            edge_audio("测试", "edge-yunxi", 1.0)
        assert "private" not in str(failure.value)
