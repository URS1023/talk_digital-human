"""Authenticated, isolated editor sessions and two-lane deck edits without providers."""
import asyncio
import base64
import io
from types import SimpleNamespace

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import select

from test_editor_document_service import documents  # noqa: F401
from landppt.auth.middleware import get_current_user_required
from landppt.database.models import Project, ProjectVersion, SlideData, SpeechScript
from landppt.services.slide.edit_agent import references
from landppt.services.slide.edit_agent.html_safety import compute_slide_html_hash
from landppt.services.slide.edit_agent.sessions import ChatMessage, ChatSession
from landppt.web.route_modules import slide_edit_agent_routes as routes

BASE = "/api/ai/slide-edit-agent"
URL = BASE + "/document-test"


def screenshot():
    file = io.BytesIO()
    Image.new("RGB", (64, 36), "teal").save(file, "PNG")
    return "data:image/png;base64," + base64.b64encode(file.getvalue()).decode()


@pytest_asyncio.fixture
async def editor(documents, monkeypatch):
    factory, original = documents
    monkeypatch.setattr(routes, "AsyncSessionLocal", factory)
    app = FastAPI()
    app.include_router(routes.router)
    user = SimpleNamespace(id=7, is_admin=True)
    app.dependency_overrides[get_current_user_required] = lambda: user
    state = SimpleNamespace(factory=factory, original=original, user=user, calls=[], charged=[],
                            fail=set(), blocked=None, active=0, peak=0, allow=True, inspect=False)

    async def provider(role):
        assert role == "vision_analysis"
        return None, {"provider": "offline-test"}

    async def enough(*args, **kwargs):
        return state.allow, 1, 10

    async def charge(*args, **kwargs):
        state.charged.append(args)
        return True, "ok"

    class Fake:
        async def run_agent(self, request, ppt, event_callback=None, **kwargs):
            state.calls.append(request)
            state.active += 1
            state.peak = max(state.peak, state.active)
            try:
                if state.blocked is not None:
                    await state.blocked.wait()
                if request.slideIndex in state.fail:
                    raise RuntimeError("private provider diagnostics")
                if event_callback:
                    await event_callback({"type": "thinking", "text": "private trace"})
                    await event_callback({"type": "tool_started", "tool": "set_text", "toolInput": {"secret": 1}})
                    await event_callback({"type": "run_finished", "status": "completed", "iterationsUsed": 1,
                                          "summary": '已完成 ' + chr(96)*3 + 'json {"x": 1}' + chr(96)*3})
                    return
                proposal = SimpleNamespace(html_content=f"<html><body><h1>第{request.slideIndex}页</h1></body></html>",
                    base_hash=compute_slide_html_hash(request.slideContent), changed=True,
                    validation=SimpleNamespace(valid=True))
                return SimpleNamespace(status="completed", iterations_used=1, proposal=proposal,
                                       summary="标题与正文重叠" if state.inspect else "已更新标题")
            finally:
                state.active -= 1

    monkeypatch.setattr(routes, "check_credits_for_operation", enough)
    monkeypatch.setattr(routes, "consume_credits_for_operation", charge)
    monkeypatch.setattr(routes, "SlideEditAgentService", Fake)
    monkeypatch.setattr(routes, "get_ppt_service_for_user", lambda uid: SimpleNamespace(get_role_provider_async=provider))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        state.client = client
        yield state


async def chat(editor, scope="slide", index=0):
    result = await editor.client.post(URL + "/sessions", json={"scope": scope, "index": index})
    assert result.status_code == 200, result.text
    return result.json()["active"]


async def context(editor, session):
    result = await editor.client.get(URL + "/deck", params={"session_id": session})
    assert result.status_code == 200, result.text
    return result.json()


async def batch(editor, session, action="edit", indices=None):
    result = await editor.client.post(URL + "/batches", json={"action": action, "instruction": "调整文案",
        "session_id": session, "indices": indices or [], "revision": (await context(editor, session))["revision"]})
    assert result.status_code == 200, result.text
    return result.json()


