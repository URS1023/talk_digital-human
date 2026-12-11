"""Apply Gorden's native slot writer to a cloned slide from its actual source file."""
from io import BytesIO
from functools import lru_cache
from html import escape
import re
from math import ceil
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.util import Pt

from ppt_backend import gorden
from ppt_backend.render import Box,_picture_pptx,_ppt_chart,_ppt_table,background_plate


def bounds(shape):
    x,y,w,h=(float(v or 0) for v in (shape.left,shape.top,shape.width,shape.height))
    node=shape._element.getparent()
    while node is not None and node.tag==qn("p:grpSp"):
        xf=node.find(qn("p:grpSpPr")).find(qn("a:xfrm"))
        if xf is not None and xf.chExt.cx and xf.chExt.cy:
            sx,sy=xf.ext.cx/xf.chExt.cx,xf.ext.cy/xf.chExt.cy
            x,y=xf.off.x+(x-xf.chOff.x)*sx,xf.off.y+(y-xf.chOff.y)*sy
            w,h=w*sx,h*sy
        node=node.getparent()
    return Box(x/12700,y/12700,w/12700,h/12700)


def _detach(shape):
    shape._element.getparent().remove(shape._element)


def _fit_frame(shape,metadata,writer):
    """Fit the combined paragraphs, including the source frame's margins and line breaks."""
    frame=shape.text_frame
    if not shape.width or not shape.height:
        return
    width=(shape.width-frame.margin_left-frame.margin_right)/12700
    height=(shape.height-frame.margin_top-frame.margin_bottom)/12700
    if width<12 or height<8:return
    sizes=[]
    lines=[]
    for index,paragraph in enumerate(frame.paragraphs):
        if not paragraph.text.strip():continue
        hints=metadata.get(index,{})
        default=paragraph.font.size.pt if paragraph.font.size else hints.get("font_size_pt") or 16
        lengths=[0.]
        largest=0
        for run in paragraph.runs:
            if not run.text:continue
            size=run.font.size.pt if run.font.size else default
            sizes.append((run,size))
            largest=max(largest,size)
            for i,line in enumerate(run.text.split("\n")):
                if i:lengths.append(0.)
                lengths[-1]+=writer._visual_width(line)*size
        if not largest:continue
        gap=sum(v.pt for v in (paragraph.space_after,paragraph.space_before) if v)
        lines.append((lengths,largest,gap,hints.get("wrap") is False))
    def fits(scale):
        total=0
        for lengths,size,gap,unwrapped in lines:
            if unwrapped and max(lengths)*scale>width:return False
            count=sum(max(1,ceil(n*scale/(width*.98))) for n in lengths)
            total+=count*size*scale*1.2+gap
        return total<=height*1.02
    if fits(1):return
    low,high=.12,1.
    for _ in range(9):
        mid=(low+high)/2
        if fits(mid):low=mid
        else:high=mid
    for run,size in sizes:
        run.font.size=Pt(max(6,min(size,size*low)))


