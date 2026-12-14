const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let project = null, units = [], currentJob = null, pollTimer = null, generating = false;
let parseTimer = null, parseBusy = false;
let creationOptions={templates:[],voices:{}}, voiceBlob=null, creationReady=true;
function notice(text, error=false) { $('notice').textContent=text; $('notice').className=error?'error':''; $('notice').hidden=false; }
async function api(path, options={}) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    const detail = data.detail;
    throw new Error(Array.isArray(detail) ? detail.map(d => `${d.loc.slice(1).join(' / ')}：${d.msg}`).join('；') : detail || '请求失败，请重试');
  }
  return data;
}
const jsonRequest = (method, value) => ({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
const handle = fn => async (...args) => { try { await fn(...args); } catch (error) {notice(error.message,true);} };
for (const id of ['settings-nav','settings-top']) $(id).onclick=()=> $('settings').showModal();
$('voice-settings').onclick=()=>{$('settings').showModal();$('tts-voice').focus();};
$('settings-done').onclick=()=>{$('settings').close();notice('模型设置已用于当前页面。密钥不会保存在浏览器中。');};
$('workspace-nav').onclick=()=>window.scrollTo({top:0,behavior:'smooth'});
async function loadLibrary() {
  const items = await api('/api/projects');
  $('library-count').textContent=items.length;
  $('library').innerHTML=items.length?items.map(item=>`<button data-project="${item.id}" class="${item.id===project?.id?'selected':''}" title="${esc(item.name)}">▤　${esc(item.name)}</button>`).join(''):'<p class="muted">上传第一本教材，开始备课。</p>';
  $('library').querySelectorAll('[data-project]').forEach(button=>button.onclick=handle(()=>openProject(button.dataset.project)));
}
async function openProject(id) {
  clearTimeout(parseTimer);
  clearTimeout(pollTimer); currentJob=null; generating=false;
  project=await api(`/api/projects/${id}`);units=project.units;
  splitLabels();
  $('document-info').hidden=false;
  $('document-summary').textContent=`${project.name}　·　${project.page_count} 页　·　识别到 ${project.chapters.length} 个章节`;
  $('warnings').innerHTML=project.warnings.map(w=>`<p class="warning">${esc(w)}</p>`).join('');
  if(project.chapters.length && project.chapters[0].start>1) $('warnings').innerHTML+=`<p class="hint">按章节拆分从 PDF 第 ${project.chapters[0].start} 页开始；封面、前言等可通过页码范围补入。</p>`;
  $('split-button').disabled=false;$('add-unit').hidden=false;
  $('upload-label').textContent='替换或导入另一本教材';
  $('results-section').hidden=true;
  renderUnits(); await loadLibrary(); refreshHistory();
  if(project.jobs.length) await selectJob(project.jobs.at(-1));
  showParseState();
}
function showParseState(){
  const state=project?.parse;
  parseBusy=state&&['queued','running'].includes(state.status);
  $('parse-state').hidden=!state;
  $('parse-state').textContent=(state?.message||'')+(state?.log?'\n'+state.log:'');
  $('reparse').disabled=Boolean(parseBusy||generating);
  $('split-button').disabled=Boolean(parseBusy);
  updateEstimate();
  if(parseBusy)parseTimer=setTimeout(pollParse,3000);
}
async function pollParse(){
  const id=project.id;
  try{
    const latest=await api(`/api/projects/${id}`);
    if(project.id!==id)return;
    project.parse=latest.parse;
    if(['queued','running'].includes(latest.parse?.status)){showParseState();return;}
    await openProject(id);
    notice(latest.parse?.message||'解析结束',latest.parse?.status!=='completed');
  }catch(error){notice(error.message,true);parseTimer=setTimeout(pollParse,6000);}
}
$('reparse').onclick=handle(async()=>{project.parse=await api(`/api/projects/${project.id}/parse`,{method:'POST'});clearTimeout(parseTimer);showParseState();});
async function upload(file) {
  if(!file)return;
  if(!file.name.toLowerCase().endsWith('.pdf'))throw new Error('请选择 PDF 文件');
  if(file.size>150*1024*1024)throw new Error('PDF 不能超过 150 MB');
  $('pdf').disabled=true;notice('正在导入教材、提取文字并识别目录…');
  try {const data=new FormData();data.append('file',file);data.append('parser',$('parser').value);const result=await api('/api/projects',{method:'POST',body:data});await openProject(result.id);notice(parseBusy?'教材已上传，MinerU 正在后台解析。':'教材已导入，请检查目录并生成课次划分。');}
  finally {$('pdf').disabled=false;$('pdf').value='';}
}
$('pdf').onchange=handle(event=>upload(event.target.files[0]));
$('dropzone').ondragover=event=>{event.preventDefault();$('dropzone').classList.add('drag');};
$('dropzone').ondragleave=()=>$('dropzone').classList.remove('drag');
$('dropzone').ondrop=handle(async event=>{event.preventDefault();$('dropzone').classList.remove('drag');await upload(event.dataTransfer.files[0]);});
function splitLabels(){
 const mode=$('split-mode').value,size=Number($('split-size').value);
 const labels={chapters:['每节课合并几章','章 / 课'],pages:['每节课包含教材页数','页 / 课'],count:['总共生成几节课','课']}[mode];
 $('split-label').textContent=labels[0];$('split-unit').textContent=labels[1];
 if(!project){$('split-hint').textContent='选择教材后显示实际输出数量。';return;}
 if(!Number.isInteger(size)||size<1){$('split-hint').textContent='请输入大于 0 的整数。';return;}
 if(mode==='chapters'&&!project.chapters.length){$('split-hint').textContent='当前未识别到章节，请使用按页数或总课数拆分。';return;}
 if(mode==='count'&&size>project.page_count){$('split-hint').textContent='总课数不能超过 PDF 页数。';return;}
 const total=mode==='chapters'?Math.ceil(project.chapters.length/size):mode==='pages'?Math.ceil(project.page_count/size):size;
 const prefix=mode==='chapters'?`本书 ${project.chapters.length} 章，每课合并 ${size} 章`:mode==='pages'?`本书 ${project.page_count} 页，每课 ${size} 页`:`将 ${project.page_count} 页平均分为 ${size} 课`;
 $('split-hint').textContent=`${prefix} → ${total} 节课、${total} 份 PPT${$('video').checked?`、${total} 个视频`:''}。${mode==='chapters'&&size>1?'想每章单独做一课，请填 1。':''}`;
}
$('split-mode').onchange=splitLabels;
$('split-size').oninput=splitLabels;
function defaults(){return {slide_count:Number($('default-slides').value),minutes:Number($('default-minutes').value)};}
$('split-button').onclick=handle(async()=>{
  if(!project)return;
  const next=await api(`/api/projects/${project.id}/split`,jsonRequest('POST',{mode:$('split-mode').value,size:Number($('split-size').value)}));
  units=next.map(u=>({...u,...defaults()}));await persistUnits();renderUnits();notice(`已编排 ${units.length} 节课。可逐课修改页码、规格和教学要求。`);
});
async function persistUnits(){if(project&&units.length)await api(`/api/projects/${project.id}/units`,jsonRequest('PUT',units));}
$('apply-defaults').onclick=handle(async()=>{units=units.map(u=>({...u,...defaults()}));await persistUnits();renderUnits();});
$('add-unit').onclick=handle(async()=>{units.push({title:`第 ${units.length+1} 课`,start:1,end:project.page_count,...defaults(),instructions:''});await persistUnits();renderUnits();});
function updateEstimate(){
  const stage=currentJob?2:units.length?1:0;
  document.querySelectorAll('.steps>div').forEach((element,index)=>element.classList.toggle('current',index===stage));
  $('unit-count').textContent=`${units.length} 节课`;
  $('generate').disabled=!units.length||generating||parseBusy;
  const minutes=units.reduce((sum,u)=>sum+u.minutes,0);
  $('estimate').textContent=units.length?`${units.length} 份 PPT${$('video').checked?` ＋ ${units.length} 个视频`:''} · ${units.some(u=>!u.minutes)?'部分课程时长自适应':`目标总时长 ${minutes} 分钟`} · 可单课重新生成`:'先完成课次编排，即可开始生成。';
}
$('video').onchange=()=>{updateEstimate();splitLabels();$('subtitles').disabled=!$('video').checked;};
function renderUnits(){
  updateEstimate();if(!units.length)return;
  $('units').innerHTML=units.map((u,i)=>`<article class="unit" data-index="${i}"><div class="unit-header"><span class="unit-number">${String(i+1).padStart(2,'0')}</span><input class="unit-title" data-field="title" aria-label="第 ${i+1} 课标题" value="${esc(u.title)}"><div class="unit-actions"><button class="text-button" data-action="preview">原文</button><button class="text-button" data-action="generate" ${generating?'disabled':''}>生成本课</button><button class="text-button danger" data-action="remove" aria-label="删除第 ${i+1} 课">移除</button></div></div><div class="unit-fields">${[['start','PDF 起始页',1,project.page_count],['end','PDF 结束页',1,project.page_count],['slide_count','PPT 页数 · 0 自动',0,80],['minutes','分钟 · 0 自动',0,120]].map(([key,label,min,max])=>`<label>${label}<input type="number" data-field="${key}" min="${min}" max="${max}" value="${u[key]}"></label>`).join('')}</div><details ${u.instructions?'open':''}><summary>教学要求与调整</summary><textarea data-field="instructions" rows="3" maxlength="4000" placeholder="例如：增加案例分析，适合零基础学生；重点讲解第二节，减少历史背景。">${esc(u.instructions)}</textarea></details></article>`).join('');
  $('units').querySelectorAll('.unit').forEach(row=>{
    const index=Number(row.dataset.index);
    row.querySelectorAll('[data-field]').forEach(input=>input.onchange=handle(async()=>{units[index][input.dataset.field]=input.type==='number'?Number(input.value):input.value;updateEstimate();await persistUnits();}));
    row.querySelector('[data-action="remove"]').onclick=handle(async()=>{if(units.length===1)throw new Error('请至少保留一节课');units.splice(index,1);await persistUnits();renderUnits();});
    row.querySelector('[data-action="generate"]').onclick=handle(()=>generate([units[index]]));
    row.querySelector('[data-action="preview"]').onclick=handle(async()=>{const data=await api(`/api/projects/${project.id}/page/${units[index].start}`);$('page-text').textContent=`PDF 第 ${units[index].start} 页\n\n${data.text||'此页没有可提取文字，请先 OCR。'}`;$('page-preview').showModal();});
  });
}
function provider(prefix){const value={protocol:$(prefix+'-protocol').value,base_url:$(prefix+'-url').value.trim(),model:$(prefix+'-model').value.trim(),api_key:$(prefix+'-key').value.trim()};if(prefix==='tts'){value.voice=$('tts-voice').value==='custom'?$('tts-custom-voice').value.trim():$('tts-voice').value;value.prompt=$('tts-prompt').value;}return value;}
async function generate(selected){
  if(!creationReady)throw new Error('当前服务仍使用旧版本，请等待已有任务完成后重启程序，启用新的模板、音色与字幕功能。');
  if(parseBusy)throw new Error('请等待 MinerU 解析完成');
  if(generating)throw new Error('当前教材有任务正在运行');
  await persistUnits();generating=true;renderUnits();
  try {
    const job=await api(`/api/projects/${project.id}/generate`,jsonRequest('POST',{units:selected,llm:provider('llm'),tts:provider('tts'),video:$('video').checked,draft:$('draft').checked,template:document.querySelector('[name="ppt-template"]:checked')?.value||'academic',subtitles:$('subtitles').checked,use_figures:$('use-figures').checked,teaching_style:$('teaching-style').value}));
    project.jobs.push(job.id);refreshHistory();await selectJob(job.id);notice('任务已开始。可以继续查看教材，生成记录会自动更新。');$('results-section').scrollIntoView({behavior:'smooth',block:'start'});
  } catch(error){generating=false;renderUnits();throw error;}
}
$('generate').onclick=handle(()=>generate(units));
function refreshHistory(){ $('job-history').innerHTML=project.jobs.slice().reverse().map((id,i)=>`<option value="${id}">第 ${project.jobs.length-i} 次生成 · ${id.slice(0,6)}</option>`).join(''); }
$('job-history').onchange=handle(()=>selectJob($('job-history').value));
async function selectJob(id){clearTimeout(pollTimer);currentJob=id;$('job-history').value=id;await pollJob();}
async function pollJob(){
  const pid=project.id,jid=currentJob;
  try{
    const job=await api(`/api/projects/${pid}/jobs/${jid}`);
    if(project.id!==pid||currentJob!==jid)return;
    const running=['running','queued'].includes(job.status);
    // Viewing old jobs must not unlock controls while the newest job is running.
    if(jid===project.jobs.at(-1)){generating=running;updateEstimate();$('units').querySelectorAll('[data-action="generate"]').forEach(b=>b.disabled=running);}
    $('results-section').hidden=false;$('job-message').textContent=`${job.done}/${job.total} 课 · ${job.message}`;
    $('progress').max=job.total;$('progress').value=job.done;$('cancel-job').hidden=!running;
    const signature=JSON.stringify(job.results);
    if($('results').dataset.signature!==signature){$('results').dataset.signature=signature;$('results').innerHTML=job.results.map(result=>`<article class="result"><img src="${esc(result.preview)}" alt="${esc(result.title)}课件预览" loading="lazy"><div><h3>${esc(result.title)} ${result.draft?'<span class="tag">本地草稿</span>':''}</h3><p>${result.slides} 页 PPT${result.seconds?` · 实际 ${(result.seconds/60).toFixed(1)} 分钟`:''}${result.target_minutes?` · 目标 ${result.target_minutes} 分钟`:''}</p>${result.warning?`<p class="warning">${esc(result.warning)}</p>`:''}<div class="result-links"><a href="${esc(result.pptx)}">下载 PPTX ↓</a><a href="${esc(result.script)}">讲稿 ↓</a><a href="${esc(result.plan)}">课程结构 ↓</a>${result.video?`<a href="${esc(result.video)}" download>下载 MP4 ↓</a>`:''}${result.subtitles?`<a href="${esc(result.subtitles)}" download>字幕 SRT ↓</a>`:''}</div>${result.video?`<details><summary class="text-button">播放视频</summary><video src="${esc(result.video)}" controls preload="none"></video></details>`:''}</div></article>`).join('');}
    $('download-all').hidden=!job.archive;if(job.archive)$('download-all').href=job.archive;
    if(['failed','interrupted'].includes(job.status))notice(job.message,true);
    if(running)pollTimer=setTimeout(pollJob,2500);
  }catch(error){notice(error.message,true);pollTimer=setTimeout(pollJob,6000);}
}
$('cancel-job').onclick=handle(async()=>{const result=await api(`/api/projects/${project.id}/jobs/${currentJob}/cancel`,{method:'POST'});notice(result.message);});
handle(async()=>{await loadCreationOptions();const config=await api('/api/config');$('llm-url').value=config.llm_url;$('llm-model').value=config.llm_model;$('llm-protocol').value=config.llm_protocol;if(config.tts_url)$('tts-url').value=config.tts_url;if(config.tts_model)$('tts-model').value=config.tts_model;if(config.llm_key_saved)$('llm-key').placeholder='已配置本机密钥，留空即可';if(config.tts_key_saved)$('tts-key').placeholder='已配置本机密钥，留空即可';await loadLibrary();})();

async function loadCreationOptions(){
 const response=await fetch('/api/creation-options');
 if(response.status===404){creationReady=false;creationOptions=await api('/static/creation-options.json');notice('新版界面已就绪。当前服务仍在完成旧任务，可以继续查看及下载；待任务完成后重启程序，启用模板、音色与字幕。');}
 else {if(!response.ok)throw new Error('无法读取课件与音色选项');creationOptions=await response.json();}
 $('template-gallery').innerHTML=creationOptions.templates.map((t,i)=>`<label class="template-option"><img src="/static/templates/${t.id}/slide-01.png" alt="${esc(t.name)}封面样式"><span class="template-caption"><input type="radio" name="ppt-template" value="${t.id}" ${i===0?'checked':''}><strong>${esc(t.name)}</strong><small>${esc(t.description)}</small><button type="button" class="text-button template-preview-link" data-template="${t.id}">查看内页预览</button></span></label>`).join('');
 $('template-gallery').querySelectorAll('[data-template]').forEach(b=>b.onclick=event=>{event.preventDefault();const id=b.dataset.template;const t=creationOptions.templates.find(v=>v.id===id);$('template-preview-title').textContent=t.name+' · 封面与内页';$('template-preview-images').innerHTML=[1,2,3,4].map(n=>`<img src="/static/templates/${id}/slide-0${n}.png" alt="${esc(t.name)}第 ${n} 种页面布局">`).join('');$('template-preview').showModal();});
 refreshVoices();splitLabels();
}
function refreshVoices(){
 const options=creationOptions.voices[$('tts-protocol').value]||[];
 $('tts-voice').innerHTML=options.map(v=>`<option value="${esc(v.id)}">${esc(v.name)}</option>`).join('')+'<option value="custom">自定义音色 ID</option>';
 $('custom-voice-label').hidden=true;
}
$('tts-voice').onchange=()=>{$('custom-voice-label').hidden=$('tts-voice').value!=='custom';};
$('tts-protocol').onchange=()=>{
 const mimo=$('tts-protocol').value==='mimo';
 if(['https://api.xiaomimimo.com/v1','https://api.openai.com/v1'].includes($('tts-url').value))$('tts-url').value=mimo?'https://api.xiaomimimo.com/v1':'https://api.openai.com/v1';
 if(['mimo-v2.5-tts','gpt-4o-mini-tts'].includes($('tts-model').value))$('tts-model').value=mimo?'mimo-v2.5-tts':'gpt-4o-mini-tts';
 $('tts-key').value='';$('tts-key').placeholder='输入对应服务的 API Key';refreshVoices();
};
$('voice-style').onchange=()=>{$('tts-prompt').value={natural:'用自然清晰的普通话连续讲解，语速适中，突出因果关系，不要在每段重新问候。',calm:'用沉稳清晰的普通话连续讲解，关键定义稍作停顿，语速平稳，不要在每段重新问候。',engaging:'用生动自然的普通话连续讲解，问题处有轻微语调变化，分析时清楚有力，不要夸张表演或反复问候。'}[$('voice-style').value];};
$('voice-preview-button').onclick=async()=>{
 $('voice-preview-button').disabled=true;$('voice-status').textContent='正在合成试听…';
 try{
  const response=await fetch('/api/voice-preview',jsonRequest('POST',provider('tts')));
  if(!response.ok){const data=await response.json();throw new Error(typeof data.detail==='string'?data.detail:'请检查音色与接口参数');}
  if(voiceBlob)URL.revokeObjectURL(voiceBlob);voiceBlob=URL.createObjectURL(await response.blob());
  $('voice-audio').src=voiceBlob;$('voice-audio').hidden=false;$('voice-status').textContent='试听已生成；可修改音色或表达风格后再次试听。';
  await $('voice-audio').play().catch(()=>{});
 }catch(error){$('voice-status').textContent=error.message;}finally{$('voice-preview-button').disabled=false;}
};
