import { api, describe, jobFinished } from "./api.js";
import { escape } from "./views.js";

export const avatarTabs = { models: "模型中心", avatars: "数字人形象库", voices: "音色工坊", video: "数字人视频生成" };
const MIMO = "xiaomi_mimo_tts";
const statusLabels = {
  queued: "排队中", running: "生成中", submitting: "提交中", rendering: "口播渲染中",
  completed: "已完成", partial: "部分完成", failed: "失败", cancelled: "已取消",
};
const button = (label, action, id = "", style = "") =>
  `<button type="button" class="button ${style}" data-avatar-action="${action}" data-id="${escape(id)}">${label}</button>`;
const optionList = (items, chosen) => items.map((item) =>
  `<option value="${escape(item.id)}" ${item.id === chosen ? "selected" : ""}>${escape(item.name)}</option>`).join("");

export function openAvatarStudio({ dialog, open, project, page, tab }) {
  open("数字人工作室", '<p class="muted">正在连接数字人服务…</p>', { wide: true });
  const dispose = mountAvatarStudio({ host: dialog.querySelector("#dialog-body"), project, page, tab });
  dialog.addEventListener("close", dispose, { once: true });
}

export function mountAvatarStudio({
  host, project, page, tab, portal = false, projectLink = (id) => `?project=${id}&step=editor&avatar=video`,
  onTabChange,
}) {
  let active = tab;
  let avatars = [], voices = [], projects = [], recent = [], avatarId = "", voiceId = "", job = null, history = [];
  let mimo;
  let libraryError = "", timer, requestBusy = false, thumbnails;
  let scope = "all", rate = "1", captions = true, background = "original";
  const urls = new Set();
  const selectedAvatars = new Set();
  const alive = () => host.isConnected && host.contains(shell);
  const shell = document.createElement("section");
  shell.className = "avatar-studio stack";
  shell.innerHTML = '<nav class="row avatar-tabs" aria-label="数字人模块"></nav><div role="status" class="hint avatar-message"></div><div class="avatar-tab-content"></div>';
  const navigation = shell.querySelector("nav");
  const message = shell.querySelector('[role="status"]');
  const content = shell.querySelector(".avatar-tab-content");
  const modal = document.createElement("dialog");
  modal.className = "avatar-dialog";
  modal.setAttribute("aria-labelledby", "avatar-dialog-title");
  modal.innerHTML = `<header class="avatar-dialog-heading row between"><h2 id="avatar-dialog-title"></h2>
    <button type="button" class="button" data-avatar-action="close-modal" aria-label="关闭弹窗">×</button></header>
    <div class="avatar-dialog-body stack"><div class="avatar-dialog-content"></div>
      <p class="inline-error avatar-dialog-message" role="alert"></p></div>`;
  shell.append(modal);
  host.replaceChildren(shell);
  const modalContent = modal.querySelector(".avatar-dialog-content");
  const modalMessage = modal.querySelector(".avatar-dialog-message");
  modal.addEventListener("close", () => {
    const player = modalContent.querySelector("video,audio,img");
    if (player instanceof HTMLMediaElement) player.pause();
    if (player?.src && urls.delete(player.src)) URL.revokeObjectURL(player.src);
    modalContent.replaceChildren();
    modalMessage.textContent = "";
  });
  function dispose() {
    clearTimeout(timer);
    thumbnails?.();
    modal.querySelector("video,audio")?.pause();
    for (const url of urls) URL.revokeObjectURL(url);
    shell.remove();
  }
  const objectURL = (blob) => {
    const url = URL.createObjectURL(blob);
    urls.add(url);
    return url;
  };
  const assetPath = (kind, id, media = "preview") => `/avatar-studio/${kind}/${encodeURIComponent(id)}/${media}`;
  const projectPath = (suffix) => `/projects/${project.id}/${suffix}`;
  const chooseAvatar = (id) => {
    avatarId = id;
    background = avatars.find((item) => item.id === id)?.green_screen ? "green" : "original";
    const suggested = avatars.find((item) => item.id === id)?.default_voice_id;
    if (voices.some((item) => item.id === suggested)) voiceId = suggested;
  };

  async function refreshLibraries() {
    [avatars, voices] = await Promise.all([api("/avatar-studio/avatars"), api("/avatar-studio/voices")]);
    libraryError = "";
    if (!voices.some((voice) => voice.id === voiceId)) {
      voiceId = (voices.find((voice) => voice.tts_provider !== MIMO) || voices[0])?.id || "";
    }
    if (!avatars.some((avatar) => avatar.id === avatarId)) {
      chooseAvatar((avatars.find((item) => item.green_screen) || avatars[0])?.id || "");
    }
    for (const id of selectedAvatars) {
      if (!avatars.some((avatar) => avatar.id === id)) selectedAvatars.delete(id);
    }
  }

  function openModal(title, body, mode = "") {
    modal.dataset.mode = mode;
    modal.querySelector("h2").textContent = title;
    modalContent.innerHTML = body;
    modalMessage.textContent = "";
    modal.showModal();
  }

  function modalActions(label, style = "primary") {
    return `<div class="row avatar-dialog-actions">${button("取消", "close-modal")}
      <button class="button ${style}" type="submit">${label}</button></div>`;
  }

  function avatarFields(item = {}) {
    return `<label>形象名称 <input name="name" value="${escape(item.name || "")}" maxlength="80" required></label>
      <div class="avatar-fields">
        <label>性别 <select name="gender">${[["", "未指定"], ["男", "男"], ["女", "女"]].map(([value, label]) =>
          `<option value="${value}" ${value === item.gender ? "selected" : ""}>${label}</option>`).join("")}</select></label>
        <label>默认音色 <select name="default_voice_id"><option value="">跟随项目设置</option>
          ${optionList(voices, item.default_voice_id)}</select></label></div>
      <label>形象说明 <textarea name="description" maxlength="240" rows="2">${escape(item.description || "")}</textarea></label>
      <label class="check"><input name="green_screen" type="checkbox" value="true" ${item.green_screen ? "checked" : ""}> 默认使用绿幕抠像</label>`;
  }

  function uploadForm(kind) {
    const isVoice = kind === "voices";
    return `<form class="stack avatar-upload" data-modal-form="upload" data-kind="${kind}">
      ${isVoice ? '<label>音色名称 <input name="name" maxlength="80" required></label>' : avatarFields()}
      <label>${isVoice ? "参考录音" : "照片或视频"} <input type="file" name="file"
        accept="${isVoice ? ".wav,.mp3,.m4a,.flac" : ".png,.jpg,.jpeg,.webp,.mp4,.mov"}" required></label>
      ${isVoice ? '<label>录音原文 <textarea name="ref_text" maxlength="1000" rows="2" required></textarea></label>' : ""}
      <label class="check"><input type="checkbox" name="authorized" value="true" required> 我有权使用此${isVoice ? "声音" : "形象"}</label>
      ${modalActions(isVoice ? "添加音色" : "上传形象")}</form>`;
  }

  function showMedia(node, blob, type, label) {
    const old = node.querySelector("audio,video,img");
    if (old?.src && urls.delete(old.src)) URL.revokeObjectURL(old.src);
    const player = document.createElement(type);
    if (type === "img") {
      player.alt = label || "数字人形象预览";
    } else {
      player.controls = true;
      player.preload = "metadata";
      if (label) player.setAttribute("aria-label", label);
      if (type === "video") player.playsInline = true;
    }
    player.src = objectURL(blob);
    node.replaceChildren(player);
    return player;
  }

  function loadThumbnails() {
    const controller = new AbortController();
    const queue = [];
    const activeUrls = new Set();
    let loading = 0;
    const pump = () => {
      while (!controller.signal.aborted && queue.length && loading < 3) {
        const image = queue.shift();
        loading++;
        api(assetPath("avatars", image.dataset.avatarImage), { binary: true, signal: controller.signal })
          .then((blob) => {
            if (controller.signal.aborted || !image.isConnected) return;
            const url = objectURL(blob);
            activeUrls.add(url);
            image.src = url;
          })
          .catch(() => {})
          .finally(() => { loading--; pump(); });
      }
    };
    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        observer.unobserve(entry.target);
        queue.push(entry.target);
      }
      pump();
    }, { rootMargin: "160px" });
    content.querySelectorAll("[data-avatar-image]").forEach((image) => observer.observe(image));
    return () => {
      observer.disconnect();
      controller.abort();
      for (const url of activeUrls) {
        URL.revokeObjectURL(url);
        urls.delete(url);
      }
    };
  }

  function library(kind) {
    const isVoice = kind === "voices";
    const items = isVoice ? voices : avatars;
    const select = !isVoice && items.length ? `<div class="row">
      <label class="avatar-select-all"><input type="checkbox" data-avatar-select-all> 全选</label>
      ${button("删除所选", "delete-selected", "", "danger")}
      <span class="hint" data-selection-count aria-live="polite"></span></div>` : "<span></span>";
    const toolbar = `<div class="row between avatar-library-toolbar">${select}
      ${button(isVoice ? "添加自定义音色" : "上传数字人形象", "open-upload", kind, "primary")}</div>`;
    const cards = `<div class="avatar-library ${isVoice ? "voice-library" : "portrait-library"}">${items.map((item) => {
      const isVideo = !isVoice && item.media_type === "video";
      return `<article class="panel avatar-card">
        ${!isVoice ? `<label class="avatar-card-select"><input type="checkbox" data-avatar-select="${escape(item.id)}"
          aria-label="选择${escape(item.name)}" ${selectedAvatars.has(item.id) ? "checked" : ""}></label>` : ""}
        ${portal && !isVoice ? `<button type="button" class="avatar-thumbnail" data-avatar-action="asset-preview"
          data-id="${escape(item.id)}" data-media="${isVideo ? "video" : "image"}"
          aria-label="预览${escape(item.name)}"><img data-avatar-image="${escape(item.id)}" alt=""></button>` : ""}
        <div class="avatar-card-body stack"><strong>${escape(item.name)}</strong>
        <span class="hint">${isVoice ? `${item.tts_provider === MIMO ? "MiMo" : "Qwen 3 TTS"} · ${escape(
          { Chinese: "中文", English: "英语" }[item.language] || item.language || ""
        )}` : item.green_screen && isVideo ? "绿幕视频" : isVideo ? "视频形象" : "照片形象"}</span>
        <div class="row">${button(isVoice ? "试听" : "预览", "asset-preview", item.id)}
        ${isVoice ? "" : button("配置", "configure-avatar", item.id)}</div></div></article>`;
    }).join("") || "<p>暂无可用素材。</p>"}</div>`;
    return toolbar + cards;
  }

  function refreshSelection() {
    const all = content.querySelector("[data-avatar-select-all]");
    if (!all) return;
    const checked = selectedAvatars.size;
    all.checked = checked === avatars.length;
    all.indeterminate = checked > 0 && !all.checked;
    content.querySelector('[data-avatar-action="delete-selected"]').disabled = checked === 0;
    content.querySelector("[data-selection-count]").textContent = checked ? `已选 ${checked} 项` : "";
  }

  function jobMarkup() {
    if (!job) return "";
    const pages = job.result?.pages || [];
    return `<div class="stack avatar-job-card">
      <div class="row between"><strong>${statusLabels[job.status] || escape(job.status)}</strong>
      <span>${job.finished} / ${job.total} 页</span></div>
      ${job.error ? `<p class="inline-error">${escape(job.error.message)}</p>` : ""}
      ${pages.length ? `<ol class="avatar-progress">${pages.map((item) =>
        `<li>片段 ${item.position} · ${statusLabels[item.status] || escape(item.status)}
          ${item.detail ? ` · ${escape(item.detail)}` : ""}
          ${item.status === "completed" ? button("播放此页", "play-page", item.position) : ""}</li>`).join("")}</ol>` : ""}
      <div class="row avatar-job-actions">
        ${job.status === "completed" ? button("播放成片", "play") + button("下载 MP4", "download", "", "primary") : ""}
        ${["failed", "partial"].includes(job.status) ? button("重试", "retry") : ""}
        ${!jobFinished(job) && !job.cancel_requested ? button("取消任务", "cancel") : ""}
      </div></div>`;
  }

  function video() {
    if (!project?.slides.length) {
      return `<div class="stack avatar-video-list">
        ${recent.length ? `<h3>我的视频任务</h3><ul class="project-list">${recent.map((item) =>
          `<li><a class="button" href="${projectLink(item.project_id)}"><span>${escape(item.project_title)}</span>
          <span class="hint">${statusLabels[item.status]}</span></a></li>`).join("")}</ul>` : ""}
        <h3>选择一个 PPT</h3>
        ${projects.length ? `<ul class="project-list">${projects.map((item) =>
          `<li><a class="button" href="${projectLink(item.id)}"><span>${escape(item.title)}</span>
          <span class="hint">${item.slide_count} 页</span></a></li>`).join("")}</ul>` : "<p>制作并保存幻灯片后，可在这里生成讲解视频。</p>"}
      </div>`;
    }
    const noAssets = !avatars.length || !voices.length;
    return `<div class="avatar-video-grid"><form class="stack" id="avatar-video-form">
      ${portal ? "<h3>讲解设置</h3>" : ""}
      <div class="avatar-fields">
        <label>数字人形象 <select name="avatar_id" required>${optionList(avatars, avatarId)}</select></label>
        <label>音色 <select name="voice_id" required>${optionList(voices, voiceId)}</select></label>
        <label>生成范围 <select name="scope"><option value="all" ${scope === "all" ? "selected" : ""}>全部可见页</option>
          ${page && !page.hidden ? `<option value="one" ${scope === "one" ? "selected" : ""}>当前页</option>` : ""}</select></label>
        <label>人物背景 <select name="background"><option value="original" ${background === "original" ? "selected" : ""}>保留素材背景</option>
          <option value="green" ${background === "green" ? "selected" : ""}>绿幕抠像</option></select></label>
        <label>语速 <input name="speech_rate" type="number" min="0.7" max="1.3" step="0.05" value="${rate}" required></label>
        <label class="check"><input name="subtitles" type="checkbox" ${captions ? "checked" : ""}> 烧录字幕</label>
      </div>
      <div class="row">${noAssets ? `<p>${escape(libraryError || "请先添加形象和音色。")}</p>` : `${button("试听配音", "voice-test")}
        <button class="button primary" type="submit" ${job && !jobFinished(job) ? "disabled" : ""}>生成讲解视频</button>`}</div>
      <div class="avatar-media" id="avatar-voice-test"></div>
    </form>
    <section class="stack avatar-video-output">${portal ? "<h3>生成记录</h3>" : ""}
    ${history.length > 1 ? `<label class="avatar-history">选择任务
      <select name="video_history">${history.map((item) => `<option value="${item.id}" ${item.id === job?.id ? "selected" : ""}>
        ${escape(new Date(item.created_at).toLocaleString())} · 版本 ${item.revision} · ${item.total} 页
      </option>`).join("")}</select></label>` : ""}
    <div id="avatar-job" aria-live="polite">${jobMarkup()}</div>
    <div class="avatar-media" id="avatar-playback"></div></section></div>`;
  }

  function updateJob() {
    if (!alive() || active !== "video") return;
    const progress = content.querySelector("#avatar-job");
    if (progress) {
      const markup = jobMarkup();
      if (progress.dataset.markup !== markup) {
        progress.innerHTML = markup;
        progress.dataset.markup = markup;
      }
    }
    const submit = content.querySelector('button[type="submit"]');
    if (submit) submit.disabled = requestBusy || Boolean(job && !jobFinished(job));
    clearTimeout(timer);
    if (job && !jobFinished(job)) timer = setTimeout(async () => {
      if (!alive() || active !== "video") return;
      try {
        job = await api(`/jobs/${job.id}`);
        updateJob();
      } catch (error) {
        message.textContent = describe(error);
        if (alive()) timer = setTimeout(updateJob, 5000);
      }
    }, 1800);
  }

  async function render() {
    if (!alive()) return;
    thumbnails?.();
    thumbnails = undefined;
    if (!navigation.querySelector("button")) {
      navigation.innerHTML = Object.entries(avatarTabs).map(([id, title]) =>
        `<button type="button" class="button" data-avatar-action="tab" data-id="${id}">${title}</button>`).join("");
    }
    for (const tabButton of navigation.querySelectorAll("button")) {
      const selected = tabButton.dataset.id === active;
      tabButton.setAttribute("aria-pressed", String(selected));
      tabButton.classList.toggle("primary", selected);
      tabButton.classList.toggle("quiet", !selected);
    }
    onTabChange?.(active);
    message.textContent = "";
    if (active === "models") {
      content.textContent = "正在读取模型…";
      const info = await api("/avatar-studio/models");
      if (!alive() || active !== "models") return;
      mimo = info.models.find((item) => item.provider === MIMO);
      content.innerHTML = `<div class="stack avatar-model-center"><p class="avatar-service-status" data-online="${info.online}">
        数字人服务${info.online ? "在线" : "离线"}</p>
        <div class="avatar-models">${info.models.map((item) => `<article class="panel avatar-model-card stack">
          <div class="row between"><span class="hint">${item.category === "tts" ? "语音合成" : "口型视频"}</span>
          <span class="avatar-model-status" data-enabled="${Boolean(item.enabled)}">${item.enabled ? "已启用" : "已停用"}</span></div>
          <h3>${item.provider === MIMO ? "MiMo TTS" : item.category === "tts" ? "Qwen 3 TTS" : "QuickTalk HD"}</h3>
          <span class="hint">${escape(item.provider === MIMO ? item.model_name : item.name)}</span>
          ${item.provider === MIMO ? `<div>${button("配置", "configure-mimo")}</div>` : ""}</article>`).join("")}</div></div>`;
    } else if (active === "video") {
      content.innerHTML = video();
      updateJob();
    } else {
      content.innerHTML = libraryError ? `<p>${escape(libraryError)}</p>${button("重新连接", "reconnect")}` : library(active);
      refreshSelection();
      if (portal && active === "avatars" && !libraryError) thumbnails = loadThumbnails();
    }
  }

  function remember(form) {
    if (!form) return;
    const fields = new FormData(form);
    avatarId = fields.get("avatar_id") || avatarId;
    voiceId = fields.get("voice_id") || voiceId;
    scope = fields.get("scope");
    background = fields.get("background");
    rate = fields.get("speech_rate");
    captions = fields.has("subtitles");
  }

  const perform = async (action, feedback = message) => {
    if (requestBusy) return;
    requestBusy = true;
    feedback.textContent = "";
    try { await action(); } catch (error) { if (alive()) feedback.textContent = describe(error); }
    finally { requestBusy = false; updateJob(); }
  };
  shell.addEventListener("change", (event) => {
    if (event.target.hasAttribute("data-avatar-select-all")) {
      selectedAvatars.clear();
      for (const checkbox of content.querySelectorAll("[data-avatar-select]")) {
        checkbox.checked = event.target.checked;
        if (checkbox.checked) selectedAvatars.add(checkbox.dataset.avatarSelect);
      }
      refreshSelection();
      return;
    }
    if (event.target.hasAttribute("data-avatar-select")) {
      const id = event.target.dataset.avatarSelect;
      if (event.target.checked) selectedAvatars.add(id);
      else selectedAvatars.delete(id);
      refreshSelection();
      return;
    }
    if (event.target.name === "video_history") {
      void perform(async () => {
        job = await api(`/jobs/${event.target.value}`);
        content.querySelector("#avatar-playback")?.replaceChildren();
      });
      return;
    }
    if (event.target.form?.id !== "avatar-video-form") return;
    remember(event.target.form);
    if (event.target.name === "avatar_id") {
      chooseAvatar(event.target.value);
      event.target.form.elements.background.value = background;
      event.target.form.elements.voice_id.value = voiceId;
    }
  });
  shell.addEventListener("click", (event) => {
    const control = event.target.closest("[data-avatar-action]");
    if (!control) return;
    const { avatarAction: action, id } = control.dataset;
    if (action === "close-modal") {
      modal.close();
      return;
    }
    void perform(async () => {
      if (action === "tab") {
        remember(content.querySelector("#avatar-video-form"));
        active = id;
        await render();
        navigation.querySelector('[aria-pressed="true"]')?.focus();
      } else if (action === "asset-preview") {
        const kind = active;
        const avatar = kind === "avatars" ? avatars.find((item) => item.id === id) : undefined;
        const voice = kind === "voices" ? voices.find((item) => item.id === id) : undefined;
        const isVideo = avatar?.media_type === "video";
        const loading = voice ? "正在加载试听…" : "正在加载形象预览…";
        openModal(avatar?.name || voice?.name || "素材预览", `<div class="avatar-media" aria-live="polite">${loading}</div>`, "preview");
        const blob = voice?.tts_provider === MIMO ? await api("/avatar-studio/voice-preview", {
          method: "POST", binary: true,
          body: { voice_id: id, text: voice.language === "English" ? "Welcome. This is a sample of the selected voice." :
            "你好，欢迎试听这段数字人讲解。", speech_rate: 1 },
        }) : await api(assetPath(kind, id, isVideo ? "video" : "preview"), { binary: true });
        if (alive() && modal.open) {
          const media = modalContent.querySelector(".avatar-media");
          const type = isVideo ? "video" : avatar ? "img" : "audio";
          const player = showMedia(media, blob, type, avatar?.name || voice?.name);
          if (isVideo) {
            player.addEventListener("error", () => {
              modalMessage.textContent = "当前浏览器无法播放这段形象视频。";
            }, { once: true });
          }
          if (type !== "img") void player.play().catch(() => {});
        }
      } else if (action === "open-upload") {
        openModal(id === "avatars" ? "上传数字人形象" : "添加自定义音色", uploadForm(id));
      } else if (action === "configure-avatar") {
        const avatar = avatars.find((item) => item.id === id);
        if (!avatar) return;
        openModal("配置数字人形象", `<form class="stack avatar-upload" data-modal-form="avatar"
          data-id="${escape(id)}">${avatarFields(avatar)}${modalActions("保存配置")}</form>`);
      } else if (action === "delete-selected") {
        if (!selectedAvatars.size) return;
        openModal("删除数字人形象", `<form class="stack" data-modal-form="delete">
          <p>将从当前工作区移除所选的 ${selectedAvatars.size} 个形象。</p>${modalActions("删除", "danger")}</form>`);
      } else if (action === "configure-mimo") {
        openModal("配置 MiMo TTS", `<form class="stack avatar-upload" data-modal-form="mimo">
          <p class="hint">${escape(mimo.model_name)} · API 密钥${mimo.has_api_key ? "已配置" : "未配置"}</p>
          <label class="check"><input name="enabled" type="checkbox" ${mimo.enabled ? "checked" : ""}> 启用 MiMo 音色</label>
          ${modalActions("保存配置")}</form>`);
      } else if (action === "reconnect") {
        await refreshLibraries();
        await render();
      } else if (action === "voice-test") {
        remember(content.querySelector("#avatar-video-form"));
        const text = page?.notes.trim().slice(0, 180) || "你好，欢迎试听这段数字人课件讲解。";
        message.textContent = "正在生成试听…";
        const blob = await api("/avatar-studio/voice-preview", {
          method: "POST", binary: true, body: { voice_id: voiceId, text, speech_rate: Number(rate) },
        });
        if (alive()) showMedia(content.querySelector("#avatar-voice-test"), blob, "audio");
        message.textContent = "";
      } else if (action === "retry" || action === "cancel") {
        job = await api(`/jobs/${job.id}/${action}`, { method: "POST" });
      } else if (["play", "play-page", "download"].includes(action)) {
        const source = action === "play-page" ? `/jobs/${job.id}/video-pages/${id}` : job.result.download_url;
        const blob = await api(source, { binary: true });
        if (!alive()) return;
        if (action !== "download") {
          const media = content.querySelector("#avatar-playback");
          showMedia(media, blob, "video");
          media.scrollIntoView({ block: "nearest" });
        }
        else {
          const link = document.createElement("a");
          link.href = objectURL(blob);
          link.download = job.result.filename;
          link.click();
        }
      }
    }, action === "asset-preview" ? modalMessage : message);
  });

  async function saveModal(form) {
    const fields = new FormData(form);
    const operation = form.dataset.modalForm;
    if (operation === "upload") {
      if (form.dataset.kind === "avatars") fields.set("green_screen", String(fields.has("green_screen")));
      await api(`/avatar-studio/${form.dataset.kind}/upload`, { method: "POST", body: fields });
    } else if (operation === "avatar") {
      const data = Object.fromEntries(fields);
      data.green_screen = fields.has("green_screen");
      await api(`/avatar-studio/avatars/${encodeURIComponent(form.dataset.id)}`, { method: "PATCH", body: data });
    } else if (operation === "delete") {
      await api("/avatar-studio/avatars", { method: "DELETE", body: { ids: [...selectedAvatars] } });
      selectedAvatars.clear();
    } else if (operation === "mimo") {
      await api("/avatar-studio/models/mimo", { method: "PATCH", body: { enabled: fields.has("enabled") } });
    }
    await refreshLibraries();
    if (!alive()) return;
    modal.close();
    await render();
    message.textContent = operation === "upload" ? "素材已添加。" : operation === "delete" ? "已删除所选形象。" : "配置已保存。";
  }

  shell.addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.target;
    if (form.dataset.modalForm) {
      void perform(async () => {
        const submit = form.querySelector('[type="submit"]');
        submit.disabled = true;
        try {
          await saveModal(form);
        } finally {
          submit.disabled = false;
        }
      }, modalMessage);
      return;
    }
    void perform(async () => {
      if (form.id === "avatar-video-form") {
        remember(form);
        const selected = scope === "one" ? [page] : project.slides.filter((slide) => !slide.hidden);
        const missing = selected.filter((slide) => !slide.notes.trim()).map((slide) => slide.title);
        if (missing.length) throw new Error(`请先为以下页面填写演讲稿：${missing.join("、")}`);
        job = await api(projectPath("video-jobs"), {
          method: "POST", key: crypto.randomUUID(), body: {
            revision: project.revision, page_ids: scope === "one" ? [page.id] : [], avatar_id: avatarId,
            voice_id: voiceId, speech_rate: Number(rate), subtitles: captions, background,
          },
        });
        history.unshift(job);
        await render();
        message.textContent = "视频任务已提交。";
      }
    });
  });

  void perform(async () => {
    navigation.innerHTML = '<span class="hint">正在载入工作室…</span>';
    try { await refreshLibraries(); } catch (error) { libraryError = describe(error); }
    if (project?.slides.length) {
      history = (await api(`/jobs?kind=video&project_id=${project.id}&limit=20`)).items;
      job = history[0] || null;
    } else {
      const [list, jobs] = await Promise.all([api("/projects?limit=50"), api("/jobs?kind=video&limit=15")]);
      projects = list.items.filter((item) => item.slide_count);
      recent = jobs.items;
    }
    if (alive()) await render();
  });
  return dispose;
}
