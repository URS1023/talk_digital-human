"""Boot the actual application on loopback and exercise one browser against it.

The child owns a separate source tree, database, media paths and ephemeral port.
No dependency overrides, API fixtures, external requests or user accounts are used.
"""
from __future__ import annotations

import io
import logging
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import wave


def test_offline_product_boots_with_real_roles_media_and_editor(tmp_path):
    from scripts.verify_courseware_offline import child_environment

    source = Path(__file__).resolve().parents[1] / "src" / "landppt"
    work = tmp_path.resolve()
    shutil.copytree(source, work / "src" / "landppt",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env*", "*.db", "*.sqlite*"))
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(Path(__file__).resolve())],
        env=child_environment(work), cwd=work, capture_output=True, text=True, encoding="utf-8", timeout=180,
    )
    # The child reports phase names only. Never dump request payloads or browser cookies.
    marks = [line for line in result.stdout.splitlines() if line.startswith("verified ")]
    errors = [line for line in result.stderr.splitlines() if "test_c1_offline_startup.py" in line]
    assert result.returncode == 0, (marks, errors, result.stderr.splitlines()[-1].split(":")[0][:80] if result.stderr else "")
    assert marks == [f"verified {stage}" for stage in ("database", "admin", "creator", "library", "editor", "shutdown")]


def _expect(reply, status):
    assert reply.status_code == status, (reply.request.method, reply.request.url.path, reply.status_code)
    return reply


