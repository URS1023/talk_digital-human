"""Editable example pages used by the skill templates and their reviewers."""

from ppt_backend.deck_skills import CYBER_STYLE, GORDEN_STYLE, MASTER_STYLE, PENGYUYAN_STYLE
from ppt_backend.models import Chart, Slide, Template

SAMPLE_THEMES = {
    GORDEN_STYLE: ("统一经营口径，再扩展到跨部门协同", "经营流程标准化方案",
                   ["数据基础：以统一主数据支撑账务和库存对齐。",
                    "流程衔接：把审批结果和实际业务单据关联。",
                    "管理机制：为异常、复查和结案指定负责人。"], "cards"),
    MASTER_STYLE: ("企业系统如何分阶段升级", "现代化架构路线评审",
                   ["基础层：识别系统边界，统一编码和数据定义。",
                    "集成层：用接口连接订单、库存与财务事件。",
                    "应用层：用试点检验新流程并记录可回退条件。"], "steps"),
    PENGYUYAN_STYLE: ("让分散的项目需求汇入同一交付方案", "咨询项目实施蓝图",
                      ["访谈：与业务和技术负责人确认典型案例及约束。",
                       "分析：针对关键问题拆解证据、影响和待验证假设。",
                       "试点：选择可衡量的工作流验证收益与执行成本。"], "cards"),
    CYBER_STYLE: ("示例中，试点复测通过率逐轮上升", "数据与决策评审",
                  ["观察：终验较首轮高 29 个百分点，分析时按轮次比较。",
                   "行动：检查未通过条目，并按约定流程决定是否签署。"], "focus"),
}


def sample_slides(theme: Template) -> list[Slide]:
    title, subject, points, visual = SAMPLE_THEMES.get(theme.id, (
        "先统一验收口径，再安排交付", "项目交付验收",
        ["对齐范围：确认交付物和验收条件", "收集证据：归档测试记录与确认邮件",
         "确认签署：完成交接并明确后续负责人"], "list",
    ))
    chart = None
    if theme.id == CYBER_STYLE:
        chart = Chart(title="复测通过率", categories=["首轮", "复测", "终验"],
                      values=[62, 78, 91], unit="%", source="模板演示数据")
    return [
        Slide(layout="cover", title=subject, subtitle="典型业务案例与行动安排", bullets=points[:3]),
        Slide(layout="agenda", title="把问题、证据和行动串起来", subtitle=subject, bullets=points[:3]),
        Slide(layout="section", title="方案与证据", subtitle=subject, bullets=points[:2]),
        Slide(layout="content", title=title, subtitle=subject, bullets=points, visual=visual, chart=chart),
        Slide(layout="summary", title="确定试点、负责人和复盘节点", subtitle=subject,
              bullets=["限定范围：选定一条可验证的业务链路。", "安排验证：固定数据口径并设置复查日期。",
                       "推进交接：记录结论、负责人和下一步。"], visual="steps"),
    ]
