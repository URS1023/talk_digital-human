"""Round-trip through the same authenticated project, editor and downstream APIs."""
import asyncio
import hashlib
import io
import uuid

import fitz
import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from sqlalchemy import select

from landppt.auth.auth_service import get_auth_service
from landppt.courseware import service
from landppt.database.database import SessionLocal, init_db
from landppt.database.models import Project, SlideData, SpeechScript, User
from landppt.main import app


@pytest.fixture()
def owner():
    asyncio.run(init_db(bootstrap_admin=True))
    with SessionLocal() as db:
        user = db.query(User).first()
        uid = user.id
        token = get_auth_service().create_session(db, user)
    with TestClient(app) as client:
        client.cookies.set("session_id", token)
        yield client, uid


def sample():
    prs = Presentation()
    for title in ["Opening", "Private", "Closing"]:
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = title
        slide.notes_slide.notes_text_frame.text = "讲稿 " + title
        if title == "Private":
            slide._element.set("show", "0")
    prs.core_properties.title = uuid.uuid4().hex
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def fake_pdf(raw):
    doc = fitz.open()
    deck = Presentation(io.BytesIO(raw))
    assert [slide.shapes.title.text for slide in deck.slides] == ["Opening", "Closing"]
    for slide in deck.slides:
        page = doc.new_page(width=800, height=600)
        page.insert_text((20, 45), slide.shapes.title.text)
    return doc.tobytes(), []


def test_import_edit_and_reopen(owner, monkeypatch):
    client, uid = owner
    monkeypatch.setattr("landppt.services.template_package.pptx_render.render_pdf", fake_pdf)
    raw = sample()
    response = client.post("/api/courseware/import/pptx", files={"file": ("讲义.pptx", raw)})
    assert response.status_code == 200, response.text
    links = response.json()
    pid = links["project_id"]
    assert links["studio_url"] == links["edit_url"] == f"/projects/{pid}/edit"
    assert links["video_url"] == f"/video-studio?source=landppt&project={pid}"
    editor = client.get(links["edit_url"])
    assert editor.status_code == 200 and '"page": "slides-editor"' in editor.text
    studio = client.get(f"/projects/{pid}/studio")
    assert studio.status_code == 200 and '"page": "courseware-studio"' in studio.text
    legacy = client.get(links["edit_url"] + "?workspace=studio&slide=second")
    assert str(legacy.url).endswith(f"/projects/{pid}/edit?slide=second")
    assert '"page": "slides-editor"' in legacy.text
    for mode in ("design", "export"):
        url = f"/projects/{pid}/page-tools?tool={mode}&slide=second"
        assert str(client.get(url).url).endswith(f"/projects/{pid}/edit?slide=second")
        tools = client.get(url, headers={"Sec-Fetch-Dest": "iframe"})
        assert tools.status_code == 200 and f'"nativeTool": "{mode}"' in tools.text
        assert 'id="workspaceData"' not in tools.text
    detail = client.get(f"/projects/{pid}")
    assert '"page": "project-detail"' in detail.text
    for old, new in (("exports", "/exports"), ("sources", "/project-sources")):
        redirected = client.get(f"/projects/{pid}/edit?workspace={old}")
        assert str(redirected.url).endswith(f"{new}?project={pid}")
        assert str(client.get(f"/image-gallery?tab={old}&project={pid}").url) == str(redirected.url)
    for page in ("presenters", "resources", "template-packages"):
        assert f'"page": "{page}"' in client.get("/" + page).text
    packages = client.get("/global-master-templates?tab=packages&project=" + pid)
    assert [hop.status_code for hop in packages.history] == [307]
    assert packages.url.path == "/template-packages" and dict(packages.url.params) == {"project": pid}
    assert '"page": "template-packages"' in packages.text
    with SessionLocal() as db:
        p = db.scalar(select(Project).filter_by(project_id=pid, user_id=uid))
        assert p.title == "讲义" and len(p.outline["slides"]) == 2
        assert [s.script_content for s in db.scalars(select(SpeechScript).filter_by(project_id=pid)
                .order_by(SpeechScript.slide_index))] == ["讲稿 Opening", "讲稿 Closing"]
        page = db.scalar(select(SlideData).filter_by(project_id=pid, slide_index=0))
        assert 0.12 < page.slide_metadata["ocr_regions"][0]["x"] < 0.2
        assert 'data-courseware-page' in page.html_content
        page.title = "修订后"
        db.commit()
    assert service.import_pptx(uid, "同一文件", raw) == pid
    with SessionLocal() as db:
        assert db.scalar(select(SlideData.title).filter_by(project_id=pid, slide_index=0)) == "修订后"
    assert client.post("/api/courseware/import/pptx", files={"file": ("旧.ppt", raw)}).status_code == 422
    assert client.post("/api/courseware/import/pptx", files={"file": ("空.pptx", b"")}).status_code == 422
    assert client.post("/api/courseware/from-image/missing").status_code == 404
    with TestClient(app) as anon:
        assert anon.post("/api/courseware/import/pptx", files={"file": ("a.pptx", raw)}).status_code == 401


