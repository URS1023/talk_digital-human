"""Native editable PowerPoint layouts and matching video frames."""
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from pptx.enum.shapes import MSO_SHAPE

THEMES = {
 'academic': dict(bg='F2F6FC',ink='173355',muted='627792',accent='245DCC',card='FFFFFF',tint='DEE9FB',cover='143859'),
 'humanities': dict(bg='F7F0E2',ink='392F29',muted='857263',accent='A64635',card='FFFDF7',tint='EBDDC8',cover='F7F0E2'),
 'studio': dict(bg='142235',ink='F4F7FB',muted='A7B9CD',accent='6EDAB8',card='20334B',tint='29415B',cover='142235'),
}


class Canvas:
 def __init__(self,presentation,theme,background):
  self.slide=presentation.slides.add_slide(presentation.slide_layouts[6])
  self.slide.background.fill.solid();self.slide.background.fill.fore_color.rgb=RGBColor.from_string(background)
  self.image=Image.new('RGB',(1280,720),'#'+background);self.draw=ImageDraw.Draw(self.image);self.theme=theme
  fonts=Path(os.getenv('WINDIR','C:/Windows'))/'Fonts'
  self.regular=next((p for p in [fonts/'msyh.ttc',fonts/'simhei.ttf',fonts/'simsun.ttc'] if p.exists()),None)
  if not self.regular:raise RuntimeError('请安装微软雅黑、黑体或宋体中文字体。')
  self.heading=fonts/'simsun.ttc' if theme=='humanities' and (fonts/'simsun.ttc').exists() else self.regular

 def box(self,x,y,w,h,color,shape=MSO_SHAPE.RECTANGLE):
  s=self.slide.shapes.add_shape(shape,Pt(x*.75),Pt(y*.75),Pt(w*.75),Pt(h*.75))
  s.fill.solid();s.fill.fore_color.rgb=RGBColor.from_string(color);s.line.fill.background()
  if shape==MSO_SHAPE.OVAL:self.draw.ellipse((x,y,x+w,y+h),fill='#'+color)
  elif shape==MSO_SHAPE.CHEVRON:self.draw.polygon([(x,y),(x+w*.6,y),(x+w,y+h/2),(x+w*.6,y+h),(x,y+h),(x+w*.4,y+h/2)],fill='#'+color)
  else:self.draw.rectangle((x,y,x+w,y+h),fill='#'+color)

 def text(self,value,x,y,w,h,size,color,heading=False):
  value=str(value).strip()
  if not value:return
  path=self.heading if heading else self.regular
  for px in range(size,14,-1):
   font=ImageFont.truetype(str(path),px);lines=[]
   for paragraph in value.splitlines():
    current=''
    for char in paragraph:
     if current and self.draw.textlength(current+char,font=font)>w:
      if char in '，。！？；：、）》】”’%,.!?;:' and len(current)>1:
       lines.append(current[:-1]);current=current[-1]
      else:lines.append(current);current=''
     current+=char
    lines.append(current)
   if len(lines)*(px+9)<=h:break
  else:raise ValueError('页面文字过密，请减少单页内容或增加 PPT 页数：'+value[:25])
  b=self.slide.shapes.add_textbox(Pt(x*.75),Pt(y*.75),Pt(w*.75),Pt((h+8)*.75));f=b.text_frame;f.clear();f.word_wrap=False
  f.margin_left=f.margin_right=f.margin_top=f.margin_bottom=0
  for n,line in enumerate(lines):
   p=f.paragraphs[0] if n==0 else f.add_paragraph();p.text=line
   p.font.name='SimSun' if heading and self.theme=='humanities' else 'Microsoft YaHei';p.font.size=Pt(px*.75)
   p.font.color.rgb=RGBColor.from_string(color);p.line_spacing=Pt((px+9)*.75);p.space_after=Pt(0)
   self.draw.text((x,y+n*(px+9)),line,font=font,fill='#'+color,anchor='lt')

 def picture(self,path,x,y,w,h):
  with Image.open(path) as original:
   image=original.convert('RGB');ratio=min(w/image.width,h/image.height);nw,nh=round(image.width*ratio),round(image.height*ratio)
   left,top=x+(w-nw)/2,y+(h-nh)/2
   self.image.paste(image.resize((nw,nh),Image.Resampling.LANCZOS),(round(left),round(top)))
   self.slide.shapes.add_picture(str(path),Pt(left*.75),Pt(top*.75),width=Pt(nw*.75),height=Pt(nh*.75))


