import { api, describe, hasToken, inPortal, jobEvents, jobFinished, loadTemplateThumbnails, setToken, upload } from "./api.js";
import { openAvatarStudio } from "./avatar-studio.js";
import {
  activePages, assetList, button, editorView, escape, generationView, outlineView, pageButtons, selectedPage,
  setupView, slidePreview, stages, templatesView,
} from "./views.js";

const byId = (id) => document.getElementById(id);
const main = byId("main");
const dialog = byId("dialog");
const dialogBody = byId("dialog-body");
const imageEntry = new URLSearchParams(location.search).get("mode") === "image";
const thumbnails = {scope:"", images:new Map(), observer:null};
const defaults = () => ({
  title: "", topic: "", requirements: "", source_text: "", source_ids: [], illustration_ids: [],
  language: "zh-CN", audience: "", page_count: 5, depth: "standard", illustration: "none",
  ratio: "16:9", template_id: "auto",
});
const state = {
  imageMode: imageEntry, livePages: new Map(), livePage: 1, livePinned: false, liveURLs: new Map(),
  connected: false, project: null, step: "setup", setup: defaults(), setupDirty: false,
  pageId: null, inspector: "content", templates: [], assets: new Map(), issues: null,
  generationIssues: [], job: null, quote: null, busy: false, dirty: new Map(), change: 0,
  saving: null, imageURL: "", imageId: null, saveTimer: null, noticeTimer: null, dialogURL: "",
};
const fieldNames = {
  topic: "topic", requirements: "requirements", "source-text": "source_text", "page-count": "page_count",
  language: "language", audience: "audience", depth: "depth", ratio: "ratio",
};
const stageViews = { setup: setupView, outline: outlineView, templates: templatesView, generation: generationView, editor: editorView };
const jobNames = { outline: "生成大纲", generate: "生成幻灯片", export: "导出文件" };
const statuses = {
  queued: "排队中", running: "处理中", completed: "已完成", partial: "部分完成", failed: "失败", cancelled: "已取消",
};

function path(suffix = "") {
  return `/projects/${state.project.id}${suffix}`;
}

function tell(message, error = false) {
  const notice = byId("notice");
  clearTimeout(state.noticeTimer);
  notice.textContent = message;
  notice.className = error ? "error" : "";
  notice.hidden = false;
  if (!error) state.noticeTimer = setTimeout(() => { notice.hidden = true; }, 4800);
}

function canOpen(step) {
  return step === "setup" || (step === "outline" && !!state.project)
    || (step === "generation" && state.imageMode && state.step === "generation")
    || (step === "templates" && !state.imageMode && !!state.project?.outline.length)
    || (step === "editor" && !!state.project?.slides.length);
}

function saveState(value, text) {
  const node = byId("save-state");
  if (node) {
    node.dataset.state = value;
    node.textContent = text;
  }
}

function renderHeader() {
  const project = state.project;
  const steps = byId("steps");
  document.querySelector(".brand").href = state.imageMode ? "./?mode=image" : "./";
  byId("project-label").textContent = project?.title || "";
  byId("project-label").hidden = !project;
  steps.hidden = !state.connected;
  const currentStages = state.imageMode
    ? [...stages.slice(0, -1), ["generation", "逐页生成"], stages.at(-1)]
    : stages;
  steps.innerHTML = state.connected ? currentStages.map(([id, text], index) =>
    `<button type="button" class="step ${index < currentStages.findIndex(([key]) => key === state.step) ? "done" : ""}"
      data-action="go-${id}" ${state.step === id ? 'aria-current="step"' : ""}
      ${state.step === id || state.step === "generation" || !canOpen(id) ? "disabled" : ""}>
      <span class="step-index" aria-hidden="true">${index + 1}</span>${text}</button>`
  ).join("") : "";
  byId("top-actions").innerHTML = state.connected ? [
    project ? '<span id="save-state" class="save-state" role="status"></span>' : "",
    inPortal ? '<a class="button quiet studio-home" href="/tdh-portal/#/workspaceperson">创作空间</a>' : "",
    button("open-projects", "我的项目", { variant: "quiet", disabled: state.step === "generation" }),
    !state.imageMode && state.step !== "editor" ? button("avatar-studio", "数字人工作室", { id: "models", variant: "quiet" }) : "",
    state.step === "editor" ? button("save", "保存", { variant: "quiet" }) : "",
    state.step === "editor" ? button("preview", "预览") : "",
    !state.imageMode && state.step === "editor" ? button("avatar-studio", "讲解视频", { id: "video" }) : "",
    state.step === "editor" ? button("export", "导出", { variant: "primary" }) : "",
  ].join("") : "";
  if (project) saveState(state.dirty.size || state.setupDirty ? "unsaved" : "saved",
    state.dirty.size || state.setupDirty ? "有未保存改动" : "已保存");
}

function setUrl() {
  const url = new URL(location.href);
  if (state.project) {
    url.searchParams.set("project", state.project.id);
    url.searchParams.set("step", state.step);
  } else {
    url.searchParams.delete("project");
    url.searchParams.delete("step");
  }
  history.replaceState(null, "", url);
}