def test_mixed_edit_and_publishing_share_the_same_pages(owner, monkeypatch):
    import base64
    from PIL import Image
    from landppt.courseware import editing
    from landppt.database.models import NarrationAudio

    client, uid = owner
    pid = service.create_deck(uid, "讲稿测试", [
        {"title": label, "html": f"<body><h1>{label}</h1></body>", "script": label + "稿"}
        for label in ["第一页", "第二页"]], source_kind="test", source_id=uuid.uuid4().hex)
    base = "/api/courseware/projects/" + pid
    start = client.get(base).json()
    first, second = start["slides"]
    assert start["version"] == 1
    with pytest.raises(Exception) as exc:
        editing.overview(uid + 98765, pid)
    assert exc.value.status_code == 404
    with SessionLocal() as db:
        for i in range(2):
            db.add(NarrationAudio(project_id=pid, slide_index=i, content_hash="same", voice="voice", file_path="test"))
        db.commit()
    img = io.BytesIO()
    Image.new("RGB", (480, 360), "white").save(img, format="PNG")
    data = "data:image/png;base64," + base64.b64encode(img.getvalue()).decode("ascii")
    insert = client.post(base + "/slides", json={"version": 1, "after": first["id"], "title": "图片测试", "image": data})
    assert insert.status_code == 200, insert.text
    sid = insert.json()["slide_id"]
    url = base + "/slides/" + sid
    assert client.patch(url, json={"version": 1, "script": "旧窗口"}).status_code == 409
    assert client.patch(url, json={"version": 2, "pointer_waypoints": [{"at": 1, "x": 2, "y": .3}]}).status_code == 422
    monkeypatch.setattr("landppt.courseware.vision.recognize", lambda png: [
        dict(x=.1, y=.1, w=.3, h=.2, text="图片测式", confidence=.79)])
    ocr = client.post(url + "/recognize", json={"version": 2})
    assert ocr.json()["regions"][0]["suggestion"] == "图片测试"
    patch = client.patch(url, json={"version": 3, "script": "看图片", "pointer_waypoints": [{"x": .4, "y": .5, "at": .2}],
                                    "layer": {"text": "示例 <script>", "rect": {"x": .1, "y": .1, "w": .5, "h": .1}}})
    assert patch.status_code == 200, patch.text
    revised = client.get(url).json()
    assert "&lt;script&gt;" in revised["html"] and revised["history"][0]["version"] == 3
    assert service.embedded_frame(revised["html"]) is None
    studio = client.get(f"/api/digital-human/sources/landppt/{pid}/slides").json()["slides"]
    assert [s["script"] for s in studio] == ["第一页稿", "看图片", "第二页稿"]
    assert studio[1]["waypoints"][0]["x"] == .4
    preview = client.get("/api/distribution/preview/landppt/" + pid).json()["pages"]
    assert [s["script"] for s in preview] == ["第一页稿", "看图片", "第二页稿"]
    with SessionLocal() as db:
        assert sorted(db.scalars(select(NarrationAudio.slide_index).filter_by(project_id=pid))) == [0, 2]
    restore = client.patch(url, json={"version": 4, "restore": 3})
    assert restore.status_code == 200
    assert "data-courseware-layer" not in client.get(url).json()["html"]
    assert client.patch(url, json={"version": 5, "digest": "expired", "script": "过期稿"}).status_code == 409
    assert client.post(base + "/slides", json={"version": 5, "title": "矢量", "body": "大纲"}).status_code == 200
    assert [s["kind"] for s in client.get(base).json()["slides"]] == ["vector", "image", "vector", "vector"]
    assert client.patch(base + "/slides/" + second["id"], json={"version": 6, "script": "新稿"}).status_code == 200
    with SessionLocal() as db:
        assert list(db.scalars(select(NarrationAudio.slide_index).filter_by(project_id=pid))) == [0]


