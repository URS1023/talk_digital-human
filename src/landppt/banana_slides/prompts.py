"""Prompt builders for the standalone Banana Slides image-native PPT module."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional


LANGUAGE_INSTRUCTIONS = {
    "zh": ("请全部使用中文输出。", "PPT 画面中的所有文字必须使用准确清晰的简体中文，杜绝错别字与乱码。"),
    "en": ("Please output everything in English.", "Render all text on the slide in crisp, typo-free English."),
    "ja": ("すべて日本語で出力してください。", "スライド内の文字はすべて自然な日本語で正確に描画してください。"),
    "auto": ("", ""),
}

DETAIL_LEVEL_SPECS = {
    "concise": "视觉海报级精炼：每条要点控制在 10–16 字，搭配醒目核心数字、立体图标与主视觉插画，信息一眼直达但不空洞。",
    "default": "信息饱满均衡：每页围绕 1 条核心结论展开 3–5 个层次分明的模块（小标题 + 16–30 字具体阐释或关键数据），搭配对应 3D/扁平图标或可视化图表，画面充实有质感且不拥挤。",
    "detailed": "深度汇报与专业教学级：充分保留事实细节、关键数据、对比维度、操作流程与案例拆解，配合图标化流程图/数据看板填满画面，兼具信息深度与清晰层级。",
}


def _lang_text(language: str, *, for_image: bool = False) -> str:
    pair = LANGUAGE_INSTRUCTIONS.get((language or "zh").lower(), LANGUAGE_INSTRUCTIONS["zh"])
    return pair[1] if for_image else pair[0]


def build_outline_generation_prompt(
    *,
    creation_type: str,
    idea_prompt: str,
    outline_text: str,
    description_text: str,
    target_page_count: int = 8,
    language: str = "zh",
    extra_requirements: str = "",
) -> str:
    """Build LLM prompt to generate or parse a structured JSON PPT outline."""
    lang_instr = _lang_text(language)
    extra_block = f"\n额外要求：\n{extra_requirements.strip()}\n" if extra_requirements.strip() else ""

    if creation_type == "outline" and outline_text.strip():
        return (
            "你是一位专业的 PPT 结构化解析专家。请将用户提供的大纲原样解析为标准 JSON 数组，不要篡改或丢失原意。\n\n"
            f"用户提供的大纲：\n{outline_text.strip()}\n{extra_block}\n"
            "输出严格为 JSON 对象（不要输出任何 Markdown 代码块之外的多余文字）：\n"
            '{"title": "PPT 总标题", "pages": [{"part": "可选章节名，封面和目录留空字符串", "title": "单页标题", "points": ["要点1", "要点2"]}]}\n'
            f"{lang_instr}"
        )

    if creation_type == "descriptions" and description_text.strip():
        return (
            "你是一位专业的演示文稿结构化助手。请将用户提供的逐页页面描述切分为标准页面数组，同时保留每页的核心正文、配图与版式建议。\n\n"
            f"用户提供的描述：\n{description_text.strip()}\n{extra_block}\n"
            "输出严格为 JSON 对象：\n"
            '{"title": "PPT 总标题", "pages": [{"part": "", "title": "单页标题", "points": ["核心要点1"], '
            '"description_text": "该页要渲染的页面文字", "visual_notes": "配图/图表说明（无则空字符串）", "layout_notes": "版式与视觉重点（无则空字符串）"}]}\n'
            f"{lang_instr}"
        )

    page_count = max(3, min(30, int(target_page_count or 8)))
    return (
        "你是一位顶级咨询顾问兼 PPT 叙事架构师，擅长「论断-证据式（Assertion-Evidence）」演示大纲设计。\n\n"
        f"用户主题/需求：\n{idea_prompt.strip()}\n"
        f"目标页数：约 {page_count} 页（包含第 1 页极简封面页，以及结尾总结/行动页）。{extra_block}\n"
        "设计规范：\n"
        "1. 第 1 页为封面页：极简聚焦，仅放主标题、副标题、汇报人/日期等，part 留空。\n"
        "2. 内容页的第 1 条要点必须是该页的「核心结论论断句」（明确陈述观点或结论，而不是空泛的话题短语），随后 2-3 条给出具体证据、数据、案例或机制。\n"
        "3. 各页顺序串联起来应形成完整有说服力的故事线；如有清晰章节可填写 part 字段，否则留空字符串。\n"
        "4. 每页标题简洁有力（不超过 18 个字），不带页码前缀。\n\n"
        "请严格只输出以下结构的合法 JSON 对象（不要附加解释文字）：\n"
        '{"title": "整套 PPT 标题", "pages": [{"part": "", "title": "页面标题", "points": ["核心结论句", "支撑要点1", "支撑要点2"]}]}\n'
        f"{lang_instr}"
    )


def build_outline_refine_prompt(
    *,
    current_title: str,
    current_pages: List[Dict[str, Any]],
    user_instruction: str,
    original_idea: str = "",
    language: str = "zh",
) -> str:
    """Build LLM prompt to Vibe-Refine an existing outline via natural language."""
    outline_json = json.dumps(current_pages, ensure_ascii=False, indent=2)
    lang_instr = _lang_text(language)
    return (
        "你是一位专业 PPT 架构师，请根据用户的自然语言指令修改当前 PPT 大纲。\n\n"
        f"PPT 标题：{current_title}\n"
        f"原始构想：{original_idea or '（无）'}\n"
        f"当前大纲：\n{outline_json}\n\n"
        f"用户的修改指令：{user_instruction.strip()}\n\n"
        "你可以增删页面、调整顺序、改写标题或要点、合并或拆分章节，保持论断清晰有力。\n"
        "请严格只输出修改后的合法 JSON 对象：\n"
        '{"title": "PPT 标题", "pages": [{"part": "", "title": "页面标题", "points": ["要点1", "要点2"]}]}\n'
        f"{lang_instr}"
    )


def build_descriptions_generation_prompt(
    *,
    project_title: str,
    idea_prompt: str,
    pages: List[Dict[str, Any]],
    style_summary: str = "",
    detail_level: str = "default",
    language: str = "zh",
    extra_requirements: str = "",
) -> str:
    """Build LLM prompt to generate visual page descriptions for every slide."""
    detail_spec = DETAIL_LEVEL_SPECS.get(detail_level, DETAIL_LEVEL_SPECS["default"])
    lang_instr = _lang_text(language)
    extra_block = f"\n额外要求：{extra_requirements.strip()}\n" if extra_requirements.strip() else ""
    style_hint = f"\n参考视觉风格摘要：{style_summary[:400]}\n" if style_summary.strip() else ""

    outline_lines = []
    for idx, p in enumerate(pages, start=1):
        part_tag = f" [章节: {p.get('part')}]" if p.get("part") else ""
        pts = "；".join(p.get("outline_points") or [])
        outline_lines.append(f"第 {idx} 页（id={p['id']}）：{p.get('title', '')}{part_tag}\n  要点：{pts}")
    outline_text = "\n".join(outline_lines)

    return (
        "你是一位顶级 PPT 视觉策划与信息设计师，正在为「AI 整页生图 PPT」编写每一页的视觉执行描述。\n"
        "生图模型将直接根据你的输出渲染整张 16:9 幻灯片，因此必须严格区分「真正印在画面上的文字」与「给设计师看的配图/版式指令」。\n\n"
        f"PPT 标题：{project_title}\n"
        f"原始构想：{idea_prompt or '（无）'}{style_hint}{extra_block}\n"
        f"完整分页大纲（共 {len(pages)} 页）：\n{outline_text}\n\n"
        "编写规则：\n"
        f"1. `description_text`（页面文字）：只写真正要出现在幻灯片画面上的标题、副标题、结构化要点、关键数字、指标对比或极简表格；不要写任何设计说明或注释。细致程度：{detail_spec}\n"
        "2. **严禁空洞与重复**：每页不同卡片/分区必须表达互不重复的独立信息，普通内容页要有实质干货与数据/机制支撑，避免只有寥寥几个大字留下大片空白。\n"
        "3. 第 1 页（封面页）保持高级海报级聚焦：放主标题、有力副标题、场景标签与主题核心视觉，不要塞入正文列表。\n"
        "4. `visual_notes`（配图、图标与流程图）：明确描述本页需要绘制的高质感可视化元素——包括**语义图标徽章**（如压缩/放大/新建/分析图标）、**图标化流程图**（带图标节点+清晰箭头流向）、**数据对比图表**或**真实质感摄影/3D 插画**，不要只放纯文字框。\n"
        "5. `layout_notes`（版式与构图）：1–2 句明确指出构图分区（如「上标题 + 左右 4:6 图标流程图与数据看板」「居中核心大数字 + 底部三列带图标卡片」）与视觉重心；明确避免每个卡片左侧加竖向彩色边条的老旧样式。\n"
        "6. 必须与输入页面数量和顺序一一对应，保留每页的 `id`。\n\n"
        "请严格只输出合法 JSON 对象：\n"
        '{"pages": [{"id": "原page_id", "title": "精炼页面标题", "description_text": "直接渲染到页面上的简洁文字（可用换行分隔）", '
        '"visual_notes": "图表/插画/图形视觉元素描述", "layout_notes": "版式结构与视觉焦点"}]}\n'
        f"{lang_instr}"
    )


def build_descriptions_refine_prompt(
    *,
    project_title: str,
    pages: List[Dict[str, Any]],
    user_instruction: str,
    language: str = "zh",
) -> str:
    """Build LLM prompt to Vibe-Refine all page visual descriptions."""
    lang_instr = _lang_text(language)
    current_json = json.dumps(
        [
            {
                "id": p["id"],
                "order": idx + 1,
                "title": p.get("title", ""),
                "description_text": p.get("description_text", ""),
                "visual_notes": p.get("visual_notes", ""),
                "layout_notes": p.get("layout_notes", ""),
            }
            for idx, p in enumerate(pages)
        ],
        ensure_ascii=False,
        indent=2,
    )
    return (
        "你是一位顶级 PPT 视觉策划专家，请根据用户的自然语言指令批量修订以下所有页面的视觉描述。\n\n"
        f"PPT 标题：{project_title}\n"
        f"当前所有页面描述：\n{current_json}\n\n"
        f"用户修订要求：{user_instruction.strip()}\n\n"
        "注意：保留每页原有的 `id` 与页面顺序，只按用户要求精修文字、配图与版式重点，`description_text` 中严禁混入设计注释。\n"
        "请严格只输出合法 JSON 对象：\n"
        '{"pages": [{"id": "原page_id", "title": "...", "description_text": "...", "visual_notes": "...", "layout_notes": "..."}]}\n'
        f"{lang_instr}"
    )


def build_slide_image_prompt(
    *,
    page_description: str,
    style_prompt: str,
    aspect_ratio: str = "16:9",
    page_index: int = 1,
    total_pages: int = 1,
    has_style_ref_image: bool = False,
    has_material_images: bool = False,
    language: str = "zh",
    extra_requirements: str = "",
) -> str:
    """Build the final GPT-Image generation prompt for a single full slide."""
    lang_ppt = _lang_text(language, for_image=True)
    ref_rule = (
        "- 严格延续参考图片的配色体系、字体气质、背景材质与版面秩序，但严禁照抄参考图片里的任何旧文字。"
        if has_style_ref_image
        else "- 严格遵循 <visual_style> 中的配色、材质、排版与图形风格，确保整套演示文稿高度统一。"
    )
    material_note = (
        "\n- 已附带用户素材图片：请自然、高质量地将素材图中的核心产品/图表/图形融入当前幻灯片的对应视觉区域，不要生硬贴图。"
        if has_material_images
        else ""
    )
    cover_note = (
        "\n- **当前为整套 PPT 第 1 页（封面页）**：请运用高级海报级封面设计美学，超大主标题居中或黄金分割凸显，画面留白大气，一眼抓住观众注意力。"
        if page_index == 1
        else f"\n- 当前为第 {page_index}/{total_pages} 页内容页：保持与封面及全套演示文稿一致的视觉基因，标题区、内容区、图表区层次清晰，留白透气不拥挤。"
    )
    extra_block = f"\n<extra_requirements>\n{extra_requirements.strip()}\n</extra_requirements>" if extra_requirements.strip() else ""

    format_hint = (
        "竖屏宣传手册/长海报构图（自上而下清晰阅读动线，顶部强视觉焦点 + 中部核心卖点图标模块 + 底部行动号召）"
        if aspect_ratio in ("9:16", "3:4")
        else "方形社媒信息卡片构图（视觉聚焦、上下或田字均衡分区）"
        if aspect_ratio == "1:1"
        else "横屏演示文稿构图（左右/主次清晰网格分区，有效内容自然充实画布 75%–88%，避免大面积空洞留白）"
    )

    return (
        "你是一位世界顶级的演示文稿与视觉平面设计师，请直接生成一张专业、信息充实、可直接用于正式汇报或发布的成品级画面。\n\n"
        f"<page_content>\n{page_description.strip()}\n</page_content>\n\n"
        f"<visual_style>\n{style_prompt.strip()}\n</visual_style>\n\n"
        "<design_rules>\n"
        f"- 画幅比例严格为 {aspect_ratio}（{format_hint}），画面铺满全屏，严禁出现电脑屏幕边框、投影仪幕布边缘、纸张卷角或外部画框。\n"
        f"{ref_rule}\n"
        "- 准确、清晰、完整、无错别字地渲染「页面文字」中的所有标题、要点与数据；禁止把「配图与素材」「版式与重点」「--- 页面文字 ---」等标签词或 Markdown 符号（#、*、-）直接印到画面上。\n"
        "- **版面洁净红线**：严禁在每个卡片或模块左侧添加竖向彩色装饰边条；严禁同一页不同卡片出现重复文案；用精致图标徽章、清晰流程图节点、高质感图表与真实质感视觉主体提升信息密度与专业度。\n"
        "- 所有文字边缘极其锐利可读，字体大小层级分明（主标题 > 小标题/关键数字 > 正文），字距行距舒适，避免文字重叠、裁切、错位或糊成一团。\n"
        f"- {lang_ppt}{material_note}{cover_note}\n"
        "</design_rules>"
        f"{extra_block}"
    )


def build_slide_edit_prompt(
    *,
    edit_instruction: str,
    original_description: str = "",
    style_prompt: str = "",
    edit_mode: str = "redraw",
    has_mask: bool = False,
    mask_bboxes: Optional[List[Dict[str, float]]] = None,
    has_materials: bool = False,
    language: str = "zh",
) -> str:
    """Build prompt for whole-slide Vibe Edit or box-selected Mask Local Redraw / Erase."""
    lang_ppt = _lang_text(language, for_image=True)
    bbox_hint = ""
    if has_mask and mask_bboxes:
        coords = ", ".join(
            f"[左{round(b['x1']*100)}%, 上{round(b['y1']*100)}%, 右{round(b['x2']*100)}%, 下{round(b['y2']*100)}%]"
            for b in mask_bboxes
        )
        bbox_hint = (
            f"\n- 用户在画面上框选了指定修改区域（归一化坐标：{coords}，已在透明 Mask 通道标出）："
            "**仅修改框选区域内的内容**，框选区域外的背景、文字、排版与配色必须保持与原图完全一致、无缝衔接。"
        )
    elif has_mask:
        bbox_hint = "\n- 请严格只在 Mask 标出的透明区域内进行修改，其余区域与原图保持 100% 一致。"

    if edit_mode == "erase":
        core_instruction = (
            f"请精准擦除框选区域内的指定内容（{edit_instruction.strip() or '移除该区域多余文字或元素'}），"
            "并用紧邻区域的背景颜色与材质自然无缝地修补填平，不要留下矩形补丁、残影或伪文字。"
        )
    else:
        core_instruction = f"请严格按照以下指令修改这张 PPT 幻灯片：{edit_instruction.strip()}"

    material_hint = (
        "\n- 附带的额外参考图片为用户新提供的素材图，请按指令将其自然融合进目标区域。"
        if has_materials
        else ""
    )
    desc_block = (
        f"\n<original_slide_context>\n{original_description.strip()}\n</original_slide_context>"
        if original_description.strip()
        else ""
    )
    style_block = (
        f"\n<style_consistency>\n{style_prompt[:500].strip()}\n</style_consistency>"
        if style_prompt.strip()
        else ""
    )

    return (
        "你是一位专业 PPT 视觉精修设计师。输入的第一张图片是当前幻灯片原图。\n"
        f"{core_instruction}\n\n"
        "精修原则：\n"
        "- 保持原图整体构图、背景色调、字体体系与画幅比例稳定，只做指令要求的精准改动。\n"
        f"- {lang_ppt}{bbox_hint}{material_hint}\n"
        "- 输出清晰锐利、无错别字、无 Markdown 符号的成品幻灯片画面。"
        f"{desc_block}{style_block}"
    )