function render({ focus = false } = {}) {
  renderHeader();
  if (!state.connected) {
    main.replaceChildren(byId("login-template").content.cloneNode(true));
    byId("login-form").addEventListener("submit", login);
    return;
  }
  if (!canOpen(state.step)) state.step = "setup";
  const page = selectedPage(state);
  state.pageId = page?.id ?? null;
  main.innerHTML = stageViews[state.step](state);
  if (state.step === "templates") loadTemplateThumbnails(main);
  renderJob();
  if (state.step === "editor") updateCanvas();
  syncPageThumbnails();
  setUrl();
  if (focus) (main.querySelector("[data-stage-heading]") || main).focus();
}

function openDialog(title, content, { wide = false } = {}) {
  if (state.dialogURL) URL.revokeObjectURL(state.dialogURL);
  state.dialogURL = "";
  dialog.classList.toggle("wide", wide);
  byId("dialog-title").textContent = title;
  dialogBody.innerHTML = content;
  if (!dialog.open) dialog.showModal();
  const target = dialog.querySelector("[autofocus]") || byId("close-dialog");
  target.focus();
}

dialog.addEventListener("close", () => {
  if (state.dialogURL) URL.revokeObjectURL(state.dialogURL);
  state.dialogURL = "";
});

byId("close-dialog").addEventListener("click", () => dialog.close());

async function login(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector("button[type=submit]");
  submit.disabled = true;
  setToken(byId("token").value);
  try {
    await connect();
  } catch (error) {
    setToken("");
    state.connected = false;
    const message = byId("login-error");
    if (message) {
      message.textContent = describe(error);
      message.hidden = false;
    }
  } finally {
    submit.disabled = false;
  }
}

async function connect() {
  if (!imageEntry) state.templates = await api("/templates");
  state.connected = true;
  const url = new URL(location.href);
  const projectId = url.searchParams.get("project");
  try {
    if (projectId && /^[a-f0-9]{32}$/.test(projectId)) {
      await openProject(projectId, url.searchParams.get("step"));
    } else {
      render();
    }
  } catch (error) {
    tell(describe(error), true);
    render();
  }
  const avatarTab = url.searchParams.get("avatar");
  if (["models", "avatars", "voices", "video"].includes(avatarTab)) {
    await openAvatarStudio({ dialog, open: openDialog, project: state.project, page: selectedPage(state), tab: avatarTab });
  }
}

async function fetchSources(project) {
  await Promise.all(project.source_ids.filter((id) => !state.assets.has(id)).map(async (id) => {
    try { state.assets.set(id, await api(`/assets/${id}`)); }
    catch (error) { tell(describe(error), true); }
  }));
}

function portalAvatarLocation(tab, project) {
  const query = new URLSearchParams({ avatar: tab });
  if (project) query.set("project", project);
  return `/tdh-portal/#/workspaceperson?${query}`;
}

async function openProject(id, requestedStep) {
  const next = await api(`/projects/${id}`);
  clearTimeout(state.saveTimer);
  state.project = next;
  state.imageMode = next.generation_mode === "image";
  state.setup = { ...defaults(), ...Object.fromEntries(Object.keys(defaults()).map((key) => [key, next[key]])) };
  state.setupDirty = false;
  state.dirty.clear();
  state.quote = null;
  state.pageId = null;
  state.inspector = "content";
  state.issues = null;
  state.generationIssues = [];
  state.job = null;
  if (dialog.open) dialog.close();
  state.step = requestedStep && canOpen(requestedStep) ? requestedStep : next.slides.length ? "editor"
    : next.outline.length ? "outline" : "setup";
  await fetchSources(next);
  render({ focus: true });
  const { items } = await api(`/jobs?project_id=${id}&limit=20`);
  const newestGeneration = items.find((job) => job.kind === "generate");
  if (newestGeneration?.result.failed?.length) {
    state.generationIssues = newestGeneration.result.failed;
    if (state.step === "editor") render();
  }
  const pending = items.find((job) => !jobFinished(job) && ["outline", "generate"].includes(job.kind));
  if (pending) {
    await monitorProjectJob(pending);
  } else if (items.some((job) => !jobFinished(job) && job.kind === "export")) {
    tell("有导出任务正在处理，可在导出记录中查看。");
  }
}

function resetProject() {
  clearTimeout(state.saveTimer);
  Object.assign(state, { project: null, step: "setup", setup: defaults(), setupDirty: false, pageId: null,
    inspector: "content", quote: null, issues: null, generationIssues: [], job: null });
  state.dirty.clear();
  state.imageMode = imageEntry;
  dialog.close();
  render({ focus: true });
}

function checkPages(pages) {
  const index = pages.findIndex((page) => !page.title.trim() || page.bullets.length > 8
    || page.bullets.some((line) => [...line].length > 300));
  if (index >= 0) throw new Error(`第 ${index + 1} 页需要标题，且每页最多 8 条要点、每条最多 300 字。`);
}

async function savePending() {
  clearTimeout(state.saveTimer);
  if (state.saving) return state.saving;
  state.saving = writeChanges();
  try { await state.saving; }
  finally { state.saving = null; }
}

