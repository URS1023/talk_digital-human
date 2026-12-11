// Standalone prototype layouts built with the bundled Presentations authoring engine.
import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [runtime, output] = process.argv.slice(2);
const { Presentation, PresentationFile } = await import(pathToFileURL(path.resolve(runtime)).href);
const font = "Microsoft YaHei";
const models = [
  { id: "style-presentations-review", name: "运营审阅与证据", ink: "#202B38", accent: "#176D63", accentLight: "#DCECE5", paper: "#F7F9F6",
    type: "review", subtitle: "试点验收材料示范。所有数值均为演示数据。" },
  { id: "style-presentations-decision", name: "管理层方案比较", ink: "#232320", accent: "#753C2D", accentLight: "#F1DFCE", paper: "#FFF9F1",
    type: "decision", subtitle: "评审围绕范围、投入与回退条件展开。" },
];

function shape(page, name, x, y, w, h, fill = "none") {
  return page.shapes.add({ name, geometry: "rect", position:{left:x, top:y, width:w, height:h},
    fill, line:{fill:"none", width:0, style:"solid"} });
}

function text(page, style, name, words, x, y, w, h, size, options = {}) {
  const box = shape(page, name, x, y, w, h);
  box.text = words;
  box.text.style = { fontFamily:font, fontSize:`${size}pt`, color:style.ink, verticalAlignment:"middle", ...options };
  return box;
}

for (const style of models) {
  const deck = Presentation.create({slideSize:{width:1280, height:720}});
  const slide = () => {
    const page = deck.slides.add();
    page.background.fill = style.paper;
    return page;
  };
  const bodyHeader = (page, title, subtitle) => {
    text(page,style,"title",title,58,43,1160,60,30,{bold:true});
    text(page,style,"subtitle",subtitle,58,119,1160,34,14);
  };
  const cover = slide();
  shape(cover,"accent rule",58,136,92,6,style.accent);
  text(cover,style,"title",style.name,58,191,1084,112,51,{bold:true});
  text(cover,style,"subtitle",style.subtitle,62,334,870,82,23);
  shape(cover,"right rail",1236,0,44,720,style.accent);

  const analytical = slide();
  if (style.type === "review") {
    bodyHeader(analytical,"复测改进后，剩余异常集中在交接环节","示例按同一通过口径统计三轮试点检查");
    text(analytical,style,"exhibit-title","测试通过的检查项数",60,197,698,42,17,{bold:true});
    analytical.charts.add("bar", { position:{left:61,top:258,width:684,height:330},
      categories:["首轮","调整后","交接前"], series:[{name:"通过项",values:[18,26,29],fill:style.accent}],
      hasLegend:false, dataLabels:{showValue:true,position:"outEnd"},
      yAxis:{majorGridlines:{style:"solid",fill:"#D5DEDA",width:1}} });
    shape(analytical,"vertical divider",797,192,2,397,"#CBD9D3");
    text(analytical,style,"bullet0-label","已确认的改进",837,216,344,36,17,{bold:true,color:style.accent});
    text(analytical,style,"bullet0","用统一的物料编码反查订单和库存。更新口径后，保留原始单据及差异记录。",837,263,344,103,16);
    text(analytical,style,"bullet1-label","交接前的复查",837,407,344,36,17,{bold:true,color:style.accent});
    text(analytical,style,"bullet1","核对剩余异常是否影响发运或对账。每条待办明确复查证据、处理人和完成时间。",837,453,344,133,16);
  } else {
    bodyHeader(analytical,"单仓试点更适合验证流程，多仓扩展需要统一口径","两种方案共享同一验收目标，区别在于回退条件和并行工作量");
    const compare = [
      ["单仓试点", "范围和投入", "集中核对一条订单链路，把数据、权限和操作责任拉到同一份清单中。", "核验重点", "可逐笔对照、可回退，有清晰的接收和异常处理负责人。"],
      ["多仓扩展", "范围和投入", "同时接入跨仓调拨与库存同步，要求各仓使用一致的主数据和异常定义。", "核验重点", "对齐仓级口径，测试不同仓库的连接、证据和回退条件。"],
    ];
    compare.forEach(([heading,labelA,bodyA,labelB,bodyB],i)=>{
      const x=58+i*605;
      shape(analytical,"rule",x,215,559,3,style.accent);
      text(analytical,style,`column${i}`,heading,x,234,556,45,21,{bold:true,color:style.accent});
      text(analytical,style,`label${i}a`,labelA,x,302,556,33,15,{bold:true});
      text(analytical,style,`bullet${i*2}`,bodyA,x,345,543,93,16);
      text(analytical,style,`label${i}b`,labelB,x,468,556,33,15,{bold:true});
      text(analytical,style,`bullet${i*2+1}`,bodyB,x,511,543,93,16);
    });
  }
  text(analytical,style,"source",style.type==="review"?"资料  项目验收演示数据":"资料  方案评审示例",59,667,900,22,9);

  const ending = slide();
  bodyHeader(ending,"把验收结论转成交接安排","会议上逐项确认交付记录、责任人与复查时间");
  const actions = [
    ["清单", "确认验收范围、交付物版本及可回查的位置。", "交付负责人"],
    ["证据", "在签署记录旁引用原始单据、测试结果和复查说明。", "接收方"],
    ["待办", "明确尚未关闭事项的负责人、承诺日期和回看安排。", "项目经理"],
  ];
  actions.forEach(([title, copy, owner], i) => {
    const y=215+i*124;
    shape(ending,"row background",60,y,1160,102,i%2 ? style.accentLight : style.paper);
    shape(ending,"row rule",60,y,1160,1,style.accent);
    text(ending,style,`step${i}`,title,78,y+24,150,44,21,{bold:true,color:style.accent});
    text(ending,style,`bullet${i}`,copy,260,y+13,680,74,18);
    text(ending,style,`owner${i}`,owner,992,y+24,213,44,16,{bold:true});
  });
  const folder = path.join(output, style.id);
  await fs.mkdir(folder,{recursive:true});
  const bytes = await PresentationFile.exportPptx(deck);
  await bytes.save(path.join(folder,"master.pptx"));
}
