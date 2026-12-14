"""Resolve chapter labels against body headings, excluding TOC and running headers."""
import re
from collections import defaultdict

LABEL = re.compile(r'^(第\s*[一二三四五六七八九十百零〇两\d]+\s*[章篇部]|chapter\s+\d+)\s*(.{0,100})$',re.I)


def normalized(text):
    return re.sub(r'[\s，。:：、.·…\-—（）()]','',text).lower()


def detect_ocr_chapters(items, total_pages):
    labels=[];headings=[];per_page=defaultdict(list);toc_pages=set()
    for item in items:
        page=item.get('page_idx')
        if not isinstance(page,int) or not 0<=page<total_pages:continue
        fragments=[str(item.get('text',''))]+[str(v) for v in item.get('list_items',[])]+[str(v) for v in item.get('image_caption',[])]
        for fragment in fragments:
            # A TOC can be a single multi-line OCR block or list, with printed
            # page numbers before chapter names. Preserve those line boundaries.
            for line in fragment.splitlines():
                text=re.sub(r'\s+',' ',line).strip()
                if not text:continue
                prefixed=bool(re.match(r'^[\d.·\s]+第',text))
                text=re.sub(r'^[\d.·\s]+(?=第)','',text)
                kind=item.get('type')
                if kind not in ('header','footer','page_number'):
                    headings.append((page+1,text,int(item.get('text_level') or 1)))
                if normalized(text) in ('目录','contents','tableofcontents') and page<max(20,total_pages*.15):
                    toc_pages.add(page+1)
                match=LABEL.fullmatch(text)
                if match:
                    body=re.sub(r'[.·…](?:\s*[.·…])+.*$','',match[2]).strip()
                    body=re.sub(r'[·…]\s*\d+\s*$','',body)
                    body=re.sub(r'\s*[（(]\s*\d+\s*[）)]\s*$','',body)
                    body=re.sub(r'\s+\d+\s*$','',body).strip()
                    body=body.rstrip(' .·…')
                    label={'title':match[1]+' '+body,'id':normalized(match[1]),'body':body,'start':page+1,'kind':kind}
                    labels.append(label);per_page[page+1].append(label)
                    if prefixed and page<max(20,total_pages*.15):toc_pages.add(page+1)
    chapter_lists=set()
    for page,values in per_page.items():
        # A bare chapter number and the full running footer on its opening page
        # are the same chapter, not evidence that this is a contents page.
        distinct=len({v['id'] for v in values})
        if distinct>=3:chapter_lists.add(page)
        if distinct>1 and page<=max(20,total_pages*.15):
            toc_pages.add(page)
    toc_end=max(toc_pages,default=0)
    catalog=defaultdict(list)
    for label in labels:
        catalog[label['id']].append(label)
    chapters=[]
    for chapter_id,variants in catalog.items():
        named=[v for v in variants if v['body']]
        label=next((v for v in named if v['start'] in toc_pages),next((v for v in named if '。' not in v['body']),variants[0]))
        body_keys={normalized(v['body']) for v in variants if v['body']}
        full_keys={normalized(v['title']) for v in variants}
        candidates=[(page,level) for page,text,level in headings if page>toc_end and page not in chapter_lists and (normalized(text) in full_keys or normalized(text) in body_keys)]
        best_level=min((level for _,level in candidates),default=0)
        matches=[page for page,level in candidates if level==best_level]
        inferred=False
        if not matches:
            matches=[v['start'] for v in variants if v['start']>toc_end and v['start'] not in chapter_lists]
            inferred=bool(matches)
        if matches:
            chapter={'title':label['title'].strip(),'start':min(matches)}
            if inferred:chapter['inferred_from_header']=True
            chapters.append(chapter)
    by_page={}
    for chapter in sorted(chapters,key=lambda c:c['start']):
        by_page.setdefault(chapter['start'],chapter)
    return list(by_page.values())