async function writeChanges() {
  while (state.dirty.size) {
    const saved = new Map(state.dirty);
    const project = state.project;
    const edits = {};
    for (const key of saved.keys()) {
      if (key === "outline" || key === "slides") checkPages(project[key]);
      edits[key] = structuredClone(project[key]);
    }
    saveState("saving", "正在保存");
    try {
      const next = await api(path(), { method: "PATCH", body: { revision: project.revision, ...edits } });
      const newerEdits = {};
      for (const [key, change] of saved) if (state.dirty.get(key) === change) state.dirty.delete(key);
      for (const key of state.dirty.keys()) newerEdits[key] = state.project[key];
      state.project = { ...next, ...newerEdits };
      saveState("saved", "已保存");
    } catch (error) {
      saveState("error", "保存失败");
      throw error;
    }
  }
  if (state.step === "editor" && state.imageMode) {
    updateCanvas();
    syncPageThumbnails();
  }
}

function changed(key, autosave = true) {
  state.dirty.set(key, ++state.change);
  saveState("unsaved", "待保存");
  clearTimeout(state.saveTimer);
  if (autosave) state.saveTimer = setTimeout(() => {
    savePending().catch((error) => tell(describe(error), true));
  }, 850);
}

async function saveSetup() {
  const form = byId("setup-form");
  if (form && !form.reportValidity()) return false;
  const topic = (state.setup.topic || state.setup.title).trim();
  if (!topic) {
    tell("请输入主题名称。", true);
    return false;
  }
  const data = { ...state.setup, topic, title: topic };
  if (!state.project) {
    state.project = await api("/projects", { method: "POST", body: {
      ...data, generation_mode: state.imageMode ? "image" : "classic",
    } });
  } else {
    await savePending();
    const sources = new Set(data.source_ids);
    const old = state.project;
    if (old.source_ids.some((id) => !sources.has(id))) {
      for (const key of ["outline", "slides"]) {
        data[key] = old[key].map((page) => ({ ...page, references: page.references.filter((ref) => sources.has(ref.asset_id)) }));
      }
    }
    if (state.setupDirty) state.project = await api(path(), { method: "PATCH", body: { revision: old.revision, ...data } });
  }
  state.setupDirty = false;
  state.setup.title = state.project.title;
  setUrl();
  renderHeader();
  return true;
}

async function go(step) {
  if (!canOpen(step) || state.step === step) return;
  if (state.step === "setup" && state.project && state.setupDirty && !await saveSetup()) return;
  await savePending();
  state.step = step;
  if (step === "editor") state.inspector = "content";
  render({ focus: true });
}

async function run(action) {
  if (state.busy) return;
  state.busy = true;
  try { await action(); }
  catch (error) { tell(describe(error), true); }
  finally { state.busy = false; }
}

function renderJob() {
  const container = byId("job-status");
  if (!container) return;
  const job = state.job;
  if (!job || jobFinished(job)) {
    container.replaceChildren();
    return;
  }
  const current = job.finished || 0;
  const total = job.total || 1;
  const active = state.livePages.get(state.livePage);
  const live = state.imageMode && ["outline", "generate"].includes(job.kind);
  const image = active?.asset && state.liveURLs.get(active.asset);
  const draft = live ? active?.draft : state.jobDraft;
  container.innerHTML = `<div class="job-bar${live ? " live-job" : ""}"><div class="row between job-heading">
    <div class="row"><strong>${jobNames[job.kind]}</strong><span class="hint">${job.cancel_requested ? "正在取消" : statuses[job.status] || "处理中"} · ${current} / ${total} 页</span></div>
    ${button("cancel-job", "取消任务", { disabled: job.cancel_requested })}</div>
    <progress aria-label="${jobNames[job.kind]}进度" value="${current}" max="${total}"></progress>
    ${live ? `<nav class="image-live-pages" aria-label="实时生成页面">${Array.from({ length: total }, (_, i) =>
      `<button type="button" class="button quiet" data-live-page="${i + 1}" aria-pressed="${state.livePage === i+1}"
        aria-label="查看第 ${i+1} 页">${i+1}${state.livePages.get(i+1)?.done ? " ✓" : ""}</button>`).join("")}</nav>` : ""}
    ${job.kind === "generate" && live ? `<div class="live-stage">
      ${image ? `<img class="image-live-proof" src="${image}" alt="${escape(active.label)}">`
        : `<span class="hint">${escape(active?.label || "正在准备页面设计")}</span>`}
    </div>` : ""}
    ${active?.label && image ? `<p class="hint">${escape(active.label)}</p>` : ""}
    ${draft ? `<div class="stack live-draft"><strong>${escape(draft.title)}</strong>${draft.lines.map((line) =>
      `<p>${escape(line)}</p>`).join("")}</div>` : ""}</div>`;
}

function updateLive(page, change, job) {
  if (!page) return;
  state.livePages.set(page, { ...state.livePages.get(page), ...change });
  if (!state.livePinned && (job.kind === "outline" || !state.livePages.get(state.livePage)?.asset)) state.livePage = page;
}

function loadLiveAsset(job, key, route) {
  if (state.liveURLs.has(key)) return;
  state.liveURLs.set(key, "");
  api(route, { binary: true }).then((blob) => {
    if (state.job?.id !== job.id) return;
    state.liveURLs.set(key, URL.createObjectURL(blob));
    renderJob();
  }).catch(() => state.liveURLs.delete(key));
}