def build_portable_ppt(lesson,pptx_path,source_root,slides_dir,template='academic'):
 t=THEMES[template];presentation=Presentation();presentation.slide_width=Inches(13.333333);presentation.slide_height=Inches(7.5)
 slides_dir.mkdir(parents=True,exist_ok=True);pptx_path.parent.mkdir(parents=True,exist_ok=True);paths=[]
 for index,item in enumerate(lesson.slides):
  layout=item.layout or 'concept'
  if index==0:layout='cover'
  elif item.image:layout='visual'
  elif index==len(lesson.slides)-1:layout='summary'
  # Plans already saved before normalization may still contain a visual without an image.
  elif layout=='visual':layout='concept'
  c=Canvas(presentation,template,t['cover'] if layout=='cover' else t['bg'])
  ink='FFFFFF' if layout=='cover' and template=='academic' else t['ink']
  muted='BCD0E5' if layout=='cover' and template=='academic' else t['muted']
  accent='80DCCD' if layout=='cover' and template=='academic' else t['accent']
  points=(item.visual_items or [{'label':v,'detail':''} for v in item.bullets])[:4]
  message=item.key_message or (item.bullets[0] if item.bullets else item.title)
  c.text('教材工坊 / '+{'academic':'知识与方法','humanities':'阅读与思考','studio':'理解与应用'}[template],55,32,1100,32,17,muted)
  if template=='humanities':
   c.box(55,81,1170,2,t['accent']);c.box(1181,105,43,88,t['accent']);c.text('课\n堂',1190,114,26,73,21,'FFFFFF',True)
  elif template=='studio':c.box(0,0,12,720,t['accent']);c.box(55,81,80,4,accent)
  else:c.box(55,81,80,4,accent)
  if layout=='cover':
   if template=='humanities':
    c.text(item.title,95,162,1060,145,55,ink,True);c.text(message,100,326,1000,90,29,t['accent'])
    for n,p in enumerate(points):
     width=(1080-18*(len(points)-1))/max(1,len(points));x=100+n*(width+18);c.box(x,459,width,110,t['tint']);c.text(p['label'],x+16,476,width-32,76,24,ink)
   else:
    c.text(item.title,62,168,750,170,54,ink,True);c.text(message,65,367,700,115,29,muted)
    for n,p in enumerate(points):
     gap=105 if len(points)>3 else 130;height=88 if len(points)>3 else 103;x,y=855,175+n*gap;c.box(x,y,355,height,'234F6E' if template=='academic' else t['card']);c.box(x,y,5,height,accent);c.text(p['label'],x+24,y+15,305,height-24,24,ink)
  else:
   c.text(item.title,55,111,1110,105,42,ink,True)
   if layout=='visual':
    path=(source_root/item.image).resolve()
    if not path.is_relative_to(source_root.resolve()) or not path.is_file():raise ValueError('教材配图文件不存在或路径无效')
    c.box(55,229,710,346,'FFFFFF');c.picture(path,70,241,680,320);c.text(message,800,239,420,118,31,t['accent'])
    if len(points)<=2:
     for n,p in enumerate(points):c.text(p['label'],800,375+n*99,415,36,22,ink);c.text(p.get('detail',''),800,415+n*99,415,57,18,muted)
    else:c.text('\n'.join(p['label']+'：'+p.get('detail','') for p in points),800,369,415,238,23,ink)
   elif layout=='compare':
    for n,p in enumerate(points[:2]):
     x=55+n*605;c.box(x,235,565,295,t['card']);c.box(x,235,565,7,t['accent']);c.text(p['label'],x+25,264,515,80,32,ink)
     detail=p.get('detail') or (item.bullets[n] if n<len(item.bullets) else '')
     if len(points)>n+2:detail+='\n'+points[n+2]['label']+'：'+points[n+2].get('detail','')
     c.text(detail,x+25,360,515,150,24,muted)
    c.text(message,70,552,1120,61,26,t['accent'])
   elif layout=='steps':
    count=min(4,len(points));width=(1170-(count-1)*38)/max(1,count)
    for n,p in enumerate(points[:count]):
     x=55+n*(width+38);c.box(x,255,width,277,t['card']);c.box(x+18,271,44,44,t['accent'],MSO_SHAPE.OVAL);c.text(str(n+1),x+31,280,24,35,23,t['bg'])
     c.text(p['label'],x+20,338,width-40,65,27,ink);c.text(p.get('detail',''),x+20,416,width-40,98,22,muted)
     if n<count-1:c.box(x+width+10,367,18,30,t['accent'],MSO_SHAPE.CHEVRON)
    c.text(message,65,554,1140,58,25,t['accent'])
   elif layout=='example':
    c.box(55,235,490,360,t['tint']);c.text('情境与问题',80,256,430,36,19,t['accent'])
    if points:c.text(points[0]['label'],80,315,435,87,34,ink);c.text(points[0].get('detail',''),80,424,435,135,25,ink)
    for n,p in enumerate(points[1:4]):c.text(p['label'],589,249+n*110,610,42,26,ink);c.text(p.get('detail',''),589,296+n*110,610,61,21,muted)
   elif layout=='focus':
    c.box(55,240,1170,211,t['tint']);c.text(message,90,268,1100,155,41,ink,True)
    for n in range(min(2,len(points))):c.text('\n'.join(p['label']+'：'+p.get('detail','') for p in points[n::2]),75+n*590,480,550,118,25,muted)
   elif layout=='summary':
    for n,p in enumerate(points):
     x,y=55+(n%2)*605,235+(n//2)*170;c.box(x,y,565,148,t['card']);c.box(x+18,y+22,5,98,t['accent'])
     c.text(p['label'],x+41,y+18,501,45,27,ink);c.text(p.get('detail',''),x+41,y+75,501,61,21,muted)
   else:
    c.box(55,235,442,356,t['tint']);c.text('核心结论',80,257,387,34,18,t['accent']);c.text(message,80,321,388,220,36,ink,True)
    for n,p in enumerate(points):
     height=94 if len(points)>3 else 111;gap=94 if len(points)>3 else 124;y=235+n*gap;c.box(530,y,695,height,t['card']);c.text(p['label'],550,y+9,652,33,24,ink);c.text(p.get('detail',''),550,y+43,652,height-43,19,muted)
  pages=' / '.join(map(str,item.source_pages));c.box(55,647,1170,1,t['tint'])
  c.text(f'教材 PDF 第 {pages} 页' if pages else lesson.title[:50],55,670,1075,25,15,muted);c.text(f'{index+1:02} / {len(lesson.slides):02}',1130,670,100,25,15,muted)
  c.slide.notes_slide.notes_text_frame.text=item.narration+(f'\n\n教材依据：PDF 第 {pages} 页' if pages else '')
  target=slides_dir/f'slide-{index+1:02}.png';c.image.save(target);paths.append(target)
 presentation.save(pptx_path)
 return paths