async def run(editor, job, i, source=None):
    if source is None:
        async with editor.factory() as db:
            source = await db.scalar(select(SlideData.html_content).where(SlideData.slide_index == i))
    return await editor.client.post(f"{URL}/batches/{job['id']}/pages/{i}",
        json={"screenshot": screenshot(), "html_content": source, "layout": ["overflow"]})


@pytest.mark.asyncio
async def test_history_reopen_memory_invalidation_and_isolation(editor, monkeypatch):
    session = await chat(editor)
    seen = []

    async def resolve(url, *, owner_id):
        seen.append((url, owner_id))
        return screenshot()

    monkeypatch.setattr(references, "resolve_local_image_data_url", resolve)
    local = "http://127.0.0.1:8000/api/image/view/example"
    body = {"sessionId": session, "projectId": "document-test", "slideIndex": 1, "slideContent": "unchanged canvas",
            "slideScreenshot": screenshot(), "userRequest": "用参考资料调整标题",
            "images": [{"name": "示意图", "url": local}], "references": [{"name": "notes.txt", "text": "正文"}]}
    for _ in range(2):
        response = await editor.client.post(BASE + "/stream", json=body)
        assert response.status_code == 200, response.text
        assert "private trace" not in response.text and "toolInput" not in response.text and "json {" not in response.text
    first, second = editor.calls
    assert not first._memory_hit and second._memory_hit
    assert second.chatHistory[-1]["content"] == "已完成" and len(second.chatHistory) == 2
    assert second.images[0]["url"] == screenshot() and seen == [(local, 7), (local, 7)]
    assert second.projectInfo["reference_documents"][0]["text"] == "正文"
    async with editor.factory() as db:
        row = await db.scalar(select(SlideData).where(SlideData.slide_index == 0))
        row.html_content = "external update"
        await db.commit()
    body["slideContent"] = "external update"
    assert (await editor.client.post(BASE + "/stream", json=body)).status_code == 200
    assert not editor.calls[-1]._memory_hit
    new = await chat(editor)
    assert new != session
    listing = (await editor.client.get(URL + "/sessions")).json()
    assert listing["active"] == new and not listing["messages"] and len(listing["sessions"]) == 2
    old = (await editor.client.get(URL + "/sessions", params={"session_id": session})).json()
    assert len(old["messages"]) == 6 and old["messages"][0]["attachments"] == ["示意图", "notes.txt"]
    assert "data:image" not in str(old) and "private trace" not in str(old)
    assert (await editor.client.get(URL + "/sessions", params={"session_id": session, "index": 1})).status_code == 404
    assert (await editor.client.post(BASE + "/stream", json={**body, "slideIndex": 2})).status_code == 409
    editor.user.id = 8
    assert (await editor.client.get(URL + "/sessions")).status_code == 404
    assert (await editor.client.post(BASE + "/stream", json=body)).status_code == 404


@pytest.mark.asyncio
async def test_document_extraction_and_invalid_local_references(editor, monkeypatch):
    from docx import Document
    from pptx import Presentation

    doc = Document()
    doc.add_paragraph("第一段中文")
    ppt = Presentation()
    slide = ppt.slides.add_slide(ppt.slide_layouts[0])
    slide.shapes.title.text = "第一段中文"
    for suffix, obj in [("docx", doc), ("pptx", ppt), ("md", None), ("txt", None)]:
        data = io.BytesIO()
        if obj:
            obj.save(data)
        else:
            data.write("第一段中文".encode())
        result = await editor.client.post(BASE + "/references", files={"file": ("notes." + suffix, data.getvalue())})
        assert result.status_code == 200 and "第一段中文" in result.json()["text"]
    for name, data in [("a.txt", b"   "), ("a.mp4", b"video"), ("a.docx", b"broken")]:
        assert (await editor.client.post(BASE + "/references", files={"file": (name, data)})).status_code == 422
    session = await chat(editor)
    body = {"sessionId": session, "projectId": "document-test", "slideIndex": 1,
            "slideContent": "unchanged canvas", "userRequest": "看图"}
    assert (await editor.client.post(BASE + "/stream", json=body)).status_code == 422
    for url in ("http://127.0.0.1:8000/path", "data:image/png;base64,NOTIMAGE"):
        response = await editor.client.post(BASE + "/stream", json={**body, "slideScreenshot": screenshot(),
                                                                   "images": [{"url": url}]})
        assert response.status_code == 422
    assert not editor.calls