def test_redraw_only_changes_the_selected_rectangle():
    import base64
    from PIL import Image
    from landppt.courseware.editor_routes import compose_preview
    from landppt.banana_slides.gpt_image_client import build_alpha_mask_from_normalized_bboxes

    im = Image.new("RGB", (120, 90), "white")
    output = io.BytesIO()
    Image.new("RGB", (20, 25), "blue").save(output, format="PNG")
    mask = build_alpha_mask_from_normalized_bboxes(im.size, [dict(x1=.25, y1=.25, x2=.5, y2=.5)], expand_px=0)
    result = compose_preview(im, output.getvalue(), mask)
    with Image.open(io.BytesIO(base64.b64decode(result.split(",")[1]))) as preview:
        assert preview.getpixel((34, 30)) == (0, 0, 255)
        assert preview.getpixel((29, 30)) == (255, 255, 255)


def test_image_sources_keep_library_placement_and_selected_order(owner, tmp_path, monkeypatch):
    from PIL import Image
    from landppt.banana_slides.models import BananaPage, BananaProject
    from landppt.database.models import ProjectLibraryPreference
    from landppt.workspace_hub.assets import WorkspacePlacement
    from landppt.distribution.models import CoursewareSharePolicy

    client, uid = owner
    monkeypatch.setenv("LANDPPT_BANANA_SLIDES_DIR", str(tmp_path))
    source = str(uuid.uuid4())
    root = tmp_path / str(uid) / source
    root.mkdir(parents=True)
    ids = [str(uuid.uuid4()) for _ in range(2)]
    with SessionLocal() as db:
        book = BananaProject(id=source, user_id=uid, title="试作")
        db.add(book)
        db.add(CoursewareSharePolicy(user_id=uid, target_kind="banana", target_id=source,
                                     watermark_enabled=True, watermark_text="测试学校"))
        db.add(WorkspacePlacement(user_id=uid, kind="banana", asset_id=source,
                                  folder="课程A", is_pinned=True, is_favorite=True))
        for i, sid in enumerate(ids):
            name = f"{i}.png"
            Image.new("RGB", (120, 90), "red").save(root / name)
            book.pages.append(BananaPage(id=sid, order_index=i, title=f"页{i}", current_image_path=name))
        db.commit()
    result = client.post("/api/courseware/from-image/" + source)
    assert result.status_code == 200, result.text
    pid = result.json()["project_id"]
    with SessionLocal() as db:
        assert db.get(WorkspacePlacement, (uid, "landppt", pid)).folder == "课程A"
        pref = db.scalar(select(ProjectLibraryPreference).filter_by(project_id=pid))
        assert pref.is_pinned and pref.is_favorite
    base = "/api/courseware/projects/" + pid
    assert client.post(base + "/slides", json={"version": 1, "source_id": source, "page_ids": ids[::-1]}).is_success
    assert [s["title"] for s in client.get(base).json()["slides"]] == ["页0", "页1", "页1", "页0"]
    assert client.post("/api/courseware/from-image/" + source).json()["project_id"] == pid
    assert len(client.get(base).json()["slides"]) == 4
    def targets():
        return [item for item in client.get("/api/distribution/targets").json()["targets"]
                if item["target_id"] in {source, pid}]

    main, = targets()
    assert main["artwork_id"] == source and main["policy"]["watermark_text"] == "测试学校"
    with SessionLocal() as db:
        original = db.scalar(select(CoursewareSharePolicy).filter_by(user_id=uid, target_id=source))
        original.share_ppt_enabled, original.share_ppt_token = True, uuid.uuid4().hex
        db.commit()
    updated = {item["target_id"]: item for item in targets()}
    assert updated[source]["master_id"] == pid and updated[source]["policy"]["share_ppt_enabled"]
    assert not updated[pid]["policy"]["share_ppt_enabled"]
    revoke = client.put("/api/distribution/policy/banana/" + source, json={"share_ppt_enabled": False})
    assert revoke.is_success and len(targets()) == 1
    first = client.get(base).json()["slides"][0]
    url = base + "/slides/" + first["id"]
    assert client.patch(url, json={"version": 2, "script": "人工修订稿"}).is_success
    with SessionLocal() as db:
        source_page = db.get(BananaPage, ids[0])
        source_page.current_version_number = 2
        source_page.current_image_path = "new.png"
        Image.new("RGB", (120, 90), "blue").save(root / "new.png")
        db.commit()
    before = client.get(url).json()
    assert before["artwork_change"]["version"] == 2 and before["digest"] == first["digest"]
    assert client.patch(url, json={"version": 3, "source_version": 1}).status_code == 409
    assert client.patch(url, json={"version": 3, "source_version": 2}).is_success
    after = client.get(url).json()
    assert not after["artwork_change"] and after["digest"] != before["digest"]
    assert client.get(base).json()["slides"][0]["script"] == "人工修订稿"
    assert client.patch(url, json={"version": 4, "restore": 3}).is_success
    assert client.get(url).json()["digest"] == before["digest"]


