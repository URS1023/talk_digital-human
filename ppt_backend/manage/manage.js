import { api, describe, hasToken, loadTemplateThumbnails, setToken } from "../studio/api.js";

const byId = (id) => document.getElementById(id);
const detail = byId("detail");
const results = byId("results");
const pageSize = 20;
const names = { tasks: "生成任务", projects: "PPT 项目", templates: "版式模板", skills: "生成技能", exports: "导出记录" };
const descriptions = {
  tasks: "查看大纲、逐页生成与交付任务的进度和错误。",
  projects: "搜索工作区作品并查看页数与保存版本。",
  templates: "预览实际渲染版式和新增工作区模板。",
  skills: "查看生成规则、模板工作流和讲解参考来源。",
  exports: "查询已生成文件并下载对应的历史版本。",
};
const jobTypes = { outline: "大纲", generate: "逐页生成", export: "导出" };
const statuses = { queued: "排队中", running: "运行中", completed: "已完成", partial: "部分完成", failed: "失败", cancelled: "已取消" };
const compositions = { editorial: "纵向正文", cards: "卡片网格", sidebar: "侧栏对照" };
const state = { view: "tasks", page: 0, status: "", kind: "", query: "", version: 0, items: [] };
const html = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[ch]);
const date = (value) => new Intl.DateTimeFormat("zh-CN", { dateStyle: "short", timeStyle: "short" }).format(new Date(value));

function message(text = "") {
  const box = byId("message");
  box.textContent = text;
  box.hidden = !text;
}

function signedIn(value) {
  byId("login").hidden = value;
  byId("workspace").hidden = !value;
  byId("logout").hidden = !value;
}

function options(entries, selected) {
  return Object.entries(entries).map(([value, label]) =>
    `<option value="${html(value)}"${value === selected ? " selected" : ""}>${html(label)}</option>`).join("");
}

function table(headers, rows, total) {
  return `<div class="table-scroll"><table><thead><tr>${headers.map((item) =>
    `<th scope="col">${html(item)}</th>`).join("")}</tr></thead>
    <tbody>${rows || `<tr><td colspan="${headers.length}">没有符合条件的记录</td></tr>`}</tbody></table></div>
    <div class="actions pagination"><small>共 ${total} 条</small>
      <button data-page="prev" ${state.page === 0 ? "disabled" : ""}>上一页</button>
      <button data-page="next" ${(state.page + 1) * pageSize >= total ? "disabled" : ""}>下一页</button>
    </div>`;
}

function renderJobs(data) {
  const rows = data.items.map((job, index) => {
    const format = job.result.filename?.split(".").at(-1)?.toUpperCase();
    const type = format || jobTypes[job.kind];
    const showCancel = ["queued", "running"].includes(job.status) && !job.cancel_requested;
    return `<tr><td>${html(job.project_title)}</td><td>${html(type)}</td>
      <td><span class="pill" data-status="${job.status}">${html(statuses[job.status])}</span></td>
      <td>${job.finished} / ${job.total}</td><td>${date(job.updated_at)}</td>
      <td><div class="actions">
        <button data-detail="${index}">详情</button>
        ${showCancel ? `<button data-cancel="${index}">取消任务</button>` : ""}
        ${job.result.download_url ? `<button data-download="${index}">下载</button>` : ""}
      </div></td></tr>`;
  }).join("");
  results.innerHTML = `<div class="toolbar"><div class="actions">
    ${state.view === "tasks" ? `<select aria-label="任务类型" id="kind">${options({ "": "全部类型", ...jobTypes }, state.kind)}</select>` : ""}
    <select aria-label="任务状态" id="status">${options({ "": "全部状态", ...statuses }, state.status)}</select>
  </div></div>${table(["项目", "类型", "状态", "进度", "更新时间", "操作"], rows, data.total)}`;
}

function renderProjects(data) {
  const rows = data.items.map((project, index) => `<tr><td>${html(project.title)}</td><td>${project.slide_count}
    </td><td>${project.revision}</td><td>${date(project.updated_at)}</td>
    <td><button data-project="${index}">详情</button></td></tr>`).join("");
  results.innerHTML = `<form class="toolbar" id="search"><div class="actions"><input aria-label="项目名称"
    name="query" maxlength="140" placeholder="搜索项目名称" value="${html(state.query)}"><button>搜索</button></div></form>
    ${table(["项目", "页数", "版本", "更新时间", "操作"], rows, data.total)}`;
}