@pytest.mark.asyncio
async def test_batch_real_snapshot_retry_rollback_and_no_external_overwrite(editor):
    session = await chat(editor, "all")
    job = await batch(editor, session)
    assert len(job["pages"]) == 2 and job["snapshot"]
    async with editor.factory() as db:
        saved = await db.get(ProjectVersion, job["snapshot"])
        assert saved.data["slides_data"][1]["html_content"] == "second canvas"
    editor.fail.add(2)
    results = await asyncio.gather(*(run(editor, job, i) for i in (0, 1)))
    assert [r.json()["status"] for r in results] == ["done", "failed"]
    assert "private provider" not in str(results[1].json())
    editor.fail.clear()
    assert (await run(editor, job, 1)).json()["changed"] is True
    assert (await run(editor, job, 0)).status_code == 409
    assert len(editor.charged) == 2
    path = f"{URL}/batches/{job['id']}/rollback"
    editor.user.id = 9
    assert (await editor.client.post(path)).status_code == 404
    editor.user.id = 7
    assert (await editor.client.post(path)).json()["restored"] == 2
    assert (await editor.client.post(path)).status_code == 409
    async with editor.factory() as db:
        rows = list(await db.scalars(select(SlideData).order_by(SlideData.slide_index)))
        assert [row.html_content for row in rows] == ["unchanged canvas", "second canvas"]
        assert not rows[0].is_user_edited
        assert (await db.scalar(select(Project))).slides_data[0]["custom"] == "keep"
    job = await batch(editor, session)
    await run(editor, job, 0)
    async with editor.factory() as db:
        (await db.scalar(select(SlideData).where(SlideData.slide_index == 0))).html_content = "manual"
        await db.commit()
    assert (await editor.client.post(f"{URL}/batches/{job['id']}/rollback")).status_code == 409


@pytest.mark.asyncio
async def test_all_pages_no_ten_page_cap_two_lanes_and_read_only_inspection(editor):
    async with editor.factory() as db:
        for i in range(2, 13):
            db.add(SlideData(project_id="document-test", slide_index=i, slide_id=f"s{i}", title="页",
                             content_type="content", html_content="<p>内容</p>"))
        await db.commit()
    session = await chat(editor, "all")
    job = await batch(editor, session, "review")
    assert len(job["pages"]) == 13 and not job["snapshot"]
    editor.blocked = asyncio.Event()
    editor.inspect = True
    tasks = [asyncio.create_task(run(editor, job, i)) for i in (0, 1)]
    try:
        async with asyncio.timeout(10):
            while editor.active != 2:
                await asyncio.sleep(.01)
        assert (await run(editor, job, 2)).status_code == 429
    finally:
        editor.blocked.set()
        outcome = await asyncio.gather(*tasks)
    assert editor.peak == 2
    assert all("内容溢出画布或容器" in r.json()["issues"] and "标题与正文重叠" in r.json()["issues"]
               for r in outcome)
    async with editor.factory() as db:
        assert (await db.scalar(select(SlideData).where(SlideData.slide_index == 0))).html_content == "unchanged canvas"
    selected = await chat(editor, "selected")
    small = await batch(editor, selected, "edit", [1])
    assert [p["index"] for p in small["pages"]] == [1]
    assert (await run(editor, small, 0)).status_code == 404
    editor.allow = False
    response = await run(editor, small, 1)
    assert response.json()["status"] == "failed" and "积分" in response.json()["message"]