async function waitJob(job) {
  state.job = job;
  state.jobDraft = null;
  state.livePages.clear();
  state.livePage = 1;
  state.livePinned = false;
  renderJob();
  let retries = 0;
  let cursor = 0;
  try {
    while (!jobFinished(state.job)) {
    try {
      for await (const event of jobEvents(job.id, cursor)) {
        cursor = Math.max(cursor, event.cursor);
        if (event.type === "running") state.job.status = "running";
        if (event.type === "draft") {
          const fields = event.data.fields;
          const bullets = Array.isArray(fields.bullets) ? fields.bullets : [];
          state.jobDraft = {title:event.data.title, lines:[fields.subtitle, ...bullets, fields.visual_plan, fields.notes]
            .filter((line) => typeof line === "string" && line)};
          if (state.imageMode) {
            if (event.data.phase === "story") {
              if (Array.isArray(fields.pages)) fields.pages.forEach((page, i) => updateLive(i+1, {draft:{
                title: page?.title || "", lines: Array.isArray(page?.bullets)
                  ? page.bullets.filter((line) => typeof line === "string") : [],
              }}, job));
            } else {
              const visible = Array.isArray(fields.canvas?.texts)
                ? fields.canvas.texts.map((item) => item?.text).filter((line) => typeof line === "string" && line) : [];
              updateLive(event.data.position, {draft:{ ...state.jobDraft, lines:[...visible, ...state.jobDraft.lines] }}, job);
            }
          }
        }
        if (event.type === "image_stage") {
          const {position, stage, status, asset_id} = event.data;
          const label = stage === "design" ? (status === "ready" ? "整页设计已就绪" : "正在生成整页设计")
            : status === "ready" ? "独立素材已提取，正在组装" : "正在从设计稿提取图片";
          updateLive(position, {label: "第 " + position + " 页 · " + label,
            ...(stage === "design" && asset_id ? {asset:asset_id} : {})}, job);
          if (stage === "design" && asset_id) loadLiveAsset(job, asset_id, `/assets/${asset_id}/download`);
        }
        if (event.type === "page" || event.type === "outline_page") {
          state.job.finished = event.data.finished ?? event.data.position;
          const page = event.data.slide || event.data.page;
          if (page) state.jobDraft = {title:page.title, lines:[...page.bullets, page.notes].filter(Boolean)};
          if (state.imageMode) {
            const position = event.data.position;
            updateLive(position, {done:true,label:event.data.error?.message || "第 " + position + " 页已完成",
              ...(page ? {draft:state.jobDraft} : {}), ...(event.data.slide ? {asset:page.id} : {})}, job);
            if (event.data.slide) loadLiveAsset(job, page.id, `/jobs/${job.id}/slides/${page.id}/preview`);
          }
        }
        if (jobFinished({status:event.type})) break;
        renderJob();
      }
      state.job = await api(`/jobs/${job.id}`);
      retries = 0;
    } catch (error) {
      if (++retries >= 3) throw error;
      await new Promise((resolve) => setTimeout(resolve, 400));
    }
    renderJob();
    const activity = byId("export-activity");
    if (activity) activity.textContent = `正在准备文件 · ${statuses[state.job.status]}`;
    }
    return state.job;
  } finally {
    state.job = null;
    state.jobDraft = null;
    for (const url of state.liveURLs.values()) if (url) URL.revokeObjectURL(url);
    state.liveURLs.clear();
    renderJob();
  }
}

async function monitorProjectJob(job) {
  if (state.imageMode && job.kind === "generate") {
    state.step = "generation";
    render({focus:true});
  }
  if (state.imageMode && job.kind === "outline" && state.step === "setup") {
    state.step = "outline";
    render();
  }
  const done = await waitJob(job);
  if (done.status === "completed" || done.status === "partial") {
    state.project = await api(path());
    state.setup.template_id = state.project.template_id;
    state.step = done.kind === "outline" ? "outline" : "editor";
    state.pageId = null;
    state.generationIssues = done.result.failed || [];
    render({ focus: true });
    tell(done.status === "partial" ? "已保留成功页，可以重试失败页。"
      : done.kind === "outline" ? "大纲已生成并保存" : "幻灯片已生成并保存");
  } else {
    if (state.step === "generation") {
      state.step = state.project.slides.length ? "editor" : "outline";
      render({focus:true});
    }
    tell(done.status === "cancelled" ? "任务已取消。" : done.error?.message || "任务失败，请检查内容后重试。", done.status === "failed");
  }
}

async function createOutline(manual = false) {
  if (!await saveSetup()) return;
  if (manual) {
    state.step = "outline";
    if (!state.project.outline.length) modifyPages("add-page");
    else render({ focus: true });
    return;
  }
  if (state.project.outline.length) {
    openDialog("重新生成大纲", `<div class="stack"><p>重新生成会替换当前大纲。已有幻灯片保留。</p>
      <div class="row between">${button("close", "取消")}${button("outline-replace", "确认重新生成", { variant: "primary" })}</div></div>`);
    return;
  }
  await submitOutline(false);
}

async function submitOutline(replace) {
  if (dialog.open) dialog.close();
  const job = await api(path("/outline-jobs"), {
    method: "POST", body: { revision: state.project.revision, replace, detailed: true }, key: crypto.randomUUID(),
  });
  await monitorProjectJob(job);
}