function renderTemplates(items) {
  results.innerHTML = `<div class="toolbar"><span>${items.length} 套模板</span><button class="primary" id="new-theme">新增模板</button></div>
    <div class="templates">${items.map((theme, index) => `<article class="template">${theme.id.startsWith("gorden-") ?
      `<img data-template-preview="${html(theme.id)}" alt="${html(theme.name)}原稿预览" style="width:100%;aspect-ratio:16/9;object-fit:contain">` : `<div class="swatches">
      ${[theme.background, theme.foreground, theme.accent].map((color) =>
        `<span class="swatch" title="${html(color)}" style="background:${html(color)}"></span>`).join("")}</div>`}
      <h2>${html(theme.name)}</h2><p>${theme.id.startsWith("gorden-") ? "GordenPPTSkill · 原生 PPTX" : html(compositions[theme.composition]) + " · " + html(theme.font)}</p>
      <button data-preview="${index}">预览版式</button></article>`).join("")}</div>`;
  loadTemplateThumbnails(results);
}

function renderSkills(data) {
  const skillCards = data.skills.map((skill) => `<article class="template"><h2>${html(skill.name)}</h2>
    <p>${html(skill.applies_to)}</p></article>`).join("");
  const sources = data.sources.map((source) => `<li>
    ${source.url ? `<a href="${html(source.url)}" target="_blank" rel="noopener">${html(source.name)}</a>` : html(source.name)}
    · ${html(source.role)}</li>`).join("");
  results.innerHTML = `<div class="templates">${skillCards}</div><section class="skill-sources">
    <h2>规则来源</h2><ul>${sources}</ul></section>`;
}

function showDetail(title, markup) {
  byId("detail-title").textContent = title;
  byId("detail-body").innerHTML = markup;
  if (!detail.open) detail.showModal();
}

async function preview(theme, layout = "content") {
  const native = theme.id.startsWith("gorden-");
  const picker = native ? "" : `<label>页面类型<select id="preview-layout">${options({
    cover: "封面", agenda: "目录", section: "章节", content: "正文", summary: "总结",
  }, layout)}</select></label>`;
  showDetail(theme.name, `${picker}${native || theme.id.startsWith("style-") ? '<button id="sample-pptx">下载可编辑模板样稿</button>' : ""}
  <div id="rendered-preview" aria-live="polite">正在渲染…</div>`);
  if (!native) byId("preview-layout").onchange = (event) => void handle(() => preview(theme, event.target.value));
  const sample = byId("sample-pptx");
  if (sample) sample.onclick = () => void handle(async () => {
    const data = await api(`/templates/${encodeURIComponent(theme.id)}/sample.pptx`, { binary: true });
    const objectUrl = URL.createObjectURL(data);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = `${theme.name}.pptx`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  });
  const rendered = byId("rendered-preview");
  const blob = await api(`/templates/${encodeURIComponent(theme.id)}/preview?layout=${layout}`, { binary: true });
  const url = URL.createObjectURL(blob);
  const image = new Image();
  image.alt = `${theme.name}的实际版式`;
  image.onload = image.onerror = () => URL.revokeObjectURL(url);
  image.src = url;
  rendered.replaceChildren(image);
}

async function overview() {
  const [health, projects, waiting, running, credits] = await Promise.all([
    fetch("/health").then((response) => response.json()), api("/projects?limit=1"),
    api("/jobs?limit=1&status=queued"), api("/jobs?limit=1&status=running"), api("/credits?limit=1"),
  ]);
  const entries = [["生成引擎", health.model || "本地规则"], ["PPT 项目", projects.total],
    ["排队与运行任务", waiting.total + running.total], ["可用本地点数", credits.available]];
  byId("overview").innerHTML = entries.map(([label, value]) => `<div><dt>${label}</dt><dd>${html(value)}</dd></div>`).join("");
}