@pytest.mark.asyncio
async def test_deck_structure_keeps_page_identity_outline_scripts_and_owner(editor):
    single = await chat(editor)
    session = await chat(editor, "all")

    async def change(op, source, **options):
        return await editor.client.post(URL + "/structure", json={"session_id": session,
            "instruction": "更新结构", "operation": op, "source": source,
            "revision": (await context(editor, session))["revision"], **options})

    inserted = (await change("insert", 0, title="<b>安全标题</b>")).json()
    assert "&lt;b&gt;" in inserted["pages"][0]["html_content"]
    assert inserted["pages"][1]["slide_id"] == "stable-cover"
    moved = (await change("move", 1, target=2)).json()
    assert moved["outline"]["slides"][2]["content_points"] == ["原始要点"]
    after = (await change("delete", 0)).json()
    assert [item["page_number"] for item in after["pages"]] == [1, 2]
    assert after["pages"][1]["custom"] == "keep"
    assert (await editor.client.get(URL + "/sessions", params={"index": 1})).json()["active"] == single
    async with editor.factory() as db:
        assert (await db.scalar(select(SpeechScript))).slide_index == 1
        assert (await db.scalar(select(Project))).slides_html is None
        assert len((await db.scalars(select(ChatMessage).where(ChatMessage.session_id == session))).all()) == 6
    assert (await change("move", 1, target=9)).status_code == 422
    await change("delete", 0)
    assert (await change("delete", 0)).status_code == 422


@pytest.mark.asyncio
async def test_memory_hit_does_not_offer_or_repeat_read_slide_for_unchanged_page(monkeypatch):
    from landppt.services.slide.edit_agent import SlideEditAgentContext, SlideEditAgentRun, ToolProtocol
    from landppt.services.slide.edit_agent.schema import SlideEditAgentRequest
    request = SlideEditAgentRequest(projectId="same", slideIndex=1, slideContent="<h1>标题</h1>", userRequest="增加说明")
    request._memory_hit = True
    run = SlideEditAgentRun(SlideEditAgentContext.from_request(request), SimpleNamespace())
    adapter = run._build_adapter(ToolProtocol.NATIVE)
    assert "read_slide" not in [item["function"]["name"] for item in adapter._tools]
    async def unexpected(*args):
        pytest.fail("unchanged page must use the previous context")
    monkeypatch.setattr(run.toolbox, "aexecute", unexpected)
    result = await run._run_tool(adapter, SimpleNamespace(name="read_slide", arguments={}, id="read"), 1)
    assert result["reused"] and "标题" in result["data"]["html"]
    request._memory_hit = False
    assert "read_slide" in [item["function"]["name"] for item in run._build_adapter(ToolProtocol.NATIVE)._tools]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["view", "thumbnail"])
