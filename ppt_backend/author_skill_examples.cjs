// Native PowerPoint specimens based on the two skills' published reference pages.
const path = require("node:path");
const fs = require("node:fs");

const [packagePath, output] = process.argv.slice(2);
const PptxGenJS = require(path.resolve(packagePath));

const presets = [
  { id: "style-pengyuyan-consulting", name: "PengyuyanPPT", blueprint: "palette-05.png",
    background: "F2F3EF", accent: "1F5B4D", secondary: "D7E3DD", border: "D7D9D3", columns: 2 },
  { id: "style-cyber-consulting", name: "CyberPPT", blueprint: "palette-04.png",
    background: "F7F6F0", accent: "12355B", secondary: "E1E8ED", border: "C9CDD1", columns: 3 },
  { id: "style-pengyuyan-matrix", name: "PengyuyanPPT", blueprint: "palette-03.png",
    background: "F4F1EA", accent: "8A1538", secondary: "EFE0E6", border: "D8D3CA", mode: "matrix" },
  { id: "style-pengyuyan-rollout", name: "PengyuyanPPT", blueprint: "palette-06.png",
    background: "F4F0E8", accent: "9A5A2E", secondary: "F0E1D1", border: "D8D5CE", mode: "roadmap" },
  { id: "style-cyber-platform", name: "CyberPPT", blueprint: "palette-08.png",
    background: "F4F5F6", accent: "4B2E83", secondary: "EAE4F2", border: "C8CCD0", mode: "platform" },
  { id: "style-cyber-board", name: "CyberPPT", blueprint: "palette-07.png",
    background: "F6F6F4", accent: "7E570F", secondary: "EFE8D7", border: "DADADA", mode: "board" },
];

