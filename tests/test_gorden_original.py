import base64
import io
from pathlib import Path
from zipfile import ZipFile

import pymupdf
from PIL import Image
from pptx import Presentation

from ppt_backend import aipais, gorden
from ppt_backend.content import BUILTIN_TEMPLATES
from ppt_backend.models import Chart, ImagePlacement, NativeCopy, PageDesign, Slide
from ppt_backend.render import checks, editable_html, render


def test_original_background_and_editable_evidence_survive_export():
    raw=io.BytesIO()
    Image.new("RGB",(480,270),"#236544").save(raw,format="JPEG")
    art=ImagePlacement(asset_id="b"*32,alt_text="测试背景")
    design=PageDesign(layout="exhibit",formula=r"\frac{B-A}{A}",transition="push")
    slide=Slide(title="两期覆盖率",layout="content",design=design,background_image=art,
                chart=Chart(title="覆盖率",categories=["前期","本期"],values=[41,57],unit="%"),
                bullets=["观察：本期增加16个百分点。"],notes="比较口径相同。")
    theme=BUILTIN_TEMPLATES["auto"]
    art_bytes=aipais.image_bytes(None,{"b64_json":base64.b64encode(raw.getvalue()).decode()})
    images={art.asset_id:art_bytes}
    assert not [i for i in checks([slide],theme,"16:9") if i["severity"]=="error"]
    html=editable_html(slide,theme,"16:9",1)
    assert art.asset_id in html and 'data:image/png;base64,' in html
    file=render([slide],theme,"16:9",images,slide.title,"pptx")
    deck=Presentation(io.BytesIO(file))
    assert len(deck.slides)==1 and any(s.has_chart for s in deck.slides[0].shapes)
    with ZipFile(io.BytesIO(file)) as package:
        xml=package.read("ppt/slides/slide1.xml")
        assert b"<p:transition" in xml and b"<p:timing" in xml and xml.count(b"<p:pic>")==2
    with pymupdf.open(stream=render([slide],theme,"16:9",images,slide.title,"pdf"),filetype="pdf") as doc:
        assert len(doc)==1 and len(doc[0].get_images())==2
    assert "模式 C" in gorden.guidance()
    assert len(gorden.catalog())==21 and len(gorden.themes())==19


def test_native_source_page_can_repeat_with_independent_copy_and_an_editable_chart(tmp_path):
    from ppt_backend.content import slide_from_outline
    from ppt_backend.gorden_native import live_layout
    from ppt_backend.native_deck import build_native, native_editor

    key="gorden-top-thesis"
    theme=gorden.themes()[key]
    slide=Slide(title="交付验收",layout="content",design=PageDesign(layout="exhibit"),
                chart=Chart(title="完成项",categories=["初验","复验"],values=[4,7]))
    page=gorden.select_page(key,slide,2)
    field=gorden.title_slot(page)["slot_id"]
    slide.native_copy=NativeCopy(template_id=key,page=page["slide_number"],title_slot=field,
                                original_title=slide.title,texts={field:"初验"})
    updated=slide_from_outline(slide,slide)
    updated.title="复验"
    deck,regions=build_native(tmp_path,[slide,updated],theme,{},"验收")
    saved=Presentation(io.BytesIO(deck))
    for page,expected,slots in zip(saved.slides,["初验","复验"],regions):
        assert expected in page._element.xpath(".//a:t/text()")
        assert any(s.has_chart for s in page.shapes)
        assert any(r.field=="title" and r.value==expected for r in slots)
        assert "</head>" in native_editor(slots,"/preview.png")
    assert "实时文本" in live_layout(key,slide,2)({field:"实时文本"})


def test_two_paragraph_native_cover_clears_subtitle_after_title_edit(tmp_path):
    from ppt_backend.native_deck import build_native
    from ppt_backend.native_masters import powerpoint_pdf

    key="gorden-quarterly-illust"
    copy=NativeCopy(template_id=key,page=1,title_slot="s1_sh5_p0r0",original_title="验收",
                    texts={"s1_sh5_p0r0":"验收","s1_sh5_p1r0":"从会前核对到会后闭环","s1_sh3_p0r0":"核对交付物"})
    page=Slide(title="项目交付验收计划",layout="cover",native_copy=copy)
    deck,_=build_native(tmp_path,[page],gorden.themes()[key],{},page.title)
    with pymupdf.open(stream=powerpoint_pdf(deck),filetype="pdf") as pdf:
        spans=[s for b in pdf[0].get_text("dict")["blocks"] if b["type"]==0 for line in b["lines"] for s in line["spans"]]
        subtitle=next(s for s in spans if "核对交付物" in s["text"])
        headline=[s for s in spans if any(c in s["text"] for c in "项目验收从后环") and s is not subtitle]
        assert headline and max(s["bbox"][3] for s in headline)<subtitle["bbox"][1]