async def test_reference_images_are_resolved_only_for_the_requesting_owner(editor, monkeypatch, tmp_path, kind):
    from landppt.database.models import Artifact, User
    from landppt.services.image import image_service
    from landppt.services.storage import artifact_service

    monkeypatch.setattr(artifact_service, "AsyncSessionLocal", editor.factory)
    opened = []
    raw = base64.b64decode(screenshot().split(",")[1])
    path = tmp_path / "legacy.png"
    path.write_bytes(raw)

    async def stream(self, artifact):
        opened.append(artifact.user_id)
        yield raw

    async def cached(image_id):
        return SimpleNamespace(image_id=image_id, owner_user_id=7 if image_id == "legacy-mine" else 8,
                               filename="legacy.png", local_path=str(path))

    monkeypatch.setattr(artifact_service.ArtifactService, "open_stream", stream)
    monkeypatch.setattr(image_service, "get_image_service", lambda: SimpleNamespace(get_image=cached))
    async with editor.factory() as db:
        db.add(User(id=8, username="other-owner", password_hash="unused"))
        for uid, key in [(7, "mine"), (8, "another-owner")]:
            db.add(Artifact(id=f"gallery-{uid}", user_id=uid, task_id=key, artifact_type="image_cache",
                            storage_backend="local", storage_key=f"isolated/{key}", filename="ref.png",
                            content_type="image/png"))
        await db.commit()

    def images(key):
        return [{"name": "参考.png", "url": f"/api/image/{kind}/{key}"}]

    session = await chat(editor)
    body = {"sessionId": session, "projectId": "document-test", "slideIndex": 1, "slideScreenshot": screenshot(),
            "slideContent": "unchanged canvas", "userRequest": "看图"}
    for key in ("another-owner", "legacy-other"):
        response = await editor.client.post(BASE + "/stream", json={**body, "images": images(key)})
        assert response.status_code == 422
        assert not editor.calls and not opened and not editor.charged
    for key in ("mine", "legacy-mine"):
        response = await editor.client.post(BASE + "/stream", json={**body, "images": images(key)})
        assert response.status_code == 200
        assert editor.calls[-1].images[0]["url"] == screenshot()
    assert opened == [7]
    job = await batch(editor, await chat(editor, "all"), "review")
    endpoint = f"{URL}/batches/{job['id']}/pages/0"
    page = {"screenshot": screenshot(), "html_content": "unchanged canvas"}
    bad = await editor.client.post(endpoint, json={**page, "images": images("another-owner")})
    assert bad.status_code == 200 and bad.json()["status"] == "failed"
    assert len(editor.calls) == 2 and opened == [7]
    good = await editor.client.post(endpoint, json={**page, "images": images("mine")})
    assert good.status_code == 200 and good.json()["status"] == "done"
    assert len(editor.calls) == 3 and editor.calls[-1].images[0]["url"] == screenshot()
    assert opened == [7, 7]


@pytest.mark.parametrize(("raw", "expected"), [
    ('已修改标题。{"toolInput":{"color":"blue"}}', "已修改标题。"),
    ('已修正重叠[{"element":"#card"}]', "已修正重叠"),
    ("排版已更新<!DOCTYPE html><html><body>源文件</body></html>", "排版已更新"),
    ("已改写&lt;section&gt;源码&lt;/section&gt;", "已改写"),
    ("已检查第 [1, 2] 页，字号为 18", "已检查第 [1, 2] 页，字号为 18"),
    ("保留 x < 2 的条件", "保留 x < 2 的条件"),
    ("保留 x<y", "保留 x<y"),
    ("保留 x<y 的情况，且 z>0", "保留 x<y 的情况，且 z>0"),
    ("已移动图标<custom-icon class='logo'>源码", "已移动图标"),
    ("已修正标题<div class=", "已修正标题"),
    ('{"raw":"provider output"}', "本轮处理已完成"),
])
def test_editor_technical_output_never_leaks_into_stream_or_restored_history(raw, expected):
    from landppt.services.slide.edit_agent.sessions import readable_summary

    assert readable_summary(raw) == expected
    event = routes._public_editor_event({"type": "run_finished", "summary": raw})
    assert event["summary"] == expected
    assert ChatMessage(role="assistant", content=raw).public()["content"] == expected
    assert ChatMessage(role="user", content=raw).public()["content"] == raw