async function build(style) {
  const deck = new PptxGenJS();
  deck.layout = "LAYOUT_WIDE";
  deck.author = "PPT 工作台";
  deck.subject = `${style.name} ${style.blueprint} 原生版式样稿`;
  deck.lang = "zh-CN";
  const cover = deck.addSlide();
  const slide = deck.addSlide();
  slide.background = { color: style.background };
  const accent = style.accent;
  const rect = (x, y, w, h, fill, line = fill) => slide.addShape(deck.ShapeType.rect, {
    x, y, w, h, fill: { color: fill }, line: { color: line, width: .45 },
  });
  const txt = (value, x, y, w, h, fontSize, color = "21302F", bold = false, objectName) =>
    slide.addText(value, { x, y, w, h, fontFace: "Microsoft YaHei", fontSize, color, bold,
      margin: 0, valign: "mid", breakLine: false, objectName });
  const label = (value, x, y, w) => {
    rect(x, y, w, .27, accent);
    txt(value, x + .10, y, w - .20, .27, 9, "FFFFFF", true);
  };

  async function save() {
    cover.background = { color: style.background };
    cover.addShape(deck.ShapeType.rect, {x:8.35,y:0,w:4.983,h:7.5,fill:{color:accent},line:{color:accent}});
    cover.addText(style.mode === "board" ? "经营与投资审议" : style.mode === "platform" ? "企业系统智能化架构"
      : style.mode === "matrix" ? "系统上线方案比较" : style.mode === "roadmap" ? "ERP 试点实施路线" : "企业系统试点决策简报",
      {x:.64,y:1.71,w:7.09,h:1.02,fontFace:"Microsoft YaHei",fontSize:36,bold:true,color:"101820",margin:0,objectName:"title"});
    cover.addText("项目评审材料示例", {x:.67,y:3.04,w:7.05,h:.45,fontFace:"Microsoft YaHei",fontSize:16,color:accent,margin:0,objectName:"subtitle"});
    const coverPoints = ["用一条业务链路验证数据与流程关系。", "将实施条件与证据一起转入评审。", "确定交接责任人及后续复查窗口。"];
    coverPoints.forEach((point,i) => cover.addText(point,{x:8.76,y:1.6+i*1.04,w:4.05,h:.54,fontFace:"Microsoft YaHei",
      fontSize:15,color:"FFFFFF",margin:0,objectName:`bullet${i}`}));
    const final = deck.addSlide();
    final.background = { color: style.background };
    final.addText("从评审结论到实施安排", {x:.42,y:.42,w:12.47,h:.60,fontFace:"Microsoft YaHei",fontSize:27,bold:true,
      color:"101820",margin:0,objectName:"title"});
    final.addText("逐项明确证据、任务负责人和下一次复查", {x:.43,y:1.14,w:12.45,h:.35,fontFace:"Microsoft YaHei",
      fontSize:13,color:accent,margin:0,objectName:"subtitle"});
    const signOff = ["把批准的业务范围写入项目记录，附上原始输入的位置。", "为尚未关闭的事项分配复查人，注明需要补充的材料。",
      "用下一次检查结果决定继续、暂停或回退，并保留变化原因。"];
    signOff.forEach((point,i) => {
      const y=1.78+i*1.36;
      final.addShape(deck.ShapeType.rect,{x:.43,y,w:12.46,h:1.1,fill:{color:i%2?style.secondary:"FFFFFF"},line:{color:style.border,width:.55}});
      final.addText(String(i+1).padStart(2,"0"),{x:.62,y:y+.29,w:.88,h:.44,fontFace:"Microsoft YaHei",fontSize:19,bold:true,color:accent,margin:0});
      final.addText(point,{x:1.46,y:y+.17,w:11,h:.72,fontFace:"Microsoft YaHei",fontSize:16,color:"101820",margin:0,objectName:`bullet${i}`});
    });
    if (!style.mode || style.mode === "matrix") {
      const explain = deck.addSlide();
      explain.background = {color:style.background};
      explain.addText("证据与业务判断",{x:.31,y:.52,w:12.55,h:.54,fontFace:"Microsoft YaHei",fontSize:24,margin:0,
        color:"101820",bold:true,objectName:"title"});
      explain.addText("根据输入材料对照业务现状、约束和后续行动",{x:.32,y:1.18,w:12.53,h:.34,fontFace:"Microsoft YaHei",
        fontSize:12,margin:0,color:accent,objectName:"subtitle"});
      const parts = ["核对需求：明确需要解决的业务问题、约束及涉及岗位。", "核对证据：列出能够支持判断的原始单据、测试记录和关键字段。",
                     "比较选择：解释每种备选方案的投入、影响与回退条件。", "确定行动：标记下次决策所需的材料及负责方。"];
      parts.forEach((part,i)=>{
        const x=.30+(i%2)*6.41, y=1.88+Math.floor(i/2)*2.38;
        explain.addShape(deck.ShapeType.rect,{x,y,w:6.29,h:2.13,fill:{color:i===0?style.secondary:"FFFFFF"},line:{color:style.border}});
        explain.addShape(deck.ShapeType.rect,{x,y,w:6.29,h:.06,fill:{color:accent},line:{color:accent}});
        explain.addText(part,{x:x+.18,y:y+.30,w:5.91,h:1.45,fontFace:"Microsoft YaHei",fontSize:17,margin:0,color:"101820",objectName:`bullet${i}`});
      });
    }
    const target = path.join(output, style.id);
    fs.mkdirSync(target, { recursive: true });
    await deck.writeFile({ fileName: path.join(target, "master.pptx") });
  }
  function header(title, subtitle) {
    txt("企 业 数 字 化  /  决 策 简 报", .30, .18, 8.0, .21, 10, accent, true);
    txt(title, .30, .52, 12.72, .52, 25, "101820", true, "title");
    txt(subtitle, .31, 1.10, 12.55, .25, 11, "58615F", false, "subtitle");
    rect(.30, 1.48, 12.73, .02, accent);
  }
  function footer() {
    rect(.30, 6.91, 12.73, .013, style.border);
    txt(`说明  |  示例业务情境  ·  ${style.name} 内置视觉蓝图 ${style.blueprint}`, .30, 7.01, 11.0, .20, 8, "58615F");
  }
  function block(title, body, x, y, w, h, slot) {
    rect(x, y, w, h, "FFFFFF", style.border);
    rect(x, y, w, .04, accent);
    txt(title, x + .16, y + .16, w - .32, .27, 12, accent, true);
    txt(body, x + .16, y + .54, w - .32, h - .66, 11.5, "273431", false, slot);
  }

  if (style.mode === "matrix") {
    header("流程影响与证据缺口共同决定试点范围", "先排除影响账务、发运和库存准确性的阻断项，再评估上线窗口");
    label("01   选项比较  |  场景、收益及约束", .30, 1.66, 8.15);
    const rows = [
      ["范围", "选项一 · 单仓试点", "选项二 · 多仓同步"],
      ["可验证链路", "订单、出库、对账形成闭环", "跨仓调拨与并行库存同步"],
      ["主要代价", "需要预留旧流程回退窗口", "同一时间占用更多数据治理资源"],
      ["验证要求", "逐笔留存订单、批次与凭证", "要求所有接入仓使用相同主数据"],
    ];
    slide.addTable(rows, { x:.30,y:1.99,w:8.15,h:3.43,colW:[1.65,3.25,3.25],rowH:.73,fontFace:"Microsoft YaHei",
      fontSize:12, margin:.12, border:{type:"solid",pt:.5,color:style.border}, fill:{color:"FFFFFF"} });
    label("02   决策条件", 8.66, 1.66, 4.37);
    block("阻断条件", "库存流水、财务凭证或签署记录缺一时，先复查问题，不进入下一批。", 8.66, 1.99, 4.37, 1.55, "bullet0");
    block("推荐方案", "先以单仓验证可追溯性，待口径稳定后，按规模和风险拆分第二轮接入。", 8.66, 3.70, 4.37, 1.66, "bullet1");
    block("审议事项", "确认试点仓、接收负责人、回退条件和复查窗口，并记录计划批准方。", .30, 5.61, 12.73, 1.05, "bullet2");
  } else if (style.mode === "roadmap") {
    header("四个决策门串起从试点到扩展的实施路线", "各阶段用交付证据决定是否前进，阶段日期由项目团队确认");
    const milestones = [
      ["界定", "选定业务链路，梳理接口和权限范围。", "链路清单、试点目标"],
      ["对齐", "清洗物料、客户和仓库编码，明确对账与差异处理规则。", "口径文档、对照样本"],
      ["复查", "用真实单据并行试跑，确认异常原因与修正结果。", "复查证据、回退结论"],
      ["推广", "扩大到同类场景，同时跟踪未关闭事项。", "交接记录、复盘计划"],
    ];
    rect(.60, 2.15, 12.06, .04, accent);
    milestones.forEach(([name, body, proof], i) => {
      const x=.30 + i * 3.20;
      rect(x, 1.79, .50, .72, accent);
      txt(String(i+1).padStart(2,"0"), x+.06,1.95,.35,.31,13,"FFFFFF",true);
      block(name, body, x,2.72,3.10,1.74,`bullet${i}`);
      block("验收输入", proof, x,4.66,3.10,1.16,`evidence${i}`);
    });
    txt("回退边界    任一关键单据不能回溯时，复查通过后再推进到下一阶段。", .43, 6.04, 12.23, .40, 12, accent, true);
  } else if (style.mode === "platform") {
    header("智能决策需要可解释的业务和授权层", "数据、权限、交易与反馈按层描述，避免模型推断直接覆盖业务记录");
    const layers = [
      ["体验层", "用户在工作台查看异常、审阅建议并确认要执行的动作。"],
      ["调度层", "把库存、采购、交付和对账任务路由至已有的处理链路。"],
      ["数据层", "引用授权的主数据、变更日志和原始单据，保留必要的版本号。"],
      ["反馈层", "收集审阅人给出的错误标签、回退原因和业务结果。"],
    ];
    label("01   四层架构与数据关系", .30, 1.65, 8.20);
    layers.forEach(([name, body], i) => {
      const y=1.99 + i * 1.10;
      rect(.30,y,8.20,1.0,i%2?"FFFFFF":style.secondary,style.border);
      txt(name,.47,y+.31,1.75,.35,16,accent,true);
      txt(body,2.18,y+.16,6.10,.69,12,"273431",false,`bullet${i}`);
    });
    label("02   护栏与决策", 8.72, 1.65, 4.31);
    block("权限校验", "在调用工具前对照岗位、审批范围以及可访问的业务数据。​", 8.72, 1.99, 4.31, 1.39, "evidence0");
    block("人工复核", "涉及实际交易、交接签署或敏感资料时由业务主体确认。", 8.72, 3.52, 4.31, 1.39, "evidence1");
    block("留痕", "记录建议、依据、操作者和结果，供抽查与复盘。", 8.72, 5.06, 4.31, 1.26, "evidence2");
  } else if (style.mode === "board") {
    header("扩大 ERP 试点前，需要先核验三类经营风险", "用于管理层议题审阅。指标位置可换成经核对的本期口径。");
    const measures = [["范围", "订单与库存"], ["约束", "主数据一致"], ["决策", "分批推广"]];
    measures.forEach(([name, value], i) => {
      const x=.30+i*4.26;
      rect(x,1.68,4.20,1.19,style.secondary,style.border);
      txt(name,x+.16,1.81,3.74,.24,11,accent,true);
      txt(value,x+.16,2.16,3.74,.45,20,"101820",true,`metric${i}`);
    });
    label("01   经营影响与审阅要点", .30, 3.10, 7.75);
    block("交付连续性", "从订单创建至出库对账核对实际影响，明确异常是否阻止签署。", .30, 3.43, 7.75, .98, "bullet0");
    block("组织准备度", "验证关键岗位能用新的数据口径和处理流程执行日常工作。", .30, 4.48, 7.75, .98, "bullet1");
    block("成本与回报", "依赖假设需要单独确认。以运行支出、改造人力和试点证据比较优先级。", .30, 5.53, 7.75, .98, "bullet2");
    label("02   本次待决定", 8.27, 3.10, 4.76);
    block("批准范围", "确认覆盖仓库及业务链路、试点负责人、转入正式运行的条件和下次回顾时间。", 8.27, 3.43, 4.76, 1.68, "evidence0");
    block("留存事项", "记录异议、补充证据和再次审阅需要的输入材料。", 8.27, 5.23, 4.76, 1.28, "evidence1");
  }

  if (style.mode) {
    footer();
    slide.addNotes("此代表页用可编辑文字、图形和表格承接后续内容，业务场景仅作版式演示。");
    await save();
    return;
  }

  txt("企 业 数 字 化  /  决 策 简 报", .30, .18, 8.0, .21, 10, accent, true);
  txt("试点核对能力在改善，是否扩展仍取决于异常闭环", .30, .52, 12.72, .52, 25, "101820", true, "title");
  txt("以订单、物料与库存的一致性检验跨部门流程  |  三轮验证为演示数据", .31, 1.10, 12.55, .25, 11,
    "58615F", false, "subtitle");
  rect(.30, 1.48, 12.73, .02, accent);

  const chartWidth = style.columns === 2 ? 7.55 : 6.00;
  label("01   观察  |  从首轮检查到终验", .30, 1.65, chartWidth);
  rect(.30, 1.93, chartWidth, 3.43, "FFFFFF", style.border);
  slide.addChart(deck.ChartType.bar, [{ name: "复测通过率", labels: ["首轮", "复测", "终验"], values: [.62, .78, .91] }], {
    x: .52, y: 2.10, w: chartWidth - .44, h: 2.65, barDir: "col", gapSize: 83,
    chartColors: [accent], catAxisLabelFontFace: "Microsoft YaHei", catAxisLabelFontSize: 10,
    valAxisMinVal: 0, valAxisMaxVal: 1, valAxisNumFmt: "0%", valAxisMajorUnit: .25,
    valAxisLabelFontSize: 9, showLegend: false, showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0%", dataLabelColor: accent,
    showBorder: false,
  });
  txt("+29 个百分点", .56, 4.83, 2.15, .31, 15, accent, true);
  txt("从首轮到终验。该演示数据用于检查图表可编辑性。", 2.63, 4.83, chartWidth - 2.66, .31, 9, "58615F");

  const right = .50 + chartWidth;
  const width = 13.03 - right;
  label("02   解释与决策条件", right, 1.65, width);
  const reasons = [
    ["口径一致", "按同一份物料主数据校验订单与库存。跨系统发现冲突时，回查单据和来源。"],
    ["重点复查", "把影响出入库、资金对账的异常单列。保留修正记录和接收方复核结果。"],
    ["推广条件", "完成阻断项复查后签署，后续事项进入行动清单。用试点周期复核扩展准备。"],
  ];
  reasons.forEach(([title, content], row) => {
    const y = 1.93 + row * 1.14;
    rect(right, y, width, 1.08, row === 1 ? style.secondary : "FFFFFF", style.border);
    rect(right, y, .057, 1.08, accent);
    txt(title, right + .17, y + .11, width - .34, .24, 12, accent, true);
    txt(content, right + .17, y + .43, width - .34, .46, 11, "273431", false, `bullet${row}`);
  });

  label("03   下一阶段的行动与交付", .30, 5.59, 12.73);
  const items = [["锁定范围", "选择一条可追溯的订单流程"], ["验收证据", "记录口径、数据与责任方"],
    ["决定推广", "基于复核结果讨论扩展边界"]];
  items.forEach(([title, body], index) => {
    const x = .30 + index * 4.26;
    rect(x, 5.87, 4.20, .75, style.secondary, style.border);
    txt(title, x + .14, 5.95, 1.38, .29, 11, accent, true);
    txt(body, x + 1.44, 5.95, 2.66, .48, 9.5, "273431");
  });
  rect(.30, 6.91, 12.73, .013, style.border);
  txt(`说明  |  示例数据  ·  ${style.name} 内置视觉蓝图 ${style.blueprint}`, .30, 7.01, 11.0, .20, 8, "58615F");
  txt("01", 12.52, 7.00, .48, .21, 9, accent, true);
  slide.addNotes("代表页重建。标题、论据、行动和图表均为可编辑对象。图表数字是演示数据。");
  await save();
}

Promise.all(presets.map(build)).catch(error => {
  process.stderr.write(String(error));
  process.exitCode = 1;
});
