"""Render local LandPPT template packages with their upstream DOM exporter."""

from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

DATA = Path(__file__).resolve().parents[1] / ".ppt-backend-data"
LANDPPT = DATA / "references" / "LandPPT"
BUNDLE = LANDPPT / "src/landppt/web/static/js/dom-to-pptx.bundle.js"
EXAMPLES = {
    "style-landppt-technology": ("科技风", "订单从创建到履约的验证", (
        ("订单、仓储和财务使用同一套业务口径", "先固定订单号、批次和库存口径，再用实际单据检查出入库及对账。"),
        ("试点要保留逐笔核对记录", "在业务交接中核查物料、数量、责任人、版本和处理结果。遇到异常先登记复查。"),
        ("交接以复查证据和明确的回退条件为准", "为未关闭问题指定责任人，合成讲解时保留同一页面的讲稿和复查依据。"),
    )),
    "style-landppt-scroll": ("中式书卷风", "企业档案的形成与追溯", (
        ("一份档案应能回答谁、何时和依据什么", "按事件归集文件，将责任人、版本、签署与存放位置连接起来。"),
        ("文件归档与查阅依赖相同的索引", "把业务分类、保管期限和访问权限写入目录，通过样例核查原件与索引的对应关系。"),
        ("补录和修订需要保留原版本", "将复核结论与原始凭证一起留存。培训时用实例说明查阅、补录和回退的区别。"),
    )),
}


def page_html(source: str, title: str, brief: str, number: int, total: int) -> str:
    content = (
        '<section style="font-family:Microsoft YaHei;font-size:22px;line-height:1.65;max-width:1100px">'
        f'<p style="font-weight:700;margin-top:0">{escape(brief)}</p>'
        '<div style="display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-top:26px">'
        '<div><h2 style="font-size:24px">业务记录</h2><p>检查原始单据、关键字段、负责岗位和审批状态。'
        '将异常说明与原始记录放到同一个索引下。</p></div>'
        '<div><h2 style="font-size:24px">验证安排</h2><p>现场选取一项能回查的业务实例，确认对应证据由谁提供、'
        '谁能审阅，以及下一次复查在什么时候。</p></div></div>'
        '<p style="border-top:1px solid currentColor;padding-top:15px;font-size:17px">课后练习    选一份原始记录，写出定位、复核和归档的步骤。</p></section>'
    )
    values = {"main_heading": escape(title), "page_title": escape(title), "page_content": content,
              "current_page_number": str(number), "total_page_count": str(total)}
    source = re.sub(r"<script\b[^>]*>.*?</script>|<link\b[^>]*>", "", source, flags=re.I | re.S)
    source = re.sub(r"{{\s*(\w+)\s*}}", lambda match: values.get(match[1], ""), source)
    return source.replace("</head>", '<style>html,body{width:1280px!important;height:720px!important;overflow:hidden}</style></head>')


def main() -> None:
    with sync_playwright() as runtime:
        chrome = runtime.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        context = chrome.new_context(viewport={"width": 1280, "height": 720}, accept_downloads=True)
        context.route("http**", lambda route: route.abort())
        for id, (template, deck_title, slides) in EXAMPLES.items():
            source = json.loads((LANDPPT / "template_examples" / f"{template}.json").read_text(encoding="utf-8"))
            html = [page_html(source["html_template"], title, brief, i, len(slides))
                    for i, (title, brief) in enumerate(slides, 1)]
            tab = context.new_page()
            tab.set_content("".join(f'<iframe width="1280" height="720" style="border:0" srcdoc="{escape(page, quote=True)}"></iframe>'
                                    for page in html), wait_until="load")
            tab.add_script_tag(path=BUNDLE)
            folder = DATA / "native-skill-masters" / id
            folder.mkdir(parents=True, exist_ok=True)
            with tab.expect_download(timeout=120000) as file:
                tab.evaluate("""async ({name, notes}) => {
                    const pages = [...document.querySelectorAll('iframe')].map(frame => frame.contentDocument.body);
                    await window.domToPptx.exportToPptx(pages, {fileName:name + '.pptx', autoEmbedFonts:false, slideNotes:notes});
                }""", {"name": deck_title, "notes": [brief for _, brief in slides]})
            file.value.save_as(folder / "master.pptx")
            print(f"{id}: exported {len(slides)} slides through LandPPT", flush=True)
            tab.close()
        chrome.close()


if __name__ == "__main__":
    main()
