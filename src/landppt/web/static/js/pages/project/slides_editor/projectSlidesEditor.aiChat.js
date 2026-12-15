function setAIAssistantMessageText(messageDiv, content) {
    return window.projectSlidesEditorPretext.setAssistantMessageText(messageDiv, content);
}

function refreshAIAssistantMessageLayout(messageDiv) {
    return window.projectSlidesEditorPretext.refreshAssistantMessageLayout(messageDiv);
}

function destroyAIAssistantMessageRender(messageDiv) {
    window.projectSlidesEditorPretext.destroyAssistantMessageRender(messageDiv);
}

function getAIChatSessionId(slideIndex = currentSlideIndex) {
    if (!aiChatSessionIds[slideIndex]) {
        aiChatSessionIds[slideIndex] = newLandPPTConversationId();
    }
    return aiChatSessionIds[slideIndex];
}

function addAIMessage(content, type = 'assistant', messageId = null) {
    const messagesContainer = document.getElementById('aiChatMessages');
    // The chat on screen belongs to the current page until the first slide switch.
    if (aiChatDomKey === null) aiChatDomKey = aiChatSlideKey();

    function attachRegenerateButton(messageDiv) {
        if (!messageDiv) return;
        if (!messageDiv.classList.contains('assistant')) return;
        if (messageDiv.classList.contains('system')) return;
        if (messageDiv.classList.contains('ai-waiting')) return;
        if (!messageDiv.id) return;
        if (messageDiv.querySelector('.ai-answer-regenerate-btn')) return;

        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'ai-answer-regenerate-btn';
        btn.title = '重新回答';
        btn.innerHTML = '<i class="fas fa-sync-alt"></i>';
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            regenerateAIAnswerForMessage(messageDiv.id);
        });
        messageDiv.appendChild(btn);
    }

    // 如果提供了messageId，尝试找到现有消息并更新
    if (messageId) {
        const existingMessage = document.getElementById(messageId);
        if (existingMessage) {
            if (type === 'user') {
                existingMessage.textContent = content;
            } else {
                setAIAssistantMessageText(existingMessage, content);
                attachRegenerateButton(existingMessage);
            }
            messagesContainer.scrollTop = messagesContainer.scrollHeight;

            // 尝试同步更新对话历史（用于流式消息的最终落库/覆盖）
            updateAIChatHistoryMessage(messageId, content);
            return existingMessage;
        }
    }

    // 创建新消息
    const messageDiv = document.createElement('div');
    messageDiv.className = `ai-message ${type}`;
    if (!messageId && type !== 'user') {
        messageId = 'ai-message-' + Date.now() + '-' + Math.random().toString(16).slice(2);
    }
    if (messageId) messageDiv.id = messageId;
    if (type === 'assistant') {
        messageDiv.dataset.complete = (content && String(content).trim()) ? 'true' : 'false';
    }

    if (type === 'user') {
        messageDiv.textContent = content;
    } else {
        setAIAssistantMessageText(messageDiv, content);
        attachRegenerateButton(messageDiv);
    }

    messagesContainer.appendChild(messageDiv);
    if (type !== 'user') {
        refreshAIAssistantMessageLayout(messageDiv);
    }
    messagesContainer.scrollTop = messagesContainer.scrollHeight;

    // 保存到聊天历史（按幻灯片索引存储）
    if (currentSlideIndex >= 0) {
        if (!aiChatHistory[currentSlideIndex]) {
            aiChatHistory[currentSlideIndex] = [];
        }
        // 将type转换为role格式，以便后端AI能正确理解
        const role = type === 'user' ? 'user' : 'assistant';
        aiChatHistory[currentSlideIndex].push({
            role: role,
            content: content,
            timestamp: Date.now(),
            messageId: messageId
        });
    }

    return messageDiv;
}

function updateAIChatHistoryMessage(messageId, newContent) {
    if (!messageId) return;
    if (currentSlideIndex < 0) return;
    if (!aiChatHistory[currentSlideIndex]) return;

    // 从后往前找，避免同一时间戳生成的ID碰撞（理论上不会）
    for (let i = aiChatHistory[currentSlideIndex].length - 1; i >= 0; i--) {
        const msg = aiChatHistory[currentSlideIndex][i];
        if (msg && msg.messageId === messageId) {
            msg.content = newContent;
            return;
        }
    }
}

// 添加等待响应动画
function addWaitingAnimation() {
    const messagesContainer = document.getElementById('aiChatMessages');
    const waitingDiv = document.createElement('div');
    waitingDiv.className = 'ai-message assistant ai-waiting';
    waitingDiv.id = 'ai-waiting-animation';
    waitingDiv.innerHTML = `
        <div class="ai-typing-indicator">
            <span></span>
            <span></span>
            <span></span>
        </div>
        <span style="margin-left: 10px;">AI正在思考中...</span>
    `;

    messagesContainer.appendChild(waitingDiv);
    messagesContainer.scrollTop = messagesContainer.scrollHeight;

    return waitingDiv;
}

// 移除等待动画
function removeWaitingAnimation() {
    document.querySelectorAll('#ai-waiting-animation, .ai-message.ai-waiting').forEach(el => el.remove());
}

function clearAIMessages() {
    const messagesContainer = document.getElementById('aiChatMessages');
    messagesContainer.querySelectorAll('.ai-message.assistant').forEach(destroyAIAssistantMessageRender);
    // 保留系统欢迎消息
    const systemMessage = messagesContainer.querySelector('.ai-message.system');
    messagesContainer.innerHTML = '';
    if (systemMessage) {
        messagesContainer.appendChild(systemMessage);
    }
    // 清除当前幻灯片的对话历史
    if (currentSlideIndex >= 0) {
        aiChatHistory[currentSlideIndex] = [];
        aiChatSessionIds[currentSlideIndex] = newLandPPTConversationId();
    }
}

// 每页的对话（已渲染的消息、工具调用、按钮）按页保存，切页时收起、切回时恢复。
const aiChatContextBySlide = new Map();
let aiChatDomKey = null;

function aiChatSlideKey(index = currentSlideIndex) {
    const slide = slidesData && slidesData[index];
    return slide && slide.slide_id ? `id:${slide.slide_id}` : `index:${index}`;
}

const editorChats = new Map();
let visibleChat = null;
let editorScope = 'slide';
let editorSelectedPages = [];
const editorQueue = [];

// Keep unsent files in memory with the page and conversation that received them.
// Async readers retain this object even when the visible page changes.
function emptyComposer() {
    return { text: '', references: [], images: [], attaching: false, uploading: false };
}

function rememberComposer(bucket) {
    if (bucket !== visibleChat) return;
    const box = document.getElementById('aiInputBox');
    if (box) bucket.composer.text = box.value;
}

function showComposer(bucket) {
    if (bucket !== visibleChat) return;
    const box = document.getElementById('aiInputBox');
    if (box && box.value !== bucket.composer.text) {
        box.value = bucket.composer.text;
        box.dispatchEvent(new Event('input', {bubbles: true}));
    }
    window.uploadedImages = uploadedImages = bucket.composer.images;
    if (typeof renderUploadedImages === 'function') renderUploadedImages();
    if (typeof showUploadProgress === 'function') showUploadProgress(bucket.composer.uploading);
}

function notifyChatControls() {
    const composer = visibleChat?.composer;
    window.dispatchEvent(new CustomEvent('landppt:editor-conversation', {detail: {
        active: visibleChat?.active, sessions: visibleChat?.sessions || [],
        queued: editorQueue.length, pending: !!composer?.attaching,
        references: (composer?.references || []).map(({name, truncated}) => ({name, truncated})),
    }}));
}

