"""No live inference endpoints, real SQLite, real files, authenticated API contracts."""

import io
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from landppt.auth.middleware import get_current_admin_user, get_current_user_required
from landppt.digital_human import library, service
from landppt.digital_human.client import DigitalHumanError
from landppt.digital_human.models import (
    DigitalHumanAsset, DigitalHumanAvatarSetting, DigitalHumanJob, LocalAvatar, LocalVoice,
)
from landppt.digital_human.router import router


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (60, 32), "#11aadd").save(buf, format="PNG")
    return buf.getvalue()


def _audio():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wave_file:
        wave_file.setparams((1, 2, 16000, 0, "NONE", ""))
        wave_file.writeframes(bytes(16000))
    return buf.getvalue()


@pytest.fixture
def local(tmp_path, monkeypatch):
    db = create_engine(f"sqlite:///{(tmp_path / 'library.db').as_posix()}")
    for model in (LocalAvatar, LocalVoice, DigitalHumanAsset, DigitalHumanAvatarSetting, DigitalHumanJob):
        model.__table__.create(db)
    sessions = sessionmaker(bind=db)
    monkeypatch.setattr(library, "SessionLocal", sessions)
    monkeypatch.setattr(service, "SessionLocal", sessions)
    monkeypatch.setenv("LANDPPT_DIGITAL_HUMAN_LIBRARY_DIR", str(tmp_path / "library"))
    monkeypatch.setenv("LANDPPT_DIGITAL_HUMAN_DIR", str(tmp_path / "jobs"))
    monkeypatch.setattr(service, "AvatarStudioClient", Mock(side_effect=AssertionError("unexpected studio call")))
    current = SimpleNamespace(id=3, is_admin=False)

    def admin():
        if not current.is_admin:
            raise HTTPException(status_code=403)
        return current

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user_required] = lambda: current
    app.dependency_overrides[get_current_admin_user] = admin
    with TestClient(app, base_url="http://testserver/api/digital-human/") as client:
        yield client, current, sessions
    db.dispose()


def _upload(client, kind, *, public=False):
    voice = kind == "voices"
    route = "admin/library/" if public else ""
    reply = client.post(
        f"{route}{kind}/upload", files={"file": ("a.wav", _audio()) if voice else ("a.png", _png())},
        data={"name": "测试", "authorized": True, "ref_text": "欢迎试听"},
    )
    assert reply.status_code == 201, reply.text
    return reply.json()["item"]["id"]


def test_private_library_crud_and_range_stream_are_local(local):
    client, user, _ = local
    voice = _upload(client, "voices")
    avatar = _upload(client, "avatars")
    assert client.get(f"avatars/{avatar}/preview").content == _png()
    wav = client.get(f"voices/{voice}/preview", headers={"Range": "bytes=0-3"})
    assert wav.status_code == 206 and wav.content == b"RIFF"
    assert client.patch(f"voices/{voice}", json={"name": "新名称"}).json()["item"]["name"] == "新名称"
    config = {"name": "形象", "green_screen": True, "default_voice_id": voice}
    assert client.patch(f"avatars/{avatar}", json=config).status_code == 200
    row = client.get("avatars").json()["items"][0]
    assert row["green_screen"] and row["default_voice_id"] == voice and row["owned"]
    assert not {"file_path", "remote_asset_id", "reference_text"}.intersection(row)
    user.id = 4
    assert client.get("voices").json()["items"] == []
    assert client.get(f"avatars/{avatar}/preview").status_code == 404
    assert client.patch(f"voices/{voice}", json={"name": "其他人"}).status_code == 404
    assert client.request("DELETE", "avatars", json={"ids": [avatar]}).status_code == 404
    private_avatar = _upload(client, "avatars")
    assert client.patch(f"avatars/{private_avatar}", json=config).status_code == 404
    user.id = 3
    assert client.request("DELETE", "voices", json={"ids": [voice]}).status_code == 200
    assert client.get(f"voices/{voice}/preview").status_code == 404
    assert client.get("avatars").json()["items"][0]["default_voice_id"] == ""
    assert client.request("DELETE", "avatars", json={"ids": [avatar, private_avatar]}).status_code == 404
    assert client.get(f"avatars/{avatar}/preview").status_code == 200
    assert client.request("DELETE", "avatars", json={"ids": [avatar]}).json()["removed"] == 1
    assert client.get("avatars").json()["items"] == []


