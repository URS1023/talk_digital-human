"""Gorden's bundled template library (mode A) and original design guide (mode C)."""
from functools import lru_cache
from pathlib import Path
import json
import re
from importlib.util import spec_from_file_location,module_from_spec
from ppt_backend.models import Template

SKILL = "gorden-ppt-skill"
NAME = "GordenPPTSkill · 模式 C 原创"
ROOT = Path(__file__).with_name("skills") / "gorden-original"
VERSION = (ROOT / "VERSION").read_text("utf-8").strip()


@lru_cache
def catalog():
    records={}
    for row in (ROOT/"templates/INDEX.md").read_text("utf8").splitlines():
        match=re.match(r"\| `([a-z0-9-]+)` \| ([^|]+) \| (\d+) \| (.*?) \| (.*?) \|",row)
        if not match: continue
        slug,name,count,colors,desc=match.groups()
        folder=ROOT/"templates"/slug
        if not all((folder/f).is_file() for f in ("template.pptx","detail.json","preview.png")):continue
        tid="gorden-"+slug
        accent=re.search(r"#[0-9a-fA-F]{6}",colors)
        records[tid]={"folder":folder,"name":name.strip(),"count":int(count),"description":desc.replace("**",""),
                      "accent":accent[0] if accent else "#273B60","simple":slug in {"minimal-business-summary","geometric-summary"}}
    return records


def themes(include_simple=False):
    return {key:Template(id=key,name=rec["name"],accent=rec["accent"],foreground="#20304B",background="#FFFFFF")
            for key,rec in catalog().items() if include_simple or not rec["simple"]}


@lru_cache(maxsize=6)
def detail(key):
    return json.loads((catalog()[key]["folder"]/"detail.json").read_text("utf8"))


@lru_cache(maxsize=1)
def compiler():
    spec=spec_from_file_location("gorden_build_pptx",ROOT/"scripts/build_pptx.py")
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def page_options(key,slide):
    doc=detail(key)
    pages=[p for p in doc["pages"] if not p.get("auto_promo_flag") and p["slide_number"] not in doc.get("skip_pages",[])
           and p["role"]!="template_promo" and any(s.get("editable",True) for s in p["text_slots"])]
    role={"cover":"cover","summary":"ending","section":"section_divider","agenda":"agenda"}.get(slide.layout,"content")
    options=[p for p in pages if p["role"]==role] or [p for p in pages if p["role"]=="content"] or pages
    visuals={c["slide_number"] for c in doc.get("data_charts",[]) if isinstance(c,dict) and "slide_number" in c}
    useful=[p for p in options if (p["slide_number"] in visuals)==bool(slide.chart)]
    options=useful or options
    safe=[p for p in options if p["slide_number"] not in doc.get("shape_caution_pages",[])]
    options=safe or options
    return options


def select_page(key,slide,position):
    if slide.native_copy and slide.native_copy.template_id==key:
        doc=detail(key)
        for page in doc["pages"]:
            if page["slide_number"]==slide.native_copy.page and not page.get("auto_promo_flag") and page["role"]!="template_promo" and page["slide_number"] not in doc.get("skip_pages",[]):
                return page
    options=page_options(key,slide)
    return options[(position-1)%len(options)]


def slots(page):
    editable=[s for s in page["text_slots"] if s.get("editable",True) and s.get("max_chars",1)>0 and s.get("address")]
    return editable[:48]


def title_slot(page, *, legacy=False):
    items=slots(page)
    exact=next((s for s in items if s["slot_id"]==page.get("title_slot_id") and s.get("max_chars",1)>=5
                and s["role"] not in {"日期","页码"}),None)
    if legacy:
        return exact or max(items,key=lambda s:("标题" in s["role"] or "主标" in s["role"],
                            s.get("font_size_pt") or 0,s.get("max_chars",0)),default=None)
    candidates=[s for s in items if s["max_chars"]>=6 and s["role"] not in {"日期","页码"}] or items
    return exact or max(candidates,key=lambda s:("标题" in s["role"] or "主标" in s["role"],
                        "顶部" in s.get("position",""),s.get("font_size_pt") or 0,s["max_chars"]),default=None)


@lru_cache
def native_guidance():
    source=(ROOT/"SKILL.md").read_text("utf8")
    return source.split("## 编辑铁律（所有模式通用）",1)[1].split("## 标准工作流",1)[0].strip()


def fit_native(slide,key,position,stream=None):
    from ppt_backend.ai import model_json
    from ppt_backend.models import Model, NativeCopy
    from pydantic import Field

    class Wording(Model):
        texts: dict[str,str] = Field(max_length=48)

    page=select_page(key,slide,position)
    items=slots(page)
    if not items:
        return slide
    title=title_slot(page)["slot_id"]
    brief={"topic":slide.title,"bullets":slide.bullets,"subtitle":slide.subtitle,"notes":slide.notes,
           "template":catalog()[key]["name"],"page_purpose":page.get("use_for"),"title_slot":title,
           "slots":[{"id":s["slot_id"],"role":s["role"],"position":s.get("position",""),"max_chars":s["max_chars"]} for s in items]}
    rules=("You are writing a Chinese PowerPoint using Gorden Mode A. Return a texts object keyed by the supplied slot IDs. "
           "Compose a coherent page using the physical hierarchy and limits. Fill the title slot. For short labels use "
           "short meaningful phrases. Leave unsupported quantities and redundant slots empty. Only use supplied facts. "
           "Avoid a generic introduction, placeholders and ellipses. Do not invent names, percentages, dates or authors.\n"
           + native_guidance())
    values=model_json(Wording,rules,brief,4000,stream).texts
    values={s["slot_id"]:values.get(s["slot_id"],"").strip() for s in items}
    if not values.get(title):
        values[title]=slide.title
    excess={s["slot_id"]:s["max_chars"] for s in items if values[s["slot_id"]] and not compiler().check_overflow(values[s["slot_id"]],s)[0]}
    if excess:
        repair=model_json(Wording,"Rewrite only the listed Chinese texts concisely within the supplied box capacities. "
                          "Preserve meaning. Return texts keyed by the given slot IDs.",
                          {"texts":{k:values[k] for k in excess},"capacities":excess},2200,
                          stream.restart() if hasattr(stream,"restart") else stream)
        for k in excess:
            if repair.texts.get(k):values[k]=repair.texts[k]
    slide.native_copy=NativeCopy(template_id=key,page=page["slide_number"],title_slot=title,original_title=slide.title,texts=values)
    return slide


@lru_cache
def guidance():
    guide = (ROOT / "original-design-guide.md").read_text("utf-8")
    return (f"GordenPPTSkill {VERSION}. Use the original-design workflow below. "
            "Return the requested structured page, with all text and diagrams editable. "
            "Use supporting examples, qualifiers and evidence in notes. Use the selected illustration density.\n"
            + guide.split("## 代码模板",1)[0])