async function uploadSources(files) {
  const errors = [];
  const remaining = 8 - state.setup.source_ids.length;
  for (const file of files.slice(0, remaining)) {
    try {
      const asset = await upload(file);
      if (asset.kind !== "document") throw new Error("请选择文档或文本。");
      state.assets.set(asset.id, asset);
      state.setup.source_ids = [...state.setup.source_ids, asset.id];
      state.setupDirty = true;
      byId("source-list").innerHTML = assetList(state);
      saveState("unsaved", "参考资料待保存");
    } catch (error) {
      errors.push(`${file.name}：${describe(error)}`);
    }
  }
  if (files.length > remaining) errors.push("每个项目最多使用 8 份资料。");
  if (errors.length) tell(errors.join(" "), true);
  else tell("参考资料已上传");
}

function updateCanvas() {
  const canvas = byId("canvas");
  if (!canvas) return;
  const chosen = selectedPage(state);
  if (chosen?.image_canvas) {
    const key = chosen.id + ":" + state.project.revision;
    if (state.imageId !== key) {
      if (state.imageURL) URL.revokeObjectURL(state.imageURL);
      state.imageURL = "";
      state.imageId = key;
      api(path(`/slides/${chosen.id}/preview`), {binary:true}).then((blob) => {
        if (state.imageId !== key) return;
        state.imageURL = URL.createObjectURL(blob);
        updateCanvas();
      }).catch((error) => tell(describe(error), true));
    }
    canvas.innerHTML = slidePreview(state, state.imageURL);
    const count = byId("notes-count");
    if (count) count.textContent = `${chosen.notes.length} 字`;
    return;
  }
  const id = chosen?.image?.asset_id || null;
  if (state.imageId !== id) {
    if (state.imageURL) URL.revokeObjectURL(state.imageURL);
    state.imageURL = "";
    state.imageId = id;
    if (id) api(`/assets/${id}/download`, { binary: true }).then((blob) => {
      if (state.imageId !== id) return;
      state.imageURL = URL.createObjectURL(blob);
      updateCanvas();
    }).catch((error) => tell(describe(error), true));
  }
  canvas.innerHTML = slidePreview(state, state.imageURL);
  const count = byId("notes-count");
  if (count && chosen) count.textContent = `${chosen.notes.length} 字`;
}

function refreshPageButtons() {
  const list = byId("page-list");
  if (!list) return;
  const offset = [list.scrollTop, list.scrollLeft];
  list.innerHTML = pageButtons(state);
  [list.scrollTop, list.scrollLeft] = offset;
  syncPageThumbnails();
}

function syncPageThumbnails() {
  thumbnails.observer?.disconnect();
  const project = state.project;
  const scope = project ? `${project.id}/${project.revision}` : "";
  if (thumbnails.scope !== scope) {
    for (const pending of thumbnails.images.values()) {
      pending.then((url) => { if (url) URL.revokeObjectURL(url); });
    }
    thumbnails.scope = scope;
    thumbnails.images.clear();
  }
  const nodes = main.querySelectorAll("[data-slide-thumb]");
  if (!nodes.length) return;
  const attach = (node) => {
    const id = node.dataset.slideThumb;
    let pending = thumbnails.images.get(id);
    if (!pending) {
      pending = api(path(`/slides/${id}/preview`), {binary:true})
        .then((blob) => URL.createObjectURL(blob)).catch(() => "");
      thumbnails.images.set(id, pending);
    }
    pending.then((url) => {
      if (!url || !node.isConnected || thumbnails.scope !== scope) return;
      const image = new Image();
      image.src = url;
      image.alt = "";
      node.replaceChildren(image);
    });
  };
  thumbnails.observer = new IntersectionObserver((entries, observer) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      observer.unobserve(entry.target);
      attach(entry.target);
    }
  });
  for (const node of nodes) {
    if (thumbnails.images.has(node.dataset.slideThumb)) attach(node);
    else thumbnails.observer.observe(node);
  }
}

function applyField(target) {
  const name = target.dataset.field;
  const page = selectedPage(state);
  if (!name || !page) return;
  if (name === "alt_text") page.image.alt_text = target.value;
  else if (name === "canvas-background") page.image_canvas.background = target.value;
  else if (/^canvas-\d+$/.test(name)) page.image_canvas.texts[Number(name.slice(7))].text = target.value;
  else if (name === "hidden") page.hidden = target.checked;
  else if (name === "bullets") page.bullets = target.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  else page[name] = target.value;
  changed(state.step === "outline" ? "outline" : "slides");
  if (name === "title" || name === "hidden") refreshPageButtons();
  if (state.step === "editor") updateCanvas();
}

function modifyPages(action) {
  const pages = activePages(state);
  const selected = selectedPage(state);
  const at = pages.indexOf(selected);
  const key = state.step === "outline" ? "outline" : "slides";
  if ((action === "add-page" || action === "copy-page") && pages.length >= 50) return;
  if (action === "add-page") {
    const page = { id: crypto.randomUUID().replaceAll("-", ""), title: "新页面", layout: "content", bullets: [],
      notes: "", references: [] };
    if (key === "slides") Object.assign(page, { subtitle: "", hidden: false, image: null, table: null, chart: null });
    pages.splice(at + 1, 0, page);
    state.pageId = page.id;
  } else if (action === "copy-page") {
    const clone = structuredClone(selected);
    clone.id = crypto.randomUUID().replaceAll("-", "");
    pages.splice(at + 1, 0, clone);
    state.pageId = clone.id;
  } else if (action === "delete-page") {
    if (pages.length <= 1) return;
    pages.splice(at, 1);
    state.pageId = pages[Math.min(at, pages.length - 1)].id;
  } else {
    const to = at + (action === "page-up" ? -1 : 1);
    if (to < 0 || to >= pages.length) return;
    [pages[to], pages[at]] = [pages[at], pages[to]];
  }
  changed(key);
  render();
  if (action === "add-page") byId("page-title")?.select();
  else byId("page-list")?.querySelector('[aria-current="true"]')?.focus();
}

