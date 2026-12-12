"""Exercise the existing portal against both running local services."""

import argparse
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, urljoin

import pymupdf
from docx import Document
from docx.shared import Inches
from playwright.sync_api import expect, sync_playwright
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


def build_visual_source(output, illustration):
    path = output / "交付验收视觉测试资料.docx"
    document = Document()
    document.add_heading("项目交付验收", 0)
    document.add_paragraph(
        "这是演示验收流程的模拟资料。项目经理会前核对交付清单，会中确认验收指标，"
        "会后为每个行动项分配负责人。阻断项复查通过后方可签署交接。"
    )
    document.add_paragraph("复测通过率属于演示数据，签署条件由阻断项复查结果决定。")
    table = document.add_table(rows=0, cols=2)
    for phase, value in (("验收轮次", "复测通过率"), ("首轮", "62%"), ("复测", "78%"), ("终验", "91%")):
        first, second = table.add_row().cells
        first.text, second.text = phase, value
    document.add_paragraph("配图为 AI 生成的项目会议场景示意。")
    document.add_picture(str(illustration), width=Inches(5.5))
    document.save(path)
    return path


def run(base, executable, output, token_file, model=None, api_url=None, skill_theme=False, illustration=None,
        no_template=False, generation_mode=False):
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as w:
        browser = w.chromium.launch(executable_path=executable)
        context = browser.new_context(accept_downloads=True, viewport={"width":1440,"height":960})
        p = context.new_page()
        p.set_default_timeout(18000)
        p.add_init_script("""window.__seenLive={outline:0,frames:0};
          new MutationObserver(records=>{for(const record of records)for(const n of record.addedNodes){
            if(n.nodeType!==1)continue;
            if(n.closest('#local-ppt-live')&&location.hash.includes('pptGenSyllabus'))window.__seenLive.outline++;
            if(n.matches('iframe')&&n.closest('[data-live-canvas]'))window.__seenLive.frames++;
          }}).observe(document,{childList:true,subtree:true});""")
        p.goto(base)
        p.get_by_text("PPT制作",exact=True).click()
        p.get_by_text("上传文档", exact=True).click()
        filename = ("交付验收技能样稿.txt" if skill_theme else
                    "AI验收流程样稿.txt" if model else "交付验收工作安排.txt")
        upload = p.locator('input[type=file]').first
        if illustration:
            source = build_visual_source(output, illustration)
            filename = source.name
            upload.set_input_files(source)
        else:
            upload.set_input_files({
            "name":filename,"mimeType":"text/plain",
            "buffer":("会前核对交付清单。\n\n会中确认验收指标。\n\n会后分配行动项。"
                      + ("\n\n验收发现应按阻断项和可跟进事项分类。复查通过后请归档清单和签署记录。" if model else "")).encode()})
        expect(p.get_by_text(filename,exact=True)).to_be_visible()
        p.get_by_role("button",name="开始创作").click()
        expected_pages = 10
        p.get_by_role("button", name=re.compile(r"^页数")).click()
        p.get_by_role("button", name="精简（约10页）", exact=True).click()
        choose = p.get_by_role("button",name="生成 PPT",exact=True)
        p.get_by_text("生成大纲",exact=True).click()
        expect(choose).to_be_visible(timeout=480000 if model else 30000)
        auth = {"Authorization": "Bearer " + token_file.read_text(encoding="ascii").strip()}
        if api_url is None:
            redirect = context.request.get(urljoin(base, "/manage/"), max_redirects=0)
            api_url = redirect.headers["location"].removesuffix("/manage/")
        draft_id = parse_qs(p.url.rsplit("?",1)[-1])["pptId"][0]
        outline = context.request.get(f"{api_url}/api/v1/projects/{draft_id}", headers=auth).json()["outline"]
        assert len(outline) == expected_pages
        target = p.get_by_text(outline[-1]["title"],exact=True).last
        target.click()
        target.hover()
        target.locator("..").get_by_role("button").click()
        field = p.locator("input:visible").last
        field.fill("交付验收行动表")
        field.press("Enter")
        expect(p.get_by_text("交付验收行动表", exact=True)).to_be_visible()
        if model: assert p.evaluate("window.__seenLive.outline")>0, "missing in-place outline"
        if skill_theme or generation_mode:
            p.get_by_role("button", name=re.compile("^生成方式")).click()
            library = p.get_by_role("dialog", name="生成方式与样板")
            layers = library.get_by_role("radio", name="分层可编辑")
            expect(layers).to_be_checked()
            library.get_by_role("radio", name="整页生图").check()
            expect(library.get_by_text("配图数量", exact=True)).not_to_be_visible()
            library.get_by_role("button", name="查看内页").click()
            zoom = p.get_by_role("dialog", name="整页生图预览")
            page = zoom.get_by_role("img")
            expect(page).to_have_attribute("alt", "潮汐夜车内页")
            expect(page).to_have_js_property("complete", True)
            assert page.evaluate("image => image.naturalWidth") > 0
            zoom.get_by_role("button", name="封面", exact=True).click()
            expect(page).to_have_attribute("alt", "潮汐夜车封面")
            zoom.get_by_role("button", name="关闭预览").click()
            layers.check()
        if skill_theme:
            library.get_by_role("button", name="Gorden 原生样板").click()
            cards = library.get_by_role("button",name=re.compile("^选择"))
            expect(cards).to_have_count(19)
            library.get_by_label("显示简约类").check()
            expect(cards).to_have_count(21)
            chosen = library.get_by_role("button",name="选择蓝灰酸性插画季度总结",exact=True)
            chosen.scroll_into_view_if_needed()
            expect(chosen.locator("img")).to_have_js_property("complete",True)
            assert chosen.locator("img").evaluate("img => img.naturalWidth") > 0
            chosen.click()
        elif generation_mode:
            library.get_by_label("少图", exact=True).check()
            library.get_by_role("button", name="确认选择").click()
            expect(p.get_by_role("button", name="生成方式 · 分层可编辑")).to_be_visible()
        choose.click()
        notes=p.get_by_placeholder("输入您的演讲稿...")
        p.wait_for_url(re.compile(r"/pptGenView\?id="),wait_until="commit",timeout=90000)
        if no_template or generation_mode:
            project_id = parse_qs(p.url.rsplit("?",1)[-1])["id"][0]
            project = context.request.get(f"{api_url}/api/v1/projects/{project_id}", headers=auth).json()
            assert project["template_id"] == "auto", project["template_id"]
            if generation_mode:
                assert project["visual_style"] == "auto" and project["illustration"] == "few"
                assert not project["full_page_image"]
        if model:
            project_id = parse_qs(p.url.rsplit("?",1)[-1])["id"][0]
            deadline = time.monotonic() + 580
            generation = None
            while time.monotonic() < deadline:
                reply = context.request.get(f"{api_url}/api/v1/jobs?project_id={project_id}", headers=auth)
                records = {job["kind"]: job for job in reply.json()["items"]}
                generation = records.get("generate")
                if generation and generation["status"] in {"completed", "failed", "partial", "cancelled"}:
                    break
                time.sleep(2)
            assert generation and generation["status"] == "completed", (generation or {}).get("error")
            assert generation["finished"] == expected_pages
            assert generation["result"]["model"] == records["outline"]["result"]["model"] == model
            if skill_theme:
                assert generation["result"]["authoring"]["mode"] == "template"
                assert not any(issue["severity"] == "error" for issue in generation["result"]["quality"])
                project = context.request.get(f"{api_url}/api/v1/projects/{project_id}", headers=auth).json()
                assert project["template_id"] == "gorden-quarterly-illust"
                assert all(s["native_copy"]["template_id"] == project["template_id"] for s in project["slides"])
                if illustration:
                    assert project["slides"][0]["image"]
                    charts = [s["chart"] for s in project["slides"] if s["chart"]]
                    assert len(charts) == 1 and charts[0]["values"] == [62, 78, 91], charts
            print("Verified both AI jobs used", model, flush=True)
            assert p.evaluate("window.__seenLive.frames")>0, "missing in-place live slide render"
            p.reload()
        expect(notes).to_have_value(re.compile(".+"),timeout=90000)
        note="验收期间逐项记录交付结论。"
        notes.fill(note)
        slide_title = "项目交付验收计划"
        heading = p.frame_locator("iframe").first.locator("h1").first
        heading.dblclick()
        heading.fill(slide_title)
        heading.press("Tab")
        p.get_by_text("保存",exact=True).click()
        expect(p.get_by_text("保存成功",exact=True)).to_be_visible()
        target_url=p.url
        p.reload()
        expect(notes).to_have_value(note)
        expect(heading).to_have_text(slide_title)
        if illustration:
            photo = p.frame_locator("iframe").first.get_by_role("img")
            expect(photo).to_be_visible()
        p.screenshot(path=output / "portal-preview.png")
        for fmt, button_class in (("pptx", ".ppt-btn"), ("pdf", ".pdf-btn")):
            p.goto(target_url)
            expect(notes).to_have_value(note, timeout=15000)
            p.get_by_text("下载",exact=True).click()
            with p.expect_download(timeout=120000) as event:
                p.locator(".action-btn" + button_class).click()
            event.value.save_as(output/("portal."+fmt))
        ppt=Presentation(output/"portal.pptx")
        assert len(ppt.slides) == expected_pages and note in ppt.slides[0].notes_slide.notes_text_frame.text
        assert slide_title in "".join(ppt.slides[0]._element.xpath(".//a:t/text()"))
        assert len(ppt.slides[0].shapes) >= 4
        if illustration:
            assert any(shape.shape_type == MSO_SHAPE_TYPE.PICTURE for shape in ppt.slides[0].shapes)
            editable = [shape.chart for slide in ppt.slides for shape in slide.shapes if shape.has_chart]
            assert len(editable) == 1
            assert list(editable[0].series[0].values) == [62, 78, 91]
            assert [cat.label for cat in editable[0].plots[0].categories] == ["首轮", "复测", "终验"]
        with pymupdf.open(output/"portal.pdf") as pdf:
            contents = re.sub(r"\s+", "", "".join(pg.get_text() for pg in pdf))
            assert len(pdf) == expected_pages and slide_title in contents
            if not skill_theme:
                assert all(text in contents for text in ("交付清单", "交付验收行动表"))
            if illustration:
                assert pdf[0].get_images()
                assert all(text in contents for text in ("62%", "78%", "91%", filename))
        p.goto(base)
        p.get_by_text("我的PPT",exact=True).click()
        project = p.locator(".items-item").filter(has_text=filename).first
        project.locator(".items-item-main").click()
        with context.expect_page() as opened:
            p.get_by_text("编辑", exact=True).filter(visible=True).click()
        editor = opened.value
        expect(editor.get_by_placeholder("输入您的演讲稿...")).to_have_value(note, timeout=15000)
        expected_id = parse_qs(target_url.rsplit("?",1)[-1])["id"]
        assert parse_qs(editor.url.rsplit("?",1)[-1])["id"] == expected_id
        print("Verified document upload, outline edit, slide edit, exports, and history:", target_url, flush=True)

        if not skill_theme:
            p.goto(base)
            p.get_by_text("PPT制作", exact=True).click()
            topic = "新员工交付流程培训"
            p.get_by_placeholder(re.compile("输入您想要生成 PPT 的主题")).fill(topic)
            p.get_by_role("button", name="开始创作").click()
            p.get_by_text("生成大纲", exact=True).click()
            expect(p.get_by_role("button",name="生成 PPT",exact=True)).to_be_visible(timeout=480000 if model else 30000)
            expect(p.get_by_text(topic, exact=True).last).to_be_visible()
            print("Verified topic input and outline generation.", flush=True)

        manage = context.new_page()
        manage.goto(urljoin(base, "/manage/"))
        manage.get_by_label("访问令牌").fill(token_file.read_text(encoding="ascii").strip())
        manage.get_by_role("button", name="连接", exact=True).click()
        expect(manage.get_by_role("heading", name="生成任务", exact=True)).to_be_visible()
        manage.get_by_role("button", name="导出记录", exact=True).click()
        expect(manage.get_by_role("cell", name="PPTX", exact=True).first).to_be_visible()
        expect(manage.get_by_role("cell", name="PDF", exact=True).first).to_be_visible()
        manage.get_by_role("button",name="生成技能",exact=True).click()
        expect(manage.get_by_role("heading",name=re.compile("^GordenPPTSkill"))).to_be_visible()
        manage.get_by_role("button", name="PPT 项目", exact=True).click()
        manage.get_by_role("textbox", name="项目名称").fill(filename)
        manage.get_by_role("button", name="搜索", exact=True).click()
        expect(manage.get_by_role("cell", name=filename, exact=True).first).to_be_visible()
        manage.screenshot(path=output / "portal-management.png")
        print("Verified authenticated administration, search, export records, and template preview.", flush=True)
        browser.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--base-url",default="http://127.0.0.1:8080/")
    parser.add_argument("--browser",default=None)
    parser.add_argument("--output",type=Path,default=Path(".ppt-backend-data/前端验收"))
    parser.add_argument("--token-file", type=Path, default=Path(".ppt-backend-data/local-token.txt"))
    parser.add_argument("--model", help="Require this real model for both authoring stages.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--skill-theme", action="store_true", help="Verify a new skill theme and recipe.")
    modes.add_argument("--generation-mode", action="store_true", help="Inspect full-page images and switch back to editable layers.")
    parser.add_argument("--api-url")
    parser.add_argument("--illustration", type=Path, help="Exercise native charts and DOCX image extraction.")
    modes.add_argument("--no-template", action="store_true", help="Keep automatic layout and click Generate directly.")
    args=parser.parse_args()
    run(args.base_url, args.browser, args.output, args.token_file, args.model, args.api_url,
        args.skill_theme, args.illustration, args.no_template, args.generation_mode)
