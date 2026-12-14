"""Page-preserving PDF import and editable lesson grouping."""
import math
import re
from pathlib import Path
import fitz
from landppt.eduslide.course_builder.web_models import SplitOptions

CHAPTER = re.compile(r'^(?:第\s*[一二三四五六七八九十百零〇两\d]+\s*[章节篇部]|chapter\s+\d+)\s*[^\n]{0,90}$', re.I)


def inspect_pdf(path: Path) -> dict:
    with fitz.open(stream=path.read_bytes(), filetype='pdf') as doc:
        if doc.needs_pass:
            raise ValueError('PDF 已加密，请先解密后上传。')
        if not 1 <= len(doc) <= 3000:
            raise ValueError('PDF 页数须为 1–3000 页。')
        pages = [page.get_text(sort=True) for page in doc]
        toc = doc.get_toc()
        toc = [row for row in toc if not re.fullmatch(r'[\d\s.\-]+|封面|书名|版权|前言|目录|封底',row[1].strip())]
        chapters = []
        chapter_source = 'none'
        if toc:
            named_chapters = [row for row in toc if CHAPTER.match(row[1]) and 1 <= row[2] <= len(doc)]
            candidates = named_chapters if len(named_chapters) > 1 else toc
            level = min(row[0] for row in candidates if row[2] > 0) if any(row[2] > 0 for row in candidates) else 1
            chapters = [{'title': title, 'start': page} for depth, title, page in candidates if depth == level and 1 <= page <= len(doc)]
            if chapters:
                chapter_source = 'bookmarks'
        if not chapters:
            for index, text in enumerate(pages):
                for line in text.splitlines()[:12]:
                    if CHAPTER.fullmatch(line.strip()) and not re.search(r'[.·…]{3}', line.strip()):
                        chapters.append({'title': line.strip(), 'start': index + 1})
                        chapter_source = 'text'
                        break
        chapters = list({c['start']: c for c in chapters}.values())
        chapters.sort(key=lambda c: c['start'])
        for i, chapter in enumerate(chapters):
            chapter['end'] = chapters[i + 1]['start'] - 1 if i + 1 < len(chapters) else len(pages)
        sparse = sum(len(p.strip()) < 30 for p in pages)
        warnings = []
        if sparse:
            warnings.append(f'{sparse} 页文字较少或为扫描页；生成前请检查，可先用 MinerU/OCR 转为可搜索 PDF。')
        if not chapters:
            warnings.append('未识别到章节，请按页数/份数拆分，或手动编辑课次页码。')
        return {'pages': pages, 'page_count': len(pages), 'chapters': chapters, 'chapter_source': chapter_source, 'warnings': warnings}


def split_document(document: dict, options: SplitOptions) -> list[dict]:
    total = document['page_count']
    groups = []
    if options.mode == 'chapters':
        chapters = document['chapters']
        if not chapters:
            raise ValueError('没有识别到章节，请改用按页数或按份数拆分。')
        for i in range(0, len(chapters), options.size):
            batch = chapters[i:i + options.size]
            groups.append({'title': ' / '.join(c['title'] for c in batch), 'start': batch[0]['start'], 'end': batch[-1]['end']})
    elif options.mode == 'pages':
        groups = [{'title': f'第 {i // options.size + 1} 课', 'start': i + 1, 'end': min(i + options.size, total)} for i in range(0, total, options.size)]
    else:
        if options.size > total:
            raise ValueError('输出份数不能超过 PDF 页数。')
        groups = [{'title': f'第 {i + 1} 课', 'start': math.floor(i * total / options.size) + 1, 'end': math.floor((i + 1) * total / options.size)} for i in range(options.size)]
    if len(groups) > 300:
        raise ValueError('一次最多编排 300 节课，请增加每课页数或章节数。')
    return [dict(group, slide_count=0, minutes=35, instructions='') for group in groups]
