"""Visual design rules shared by HTML slides and master templates.

The creative principles are the default. The restrained editorial rules are an
opt-in style preset (``ppt_style == "editorial"``): applying them to every
project made all decks look the same regardless of topic or chosen style.
"""

from typing import Any, Dict, Optional

EDITORIAL_STYLE = "editorial"

STYLE_LABELS = {
    "general": "通用（由主题推导视觉方向）",
    "keynote": "发布会",
    EDITORIAL_STYLE: "编辑极简",
    "custom": "自定义",
}

CREATIVE_DESIGN_PRINCIPLES = """**设计原则**
- 优先级：用户明确的风格与要求 > 从主题提炼的视觉主张 > 以下通用原则。
- 视觉主张：从主题提炼一个标志性视觉母题（形状、纹理、光影、线条或排版手法），在标题、背景、分隔与数据中变奏，让整套一眼可辨。
- 充实构图与对齐：正文页围绕核心论点展开详实分点、案例或数据，令实际文字/图表/图片自然占满主舞台约 75%–88%，严禁大片空白或组件错位溢出。
- 图标与流程图：操作项（压缩、放大、新建等）和流程/架构必须采用「图标节点 + 方向箭头」的可视化流程图或信息图，有生成图标/配图 URL 时优先用 `<img>`，避免全用纯文字或简陋 SVG。
- 色彩、字体与节奏：用色有性格、版式有变化；封面、过渡和结尾可更有戏剧性。
- 强制红线：严禁在任何卡片/模块左侧加竖向彩条（`border-left`）；严禁同页不同组件出现重复标题或要点；不每页机械套三栏空卡片。"""

EDITORIAL_DESIGN_RULES = """**编辑式设计规范**
以国际设计杂志和高端品牌提案为参照：秩序主要来自排版本身，容器和装饰只在有用时出现。

- 层级：先用留白、对齐、字号对比和细分割线区分信息。只有内容本身是彼此独立、需要并列比较的单元（方案、案例、产品、人物）时，才用卡片或底色块划出边界；排版能分清的不加框。并列单元也要分出主次，不排成一排等大等距的格子。
- 构图：在统一的基线网格上做非对称布局，用有张力的字号对比和有意识的负空间引导视线，避免机械居中和平均分布。
- 版式：每页按自身的叙事目的和信息结构设计，焦点明确、动线清楚。整套节奏有变化、气质一致，不反复套用「标题 + 副标题 + 三栏卡片 + 底部总结」。
- 色彩与字体：全套只用一种主色、一种强调色和中性色，字体家族不超过两种。信息区分靠位置和字号，不靠新增颜色、字重或装饰。
- 克制与洁净：每个视觉元素都要承担信息表达。用了容器就保持简洁统一，**严禁在模块或卡片左侧叠加竖向彩色强调边条（border-left 彩条）**；同时避免内容空洞留大片死白，严禁同页不同模块内容重复。"""


def design_rules_for(requirements: Optional[Dict[str, Any]]) -> str:
    """Pick the rule set for a project: editorial only when the user chose it."""
    style = str((requirements or {}).get("ppt_style") or "").strip().lower()
    return EDITORIAL_DESIGN_RULES if style == EDITORIAL_STYLE else CREATIVE_DESIGN_PRINCIPLES


def style_label(style: Any) -> str:
    """Human-readable style for prompts; raw ids like "general" read as no direction."""
    value = str(style or "").strip()
    return STYLE_LABELS.get(value.lower(), value)