@pytest.mark.asyncio
async def test_history_keeps_names_for_all_ten_images_and_four_documents_without_payloads(editor):
    session = await chat(editor)
    images = [{"name": f"图片{i}.png", "url": screenshot()} for i in range(10)]
    documents = [{"name": f"讲义{i}.txt", "text": "附件原文不写入会话"} for i in range(4)]
    body = {"sessionId": session, "projectId": "document-test", "slideIndex": 1,
            "slideContent": "unchanged canvas", "userRequest": "检查这些资料", "slideScreenshot": screenshot(),
            "images": images, "references": documents}
    result = await editor.client.post(BASE + "/stream", json=body)
    assert result.status_code == 200 and len(editor.calls) == 1
    saved = (await editor.client.get(URL + "/sessions", params={"session_id": session})).json()
    assert saved["messages"][0]["attachments"] == [item["name"] for item in images + documents]
    assert "data:image" not in str(saved) and "附件原文不写入会话" not in str(saved)


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["html", "reorder", "other_session", "unreviewed", "no_report"])
async def test_repair_rejects_stale_or_unrelated_findings_before_snapshot_or_charge(editor, change):
    session = await chat(editor, "all")
    review = await batch(editor, session, "review")
    await run(editor, review, 0)
    if change != "unreviewed":
        await run(editor, review, 1)
    if change in ("html", "reorder"):
        async with editor.factory() as db:
            rows = list(await db.scalars(select(SlideData).order_by(SlideData.slide_index)))
            if change == "html":
                rows[1].html_content = "用户刚保存的新内容"
            else:
                # Identical rendered content must not disguise a different page identity.
                rows[0].slide_id, rows[1].slide_id = rows[1].slide_id, rows[0].slide_id
            await db.commit()
    if change == "other_session":
        session = await chat(editor, "all")
    before = await context(editor, session)
    calls, charges = len(editor.calls), len(editor.charged)
    body = {"action": "repair", "session_id": session, "indices": [0, 1], "instruction": "按报告修复",
            "revision": before["revision"], "issues": {"0": ["旧报告问题"], "1": ["旧报告问题"]}}
    if change != "no_report":
        body["review_id"] = review["id"]
    response = await editor.client.post(URL + "/batches", json=body)
    assert response.status_code == (404 if change == "other_session" else 409), response.text
    assert "体检" in response.json()["detail"]
    assert len(editor.calls) == calls and len(editor.charged) == charges
    assert (await context(editor, session))["revision"] == before["revision"]
    async with editor.factory() as db:
        assert not (await db.scalars(select(ProjectVersion))).all()
        assert len((await db.scalars(select(routes.deck.Batch))).all()) == 1


@pytest.mark.asyncio
async def test_repair_uses_the_persisted_report_and_can_undo_after_reopening(editor):
    session = await chat(editor, "selected")
    review = await batch(editor, session, "review", [0])
    editor.inspect = True
    findings = (await run(editor, review, 0)).json()["issues"]
    assert "标题与正文重叠" in findings
    reopened = await context(editor, session)
    repaired = await editor.client.post(URL + "/batches", json={
        "action": "repair", "review_id": reopened["batch"]["id"], "session_id": session,
        "revision": reopened["revision"], "instruction": "按清单修复", "indices": [0],
        "issues": {"0": ["浏览器过期的旧描述"]},
    })
    assert repaired.status_code == 200, repaired.text
    job = repaired.json()
    assert job["snapshot"] and job["pages"][0]["issues"] == findings
    result = await run(editor, job, 0)
    assert result.json()["changed"] is True
    assert editor.calls[-1].projectInfo["layout_findings"] == findings
    response = await editor.client.post(f"{URL}/batches/{job['id']}/rollback")
    assert response.json()["restored"] == 1
    async with editor.factory() as db:
        assert (await db.scalar(select(SlideData).where(SlideData.slide_index == 0))).html_content == "unchanged canvas"


