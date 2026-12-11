"""Run the complete authoring workflow in Chromium against the live PPT service."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pymupdf
from playwright.sync_api import expect, sync_playwright
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
TITLE = "团队周会复盘"
COVER = "高效周会行动指南"
SLIDE_TITLE = "高效周会行动方案"
NOTES = "请在会后 24 小时内更新责任人和截止时间。"


def run(base_url: str, token: str, output: Path, executable: str | None) -> None:
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as browser_tools:
        browser = browser_tools.chromium.launch(executable_path=executable, headless=True)
        page = browser.new_page(accept_downloads=True, viewport={"width": 1440, "height": 900})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base_url.rstrip("/") + "/studio/")
        page.get_by_label("访问令牌").fill(token)
        page.get_by_role("button", name="进入工作台").click()
        expect(page.get_by_role("heading", name="创作演示文稿")).to_be_visible()
        page.get_by_label("主题名称").fill(TITLE)
        page.get_by_label("创作要求").fill("面向项目负责人，说明会前准备、会中决策、会后跟进。")
        page.get_by_label("目标受众").fill("项目负责人")
        page.get_by_label("页数").fill("5")
        upload = page.get_by_label("上传参考资料")
        upload.set_input_files({
            "name": "周会参考资料.txt", "mimeType": "text/plain",
            "buffer": "会前确认参会人员与议题。\n\n会中记录决定与争议。\n\n会后发送纪要并明确负责人。".encode(),
        })
        expect(page.get_by_text("周会参考资料.txt", exact=True)).to_be_visible()
        expect(page.get_by_text("已提取 3 段")).to_be_visible()
        page.get_by_role("button", name="生成大纲", exact=True).click()
        expect(page.get_by_role("heading", name="编辑大纲", exact=True)).to_be_visible(timeout=155000)
        page.get_by_label("页面标题").fill(COVER)
        page.get_by_label("页面要点").fill("梳理会前、会中和会后职责\n明确产出和完成时间")
        page.get_by_role("button", name="第 3 页", exact=False).click()
        page.get_by_role("button", name="上移", exact=True).click()
        page.get_by_role("button", name="保存大纲", exact=True).click()
        page.locator("main").get_by_role("button", name="选择模板", exact=True).click()
        expect(page.get_by_role("heading", name="选择模板", exact=True)).to_be_visible()
        direct = page.get_by_role("button", name="不使用模板", exact=True)
        expect(direct).to_have_attribute("aria-pressed", "true")
        page.get_by_role("button", name="生成幻灯片", exact=True).click()
        expect(page.get_by_role("dialog", name="确认生成幻灯片")).to_be_visible()
        expect(page.get_by_text(re.compile(r"使用 5 点 · 可用"))).to_be_visible()
        page.get_by_role("button", name="确认生成", exact=True).click()
        expect(page.get_by_role("complementary", name="页面缩略图")).to_be_visible(timeout=450000)
        expect(page.get_by_role("button", name=f"第 1 页 {COVER}", exact=True)).to_be_visible()
        page.get_by_label("页面标题").fill(SLIDE_TITLE)
        page.get_by_label("副标题").fill("五页可执行的项目会议流程")
        page.get_by_label("演讲稿", exact=True).fill(NOTES)
        page.get_by_role("button", name="保存", exact=True).click()
        expect(page.get_by_text("改动已保存", exact=True)).to_be_visible()
        page.get_by_role("button", name="第 2 页", exact=False).click()
        page.get_by_role("button", name="添加表格", exact=True).click()
        page.get_by_label("表格数据").fill("动作|负责人\n发送议程|主持人\n发送纪要|记录人")
        page.get_by_role("button", name="应用到当前页", exact=True).click()
        expect(page.get_by_role("table")).to_contain_text("发送纪要")
        page.get_by_role("button", name="第 1 页", exact=False).click()
        page.get_by_role("button", name="预览", exact=True).click()
        displayed = page.get_by_role("img", name=SLIDE_TITLE)
        expect(displayed).to_be_visible()
        page.wait_for_function("document.getElementById('presentation-image').naturalWidth > 0")
        page.get_by_role("button", name="关闭对话框", exact=True).click()
        page.reload()
        expect(page.get_by_label("页面标题")).to_have_value(SLIDE_TITLE)
        expect(page.get_by_label("演讲稿", exact=True)).to_have_value(NOTES)
        page.screenshot(path=output / "workbench.png", full_page=True)
        for label, filename in [("PowerPoint · PPTX", "workbench.pptx"), ("PDF 文档", "workbench.pdf")]:
            page.get_by_role("button", name="导出", exact=True).click()
            page.get_by_role("radio", name=re.compile(re.escape(label))).check()
            with page.expect_download() as pending:
                page.get_by_role("button", name="下载文件", exact=True).click()
            artifact = pending.value
            assert artifact.suggested_filename.endswith(Path(filename).suffix), artifact.suggested_filename
            artifact.save_as(output / filename)
            expect(page.get_by_role("dialog")).not_to_be_visible()
        with pymupdf.open(output / "workbench.pdf") as pdf:
            assert len(pdf) == 5
            assert SLIDE_TITLE in pdf[0].get_text()
            assert "发送纪要" in pdf[1].get_text()
        pptx = Presentation(output / "workbench.pptx")
        assert len(pptx.slides) == 5
        assert any(shape.has_text_frame and shape.text == SLIDE_TITLE for shape in pptx.slides[0].shapes)
        assert pptx.slides[0].notes_slide.notes_text_frame.text == NOTES
        assert any(shape.has_table for shape in pptx.slides[1].shapes)
        page.set_viewport_size({"width": 390, "height": 844})
        expect(page.get_by_label("页面标题")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        project = parse_qs(urlsplit(page.url).query)["project"][0]
        assert not errors, errors
        browser.close()
    print(f"Verified browser workflow and five-page PPTX/PDF. Project: {project}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8010")
    parser.add_argument("--token-file", type=Path, default=ROOT / ".ppt-backend-data" / "local-token.txt")
    parser.add_argument("--output", type=Path, default=ROOT / ".ppt-backend-data" / "前端验收")
    parser.add_argument("--browser", help="Use an installed Chrome/Chromium executable instead of Playwright Chromium.")
    args = parser.parse_args()
    run(args.base_url, args.token_file.read_text(encoding="ascii").strip(), args.output, args.browser)
