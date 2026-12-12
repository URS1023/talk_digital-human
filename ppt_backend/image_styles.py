"""Creative directions for image-authored presentations."""

from ppt_backend.models import ArtDirection


STYLES = {
    "auto": ("智能推荐", "根据主题选择构图和配色", "#F5F2FF", "#292449", "#7961EA"),
    "industrial": ("工业产品", "设备实景、剖面细节、参数栏", "#EDF4F9", "#142638", "#007D9D"),
    "consulting": ("咨询汇报", "证据图表、结论标题、清晰对照", "#F3F7EF", "#16372F", "#287D60"),
    "editorial": ("杂志特刊", "跨页照片、衬线标题、密集图文", "#FFF0E2", "#4B2632", "#B84E5F"),
    "cinematic": ("品牌发布", "大幅主视觉、暗色封面、灯光层次", "#1B1727", "#FFFAEC", "#EABD6B"),
    "technology": ("未来科技", "深蓝场景、发光细线、系统图", "#10172F", "#F3F5FF", "#7DDDF4"),
    "education": ("培训课堂", "情境配图、步骤卡、关键动作", "#FFF3E7", "#502C20", "#CB602A"),
}


def style_direction(key):
    name, rationale, bg, ink, accent = STYLES[key]
    return ArtDirection(background=bg, foreground=ink, accent=accent, rationale=f"{name}：{rationale}")


def style_catalog():
    return [{"id": key, "name": value[0], "description": value[1],
             **style_direction(key).model_dump(exclude={"rationale"})} for key, value in STYLES.items()]
