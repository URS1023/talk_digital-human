(() => {
  const studio = "/tdh-portal/#/workspaceperson";
  let previewProject = null;
  let avatarPage = null;
  const link = (tab, project) => {
    const query = new URLSearchParams({ avatar: tab });
    if (project) query.set("project", project);
    return studio + "?" + query;
  };

  function routeTarget(target) {
    const [route, query] = location.hash.slice(1).split("?");
    const editorId = new URLSearchParams(query).get("id");
    const editorButton = target.closest(".pptv2-gradient-btn");
    if (route === "/pptGenView" && /^[a-f0-9]{32}$/.test(editorId || "")
        && editorButton?.textContent.trim() === "生成视频") return link("video", editorId);
    const preview = target.closest(".items-item")?.querySelector(".items-item-main-img");
    if (preview) {
      previewProject = new URL(preview.src, location.origin).pathname
        .match(/^\/local-ppt\/projects\/([a-f0-9]{32})\//)?.[1] || null;
    }
    if (previewProject && target.closest(".action-btns") && target.closest(".cursor-pointer")?.textContent.trim() === "生成视频") {
      return link("video", previewProject);
    }
    const item = target.closest('[role="menuitem"]');
    const label = item?.querySelector(".n-menu-item-content-header")?.textContent.trim();
    if (label === "数字人专区") return link("avatars");
    if (label === "我的视频") return link("video");
    return null;
  }

  function openLocal(event) {
    if (event.type === "keydown" && !["Enter", " "].includes(event.key)) return;
    const destination = routeTarget(event.target);
    if (destination) {
      event.preventDefault();
      event.stopImmediatePropagation();
      location.assign(destination);
    }
  }
  document.addEventListener("click", openLocal, true);
  document.addEventListener("keydown", openLocal, true);

  const stylesheet = document.createElement("link");
  stylesheet.rel = "stylesheet";
  stylesheet.href = "/local-ppt/studio/portal-avatar.css";
  document.head.append(stylesheet);

  function selectAvatarMenu(tab) {
    const selected = tab === "video" ? "我的视频" : "数字人专区";
    for (const item of document.querySelectorAll(".left-sider [role='menuitem']")) {
      const active = Boolean(tab) && item.querySelector(".n-menu-item-content-header")?.textContent.trim() === selected;
      if (active) item.setAttribute("aria-current", "page");
      else if (item.classList.contains("portal-avatar-current")) item.removeAttribute("aria-current");
      item.classList.toggle("portal-avatar-current", active);
    }
  }

  function syncAvatarPage() {
    const [route, query] = location.hash.slice(1).split("?");
    const params = new URLSearchParams(query);
    const tab = params.get("avatar");
    const enabled = route === "/workspaceperson" && ["models", "avatars", "voices", "video"].includes(tab);
    if (!enabled) {
      if (avatarPage) {
        avatarPage.dispose?.();
        avatarPage.root.remove();
        avatarPage = null;
        selectAvatarMenu(null);
      }
      return;
    }
    const host = document.querySelector(".main-layout .n-layout-content .main-content");
    if (!host) return;
    const pid = params.get("project");
    const projectId = /^[a-f0-9]{32}$/.test(pid || "") ? pid : "";
    const key = `${tab}/${projectId}`;
    if (avatarPage?.key === key && avatarPage.root.parentElement === host) return;
    avatarPage?.dispose?.();
    avatarPage?.root.remove();
    const root = document.createElement("section");
    root.className = "portal-avatar-page";
    root.setAttribute("aria-labelledby", "portal-avatar-title");
    root.innerHTML = `<header class="portal-avatar-header">
      <div><h1 id="portal-avatar-title" tabindex="-1">数字人工作室</h1><p class="portal-avatar-project" hidden></p></div>
      ${projectId ? `<a class="button" href="/tdh-portal/#/pptGenView?id=${projectId}">返回 PPT</a>` :
        '<a class="button portal-avatar-home" href="/tdh-portal/#/workspaceperson">创作空间</a>'}
      </header><div class="portal-avatar-workspace"><p role="status">正在载入工作室…</p></div>`;
    const instance = { key, root };
    avatarPage = instance;
    host.append(root);
    host.parentElement.scrollTop = 0;
    selectAvatarMenu(tab);
    root.querySelector("h1").focus({ preventScroll: true });
    const workspace = root.querySelector(".portal-avatar-workspace");
    void (async () => {
      try {
        const [{ mountAvatarStudio }, { api, describe }] = await Promise.all([
          import("./avatar-studio.js"), import("./api.js"),
        ]);
        if (avatarPage !== instance) return;
        let project;
        const title = root.querySelector(".portal-avatar-project");
        if (projectId) {
          try {
            project = await api(`/projects/${projectId}`);
            title.textContent = project.title;
          } catch (error) {
            title.textContent = describe(error);
          }
          title.hidden = false;
        }
        if (avatarPage !== instance || !root.isConnected) return;
        instance.dispose = mountAvatarStudio({
          host: workspace, project, page: project?.slides.find((slide) => !slide.hidden), tab, portal: true,
          projectLink: (id) => link("video", id),
          onTabChange: (active) => {
            selectAvatarMenu(active);
            instance.key = `${active}/${projectId}`;
            const destination = link(active, projectId);
            if (location.pathname + location.hash !== destination) history.replaceState(history.state, "", destination);
          },
        });
      } catch {
        if (avatarPage === instance) workspace.textContent = "工作室加载失败，请刷新后重试。";
      }
    })();
  }

  window.addEventListener("hashchange", syncAvatarPage);
  new MutationObserver(syncAvatarPage).observe(document.body, { childList: true, subtree: true });
  syncAvatarPage();

  const imagePptStart = "/tdh-portal/#/pptGenSyllabus?source=ppt&type=theme&mode=image";

  function imagePptCard(kind, description, reference) {
    const mode = kind === "mode";
    const link = document.createElement("a");
    link.href = imagePptStart;
    link.className = mode ? "mode-card portal-image-ppt-mode" : "portal-image-ppt-card portal-image-ppt-hot";
    link.setAttribute("aria-label", "生图转可编辑 PPT");
    const copy = document.createElement("div");
    copy.className = mode ? "mode-card-copy" : "portal-image-ppt-copy";
    const title = document.createElement(mode ? "h3" : "strong");
    title.textContent = "生图转可编辑 PPT";
    const subtitle = document.createElement(mode ? "p" : "span");
    subtitle.textContent = description;
    copy.append(title, subtitle);
    const art = document.createElement("span");
    art.className = "portal-image-ppt-art";
    art.setAttribute("aria-hidden", "true");
    const image = new Image();
    image.src = "/local-ppt/studio/image-ppt-preview.webp";
    image.alt = "";
    image.width = 320;
    image.height = 180;
    art.append(image);
    if (mode) {
      link.style.setProperty("--mode-accent", "#7362ec");
      link.style.setProperty("--mode-rgb", "115, 98, 236");
      title.className = "mode-card-title";
      subtitle.className = "mode-card-desc";
      const check = document.createElement("span");
      check.className = "mode-card-check portal-image-ppt-check";
      check.setAttribute("aria-hidden", "true");
      check.textContent = "✓";
      // The existing mode component uses scoped styles. Read its scope from the mounted card.
      for (const {name} of reference.attributes) {
        if (name.startsWith("data-v-")) {
          for (const element of [link, copy, title, subtitle, check]) element.setAttribute(name, "");
        }
      }
      link.append(art, copy, check);
    } else {
      link.append(copy, art);
    }
    return link;
  }

  function imagePptForm() {
    const form = document.createElement("form");
    form.className = "portal-image-ppt-form bg-white/95 dark:bg-dark-panel/95 rounded-[20px] shadow-soft border border-gray-100 dark:border-gray-700/50 overflow-hidden";
    form.id = "portal-image-ppt-form";
    form.setAttribute("aria-label", "生图转可编辑 PPT 创作表单");
    form.innerHTML = `
      <div class="image-ppt-lead">
        <div>
          <h2>生图转可编辑 PPT</h2>
          <p>从整页视觉设计，到可单独编辑的文字、图片和图表。</p>
        </div>
        <img src="/local-ppt/studio/image-ppt-preview.webp" width="320" height="180" alt="工业产品风格样稿">
      </div>
      <div class="portal-image-ppt-fields">
        <div class="portal-image-ppt-prompts">
          <label class="portal-image-ppt-input"><span class="sr-only">主题</span>
            <input name="topic" maxlength="140" placeholder="输入想制作的 PPT 主题" autocomplete="off">
          </label>
          <label class="portal-image-ppt-input"><span class="sr-only">创作要求</span>
            <textarea name="requirements" rows="4" maxlength="1800" placeholder="创作要求（选填）：风格偏好、目标受众、重点内容等…"></textarea>
          </label>
        </div>
        <div class="portal-image-ppt-upload">
          <label for="portal-image-ppt-files" class="portal-image-ppt-upload-label">
            <span class="sr-only">上传文件</span>
            <span class="portal-image-ppt-upload-icon" aria-hidden="true"></span>
            <strong aria-hidden="true">点击上传，或拖动文件到这里</strong>
            <span id="portal-image-ppt-file-types">支持 PDF、DOCX、PPTX、TXT、Markdown，单个文件最多 20 MB</span>
          </label>
          <input id="portal-image-ppt-files" class="portal-image-ppt-file" type="file" multiple accept=".txt,.md,.pdf,.docx,.pptx"
            aria-label="上传文件" aria-describedby="portal-image-ppt-file-types">
        </div>
        <ul class="portal-image-ppt-file-list" aria-label="已选文件" hidden></ul>
        <fieldset class="image-ppt-style-picker">
          <legend>视觉风格</legend>
          <div class="image-ppt-style-grid" aria-busy="true"></div>
          <p class="image-ppt-style-summary" aria-live="polite"></p>
        </fieldset>
        <div class="image-ppt-parameters">
          <label>目标受众
            <input name="audience" maxlength="100" placeholder="例如：生产负责人、采购团队">
          </label>
          <fieldset class="image-ppt-density">
            <legend>内容深度</legend>
            <label><input type="radio" name="depth" value="简洁">精简</label>
            <label><input type="radio" name="depth" value="智能生成" checked>标准</label>
            <label><input type="radio" name="depth" value="详细">详细</label>
          </fieldset>
        </div>
        <p class="portal-image-ppt-feedback" role="status"></p>
      </div>
      <div class="portal-image-ppt-actions bg-gray-50/50 dark:bg-gray-800/40 border-t border-gray-100 dark:border-gray-700/50">
        <label>页数 <input aria-label="页数" name="pages" type="number" min="1" max="50" value="5" required></label>
        <button type="submit" class="theme-gradient text-white font-bold text-[14px] px-7 py-3 rounded-xl flex items-center justify-center gap-2 shadow-md hover:shadow-lg transition-all hover:scale-[1.02] disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:scale-100 disabled:shadow-none shrink-0" disabled>开始创作</button>
      </div>`;
    const filesInput = form.querySelector("input[type=file]");
    const list = form.querySelector("ul");
    const feedback = form.querySelector("[role=status]");
    const submit = form.querySelector("button[type=submit]");
    const drop = form.querySelector(".portal-image-ppt-upload");
    const files = [];
    const uploaded = new WeakMap();
    let submission;
    let submitting = false;
    let styles = [];

    const styleGrid = form.querySelector(".image-ppt-style-grid");
    const styleSummary = form.querySelector(".image-ppt-style-summary");
    fetch("/local-ppt/image-styles").then(response => {
      if (!response.ok) throw new Error();
      return response.json();
    }).then(data => {
      styles = data.styles;
      styleGrid.replaceChildren(...styles.map(style => {
        const option = document.createElement("label");
        option.className = "image-ppt-style";
        option.dataset.style = style.id;
        option.title = style.description;
        for (const name of ["background", "foreground", "accent"]) {
          option.style.setProperty("--style-" + name, style[name]);
        }
        const input = document.createElement("input");
        input.type = "radio";
        input.name = "visual_style";
        input.value = style.id;
        input.checked = style.id === "auto";
        const sample = document.createElement("span");
        sample.className = "image-ppt-style-sample";
        sample.setAttribute("aria-hidden", "true");
        sample.append(...Array.from({length:3}, () => document.createElement("i")));
        const label = document.createElement("strong");
        label.textContent = style.name;
        option.append(input, sample, label);
        return option;
      }));
      styleSummary.textContent = styles[0].description;
    }).catch(() => {
      styleSummary.textContent = "风格列表暂不可用，可继续按主题自动设计。";
    }).finally(() => styleGrid.setAttribute("aria-busy", "false"));

    styleGrid.addEventListener("change", () => {
      const choice = styles.find(style => style.id === form.elements.visual_style.value);
      if (choice) styleSummary.textContent = choice.description;
    });

    function updateSubmit() {
      submit.disabled = submitting || !(
        form.elements.topic.value.trim() || form.elements.requirements.value.trim() || files.length
      );
    }

    function report(message, error = false) {
      feedback.textContent = message;
      feedback.classList.toggle("is-error", error);
    }

    function showFiles() {
      list.replaceChildren(...files.map((file, index) => {
        const row = document.createElement("li");
        const name = document.createElement("span");
        name.textContent = file.name;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.textContent = "移除";
        remove.setAttribute("aria-label", "移除 " + file.name);
        remove.onclick = () => { files.splice(index, 1); showFiles(); };
        row.append(name, remove);
        return row;
      }));
      list.hidden = files.length === 0;
      updateSubmit();
    }

    function addFiles(selected) {
      let message = "";
      for (const file of selected) {
        if (files.length >= 8) { message = "最多选择 8 个文件。"; break; }
        if (!/\.(txt|md|pdf|docx|pptx)$/i.test(file.name) || file.size > 20 * 1024 * 1024) {
          message = "请上传支持的文件格式，单个文件最多 20 MB。";
          continue;
        }
        if (!files.some(item => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified)) {
          files.push(file);
        }
      }
      showFiles();
      report(message, Boolean(message));
    }

    filesInput.addEventListener("change", () => {
      addFiles(filesInput.files);
      filesInput.value = "";
    });
    form.addEventListener("input", updateSubmit);
    drop.addEventListener("dragover", event => event.preventDefault());
    drop.addEventListener("drop", event => {
      event.preventDefault();
      if (!submitting) addFiles(event.dataTransfer.files);
    });

    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (submit.disabled) return;
      const topic = form.elements.topic.value.trim();
      const requirements = form.elements.requirements.value.trim();
      if (!topic && !requirements && !files.length) {
        report("请填写主题、创作要求或上传文件。", true);
        form.elements.topic.focus();
        return;
      }
      const title = topic || requirements.split(/[。！？\r\n]/)[0].trim().slice(0, 140) ||
        files[0]?.name.replace(/\.[^.]+$/, "").slice(0, 140) || "生图 PPT";
      submitting = true;
      updateSubmit();
      filesInput.disabled = true;
      list.inert = true;
      try {
        const documents = [];
        async function portalRequest(url, body) {
          const response = await fetch(url, {method:"POST", ...body});
          const result = await response.json();
          if (!response.ok || !result.success) throw new Error(result.rspDesc || "创作未启动，请重试。");
          return result;
        }
        for (const file of files) {
          report("正在上传 " + file.name);
          if (!uploaded.has(file)) {
            const body = new FormData();
            body.append("file", file);
            const result = await portalRequest("/api/admin/file/upload", {body});
            uploaded.set(file, result.rows[0]);
          }
          documents.push(uploaded.get(file));
        }
        report("正在准备大纲");
        const creationContent = {
          creationType:"1", outlineWorkflowStage:"outline-generating", listData:documents,
          themeForMarkdownConfig:{
            theme:title, themeInfo:requirements, settingPages:`${form.elements.pages.valueAsNumber}页`,
            settingAudience:form.elements.audience.value.trim(), contentDepth:form.elements.depth.value,
            visualStyle:form.elements.visual_style?.value || "auto", netSwitch:false,
          },
        };
        const body = {
          creationName:title, creationType:"1", generationMode:"image", creationContent:JSON.stringify(creationContent),
        };
        const signature = JSON.stringify(body);
        if (submission?.signature !== signature) {
          const response = await portalRequest("/api/train/ppt/save", {
            headers:{"Content-Type":"application/json"}, body:signature,
          });
          submission = {id:response.data, signature};
        }
        // A full navigation remounts the portal's outline workflow with the saved draft.
        location.replace("/tdh-portal/?" + new URLSearchParams({imageDraft:submission.id})
          + "#/pptGenSyllabus?" + new URLSearchParams({pptId:submission.id, mode:"image"}));
      } catch (error) {
        report(error.message || "创作未启动，请重试。", true);
      } finally {
        submitting = false;
        updateSubmit();
        filesInput.disabled = false;
        list.inert = false;
      }
    });
    return form;
  }

  function syncImagePptMode(modes) {
    const params = new URLSearchParams(location.hash.split("?")[1]);
    const active = params.get("mode") === "image" && !params.has("pptId");
    modes.parentElement.classList.toggle("portal-image-ppt-active", active);
    const card = modes.querySelector(".portal-image-ppt-mode");
    card.setAttribute("aria-expanded", String(active));
    card.classList.toggle("is-selected", active);
    modes.querySelector(".mode-card.is-selected:not(.portal-image-ppt-mode)")?.setAttribute("aria-pressed", String(!active));
    if (active && !modes.parentElement.querySelector(".portal-image-ppt-form")) {
      modes.after(imagePptForm());
    }
  }

  function addImagePptCards() {
    if (location.hash.startsWith("#/pptGenSyllabus")) {
      const modes = document.querySelector(".mode-card-grid");
      const reference = modes?.querySelector(".mode-card:not(.portal-image-ppt-mode)");
      if (reference && !modes.querySelector(".portal-image-ppt-mode")) {
        modes.classList.add("portal-image-ppt-mode-grid");
        const card = imagePptCard("mode", "整页生图\n文字素材可编辑", reference);
        card.setAttribute("aria-controls", "portal-image-ppt-form");
        card.addEventListener("click", event => {
          if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          history.replaceState(history.state, "", card.href);
          syncImagePptMode(modes);
          modes.parentElement.querySelector('input[name="topic"]').focus({preventScroll:true});
        });
        modes.append(card);
        const restoreOtherMode = event => {
          if (!event.target.closest(".mode-card:not(.portal-image-ppt-mode)")) return;
          const [route, query] = location.hash.split("?");
          const params = new URLSearchParams(query);
          if (!params.has("mode")) return;
          params.delete("mode");
          history.replaceState(history.state, "", route + "?" + params);
          syncImagePptMode(modes);
        };
        modes.addEventListener("click", restoreOtherMode, true);
        modes.addEventListener("keydown", event => {
          if (event.key === "Enter" || event.key === " ") restoreOtherMode(event);
        }, true);
      }
      if (modes?.querySelector(".portal-image-ppt-mode")) syncImagePptMode(modes);
    }
    if (location.hash.startsWith("#/workspaceperson")) {
      const section = [...document.querySelectorAll(".workspace-root .main-container > section")].find(
        item => item.firstElementChild?.textContent.trim() === "热门推荐");
      const firstCard = section?.querySelector(".hot-item");
      const grid = firstCard?.parentElement;
      if (grid && !grid.querySelector(".portal-image-ppt-hot")) {
        section.classList.add("portal-image-ppt-recommendations");
        grid.classList.add("portal-image-ppt-grid");
        grid.insertBefore(imagePptCard("hot", "整页设计与素材分层"), grid.children[2] || null);
      }
    }
  }

  const imagePptStyles = document.createElement("link");
  imagePptStyles.rel = "stylesheet";
  imagePptStyles.href = "/local-ppt/studio/portal-image-ppt.css";
  document.head.append(imagePptStyles);
  new MutationObserver(addImagePptCards).observe(document.body, {childList:true, subtree:true});
  window.addEventListener("hashchange", addImagePptCards);
  addImagePptCards();

  const templateKey=id=>"gorden-template:"+id;
  let templates=null;
  async function chooseGordenTemplate(id,trigger) {
    if(!templates){
      const response=await fetch("/local-ppt/gorden-library");
      if(!response.ok) throw new Error("未能读取 Gorden 样板库");
      templates=(await response.json()).items;
    }
    const dlg=document.createElement("dialog");
    dlg.setAttribute("aria-label","Gorden 原生样板");
    dlg.style.cssText="width:min(990px,94vw);max-height:84vh;padding:22px;border:1px solid #d6dbe3;border-radius:14px;color:#1b2d45;background:#fff";
    const head=document.createElement("h2");head.textContent="Gorden 原生样板";head.style.fontSize="22px";
    const toolbar=document.createElement("div");toolbar.style.cssText="display:flex;gap:16px;align-items:center;margin:12px 0";
    const original=document.createElement("button");original.textContent="使用原创模式";
    const label=document.createElement("label"),all=document.createElement("input");all.type="checkbox";label.append(all," 显示简约类");
    const close=document.createElement("button");close.textContent="关闭";close.onclick=()=>dlg.close();
    const grid=document.createElement("div");grid.style.cssText="display:grid;grid-template-columns:repeat(auto-fit,minmax(225px,1fr));gap:12px";
    const pick=(key,name)=>{sessionStorage.setItem(templateKey(id),key);sessionStorage.setItem(templateKey(id)+":name",name);trigger.textContent=name;dlg.close();};
    original.onclick=()=>pick("auto","选择样板（可选）");
    function fill(){
      grid.replaceChildren();
      for(const t of templates.filter(x=>all.checked||!x.simple)){
        const item=document.createElement("article");item.style.cssText="border:1px solid #ced6e0;border-radius:8px;padding:8px;display:grid;align-content:start;gap:6px";
        const card=document.createElement("button");card.type="button";card.style.cssText="text-align:left;background:#fff;border:0;padding:0;color:inherit;cursor:pointer";
        card.setAttribute("aria-label","选择"+t.name);
        card.setAttribute("aria-pressed",String(t.id===sessionStorage.getItem(templateKey(id))));
        const img=new Image();img.loading="lazy";img.alt=t.name+"原稿预览";img.src=t.preview;img.style.cssText="width:100%;display:block;aspect-ratio:16/9;object-fit:contain";
        const title=document.createElement("strong"),sub=document.createElement("small");title.textContent=t.name;sub.textContent=" · "+t.pages+" 页";
        card.append(img,title,sub);card.title=t.description;card.onclick=()=>pick(t.id,t.name);
        const sample=document.createElement("a");sample.href=t.sample;sample.download=t.name+".pptx";sample.textContent="下载原始 PPTX";
        sample.setAttribute("aria-label","下载"+t.name+"原始 PPTX");sample.style.cssText="color:#365889;font-size:13px;justify-self:start";
        item.append(card,sample);grid.append(item);
      }
    }
    all.onchange=fill;toolbar.append(original,label,close);dlg.append(head,toolbar,grid);fill();document.body.append(dlg);
    dlg.addEventListener("close",()=>{dlg.remove();trigger.focus();},{once:true});dlg.showModal();
  }
  function offerTemplate(){
    if(!location.hash.includes("/pptGenSyllabus"))return;
    const params=new URLSearchParams(location.hash.split("?")[1]);
    if(params.get("mode")==="image")return;
    const project=params.get("pptId");
    if(!project || document.getElementById("gorden-template-choice"))return;
    const generate=[...document.querySelectorAll("button")].find(b=>b.textContent.trim()==="生成 PPT" && b.getClientRects().length);
    if(!generate)return;
    const pick=document.createElement("button");pick.type="button";pick.id="gorden-template-choice";
    pick.textContent=sessionStorage.getItem(templateKey(project)+":name") || "选择样板（可选）";
    pick.style.cssText="background:#fff;color:#394766;border:1px solid #ced6e0;border-radius:8px;padding:8px 14px";
    pick.onclick=()=>chooseGordenTemplate(project,pick).catch(err=>{pick.textContent=err.message;});
    generate.before(pick);
  }
  new MutationObserver(offerTemplate).observe(document.body,{childList:true,subtree:true});
  window.startGordenOriginal = async project => {
    const response=await fetch("/local-ppt/projects/"+encodeURIComponent(project)+"/original",{
      method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({template_id:sessionStorage.getItem(templateKey(project))||undefined})
    });
    const data=await response.json();
    if (!response.ok || !data.data?.task_id) throw new Error(data.rspDesc||data.message||"原创生成未启动");
    const editor=new URL(location.pathname,location.origin);
    editor.searchParams.set("original",data.data.task_id);
    editor.hash="/pptGenView?id="+encodeURIComponent(project);
    location.assign(editor.href);
  };

  let liveStream = null;
  let liveContext = "";
  let lastJob = "";
  let revisionOpen = false;
  let discoveryPending = false;

  function livePanel() {
    document.getElementById("local-ppt-live")?.remove();
    const outline = workContext().phase === "outline";
    const host = outline ? document.querySelector(".outline-list-scrollbar")?.parentElement ||
      document.querySelector(".custom-scrollbar.pb-12") : document.querySelector(".pptv2-body > :nth-child(2)");
    if (!host) return null;
    const root = document.createElement("section");
    root.id = "local-ppt-live";
    root.setAttribute("aria-label", outline ? "实时大纲" : "实时幻灯片画布");
    if (outline) {
      root.style.cssText = "position:relative;background:white;color:#202c42;border:1px solid #dce0e7;border-radius:12px;padding:16px;margin:8px auto;width:min(100%,880px);box-sizing:border-box";
      host.prepend(root);
      root.scrollIntoView({block:"nearest"});
    } else {
      if (getComputedStyle(host).position === "static") host.style.position="relative";
      root.style.cssText = "position:absolute;inset:0;z-index:12;background:#f5f6f8;color:#202c42;overflow:auto;padding:18px;border-radius:12px";
      host.append(root);
    }
    const status = document.createElement("strong");
    status.setAttribute("role","status");
    const output = document.createElement("div");
    output.style.cssText = "margin:12px auto;max-width:1280px";
    root.append(status,output);
    return {root,status,output};
  }

  function openStream(job, phase, panel = livePanel()) {
    if (!panel) return;
    liveStream?.close();
    lastJob = job.id;
    const names={outline:"大纲",generate:"成稿",revision:"单页修改"};
    const rows=new Map(), buttons=new Map();
    let active=phase==="revision"?0:1, done=0, pinned=false;
    const tabs=document.createElement("nav");
    tabs.setAttribute("aria-label","查看生成中的各页");
    tabs.style.cssText="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 12px";
    const stage=document.createElement("div");
    stage.dataset.liveCanvas="";
    const detail=document.createElement("details"), summary=document.createElement("summary"), copy=document.createElement("pre");
    summary.textContent="本页讲稿、证据与设计说明";
    copy.style.cssText="white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.7 inherit";
    detail.append(summary,copy);
    panel.output.replaceChildren(tabs,stage,detail);
    const fieldsNames={subtitle:"副标题",bullets:"论据",notes:"讲稿",visual_plan:"图示方案",decision:"本页结论",transition:"承接",design:"页面设计",table:"表格",chart:"图表",findings:"复审意见"};
    let resize=null;
    const paint=()=>{
      resize?.disconnect();
      const r=rows.get(active)||{};
      stage.dataset.page=active;
      for(const [i,b] of buttons) b.setAttribute("aria-pressed",String(i===active));
      if(phase==="outline"){
        const h=document.createElement("h3");
        h.textContent=r.title||"正在规划各页主题";
        const fragments=[h];
        for(const key of ["bullets","decision","visual_plan","notes","transition"]){
          if(!r[key]) continue;
          for(const line of (Array.isArray(r[key])?r[key]:[r[key]])){
            const p=document.createElement("p");p.style.margin="6px 0";p.textContent=line;fragments.push(p);
          }
        }
        stage.replaceChildren(...fragments);
      } else if(r.finalImage){
        const img=new Image();img.alt=r.title||"本页定稿";img.src=r.finalImage;
        stage.style.height="auto";
        img.style.cssText="display:block;width:100%;height:auto";stage.replaceChildren(img);
      } else if(r.designImage){
        const img=new Image();img.alt=r.title||"本页设计稿";img.src=r.designImage;
        stage.style.height="auto";
        img.style.cssText="display:block;width:100%;height:auto";stage.replaceChildren(img);
      } else if(r.html){
        const frame=document.createElement("iframe"), narrow=r.ratio==="4:3";
        const w=narrow?960:1280;
        frame.setAttribute("sandbox","");frame.title="第 "+active+" 页实时版面";
        frame.style.cssText="border:0;transform-origin:0 0;display:block;pointer-events:none";
        frame.width=w;frame.height=720;frame.srcdoc=r.html;
        stage.style.cssText="width:100%;position:relative;overflow:hidden;background:#fff";
        stage.replaceChildren(frame);
        const fit=()=>{const scale=stage.clientWidth/w;frame.style.transform="scale("+scale+")";stage.style.height=(720*scale)+"px";};
        fit();resize=new ResizeObserver(fit);resize.observe(stage);
      } else stage.textContent=r.error||"等待本页的设计和内容";
      copy.textContent=Object.entries(fieldsNames).filter(([k])=>r[k]).map(([k,n])=>
        n+"　"+(typeof r[k]==="string"?r[k]:Array.isArray(r[k])?r[k].join("\n"):JSON.stringify(r[k],null,2))).join("\n\n");
    };
    function save(i,delta,final=false){
      if(!i)return;
      rows.set(i,{...rows.get(i),...delta});
      if(!buttons.has(i)){
        const b=document.createElement("button");b.type="button";b.textContent=String(i);
        b.style.cssText="border:1px solid #bcc7d9;border-radius:6px;padding:3px 9px;background:white;cursor:pointer";
        b.onclick=()=>{active=i;pinned=true;paint();};buttons.set(i,b);
        const after=[...tabs.children].find(n=>Number(n.textContent)>i);
        tabs.insertBefore(b,after||null);
      }
      if(final) buttons.get(i).style.borderColor="#168063";
      if(!active)active=i;
      if(i===active)paint();
    }
    if(phase!=="revision") for(let i=1;i<=job.total;i++)save(i,{});
    const source=new EventSource("/local-ppt/live/jobs/"+job.id);
    liveStream=source;
    panel.status.textContent=names[phase]+" · 准备中";
    source.addEventListener("draft",event=>{
      const d=JSON.parse(event.data), f=d.fields;
      if(!pinned && phase==="outline" && d.position>0)active=d.position;
      if(d.phase==="story") (f.pages||[]).forEach((p,i)=>save(i+1,p));
      else save(d.position,{title:d.title,...f,...(f.revision||{}),...(d.html?{html:d.html,ratio:d.ratio}:{})});
      panel.status.textContent=names[phase]+" · "+(d.phase==="review"?"模型复审":d.phase==="template"?"正在适配原生版式":"生成中")+" · "+done+"/"+job.total+" 页已完成";
    });
    source.addEventListener(phase==="outline"?"outline_page":"page",event=>{
      const d=JSON.parse(event.data), p=d.page||d.slide;
      done++;
      save(d.position||d.finished,p?{...p,...(d.slide?{finalImage:"/local-ppt/live/jobs/"+job.id+"/slides/"+p.id+".png"}:{})}:{error:d.error?.message},true);
      panel.status.textContent=names[phase]+" · "+done+"/"+job.total+" 页已完成";
    });
    source.addEventListener("artwork",event=>{
      const d=JSON.parse(event.data);
      panel.status.textContent="第 "+d.position+" 页 · Aipais "+(d.role==="background"?"背景图":"配图")+(d.status==="ready"?"已就绪":"生成中");
    });
    source.addEventListener("image_stage",event=>{
      const d=JSON.parse(event.data);
      if(!pinned && !rows.get(active)?.designImage && !rows.get(active)?.finalImage) active=d.position;
      const preview = d.stage==="design" && d.asset_id ? {designImage:"/local-ppt/asset/"+d.asset_id} : {};
      save(d.position, {title:d.title,...preview});
      const label=d.stage==="design" ? "整页视觉设计" : "提取独立素材";
      panel.status.textContent="第 "+d.position+" 页 · "+label+(d.status==="ready"?"已就绪":"处理中")+" · "+done+"/"+job.total+" 页";
    });
    source.addEventListener("interrupted",()=>{panel.status.textContent="正在重新连接";});
    for(const status of ["completed","partial","failed","cancelled"])source.addEventListener(status,event=>{
      source.close();resize?.disconnect();if(liveStream===source)liveStream=null;
      revisionOpen=false;
      if(status==="completed"){
        panel.root.remove();
        if(phase==="revision") location.reload();
      } else {
        const result=JSON.parse(event.data);
        panel.status.textContent=result.error?.message||"部分页面未完成，已保留成功页";
        if(phase==="generate" && (status==="partial" || status==="failed")){
          const failed=result.result?.failed||[];
          if(failed.length) panel.status.textContent="有 "+failed.length+" 页未成稿 · "+failed[0].message;
          const retry=document.createElement("button");retry.textContent="重试未完成的页面";
          retry.onclick=async()=>{retry.disabled=true;try{await window.startGordenOriginal(workContext().project);}
            catch(err){panel.status.textContent=err.message;retry.disabled=false;}};
          panel.root.append(retry);
        }
        const close=document.createElement("button");close.textContent="返回编辑";close.onclick=()=>panel.root.remove();panel.root.append(close);
      }
    });
  }

  function workContext() {
    const [route, query] = location.hash.slice(1).split("?");
    const params = new URLSearchParams(query);
    const phase = route.endsWith("/pptGenSyllabus") ? "outline" : /\/pptGen(View|Loading|Progress)$/.test(route) ? "generate" : "";
    const project = params.get("id") || params.get("pptId");
    return { route, phase, project: /^[a-f0-9]{32}$/.test(project || "") ? project : "" };
  }

  async function findLiveJob() {
    const { phase, project } = workContext();
    const context = `${project}/${phase}`;
    if (context !== liveContext) {
      liveStream?.close();
      liveStream = null;
      lastJob = "";
      revisionOpen = false;
      document.getElementById("local-ppt-live")?.remove();
      liveContext = context;
    }
    if (!project || !phase || liveStream || revisionOpen || discoveryPending) return;
    discoveryPending = true;
    try {
      const response = await fetch(`/local-ppt/projects/${project}/live/${phase}`, {cache:"no-store"});
      if (response.ok && context === liveContext) {
        const { job } = await response.json();
        if (job && job.id !== lastJob && !revisionOpen) openStream(job, phase);
      }
    } catch { /* Retry discovery on the next tick. */ }
    finally { discoveryPending = false; }
  }

  document.addEventListener("click", async (event) => {
    const control = event.target.closest("button,[role='button'],span,div");
    const { route, project } = workContext();
    if (!control || control.textContent.trim() !== "AI编辑" || !route.endsWith("/pptGenView") || !project) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (revisionOpen) return;
    const endpoint = `/local-ppt/projects/${project}/revision-assistant`;
    const panel = livePanel();
    if (!panel) return;
    panel.status.textContent = "AI 修改单页";
    try {
      const response = await fetch(endpoint);
      if (!response.ok) throw new Error("暂时无法读取幻灯片。");
      const { pages } = await response.json();
      const form = document.createElement("form");
      const page = document.createElement("select");
      page.setAttribute("aria-label", "选择要修改的幻灯片");
      page.style.cssText = "max-width:100%;margin-bottom:8px";
      pages.forEach((item, index) => page.append(new Option(`${index + 1}. ${item.title}`, item.id)));
      const prompt = document.createElement("textarea");
      prompt.required = true;
      prompt.maxLength = 1200;
      prompt.placeholder = "说明要改哪些内容，例如增加具体业务例子";
      prompt.setAttribute("aria-label", "本页修改要求");
      prompt.style.cssText = "display:block;width:100%;min-height:85px;margin-bottom:8px";
      const submit = document.createElement("button");
      submit.textContent = "开始修改";
      form.append(page, prompt, submit);
      panel.output.append(form);
      form.onsubmit = async (submission) => {
        submission.preventDefault();
        if (revisionOpen || !prompt.value.trim()) return;
        revisionOpen = true;
        submit.disabled = true;
        try {
          const request = await fetch(endpoint, {method:"POST", headers:{"Content-Type":"application/json"},
            body:JSON.stringify({page_id:page.value,instructions:prompt.value.trim()})});
          const job = await request.json();
          if (!request.ok) throw new Error(job.rspDesc || "修改任务未提交。");
          openStream(job, "revision", panel);
        } catch (error) {
          panel.status.textContent = error.message;
          revisionOpen = false;
          submit.disabled = false;
        }
      };
    } catch (error) { panel.status.textContent = error.message; }
  }, true);

  window.addEventListener("hashchange", () => void findLiveJob());
  setInterval(() => void findLiveJob(), 2000);
  void findLiveJob();
})();