def test_public_management_is_admin_only_and_overrides_are_personal(local):
    client, user, _ = local
    assert client.get("admin/library/voices").status_code == 403
    user.is_admin = True
    voice = _upload(client, "voices", public=True)
    avatar = _upload(client, "avatars", public=True)
    endpoint = f"admin/library/avatars/{avatar}"
    assert client.patch(endpoint, json={"name": "公共", "default_voice_id": voice}).status_code == 200
    assert client.get(f"{endpoint}/preview").content == _png()
    user.is_admin, user.id = False, 4
    assert client.get(f"{endpoint}/preview").status_code == 403
    assert client.delete(endpoint).status_code == 403
    assert client.get("avatars").json()["items"][0]["name"] == "公共"
    assert client.patch(f"avatars/{avatar}", json={"name": "仅我可见"}).status_code == 200
    assert client.patch(f"voices/{voice}", json={"name": "非法"}).status_code == 404
    assert client.request("DELETE", "voices", json={"ids": [voice]}).status_code == 404
    assert client.request("DELETE", "avatars", json={"ids": [avatar]}).status_code == 200
    assert client.get(f"avatars/{avatar}/preview").status_code == 404
    user.is_admin = True
    assert client.get(f"{endpoint}/preview").content == _png()
    user.is_admin, user.id = True, 3
    assert client.get("admin/library/avatars").json()["items"][0]["name"] == "公共"
    assert client.delete(endpoint).status_code == 200
    assert client.get("avatars").json()["items"] == []


def test_invalid_upload_does_not_leave_a_row_or_file(local):
    client, _, _ = local
    for kind, name in [("avatars", "wrong.png"), ("voices", "wrong.mp3"), ("avatars", "wrong.mov")]:
        bad = client.post(f"{kind}/upload", files={"file": (name, b"bad input")},
                          data={"name": "坏素材", "authorized": True, "ref_text": "原文"})
        assert bad.status_code == 422
        assert client.get(kind).json()["items"] == []
    assert not [p for p in library.library_root().rglob("*") if p.is_file()]


def test_mp3_playback_needs_no_node(local, tmp_path):
    client, _, _ = local
    path = tmp_path / "source.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.4", str(path)], check=True)
    response = client.post("voices/upload", files={"file": ("sample.mp3", path.read_bytes())},
                           data={"name": "音色", "authorized": True, "ref_text": "原文"})
    voice = response.json()["item"]["id"]
    audio = client.get(f"voices/{voice}/preview")
    assert audio.content == path.read_bytes() and audio.headers["content-type"].startswith("audio/")


def test_inference_offline_explains_fallback_and_creates_no_job(local, monkeypatch):
    client, _, sessions = local
    voice, avatar = _upload(client, "voices"), _upload(client, "avatars")
    monkeypatch.setattr(service, "AvatarStudioClient", Mock(side_effect=DigitalHumanError(503, "offline", "")))
    payload = {"voice_id": voice, "avatar_id": avatar, "pages": [{"script": "讲解"}]}
    for route, body in [("jobs", payload), ("voice-preview", {"voice_id": voice}), ("library/sync", {})]:
        reply = client.post(route, json=body)
        assert reply.status_code == 503 and "轻量 2D 讲师" in reply.json()["detail"]
    assert client.get(f"voices/{voice}/preview").content == _audio()
    with sessions() as db:
        assert db.query(DigitalHumanJob).count() == 0
        assert db.get(LocalVoice, voice).remote_asset_id is None


