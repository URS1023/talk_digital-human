"""Build large slide outlines in bounded, validated ranges."""
import json
import math


BATCH_SIZE = 8


def _slides(value, expected, numbered):
    if isinstance(value, dict):
        value = value.get('slides')
    if not isinstance(value, list) or len(value) != len(expected):
        actual = len(value) if isinstance(value, list) else 0
        raise ValueError(f'本批需要 {len(expected)} 页，实际返回 {actual} 页')
    if numbered:
        by_page = {}
        for slide in value:
            page = str(slide.get('page', '')) if isinstance(slide, dict) else ''
            if not page.isdigit() or int(page) in by_page:
                raise ValueError('每页必须有唯一的 PPT 页号 page')
            slide['page'] = int(page)
            by_page[int(page)] = slide
        if set(by_page) != set(expected):
            raise ValueError(f'本批 PPT 页号必须是 {expected}，实际为 {sorted(by_page)}')
        value = [by_page[number] for number in expected]
    for slide in value:
        if not isinstance(slide, dict) or not isinstance(slide.get('title'), str) or not slide['title'].strip():
            raise ValueError('每页必须有非空标题')
        bullets = slide.get('bullets')
        if not isinstance(bullets, list) or not 1 <= len(bullets) <= 4 or any(not isinstance(v, str) or not v.strip() for v in bullets):
            raise ValueError('每页必须有 1–4 条非空文字要点')
        if numbered:
            points = slide.get('visual_items')
            if not isinstance(points, list) or not 2 <= len(points) <= 4 or any(not isinstance(v, dict) or not isinstance(v.get('label'), str) or not v['label'].strip() or not isinstance(v.get('detail'), str) for v in points):
                raise ValueError('每页 visual_items 必须有 2–4 项 label 和 detail')
            if not isinstance(slide.get('source_pages'), list) or any(type(p) is not int for p in slide['source_pages']):
                raise ValueError('source_pages 必须是教材页码整数数组')
            if not isinstance(slide.get('key_message'), str) or not slide['key_message'].strip():
                raise ValueError('每页必须有明确的 key_message')
    return value


def build_outline(provider, prompt, count, progress, context='', checkpoint=None):
    # Import lazily because the adapter invokes this builder from plan().
    from landppt.eduslide.course_builder.web_generation import complete_json

    if count <= BATCH_SIZE:
        result = complete_json(provider, prompt + f'\n本次输出完整的 {count} 页 JSON 数组。',
                               min(12000, count * 900 + 1000),
                               lambda value: _slides(value, list(range(1, count + 1)), False), progress)
        if checkpoint:
            checkpoint(result)
        return result

    block_count = math.ceil(count / BATCH_SIZE)
    ranges = [(start, min(count, start + BATCH_SIZE - 1)) for start in range(1, count + 1, BATCH_SIZE)]
    progress(f'规划 {count} 页课程的 {block_count} 个教学单元')

    def roadmap(value):
        if not isinstance(value, list) or len(value) != block_count or any(not isinstance(v, dict) or not isinstance(v.get('topic'), str) or not v['topic'].strip() or not isinstance(v.get('focus'), str) or not v['focus'].strip() for v in value):
            raise ValueError(f'请返回 {block_count} 个含 topic 和 focus 的教学单元')
        return value

    blocks = complete_json(provider, f'''依据教材规划一堂 {count} 页的课程，分为 {block_count} 个连贯教学单元。
单元对应的 PPT 页码范围依次为：{ranges}。
现在只输出教学单元 JSON 数组，每项只含 topic（具体知识主题，20字以内）、focus（本单元需要讲清的问题与结论，80字以内）。
各单元按教学逻辑递进，合理覆盖教材，避免重复。第一个单元包括开篇问题，最后一个单元包括应用检验与总结。
不能编造教材没有支持的事实，不要输出逐页课件。
{context}''', min(6000, block_count * 350 + 1000), roadmap, progress)
    curriculum = [dict(block, start=start, end=end) for block, (start, end) in zip(blocks, ranges)]
    accepted = {}

    def generate_range(start, end, block):
        progress(f'编排课件第 {start}–{end}/{count} 页（已完成 {len(accepted)} 页）')
        previous = [dict(page=n, title=accepted[n]['title'], key_message=accepted[n].get('key_message', '')) for n in sorted(accepted)[-3:]]
        request = prompt + f'''
全课教学单元：{json.dumps(curriculum, ensure_ascii=False)}
本批所属单元：{json.dumps(block, ensure_ascii=False)}
已完成的相邻页面：{json.dumps(previous, ensure_ascii=False)}
这一次只生成 PPT 第 {start}–{end} 页，恰好 {end - start + 1} 项 JSON 数组，不返回其他页面。
每项增加 page 字段，必须为 {list(range(start, end + 1))} 中对应的整数。这是 PPT 页号，与 source_pages 的教材 PDF 页码不同。
只允许全课第 1 页用 cover、第 {count} 页用 summary；批次边界不需要重复开场、课程目录或总结。
按照本单元主题展开新的定义、解释、对照、教材例子或检验问题，不重复已完成页面来凑数。'''
        try:
            result = complete_json(provider, request, min(12000, (end - start + 1) * 900 + 1000),
                                   lambda value: _slides(value, list(range(start, end + 1)), True), progress)
        except ValueError:
            if start == end:
                raise ValueError(f'第 {start} 页结构多次校验失败，已保留前 {len(accepted)} 页编排记录。')
            progress(f'第 {start}–{end} 页返回不完整，缩小批次重新编排')
            middle = (start + end) // 2
            generate_range(start, middle, block)
            generate_range(middle + 1, end, block)
            return
        for page, slide in zip(range(start, end + 1), result):
            if page == 1:
                slide['layout'] = 'cover'
            elif page == count:
                slide['layout'] = 'summary'
            elif slide.get('layout') in ('cover', 'summary'):
                slide['layout'] = 'concept'
            accepted[page] = slide
        if checkpoint:
            checkpoint([accepted[n] for n in sorted(accepted)])

    for block in curriculum:
        generate_range(block['start'], block['end'], block)
    return [accepted[n] for n in range(1, count + 1)]
