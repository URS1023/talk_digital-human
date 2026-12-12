"""Visual identity and subject-aware direction shared by all PPT authoring entries."""

import re

from ppt_backend.models import ArtDirection


STYLES = {
    "auto": ("智能推荐", "根据行业、受众和内容匹配设计", "#F2F1FF", "#272155", "#6244D6"),
    "industrial": ("工业产品", "深石墨、工程黄、机械细节", "#F0F3F5", "#101D29", "#EFAD21"),
    "consulting": ("咨询汇报", "松石绿、决策图表、分栏论证", "#F6F7F3", "#0C342F", "#00765C"),
    "technology": ("未来科技", "靛蓝底、冷光结构、系统演进", "#09132C", "#F3F7FF", "#44E0EF"),
    "executive": ("政企红金", "绛红与金、工作总结、行动部署", "#FFFBF3", "#56141C", "#B22230"),
    "cinematic": ("品牌发布", "黑金光影、产品大图、细节特写", "#15141B", "#FEF8ED", "#F2C67D"),
    "fresh": ("食品自然", "森林绿、果实特写、溯源品控", "#F6F7E8", "#103B2F", "#53751D"),
    "editorial": ("杂志特刊", "朱砂红、暖白纸感、摄影叙事", "#FAF2E6", "#291E1C", "#BC3822"),
    "heritage": ("国风青绿", "矿物青绿、宣纸色、宋体题签", "#F8F2DE", "#103D40", "#15746F"),
    "education": ("培训课堂", "钴蓝与橙、情境插画、步骤演示", "#FFFAED", "#142A5E", "#3159C9"),
}

# A second hue is reserved for non-text emphasis and structural lines.
HIGHLIGHTS = dict(industrial="#FFB827", consulting="#DCB56D", editorial="#E84527",
                  cinematic="#E4AD61", technology="#4FE9FA", education="#FF943B",
                  executive="#DBB167", heritage="#C85331", fresh="#C4D941")

_SUBJECTS = (
    ("executive", r"政务|党建|党课|党委|乡村振兴|国资|政府|国企|党支部|述职|履职|党组|工作部署|汇报材料"),
    ("heritage", r"国风|国学|博物馆|非遗|唐诗|诗词|文物|故宫|传统文化|书法|文旅|古建|宋词|茶道|山水画"),
    ("education", r"培训|课程|教学|课堂|教案|科普|授课|公开课|入职|学习指南|研学|workshop|lesson"),
    ("industrial", r"工业|工厂|设备|制造|机械|分选|生产线|产线|机床|机器人|加工|装配|自动化|工艺流程|machine|industrial"),
    ("fresh", r"食品|蓝莓|农场|生鲜|烘焙|面包|茶饮|咖啡|果园|原料|乳业|水果|农业|农产品|健康饮食|餐饮|food"),
    ("cinematic", r"新品|品牌发布|发布会|耳机|精酿|腕表|香氛|香水|豪华|时尚|旗舰|premium|launch"),
    ("technology", r"ERP|人工智能|大模型|算力|半导体|芯片|数字化|技术架构|数据中心|智能体|科技|云计算|量子|\bAI\b|LLM"),
    ("editorial", r"杂志|设计|城市|艺术|空间|建筑|人文|展览|旅行|摄影|电影|architecture|art\b"),
)


def resolve_style(project):
    if project.visual_style != "auto":
        return project.visual_style
    for text in (project.topic or project.title, project.requirements, project.audience, project.source_text[:600]):
        for key, expression in _SUBJECTS:
            if re.search(expression, text, re.I):
                return key
    return "consulting"


def style_direction(key):
    name, rationale, bg, ink, accent = STYLES[key]
    return ArtDirection(background=bg, foreground=ink, accent=accent, rationale=f"{name}：{rationale}")


def style_font(style):
    return "SimSun" if style in {"heritage", "editorial"} else "Microsoft YaHei"


def style_catalog():
    return [{"id": key, "name": value[0], "description": value[1],
             "preview": f"/local-ppt/styles/{key}/cover.jpg",
             "previews": [f"/local-ppt/styles/{key}/{p}.jpg" for p in ("cover", "content")],
             **style_direction(key).model_dump(exclude={"rationale"})} for key, value in STYLES.items() if key == "auto"]