def _exercise(origin, app_config):
    import httpx
    from PIL import Image
    from playwright.sync_api import expect, sync_playwright

    from landppt.database.database import SessionLocal
    from landppt.database.models import Project, SlideData

    with sqlite3.connect("test.sqlite3") as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"dh_local_avatars", "dh_local_voices", "slide_ai_chat_sessions", "slide_ai_chat_messages",
            "slide_ai_edit_batches", "slide_ai_page_leases", "slide_ai_batch_attachments"} <= tables
    print("verified database", flush=True)

    creator = secrets.token_urlsafe(25)
    with httpx.Client(base_url=origin, trust_env=False, timeout=20) as client, sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        context = browser.new_context(base_url=origin, viewport={"width": 1440, "height": 900})
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/")
                      else route.abort())
        page = context.new_page()
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))

        def login(username, password):
            data = {"username": username, "password": password}
            _expect(client.post("/auth/login", data=data), 302)
            assert context.request.post("/auth/login", form=data, max_redirects=0).status == 302

        _expect(client.get("/health"), 200)
        login(app_config.bootstrap_admin_username, app_config.bootstrap_admin_password)
        for path in ("/admin", "/admin/assets", "/admin/operations", "/admin/users", "/ai-config"):
            _expect(client.get(path), 200)
        health = _expect(client.get("/admin/api/operations/health"), 200).json()
        assert health["nodes"]["avatar"] == health["nodes"]["mineru"] == "offline"
        page.goto("/admin")
        expect(page.get_by_role("heading", name="系统总览")).to_be_visible()
        expect(page.get_by_text("算力节点离线，不影响本地管理")).to_be_visible()
        expect(page.get_by_role("link", name="返回创作空间")).to_have_attribute("href", "/dashboard")
        user = _expect(client.post("/admin/api/users", json={"username": "offline_creator", "password": creator}), 200)
        owner = user.json()["user"]["id"]
        print("verified admin", flush=True)

        client.get("/auth/logout")
        context.request.get("/auth/logout", max_redirects=0)
        login("offline_creator", creator)
        for path in ("/admin/api/operations/health", "/api/config/all", "/ai-config"):
            _expect(client.get(path), 403)
        for path in ("/dashboard", "/projects", "/avatars", "/voices", "/my-customizations",
                     "/create/image2k?topic=rain", "/image-studio", "/distribution", "/video-studio"):
            _expect(client.get(path), 200)
        _expect(client.post("/api/ai/icons/generate-sheet", json={}), 422)
        assert _expect(client.get("/api/image-studio"), 200).json()["jobs"] == []
        page.goto("/image-studio")
        expect(page.get_by_role("heading", name="AI 生图台")).to_be_visible()
        expect(page.get_by_role("link", name="进入管理后台")).to_have_count(0)
        print("verified creator", flush=True)

        library = "/api/digital-human/"
        wav, png = io.BytesIO(), io.BytesIO()
        with wave.open(wav, "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            audio.writeframes(b"\0\0" * 48000)
        Image.new("RGB", (256, 256), "#20a090").save(png, "PNG")
        voice = _expect(client.post(library + "voices/upload",
            files={"file": ("sample.wav", wav.getvalue(), "audio/wav")},
            data={"name": "离线音色样例", "ref_text": "简单试听", "authorized": True}), 201).json()["item"]["id"]
        avatar = _expect(client.post(library + "avatars/upload",
            files={"file": ("teacher.png", png.getvalue(), "image/png")},
            data={"name": "离线讲师样例", "default_voice_id": voice, "green_screen": True,
                  "authorized": True}), 201).json()["item"]["id"]
        assert _expect(client.get(f"{library}avatars/{avatar}/preview"), 200).content == png.getvalue()
        assert _expect(client.get(f"{library}voices/{voice}/preview", headers={"Range": "bytes=0-3"}), 206).content == b"RIFF"
        page.goto("/avatars")
        expect(page.get_by_text("离线讲师样例", exact=True).first).to_be_visible()
        page.goto("/voices")
        expect(page.get_by_text("离线音色样例", exact=True).first).to_be_visible()
        print("verified library", flush=True)

        content = "<html><body><p>离线课件示例</p></body></html>"
        with SessionLocal() as db:
            db.add(Project(project_id="offline-deck", user_id=owner, title="离线示例", topic="测试",
                           scenario="general", status="completed",
                           slides_data=[{"slide_id": "first", "title": "第一页", "html_content": content}]))
            db.flush()
            db.add(SlideData(project_id="offline-deck", slide_index=0, slide_id="first",
                             title="第一页", html_content=content, content_type="content"))
            db.commit()
        base = "/api/ai/slide-edit-agent/offline-deck"
        session = _expect(client.post(base + "/sessions", json={"scope": "all"}), 200).json()["active"]
        deck = _expect(client.get(base + "/deck", params={"session_id": session}), 200).json()
        assert [p["id"] for p in deck["pages"]] == ["first"]
        job = _expect(client.post(base + "/batches", json={
            "session_id": session, "revision": deck["revision"], "action": "review",
            "instruction": "审查全页", "attachments": ["教案.txt"],
        }), 200).json()
        assert _expect(client.get(base + "/batches/" + job["id"]), 200).json()["attachments"] == ["教案.txt"]
        page.goto("/projects/offline-deck/edit")
        expect(page.locator("#slideFrame")).to_be_visible()
        page.get_by_text("全部页面", exact=True).click()
        expect(page.get_by_role("button", name="继续未处理页")).to_be_visible()
        expect(page.get_by_text("教案.txt", exact=True)).to_be_visible()
        assert not errors
        context.close()
        browser.close()
        print("verified editor", flush=True)


def _serve_isolated():
    root = Path.cwd().resolve()
    # Do not import the application at all if this file was launched in a live checkout.
    if (root / ".git").exists() or (root / ".env").exists() or (root / "test.sqlite3").exists():
        raise RuntimeError("expected an empty test directory")
    assert os.environ["DATABASE_URL"] == "sqlite:///" + (root / "test.sqlite3").as_posix()
    assert os.environ["LANDPPT_AVATAR_URL"] == os.environ["EDUSLIDE_MINERU_URL"] == "http://127.0.0.1:1"
    logging.disable(logging.CRITICAL)
    import uvicorn
    from landppt.core.config import app_config
    from landppt.main import app

    assert Path(sys.modules["landppt"].__file__).resolve().is_relative_to(root)
    assert app_config.database_url == os.environ["DATABASE_URL"]
    app_config.bootstrap_admin_enabled = True
    app_config.bootstrap_admin_username = "offline_admin"
    app_config.bootstrap_admin_password = secrets.token_urlsafe(25)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, lifespan="on"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 60
            while worker.is_alive() and not server.started and time.monotonic() < deadline:
                time.sleep(.05)
            assert server.started
            _exercise(origin, app_config)
        finally:
            server.should_exit = True
            worker.join(15)
        assert not worker.is_alive()
    print("verified shutdown", flush=True)


if __name__ == "__main__":
    _serve_isolated()