def fill(target,model,theme,index,width,height,images,*,draft_media=None):
    from ppt_backend.native_deck import Slot,_shapes
    from ppt_backend.powerpoint_motion import add_motion
    page=gorden.select_page(theme.id,model,index)
    slots=gorden.slots(page)
    authored=model.native_copy if model.native_copy and model.native_copy.template_id==theme.id else None
    title=gorden.title_slot(page,legacy=bool(authored and authored.texts and not authored.title_slot))
    title_id=(authored.title_slot if authored else "") or (title["slot_id"] if title else "")
    values=dict(authored.texts) if authored else dict(zip(
        [s["slot_id"] for s in slots if s["slot_id"]!=title_id],filter(None,[model.subtitle,*model.bullets])))
    if not authored or authored.original_title!=model.title:
        values[title_id]=model.title
    writer=gorden.compiler()
    editable_regions={}
    animated=[]
    shapes=list(_shapes(target.shapes))
    media=[s for s in shapes if s.has_chart or s.has_table]
    exhibit=next((bounds(s) for s in media if s.has_chart==(draft_media=="chart" if draft_media else bool(model.chart))),None)
    for shape in media:
        _detach(shape)
    has_media=draft_media!="none" if draft_media else any((model.image,model.table,model.chart))
    if has_media and not exhibit:
        candidates=[]
        for shape in shapes:
            if shape.shape_type!=MSO_SHAPE_TYPE.PICTURE or shape.rotation:continue
            area=bounds(shape)
            if (area.x>=0 and area.y>=0 and area.x+area.width<=width*1.01 and area.y+area.height<=height*1.01
                and width*.22<=area.width<=width*.78 and height*.22<=area.height<=height*.85):
                candidates.append((area.width*area.height,shape,area))
        if candidates:
            _,photo,exhibit=max(candidates,key=lambda item:item[0])
            _detach(photo)
    if has_media and not exhibit:
        # Preserve proportions inside the source diagram, including connectors and
        # nested groups. Give new photographic or numeric evidence its own column.
        members=list(target.shapes)
        group=target.shapes.add_group_shape()
        for member in members:
            group._element.insert_element_before(member._element,"p:extLst")
        xf=group._element.grpSpPr.xfrm
        xf.chOff.x,xf.chOff.y=0,0
        xf.chExt.cx,xf.chExt.cy=Pt(width),Pt(height)
        xf.off.x,xf.off.y=Pt(width*.015),Pt(height*.185)
        xf.ext.cx,xf.ext.cy=Pt(width*.60),Pt(height*.60)
        exhibit=Box(width*.625,height*.12,width*.35,height*.73)
    edited_frames={}
    for slot in page["text_slots"]:
        if not slot.get("address"):continue
        address=slot["address"]
        shape=writer.find_shape(target.shapes,address["shape_id"])
        if shape is None:continue
        if not slot.get("editable",True):
            if re.fullmatch(r"\s*[+-]?\d[\d,.]*\s*[%％万亿年月]\s*",slot.get("current_text","")):
                writer.apply_edit_to_shape(shape,address,"",None,False)
            continue
        key=slot["slot_id"]
        value=values.get(key,"")
        success,_=writer.apply_edit_to_shape(shape,address,value,None,False)
        if success and value:
            edited_frames.setdefault(shape.shape_id,(shape,{}))[1][address.get("paragraph",0)]=slot
        if success and value and not writer.check_overflow(value,slot)[0]:
            para=shape.text_frame.paragraphs[address.get("paragraph",0)]
            runs=[para.runs[address["run"]]] if "run" in address else para.runs
            scale=slot["max_chars"]/max(1,writer._visual_width(value))
            for run in runs:
                size=run.font.size.pt if run.font.size else slot.get("font_size_pt")
                if size:run.font.size=Pt(max(8,size*min(1,scale)))
        if success and (value or draft_media):
            field=key if draft_media else ("title" if key==title_id else "native-"+key)
            b=bounds(shape)
            box=Box(b.x*960/width,b.y*540/height,b.width*960/width,b.height*540/height)
            paragraphs=editable_regions.setdefault((address["shape_id"],box),{})
            paragraphs.setdefault(address.get("paragraph",0),[]).append((field,value,slot))
            if shape.shape_id not in animated:animated.append(shape.shape_id)
    for shape,hints in edited_frames.values():
        _fit_frame(shape,hints,writer)
    if has_media and exhibit and not draft_media:
        if model.image:_picture_pptx(target,exhibit,images[model.image.asset_id],model)
        elif model.chart:_ppt_chart(target,exhibit,model.chart,theme)
        else:_ppt_table(target,exhibit,model.table,theme)
        animated.append(target.shapes[-1].shape_id)
    if model.background_image:
        raw=background_plate(images[model.background_image.asset_id],width,height,theme.background,.34)
        pic=target.shapes.add_picture(BytesIO(raw),0,0,Pt(width),Pt(height))
        pic._element.nvPicPr.cNvPr.set("descr",model.background_image.alt_text)
        target.shapes._spTree.insert(2,pic._element)
    if model.design and animated:add_motion(target,model.design,animated[:16])
    regions=[]
    for (_,box),paragraphs in editable_regions.items():
        row_height=box.height/len(paragraphs)
        for row,(_,runs) in enumerate(sorted(paragraphs.items())):
            runs.sort(key=lambda item:item[2]["address"].get("run",0))
            weights=[max(1,writer._visual_width(text or meta.get("current_text",""))) for _,text,meta in runs]
            left=box.x
            for (field,value,_),weight in zip(runs,weights):
                span=box.width*weight/sum(weights)
                regions.append(Slot(field,value,Box(left,box.y+row_height*row,span,row_height)))
                left+=span
    return regions