async function chatAPI(path, body, signal) {
    const url = '/api/ai/slide-edit-agent/' + encodeURIComponent(window.landpptEditorConfig.projectId) + path;
    const response = await fetch(url, body === undefined ? {cache: 'no-store', signal} :
        {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const result = await response.json().catch(() => null);
    if (!response.ok || !result) {
        const error = new Error(typeof result?.detail === 'string' ? result.detail : '会话服务暂时不可用，请重试');
        error.status = response.ok ? 0 : response.status;
        throw error;
    }
    return result;
}

function chatTarget(bucket) {
    return bucket === visibleChat ? document.getElementById('aiChatMessages') : bucket.parked;
}

function chatLine(bucket, role, content, attachments = []) {
    const line = chatElement('div', 'ai-message ' + role, content);
    line.id = 'editor-msg-' + newLandPPTConversationId();
    line.dataset.complete = 'true';
    if (attachments.length) line.append(chatElement('span', 'editor-sent-files', attachments.join(' · ')));
    const target = chatTarget(bucket);
    target.append(line);
    if (target === document.getElementById('aiChatMessages')) target.scrollTop = target.scrollHeight;
    return line;
}

function resetBucket(bucket) {
    const target = chatTarget(bucket);
    [...target.children].filter(node => !node.classList.contains('system')).forEach(node => node.remove());
    bucket.history.length = 0;
}

async function loadChat(bucket, { create = false, id, replace = false } = {}) {
    const params = new URLSearchParams({scope: bucket.scope, index: String(bucket.index)});
    if (id) params.set('session_id', id);
    const result = create ? await chatAPI('/sessions', {scope: bucket.scope, index: bucket.index}) :
        await chatAPI('/sessions?' + params);
    if (!Array.isArray(result.sessions)) {
        if (create) throw new Error('会话未能创建，请检查服务状态');
        return;
    }
    if (replace) {
        rememberComposer(bucket);
        resetBucket(bucket);
        if (bucket.active) bucket.composers.set(bucket.active, bucket.composer);
        bucket.composer = bucket.composers.get(result.active) || emptyComposer();
        showComposer(bucket);
    }
    bucket.active = result.active;
    bucket.sessions = result.sessions;
    if (bucket.scope === 'slide' && bucket.active) aiChatSessionIds[bucket.index] = bucket.active;
    for (const item of result.messages || []) {
        const content = item.role === 'assistant' ? cleanAgentSummary(item.content) : item.content;
        const line = chatLine(bucket, item.role, content, item.attachments);
        bucket.history.push({role: item.role, content, messageId: line.id});
    }
    notifyChatControls();
    if (bucket.scope !== 'slide' && result.active && !create) {
        const context = await chatAPI('/deck?session_id=' + encodeURIComponent(result.active));
        if (bucket.active !== result.active) return;
        for (const job of [context.undo, context.batch]) {
            if (job && !job.rolled_back) renderDeckJob(job, bucket, chatLine(bucket, 'assistant', ''), {});
        }
    }
}

function showEditorConversation(scope = editorScope, index = currentSlideIndex, selection = editorSelectedPages) {
    document.getElementById('aiVisionToggleBtn')?.remove();
    editorScope = scope;
    editorSelectedPages = selection;
    const target = document.getElementById('aiChatMessages');
    if (!target || index < 0 || !slidesData[index]) return;
    const key = scope === 'slide' ? aiChatSlideKey(index) : scope;
    if (visibleChat?.key === key && !visibleChat.detached) {
        visibleChat.index = index;
        if (scope === 'slide') aiChatHistory[index] = visibleChat.history;
        notifyChatControls();
        return;
    }
    if (visibleChat) {
        rememberComposer(visibleChat);
        [...target.children].filter(node => !node.classList.contains('system')).forEach(node => visibleChat.parked.append(node));
    }
    let bucket = editorChats.get(key);
    if (!bucket) {
        bucket = {scope, key, index, sessions: [], active: null, parked: document.createDocumentFragment(),
            history: [], running: 0, composer: emptyComposer(), composers: new Map()};
        editorChats.set(key, bucket);
    }
    visibleChat = bucket;
    showComposer(bucket);
    bucket.index = index;
    aiChatDomKey = key;
    if (scope === 'slide') aiChatHistory[index] = bucket.history;
    target.append(bucket.parked);
    refreshVisibleBatches();
    const hint = target.querySelector('.system');
    if (hint) hint.hidden = scope !== 'slide';
    if (!bucket.loaded) {
        if (scope !== 'slide') {
            const help = scope === 'all' ? '可直接输入“新增一页 课程总结”“删除第 2 页”“将第 3 页移到第 1 页”，也可以检查整套课件。' :
                '先选中页面，再输入要统一调整的文案、字体或布局。';
            chatLine(bucket, 'assistant', help);
        }
        bucket.loaded = loadChat(bucket).catch(() => { bucket.loadFailed = true; });
    }
    target.scrollTop = target.scrollHeight;
    publishAgentContext(aiChatContextBySlide.get(key) || null, false);
    if (scope === 'slide') reshowPendingAgentPreview(index);
    notifyChatControls();
}

function clearAIMessagesForSlideSwitch() {
    showEditorConversation(editorScope, currentSlideIndex);
}

async function switchChatSession(id) {
    const bucket = visibleChat;
    if (!bucket || bucket.active === id && id) return;
    if (bucket.running || bucket.switching) return showNotification('本会话仍有任务，请等待完成后再切换', 'info');
    if (bucket.scope === 'slide' && hasPendingAgentProposal(bucket.index)) {
        return showNotification('请先保留或撤销当前草稿，再切换会话', 'info');
    }
    bucket.switching = true;
    try {
        await bucket.loaded;
        await loadChat(bucket, {create: !id, id, replace: true});
        if (visibleChat === bucket) publishAgentContext(null);
    } catch (error) {
        showNotification(error.message, 'warning');
    } finally {
        bucket.switching = false;
    }
}

async function attachEditorFiles(files) {
    const composer = visibleChat?.composer;
    if (!composer || composer.attaching) return;
    if (files.length + composer.references.length > 4) return showNotification('最多挂载 4 份参考资料', 'info');
    composer.attaching = true;
    notifyChatControls();
    try {
        for (const file of files) {
            if (file.size > 8 * 1024 * 1024) throw new Error('单份参考资料不能超过 8 MB');
            const data = new FormData();
            data.append('file', file);
            const response = await fetch('/api/ai/slide-edit-agent/references', {method: 'POST', body: data});
            const parsed = await response.json();
            if (!response.ok || !parsed.text) throw new Error(parsed.detail || '未提取到可用文字');
            composer.references.push(parsed);
        }
    } catch (error) {
        showNotification(error.message, 'error');
    } finally {
        composer.attaching = false;
        notifyChatControls();
    }
}

window.landpptEditorChat = {
    show: showEditorConversation, switchSession: switchChatSession, attach: attachEditorFiles,
    detach(index) { visibleChat?.composer.references.splice(index, 1); notifyChatControls(); },
    review() { sendAIMessage({ messageOverride: editorScope === 'all' ? '审查全部页面问题' : '检查所选页面问题', action: 'review' }); }
};
window.dispatchEvent(new Event('landppt:editor-chat-ready'));

async function sendAIMessage(options = {}) {
    const box = document.getElementById('aiInputBox');
    const message = (options.messageOverride ?? box.value).trim();
    if (!message || !validateCurrentSlideIndex()) return;
    if (!visibleChat) showEditorConversation();
    const bucket = options.bucket || visibleChat;
    if (!bucket || bucket.switching) return showNotification('请等待会话加载', 'info');
    const composer = bucket.composer;
    if (composer.attaching || composer.uploading) return showNotification('请等待附件处理完成', 'info');
    const indices = options.indices || [...editorSelectedPages];
    if (bucket.scope === 'selected' && !indices.length) return showNotification('请先选择页面', 'warning');
    if (options.messageOverride === undefined) {
        composer.text = '';
        box.value = '';
        box.dispatchEvent(new Event('input', {bubbles: true}));
    }
    bucket.running++;
    const images = getAllUploadedImages(composer.images);
    const turn = {bucket, index: bucket.index, message, indices, action: options.action, issues: options.issues,
        pageOrder: bucket.scope === 'slide' ? [] : slidesData.map((_, i) => aiChatSlideKey(i)),
        reviewId: options.reviewId,
        images, references: [...composer.references], history: options.chatHistoryOverride,
        files: [...images, ...composer.references].map(item => item.name)};
    // Resolve the initial history before appending local turns. Later inputs remain editable.
    await bucket.loaded;
    if (options.appendUserMessage !== false) {
        const node = chatLine(bucket, 'user', message, turn.files);
        bucket.history.push({role: 'user', content: message, messageId: node.id});
    }
    turn.reply = chatLine(bucket, 'assistant', isAISending ? '已排队，将接续上一条指令' : '准备页面…');
    turn.reply.dataset.complete = 'false';
    return new Promise(resolve => {
        editorQueue.push({...turn, resolve});
        notifyChatControls();
        drainEditorQueue();
    });
}

async function drainEditorQueue() {
    if (isAISending || !editorQueue.length) return;
    isAISending = true;
    while (editorQueue.length) {
        const turn = editorQueue.shift();
        const {bucket, reply} = turn;
        notifyChatControls();
        try {
            if (bucket.detached) throw new Error('页面已删除，本轮未执行');
            if (bucket.scope === 'slide') turn.index = bucket.index;
            if (bucket.loadFailed) {
                await loadChat(bucket);
                bucket.loadFailed = false;
            }
            if (!bucket.active) await loadChat(bucket, {create: true});
            if (!bucket.active) throw new Error('会话暂时不可用，请重试');
            const session = bucket.sessions.find(row => row.id === bucket.active);
            if (session?.title === '新会话') session.title = turn.message.slice(0, 36);
            if (bucket.scope === 'slide') await executeSlideTurn(turn);
            else await executeDeckTurn(turn);
        } catch (error) {
            reply.textContent = cleanAgentSummary(error.message, '本轮编辑未完成，请稍后重试');
            reply.classList.add('editor-chat-error');
        } finally {
            bucket.running--;
            reply.dataset.complete = 'true';
            if (bucket === visibleChat) {
                const target = chatTarget(bucket);
                target.scrollTop = target.scrollHeight;
            }
            turn.resolve();
            notifyChatControls();
        }
    }
    isAISending = false;
}

// 验证当前幻灯片索引的有效性
function validateCurrentSlideIndex(functionName = 'unknown') {
    const isValid = currentSlideIndex >= 0 && currentSlideIndex < (slidesData ? slidesData.length : 0);

    if (!isValid) {
        return false;
    }

    return true;
}

// 清除AI对话上下文
async function clearAIContext() {
    if (await Notify.confirm('开始新会话？原有记录仍可从历史会话中打开。')) await switchChatSession();
}

// 显示当前幻灯片大纲
function showSlideOutline() {
    if (currentSlideIndex < 0 || currentSlideIndex >= slidesData.length) {
        showNotification('请先选择一个幻灯片', 'warning');
        return;
    }

    const currentSlide = slidesData[currentSlideIndex];
    let outlineContent = '';

    // 尝试从项目大纲中获取当前页的信息
    if (projectOutline && projectOutline.slides && projectOutline.slides[currentSlideIndex]) {
        const slideOutline = projectOutline.slides[currentSlideIndex];
        outlineContent = `
            <div class="outline-field">
                <label class="outline-field__label" for="slideTitle">标题：</label>
                <input type="text" id="slideTitle" class="outline-field__input" value="${(slideOutline.title || currentSlide.title || '').replace(/"/g, '&quot;')}">
            </div>
            <div class="outline-field">
                <label class="outline-field__label" for="slideType">类型：</label>
                <select id="slideType" class="outline-field__select">
                    <option value="title" ${(slideOutline.slide_type || slideOutline.type) === 'title' ? 'selected' : ''}>标题页</option>
                    <option value="content" ${(slideOutline.slide_type || slideOutline.type) === 'content' ? 'selected' : ''}>内容页</option>
                    <option value="conclusion" ${(slideOutline.slide_type || slideOutline.type) === 'conclusion' ? 'selected' : ''}>结论页</option>
                </select>
            </div>
            ${slideOutline.content_points ? `
                <div class="outline-field">
                    <label class="outline-field__label">要点：</label>
                    <div id="bulletPointsContainer" class="outline-bullets">
                        ${slideOutline.content_points.map((point, index) => `
                            <div class="bullet-point-item" data-index="${index}">
                                <span style="color: #666; margin-right: 8px; font-weight: bold; min-width: 20px;">•</span>
                                <div style="flex: 1; position: relative;">
                                    <div class="bullet-point-text" contenteditable="true" style="outline: none; min-height: 20px; line-height: 1.4; word-wrap: break-word;">${point}</div>
                                </div>
                            </div>
                        `).join('')}
                    </div>
                    <div class="outline-bullets__actions">
                        <button class="enhance-all-btn outline-modal-btn" onclick="enhanceAllBulletPoints()" title="AI增强所有要点">
                            <i class="fas fa-magic"></i><span>增强要点</span>
                        </button>
                        <button type="button" class="outline-modal-btn bullet-add-btn" onclick="addNewBulletPoint()" title="添加要点">
                            <i class="fas fa-plus"></i><span>添加要点</span>
                        </button>
                    </div>
                </div>
            ` : `
                <div class="outline-field">
                    <label class="outline-field__label">要点：</label>
                    <div id="bulletPointsContainer" class="outline-bullets">
                        <div class="outline-bullets__empty">
                            <i class="fas fa-list"></i>
                            <p>暂无要点，点击下方按钮添加</p>
                        </div>
                    </div>
                    <div class="outline-bullets__actions">
                        <button type="button" class="enhance-all-btn outline-modal-btn" onclick="enhanceAllBulletPoints()" title="AI增强所有要点">
                            <i class="fas fa-magic"></i><span>增强要点</span>
                        </button>
                        <button type="button" class="outline-modal-btn bullet-add-btn" onclick="addNewBulletPoint()" title="添加要点">
                            <i class="fas fa-plus"></i><span>添加要点</span>
                        </button>
                    </div>
                </div>
            `}
            <div class="outline-field">
                <label class="outline-field__label" for="slideDescription">描述：</label>
                <textarea id="slideDescription" class="outline-field__textarea" rows="4">${slideOutline.description || ''}</textarea>
            </div>
        `;
    } else {
        outlineContent = `
            <div class="outline-field">
                <label class="outline-field__label" for="slideTitle">标题：</label>
                <input type="text" id="slideTitle" class="outline-field__input" value="${(currentSlide.title || '').replace(/"/g, '&quot;')}">
            </div>
            <div class="outline-field">
                <label class="outline-field__label" for="slideType">类型：</label>
                <select id="slideType" class="outline-field__select">
                    <option value="title">标题页</option>
                    <option value="content" selected>内容页</option>
                    <option value="conclusion">结论页</option>
                </select>
            </div>
            <div class="outline-field">
                <label class="outline-field__label" for="slidePoints">要点：</label>
                <textarea id="slidePoints" class="outline-field__textarea" rows="6" placeholder="请输入要点，每行一个..."></textarea>
            </div>
            <div class="outline-field">
                <label class="outline-field__label" for="slideDescription">描述：</label>
                <textarea id="slideDescription" class="outline-field__textarea" rows="4" placeholder="请输入幻灯片描述..."></textarea>
            </div>
        `;
    }

    // 创建大纲编辑模态框
    const modal = document.createElement('div');
    modal.id = 'slideOutlineModal';
    modal.className = 'outline-modal';

    const content = document.createElement('div');
    content.className = 'outline-modal__content';

    // 头部：标题 + 关闭按钮
    const header = document.createElement('div');
    header.className = 'outline-modal__header';
    header.innerHTML = `
        <h5 class="outline-modal__title"><i class="fas fa-file-alt"></i> 第${currentSlideIndex + 1}页大纲编辑</h5>
    `;

    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'outline-modal__close';
    closeBtn.setAttribute('aria-label', '关闭');
    closeBtn.innerHTML = '<i class="fas fa-times"></i>';

    header.appendChild(closeBtn);

    // 内容区
    const body = document.createElement('div');
    body.className = 'outline-modal__body';
    body.innerHTML = outlineContent;

    // 底部按钮区
    const footer = document.createElement('div');
    footer.className = 'outline-modal__footer';
    footer.innerHTML = `
        <button onclick="aiOptimizeSingleSlideInSlidesEditor()" class="outline-modal-btn outline-modal-btn--solid">
            <i class="fas fa-robot"></i>
            <span>AI优化</span>
        </button>
        <div class="outline-modal__footer-group">
            <button onclick="saveSlideOutline()" class="outline-modal-btn outline-modal-btn--solid">
                <i class="fas fa-save"></i>
                <span>保存大纲</span>
            </button>
            <button onclick="regenerateFromOutline()" class="outline-modal-btn">
                <i class="fas fa-sync"></i>
                <span>根据大纲重新生成</span>
            </button>
        </div>
    `;

    closeBtn.addEventListener('click', () => {
        document.body.removeChild(modal);
    });

    modal.addEventListener('click', (e) => {
        if (e.target === modal) {
            document.body.removeChild(modal);
        }
    });

    content.appendChild(header);
    content.appendChild(body);
    content.appendChild(footer);
    modal.appendChild(content);
    document.body.appendChild(modal);
}

// 保存幻灯片大纲
async function saveSlideOutline() {
    const title = document.getElementById('slideTitle').value;
    const type = document.getElementById('slideType').value;
    const description = document.getElementById('slideDescription').value;

    // 从大纲编辑界面收集要点数据
    let points = [];
    const bulletPointsContainer = document.getElementById('bulletPointsContainer');
    if (bulletPointsContainer) {
        const bulletPointItems = bulletPointsContainer.querySelectorAll('.bullet-point-item');
        points = Array.from(bulletPointItems).map(item => {
            const textElement = item.querySelector('.bullet-point-text');
            return textElement ? textElement.textContent.trim() : '';
        }).filter(point => point); // 过滤空要点
    } else {
        // 回退到传统的textarea方式（如果没有新的要点容器）
        const pointsElement = document.getElementById('slidePoints');
        points = pointsElement ? pointsElement.value.split('\n').filter(p => p.trim()) : [];
    }

    // 更新本地数据
    if (!projectOutline) {
        projectOutline = { slides: [] };
    }
    if (!projectOutline.slides) {
        projectOutline.slides = [];
    }

    projectOutline.slides[currentSlideIndex] = {
        title: title,
        slide_type: type,
        type: type,
        description: description,
        content_points: points
    };

    // 更新幻灯片标题
    if (slidesData[currentSlideIndex]) {
        slidesData[currentSlideIndex].title = title;
        slidesData[currentSlideIndex].slide_type = type;
        slidesData[currentSlideIndex].content_type = type;
        slidesData[currentSlideIndex].description = description;
        slidesData[currentSlideIndex].content_points = points;
    }

    try {
        // 保存大纲到数据库
        const response = await fetch(`/projects/${window.landpptEditorConfig.projectId}/update-outline`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                outline_content: JSON.stringify(projectOutline, null, 2)
            })
        });

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }

        const data = await response.json();
        if (data.status === 'success') {
            if (typeof saveSingleSlideToServer === 'function' && slidesData[currentSlideIndex]?.html_content) {
                await saveSingleSlideToServer(
                    currentSlideIndex,
                    slidesData[currentSlideIndex].html_content,
                    { slideData: slidesData[currentSlideIndex], isUserEdited: true }
                );
            }
            showNotification('大纲已保存！', 'success');
        } else {
            throw new Error(data.message || data.error || '保存失败');
        }
    } catch (error) {
        showNotification('保存大纲失败：' + error.message, 'error');
        return; // 如果保存失败，不关闭模态框
    }

    // 关闭模态框
    const modal = document.getElementById('slideOutlineModal');
    if (modal) {
        document.body.removeChild(modal);
    }

    // 更新缩略图标题
    const thumbnails = document.querySelectorAll('.slide-thumbnail .slide-title');
    if (thumbnails[currentSlideIndex]) {
        thumbnails[currentSlideIndex].textContent = `${currentSlideIndex + 1}. ${title}`;
    }

    // 更新AI编辑助手右上角的大纲显示
    updateAIOutlineDisplay();
}