def test_script_preview_uses_the_speech_role_without_overwriting_or_uploading_image(owner, monkeypatch):
    from PIL import Image
    from landppt.services.speech_script_service import SpeechScriptService, SpeechScriptResult, SlideScriptData

    client, uid = owner
    data = io.BytesIO()
    Image.new("RGB", (480, 270), "white").save(data, format="PNG")
    pid = service.create_deck(uid, "课堂", [{"title": "第一课", "script": "旧讲稿", "image_bytes": data.getvalue(),
                                      "metadata": {"ocr_regions": [{"text": "水循环"}]}}],
                              source_kind="test", source_id=uuid.uuid4().hex)
    base = "/api/courseware/projects/" + pid
    summary = client.get(base).json()
    first = summary["slides"][0]

    async def prepare(self):
        self.ai_provider = object()
        self.provider_settings = {"provider": "mock"}

    async def generate(self, deck, index, customization):
        assert self.user_id == uid and index == 0
        assert deck.slides_data[index]["html_content"] == "<p>水循环</p>"
        assert "两句话" in customization.custom_style_prompt and "待审" in customization.custom_style_prompt
        return SpeechScriptResult(success=True, scripts=[SlideScriptData(0, "第一课", "新的建议")])

    monkeypatch.setattr(SpeechScriptService, "initialize_async", prepare)
    monkeypatch.setattr(SpeechScriptService, "generate_single_slide_script", generate)
    url = base + "/slides/" + first["id"] + "/draft-script"
    body = {"version": 1, "digest": first["digest"], "instruction": "两句话", "current": "待审"}
    result = client.post(url, json=body)
    assert result.is_success, result.text
    assert result.json()["script"] == "新的建议"
    assert client.get(base).json() == summary
    assert client.post(url, json={**body, "version": 2}).status_code == 409


def test_original_editor_and_studio_share_history_and_block_stale_writes(owner):
    from landppt.courseware.editing import hash_markup

    client, uid = owner
    pid = service.create_deck(uid, "编辑历史", [{"html": "<p>初稿</p>", "script": "讲稿"}],
                              source_kind="test", source_id=uuid.uuid4().hex)
    base = "/api/courseware/projects/" + pid
    slide = client.get(base).json()["slides"][0]
    url = base + "/slides/" + slide["id"]
    old = f"/api/projects/{pid}/slides/0/save"
    body = {"html_content": "<p>编辑器修订</p>", "is_user_edited": True,
            "slide_data": {"slide_id": slide["id"], "canvas_digest": slide["digest"]}}
    response = client.post(old, json=body)
    assert response.is_success and response.json()["canvas_digest"] == hash_markup(body["html_content"])
    entry = client.get(url).json()
    assert entry["version"] == 2 and entry["history"][0]["version"] == 1
    assert client.patch(url, json={"version": 1, "script": "旧窗口改稿"}).status_code == 409
    assert client.post(old, json={**body, "html_content": "过期修改"}).status_code == 409
    assert client.patch(url, json={"version": 2, "restore": 1}).is_success
    assert client.get(url).json()["html"] == "<p>初稿</p>"


def test_deleting_and_reimporting_never_reactivates_a_published_deck(owner):
    from landppt.services.db_project_manager import DatabaseProjectManager
    from landppt.workspace_hub.assets import WorkspacePlacement

    client, uid = owner
    key = uuid.uuid4().hex
    def create():
        return service.create_deck(uid, "重新导入", [{"html": "<p>演示</p>"}], source_kind="test", source_id=key)
    pid = create()
    with SessionLocal() as db:
        db.add(WorkspacePlacement(user_id=uid, kind="landppt", asset_id=pid, folder="测试文件夹"))
        db.commit()
    path = "/api/distribution/policy/landppt/" + pid
    result = client.put(path, json={"share_ppt_enabled": True})
    assert result.is_success, result.text
    link = result.json()["policy"]["share_ppt_url"]
    assert client.get(link).is_success
    assert asyncio.run(DatabaseProjectManager().delete_project(pid, user_id=uid))
    assert create() == pid
    assert not client.get(path).json()["policy"]["share_ppt_enabled"]
    assert client.get(link).status_code == 404
    with SessionLocal() as db:
        assert db.get(WorkspacePlacement, (uid, "landppt", pid)) is None