def test_inference_pushes_once_per_node_but_jobs_keep_local_ids(local, monkeypatch):
    client, _, sessions = local
    voice, avatar = _upload(client, "voices"), _upload(client, "avatars")
    node = Mock(base_url="https://node.invalid")
    node.get_json.return_value = {"status": "ok"}
    pushes = []

    def request(path, method, **kwargs):
        if path == "voices/preview":
            assert kwargs["json"]["voice_id"] == "voices-remote"
            return SimpleNamespace(content=_audio())
        kind = path.split("/")[0]
        pushes.append(kind)
        if kind == "voices":
            assert kwargs["data"]["ref_text"] == "欢迎试听"
        return Mock(json=lambda: {"id": f"{kind}-remote"})

    node.request.side_effect = request
    monkeypatch.setattr(service, "AvatarStudioClient", lambda: nullcontext(node))
    monkeypatch.setattr(service.digital_human_service, "_enqueue_job", lambda *args: None)
    assert client.post("voice-preview", json={"voice_id": voice}).content == _audio()
    payload = {"voice_id": voice, "avatar_id": avatar, "pages": [{"script": "讲解"}]}
    for _ in range(2):
        job = client.post("jobs", json=payload).json()["job"]
        assert job["avatar_id"] == avatar and job["voice_id"] == voice and "remote_ids" not in job["options"]
    assert pushes == ["voices", "avatars"]
    with sessions() as db:
        assert db.get(DigitalHumanJob, job["id"]).get_options()["remote_ids"]["avatar_id"] == "avatars-remote"
        assert len(db.get(LocalVoice, voice).remote_synced_hash) == 64
    duplicate = _upload(client, "voices")
    assert client.post("voice-preview", json={"voice_id": duplicate}).status_code == 200
    assert pushes == ["voices", "avatars"]
    node.base_url = "https://replacement.invalid"
    assert client.post("voice-preview", json={"voice_id": voice}).status_code == 200
    assert pushes == ["voices", "avatars", "voices"]


def test_sync_migrates_only_own_legacy_uploads_and_admin_presets(local, monkeypatch):
    client, user, sessions = local
    node = Mock(base_url="https://node.invalid")
    data = {"health": {"status": "ok"}, "voices": [], "avatars": [
        {"id": "mine", "source_type": "uploaded", "media_type": "image", "name": "我的形象"},
        {"id": "other", "source_type": "uploaded", "media_type": "image", "name": "其他用户"},
        {"id": "preset", "source_type": "builtin", "media_type": "image", "name": "预设"},
    ]}
    node.get_json.side_effect = data.__getitem__
    node.request.return_value = SimpleNamespace(content=_png(), headers={"content-type": "image/png"})
    monkeypatch.setattr(service, "AvatarStudioClient", lambda: nullcontext(node))
    with sessions() as db:
        db.add(DigitalHumanAsset(user_id=user.id, kind="avatars", asset_id="mine"))
        db.add(DigitalHumanAsset(user_id=8, kind="avatars", asset_id="other"))
        db.add(DigitalHumanAvatarSetting(user_id=user.id, asset_id="mine", config_json='{"name": "旧设置"}'))
        db.commit()
    assert client.post("library/sync").json()["imported"] == 1
    assert client.get("avatars").json()["items"][0]["name"] == "旧设置"
    user.is_admin = True
    assert client.post("library/sync").json()["imported"] == 1
    assert client.post("library/sync").json()["imported"] == 0
    assert node.request.call_count == 2
    assert client.patch("avatars/mine", json={"name": "新名称"}).status_code == 200
    assert client.get("avatars").json()["items"][0]["name"] == "新名称"
    assert client.get("avatars/other/preview").status_code == 404
    user.id = 5
    assert [a["id"] for a in client.get("avatars").json()["items"]] == ["preset"]
    assert client.delete("admin/library/avatars/preset").status_code == 200
    assert client.post("library/sync").json()["imported"] == 0
    assert client.get("avatars").json()["items"] == []


@pytest.mark.parametrize("shared", [False, True])
def test_avatar_patch_preserves_unspecified_fields_and_can_clear_binding(local, shared):
    client, user, _ = local
    user.is_admin = shared
    voice = _upload(client, "voices")
    avatar = _upload(client, "avatars", public=shared)
    path = f"avatars/{avatar}"
    config = {"name": "讲师", "green_screen": True, "default_voice_id": voice,
              "gender": "女", "description": "课程导入"}
    assert client.patch(path, json=config).status_code == 200
    named = client.patch(path, json={"name": "新名称"}).json()["item"]
    for key, value in {**config, "name": "新名称"}.items():
        assert named[key] == value
    assert client.patch(path, json={"green_screen": False}).status_code == 200
    saved = client.get("avatars").json()["items"][0]
    assert not saved["green_screen"] and saved["default_voice_id"] == voice
    assert client.patch(path, json={"default_voice_id": ""}).json()["item"]["default_voice_id"] == ""
    assert client.patch(path, json={"name": ""}).status_code == 422
    assert client.patch(path, json={}).status_code == 422
    if shared:
        original = client.get("admin/library/avatars").json()["items"][0]
        assert original["name"] == "测试" and not original["default_voice_id"]