// 更新AI编辑助手右上角的大纲显示
function updateAIOutlineDisplay() {
    // 这里可以添加更新右上角大纲显示的逻辑
    // 目前大纲按钮点击时会显示最新的大纲信息
}

// 获取项目选择的全局母版模板
async function getSelectedGlobalTemplate() {
    try {
        const response = await fetch(`/api/projects/${window.landpptEditorConfig.projectId}/selected-global-template`);
        if (!response.ok) {
            return null;
        }
        const data = await response.json();
        return data.template || null;
    } catch (error) {
        return null;
    }
}

// 使用全局母版生成幻灯片HTML内容
async function generateSlideWithGlobalTemplate(template, title, content) {
    try {
        let htmlTemplate = template.html_template;

        // 替换模板中的占位符
        htmlTemplate = htmlTemplate.replace(/\{\{\s*page_title\s*\}\}/g, title);
        htmlTemplate = htmlTemplate.replace(/\{\{\s*main_heading\s*\}\}/g, title);
        htmlTemplate = htmlTemplate.replace(/\{\{\s*page_content\s*\}\}/g, content);
        htmlTemplate = htmlTemplate.replace(/\{\{\s*current_page_number\s*\}\}/g, '1');
        htmlTemplate = htmlTemplate.replace(/\{\{\s*total_page_count\s*\}\}/g, slidesData.length.toString());

        return htmlTemplate;
    } catch (error) {
        // 返回默认的HTML内容
        return `
            <div style="width: 1280px; height: 720px; background: #ffffff;
                        display: flex; flex-direction: column; justify-content: center; align-items: center;
                        color: #111111; font-family: 'Microsoft YaHei', Arial, sans-serif;">
                <h1 style="font-size: 48px; margin-bottom: 20px; text-align: center;">${title}</h1>
                <p style="font-size: 24px; text-align: center; color: #6b7078;">${content}</p>
            </div>
        `;
    }
}

