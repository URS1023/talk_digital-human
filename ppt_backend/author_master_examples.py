"""Fill the three exported PPT Master workspaces with reusable example decks."""

from pathlib import Path
import sys

from ppt_backend.content import BUILTIN_TEMPLATES
from ppt_backend.models import Chart, ImagePlacement, Slide
from ppt_backend.native_deck import build_native


def example(title, layout, *bullets, subtitle="", visual="list", image=None, chart=None):
    return Slide(title=title, layout=layout, bullets=list(bullets), subtitle=subtitle, visual=visual,
                 image=image, chart=chart, notes="模板示例：用于展示相应页型和内容组织。")


def write_samples(root: Path, photo: Path):
    image = ImagePlacement(asset_id="a" * 32, alt_text="AI 生成的仓储作业示意图")
    decks = {
        "style-ppt-master": [
            example("从订单接入到履约闭环", "cover", subtitle="技术路线｜四道关口连通订单、库存、出库与结算"),
            example("四道关口覆盖一次完整履约", "agenda", "接入：检查客户、商品和交付地址", "占用：核对可售库存和并发冲突",
                    "出库：扫码复核并记录物流单号", "结算：核对发货、开票和应收"),
            example("关键链路与异常处理", "section", subtitle="每道关口明确输入、结果和异常归属"),
            example("从接单到结算，必须验证四个交接点", "content", "订单接入\n唯一编号防止重复创建",
                    "库存占用\n缺货先回传预计到货时间", "仓库出库\n复核批次与物流单号", "财务结算\n差额进入对账工单",
                    visual="timeline"),
            example("试点先跑通正向链路与退货异常", "summary", "用同一订单编号追踪接单、出库、开票和退货",
                    "运营核对滞留节点，财务签认对账差额"),
        ],
        "style-ppt-master-report": [
            example("仓储试点的决策报告", "cover", subtitle="主管审议｜对账口径、试点信号与扩围条件"),
            example("三个问题决定是否扩围", "agenda", "数据：复核所有记录的来源和分母", "流程：检查待处理异常是否有负责人",
                    "决策：确认扩围所需的样本与签认"),
            example("先读对账结果，再审异常记录", "section", subtitle="下页图表为演示数据，用于展示汇报方式"),
            example("演示情景中，对账率逐轮提高", "content", "演示数值由 72% 升至 93%，末轮仍有差异需核对。",
                    "扩大试点前按异常原因抽样，并记录未匹配的业务单据。",
                    chart=Chart(title="三轮复核的对账率", categories=["首轮", "中轮", "末轮"], values=[72, 86, 93],
                                unit="%", source="演示数据，仅用于展示图表布局")),
            example("下一步：复核差异，再提交扩围决定", "summary", subtitle="交付对账清单、异常归属与试点签认记录"),
        ],
        "style-ppt-master-editorial": [
            example("一笔库存差异的来路", "cover", subtitle="仓储观察｜从现场扫描回到系统记录", image=image),
            example("现场、单据和对账记录各回答一个问题", "agenda", "现场扫描回答哪件货发生了移动",
                    "系统单据回答移动何时生效", "对账记录回答差异由谁处理与复核"),
            example("顺着一次扫描追查", "section", subtitle="找到原始记录，再核对它进入系统的时间"),
            example("现场扫描与系统入账有各自的时点", "content", "先用货位和批次定位扫描记录，保存作业时间。",
                    "再查过账凭证的版本与生效时间，判断差异出现在哪个环节。",
                    "发现延迟时记录责任人和补录时间，复核凭证与现场记录后关闭。", image=image),
            example("下一次复核，从原始凭证开始", "summary", subtitle="现场扫码记录 · 系统凭证 · 差异关闭记录", image=image),
        ],
    }
    for style, pages in decks.items():
        raw, _ = build_native(root, pages, BUILTIN_TEMPLATES[style], {image.asset_id: photo.read_bytes()}, pages[0].title)
        (root / "native-skill-masters" / style / "sample.pptx").write_bytes(raw)


if __name__ == "__main__":
    write_samples(Path(sys.argv[1]), Path(sys.argv[2]))
