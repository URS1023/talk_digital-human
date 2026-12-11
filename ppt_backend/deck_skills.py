"""GordenPPTSkill is the primary presentation workflow in the authoring service."""

from dataclasses import dataclass

GORDEN_NAME = "GordenPPTSkill"
GORDEN_STYLE = "style-gorden-native"
MASTER_STYLE = "style-ppt-master"
PENGYUYAN_STYLE = "style-pengyuyan-consulting"
CYBER_STYLE = "style-cyber-consulting"
AUTHOR_SKILLS = {
    "gorden-ppt-skill": ("GordenPPTSkill", "https://github.com/GordenSun/GordenPPTSkill", "原生模板、页型与文本槽"),
    "ppt-master": ("PPT Master", "https://github.com/hugohe3/ppt-master", "原生母版、架构、报告与数据"),
    "pengyuyan-ppt-skill": ("PengyuyanPPT", "https://github.com/GZPengyuyan/PengyuyanPPT", "咨询方案、分区与实施路线"),
    "cyber-ppt": ("CyberPPT", "https://github.com/crazyykhllc-bit/CyberPPT", "证据链、图表与决策建议"),
    "landppt": ("LandPPT", "https://github.com/sligter/LandPPT", "课件、逐页讲稿与配音节奏"),
    "presentations": ("Presentations", "", "内置技能 · 信息层次、叙事和原生可编辑对象"),
}


@dataclass(frozen=True)
class NativePreset:
    id: str
    skill: str
    name: str
    colors: tuple[str, str, str]
    pages: tuple[int, int, int, int, int]