// 根据大纲重新生成幻灯片
async function regenerateFromOutline() {
    if (await Notify.confirm('确定要根据当前大纲重新生成这张幻灯片吗？这将覆盖现有内容。', { danger: true })) {
        // 先保存大纲
        saveSlideOutline();

        // 然后重新生成
        setTimeout(() => {
            regenerateSlideByIndex(currentSlideIndex);
        }, 500);
    }
}

// 同步更新大纲（插入、删除、排序时调用）
async function updateOutlineForSlideOperation(operation, slideIndex, slideData = null, slideId = null) {
    try {
        if (!projectOutline) {
            projectOutline = { slides: [] };
        }
        if (!projectOutline.slides) {
            projectOutline.slides = [];
        }

        switch (operation) {
            case 'insert':
                // 插入新的幻灯片大纲
                if (slideData) {
                    projectOutline.slides.splice(slideIndex, 0, slideData);
                }
                break;
            case 'delete':
                // 删除指定位置的幻灯片大纲
                if (slideIndex >= 0 && slideIndex < projectOutline.slides.length) {
                    projectOutline.slides.splice(slideIndex, 1);
                }
                break;
            case 'move': {
                // 调整大纲顺序（拖拽排序时调用）
                const toIndex = slideData && Number.isInteger(slideData.to_index) ? slideData.to_index : null;
                if (toIndex === null) break;
                if (slideIndex < 0 || slideIndex >= projectOutline.slides.length) break;
                if (toIndex < 0 || toIndex > projectOutline.slides.length) break;
                if (slideIndex === toIndex) break;

                const moved = projectOutline.slides.splice(slideIndex, 1)[0];
                projectOutline.slides.splice(toIndex, 0, moved);
                break;
            }
        }

        if (Array.isArray(projectOutline.slides)) {
            projectOutline.slides.forEach((slide, index) => {
                if (slide && typeof slide === 'object') {
                    slide.page_number = index + 1;
                }
            });
        }

        // 保存更新后的大纲到数据库
        const operationPayload = {
            type: operation,
            slide_index: slideIndex
        };
        if (operation === 'move' && slideData && Number.isInteger(slideData.to_index)) {
            operationPayload.to_index = slideData.to_index;
        }
        if (operation === 'insert' && slideData) {
            operationPayload.slide_data = slideData;
            const pendingSlideId = slideId || slideData.slide_id;
            if (pendingSlideId) {
                operationPayload.slide_id = pendingSlideId;
            }
        }

        const response = await fetch(`/projects/${window.landpptEditorConfig.projectId}/update-outline`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                outline_content: JSON.stringify(projectOutline, null, 2),
                operation: operationPayload
            })
        });

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }

        const data = await response.json();
        if (data.status === 'success') {
            // 大纲已同步更新
        } else {
            throw new Error(data.message || data.error || '大纲更新失败');
        }
    } catch (error) {
        throw error;
    }
}

// ---------------------------------------------------------------------------
// 侧栏 AI 助手：agent run 的可视化与实时预览
// ---------------------------------------------------------------------------

/** 当前正在运行的 run；用于「停止」按钮和防重入。 */
let activeAgentRun = null;

const AGENT_TOOL_META = {
    generate_icon_sheet: { label: '生成配套图标', icon: 'fa-image' },
    get_context: { label: '读取上下文', icon: 'fa-circle-info' },
    read_slide: { label: '读取页面结构', icon: 'fa-sitemap' },
    find_elements: { label: '查找元素', icon: 'fa-magnifying-glass' },
    read_element: { label: '读取元素', icon: 'fa-code' },
    set_text: { label: '修改文字', icon: 'fa-font' },
    set_attributes: { label: '修改属性', icon: 'fa-tags' },
    set_style: { label: '调整样式', icon: 'fa-paintbrush' },
    insert_html: { label: '插入内容', icon: 'fa-plus' },
    replace_element: { label: '替换元素', icon: 'fa-right-left' },
    remove_element: { label: '删除元素', icon: 'fa-trash' },
    replace_slide: { label: '整页重写', icon: 'fa-file-code' },
    validate_draft: { label: '安全校验', icon: 'fa-shield-halved' },
    diff_draft: { label: '查看改动', icon: 'fa-code-compare' },
    undo_last_edit: { label: '撤销上一步', icon: 'fa-rotate-left' },
    generate_image: { label: '生成配图', icon: 'fa-image' }
};