def test_admin_media_links_work_even_after_personal_hide(local):
    client, user, _ = local
    user.is_admin = True
    for kind, filename, content in (("voices", "sample.wav", _audio()), ("avatars", "image.png", _png())):
        item = client.post(
            f"admin/library/{kind}/upload", files={"file": (filename, content)},
            data={"name": "公共", "authorized": True, "ref_text": "欢迎试听"},
        ).json()["item"]
        endpoint = f"admin/library/{kind}/{item['id']}"
        preview = f"/api/digital-human/{endpoint}/preview"
        assert item["preview_url"] == preview
        if kind == "avatars":
            assert client.request("DELETE", "avatars", json={"ids": [item["id"]]}).status_code == 200
            assert client.get(f"avatars/{item['id']}/preview").status_code == 404
        updated = client.patch(endpoint, json={"name": "改名"}).json()["item"]
        assert updated["preview_url"] == preview
        assert client.get("http://testserver" + updated["preview_url"]).content == content
        user.is_admin = False
        assert client.get("http://testserver" + preview).status_code == 403
        user.is_admin = True


def test_remote_sync_skips_malformed_and_private_rows_and_preserves_explicit_green(local, monkeypatch):
    client, user, sessions = local
    user.is_admin = True
    node = Mock(base_url="https://node.invalid")
    data = {"health": {"status": "ok"}, "voices": [
        None, {"id": [], "tts_provider": "qwen3_tts_local", "source_type": "cloned"},
        {"id": "voice", "source_type": "system_clone", "tts_provider": "qwen3_tts_local", "name": "讲解"},
    ], "avatars": [
        42, {"id": {}, "source_type": []}, {"id": "unknown", "source_type": {"type": "builtin"}},
        {"id": "broken", "source_type": "builtin", "gender": ["invalid"]},
        {"id": "other", "source_type": "uploaded"},
        {"id": "legacy-private", "source_type": "builtin"},
        {"id": "red", "source_type": "builtin", "name": "原绿幕讲师", "green_screen": False},
        {"id": "green", "source_type": "cloud_download", "name": "人像", "green_screen": True,
         "default_voice_id": "voice"},
    ]}
    node.get_json.side_effect = data.__getitem__
    downloads = []

    def download(path):
        downloads.append(path)
        voice = path.endswith("/audio")
        return SimpleNamespace(content=_audio() if voice else _png(),
                               headers={"content-type": "audio/wav" if voice else "image/png"})

    node.request.side_effect = download
    monkeypatch.setattr(service, "AvatarStudioClient", lambda: nullcontext(node))
    with sessions() as db:
        db.add(DigitalHumanAsset(user_id=8, kind="avatars", asset_id="legacy-private"))
        db.commit()
    summary = client.post("library/sync").json()
    assert summary == {"success": True, "imported": 3, "skipped": 1, "failed": 1}
    assert downloads == ["voices/voice/audio", "avatars/red/preview", "avatars/green/preview"]
    rows = {item["id"]: item for item in client.get("admin/library/avatars").json()["items"]}
    assert set(rows) == {"red", "green"}
    assert rows["red"]["green_screen"] is False and rows["green"]["green_screen"] is True
    assert rows["green"]["default_voice_id"] == "voice"
    assert client.get("avatars/legacy-private/preview").status_code == 404
    data["voices"] = {"error": "unavailable"}
    result = client.post("library/sync")
    assert result.status_code == 502 and "列表" in result.json()["detail"]
    assert client.get("voices/voice/preview").content == _audio()