async function pickTemplate(id) {
  await savePending();
  if (id === state.project.template_id) return;
  state.project.template_id = id;
  changed("template_id", false);
  await savePending();
  state.setup.template_id = id;
  render();
  main.querySelector('[data-action="pick-template"][aria-pressed=true]')?.focus();
}

async function requestQuote() {
  await savePending();
  const failed = state.step === "editor" ? state.generationIssues.map((issue) => issue.id)
    .filter((id) => state.project.outline.some((page) => page.id === id)) : [];
  const replace = !failed.length && state.project.outline.every((page) =>
    state.project.slides.some((slide) => slide.id === page.id));
  state.quote = await api(path("/generation-quotes"), {
    method: "POST", body: { revision: state.project.revision, page_ids: failed, replace },
  });
  const quote = state.quote;
  openDialog("确认生成幻灯片", `<div class="stack">
    <div class="dialog-info">
      ${state.imageMode ? "<p><span>生成方式</span><strong>gpt-image-2.6 · 整页设计与素材提取</strong></p>"
        : "<p><span>创作技能</span><strong>GordenPPTSkill · 原创</strong></p>"}
      <p><span>生成页面</span><strong>${quote.page_ids.length} 页</strong></p>
      <p><span>本地额度</span><strong>使用 ${quote.credits} 点 · 可用 ${quote.balance} 点</strong></p>
    </div>
    ${replace ? '<p class="hint">这会用当前大纲更新已有页面的标题、要点和讲稿。</p>' : ""}
    ${quote.affordable ? "" : '<p class="inline-error">额度不足。返回大纲减少要生成的页数。</p>'}
    <div class="row between">${button("close", "返回调整")}${button("confirm-generation", "确认生成",
      { variant: "primary", disabled: !quote.affordable })}</div></div>`);
}

async function confirmGeneration() {
  if (!state.quote) return;
  const job = await api(path("/generation-jobs"), { method: "POST", body: { quote_id: state.quote.id } });
  state.quote = null;
  dialog.close();
  await monitorProjectJob(job);
}

async function preview() {
  await savePending();
  const slide = selectedPage(state);
  if (!slide) return;
  const blob = await api(path(`/slides/${slide.id}/preview`), { binary: true });
  openDialog("幻灯片预览", '<img class="presentation-image" id="presentation-image" alt="">', { wide: true });
  state.dialogURL = URL.createObjectURL(blob);
  const picture = byId("presentation-image");
  picture.alt = slide.title;
  picture.src = state.dialogURL;
}

function download(blob, filename) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 20000);
}

async function downloadExport(job) {
  const blob = await api(job.result.download_url, { binary: true });
  download(blob, job.result.filename);
}

async function showExports() {
  await savePending();
  const { items } = await api(`/jobs?project_id=${state.project.id}&limit=25`);
  const history = items.filter((job) => job.kind === "export").slice(0, 5);
  openDialog("导出演示文稿", `<form id="export-form" class="stack">
    <fieldset class="export-formats"><legend>导出格式</legend>
      <label class="export-option"><input type="radio" name="format" value="pptx" checked>
        <span><strong>PowerPoint · PPTX</strong><br><span class="hint">保留可编辑页面内容和演讲稿</span></span></label>
      <label class="export-option"><input type="radio" name="format" value="pdf">
        <span><strong>PDF 文档</strong><br><span class="hint">固定版式，适合阅读和分发</span></span></label>
    </fieldset>
    <div class="field"><label for="export-range">导出范围</label><select id="export-range">
      <option value="all">全部页面</option><option value="current">当前页面</option></select></div>
    <label class="check"><input id="export-hidden" type="checkbox">包含隐藏页</label>
    <p id="export-activity" class="hint" role="status"></p>
    <button class="button primary" type="submit">下载文件</button>
    ${history.length ? `<h3>最近导出</h3><ul class="project-list">${history.map((job) => `<li>
      ${button("redownload", job.result.filename || `导出 · ${statuses[job.status]}`, { id: job.id,
        disabled: jobFinished(job) && job.status !== "completed" })}</li>`).join("")}</ul>` : ""}
  </form>`);
}

async function submitExport(form) {
  const clicked = form.querySelector('button[type="submit"]');
  clicked.disabled = true;
  const format = new FormData(form).get("format");
  const chosen = byId("export-range").value === "current" ? [selectedPage(state).id] : [];
  try {
    const job = await api(path("/exports"), { method: "POST", key: crypto.randomUUID(), body: {
      revision: state.project.revision, format, page_ids: chosen, include_hidden: byId("export-hidden").checked,
      include_notes: true,
    } });
    const done = await waitJob(job);
    if (done.status !== "completed") throw new Error(done.error?.message || "导出未完成。");
    await downloadExport(done);
    if (dialog.open) dialog.close();
    tell(`已下载 ${format.toUpperCase()} · ${done.result.pages} 页`);
  } finally {
    clicked.disabled = false;
  }
}