def test_old_editor_insert_keeps_rows_ids_and_scripts_aligned(owner):
    """Insert must create the row before saveToServer writes every page by index."""
    import json

    client, uid = owner
    pid = service.create_deck(uid, "插入幻灯片", [
        {"title": f"原页 {i}", "html": f"<h2>原页 {i}</h2>", "script": f"讲稿 {i}"}
        for i in range(3)
    ], source_kind="test", source_id=uuid.uuid4().hex)
    with SessionLocal() as db:
        project = db.scalar(select(Project).filter_by(project_id=pid))
        # Real generated projects also keep this legacy JSON copy.
        project.slides_data = [
            {"slide_id": row.slide_id, "title": row.title, "html_content": row.html_content}
            for row in db.scalars(select(SlideData).filter_by(project_id=pid).order_by(SlideData.slide_index))
        ]
        db.commit()
    slides = client.get("/api/courseware/projects/" + pid).json()["slides"]
    assert len(slides) == 3 and all(slide["id"] and slide["digest"] for slide in slides)

    with SessionLocal() as db:
        project = db.scalar(select(Project).filter_by(project_id=pid))
        outline = json.loads(json.dumps(project.outline))
    new_id = "slide-insert-1"
    new_outline = {"page_number": 2, "title": "新幻灯片", "slide_id": new_id,
                   "slide_type": "content", "type": "content", "content_points": []}
    outline["slides"].insert(1, new_outline)
    for index, item in enumerate(outline["slides"]):
        item["page_number"] = index + 1
    response = client.post(f"/projects/{pid}/update-outline", json={
        "outline_content": json.dumps(outline, ensure_ascii=False),
        "operation": {"type": "insert", "slide_index": 1, "slide_id": new_id,
                      "slide_data": {"title": "新幻灯片", "slide_type": "content", "type": "content"}},
    })
    assert response.status_code == 200, response.text

    pages = [
        (slides[0]["id"], slides[0]["digest"], slides[0]["title"], "<h2>原页 0</h2>"),
        (new_id, None, "新幻灯片", "<h2>新页</h2>"),
        (slides[1]["id"], slides[1]["digest"], slides[1]["title"], "<h2>原页 1</h2>"),
        (slides[2]["id"], slides[2]["digest"], slides[2]["title"], "<h2>原页 2</h2>"),
    ]
    for index, (slide_id, digest, _, html) in enumerate(pages):
        body = {"html_content": html, "is_user_edited": True,
                "slide_data": {"slide_id": slide_id, "title": pages[index][2],
                               **({"canvas_digest": digest} if digest else {})}}
        saved = client.post(f"/api/projects/{pid}/slides/{index}/save", json=body)
        assert saved.status_code == 200, (index, saved.text)
        assert saved.json()["canvas_digest"] == hashlib.sha256(html.encode()).hexdigest()

    with SessionLocal() as db:
        rows = db.scalars(select(SlideData).filter_by(project_id=pid).order_by(SlideData.slide_index)).all()
        assert [(row.slide_index, row.slide_id, row.html_content) for row in rows] == [
            (0, slides[0]["id"], "<h2>原页 0</h2>"),
            (1, new_id, "<h2>新页</h2>"),
            (2, slides[1]["id"], "<h2>原页 1</h2>"),
            (3, slides[2]["id"], "<h2>原页 2</h2>"),
        ]
        scripts = db.scalars(select(SpeechScript).filter_by(project_id=pid).order_by(SpeechScript.slide_index)).all()
        assert [(script.slide_index, script.script_content) for script in scripts] == [
            (0, "讲稿 0"), (2, "讲稿 1"), (3, "讲稿 2")]
        project = db.scalar(select(Project).filter_by(project_id=pid))
        assert [item["title"] for item in project.outline["slides"]] == [page[2] for page in pages]
        assert [item["slide_id"] for item in project.slides_data] == [page[0] for page in pages]
        assert project.version > 1

    # A stale editor still holding the old page 2 must not overwrite the new page.
    stale = client.post(f"/api/projects/{pid}/slides/1/save", json={
        "html_content": "<h2>过期旧页</h2>", "is_user_edited": True,
        "slide_data": {"slide_id": slides[1]["id"], "canvas_digest": slides[1]["digest"]},
    })
    assert stale.status_code == 409