def test_parallel_sync_downloads_a_public_asset_once_and_keeps_local_edits(local):
    client, user, _ = local
    user.is_admin = True
    gate = Barrier(2, timeout=10)
    node = Mock(base_url="https://node.invalid")

    def get_json(kind):
        if kind == "voices":
            return []
        gate.wait()
        return [{"id": "shared", "name": "原稿", "source_type": "builtin", "media_type": "image"}]

    node.get_json.side_effect = get_json
    node.request.return_value = SimpleNamespace(content=_png(), headers={"content-type": "image/png"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda uid: library.pull(node, uid, include_public=True), [3, 4]))
    assert sorted([first, second], key=lambda data: data["imported"]) == [
        {"imported": 0, "skipped": 1, "failed": 0}, {"imported": 1, "skipped": 0, "failed": 0},
    ]
    node.request.assert_called_once_with("avatars/shared/preview")
    assert len(list((library.library_root() / "avatars").iterdir())) == 1
    assert client.patch("admin/library/avatars/shared", json={"name": "本地版本"}).status_code == 200
    node.get_json.side_effect = lambda kind: [] if kind == "voices" else [{"id": "shared", "source_type": "builtin"}]
    assert library.pull(node, 3, include_public=True)["skipped"] == 1
    assert client.get("avatars").json()["items"][0]["name"] == "本地版本"
    assert node.request.call_count == 1


def test_sync_does_not_republish_an_uploaded_private_remote_id(local):
    client, user, _ = local
    avatar = _upload(client, "avatars")
    node = Mock(base_url="https://node.invalid")
    node.request.return_value = Mock(json=lambda: {"id": "private-remote"})
    assert library.push(node, user.id, "avatars", avatar)["id"] == "private-remote"
    node.request.reset_mock()
    node.get_json.side_effect = lambda kind: [] if kind == "voices" else [
        {"id": "private-remote", "source_type": "cloud_download"},
    ]
    user.id, user.is_admin = 8, True
    assert library.pull(node, user.id, include_public=True) == {"imported": 0, "skipped": 1, "failed": 0}
    node.request.assert_not_called()
    assert client.get("admin/library/avatars").json()["items"] == []
    assert client.get("avatars").json()["items"] == []


def test_sync_handles_another_worker_committing_during_download(local):
    client, user, _ = local
    user.is_admin = True
    node = Mock(base_url="https://node.invalid")
    meta = {"id": "shared", "source_type": "builtin", "name": "已存在"}
    node.get_json.side_effect = lambda kind: [meta] if kind == "avatars" else []

    def concurrent_import(path):
        assert path == "avatars/shared/preview"
        library.store(user_id=None, kind="avatars", name="另一进程已保存", filename="source.png",
                      raw=_png(), authorized=True, remote=meta, node_hash=library._node_hash(node))
        return SimpleNamespace(content=_png(), headers={"content-type": "image/png"})

    node.request.side_effect = concurrent_import
    assert library.pull(node, user.id, include_public=True) == {"imported": 0, "skipped": 1, "failed": 0}
    assert len(list((library.library_root() / "avatars").iterdir())) == 1
    assert client.get("admin/library/avatars").json()["items"][0]["name"] == "另一进程已保存"
    assert client.get("admin/library/avatars/shared/preview").content == _png()


def test_avatar_accepts_and_retains_builtin_edge_default_voice(local):
    from landppt.digital_human.speech import EDGE_VOICES

    client, _, _ = local
    edge_id = next(iter(EDGE_VOICES))
    reply = client.post(
        "avatars/upload",
        files={"file": ("a.png", _png())},
        data={"name": "内置音色测试", "authorized": True, "default_voice_id": edge_id},
    )
    assert reply.status_code == 201, reply.text
    avatar = reply.json()["item"]["id"]
    listed = client.get("avatars").json()["items"]
    assert listed[0]["id"] == avatar and listed[0]["default_voice_id"] == edge_id
    patched = client.patch(f"avatars/{avatar}", json={"name": "内置音色讲师", "default_voice_id": edge_id})
    assert patched.status_code == 200
    assert patched.json()["item"]["default_voice_id"] == edge_id
    assert client.get("avatars").json()["items"][0]["default_voice_id"] == edge_id
