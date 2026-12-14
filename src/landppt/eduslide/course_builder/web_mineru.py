"""Import MinerU OCR output (HTTP Gradio service or local CLI) without losing PDF page coordinates."""
import json
import os
import shutil
import re
from pathlib import Path
from landppt.eduslide.course_builder.sources import parse_pdf
from landppt.eduslide.course_builder.web_sources import CHAPTER, inspect_pdf
from landppt.eduslide.course_builder.chapter_detection import detect_ocr_chapters
from landppt.eduslide.mineru_http import get_mineru_web_url, parse_pdf_via_mineru_http


def mineru_command():
    """Return configured MinerU HTTP URL or local CLI executable path."""
    web_url = get_mineru_web_url()
    if web_url:
        return web_url
    configured = os.getenv('MINERU_COMMAND', '').strip()
    return configured or shutil.which('mineru')


def import_mineru(source: Path, output: Path, document: dict) -> dict:
    document = dict(document, **inspect_pdf(source))
    web_url = get_mineru_web_url()
    if web_url:
        content, middle_path, version_name = parse_pdf_via_mineru_http(
            source,
            output,
            document['page_count'],
            base_url=web_url,
            log_path=output / 'mineru.log',
        )
        middle = json.loads(middle_path.read_text(encoding='utf-8'))
        indices = [page.get('page_idx') for page in middle.get('pdf_info', [])]
        return dict(
            import_content(content, document),
            parsed_page_count=len(indices),
            parser_version=version_name,
        )

    command = mineru_command()
    if not command:
        raise ValueError('未找到 MinerU，请设置 EDUSLIDE_MINERU_URL（如 http://192.168.1.229:7860/）或本地 MINERU_COMMAND。')
    markdown = parse_pdf(source, output, command, False, log_path=output / 'mineru.log')
    content = markdown.with_name(markdown.stem + '_content_list.json')
    if not content.is_file():
        raise ValueError('MinerU 未输出带页码的 content_list.json，无法安全按教材页码拆分，请检查 MinerU 版本与解析结果。')
    middle_path = markdown.with_name(markdown.stem + '_middle.json')
    if not middle_path.is_file():
        raise ValueError('MinerU 未输出逐页结构文件，无法确认整本教材已解析完成。')
    middle = json.loads(middle_path.read_text(encoding='utf-8'))
    indices = [page.get('page_idx') for page in middle.get('pdf_info', [])]
    if indices != list(range(document['page_count'])):
        raise ValueError(f'MinerU 页码覆盖不完整：预期 {document["page_count"]} 页，得到 {len(indices)} 页，请重新解析。')
    return dict(import_content(content, document), parsed_page_count=len(indices), parser_version=middle.get('_version_name', 'unknown'))


def log_tail(folder: Path) -> str:
    path = folder / 'mineru.log'
    if not path.is_file():
        return ''
    with path.open('rb') as stream:
        stream.seek(max(0, path.stat().st_size - 3000))
        text = stream.read().decode('utf-8', errors='replace')
    text = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', text)
    text = re.sub(r'sk-[A-Za-z0-9_-]+', '[已隐藏]', text)
    return '\n'.join(line for line in text.replace('\r', '\n').splitlines() if line.strip())[-1600:]


def import_content(content: Path, document: dict) -> dict:
    items = json.loads(content.read_text(encoding='utf-8'))
    if not isinstance(items, list):
        raise ValueError('MinerU content_list.json 格式不正确。')
    pages = [[] for _ in range(document['page_count'])]
    found = {}
    for item in items:
        page = item.get('page_idx')
        if not isinstance(page, int) or not 0 <= page < len(pages):
            continue
        kind = item.get('type')
        parts = []
        if kind in ('text', 'title', 'equation', 'list'):
            parts.append(str(item.get('text', '')))
            parts.extend(str(v) for v in item.get('list_items', []))
        elif kind == 'table':
            parts.extend(str(v) for v in item.get('table_caption', []))
            parts.append(str(item.get('table_body', '')))
            parts.extend(str(v) for v in item.get('table_footnote', []))
        elif kind == 'image':
            parts.extend(str(v) for v in item.get('image_caption', []))
        text = '\n'.join(p for p in parts if p.strip())
        if text:
            pages[page].append(text)
        heading = re.sub(r'\s+', ' ', text).strip()
        if (item.get('text_level') or kind == 'title') and CHAPTER.fullmatch(heading):
            found.setdefault(page + 1, {'title': heading, 'start': page + 1})
    texts = ['\n\n'.join(parts) for parts in pages]
    if sum(len(text.strip()) for text in texts) < 50:
        raise ValueError('MinerU 已结束，但没有识别到足够文字。请检查扫描质量与 MinerU 服务。')
    ocr_chapters = detect_ocr_chapters(items, len(pages))
    if not ocr_chapters:
        ocr_chapters = [c for c in sorted(found.values(), key=lambda c: c['start']) if '节' in c['title']]
    chapters = document['chapters'] if document.get('chapter_source') == 'bookmarks' else ocr_chapters or document['chapters']
    for i, chapter in enumerate(chapters):
        chapter['end'] = chapters[i + 1]['start'] - 1 if i + 1 < len(chapters) else len(pages)
    sparse = sum(len(text.strip()) < 30 for text in texts)
    warnings = [f'MinerU 解析后仍有 {sparse} 页文字较少，可能为封面、图片页或 OCR 未识别页，请检查原文。'] if sparse else []
    if not chapters:
        warnings.append('MinerU 未识别到章节标题，请按页数或份数拆分，再手动调整。')
    elif any(c.get('inferred_from_header') for c in chapters):
        warnings.append('部分章节只能由页眉定位，起始页可能晚于章首页，请检查并调整课次页码。')
    return dict(pages=texts, page_count=len(pages), chapters=chapters, chapter_source='bookmarks' if document.get('chapter_source') == 'bookmarks' else 'ocr', warnings=warnings)
