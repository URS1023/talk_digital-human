"""Unit and end-to-end tests for Brand Watermark engine and Dual Read-Only Share Center."""

from __future__ import annotations

import asyncio
import io
import subprocess
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from landppt.distribution.watermark import (
    WatermarkStyle,
    apply_watermark_to_image_bytes,
    apply_watermark_to_mp4,
    render_watermark_preview_png,
)


def _make_sample_png() -> bytes:
    img = Image.new("RGB", (640, 360), (245, 248, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([32, 32, 608, 120], fill=(79, 70, 229))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_sample_mp4(dest: Path) -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x1E293B:s=640x360:r=20:d=0.8",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.8:sample_rate=22050",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(dest),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return dest


def test_watermark_png_and_mp4_rendering(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LANDPPT_WATERMARK_CACHE_DIR", str(tmp_path / "wm_cache"))
    style = WatermarkStyle(enabled=True, text="云天智慧 · 严禁外传", opacity=0.12, spacing=95, size=24)

    preview = render_watermark_preview_png(style)
    assert preview.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(preview)) as im:
        assert im.size == (860, 484)
        assert im.mode == "RGBA"

    src_png = _make_sample_png()
    marked_png = apply_watermark_to_image_bytes(src_png, style)
    assert marked_png.startswith(b"\x89PNG\r\n\x1a\n")
    assert marked_png != src_png

    off_style = WatermarkStyle(enabled=False, text="云天智慧")
    assert apply_watermark_to_image_bytes(src_png, off_style) == src_png

    src_mp4 = _make_sample_mp4(tmp_path / "sample.mp4")
    out_mp4 = apply_watermark_to_mp4(src_mp4, style)
    assert out_mp4.is_file() and out_mp4.stat().st_size > 4_000
    # Second call should reuse cached output identically
    cached_mp4 = apply_watermark_to_mp4(src_mp4, style)
    assert cached_mp4 == out_mp4
    assert apply_watermark_to_mp4(src_mp4, off_style) == src_mp4


def test_distribution_dual_share_end_to_end(tmp_path: Path, monkeypatch):
    from landppt.auth.auth_service import get_auth_service
    from landppt.database.database import SessionLocal, init_db
    from landppt.database.models import Project, SlideData, SpeechScript, User, UserSession
    from landppt.digital_human.models import DigitalHumanJob
    from landppt.distribution.models import CoursewareSharePolicy
    from landppt.main import app

    monkeypatch.setenv("LANDPPT_WATERMARK_CACHE_DIR", str(tmp_path / "wm_cache"))
    asyncio.run(init_db(bootstrap_admin=True))

    with SessionLocal() as db:
        user = db.query(User).first()
        assert user is not None
        user_id = user.id

    sample_mp4 = _make_sample_mp4(tmp_path / "linked_dh_video.mp4")
    seed_project_id = f"dist-proj-{uuid.uuid4().hex[:8]}"
    seed_job_id = f"dist-job-{uuid.uuid4().hex[:8]}"

    with SessionLocal() as db:
        db.add(
            Project(
                project_id=seed_project_id,
                user_id=user_id,
                title="双链只读分发联调课件",
                scenario="general",
                topic="品牌水印与只读分享",
                status="completed",
            )
        )
        db.flush()
        db.add(
            SlideData(
                project_id=seed_project_id,
                slide_id="dist-sl-1",
                slide_index=0,
                title="核心价值总览",
                content_type="title",
                html_content="<html><body><h1>核心价值总览</h1><p>只读互动课件示例</p></body></html>",
            )
        )
        db.add(
            SpeechScript(
                project_id=seed_project_id,
                slide_index=0,
                slide_title="核心价值总览",
                script_content="欢迎观看本次品牌课件，首先看整体架构，其次看核心收益。",
                generation_type="single",
                tone="professional",
                target_audience="general",
                language_complexity="medium",
                speaking_pace="normal",
            )
        )
        db.add(
            DigitalHumanJob(
                id=seed_job_id,
                user_id=user_id,
                source_type="landppt",
                source_project_id=seed_project_id,
                title="双链只读分发讲解视频",
                status="completed",
                avatar_id="fast2d:girl",
                voice_id="voice-qwen-1",
                tts_model_id="qwen3",
                options_json='{"presenter_mode":"fast_2d","pointer_enabled":true}',
                pages_json='[{"position":1,"title":"核心价值总览","script":"测试","status":"completed"}]',
                finished_count=1,
                total_count=1,
                output_filename="linked_dh_video.mp4",
                output_path=str(sample_mp4),
            )
        )
        db.commit()

    auth_service = get_auth_service()
    with SessionLocal() as db:
        session_id = auth_service.create_session(db, user)

    try:
        with TestClient(app) as anon_client, TestClient(app) as auth_client:
            # 1. Management APIs require authentication
            assert anon_client.get("/api/distribution/targets").status_code == 401
            assert anon_client.get("/api/distribution/watermark-preview").status_code == 401

            auth_client.cookies.set("session_id", session_id)

            # 2. Shell page entry
            shell = auth_client.get("/distribution")
            assert shell.status_code == 200
            assert '"page": "distribution"' in shell.text

            # 3. Targets discovery includes our seeded project with has_video=True
            targets_resp = auth_client.get("/api/distribution/targets")
            assert targets_resp.status_code == 200
            targets = targets_resp.json()["targets"]
            matched = next(
                (t for t in targets if t["target_kind"] == "landppt" and t["target_id"] == seed_project_id),
                None,
            )
            assert matched is not None
            assert matched["has_ppt"] is True
            assert matched["has_video"] is True

            # 4. Watermark preview PNG endpoint
            wm_resp = auth_client.get("/api/distribution/watermark-preview?text=云天智慧&opacity=0.1&spacing=100&size=24")
            assert wm_resp.status_code == 200
            assert wm_resp.headers["content-type"].startswith("image/png")
            assert wm_resp.content.startswith(b"\x89PNG\r\n\x1a\n")

            # 5. Enable BOTH PPT and Video read-only links + custom brand watermark
            put_resp = auth_client.put(
                f"/api/distribution/policy/landppt/{seed_project_id}",
                json={
                    "watermark_enabled": True,
                    "watermark_text": "云天智慧专属",
                    "watermark_opacity": 0.11,
                    "watermark_spacing": 95,
                    "watermark_size": 24,
                    "share_ppt_enabled": True,
                    "share_video_enabled": True,
                    "pointer_enabled": True,
                    "pointer_shape": "hand",
                },
            )
            assert put_resp.status_code == 200
            policy = put_resp.json()["policy"]
            ppt_token = policy["share_ppt_token"]
            vid_token = policy["share_video_token"]
            assert ppt_token and vid_token and ppt_token != vid_token
            assert policy["share_ppt_url"] == f"/s/ppt/{ppt_token}"
            assert policy["share_video_url"] == f"/s/video/{vid_token}"

            # 6. Zero-login anonymous access to BOTH public read-only links works!
            pub_ppt_html = anon_client.get(f"/s/ppt/{ppt_token}")
            assert pub_ppt_html.status_code == 200
            assert "核心价值总览" in pub_ppt_html.text
            assert "只读互动课件" in pub_ppt_html.text

            pub_ppt_json = anon_client.get(f"/api/public/share/ppt/{ppt_token}")
            assert pub_ppt_json.status_code == 200
            jdata = pub_ppt_json.json()
            assert jdata["pointer_enabled"] is True
            assert len(jdata["slides"]) == 1
            assert len(jdata["slides"][0]["actions"]) >= 2

            pub_wm = anon_client.get(f"/api/public/share/ppt/{ppt_token}/watermark.png")
            assert pub_wm.status_code == 200
            assert pub_wm.content.startswith(b"\x89PNG\r\n\x1a\n")

            pub_vid_html = anon_client.get(f"/s/video/{vid_token}")
            assert pub_vid_html.status_code == 200
            assert "云天智慧专属" in pub_vid_html.text
            assert 'controlsList="nodownload' in pub_vid_html.text

            pub_vid_stream = anon_client.get(f"/api/public/share/video/{vid_token}/stream")
            assert pub_vid_stream.status_code == 200
            assert pub_vid_stream.headers["content-type"].startswith("video/mp4")
            assert "inline" in pub_vid_stream.headers.get("content-disposition", "")
            assert len(pub_vid_stream.content) > 4_000

            # 7. Independent toggle: disable PPT link -> PPT 404 immediately, Video STILL 200!
            off_ppt = auth_client.put(
                f"/api/distribution/policy/landppt/{seed_project_id}",
                json={"share_ppt_enabled": False},
            )
            assert off_ppt.status_code == 200
            assert anon_client.get(f"/s/ppt/{ppt_token}").status_code == 404
            assert anon_client.get(f"/api/public/share/ppt/{ppt_token}").status_code == 404
            assert anon_client.get(f"/s/video/{vid_token}").status_code == 200

            # 8. Rotate video token -> old token 404 immediately, new token 200!
            rot = auth_client.put(
                f"/api/distribution/policy/landppt/{seed_project_id}",
                json={"rotate_video_token": True},
            )
            assert rot.status_code == 200
            new_vid_token = rot.json()["policy"]["share_video_token"]
            assert new_vid_token and new_vid_token != vid_token
            assert anon_client.get(f"/s/video/{vid_token}").status_code == 404
            assert anon_client.get(f"/s/video/{new_vid_token}").status_code == 200

            # 9. Disable Video link -> new token 404 immediately!
            off_vid = auth_client.put(
                f"/api/distribution/policy/landppt/{seed_project_id}",
                json={"share_video_enabled": False},
            )
            assert off_vid.status_code == 200
            assert anon_client.get(f"/s/video/{new_vid_token}").status_code == 404
            assert anon_client.get(f"/api/public/share/video/{new_vid_token}/stream").status_code == 404
    finally:
        with SessionLocal() as db:
            db.query(CoursewareSharePolicy).filter(
                CoursewareSharePolicy.user_id == user_id,
                CoursewareSharePolicy.target_id == seed_project_id,
            ).delete(synchronize_session=False)
            db.query(DigitalHumanJob).filter(DigitalHumanJob.id == seed_job_id).delete(synchronize_session=False)
            db.query(SpeechScript).filter(SpeechScript.project_id == seed_project_id).delete(synchronize_session=False)
            db.query(SlideData).filter(SlideData.project_id == seed_project_id).delete(synchronize_session=False)
            db.query(Project).filter(Project.project_id == seed_project_id).delete(synchronize_session=False)
            db.query(UserSession).filter(UserSession.session_id == session_id).delete(synchronize_session=False)
            db.commit()