@lru_cache(maxsize=12)
def draft_plate(key,page_number,media):
    """Build a text-free source slide once; its shapes supply the live text coordinates."""
    from ppt_backend.models import NativeCopy,Slide
    from ppt_backend.native_deck import _clone
    page=next((p for p in gorden.detail(key)["pages"] if p["slide_number"]==page_number),None)
    if not page or page.get("auto_promo_flag") or page["role"]=="template_promo":
        raise ValueError("未知原生页型")
    doc=Presentation(gorden.catalog()[key]["folder"]/"template.pptx")
    original=list(doc.slides._sldIdLst)
    clone=_clone(doc,doc.slides[page_number-1])
    blank=Slide(title="样板",native_copy=NativeCopy(template_id=key,page=page_number,original_title="样板"))
    regions=fill(clone,blank,gorden.themes(True)[key],1,doc.slide_width.pt,doc.slide_height.pt,{},draft_media=media)
    for item in original:
        doc.part.drop_rel(item.rId)
        doc.slides._sldIdLst.remove(item)
    buffer=BytesIO()
    doc.save(buffer)
    return buffer.getvalue(),regions


@lru_cache(maxsize=30)
def draft_image(key,number,media):
    from ppt_backend.native_deck import native_png
    return native_png(draft_plate(key,number,media)[0])


def live_layout(key,slide,position):
    page=gorden.select_page(key,slide,position)
    number=page["slide_number"]
    media="chart" if slide.chart else "table" if slide.table else "image" if slide.image else "none"
    _,regions=draft_plate(key,number,media)
    metadata={s["slot_id"]:s for s in gorden.slots(page)}
    areas={}
    for field in regions:
        meta=metadata.get(field.field)
        if meta:
            areas.setdefault((meta["address"]["shape_id"],field.box),[]).append(meta)
    url=f"/local-ppt/themes/{key}/native/{number}/{media}.png"
    accumulated={}
    def preview(values):
        accumulated.update(values)
        blocks=[]
        for (_,box),slots in areas.items():
            spans=[]
            for s in slots:
                val=accumulated.get(s["slot_id"])
                if not isinstance(val,str) or not val:continue
                color=s.get("font_color") or "20304B"
                color=color if len(color)==6 and all(c in "0123456789abcdefABCDEF" for c in color) else "20304B"
                size=max(10,min(112,(s.get("font_size_pt") or 15)*4/3))
                spans.append(f'<span style="color:#{color};font-size:{size:.1f}px">{escape(val)} </span>')
            if spans:
                style=f"left:{box.x/9.6:.3f}%;top:{box.y/5.4:.3f}%;width:{box.width/9.6:.3f}%;height:{box.height/5.4:.3f}%"
                blocks.append(f'<div style="{style}">{"".join(spans)}</div>')
        return ('<!doctype html><meta charset="utf-8"><style>*{box-sizing:border-box}body{margin:0;width:1280px;height:720px;position:relative;'
                'overflow:hidden;font-family:"Microsoft YaHei",sans-serif}img{width:100%;height:100%}div{position:absolute;overflow:hidden;'
                'line-height:1.12;overflow-wrap:anywhere}</style>'+f'<img src="{url}" alt="">'+''.join(blocks))
    return preview
