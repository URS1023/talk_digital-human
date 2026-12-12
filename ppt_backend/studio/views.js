export const stages = [
  ["setup", "输入主题"], ["outline", "编辑大纲"], ["editor", "逐页编辑"],
];

const layouts = {
  cover: "封面", agenda: "目录", section: "章节", content: "内容", summary: "总结",
};

export function escape(value = "") {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

export function button(action, label, options = {}) {
  const { variant = "", id, disabled = false, pressed, title } = options;
  return `<button type="button" class="button ${variant}" data-action="${action}"
    ${id ? `data-id="${escape(id)}"` : ""} ${disabled ? "disabled" : ""}
    ${pressed === undefined ? "" : `aria-pressed="${pressed}"`}
    ${title ? `aria-label="${escape(title)}" title="${escape(title)}"` : ""}>${escape(label)}</button>`;
}

function options(values, value) {
  return Object.entries(values).map(([id, label]) =>
    `<option value="${escape(id)}"${id === value ? " selected" : ""}>${escape(label)}</option>`).join("");
}

function field(label, id, markup) {
  return `<div class="field"><label for="${id}">${label}</label>${markup}</div>`;
}

function input(id, value, maxlength, attributes = "") {
  return `<input id="${id}" value="${escape(value)}" maxlength="${maxlength}" ${attributes}>`;
}

function textarea(id, value, rows, maxlength, attributes = "") {
  return `<textarea id="${id}" rows="${rows}" ${maxlength ? `maxlength="${maxlength}"` : ""} ${attributes}>${escape(value)}</textarea>`;
}

function select(id, values, value, attributes = "") {
  return `<select id="${id}" ${attributes}>${options(values, value)}</select>`;
}

function stepPage(title, detail, content, {kind = "", artwork = false} = {}) {
  return `<section class="page ${kind}"><div class="page-inner">
    <div class="page-heading${artwork ? " with-art" : ""}">
      <div><h1 tabindex="-1" data-stage-heading>${title}</h1><p class="muted">${detail}</p></div>
      ${artwork ? '<img src="./image-ppt-preview.webp" width="320" height="180" alt="生图转可编辑 PPT 样稿，速冻蓝莓视觉分选工作站">' : ""}
    </div>
    <div id="job-status" class="work-status" aria-live="polite"></div>${content}</div></section>`;
}

export function assetList(state) {
  if (!state.setup.source_ids.length) return '<li class="hint">还没有上传资料</li>';
  return state.setup.source_ids.map((id) => {
    const asset = state.assets.get(id);
    const count = asset?.data?.chunks?.length;
    const notes = asset?.data?.warnings || [];
    return `<li class="asset-entry row between"><div class="grow">
      <div>${escape(asset?.filename || "已选资料")}</div>
      <div class="hint">${count ? `已提取 ${count} 段` : "已上传"}</div>
      ${notes.length ? `<div class="hint">${escape(notes[0])}</div>` : ""}</div>
      ${button("remove-source", "移除", { id, variant: "quiet", title: `移除资料 ${asset?.filename || ""}` })}</li>`;
  }).join("");
}

export function setupView(state) {
  const data = state.setup;
  const form = `<form id="setup-form" class="setup">
    <section class="panel pad stack" aria-labelledby="topic-settings-title">
      <h2 id="topic-settings-title">创作设置</h2>
      ${field("主题名称", "topic", input("topic", data.topic || data.title, 140, 'required placeholder="例如：如何开一次高效的项目周会"'))}
      ${field("创作要求", "requirements", textarea("requirements", data.requirements, 3, 1800,
        'placeholder="例如：针对项目经理，附一张可执行清单"'))}
      <div class="form-grid">
        ${field("页数", "page-count", `<input id="page-count" type="number" min="1" max="50" value="${data.page_count}" required>`)}
        ${field("语言", "language", select("language", {"zh-CN": "简体中文", en: "English"}, data.language))}
        ${field("目标受众", "audience", input("audience", data.audience, 100, 'placeholder="选填"'))}
        ${field("内容深度", "depth", select("depth", {concise:"精简", standard:"标准", detailed:"详细"}, data.depth))}
        ${field("页面比例", "ratio", select("ratio", {"16:9":"16:9 宽屏", "4:3":"4:3 标准"}, data.ratio))}
      </div>
    </section>
    <section class="panel pad stack" aria-labelledby="sources-title">
      <h2 id="sources-title">参考资料</h2>
      <div class="upload-frame">
        <input id="source-files" class="sr-only" type="file" multiple accept=".txt,.md,.pdf,.docx,.pptx">
        <label for="source-files" class="button upload-label">上传参考资料</label>
        <span class="hint">TXT、Markdown、PDF、DOCX 或 PPTX，单个文件最多 20 MiB</span>
      </div>
      <ul id="source-list" class="asset-list" aria-label="已上传资料">${assetList(state)}</ul>
      ${field("补充文字", "source-text", textarea("source-text", data.source_text, 4, 20000, 'placeholder="也可以直接粘贴参考文字"'))}
    </section>
    <div class="setup-actions row">
      ${button("manual-outline", "手工编写大纲")}
      <button class="button primary" type="submit">${state.project?.outline.length ? "重新生成大纲" : "生成大纲"}</button>
    </div>
  </form>`;
  return state.imageMode
    ? stepPage("生图转可编辑 PPT", "输入主题或上传资料，确认大纲后逐页生成设计并提取图片。", form,
      {kind:"setup-page", artwork:true})
    : stepPage("创作演示文稿", "输入主题、上传资料或粘贴文字，然后生成可编辑的大纲。", form, {kind:"setup-page"});
}

function pageList(pages, selectedId, thumbnail = false) {
  return pages.map((page, index) => `<button type="button" class="page-select" data-action="select-page"
    data-id="${escape(page.id)}" aria-current="${page.id === selectedId}" aria-label="第 ${index + 1} 页 ${escape(page.title)}${page.hidden ? "，已隐藏" : ""}">
    <span class="num" aria-hidden="true">${index + 1}</span>${thumbnail
      ? `<span class="thumb" ${page.image_canvas ? `data-slide-thumb="${escape(page.id)}"` : ""}>
           <b>${escape(page.title)}</b><i></i><i></i><i></i></span>`
      : `<span class="line-title">${escape(page.title)}</span>`}</button>`).join("");
}

export function selectedPage(state) {
  const pages = activePages(state);
  return pages.find((page) => page.id === state.pageId) || pages[0];
}

export function activePages(state) {
  return (state.step === "outline" ? state.project?.outline : state.project?.slides) || [];
}

export function pageButtons(state) {
  return pageList(activePages(state), state.pageId, state.step === "editor");
}

function pageActions(index, count) {
  return `<div class="row">
    ${button("page-up", "上移", { disabled: index === 0 })}
    ${button("page-down", "下移", { disabled: index === count - 1 })}
    ${button("copy-page", "复制页", { disabled: count >= 50 })}
    ${button("delete-page", "删除页", { variant: "danger quiet", disabled: count <= 1 })}
  </div>`;
}

function pageFields(page, edit = false) {
  return `
    ${field("页面标题", "page-title", input("page-title", page.title, 140, 'data-field="title" required'))}
    ${edit ? field("副标题", "page-subtitle", input("page-subtitle", page.subtitle, 420, 'data-field="subtitle"')) : ""}
    ${field("页面版式", "page-layout", select("page-layout", layouts, page.layout, 'data-field="layout"'))}
    ${field("页面要点", "page-bullets", textarea("page-bullets", page.bullets.join("\n"), edit ? 5 : 6, null,
      'data-field="bullets" aria-describedby="bullet-help"'))}
    <p id="bullet-help" class="hint">每行一个要点，最多 8 行，每行 300 字。</p>`;
}

export function outlineView(state) {
  const page = selectedPage(state);
  const pages = state.project.outline;
  return stepPage("编辑大纲", "调整页序和每页内容，生成时将使用保存后的大纲。", `
    <div class="step-split">
      <aside class="panel" aria-labelledby="outline-pages-title">
        <div class="surface-header row between"><h2 id="outline-pages-title">大纲页面</h2><span class="hint">${pages.length} 页</span></div>
        <div id="page-list" class="page-list">${pageButtons(state)}</div>
        <div class="sidebar-footer">${button("add-page", "+ 添加大纲页", { disabled: pages.length >= 50 })}</div>
      </aside>
      <div class="panel pad stack">
        ${page ? `
          <div class="row between"><h2>第 ${pages.indexOf(page) + 1} 页</h2>${pageActions(pages.indexOf(page), pages.length)}</div>
          ${pageFields(page)}
          ${field("讲稿提纲", "outline-notes", textarea("outline-notes", page.notes, 3, 4000, 'data-field="notes"'))}
          ${references(state, page)}
        ` : '<p class="hint">添加一页开始编写。</p>'}
      </div>
    </div>
    <div class="bottom-actions">${button("go-setup", "返回主题")}${button("save", "保存大纲")}
    ${state.imageMode ? "" : button("go-templates","选择样板（可选）",{disabled:!pages.length})}
    ${button("get-quote", "生成 PPT", { variant: "primary", disabled: !pages.length })}</div>`);
}

export function generationView() {
  return stepPage("逐页生成", "点击页码查看整页设计和组装后的页面。", "", {kind:"generation-page"});
}

function templateStyle(theme, ratio = "16:9") {
  const safe = (color, fallback) => /^#[0-9a-f]{6}$/i.test(color) ? color : fallback;
  return `--slide-bg:${safe(theme?.background, "#f7f9ff")};--slide-ink:${safe(theme?.foreground, "#172554")};
    --slide-accent:${safe(theme?.accent, "#365bcf")};--slide-ratio:${ratio === "4:3" ? "4/3" : "16/9"}`;
}

export function templatesView(state) {
  const cards = state.templates.map((theme) => {
    const chosen = state.project.template_id === theme.id;
    return `<button type="button" class="panel template-card" data-action="pick-template" data-id="${theme.id}"
      aria-pressed="${chosen}" aria-label="${escape(theme.name)}">
      ${theme.id.startsWith("gorden-") ? `<img class="template-demo" style="width:100%;object-fit:contain" data-template-preview="${theme.id}" alt="${escape(theme.name)}原稿预览">` : `<div class="template-demo" style="${templateStyle(theme)}" aria-hidden="true">
        <strong>${escape(state.project.title)}</strong><span class="rule"></span><span class="rule"></span>
      </div>`}<div class="template-card-meta row between"><span>${escape(theme.name)}</span><span>${chosen ? "已选" : ""}</span></div>
    </button>`;
  }).join("");
  const pending = state.project.outline.filter((page) => !state.project.slides.some((slide) => slide.id === page.id)).length;
  return stepPage("选择样板", "选择 Gorden 原生样板，或使用原创模式。", `
    <div class="template-grid" aria-label="模板">${cards}</div>
    <div class="bottom-actions">
      ${button("go-outline", "返回大纲")}
      ${state.project.slides.length ? button("go-editor", "返回编辑") : ""}
      ${button("get-quote", pending ? "生成幻灯片" : "重新生成幻灯片", { variant: "primary", disabled: !state.project.outline.length })}
    </div>`);
}

function references(state, page) {
  if (!page.references.length) return "";
  const entries = page.references.map((ref) => {
    const asset = state.assets.get(ref.asset_id);
    const chunk = asset?.data?.chunks?.find((item) => item.locator === ref.locator);
    return `<details><summary>${escape(asset?.filename || "参考资料")} · ${escape(ref.locator)}</summary>
        <p class="hint">${escape(chunk?.text?.slice(0, 600) || "可在参考资料中查看。")}</p></details>`;
  });
  return `<div class="stack"><h3>引用来源</h3>${entries.join("")}</div>`;
}

function slideMedia(slide, imageURL) {
  if (slide.image) return imageURL
    ? `<img src="${escape(imageURL)}" alt="${escape(slide.image.alt_text || "幻灯片配图")}">`
    : '<span class="hint">配图加载中</span>';
  if (slide.table) {
    const cols = slide.table.headers.map((text) => `<th scope="col">${escape(text)}</th>`).join("");
    const rows = slide.table.rows.map((row) => `<tr>${row.map((value) => `<td>${escape(value)}</td>`).join("")}</tr>`).join("");
    return `<table class="mini-table"><thead><tr>${cols}</tr></thead><tbody>${rows}</tbody></table>`;
  }
  if (slide.chart) {
    const max = Math.max(...slide.chart.values.map(Math.abs), 1);
    return `<b>${escape(slide.chart.title)}</b><div class="mini-bars">${slide.chart.categories.map((name, index) =>
      `<div class="mini-bar"><span>${escape(name)}</span><i style="width:${Math.abs(slide.chart.values[index]) / max * 100}%" aria-hidden="true"></i><b>${slide.chart.values[index]}${escape(slide.chart.unit)}</b></div>`
    ).join("")}</div>${slide.chart.source ? `<small>${escape(slide.chart.source)}</small>` : ""}`;
  }
  return "";
}

export function slidePreview(state, imageURL = "") {
  const slide = selectedPage(state);
  if (!slide) return '<p class="hint">添加幻灯片即可开始编辑。</p>';
  if (slide.image_canvas) return imageURL
    ? `<img class="presentation-image" src="${escape(imageURL)}" alt="${escape(slide.title)}">`
    : '<p class="hint">载入页面预览中…</p>';
  const index = state.project.slides.indexOf(slide) + 1;
  const points = slide.bullets.map((value) => `<li>${escape(value)}</li>`).join("");
  const contents = slideMedia(slide, imageURL);
  return `<div class="slide-frame"><div class="slide-inner ${slide.layout === "cover" ? "cover" : ""}">
    <div class="slide-accent" aria-hidden="true"></div>
    <button type="button" class="slide-title" data-action="focus-title" aria-label="编辑画布标题">${escape(slide.title || "未命名页面")}</button>
    ${slide.subtitle ? `<button type="button" class="slide-subtitle" data-action="focus-subtitle" aria-label="编辑画布副标题">${escape(slide.subtitle)}</button>` : ""}
    <div class="slide-body">${points ? `<ul class="slide-points">${points}</ul>` : ""}${contents ? `<div class="slide-media">${contents}</div>` : ""}</div>
    <div class="slide-page">${String(index).padStart(2, "0")}</div>
  </div></div>`;
}

function mediaTools(slide) {
  return `<div class="stack">
    <div class="row between"><h3>页面素材</h3>${slide.image || slide.chart || slide.table ? button("remove-media", "移除", { variant: "quiet" }) : ""}</div>
    <div class="row">
      <input type="file" id="slide-image" class="sr-only" accept="image/png,image/jpeg,image/webp">
      <label for="slide-image" class="button">上传图片</label>
      ${button("edit-table", slide.table ? "编辑表格" : "添加表格")}
      ${button("edit-chart", slide.chart ? "编辑图表" : "添加图表")}
    </div>
    ${slide.image ? field("图片说明", "alt-text", input("alt-text", slide.image.alt_text, 240, 'data-field="alt_text"')) : ""}
  </div>`;
}

function imageCanvasFields(slide) {
  const bodyTexts = slide.image_canvas.texts
    .map((item, index) => ({item, index})).filter(({item}) => item.field === "text");
  return `
    ${field("页面标题", "page-title", input("page-title", slide.title, 140, 'data-field="title" required'))}
    ${slide.image_canvas.texts.some((item) => item.field === "subtitle")
      ? field("副标题", "page-subtitle", input("page-subtitle", slide.subtitle, 420, 'data-field="subtitle"')) : ""}
    <label class="field">画布底色<input type="color" data-field="canvas-background" value="${escape(slide.image_canvas.background)}"></label>
    <details class="inspector-group" open><summary>页面文字</summary>
      <div class="stack">
      ${bodyTexts.map(({item, index}, number) =>
        field("正文 " + (number + 1), "canvas-" + index,
          textarea("canvas-" + index, item.text, 2, 240, `data-field="canvas-${index}"`))).join("")}
      </div>
    </details>
    <details class="inspector-group"><summary>独立图片</summary><div class="stack">
      ${slide.image_canvas.photos.map((photo, i) => `<label class="field">${escape(photo.subject)}<input
        type="file" data-photo="${i}" accept="image/png,image/jpeg,image/webp"></label>`).join("")}
    </div></details>
    ${slide.table ? button("edit-table", "编辑表格") : ""}
    ${slide.chart ? button("edit-chart", "编辑图表") : ""}`;
}

export function editorView(state) {
  const slide = selectedPage(state);
  const pages = state.project.slides;
  const theme = state.templates.find((item) => item.id === state.project.template_id);
  const tabs = [["content", "页面属性"], ["sources", "引用"], ["quality", "质检"]];
  const inspector = !slide ? '<p class="hint">请选择一页。</p>' : {
    content: `${slide.image_canvas ? imageCanvasFields(slide) : pageFields(slide, true) + mediaTools(slide)}
      <label class="check"><input type="checkbox" data-field="hidden" ${slide.hidden ? "checked" : ""}>导出时默认隐藏此页</label>`,
    sources: references(state, slide) || '<p class="hint">当前页没有引用资料。</p>',
    quality: `${button("run-checks", "检查幻灯片")}
      <div id="checks-results">${(state.issues || []).length ? state.issues.map((issue) =>
        `<div class="issue-line"><button type="button" class="button quiet" data-action="select-page" data-id="${issue.slide_id}">第 ${issue.page} 页</button>
        <p class="hint">${escape(issue.message)}</p></div>`).join("") : state.issues ? "未发现需要处理的问题。" : ""}</div>`,
  }[state.inspector];
  return `<section class="workspace" aria-label="幻灯片编辑器" style="${templateStyle(theme, state.project.ratio)}">
    <aside class="sidebar-left" aria-label="页面缩略图">
      <div class="surface-header row between"><h2>页面缩略图</h2><span class="hint">${pages.length} 页</span></div>
      <div class="page-list" id="page-list">${pageButtons(state)}</div>
      <div class="sidebar-footer">${button("add-page", "+ 新建页面", { disabled: pages.length >= 50 })}</div>
    </aside>
    <div class="editor-main">
      <div class="editor-tools">
        ${button("focus-title", "编辑文字", { variant: "quiet", disabled: !slide })}
        ${slide ? pageActions(pages.indexOf(slide), pages.length) : ""}
      </div>
      <div id="job-status" aria-live="polite"></div>
      ${state.generationIssues.length ? `<div class="job-bar row between"><span>有 ${state.generationIssues.length} 页未生成</span>${button("get-quote", "重试失败页")}</div>` : ""}
      <div class="canvas" id="canvas" aria-label="当前幻灯片预览">${slidePreview(state, state.imageURL)}</div>
      ${slide ? `<div class="notes-panel">
        <div class="row between"><label for="slide-notes">演讲稿</label><span id="notes-count" class="hint">${slide.notes.length} 字</span></div>
        ${textarea("slide-notes", slide.notes, 3, 4000, 'data-field="notes" placeholder="为当前页写演讲稿"')}
      </div>` : ""}
    </div>
    <aside class="sidebar-right" aria-label="创作辅助面板">
      <div class="inspector-tabs" aria-label="属性视图">${tabs.map(([id, label]) =>
        button("inspector", label, { id, variant: "quiet", pressed: state.inspector === id })).join("")}</div>
      <div class="properties">${inspector}</div>
    </aside>
  </section>`;
}