NATIVE_PRESETS = {item.id: item for item in (
    NativePreset(GORDEN_STYLE, "gorden-ppt-skill", "企业经营 · GordenPPTSkill", ("#FCF8F6", "#291E27", "#982D42"), (1, 2, 1, 3, 6)),
    NativePreset("style-gorden-architecture", "gorden-ppt-skill", "系统分层 · GordenPPTSkill", ("#EEF3FE", "#1B2945", "#255FA9"), (3, 2, 3, 1, 2)),
    NativePreset("style-gorden-operations", "gorden-ppt-skill", "运营与生命周期 · GordenPPTSkill", ("#F3F6FD", "#203250", "#285BA3"), (1, 3, 1, 2, 3)),
    NativePreset(MASTER_STYLE, "ppt-master", "架构路线 · PPT Master", ("#F1F6FA", "#142A35", "#174E62"), (1, 14, 3, 19, 20)),
    NativePreset("style-ppt-master-report", "ppt-master", "决策报告母版 · PPT Master", ("#F9FAFC", "#24334B", "#265972"), (1, 3, 2, 8, 13)),
    NativePreset("style-ppt-master-editorial", "ppt-master", "通栏图文母版 · PPT Master", ("#F2F6F6", "#1F343D", "#257271"), (1, 7, 5, 3, 10)),
    NativePreset(PENGYUYAN_STYLE, "pengyuyan-ppt-skill", "咨询方案 · PengyuyanPPT", ("#F2F3EF", "#162D31", "#1F5B4D"), (1, 3, 1, 2, 3)),
    NativePreset("style-pengyuyan-matrix", "pengyuyan-ppt-skill", "方案对照矩阵 · PengyuyanPPT", ("#F4F1EA", "#2C2530", "#8A1538"), (1, 3, 1, 2, 3)),
    NativePreset("style-pengyuyan-rollout", "pengyuyan-ppt-skill", "里程碑路线图 · PengyuyanPPT", ("#F4F0E8", "#2C2C2C", "#9A5A2E"), (1, 3, 1, 2, 3)),
    NativePreset(CYBER_STYLE, "cyber-ppt", "数据决策 · CyberPPT", ("#F7F6F0", "#192D53", "#12355B"), (1, 3, 1, 2, 3)),
    NativePreset("style-cyber-platform", "cyber-ppt", "技术分层与治理 · CyberPPT", ("#F4F5F6", "#251F40", "#4B2E83"), (1, 3, 1, 2, 3)),
    NativePreset("style-cyber-board", "cyber-ppt", "董事会审议 · CyberPPT", ("#F6F6F4", "#242421", "#7E570F"), (1, 3, 1, 2, 3)),
    NativePreset("style-landppt-technology", "landppt", "科技课件 · LandPPT", ("#EAF5FA", "#12354D", "#165A7B"), (1, 2, 1, 2, 3)),
    NativePreset("style-landppt-scroll", "landppt", "书卷培训 · LandPPT", ("#F4EEE1", "#362C29", "#70473A"), (1, 2, 1, 2, 3)),
    NativePreset("style-presentations-review", "presentations", "运营审阅 · Presentations", ("#F7F9F6", "#202B38", "#176D63"), (1, 3, 1, 2, 3)),
    NativePreset("style-presentations-decision", "presentations", "管理层比较 · Presentations", ("#FFF9F1", "#232320", "#753C2D"), (1, 3, 1, 2, 3)),
)}
SKILL_STYLES = {id: AUTHOR_SKILLS[item.skill][0] for id, item in NATIVE_PRESETS.items()}
GORDEN_OUTLINE = (
    "Plan page roles before writing copy. Give each page one purpose and fit it into a layout available "
    "in the target deck. Use a cover, agenda, divider or ending only when the role helps the reader. "
    "Keep the section names consistent across the agenda, dividers and corresponding pages. "
)
GORDEN_SLIDE = (
    "Choose the supported layout that best fits this page, then draft the content into its slots. "
    "Keep the same title hierarchy and typography across pages. Write complete phrases that fit the slots. "
    "If a point is too long, rewrite it concisely or choose a layout with a wider slot; never abbreviate "
    "by cutting a sentence or appending an ellipsis. Use related diagrams only to show a genuine structure. "
)
CONSULTING_OUTLINE = (
    "For a decision or diagnosis deck, link the situation, complication and resolution where supported. "
    "Plan distinct conclusion-led pages. Match evidence to each conclusion and give each comparison, "
    "process or decision enough space to explain its implications. Identify material gaps as such. "
)
CONSULTING_SLIDE = (
    "Where the material supports it, give the page a clear claim, concrete evidence and a practical implication. "
    "Use meaningful analytical groups or a single exhibit with commentary. Preserve source qualifications and "
    "keep detail proportional to the requested depth and the layout's capacity. "
)
CONSULTING_STYLES = {
    GORDEN_STYLE: "Use comparable text slots for peer items. Choose a comparison, process or hierarchy per slide. ",
    MASTER_STYLE: "For a sequential argument prefer steps or a timeline. Use a distinct focus page for a decision. ",
    PENGYUYAN_STYLE: (
        "Use proposal-oriented modules: connect workstreams, steps or distinct alternatives to their outcomes. "
        "Favor a two-column comparison, a tightly aligned grid or a timeline when that relationship is genuine. "
    ),
    CYBER_STYLE: (
        "Use an exhibit-led decision brief: explain what the evidence shows, why it matters and what action or "
        "decision follows. When available, preserve the reporting period, population and unit for each metric. "
    ),
}
AUTHOR_GUIDANCE = {
    "auto": "Plan a new editorial composition per page based on its evidence, audience, and purpose. ",
    "gorden-ppt-skill": GORDEN_OUTLINE + GORDEN_SLIDE,
    "ppt-master": "Choose slide roles and one visual relationship per page. Use editable diagrams for structure, flow and dependencies. ",
    "pengyuyan-ppt-skill": "Plan a situation-complication-resolution story. For each point establish a claim, an example and an implication. ",
    "cyber-ppt": "Create an evidence-led decision story. Use source IDs, quantities, periods and exceptions where supported, and identify unreliable evidence. ",
    "landppt": "Organize the deck into self-contained spoken beats. Give a natural opening, concrete explanation and a clear transition per page. ",
    "presentations": "Use actionable headlines where supported, visible evidence with scope and units, editorial composition and natural speaker notes. ",
}


def public_skills() -> dict:
    return {
        "sources": [{"name": name, "role": role, "url": url} for name, url, role in AUTHOR_SKILLS.values()],
        "skills": [{"id": id, "name": name, "applies_to": role}
                   for id, (name, _, role) in AUTHOR_SKILLS.items()],
    }