@pytest.mark.asyncio
async def test_offline_review_allows_only_pages_with_local_findings(editor):
    session = await chat(editor, "all")
    review = await batch(editor, session, "review")
    editor.fail.update({1, 2})
    with_issue = (await run(editor, review, 0)).json()
    without_issue = (await editor.client.post(f"{URL}/batches/{review['id']}/pages/1",
        json={"screenshot": screenshot(), "html_content": "second canvas"})).json()
    assert with_issue["status"] == without_issue["status"] == "failed"
    assert with_issue["issues"] == ["内容溢出画布或容器"] and not without_issue["issues"]
    body = {"action": "repair", "review_id": review["id"], "session_id": session,
            "revision": (await context(editor, session))["revision"], "instruction": "按本地体检结果修复"}
    invalid = await editor.client.post(URL + "/batches", json={**body, "indices": [0, 1]})
    assert invalid.status_code == 409 and "第 2 页" in invalid.json()["detail"]
    saved = await editor.client.post(URL + "/batches", json={**body, "indices": [0]})
    assert saved.status_code == 200 and saved.json()["pages"][0]["issues"] == with_issue["issues"]
    assert not editor.charged
    editor.fail.clear()
    assert (await run(editor, saved.json(), 0)).json()["changed"]
    assert len(editor.charged) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("another_session", [False, True])
async def test_two_lanes_are_shared_by_recent_batches_and_freed_after_cancellation(editor, another_session):
    session = await chat(editor, "all")
    first = await batch(editor, session, "review")
    second = await batch(editor, await chat(editor, "all") if another_session else session, "review")
    editor.blocked = asyncio.Event()
    tasks = [asyncio.create_task(run(editor, first, i)) for i in (0, 1)]
    try:
        async with asyncio.timeout(10):
            while editor.active < 2:
                await asyncio.sleep(.01)
        third = asyncio.create_task(run(editor, second, 1))
        tasks.append(third)
        async with asyncio.timeout(10):
            while not third.done() and editor.active == 2:
                await asyncio.sleep(.01)
        assert editor.peak == 2, "opening another report must not start a third model call"
        assert (await third).status_code == 429
        tasks[1].cancel()
        with pytest.raises(asyncio.CancelledError):
            await tasks[1]
        # An interrupted request must release its place even when the other page is still busy.
        retry = asyncio.create_task(run(editor, second, 1))
        tasks.append(retry)
        async with asyncio.timeout(10):
            while editor.active < 2 and not retry.done():
                await asyncio.sleep(.01)
        assert editor.active == 2
    finally:
        editor.blocked.set()
        await asyncio.gather(*tasks, return_exceptions=True)
    assert (await retry).json()["status"] == "done"
    assert editor.peak == 2 and len(editor.charged) == 2


@pytest.mark.asyncio
async def test_expired_batch_slots_do_not_block_other_projects_or_accept_late_results(editor, monkeypatch):
    session = await chat(editor, "all")
    job = await batch(editor, session, "review")
    now = routes.deck.time.time()
    monkeypatch.setattr(routes.deck, "time", SimpleNamespace(time=lambda: now))
    for index, source in enumerate(("unchanged canvas", "second canvas")):
        async with editor.factory() as db:
            await routes.deck.claim_page(db, 7, "document-test", job["id"], index,
                routes.deck.PageInput(screenshot=screenshot(), html_content=source))
    async with editor.factory() as db:
        db.add(Project(project_id="other", user_id=7, title="另一份", topic="主题", scenario="general",
                       status="completed", slides_data=[{"title": "首页", "html_content": "other"}]))
        await db.commit()
    url = BASE + "/other"
    other_chat = (await editor.client.post(url + "/sessions", json={"scope": "all"})).json()["active"]
    other_context = (await editor.client.get(url + "/deck", params={"session_id": other_chat})).json()
    other = (await editor.client.post(url + "/batches", json={"session_id": other_chat,
        "instruction": "另一个项目", "revision": other_context["revision"], "action": "review"})).json()
    response = await editor.client.post(f"{url}/batches/{other['id']}/pages/0",
        json={"screenshot": screenshot(), "html_content": "other"})
    assert response.json()["status"] == "done"
    previous = now
    now += routes.deck.PAGE_LEASE_SECONDS + 1
    retry = await batch(editor, session, "review")
    assert (await run(editor, retry, 0)).json()["status"] == "done"
    async with editor.factory() as db:
        assert not (await db.scalars(select(routes.deck.PageLease))).all()
        with pytest.raises(routes.HTTPException) as exc:
            await routes.deck.finish_page(db, 7, "document-test", job["id"], 1, previous, error="迟到的响应")
        assert exc.value.status_code == 409
    assert (await run(editor, job, 1)).json()["status"] == "done"


