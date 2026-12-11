"""Compose the page approved by the editor in the common 540-point canvas."""

from dataclasses import replace


def compose(slide, theme, width, number):
    from ppt_backend.render import Box, Panel, _paper, _slide_ink, _brand, _text, _tint
    plan = slide.design
    paper, ink, brand = _paper(theme), _slide_ink(theme), _brand(theme)
    pale = _tint(brand, paper, .09)
    rule = _tint(ink, paper, .18)
    texts, panels = [], []

    def block(x, y, w, h, color):
        panels.append(Panel(Box(x, y, w, h), color))

    def write(x, y, w, h, value, size, color=ink, strong=False, field="", link=""):
        if value:
            item = _text(Box(x,y,w,h), value, size, color, strong)
            texts.append(replace(item, value=value, field=field, link=link))

    def point(i, x, y, w, h, *, dark=False, horizontal=False):
        label, sep, body = slide.bullets[i].partition("：")
        if not sep:
            label, body = f"要点 {i + 1:02}", label
        color, secondary = ("#FFFFFF", "#EDF3F3") if dark else (brand, ink)
        label_field = f"bullet{i}-label" if sep else ""
        body_field = f"bullet{i}-body" if sep else f"bullet{i}"
        if horizontal:
            lw = w * .25
            write(x,y,lw-10,h,label,19,color,True,label_field)
            write(x+lw,y,w-lw,h,body,17,secondary,field=body_field)
        else:
            cap = min(42, h*.36)
            write(x,y,w,cap,label,20,color,True,label_field)
            write(x,y+cap+4,w,h-cap-4,body,17,secondary,field=body_field)

    m, usable = 32, width-64
    count = len(slide.bullets)
    cover = slide.layout == "cover" and not any((slide.table,slide.chart,slide.image,plan.formula))
    section = plan.kicker or theme.name
    if cover and slide.background_image:
        rail=width*.53
        block(0,0,rail,351,ink)
        block(0,351,width,189,paper)
        write(m,31,rail-2*m,32,section,16,"#E8EDF3",True)
        write(m,83,rail-2*m,130,slide.title,42,"#FFFFFF",True,"title")
        write(m,225,rail-2*m,77,slide.subtitle,19,"#F0F3F5",field="subtitle")
        write(m,362,usable,39,plan.takeaway,16,ink,True)
        col=usable/max(count,1)
        for i in range(count):
            px=m+i*col
            block(px,409,col-12,2,brand)
            point(i,px,420,col-15,83)
        write(m,514,usable*.43,15,"AI 生成场景示意",10,brand)
        media=None
    elif cover and plan.cover_style == "masthead":
        block(0,0,width,225,ink)
        write(m,25,usable,26,section,16,"#E4ECED",True)
        write(m,65,usable,84,slide.title,39,"#FFFFFF",True,"title")
        write(m,165,usable,47,slide.subtitle,20,"#EDF0EF",field="subtitle")
        col=usable/max(1,count)
        for i in range(count):
            px=m+i*col
            block(px,260,col-10,4,brand)
            point(i,px,280,col-18,155)
        write(m,451,usable,48,plan.takeaway,18,ink,True)
        media=None
    elif cover and plan.cover_style == "dossier":
        block(0,0,16,540,brand)
        write(40,30,usable-30,22,section,15,brand,True)
        write(40,70,usable-25,73,slide.title,37,ink,True,"title")
        write(40,155,usable-25,52,slide.subtitle,19,ink,field="subtitle")
        row=228/max(1,count)
        for i in range(count):
            y=226+i*row
            block(40,y,usable-16,1,rule)
            point(i,48,y+6,usable-37,row-10,horizontal=True)
        write(40,468,usable-26,33,plan.takeaway,16,brand,True)
        media=None
    elif cover:
        rail = width * (.43 if plan.emphasis=="left" else .49)
        block(0,0,rail,540,ink)
        block(m,55,40,4,theme.accent)
        write(m,74,rail-2*m,48,section,18,"#E1E9EB", True)
        write(m,141,rail-2*m,190,slide.title,40,"#FFFFFF",True,"title")
        write(m,350,rail-2*m,115,slide.subtitle,19,"#E5EBEF",field="subtitle")
        x=rail+26
        write(x,28,width-x-m,43,plan.takeaway,17,ink,True)
        row=400/max(count,1)
        for i in range(count):
            y=88+i*row
            block(x,y,width-x-m,1,rule)
            write(x,y+10,34,25,f"{i+1:02d}",14,brand,True)
            point(i,x+38,y+8,width-x-m-38,row-12)
        media=None
    else:
        block(0,0,width,6,brand)
        write(m,18,usable-70,22,section,12,brand,True)
        write(m,47,usable,61,slide.title,30,ink,True,"title")
        write(m,112,usable,36,slide.subtitle,16,ink,field="subtitle")
        x,y,w,h=m,157,usable,280
        if plan.formula:
            y,h=215,222
        media=None
        if any((slide.image,slide.table,slide.chart)):
            mw = w*plan.media_share if count else w
            left = plan.emphasis != "right"
            media=Box(x if left else x+w-mw,y,mw,h)
            content_x=x+mw+18 if left else x
            cw=w-mw-18
            for i in range(count):
                row=h/max(1,count)
                point(i,content_x,y+i*row,cw,row-7)
        elif plan.layout in ("ledger", "brief"):
            row=h/max(1,count)
            for i in range(count):
                ry=y+i*row
                if i%2==0: block(x,ry,w,row-2,pale)
                write(x+9,ry+11,38,row-17,f"{i+1:02d}",20,brand,True)
                point(i,x+59,ry+10,w-72,row-16,horizontal=True)
        elif plan.layout == "timeline":
            col=w/max(count,1)
            block(x+8,y+50,max(w-col,1),3,brand)
            for i in range(count):
                px=x+i*col
                block(px,y+31,43,41,brand)
                write(px+6,y+38,34,29,f"{i+1:02d}",20,"#FFFFFF",True)
                point(i,px,y+96,col-14,h-98)
        elif plan.layout in ("matrix","comparison"):
            columns=2 if count>1 else 1
            rows=(count+columns-1)//columns
            cellw,cellh=w/columns,h/max(1,rows)
            for i in range(count):
                px,py=x+(i%columns)*cellw,y+(i//columns)*cellh
                dark=(plan.layout=="comparison" and i%2==0)
                block(px,py,cellw-8,cellh-7,ink if dark else pale)
                block(px,py,4,cellh-7,brand)
                point(i,px+18,py+13,cellw-43,cellh-28,dark=dark)
        elif plan.layout in ("decision","exhibit") and count>1:
            cw=w*plan.media_share
            lead=x if plan.emphasis!="right" else x+w-cw
            side=x+cw+20 if lead==x else x
            block(lead,y,cw,h,ink)
            write(lead+20,y+20,cw-40,26,"主判断",15,"#EEF2F5",True)
            point(0,lead+20,y+75,cw-40,h-100,dark=True)
            row=h/(count-1)
            for i in range(1,count):
                ry=y+(i-1)*row
                block(side,ry,w-cw-22,1,rule)
                point(i,side,ry+8,w-cw-22,row-12)
        else:
            col=w/max(count,1)
            for i in range(count):
                px=x+i*col
                block(px,y,col-9,4,brand)
                write(px,y+18,col-15,50,f"{i+1:02}",32,brand,True)
                point(i,px,y+81,col-18,h-85)
        if plan.takeaway:
            block(m,450,usable,49,pale)
            block(m,450,4,49,brand)
            write(m+13,459,usable-26,33,plan.takeaway,16,ink,True)
    if theme.id.startswith("review-"):
        write(width*.56,512,width*.39,17,"模拟案例  /  演示数据仅供版式评审",10,brand)
    else:
        for i,ref in enumerate(slide.web_references[:2]):
            write(m+(usable*.43)*i,510,usable*.41,23,ref.title,10,brand,link=ref.url)
    write(width-52,512,32,18,str(number).zfill(2),10,brand)
    return texts, media, panels