function mediaDialog(kind) {
  const page = selectedPage(state);
  const table = page.table;
  const chart = page.chart;
  const values = kind === "table" ? [table?.headers, ...(table?.rows || [])].filter(Boolean).map((row) => row.join("\t"))
    : chart?.categories.map((name, index) => `${name}\t${chart.values[index]}`) || [];
  openDialog(kind === "table" ? "页面表格" : "页面图表", `<form id="media-form" class="stack" data-media="${kind}">
    ${kind === "chart" ? `<div class="field"><label for="chart-title">图表标题</label>
        <input id="chart-title" required maxlength="80" value="${escape(chart?.title)}"></div>
        <div class="field"><label for="chart-unit">数值单位</label>
        <input id="chart-unit" maxlength="12" value="${escape(chart?.unit)}"></div>
        <div class="field"><label for="chart-source">数据来源</label>
        <input id="chart-source" maxlength="180" value="${escape(chart?.source)}"></div>` : ""}
    <div class="field"><label for="media-values">${kind === "table" ? "表格数据" : "图表数据"}</label>
      <textarea id="media-values" rows="7" required aria-describedby="media-help">${escape(values.join("\n"))}</textarea></div>
    <p class="hint" id="media-help">${kind === "table"
      ? "从电子表格粘贴，首行为表头。最多 5 列、6 行正文，可用制表符或竖线分隔。"
      : "每行填写分类与数值，最多 6 行，可用制表符或竖线分隔。"}</p>
    <button class="button primary" type="submit">应用到当前页</button>
  </form>`);
}

function setMedia(key, value) {
  const page = selectedPage(state);
  for (const kind of ["image", "table", "chart"]) page[kind] = kind === key ? value : null;
  changed("slides");
  render();
}

function applyMedia(form) {
  const kind = form.dataset.media;
  const rows = byId("media-values").value.trim().split(/\r?\n/).filter((line) => line.trim())
    .map((row) => row.split(/[\t|]/).map((cell) => cell.trim()));
  let value;
  if (kind === "table") {
    const [headers, ...body] = rows;
    if (!headers?.length || headers.length > 5 || headers.some((cell) => !cell || cell.length > 80)
      || !body.length || body.length > 6 || body.some((row) => row.length !== headers.length || row.some((cell) => cell.length > 120))) {
      throw new Error("请填写表头和正文，并保证每行列数一致。");
    }
    value = { headers, rows: body };
  } else {
    const title = byId("chart-title").value.trim();
    if (!title || !rows.length || rows.length > 6 || rows.some(([label, number, extra]) =>
      !label || label.length > 80 || !number || extra !== undefined || !Number.isFinite(Number(number))
      || Math.abs(Number(number)) > 1e12)) throw new Error("每行需要一个分类和一个有效数字。");
    value = { title, categories: rows.map(([label]) => label), values: rows.map(([, number]) => Number(number)),
      unit: byId("chart-unit").value.trim(), source: byId("chart-source").value.trim() };
  }
  dialog.close();
  setMedia(kind, value);
}

async function library() {
  await savePending();
  const { items } = await api("/projects?limit=30" + (state.imageMode ? "&generation_mode=image" : ""));
  openDialog("我的项目", `<div class="stack">
    <div class="row between">${button("new-project", "新建 PPT", { variant: "primary" })}
    ${inPortal ? "" : button("logout", "退出工作区", { variant: "quiet" })}</div>
    ${items.length ? `<ul class="project-list">${items.map((project) =>
      `<li><button class="button" type="button" data-action="open-project" data-id="${project.id}">
        <span>${escape(project.title)}</span><span class="hint">${project.slide_count ? `${project.slide_count} 页` : "草稿"}</span></button></li>`
    ).join("")}</ul>` : '<p class="hint">还没有保存的项目。</p>'}
  </div>`);
}

