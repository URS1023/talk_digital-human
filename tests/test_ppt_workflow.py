"""Integration coverage for the presentation authoring and export contract."""

from __future__ import annotations

import io
import json
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pymupdf
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from ppt_backend.ai import DesignReview, OutlineResponse, SlideResponse
from ppt_backend.content import slide_from_outline
from ppt_backend.main import create_app
from ppt_backend.models import Slide, Template, WebResult
from ppt_backend.native_deck import build_native
from ppt_backend.storage import Problem
from portal_ppt import PortalPPT, requested_pages

OWNER = "local-test-owner-token-at-least-24"
OTHER = "local-test-other-token-at-least-24"
API = "/api/v1"


class PptWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.directory)
        self.env = {"PPT_WORKSPACE_TOKENS": json.dumps({OWNER: "owner", OTHER: "other"}),
                    "PPT_MODEL_URL": "", "PPT_MODEL_NAME": "", "PPT_MODEL_PROVIDER": ""}
        self.enterContext(patch.dict(os.environ, self.env))
        self.client = self.enterContext(TestClient(create_app(self.root)))
        self.client.headers["Authorization"] = f"Bearer {OWNER}"

    def test_history_has_decodable_covers_before_and_after_a_draft_gains_an_outline(self):
        self.enterContext(patch.dict(os.environ, {"PPT_DATA_DIR": str(self.root)}))
        portal = PortalPPT("http://localhost", self.root, [])
        self.addCleanup(portal.http.close)
        self.enterContext(patch.object(portal, "api", side_effect=lambda route: self.response("GET", f"{API}/{route}").json()))
        project = self.response("POST", f"{API}/projects", 201, json={"title": "项目草稿"}).json()
        key = project["id"]
        portal.put(key, "project", {})
        def cover():
            row, = portal.history({})["rows"]
            path = row["previewUrl"].removeprefix(portal.origin)
            mime, content = portal.dispatch("GET", path, {}, b"", "")
            self.assertEqual(mime, "image/png")
            with Image.open(io.BytesIO(content)) as image:
                image.load()
                self.assertEqual(image.size, (960, 540))
            return content
        initial = cover()
        self.response("PATCH", f"{API}/projects/{key}", json={"revision": project["revision"], "outline": [{"title": "交付验收流程"}]})
        self.assertNotEqual(initial, cover())

    def test_native_template_exports_new_text_and_keeps_editable_shapes(self):
        directory = self.root / "native-skill-masters" / "style-presentations-review"
        directory.mkdir(parents=True)
        source = Presentation()
        page = source.slides.add_slide(source.slide_layouts[6])
        for name, value in (("title", "Sample only"), ("bullet0", "Sample point")):
            box = page.shapes.add_textbox(Inches(1), Inches(len(page.shapes) + 1), Inches(7), Inches(.5))
            box.name = name
            box.text = value
        source.save(directory / "master.pptx")
        model = Slide(layout="cover", title="ERP rollout", bullets=["Map site workflows first"])
        theme = Template(id="style-presentations-review", name="Native", background="#FFFFFF", foreground="#142037",
                         accent="#287369")
        data, _ = build_native(self.root, [model], theme, {}, model.title)
        output = Presentation(io.BytesIO(data))
        self.assertEqual(len(output.slides), 1)
        self.assertEqual([shape.text for shape in output.slides[0].shapes], [model.title, *model.bullets])

    def response(self, method, path, expected=200, **kwargs):
        result = self.client.request(method, path, **kwargs)
        self.assertEqual(result.status_code, expected, result.text[:2000] if result.status_code != expected else path)
        return result

    def wait_job(self, job):
        until = time.monotonic() + 18
        while time.monotonic() < until:
            status = self.response("GET", f"{API}/jobs/{job['id']}").json()
            if status["status"] in {"completed", "partial", "failed", "cancelled"}:
                return status
            time.sleep(0.03)
        self.fail(f"Job did not finish: {job['kind']}")

    def upload(self, filename, payload):
        return self.response("POST", f"{API}/assets", 201, files={"file": (filename, payload)}).json()

    def export(self, path, revision, format, **options):
        job = self.response("POST", f"{path}/exports", 202,
                            json={"revision": revision, "format": format, **options}).json()
        done = self.wait_job(job)
        self.assertEqual(done["status"], "completed", done)
        return self.response("GET", done["result"]["download_url"]).content

    def test_ten_page_replacement_preserves_web_evidence_and_selected_style(self):
        self.assertEqual([requested_pages(setting) for setting in ("精简", "标准", "长篇", "自定义：17页")],
                         [10, 20, 30, 17])
        source = WebResult(title="ERP 流程说明", url="https://example.com/erp",
                           snippet="试点用同一份物料清单核对订单和库存。", date="2026-04-10")
        project = self.response("POST", f"{API}/projects", 201, json={
            "title": "ERP 的发展与未来", "page_count": 10, "web_research": True,
            "template_id": "auto",
        }).json()
        path = f"{API}/projects/{project['id']}"
        project = self.response("PATCH", path, json={
            "revision": project["revision"], "slides": [{"title": f"旧稿 {i}"} for i in range(6)],
        }).json()
        outline_attempts = 0

        def structured_fixture(schema, instructions, brief, tokens, on_text=None):
            nonlocal outline_attempts
            if schema is OutlineResponse:
                outline_attempts += 1
                if outline_attempts == 1:
                    raise Problem(502, "model_truncated", "retry fixture")
                self.assertEqual(brief["pages"], 10)
                self.assertEqual(brief["sources"][0]["url"], source.url)
                return schema(pages=[{"title": f"ERP 试点的第 {i + 1} 项检查",
                                      "layout": "content", "source_numbers": [1],
                                      "bullets": ["核对订单与库存所用的物料清单。"]} for i in range(10)])
            if schema is DesignReview: return schema(findings=[])
            self.assertEqual(brief["web_sources"][0]["url"], source.url)
            return schema(design={"layout":"timeline"},subtitle="以同一物料口径核对业务记录", visual="steps",
                          bullets=["选定流程：找出订单和库存记录所用的物料编号。",
                                   "测试：用同一份物料清单验证关联。", "复查：记录异常、责任人和处理结果。"],
                          notes="试点之前先核对物料编码，确保采购、库存和销售对同一条记录有相同理解。")

        with patch.dict(os.environ, {"PPT_MODEL_PROVIDER": "opencode"}), patch(
            "ppt_backend.ai.model_json", side_effect=structured_fixture
        ), patch("ppt_backend.jobs.metaso_key", return_value="fixture"), patch(
            "ppt_backend.jobs.search_web", return_value=[source]
        ) as search:
            job = self.response("POST", f"{path}/outline-jobs", 202,
                                json={"revision": project["revision"]}).json()
            self.assertEqual(self.wait_job(job)["result"]["research"]["sources"], 1)
            search.assert_called_once_with("ERP 的发展与未来", "fixture")
            project = self.response("GET", path).json()
            self.assertEqual(len(project["outline"]), 10)
            quote = self.response("POST", f"{path}/generation-quotes", 201,
                                  json={"revision": project["revision"], "replace": True}).json()
            completed = self.wait_job(self.response("POST", f"{path}/generation-jobs", 202,
                                                    json={"quote_id": quote["id"]}).json())
            self.assertEqual(completed["status"], "completed", completed)
            self.assertEqual(completed["result"]["authoring"]["mode"], "original")
        project = self.response("GET", path).json()
        self.assertEqual(len(project["slides"]), 10)
        self.assertTrue(all(not p["title"].startswith("旧稿") for p in project["slides"]))
        self.assertEqual(outline_attempts, 2)
        with pymupdf.open(stream=self.export(path, project["revision"], "pdf"), filetype="pdf") as pdf:
            self.assertEqual(len(pdf), 10)
            self.assertIn(source.url, [link.get("uri") for link in pdf[1].get_links()])

    def test_model_enriches_each_approved_page_and_exports_editable_layout(self):
        source = self.upload("验收资料.txt", "验收要点：按照签字确认的清单交付。".encode())
        project = self.response("POST", f"{API}/projects", 201, json={
            "title": "验收流程", "page_count": 3, "source_ids": [source["id"]], "template_id": "auto",
        }).json()
        path = f"{API}/projects/{project['id']}"
        calls = []

        def structured_fixture(schema, instructions, brief, tokens, on_text=None):
            calls.append(schema)
            if schema is OutlineResponse:
                return schema(pages=[
                    {"title": title, "layout": layout, "bullets": ["按照签字确认的清单交付"], "source_numbers": [1]}
                    for title, layout in [("验收流程", "cover"), ("明确验收口径", "content"), ("落实交付责任", "summary")]
                ])
            if schema is DesignReview: return schema(findings=[])
            self.assertIs(schema, SlideResponse)
            return schema(design={"layout":"timeline"},subtitle="按清单验收并逐项记录", visual="timeline", bullets=[
                "对齐范围：用交付清单识别审核责任",
                "收集证据：归档测试记录与确认邮件",
                "确认签署：标明责任人、接手日期和验收结果",
            ], notes="先和接收方对照签字确认的清单，逐项明确验收方式。下一页将把这套规则转成实际的责任划分。")

        with patch.dict(os.environ, {"PPT_MODEL_PROVIDER": "opencode"}), patch(
            "ppt_backend.ai.model_json", side_effect=structured_fixture
        ):
            outline = self.response("POST", path + "/outline-jobs", 202, json={"revision": 1}).json()
            outline_result = self.wait_job(outline)["result"]
            self.assertEqual(outline_result["engine"], "configured_model")
            self.assertEqual(outline_result["skill"], "GordenPPTSkill · 模式 C 原创")
            project = self.response("GET", path).json()
            project["outline"][1]["title"] = "人工确认的验收口径"
            project = self.response("PATCH", path, json={
                "revision": project["revision"], "outline": project["outline"],
            }).json()
            generated = self.response("POST", path + "/generation-quotes", 201,
                                      json={"revision": project["revision"]}).json()
            job = self.response("POST", path + "/generation-jobs", 202, json={"quote_id": generated["id"]}).json()
            done = self.wait_job(job)
            self.assertEqual(done["status"], "completed")
            self.assertEqual(done["result"]["skill"], "GordenPPTSkill · 模式 C 原创")
            self.assertFalse(any(issue["severity"] == "error" for issue in done["result"]["quality"]))
        self.assertCountEqual(calls, [OutlineResponse]+[SlideResponse]*3+[DesignReview]*3)
        project = self.response("GET", path).json()
        page = project["slides"][1]
        self.assertEqual(page["title"], "人工确认的验收口径")
        self.assertEqual(page["visual"], "timeline")
        self.assertEqual(page["references"][0]["asset_id"], source["id"])
        ppt = Presentation(io.BytesIO(self.export(path, project["revision"], "pptx")))
        self.assertTrue(any("收集证据" in s.text for s in ppt.slides[1].shapes if s.has_text_frame))
        self.assertGreaterEqual(len(ppt.slides[1].shapes), 10)
        raw = self.export(path, project["revision"], "pdf")
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            self.assertIn("人工确认的验收口径", pdf[1].get_text().replace(" ", ""))

    def test_complete_authoring_export_and_workspace_isolation(self):
        docx = Document()
        docx.add_heading("会议工作说明", 0)
        docx.add_paragraph("会前发送议程。会中记录决定。会后确认负责人和截止时间。")
        source_file = io.BytesIO()
        docx.save(source_file)
        source = self.upload("会议说明.docx", source_file.getvalue())
        image_file = io.BytesIO()
        Image.new("RGB", (245, 150), "#B1C4EA").save(image_file, format="PNG")
        image = self.upload("参考图.png", image_file.getvalue())
        theme = self.response("POST", f"{API}/templates", 201, json={
            "name": "试点品牌", "background": "#FBFCFF", "foreground": "#142148", "accent": "#355ABD",
        }).json()
        project = self.response("POST", f"{API}/projects", 201, json={
            "title": "高效团队会议", "topic": "项目组周会", "page_count": 5,
            "source_ids": [source["id"]], "template_id": theme["id"],
        }).json()
        path = f"{API}/projects/{project['id']}"
        outline_request = {"revision": 1}
        headers = {"Idempotency-Key": "outline-key"}
        job = self.response("POST", f"{path}/outline-jobs", 202, json=outline_request, headers=headers).json()
        self.assertEqual(self.response("POST", f"{path}/outline-jobs", 202,
                                       json=outline_request, headers=headers).json()["id"], job["id"])
        self.assertEqual(self.wait_job(job)["result"]["engine"], "local_rules")
        project = self.response("GET", path).json()
        self.assertEqual(len(project["outline"]), 5)
        self.assertTrue(any(page["references"] for page in project["outline"]))
        pages = project["outline"]
        pages[1], pages[2] = pages[2], pages[1]
        pages[0]["title"] = "周会闭环"
        project = self.response("PATCH", path, json={"revision": project["revision"], "outline": pages}).json()
        quote = self.response("POST", f"{path}/generation-quotes", 201, json={"revision": project["revision"]}).json()
        self.assertEqual(quote["credits"], 5)
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = list(pool.map(lambda _: self.response(
                "POST", f"{path}/generation-jobs", 202, json={"quote_id": quote["id"]},
            ).json(), range(4)))
        self.assertEqual(len({item["id"] for item in jobs}), 1)
        job = self.wait_job(jobs[0])
        self.assertEqual(job["charged"], 5, job["result"].get("failed"))
        event_text = self.response("GET", f"{API}/jobs/{job['id']}/events").text
        self.assertEqual(event_text.count("event: page\n"), 5)
        self.assertIn("event: completed\n", event_text)
        project = self.response("GET", path).json()
        self.assertEqual([p["id"] for p in project["slides"]], [p["id"] for p in pages])
        pages = project["slides"]
        pages[0]["notes"] = "人工编辑的中文演讲稿，请在会后 24 小时内更新共享清单。"
        pages[1]["table"] = {"headers": ["事项", "负责"], "rows": [["发布纪要", "项目经理"]]}
        pages[2]["chart"] = {"title": "用时对照", "categories": ["基准", "变化"], "values": [20, -4]}
        pages[3]["image"] = {"asset_id": image["id"], "alt_text": "浅蓝色会议示意图"}
        pages[4]["hidden"] = True
        edit_revision = project["revision"]
        project = self.response("PATCH", path, json={"revision": edit_revision, "slides": pages}).json()
        self.response("PATCH", path, 409, json={"revision": edit_revision, "title": "过期客户端"})
        revision = project["revision"]
        self.assertEqual(self.response("GET", f"{path}/checks").json()["revision"], revision)
        preview = self.response("GET", f"{path}/slides/{pages[0]['id']}/preview")
        self.assertEqual(Image.open(io.BytesIO(preview.content)).size, (960, 540))
        pptx = self.export(path, revision, "pptx", include_hidden=True)
        deck = Presentation(io.BytesIO(pptx))
        self.assertEqual(len(deck.slides), 5)
        self.assertEqual(deck.slides[0].notes_slide.notes_text_frame.text, pages[0]["notes"])
        self.assertTrue(any(shape.has_table for shape in deck.slides[1].shapes))
        self.assertTrue(any(shape.has_chart for shape in deck.slides[2].shapes))
        self.assertTrue(any("浅蓝色会议示意图" in shape._element.xml for shape in deck.slides[3].shapes))
        title_shape = next(shape for shape in deck.slides[0].shapes if shape.has_text_frame and shape.text == "周会闭环")
        title_shape.text = "再次编辑"
        copy = io.BytesIO()
        deck.save(copy)
        self.assertTrue(any(shape.has_text_frame and shape.text == "再次编辑"
                            for shape in Presentation(copy).slides[0].shapes))
        pdf = self.export(path, revision, "pdf")
        with pymupdf.open(stream=pdf, filetype="pdf") as exported:
            self.assertEqual(exported.page_count, 4)
            self.assertIn("周会闭环", exported[0].get_text())
        png = self.export(path, revision, "png", page_ids=[pages[0]["id"]])
        with ZipFile(io.BytesIO(png)) as images:
            self.assertEqual(images.namelist(), ["slide-01.png"])
        self.assertIn("更新共享清单", self.export(path, revision, "notes").decode())
        roundtrip = self.upload("工作坊.pptx", pptx)
        duplicate = self.response("POST", f"{API}/projects", 201, json={"title": "导入练习"}).json()
        imported = self.response("POST", f"{API}/projects/{duplicate['id']}/import-pptx",
                                 params={"asset_id": roundtrip["id"]}, json={"revision": 1}).json()
        self.assertEqual(len(imported["slides"]), 5)
        self.assertEqual(imported["slides"][0]["notes"], pages[0]["notes"])
        self.assertEqual(len(self.upload("演示.pdf", pdf)["data"]["chunks"]), 4)
        other = {"Authorization": f"Bearer {OTHER}"}
        self.response("GET", path, 404, headers=other)
        self.response("GET", f"{API}/assets/{image['id']}/download", 404, headers=other)
        self.response("GET", f"{API}/jobs/{job['id']}/events", 404, headers=other)
        self.assertEqual(self.response("GET", f"{API}/credits").json()["available"], 995)
        self.assertEqual(self.response("GET", f"{API}/credits", headers=other).json()["available"], 1000)
        self.response("DELETE", path, 204, params={"revision": revision})
        self.response("GET", path, 404)
        restored = self.response("POST", f"{path}/restore").json()
        self.assertEqual(restored["slides"][0]["notes"], pages[0]["notes"])
        self.response("POST", f"{path}/revisions/{edit_revision}/restore", json={"revision": revision})
        self.assertEqual(self.response("GET", path).json()["revision"], revision + 1)

    def test_stale_quote_and_shared_persistent_database(self):
        project = self.response("POST", f"{API}/projects", 201, json={"title": "重启验证"}).json()
        route = f"{API}/projects/{project['id']}"
        project = self.response("PATCH", route, json={"revision": 1, "outline": [{"title": "单页大纲"}]}).json()
        old = self.response("POST", f"{route}/generation-quotes", 201, json={"revision": 2}).json()
        self.response("PATCH", route, json={"revision": 2, "title": "重启后的项目"})
        self.response("POST", f"{route}/generation-jobs", 409, json={"quote_id": old["id"]})
        with TestClient(create_app(self.root), headers={"Authorization": f"Bearer {OWNER}"}) as restarted:
            quote = restarted.post(f"{route}/generation-quotes", json={"revision": 3}).json()
            job = restarted.post(f"{route}/generation-jobs", json={"quote_id": quote["id"]}).json()
            self.assertEqual(self.wait_job(job)["status"], "completed")
            self.assertEqual(restarted.get(route).json()["slides"][0]["title"], "单页大纲")

    def test_partial_generation_keeps_successful_pages_and_refunds_failed_units(self):
        project = self.response("POST", f"{API}/projects", 201, json={"title": "部分失败恢复"}).json()
        route = f"{API}/projects/{project['id']}"
        project = self.response("PATCH", route, json={"revision": 1, "outline": [
            {"title": "完成页"}, {"title": "待重试页"},
        ]}).json()
        failed_id = project["outline"][1]["id"]

        def fail_one(page, previous):
            if page.id == failed_id:
                raise Problem(422, "layout_failed", "Simulated page layout failure")
            return slide_from_outline(page, previous)

        def generate(revision, page_ids=None):
            quote = self.response("POST", f"{route}/generation-quotes", 201,
                                  json={"revision": revision, "page_ids": page_ids or []}).json()
            job = self.response("POST", f"{route}/generation-jobs", 202, json={"quote_id": quote["id"]}).json()
            return self.wait_job(job)

        with patch("ppt_backend.jobs.slide_from_outline", side_effect=fail_one):
            first = generate(project["revision"])
        self.assertEqual(first["status"], "partial", first)
        self.assertEqual(first["charged"], 1)
        self.assertEqual(first["result"]["failed"][0]["id"], failed_id)
        self.assertEqual(self.response("GET", f"{API}/credits").json()["available"], 999)
        final = generate(first["result"]["revision"], [failed_id])
        self.assertEqual(final["status"], "completed")
        self.assertEqual([s["title"] for s in self.response("GET", route).json()["slides"]], ["完成页", "待重试页"])
        self.assertEqual(self.response("GET", f"{API}/credits").json()["available"], 998)


if __name__ == "__main__":
    unittest.main()