async function load() {
  const version = ++state.version;
  const view = state.view;
  byId("heading").textContent = names[view];
  byId("description").textContent = descriptions[view];
  for (const button of document.querySelectorAll(".nav button")) {
    if (button.dataset.view === view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  results.setAttribute("aria-busy", "true");
  try {
    const params = new URLSearchParams({ limit: pageSize, offset: state.page * pageSize });
    let route = "/templates?include_simple=true";
    if (view === "tasks" || view === "exports") {
      if (state.status) params.set("status", state.status);
      if (state.kind || view === "exports") params.set("kind", view === "exports" ? "export" : state.kind);
      route = `/jobs?${params}`;
    } else if (view === "projects") {
      if (state.query) params.set("q", state.query);
      route = `/projects?${params}`;
    } else if (view === "skills") {
      route = "/skills";
    }
    const [data] = await Promise.all([api(route), overview()]);
    if (version !== state.version) return;
    state.items = data.items ?? data;
    if (view === "templates") renderTemplates(data);
    else if (view === "projects") renderProjects(data);
    else if (view === "skills") renderSkills(data);
    else renderJobs(data);
  } finally {
    if (version === state.version) results.setAttribute("aria-busy", "false");
  }
}

async function handle(action) {
  message();
  try {
    await action();
  } catch (error) {
    if (error.status === 401) {
      setToken("");
      signedIn(false);
    }
    message(describe(error));
  }
}

byId("auth").onsubmit = (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  void handle(async () => {
    setToken(form.elements.token.value);
    form.reset();
    await load();
    signedIn(true);
  });
};
byId("logout").onclick = () => { setToken(""); signedIn(false); };
byId("refresh").onclick = () => void handle(load);
document.querySelector(".nav").onclick = (event) => {
  const { view } = event.target.dataset;
  if (!view || view === state.view) return;
  Object.assign(state, { view, page: 0, status: "", kind: "", query: "" });
  void handle(load);
};
results.onchange = (event) => {
  if (!["kind", "status"].includes(event.target.id)) return;
  state[event.target.id] = event.target.value;
  state.page = 0;
  void handle(load);
};
results.onsubmit = (event) => {
  event.preventDefault();
  state.query = event.target.elements.query.value;
  state.page = 0;
  void handle(load);
};

results.onclick = (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const attrs = button.dataset;
  void handle(async () => {
    if (attrs.page) {
      state.page += attrs.page === "next" ? 1 : -1;
      await load();
    }
    if (attrs.detail !== undefined) {
      const job = state.items[attrs.detail];
      const error = job.error?.message || job.result.failed?.map((item) => item.message).join(" · ");
      showDetail(job.project_title, `<p>${html(jobTypes[job.kind])} · ${html(statuses[job.status])} · ${job.finished} / ${job.total}</p>
        <p>任务编号 <code>${html(job.id)}</code></p><p>来源版本 ${job.revision} · ${date(job.updated_at)}</p>
        ${job.result.engine ? `<p>内容引擎 ${html(job.result.model || (job.result.engine === "configured_model" ? "AI 模型" : "本地规则"))}</p>` : ""}
        ${job.result.image_model ? `<p>生图转可编辑 PPT · ${html(job.result.image_model)}</p>` : ""}
        ${job.result.skill ? `<p>生成技能 ${html(job.result.skill)}</p>` : ""}
        ${job.result.style_skill ? `<p>所用版式 ${html(job.result.template)} · ${html(job.result.style_skill)}</p>` : ""}
        ${job.result.research?.status === "completed" ? `<p>秘塔搜索返回 ${job.result.research.sources} 条资料</p>` : ""}
        ${job.result.research?.status === "failed" ? `<p>${html(job.result.research.message)}</p>` : ""}
        ${job.result.file_verified ? "<p>已校验导出文件的可读性和页数。</p>" : ""}
        ${job.result.quality ? `<p>页面质检提示 ${job.result.quality.length} 条</p>
          ${job.result.quality.length ? `<ul>${job.result.quality.map((item) =>
            `<li>第 ${item.page} 页 · ${html(item.message)}</li>`).join("")}</ul>` : ""}` : ""}
        ${error ? `<p class="task-error">${html(error)}</p>` : ""}`);
    }
    if (attrs.cancel !== undefined) {
      const job = state.items[attrs.cancel];
      await api(`/jobs/${job.id}/cancel`, { method: "POST" });
      await load();
      message("已提交取消请求。");
    }
    if (attrs.download !== undefined) {
      const job = state.items[attrs.download];
      const blob = await api(job.result.download_url, { binary: true });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = job.result.filename || "presentation";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    }
    if (attrs.project !== undefined) {
      const item = state.items[attrs.project];
      const project = await api(`/projects/${item.id}`);
      showDetail(project.title, `<p>当前版本 ${project.revision} · ${project.slides.length} 页</p>
        <p>${html(project.topic)}</p><p><a href="/studio/?project=${item.id}">打开作品</a></p>`);
    }
    if (attrs.preview !== undefined) await preview(state.items[attrs.preview]);
    if (button.id === "new-theme") {
      showDetail("新增模板", `<form id="theme-form" class="form">
        <label>模板名称<input name="name" required maxlength="80"></label>
        <label>版式<select name="composition">${options(compositions, "editorial")}</select></label>
        <label>背景色<input name="background" type="color" value="#f6f8fc"></label>
        <label>正文色<input name="foreground" type="color" value="#172237"></label>
        <label>强调色<input name="accent" type="color" value="#285ca1"></label>
        <button class="primary">保存模板</button>
      </form>`);
      byId("theme-form").onsubmit = (submission) => {
        submission.preventDefault();
        const values = Object.fromEntries(new FormData(submission.currentTarget));
        void handle(async () => {
          const theme = await api("/templates", { method: "POST", body: values });
          await load();
          await preview(theme);
          message("模板已保存。");
        });
      };
    }
  });
};

if (hasToken()) void handle(async () => { await load(); signedIn(true); });