const AGENT_STATUS_TEXT = {
    completed: '编辑完成',
    max_iterations: '达到最大轮数，返回当前草稿',
    cancelled: '已停止',
    failed: '编辑失败'
};

function getAgentToolMeta(tool) {
    return AGENT_TOOL_META[tool] || { label: tool || '工具', icon: 'fa-wrench' };
}

function compactAgentText(value, maxLength = 420) {
    const text = typeof value === 'string' ? value : String(value ?? '');
    if (text.length <= maxLength) return text;
    return `${text.slice(0, maxLength)}...`;
}

function cleanAgentSummary(value, fallback = '本轮处理已完成') {
    return String(value || '').replace(/\x60{3}[\s\S]*?(?:\x60{3}|$)/g, '')
        .replace(/(?:<|&lt;)(?:\/?[a-z][\w-]*\s*\/?(?:>|&gt;)|\/?[a-z][\w-]*\s+[a-z_:][\w:.-]*\s*=|\/?(?:html|head|body|style|script|main|article|section|div|span|svg|img|table|iframe)\b|!doctype|!--)[\s\S]*/i, '')
        .replace(/[{\[]\s*(?:[{\[]|["']|\w+\s*:)[\s\S]*/, '')
        .replace(/(?:https?:\/\/)?(?:localhost|127\.0\.0\.1)(?::\d+)?\/\S+/gi, '').trim() || fallback;
}

function chatElement(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
}

function createAgentRunView(messageDiv, options = {}) {
    const root = chatElement('div', 'editor-run');
    const header = chatElement('div', 'editor-run-header');
    const status = chatElement('strong', 'editor-run-status', '正在分析当前页布局');
    status.setAttribute('role', 'status');
    const stop = makeAgentActionButton('停止', 'fa-stop', 'ghost', () => options.onStop?.());
    const steps = chatElement('div', 'editor-run-steps');
    const summary = chatElement('div', 'editor-run-summary');
    const actions = chatElement('div', 'editor-run-actions');
    header.append(status, stop);
    root.append(header, steps, summary, actions);
    messageDiv.replaceChildren(root);
    const calls = new Map();
    return {
        setStatus(text, state) { status.textContent = text; root.dataset.state = state; },
        setSummary(text) { summary.textContent = cleanAgentSummary(text); },
        setActions(nodes) { actions.replaceChildren(...nodes.filter(Boolean)); },
        hideStop() { stop.hidden = true; },
        startTool(event) {
            const label = AGENT_TOOL_META[event.tool]?.label || '调整页面';
            const item = chatElement('div', 'editor-run-step', '· 正在' + label);
            calls.set(event.callId, { item, label });
            steps.append(item);
        },
        finishTool(event) {
            const step = calls.get(event.callId);
            if (step) step.item.textContent = (event.ok === false ? '× 未能' : '✓ 已') + step.label;
        },
    };
}

function makeAgentActionButton(label, icon, variant, onClick) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `agent-action-btn agent-action-btn--${variant}`;
    btn.innerHTML = `<i class="fas ${icon}"></i> ${label}`;
    btn.addEventListener('click', () => onClick(btn));
    return btn;
}

/**
 * run 结束后的结果区：保留并保存 / 撤销 / 看改动 / 全屏预览。
 */
function renderAgentRunResult(view, result, previewSession, previous, turn) {
    const proposal = result?.proposal;
    const index = previewSession.slideIndex;
    if (!proposal?.changed || proposal.validation?.valid === false || result.status === 'failed') {
        if (previous) previous.session.push(previous.proposal.htmlContent);
        else previewSession.revert();
        previewSession.release();
        return;
    }
    if (previous) {
        proposal.baseHash = previous.proposal.baseHash;
        previous.session.release();
        previous.view.setActions([chatElement('span', 'agent-action-hint', '已合并至后续草稿')]);
    }
    proposal.slideIndex = index + 1;
    previewSession.push(proposal.htmlContent);
    const before = previewSession.baselineHtml;
    const compare = (active) => makeAgentActionButton('查看改动', 'fa-code-compare', 'ghost', () =>
        showAgentDiff(before, proposal.htmlContent, active ? [keepBtn, revertBtn] : []));
    const keep = async (btn) => {
        if (pendingAgentProposals.get(index)?.proposal !== proposal || btn.disabled) return false;
        btn.disabled = true;
        try {
            if (slidesData[index]?.html_content !== before) throw new Error('原页已更新，请先撤销预览并重新编辑');
            await applyAgentProposal(proposal);
            previewSession.release();
            forgetPendingAgentProposal(index, proposal);
            view.setActions([chatElement('span', 'agent-action-hint', '✓ 已应用修改'), compare(false)]);
            return true;
        } catch (error) {
            btn.disabled = false;
            btn.textContent = '重试保存';
            showNotification(cleanAgentSummary(error.message, '保存失败，请重试'), 'error');
            return false;
        }
    };
    const keepBtn = makeAgentActionButton('保留并保存', 'fa-check', 'primary', keep);
    const revertBtn = makeAgentActionButton('撤销', 'fa-rotate-left', 'ghost', () => {
        if (pendingAgentProposals.get(index)?.proposal !== proposal || keepBtn.disabled) return;
        forgetPendingAgentProposal(index, proposal);
        if (slidesData[index]?.html_content === before) previewSession.revert();
        else if (currentSlideIndex === index) refreshSlidePreview(index);
        previewSession.release();
        view.setActions([chatElement('span', 'agent-action-hint', '已撤销')]);
    });
    pendingAgentProposals.set(index, { proposal, view, session: previewSession, keep: () => keep(keepBtn),
        revert: () => revertBtn.click(), chatId: turn.bucket.active, keepBtn, revertBtn });
    view.setActions([keepBtn, revertBtn, compare(true),
        makeAgentActionButton('全屏预览', 'fa-expand', 'ghost', () => showHTMLPreview(proposal.htmlContent)),
        chatElement('span', 'agent-action-hint', '草稿预览 · 尚未保存')]);
}

function showAgentDiff(before, after, actions = []) {
    const modal = chatElement('div', 'agent-diff-modal');
    const panel = chatElement('div', 'agent-diff-panel');
    const header = chatElement('div', 'agent-diff-header', '页面改动对比');
    const closer = chatElement('button', 'agent-diff-close', '×');
    closer.setAttribute('aria-label', '关闭对比');
    header.append(closer);
    const body = chatElement('div', 'editor-compare');
    body.dataset.nativePlain = '';
    const switcher = chatElement('div', 'editor-compare-controls');
    const stage = chatElement('div', 'editor-compare-stage');
    const slider = document.createElement('input');
    slider.type = 'range'; slider.min = '0'; slider.max = '100'; slider.value = '50';
    slider.setAttribute('aria-label', '滑动对比位置');
    const frames = [before, after].map((source, i) => {
        const label = i ? '改动后' : '改动前';
        const wrapper = chatElement('div', 'editor-compare-frame');
        const frame = document.createElement('iframe');
        frame.sandbox = ''; frame.title = label;
        frame.srcdoc = source || slidesData[currentSlideIndex]?.html_content || '';
        wrapper.append(frame, chatElement('span', 'editor-compare-label', label));
        stage.append(wrapper);
        return wrapper;
    });
    const fit = () => frames.forEach(wrapper => {
        wrapper.firstChild.style.transform = 'scale(' + wrapper.clientWidth / 1280 + ')';
    });
    const observer = new ResizeObserver(fit);
    frames.forEach(frame => observer.observe(frame));
    const mode = curtain => {
        stage.classList.toggle('is-curtain', curtain);
        slider.hidden = !curtain;
        split.setAttribute('aria-pressed', String(!curtain));
        swipe.setAttribute('aria-pressed', String(curtain));
        fit();
    };
    const split = makeAgentActionButton('左右分屏', 'fa-columns', 'ghost', () => mode(false));
    const swipe = makeAgentActionButton('滑动卷帘', 'fa-sliders', 'ghost', () => mode(true));
    slider.oninput = () => stage.style.setProperty('--compare-position', slider.value + '%');
    switcher.append(split, swipe);
    const footer = chatElement('div', 'editor-compare-controls');
    const close = () => {
        observer.disconnect(); modal.remove(); document.removeEventListener('keydown', onKey);
    };
    const onKey = e => { if (e.key === 'Escape') close(); };
    closer.onclick = close;
    modal.onclick = e => { if (e.target === modal) close(); };
    document.addEventListener('keydown', onKey);
    actions.forEach((control, i) => footer.append(makeAgentActionButton(i ? '撤销' : '保留并保存',
        i ? 'fa-rotate-left' : 'fa-check', i ? 'ghost' : 'primary', () => { close(); control.click(); })));
    body.append(switcher, stage, slider, footer);
    panel.append(header, body); modal.append(panel); document.body.append(modal);
    mode(false);
}

async function buildSidebarAgentPayload(message, chatHistoryForContext, turn = {}) {
    const index = turn.index ?? currentSlideIndex;
    const page = slidesData[index];
    const previous = pendingAgentProposals.get(index);
    const source = previous?.proposal.htmlContent || page.html_content;
    const screenshot = await captureSlideScreenshot({ index, source: turn.bucket || previous ? source : undefined });
    if (!screenshot) throw new Error(visionCaptureError || '当前页截图失败，请重试');
    return {
        projectId: window.landpptEditorConfig.projectId, slideIndex: index + 1, mode: 'slide',
        slideTitle: page.title, slideContent: source, userRequest: message,
        slideOutline: projectOutline?.slides?.[index] || null,
        chatHistory: chatHistoryForContext, sessionId: turn.bucket?.active || undefined,
        savedBaseHash: previous?.proposal.baseHash,
        conversation_id: turn.bucket?.active || getAIChatSessionId(index),
        contextWindow: readAgentContextSettings().window, compactThreshold: readAgentContextSettings().threshold,
        images: turn.images || getAllUploadedImages(), references: turn.references || [],
        visionEnabled: true, slideScreenshot: screenshot,
        projectInfo: { title: window.landpptEditorProjectInfo.title, topic: window.landpptEditorProjectInfo.topic,
            scenario: window.landpptEditorProjectInfo.scenario }
    };
}

async function executeSlideTurn(turn) {
    const { index, bucket, message, reply } = turn;
    if (aiChatSlideKey(index) !== bucket.key) throw new Error('页面顺序发生改变，请重新选择页面');
    const previous = pendingAgentProposals.get(index);
    const view = createAgentRunView(reply, { onStop: () => activeAgentRun?.cancel() });
    const preview = window.landpptAgentClient.beginPreviewSession(index);
    if (previous) { previous.keepBtn.disabled = true; previous.revertBtn.disabled = true; }
    try {
        const payload = await buildSidebarAgentPayload(message, turn.history || [], turn);
        const run = window.landpptAgentClient.start({ payload, handlers: {
            onRunStarted: () => view.setStatus('正在分析当前页布局', 'running'),
            onContext: event => {
                if (bucket === visibleChat) publishAgentContext(event);
                else aiChatContextBySlide.set(bucket.key, event);
            },
            onToolStarted: event => view.startTool(event),
            onToolFinished: event => view.finishTool(event),
            onDraft: event => { if (event.html) preview.push(event.html); },
        } });
        activeAgentRun = run;
        const result = await run.done;
        const invalid = result.proposal?.validation?.valid === false;
        view.setStatus(invalid ? '草稿校验未通过' : AGENT_STATUS_TEXT[result.status] || '完成',
            invalid || result.status === 'failed' ? 'failed' : 'done');
        view.setSummary(result.summary);
        bucket.history.push({role: 'assistant', content: cleanAgentSummary(result.summary), messageId: reply.id});
        renderAgentRunResult(view, result, preview, previous, turn);
    } catch (error) {
        if (previous) previous.session.push(previous.proposal.htmlContent);
        else preview.revert();
        preview.release();
        throw error;
    } finally {
        if (previous) { previous.keepBtn.disabled = false; previous.revertBtn.disabled = false; }
        activeAgentRun = null;
        view.hideStop();
    }
}

async function regenerateLastAIAnswer() {
    if (isAISending) return;

    if (!validateCurrentSlideIndex('regenerateLastAIAnswer')) {
        showNotification('请先选择一个幻灯片', 'warning');
        return;
    }

    const history = aiChatHistory[currentSlideIndex] || [];
    let lastUserIndex = -1;
    for (let i = history.length - 1; i >= 0; i--) {
        if (history[i] && history[i].role === 'user' && (history[i].content || '').trim()) {
            lastUserIndex = i;
            break;
        }
    }

    if (lastUserIndex < 0) {
        showNotification('没有可重新回答的提问', 'warning');
        return;
    }

    const lastUserMessage = (history[lastUserIndex].content || '').trim();
    if (!lastUserMessage) {
        showNotification('没有可重新回答的提问', 'warning');
        return;
    }

    const chatHistoryOverride = history.slice(0, lastUserIndex).map(m => ({
        role: m.role,
        content: m.content
    }));

    // 清理：移除这次提问之后的历史（通常是上一条 assistant 回复）
    aiChatHistory[currentSlideIndex] = history.slice(0, lastUserIndex + 1);

    // UI：移除最后一条 assistant 消息（避免屏幕上同时出现旧答案和新答案）
    const messagesContainer = document.getElementById('aiChatMessages');
    if (messagesContainer) {
        const allMessages = Array.from(messagesContainer.querySelectorAll('.ai-message'));
        for (let i = allMessages.length - 1; i >= 0; i--) {
            const el = allMessages[i];
            if (el.classList.contains('assistant') && !el.classList.contains('ai-waiting')) {
                destroyAIAssistantMessageRender(el);
                el.remove();
                break;
            }
        }
    }

    showNotification('AI正在重新回答...', 'info');
    await sendAIMessage({
        messageOverride: lastUserMessage,
        appendUserMessage: false,
        chatHistoryOverride,
        skipAutoEmbed: true
    });
}

async function regenerateAIAnswerForMessage(assistantMessageId) {
    if (isAISending) return;
    if (!assistantMessageId) return;

    if (!validateCurrentSlideIndex('regenerateAIAnswerForMessage')) {
        showNotification('请先选择一个幻灯片', 'warning');
        return;
    }

    const history = aiChatHistory[currentSlideIndex] || [];
    const assistantIndex = history.findIndex(m => m && m.role === 'assistant' && m.messageId === assistantMessageId);
    if (assistantIndex < 0) {
        showNotification('无法定位要重新回答的消息', 'warning');
        return;
    }

    let userIndex = -1;
    for (let i = assistantIndex - 1; i >= 0; i--) {
        if (history[i] && history[i].role === 'user' && (history[i].content || '').trim()) {
            userIndex = i;
            break;
        }
    }
    if (userIndex < 0) {
        showNotification('没有可重新回答的提问', 'warning');
        return;
    }

    const userMessage = (history[userIndex].content || '').trim();
    if (!userMessage) {
        showNotification('没有可重新回答的提问', 'warning');
        return;
    }

    const chatHistoryOverride = history.slice(0, userIndex).map(m => ({
        role: m.role,
        content: m.content
    }));

    // 截断历史：移除该 assistant 以及其后的所有消息
    aiChatHistory[currentSlideIndex] = history.slice(0, userIndex + 1);

    // DOM：移除该 assistant 气泡以及其后的所有气泡（保留 system/之前消息）
    const assistantEl = document.getElementById(assistantMessageId);
    if (assistantEl && assistantEl.parentElement) {
        let node = assistantEl;
        while (node) {
            const next = node.nextElementSibling;
            if (node.classList && node.classList.contains('ai-message') && !node.classList.contains('system')) {
                if (node.classList.contains('assistant')) {
                    destroyAIAssistantMessageRender(node);
                }
                node.remove();
            }
            node = next;
        }
    }

    showNotification('AI正在重新回答...', 'info');
    await sendAIMessage({
        messageOverride: userMessage,
        appendUserMessage: false,
        chatHistoryOverride,
        skipAutoEmbed: true
    });
}

// 处理流式响应

// Empty-state suggestions fill the composer instead of sending immediately.
document.addEventListener('click', (event) => {
    const chip = event.target.closest && event.target.closest('#aiChatMessages .ai-empty-hint-chip');
    if (!chip) return;
    const input = document.getElementById('aiInputBox');
    if (!input || input.disabled) return;
    input.value = chip.dataset.prompt || chip.textContent.trim();
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.focus();
});

// ---- Context management (shared with the React context control) ----
const AGENT_CONTEXT_STORAGE_KEY = 'landppt.agentContext';
const AGENT_CONTEXT_DEFAULTS = { window: 128000, threshold: 0.75 };

function readAgentContextSettings() {
    try {
        const saved = JSON.parse(localStorage.getItem(AGENT_CONTEXT_STORAGE_KEY) || '{}');
        return {
            window: Number(saved.window) || AGENT_CONTEXT_DEFAULTS.window,
            threshold: Number(saved.threshold) || AGENT_CONTEXT_DEFAULTS.threshold
        };
    } catch (error) {
        return { ...AGENT_CONTEXT_DEFAULTS };
    }
}

function formatTokens(value) {
    const number = Number(value) || 0;
    return number >= 1000 ? `${(number / 1000).toFixed(number >= 100000 ? 0 : 1)}K` : String(number);
}

function publishAgentContext(snapshot, remember = true) {
    if (remember) {
        const key = aiChatSlideKey();
        if (snapshot) aiChatContextBySlide.set(key, snapshot);
        else aiChatContextBySlide.delete(key);
    }
    window.dispatchEvent(new CustomEvent('landppt:agent-context', {
        detail: { scope: 'slide', slideIndex: currentSlideIndex, snapshot }
    }));
}

// ---- Pending agent edits (previewed on the canvas, not yet saved) ----
const pendingAgentProposals = new Map();

function forgetPendingAgentProposal(slideIndex, proposal) {
    const pending = pendingAgentProposals.get(slideIndex);
    if (pending && pending.proposal === proposal) pendingAgentProposals.delete(slideIndex);
}

/** Toolbar Save: keep the page's pending agent edit. Returns null when there is none. */
async function savePendingAgentProposal(slideIndex) {
    const pending = pendingAgentProposals.get(slideIndex);
    if (!pending) return null;
    return pending.keep();
}

function hasPendingAgentProposal(slideIndex) {
    return pendingAgentProposals.has(slideIndex);
}

/** After switching back to a page, show its pending agent edit on the canvas again. */
function reshowPendingAgentPreview(slideIndex) {
    const pending = pendingAgentProposals.get(slideIndex);
    if (!pending || !pending.session || !pending.session.latestHtml) return;
    // selectSlide paints the saved HTML in the next frame; repaint the draft after it.
    requestAnimationFrame(() => requestAnimationFrame(() => {
        if (currentSlideIndex === slideIndex && pendingAgentProposals.get(slideIndex) === pending) {
            pending.session.push(pending.session.latestHtml);
        }
    }));
}

function deckCommand(value, count) {
    const text = value.trim().replace(/^(?:请|帮我|请帮我)\s*/, '').replace(/[。！]$/, '');
    let match = text.match(/^(?:删除|移除|删掉)\s*第?\s*(\d+)\s*页$/);
    if (match) return {operation: 'delete', source: Number(match[1]) - 1};
    match = text.match(/^(?:将|把)?\s*第?\s*(\d+)\s*页\s*(?:移到|移至|移动到|移动至|调到|挪到|调整到)\s*第?\s*(\d+)\s*页$/);
    if (match) return {operation: 'move', source: Number(match[1]) - 1, target: Number(match[2]) - 1};
    match = text.match(/^(?:在\s*第?\s*(\d+)\s*页(后|前)\s*)?(?:新增|增加|添加|插入)\s*(?:一|1)?\s*页(?:幻灯片)?(?:\s*[:：，,]?\s*(.*))?$/);
    if (match) return {operation: 'insert', source: match[1] ? Number(match[1]) - (match[2] === '前' ? 1 : 0) : count,
        title: match[3]?.replace(/^(标题为|标题是|主题是|关于)/, '') || '新建幻灯片'};
    return null;
}

function deckAction(text) {
    if (/审查|检查|体检|排查|找出.{0,10}问题/.test(text)) return 'review';
    if (/^(?:请|帮我|请帮我)?(?:概括|总结|解释|分析|查看|列出|查询|对比|有哪些|为什么|是否)|[?？]$/.test(text)) return 'query';
    return 'edit';
}

function applyConversationStructure(command, result) {
    const order = slidesData.map((_, i) => i);
    if (command.operation === 'insert') order.splice(command.source, 0, null);
    else if (command.operation === 'delete') order.splice(command.source, 1);
    else order.splice(command.target, 0, order.splice(command.source, 1)[0]);

    // Legacy pages acquire stable IDs on their first structural edit. Move their
    // composers and context with the original pages, including any queued turns.
    const keys = slidesData.map((_, i) => aiChatSlideKey(i));
    const chats = keys.map(key => editorChats.get(key));
    const contexts = keys.map(key => aiChatContextBySlide.get(key));
    for (const [key, item] of editorChats) {
        if (item.scope !== 'slide') continue;
        item.detached = true;
        editorChats.delete(key);
    }
    keys.forEach(key => aiChatContextBySlide.delete(key));
    aiChatHistory = {}; aiChatSessionIds = {};
    window.slidesData = slidesData = result.pages;
    window.projectOutline = projectOutline = result.outline;
    for (const key of Object.keys(initialSlideStates)) delete initialSlideStates[key];
    slidesData.forEach((page, index) => {
        setInitialSlideState(index, page.html_content);
        const previous = order[index];
        if (previous === null || previous === undefined) return;
        const key = aiChatSlideKey(index);
        if (keys[previous].startsWith('id:') && keys[previous] !== key) return;
        const item = chats[previous];
        if (item) {
            Object.assign(item, {index, key, detached: false});
            editorChats.set(key, item);
            aiChatHistory[index] = item.history;
            if (item.active) aiChatSessionIds[index] = item.active;
        }
        if (contexts[previous]) aiChatContextBySlide.set(key, contexts[previous]);
    });
    selectedSlideIndices.clear();
    editorSelectedPages = [];
    window.dispatchEvent(new Event('landppt:editor-page-order-changed'));
    currentSlideIndex = -1;
    refreshSidebar();
    selectSlide(result.current);
}

async function executeDeckTurn(turn) {
    const {bucket, message, reply} = turn;
    const session_id = bucket.active;
    if (pendingAgentProposals.size) throw new Error('请先保留或撤销单页草稿，再处理多页');
    if (typeof flushQuickEditsForBatch === 'function') await flushQuickEditsForBatch();
    const context = await chatAPI('/deck?session_id=' + encodeURIComponent(session_id));
    const savedPages = new Map(context.pages.map(page => [page.index, page]));
    const samePage = index => {
        const saved = savedPages.get(index), local = slidesData[index];
        return saved && local && turn.pageOrder[index] === aiChatSlideKey(index) &&
            (!saved.id || !local.slide_id || saved.id === String(local.slide_id));
    };
    const command = bucket.scope === 'all' && deckCommand(message, context.pages.length);
    if (command) {
        const {operation, source, target} = command;
        if (source < 0 || source >= context.pages.length + Number(operation === 'insert') ||
            (target !== undefined && (target < 0 || target >= context.pages.length))) throw new Error('指定页码超出范围');
        if (context.pages.length !== slidesData.length || context.pages.some(page => !samePage(page.index))) {
            throw new Error('课件页序已变化，请刷新后重试');
        }
        const question = operation === 'delete' ? '删除第 ' + (source + 1) + ' 页及该页讲稿、音频？' :
            operation === 'move' ? '将第 ' + (source + 1) + ' 页移到第 ' + (target + 1) + ' 页？' :
            '新增第 ' + (source + 1) + ' 页「' + command.title + '」？';
        if (!await Notify.confirm(question, {danger: operation === 'delete'})) {
            reply.textContent = '已取消，课件未更改'; return;
        }
        const result = await chatAPI('/structure', {session_id, revision: context.revision, instruction: message, ...command});
        applyConversationStructure(command, result);
        reply.textContent = result.message;
        return;
    }
    if (/^(请|帮我|请帮我)?\s*(删除|移除|新增|插入|移动|调整页序|重排页序)/.test(message) && /页/.test(message)) {
        throw new Error('请在全部页面中明确指定页码，如“删除第 2 页”或“将第 3 页移到第 1 页”');
    }
    const action = turn.action || deckAction(message);
    const indices = bucket.scope === 'all' && action !== 'repair' ? context.pages.map(p => p.index) : turn.indices;
    if (!indices.length) throw new Error('请先选择页面');
    if (indices.some(index => !samePage(index))) throw new Error('课件页序已变化，请刷新后重试');
    const writes = ['edit', 'repair'].includes(action);
    const notice = writes ? '将先创建版本快照，再逐页校验并保存，可整批回滚。' : '只检查并返回建议，原页保持不变。';
    if (!await Notify.confirm('将调用 AI 处理 ' + indices.length + ' 页，按实际调用计费。' + notice)) {
        reply.textContent = '已取消，未调用 AI'; return;
    }
    const job = await chatAPI('/batches', {session_id, revision: context.revision, action,
        instruction: message, indices, review_id: turn.reviewId, issues: turn.issues || {}, attachments: turn.files});
    const controls = renderDeckJob(job, bucket, reply, turn);
    await controls.run(job.pages);
}

function refreshVisibleBatches() {
    for (const card of document.querySelectorAll('#aiChatMessages .editor-batch')) card.refreshProgress?.();
}

document.addEventListener('visibilitychange', refreshVisibleBatches);

function renderDeckJob(job, bucket, reply, turn) {
    const root = chatElement('div', 'editor-batch');
    const heading = chatElement('strong', 'editor-batch-heading');
    heading.setAttribute('role', 'status');
    const pages = chatElement('div', 'editor-batch-pages');
    const actions = chatElement('div', 'editor-run-actions');
    const session = bucket.active;
    const url = '/batches/' + encodeURIComponent(job.id);
    let running = false, refreshing = false, stopped = false, timer, failures = 0;
    const watched = new Map();
    const visible = () => !document.hidden && root.isConnected && session === bucket.active && bucket === visibleChat;
    const schedule = (delay = 0) => {
        clearTimeout(timer);
        if (running || refreshing || stopped || job.rolled_back || !visible() || !job.pages.some(p => p.status === 'running')) return;
        timer = setTimeout(refresh, delay);
    };
    const refresh = async () => {
        if (running || refreshing || !visible()) return;
        const params = new URLSearchParams();
        for (const p of job.pages.filter(p => p.status === 'running').slice(0, 2)) {
            params.append('watch', String(p.index));
            if (!watched.has(p.index)) watched.set(p.index, slidesData[p.index]?.html_content);
        }
        if (!params.has('watch')) return;
        refreshing = true;
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 12000);
        try {
            const next = await chatAPI(url + '?' + params, undefined, controller.signal);
            if (!visible()) return;
            if (next.id !== job.id || !Array.isArray(next.pages)) throw new Error('进度数据不完整');
            for (const page of next.pages) {
                if (page.status === 'running' || !watched.has(page.index)) continue;
                const source = watched.get(page.index);
                watched.delete(page.index);
                if (!page.changed || next.rolled_back) continue;
                const local = slidesData[page.index];
                const editing = page.index === currentSlideIndex && (currentMode !== 'preview' ||
                    (typeof quickEditMode !== 'undefined' && quickEditMode));
                if (page.stale) {
                    page.message = '该页后来有更新，请核对最新版本';
                } else if (local && page.html_content && String(local.slide_id || 'index:' + page.index) === page.slide_id &&
                    local.html_content === source && source === getInitialSlideState(page.index) &&
                    !editing && !hasPendingAgentProposal(page.index)) {
                    syncAppliedSlideHtml(page.index, page.html_content);
                } else {
                    page.message = '已保留当前编辑，请核对最新版本';
                }
            }
            failures = 0;
            Object.assign(job, next);
            update();
        } catch (error) {
            if (visible()) {
                stopped = [401, 403, 404].includes(error.status);
                failures += 1;
                heading.textContent = stopped ? '该批次已不可访问，请重新打开会话' : '暂时无法同步进度，将自动重试';
            }
        } finally {
            clearTimeout(timeout);
            refreshing = false;
            schedule(Math.min(15000, 1500 * 2 ** Math.min(failures, 4)));
        }
    };
    root.refreshProgress = schedule;
    const update = () => {
        if (job.rolled_back) {
            heading.textContent = '此批次已回滚';
            pages.replaceChildren();
            actions.replaceChildren();
            return;
        }
        const busy = running || job.pages.some(p => p.status === 'running');
        const done = job.pages.filter(p => p.status === 'done').length;
        const failed = job.pages.filter(p => p.status === 'failed');
        const pending = job.pages.filter(p => p.status === 'pending');
        const repairable = job.pages.filter(p => p.issues?.length);
        const label = {review: '页面体检', repair: '批量修复', edit: '批量编辑', query: '页面分析'}[job.action];
        heading.textContent = label + ' · 已完成 ' + done + '/' + job.pages.length + (failed.length ? ' · ' + failed.length + ' 页失败' : '');
        pages.replaceChildren();
        for (const p of job.pages) {
            const row = chatElement('div', 'editor-batch-row');
            const name = chatElement('button', 'editor-batch-page', '第 ' + (p.index + 1) + ' 页 · ' + (p.title || '未命名'));
            name.type = 'button'; name.onclick = () => selectSlide(p.index);
            const state = {done: p.changed ? '已保存' : '检查完成', failed: '未完成', pending: '等待', running: '处理中…'};
            row.append(name, chatElement('span', 'editor-batch-state', state[p.status]));
            if (job.action === 'review') {
                for (const problem of p.issues || []) row.append(chatElement('div', 'editor-batch-issue', cleanAgentSummary(problem)));
            }
            if (p.message && (p.status === 'failed' || job.action !== 'review' || !p.issues?.length)) {
                row.append(chatElement('div', 'editor-batch-issue', cleanAgentSummary(p.message)));
            }
            if (!busy && p.status === 'failed') row.append(makeAgentActionButton('重试本页', 'fa-rotate-right', 'ghost', () => run([p])));
            pages.append(row);
        }
        actions.replaceChildren();
        if (busy) return;
        if (pending.length) actions.append(makeAgentActionButton('继续未处理页', 'fa-play', 'ghost', () => run(pending)));
        if (job.action === 'review' && repairable.length && done + failed.length === job.pages.length) {
            actions.append(makeAgentActionButton('修复全部问题', 'fa-wand-magic-sparkles', 'primary', () => {
                if (session !== bucket.active) return;
                sendAIMessage({bucket, action: 'repair', reviewId: job.id, indices: repairable.map(p => p.index),
                    issues: Object.fromEntries(repairable.map(p => [p.index, p.issues])),
                    messageOverride: '按体检清单修复全部问题，保留原页事实与主题。'});
            }));
        }
        if (job.snapshot && job.pages.some(p => p.changed)) {
            actions.append(makeAgentActionButton('整批回滚', 'fa-rotate-left', 'ghost', async btn => {
                if (!await Notify.confirm('恢复本批改动前的页面？后续已另行修改的页面会阻止回滚。')) return;
                btn.disabled = true;
                try {
                    await chatAPI(url + '/rollback', {});
                    location.reload();
                } catch (error) {
                    btn.disabled = false; showNotification(error.message, 'error');
                }
            }));
        }
    };
    const run = async list => {
        if (running || session !== bucket.active) return;
        let images = turn.images || [], references = turn.references || [];
        if (!turn.files && job.attachments?.length) {
            if (bucket.composer.attaching || bucket.composer.uploading) {
                return showNotification('请等待附件处理完成', 'info');
            }
            images = getAllUploadedImages(bucket.composer.images);
            references = [...bucket.composer.references];
            const names = [...images, ...references].map(item => Array.from(item.name || '参考图').slice(0, 180).join('')).sort();
            if (JSON.stringify(names) !== JSON.stringify([...job.attachments].sort())) {
                const hint = '请重新挂载原附件：' + job.attachments.join('、');
                let notice = root.querySelector('.editor-batch-files');
                if (!notice) {
                    notice = chatElement('div', 'editor-batch-files editor-batch-issue');
                    notice.setAttribute('role', 'alert');
                    actions.before(notice);
                }
                notice.textContent = hint;
                return;
            }
        }
        root.querySelector('.editor-batch-files')?.remove();
        running = true;
        bucket.running++;
        const todo = [...list];
        const worker = async () => {
            while (todo.length) {
                const page = todo.shift();
                page.status = 'running'; page.started = Date.now() / 1000; update();
                const source = slidesData[page.index]?.html_content;
                let submitted = false;
                try {
                    if (!source) throw new Error('页面尚未就绪，请刷新后重试');
                    let layout = [];
                    const screenshot = await captureSlideScreenshot({index: page.index, source, onLayout: value => {layout = value;}});
                    if (!screenshot) throw new Error(visionCaptureError || '截图失败');
                    submitted = true;
                    const result = await chatAPI(url + '/pages/' + page.index, {
                        html_content: source, screenshot, layout, images, references,
                    });
                    if (result.index !== page.index || !result.status) throw new Error('等待确认本页结果');
                    submitted = false;
                    Object.assign(page, result);
                    if (result.changed && slidesData[page.index]?.html_content === source) {
                        syncAppliedSlideHtml(page.index, result.html_content);
                    }
                } catch (error) {
                    if (submitted && (!error.status || error.status >= 500)) {
                        // A lost reply may follow a successful save. Reconcile by GET before offering a retry.
                        watched.set(page.index, source);
                        page.message = '正在核对保存结果';
                    } else {
                        page.status = 'failed';
                        page.message = error.message || '本页未完成，请重试';
                    }
                }
                update();
            }
        };
        try { await Promise.all([worker(), worker()]); }
        finally { running = false; bucket.running--; update(); schedule(); }
    };
    root.append(heading, pages, actions);
    reply.replaceChildren(root);
    update();
    schedule();
    return {run};
}