@pytest.mark.asyncio
async def test_reopened_batch_reads_only_watched_current_results_without_model_calls(editor, monkeypatch):
    session = await chat(editor, "all")
    job = await batch(editor, session)
    endpoint = f"{URL}/batches/{job['id']}"
    first = (await run(editor, job, 0)).json()
    assert first["changed"]
    now = routes.deck.time.time()
    monkeypatch.setattr(routes.deck, "time", SimpleNamespace(time=lambda: now))
    async with editor.factory() as db:
        await routes.deck.claim_page(db, 7, "document-test", job["id"], 1,
            routes.deck.PageInput(screenshot=screenshot(), html_content="second canvas"))
    editor.user.id = 9
    assert (await editor.client.get(endpoint + "?watch=0")).status_code == 404
    editor.user.id = 7
    status = await editor.client.get(endpoint)
    assert status.status_code == 200 and "html_content" not in status.text
    assert "no-store" in status.headers["cache-control"]
    assert status.json()["pages"][1]["status"] == "running"
    refreshed = (await editor.client.get(endpoint + "?watch=0&watch=1")).json()
    assert refreshed["pages"][0]["html_content"] == first["html_content"]
    assert refreshed["pages"][0]["slide_id"] == "stable-cover"
    assert "html_content" not in refreshed["pages"][1]
    async with editor.factory() as db:
        (await db.scalar(select(SlideData).where(SlideData.slide_index == 0))).html_content = "newer work"
        await db.commit()
    now += routes.deck.PAGE_LEASE_SECONDS + 1
    expired = (await editor.client.get(endpoint + "?watch=0&watch=1")).json()
    assert "html_content" not in expired["pages"][0] and expired["pages"][0]["stale"]
    assert expired["pages"][1]["status"] == "pending"
    assert (await context(editor, session))["batch"]["pages"][1]["status"] == "pending"
    assert len(editor.calls) == len(editor.charged) == 1


@pytest.mark.asyncio
async def test_restored_batch_requires_the_named_attachments_before_using_compute(editor):
    session = await chat(editor, "selected")
    files = ["封面.png", "主题.txt"]
    body = {"action": "edit", "instruction": "按图片和教案修改",
            "session_id": session, "indices": [0], "attachments": files,
            "revision": (await context(editor, session))["revision"]}
    job = (await editor.client.post(URL + "/batches", json=body)).json()
    assert job["attachments"] == files
    reopened = (await context(editor, session))["batch"]
    assert reopened["attachments"] == files and reopened["id"] == job["id"]
    endpoint = f"{URL}/batches/{job['id']}/pages/0"
    page = {"screenshot": screenshot(), "html_content": "unchanged canvas"}
    image = {"name": "封面.png", "url": screenshot()}
    document = {"name": "主题.txt", "text": "这份正文只交给模型"}
    for missing in ({}, {"images": [image]}, {"images": [image], "references": [{**document, "name": "别的.txt"}]}):
        response = await editor.client.post(endpoint, json={**page, **missing})
        assert response.status_code == 409 and "附件" in response.json()["detail"]
    assert not editor.calls and not editor.charged
    assert (await context(editor, session))["batch"]["pages"][0]["status"] == "pending"
    result = await editor.client.post(endpoint, json={**page, "images": [image], "references": [document]})
    assert result.json()["changed"] and len(editor.calls) == len(editor.charged) == 1
    assert editor.calls[0].projectInfo["reference_documents"][0]["text"] == document["text"]
    assert editor.calls[0].images[0]["url"] == image["url"]
    persisted = str(await context(editor, session))
    assert "data:image" not in persisted and document["text"] not in persisted
