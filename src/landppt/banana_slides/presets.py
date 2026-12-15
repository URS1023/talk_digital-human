"""Curated visual style presets for Banana Slides image-native PPT generation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


BUILTIN_STYLE_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "business-simple",
        "name": "简约商务",
        "tagline": "咨询公司级深海蓝扁平网格 · 极简克制",
        "color": "#0B1F3B",
        "accent": "#38BDF8",
        "bg_preview": "linear-gradient(135deg, #0B1F3B 0%, #153159 100%)",
        "prompt": (
            "视觉描述：全局视觉语言对齐国际顶级咨询公司商务范式，强调专业、稳重、克制。采用极致扁平化与强秩序模块化网格，"
            "无渐变、无发光、无拟物纹理、无装饰性背景图案。均匀演播室漫射光，画面干净冷静。\n"
            "配色与材质：背景固定为深海军蓝（#0B1F3B），标题与正文使用纯白（#FFFFFF），唯一一级强调色为天蓝（#38BDF8，占比不超过3%），"
            "辅助分割线使用1px细线浅灰（#E5E7EB）。平滑矢量色块，无杂乱阴影。\n"
            "字体与图形：无衬线体系（思源黑体 / Roboto），层级清晰。所有插图与图表采用2D扁平白色矢量线稿，关键路径用天蓝点亮，"
            "边缘锐利无锯齿，整体呈现严谨的企业级汇报美学。"
        ),
    },
    {
        "id": "tech-modern",
        "name": "现代科技",
        "tagline": "午夜黑 · 电光蓝紫流光 · 玻璃拟态",
        "color": "#7C3AED",
        "accent": "#00A3FF",
        "bg_preview": "linear-gradient(135deg, #0B0F19 0%, #1E1B4B 60%, #3B0764 100%)",
        "prompt": (
            "视觉描述：融合现代前沿科技产品发布会与深空SaaS美学，氛围深邃、精准、富有未来张力。暗调环境下的克制自发光，"
            "模拟细腻光带与数据光束。\n"
            "配色与材质：背景采用深邃午夜黑（#0B0F19），主色调使用电光蓝（#00A3FF）与赛博紫（#7C3AED）形成柔和渐变，"
            "前景信息卡采用半透明磨砂玻璃与细亮描边。\n"
            "内容与排版：非对称动态平衡布局，使用清晰现代无衬线字体，正文纯白高对比；可点缀微弱科技网格、悬浮几何线框或精致数据图表，"
            "整体呈现高质感科技发布会大屏效果。"
        ),
    },
    {
        "id": "minimalist-clean",
        "name": "极简清爽",
        "tagline": "北欧画廊留白 · 雾霾灰与莫兰迪点缀",
        "color": "#6B7280",
        "accent": "#7A8FA6",
        "bg_preview": "linear-gradient(135deg, #F5F5F7 0%, #E5E7EB 100%)",
        "prompt": (
            "视觉描述：借鉴北欧设计与现代建筑杂志（Kinfolk）的审美，氛围通透静谧，强调「少即是多」。柔和漫反射天光，极淡自然阴影。\n"
            "配色与材质：背景为极浅雾霾灰（#F5F5F7），主文字深炭黑（#111827），辅助文字中灰（#6B7280），"
            "低饱和度莫兰迪灰蓝（#7A8FA6）仅用于核心数字或小面积锚点。哑光质感，无噪点。\n"
            "内容与排版：保留充裕留白（负空间充足），宽行距、纤细优雅无衬线字体，配以精致几何线条图标或干净极简数据卡片，"
            "展现出画廊陈列般的高级秩序感。"
        ),
    },
    {
        "id": "academic-formal",
        "name": "严谨学术",
        "tagline": "米白道林纸 · 经典衬线 · 期刊级图表",
        "color": "#7F1D1D",
        "accent": "#1E3A8A",
        "bg_preview": "linear-gradient(135deg, #F8F7F2 0%, #ECE8DC 100%)",
        "prompt": (
            "视觉描述：模拟顶级学术期刊与经典出版物的平面排版美学，理性、客观、权威。画面必须铺满全屏，严禁出现书本装订线、纸张外边框或阴影卷角。\n"
            "配色与材质：背景严格锁定为柔和米白（#F8F7F2），前景使用纯黑（#000000）与深炭灰（#1F2937），"
            "强调色仅限深红（#7F1D1D）或学术深蓝（#1E3A8A，占比不超过5%）。\n"
            "内容与排版：宽阔页边距，严谨对称或左右分栏对齐，采用优雅衬线标题配清晰正文，包含精细黑线表格、规范图表与黑白/双色学术示意图，"
            "文字边缘极其锐利清晰。"
        ),
    },
    {
        "id": "gradient-vibrant",
        "name": "渐变活力",
        "tagline": "极光弥散渐变 · 磨砂玻璃卡片 · 独角兽质感",
        "color": "#2563EB",
        "accent": "#DB2777",
        "bg_preview": "linear-gradient(135deg, #2563EB 0%, #7C3AED 52%, #DB2777 100%)",
        "prompt": (
            "视觉描述：对标 Stripe / Linear 等现代独角兽科技品牌的视觉语言，呈现极光般流动通透的高级感，色彩融合自然不刺眼。\n"
            "配色与材质：全屏弥散渐变基底，以宝石蓝（#2563EB）平滑过渡到紫罗兰（#7C3AED）与洋红（#DB2777），"
            "前景信息面板使用高质感磨砂玻璃（Glassmorphism）白边圆角卡片，配轻微细腻颗粒质感。\n"
            "内容与排版：使用醒目粗体无衬线标题配清晰白色正文，插画与图标采用现代半立体扁平彩色风格，视觉层次分明且极具产品发布活力。"
        ),
    },
    {
        "id": "luxury-premium",
        "name": "高端奢华",
        "tagline": "曜石黑天鹅绒 · 香槟金拉丝 · 电影级质感",
        "color": "#18181B",
        "accent": "#E5C896",
        "bg_preview": "linear-gradient(135deg, #0B0B0F 0%, #262018 100%)",
        "prompt": (
            "视觉描述：融合高端品牌发布会与奢华杂志广告美学，氛围深邃、庄重、独一无二。克制的聚光灯与伦勃朗式光影层次。\n"
            "配色与材质：背景锁定深沉曜石黑（#0B0B0F），核心标题与细线装饰采用香槟金（#F7E7CE），正文采用柔白（#F4F4F5）。"
            "背景带微哑光质感，金属细线呈现细腻拉丝光泽。\n"
            "内容与排版：经典居中或严格对称构图，高雅衬线标题配适度加宽字距，加入极细金色分割线或精致几何装饰，呈现高端商务大片仪式感。"
        ),
    },
    {
        "id": "nature-fresh",
        "name": "自然清新",
        "tagline": "温暖米色纸纹 · 森林绿与大地棕 · 治愈透气",
        "color": "#14532D",
        "accent": "#7A4E2D",
        "bg_preview": "linear-gradient(135deg, #EFE5D8 0%, #D9E5D6 100%)",
        "prompt": (
            "视觉描述：传递自然、健康、可持续与人文温度的有机视觉语言，整体治愈、透气、柔和，如清晨自然光般舒适。\n"
            "配色与材质：背景采用柔和暖米色（#EAD9C6）或浅亚麻色（#F5EFE6），主色为森林绿（#14532D）与大地棕（#7A4E2D），"
            "带细腻再生纸微纹理。\n"
            "内容与排版：亲和圆润的无衬线/人文体排版，留白舒适自然，可温和点缀扁平植物叶片线条、圆角有机色块与清爽图表，无生硬黑投影。"
        ),
    },
    {
        "id": "creative-fun",
        "name": "活泼创意",
        "tagline": "暖黄高明度 · 孟菲斯撞色 · 手绘插画风",
        "color": "#FF6A00",
        "accent": "#22C55E",
        "bg_preview": "linear-gradient(135deg, #FFD54A 0%, #FF8A3D 100%)",
        "prompt": (
            "视觉描述：充满想象力与活力的创意 Pitch Deck / 教育分享风格，画面明亮阳光、彻底扁平化、亲和有趣。\n"
            "配色与材质：高明度暖黄（#FFD54A）或奶油白基底，搭配活力橙（#FF6A00）、草绿（#22C55E）与天蓝（#38BDF8）形成清晰撞色，"
            "主文字保持深黑（#111827）确保高可读性。\n"
            "内容与排版：融入清爽扁平矢量手绘元素（涂鸦箭头、贴纸标签、圆角卡片、不规则有机色块），圆润易读字体，层次跳跃却不凌乱。"
        ),
    },
]

# Old creation-wizard drafts used three identifiers unknown to the studio.
_LEGACY_NAMES = {"tech-dark": "tech-modern", "academic-clean": "academic-formal",
                 "editorial-magazine": "editorial"}
BUILTIN_STYLE_PRESETS.append({
    "id": "editorial", "name": "杂志画报", "tagline": "大幅摄影 · 衬线标题 · 编辑网格",
    "color": "#8e3727", "accent": "#bd5239", "bg_preview": "linear-gradient(135deg,#f7f0e3,#c98260)",
    "prompt": "采用当代编辑设计。米白纸张基底，清晰的多栏网格与不对称留白，深色衬线中文标题，"
              "赤陶色页码和细线。使用一张切题的高质量主图，配以简短图注，正文克制易读。",
})

BUILTIN_STYLE_PRESETS.extend([
    {
        "id": "commercial-brochure", "name": "商业宣传手册", "tagline": "品牌主视觉与精炼卖点",
        "color": "#173258", "accent": "#EB6136", "bg_preview": "linear-gradient(125deg,#ECF2FC,#FFA887)",
        "prompt": "商业画册风格，品牌主视觉和清晰的卖点分栏，深蓝标题、暖橙点缀，统一的编辑网格与留白。",
    },
    {
        "id": "real-photography", "name": "真人写实摄影", "tagline": "自然光与真实场景",
        "color": "#345B59", "accent": "#BD773A", "bg_preview": "linear-gradient(125deg,#DBE9E1,#EEC5A2)",
        "prompt": "纪实人像摄影风格，真实环境、自然光影和人物互动，主体清晰，文字安排在干净的负空间。",
    },
    {
        "id": "premium-infographic", "name": "高级信息图", "tagline": "比较数据与梳理流程",
        "color": "#183A67", "accent": "#008B91", "bg_preview": "linear-gradient(125deg,#DEEBFE,#8FDFDA)",
        "prompt": "信息图风格，统一线宽的图标与清晰的图表标注，蓝绿分层，突出内容中已有的数字、关系和流程。",
    },
    {
        "id": "teaching-illustration", "name": "教学插画", "tagline": "用插图解释知识点",
        "color": "#51347B", "accent": "#E38720", "bg_preview": "linear-gradient(125deg,#E9E0FF,#FFE2A0)",
        "prompt": "教学插画风格，圆润轮廓与柔和明快的配色，用具体的场景、分步图示和简洁标注解释每个知识点。",
    },
])

_PRESETS_BY_ID: Dict[str, Dict[str, Any]] = {p["id"]: p for p in BUILTIN_STYLE_PRESETS}


def get_style_preset(preset_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not preset_id:
        return None
    key = preset_id.strip()
    return _PRESETS_BY_ID.get(_LEGACY_NAMES.get(key, key))


def resolve_effective_style_prompt(style_preset_id: Optional[str], custom_style_prompt: Optional[str]) -> str:
    """Resolve final style prompt from custom text and/or preset."""
    custom = (custom_style_prompt or "").strip()
    preset = get_style_preset(style_preset_id)
    if custom and preset:
        return f"{preset['prompt']}\n\n补充自定义风格要求：{custom}"
    if custom:
        return custom
    if preset:
        return preset["prompt"]
    return BUILTIN_STYLE_PRESETS[0]["prompt"]