const actions = {
  "go-setup": () => go("setup"),
  "go-outline": () => go("outline"),
  "go-templates": () => go("templates"),
  "go-editor": () => go("editor"),
  "manual-outline": () => createOutline(true),
  "outline-replace": () => submitOutline(true),
  "open-projects": library,
  "open-project": (id) => {
    if (!state.setupDirty || id === state.project?.id) return openProject(id, id === state.project?.id ? state.step : undefined);
    openDialog("打开另一个项目", `<div class="stack"><p>当前主题和资料选择还未保存。可以先返回保存。</p>
      <div class="row between">${button("close", "保留当前编辑")}
      ${button("open-project-confirm", "打开项目", { id, variant: "primary" })}</div></div>`);
  },
  "open-project-confirm": (id) => openProject(id),
  "new-project": () => {
    if (state.setupDirty) {
      openDialog("新建 PPT", `<div class="stack"><p>当前主题和资料选择还未保存，确定新建吗？</p>
        <div class="row between">${button("close", "保留当前编辑")}
        ${button("new-confirm", "新建 PPT", { variant: "primary" })}</div></div>`);
    } else resetProject();
  },
  "new-confirm": resetProject,
  logout: () => { setToken(""); state.connected = false; resetProject(); },
  close: () => dialog.close(),
  save: async () => { await savePending(); tell("改动已保存"); },
  "remove-source": (id) => {
    state.setup.source_ids = state.setup.source_ids.filter((source) => source !== id);
    state.setupDirty = true;
    byId("source-list").innerHTML = assetList(state);
  },
  "add-page": () => modifyPages("add-page"),
  "page-up": () => modifyPages("page-up"),
  "page-down": () => modifyPages("page-down"),
  "copy-page": () => modifyPages("copy-page"),
  "delete-page": () => openDialog("删除页面", `<div class="stack">
    <p>删除「${escape(selectedPage(state)?.title)}」？</p>
    <div class="row between">${button("close", "取消")}${button("delete-confirm", "删除此页", { variant: "danger" })}</div></div>`),
  "delete-confirm": () => { dialog.close(); modifyPages("delete-page"); },
  "select-page": (id) => {
    state.pageId = id;
    render();
    byId("page-list").querySelector('[aria-current="true"]')?.focus();
  },
  "pick-template": pickTemplate,
  "get-quote": requestQuote,
  "confirm-generation": confirmGeneration,
  preview,
  export: showExports,
  "avatar-studio": async (tab) => {
    if (state.project) await savePending();
    if (inPortal) {
      location.assign(portalAvatarLocation(tab, state.project?.id));
      return;
    }
    await openAvatarStudio({ dialog, open: openDialog, project: state.project, page: selectedPage(state), tab });
  },
  redownload: async (id) => {
    const job = await api(`/jobs/${id}`);
    const done = jobFinished(job) ? job : await waitJob(job);
    if (done.status !== "completed") throw new Error(done.error?.message || "导出未完成。");
    await downloadExport(done);
    tell("文件已下载");
  },
  "edit-table": () => mediaDialog("table"),
  "edit-chart": () => mediaDialog("chart"),
  "remove-media": () => setMedia(null, null),
  inspector: (id) => {
    state.inspector = id;
    render();
    main.querySelector(".inspector-tabs [aria-pressed=true]")?.focus();
  },
  "focus-title": () => {
    if (state.inspector !== "content") { state.inspector = "content"; render(); }
    byId("page-title")?.focus();
  },
  "focus-subtitle": () => {
    if (state.inspector !== "content") { state.inspector = "content"; render(); }
    byId("page-subtitle")?.focus();
  },
  "run-checks": async () => { await savePending(); state.issues = (await api(path("/checks"))).issues; render(); },
};

document.addEventListener("click", (event) => {
  const target = event.target.closest("[data-action]");
  if (!target) return;
  const action = target.dataset.action;
  if (action === "cancel-job" && state.job) {
    target.disabled = true;
    api(`/jobs/${state.job.id}/cancel`, { method: "POST" }).then((job) => {
      if (state.job?.id === job.id) { state.job = job; renderJob(); }
    }).catch((error) => tell(describe(error), true));
  } else if (actions[action]) void run(() => actions[action](target.dataset.id));
});

document.addEventListener("submit", (event) => {
  const form = event.target;
  const handler = { "setup-form": createOutline, "export-form": () => submitExport(form),
    "media-form": () => applyMedia(form) }[form.id];
  if (handler) { event.preventDefault(); void run(() => handler()); }
});

main.addEventListener("input", (event) => {
  const element = event.target;
  if (state.step === "setup" && fieldNames[element.id]) {
    state.setup[fieldNames[element.id]] = element.type === "number" ? element.valueAsNumber : element.value;
    state.setupDirty = true;
    saveState("unsaved", "主题参数待保存");
  } else if (element.dataset.field) applyField(element);
});

main.addEventListener("change", (event) => {
  const element = event.target;
  if (element.id === "source-files") {
    const files = [...element.files];
    element.value = "";
    if (files.length) void run(() => uploadSources(files));
  }
  if (element.id === "slide-image" && element.files.length) {
    const file = element.files[0];
    element.value = "";
    void run(async () => {
      const item = await upload(file);
      if (item.kind !== "image") throw new Error("请选择 PNG、JPEG 或 WebP 图片。");
      setMedia("image", { asset_id: item.id, alt_text: file.name.replace(/\.[^.]+$/, "").slice(0, 240) });
    });
  }
  if (element.dataset.photo !== undefined && element.files.length) {
    const slide = selectedPage(state);
    const position = Number(element.dataset.photo);
    const file = element.files[0];
    element.value = "";
    void run(async () => {
      const item = await upload(file);
      if (item.kind !== "image") throw new Error("请选择 PNG、JPEG 或 WebP 图片。");
      slide.image_canvas.photos[position].asset_id = item.id;
      changed("slides", false);
      await savePending();
    });
  }
});

main.addEventListener("click", (event) => {
  const page = event.target.closest("[data-live-page]");
  if (!page) return;
  state.livePage = Number(page.dataset.livePage);
  state.livePinned = true;
  renderJob();
});

window.addEventListener("beforeunload", (event) => {
  if (state.dirty.size || state.setupDirty) {
    event.preventDefault();
    event.returnValue = "";
  }
});

document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s" && state.connected) {
    event.preventDefault();
    void run(async () => {
      if (state.step === "setup") await saveSetup();
      else await actions.save();
    });
  }
});

const initialAvatar = new URLSearchParams(location.search);
if (inPortal && ["models", "avatars", "voices", "video"].includes(initialAvatar.get("avatar"))) {
  location.replace(portalAvatarLocation(initialAvatar.get("avatar"), initialAvatar.get("project")));
} else if (hasToken()) void connect().catch((error) => {
  state.connected = false;
  render();
  tell(describe(error), true);
});
else render();
