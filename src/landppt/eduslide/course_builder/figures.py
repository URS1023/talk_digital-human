"""Collect real textbook figures with stable page references and safe paths."""
import json
import shutil
from pathlib import Path
from PIL import Image


def collect_figures(folder: Path, start: int, end: int, destination: Path, work: Path):
    destination.mkdir(parents=True,exist_ok=True)
    candidates=[]
    content=next((folder/'_mineru').rglob('source_content_list.json'),None)
    if content:
        for item in json.loads(content.read_text(encoding='utf-8')):
            page=item.get('page_idx',-1)+1
            if item.get('type') not in ('image','table') or not start<=page<=end or not item.get('img_path'):continue
            path=(content.parent/item['img_path']).resolve()
            if not path.is_relative_to(content.parent.resolve()) or not path.is_file():continue
            caption=' '.join(item.get('image_caption',[]) or item.get('table_caption',[]))
            with Image.open(path) as image:
                w,h=image.size
                # Thin ornaments and tiny logos are usually not teaching figures.
                if min(w,h)<100 or max(w/h,h/w)>5:continue
            candidates.append((page,path,caption))
    else:
        import fitz
        with fitz.open(folder/'source.pdf') as pdf:
            for number in range(start-1,end):
                page=pdf[number]
                for n,info in enumerate(page.get_image_info(xrefs=True)):
                    bounds=fitz.Rect(info['bbox'])
                    if not info['xref'] or bounds.get_area()>.75*page.rect.get_area() or min(info['width'],info['height'])<100:continue
                    extracted=pdf.extract_image(info['xref']);path=destination/f'embedded-{number+1}-{n}.{extracted["ext"]}'
                    path.write_bytes(extracted['image']);candidates.append((number+1,path,''))
    candidates.sort(key=lambda v:(not bool(v[2]),v[0]))
    result=[]
    for n,(page,path,caption) in enumerate(candidates[:40],1):
        target=destination/f'figure-{n:03}{path.suffix.lower()}'
        if path.resolve()!=target.resolve():shutil.copy2(path,target)
        result.append({'id':f'fig-{n:03}','page':page,'caption':caption or '教材插图（无图注，请仅在上下文明确时使用）','path':target.relative_to(work).as_posix()})
    return result
