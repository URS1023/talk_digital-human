// ==================== 快速编辑功能 ====================
let quickEditMode = false;
let currentInlineEditor = null;
let editableElements = [];
const QUICK_EDIT_DIRECT_TEXT_TAGS = new Set([
    'H1', 'H2', 'H3', 'H4', 'H5', 'H6',
    'P', 'SPAN', 'DIV', 'LI', 'TD', 'TH',
    'A', 'SMALL', 'STRONG', 'EM', 'B', 'I', 'U', 'S', 'MARK'
]);
const QUICK_EDIT_INLINE_CHILD_TAGS = new Set([
    'BR', 'SPAN', 'A', 'SMALL', 'STRONG', 'EM', 'B', 'I', 'U', 'S', 'MARK', 'SUB', 'SUP', 'CODE'
]);
const QUICK_EDIT_STRUCTURAL_DESCENDANT_SELECTOR = [
    'img', 'svg', 'canvas', 'table', 'thead', 'tbody', 'tfoot', 'tr',
    'ul', 'ol', 'video', 'iframe', 'form', 'button', 'input', 'textarea', 'select',
    'mjx-container', '.MathJax', '.MathJax_Display', '.katex', '.katex-display', '.katex-inline',
    'math', '[data-latex]', '[data-tex]', '[data-formula]', '[data-equation]', '[data-math]',
    '[data-mathml]', '[data-asciimath]'
].join(', ');

function getQuickEditRenderableChildren(element) {
    if (!element || !element.children) return [];
    return Array.from(element.children).filter(child => child && !child.hasAttribute('data-resize-handle'));
}

function isSafeInlineQuickEditChild(child) {
    if (!child || !child.tagName) return false;
    const tagName = child.tagName.toUpperCase();
    if (!QUICK_EDIT_INLINE_CHILD_TAGS.has(tagName)) return false;
    if (tagName !== 'BR' && child.matches && child.matches(QUICK_EDIT_STRUCTURAL_DESCENDANT_SELECTOR)) return false;

    try {
        const childStyle = child.ownerDocument?.defaultView?.getComputedStyle(child);
        const display = String(childStyle?.display || '').toLowerCase();
        return tagName === 'BR' || display.includes('inline') || display === 'contents';
    } catch (error) {
        return tagName === 'BR';
    }
}

function canDirectEditElement(element) {
    if (!element || !element.tagName) return false;
    if (!element.textContent || !element.textContent.trim()) return false;

    const tagName = element.tagName.toUpperCase();
    if (!QUICK_EDIT_DIRECT_TEXT_TAGS.has(tagName)) return false;

    if (element.matches && element.matches(QUICK_EDIT_STRUCTURAL_DESCENDANT_SELECTOR)) {
        return false;
    }

    if (element.querySelector && element.querySelector(QUICK_EDIT_STRUCTURAL_DESCENDANT_SELECTOR)) {
        return false;
    }

    let computedStyle = null;
    try {
        computedStyle = element.ownerDocument?.defaultView?.getComputedStyle(element);
    } catch (error) { }

    const display = String(computedStyle?.display || '').toLowerCase();
    if (['flex', 'grid', 'inline-flex', 'inline-grid', 'table', 'inline-table'].includes(display)) {
        return false;
    }

    const position = String(computedStyle?.position || '').toLowerCase();
    if (position === 'absolute' || position === 'fixed') {
        return false;
    }

    const children = getQuickEditRenderableChildren(element);
    if (children.length === 0) return true;

    return children.every(child => isSafeInlineQuickEditChild(child));
}

// 生成可持久化保存的干净 HTML，避免把快编选中框、拖拽态和拉伸手柄写入幻灯片内容
function getCleanSlideHtmlForQuickEdit(options = {}) {
    const {
        slideFrame = document.getElementById('slideFrame'),
        stripQuickAiIds = false
    } = options || {};

    if (!slideFrame || !slideFrame.contentDocument) return '';

    // Snapshot a copy. Removing handles or changing classes in the live DOM
    // while switching focus destroys the native text selection in Chromium.
    const clone = slideFrame.contentDocument.documentElement?.cloneNode(true);
    if (!clone) return '';
    clearQuickImageDecorations(clone);
    clone.querySelectorAll('[data-resize-handle], #quick-edit-styles, #quick-edit-cursor').forEach(node => node.remove());
    clone.querySelectorAll('.quick-edit-element-selected, .quick-edit-relative, .quick-edit-dragging, .quick-edit-highlight, .direct-editing')
        .forEach(node => {
            if (node.classList.contains('direct-editing')) node.removeAttribute('contenteditable');
            node.classList.remove('quick-edit-element-selected', 'quick-edit-relative', 'quick-edit-dragging', 'quick-edit-highlight', 'direct-editing');
            if (!node.className) node.removeAttribute('class');
        });
    if (stripQuickAiIds) clone.querySelectorAll('[data-quick-ai-id]').forEach(node => node.removeAttribute('data-quick-ai-id'));
    return clone.outerHTML;
}

function toggleQuickEditMode() {
    if (currentMode === 'quickedit') {
        // 如果当前正在编辑，先完成编辑
        if (currentInlineEditor) {
            finishDirectEdit(true);
        }
        // 退出快速编辑模式
        setMode('preview');
    } else {
        // 进入快速编辑模式
        setMode('quickedit');
    }
}

// 启用快速编辑模式
function enableQuickEdit() {
    quickEditMode = true;
    document.getElementById('slideFrameWrapper')?.closest('.slide-frame-container')
        ?.addEventListener('click', exitQuickEditOnBackground);
    if (typeof setInitialSlideState === 'function' && slidesData[currentSlideIndex]?.html_content) {
        setInitialSlideState(currentSlideIndex, slidesData[currentSlideIndex].html_content, { overwrite: false });
    }
    const previewPane = document.getElementById('previewPane');
    if (previewPane) {
        previewPane.classList.add('quick-edit-mode');
    }

    // 显示快速编辑工具栏
    showQuickEditToolbar();

    // 保存初始状态用于撤销
    saveStateForUndo();

    // 等待iframe加载完成后初始化可编辑元素
    setTimeout(() => {
        if (!quickEditMode) return;
        initEditableElements();
        initQuickEditElementSelection();

        // 重新初始化图像选择功能
        const slideFrame = document.getElementById('slideFrame');
        if (slideFrame) {
            try {
                const iframeWindow = slideFrame.contentWindow;
                const iframeDoc = slideFrame.contentDocument || iframeWindow.document;
                if (iframeWindow && iframeDoc) {
                    initializeImageSelection(slideFrame, iframeWindow, iframeDoc);
                }
            } catch (e) {
                // 重新初始化图像选择功能失败
            }
        }
    }, 500);


}

function exitQuickEditOnBackground(event) {
    if (quickEditMode && (event.target === event.currentTarget || event.target.id === 'slideFrameWrapper')) {
        setMode('preview');
    }
}

// 禁用快速编辑模式
function disableQuickEdit() {
    if (currentInlineEditor) finishDirectEdit(true);
    quickEditMode = false;
    document.getElementById('slideFrameWrapper')?.closest('.slide-frame-container')
        ?.removeEventListener('click', exitQuickEditOnBackground);
    const previewPane = document.getElementById('previewPane');
    if (previewPane) {
        previewPane.classList.remove('quick-edit-mode');
    }

    // 隐藏快速编辑工具栏
    hideQuickEditToolbar();

    // 隐藏快捷 AI 浮窗
    setQuickAiSendingState(false);
    hideQuickAiEditPopover({ clearInput: true });

    // 取消选择的元素
    deselectQuickEditElement();

    // 清除撤销/重做栈
    undoStack = [];
    redoStack = [];
    updateUndoRedoButtons();

    // 清除所有编辑标识
    clearEditableHighlights();

    // 清除图像选择状态
    clearImageSelection();

    // 移除图像选择功能和快速编辑事件处理器
    const slideFrame = document.getElementById('slideFrame');
    if (slideFrame) {
        try {
            const iframeDoc = slideFrame.contentDocument || slideFrame.contentWindow.document;
            if (iframeDoc) {
                if (iframeDoc._quickEditTransfer) {
                    iframeDoc.removeEventListener('mousedown', iframeDoc._quickEditTransfer, true);
                    delete iframeDoc._quickEditTransfer;
                }
                iframeDoc.getElementById('quick-edit-styles')?.remove();
                iframeDoc.getElementById('quick-edit-cursor')?.remove();
                // 清理图像选择相关样式
                clearQuickImageDecorations(iframeDoc);

                // 清理快速编辑事件处理器（包括contextmenu）
                const allElements = iframeDoc.querySelectorAll('div, p, h1, h2, h3, h4, h5, h6, span, ul, ol, li, table, img, svg');
                allElements.forEach(element => {
                    if (element._quickEditClickHandler) {
                        element.removeEventListener('click', element._quickEditClickHandler);
                        delete element._quickEditClickHandler;
                    }
                    if (element._quickEditContextMenuHandler) {
                        element.removeEventListener('contextmenu', element._quickEditContextMenuHandler);
                        delete element._quickEditContextMenuHandler;
                    }
                });

                // 清理 iframe 级别键盘事件处理器
                if (iframeDoc._quickEditKeyboardHandler) {
                    iframeDoc.removeEventListener('keydown', iframeDoc._quickEditKeyboardHandler);
                    delete iframeDoc._quickEditKeyboardHandler;
                }

                // 重置初始化标志，以便下次可以重新初始化
                iframeDoc._quickEditInitialized = false;
            }
        } catch (e) {
            // 清理图像选择功能失败
        }
    }
}

// 初始化可编辑元素
function initEditableElements() {
    if (!quickEditMode) return;
    const slideFrame = document.getElementById('slideFrame');
    if (!slideFrame || !slideFrame.contentDocument) {
        setTimeout(() => {
            initEditableElements();
        }, 1000);
        return;
    }

    try {
        const iframeDoc = slideFrame.contentDocument;
        editableElements = [];
        if (!iframeDoc.getElementById('quick-edit-cursor')) {
            const style = iframeDoc.createElement('style');
            style.id = 'quick-edit-cursor';
            style.textContent = '.quick-edit-highlight {cursor:text} .quick-edit-element-selected.quick-edit-relative {position:relative!important}';
            iframeDoc.head.append(style);
        }

        // 查找可编辑的文本元素
        const textSelectors = [
            'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
            'p', 'span', 'div',
            'li', 'td', 'th',
            '.title', '.subtitle', '.content',
            '[contenteditable]'
        ];

        textSelectors.forEach(selector => {
            const elements = iframeDoc.querySelectorAll(selector);
            elements.forEach(element => {
                if (canDirectEditElement(element) && !editableElements.includes(element)) {
                    editableElements.push(element);
                    addEditableHighlight(element);
                }
            });
        });


    } catch (error) {
        // 初始化可编辑元素时出错
    }
}

// 为元素添加编辑高亮
function addEditableHighlight(element) {
    if (!canDirectEditElement(element)) return;

    element.classList.add('quick-edit-highlight');
    // Cursor styling is kept out of the persisted slide document.

    // 文本元素单击只做元素选择，双击时再进入文字编辑。
    if (element._quickEditInlineClickHandler) {
        element.removeEventListener('click', element._quickEditInlineClickHandler);
        delete element._quickEditInlineClickHandler;
    }
}

// 清除所有编辑高亮
function clearEditableHighlights() {
    const slideFrame = document.getElementById('slideFrame');
    if (!slideFrame || !slideFrame.contentDocument) return;

    try {
        const iframeDoc = slideFrame.contentDocument;
        const highlightedElements = iframeDoc.querySelectorAll('.quick-edit-highlight');
        highlightedElements.forEach(element => {
            element.classList.remove('quick-edit-highlight');
            element.classList.remove('direct-editing');
            if (element._quickEditInlineClickHandler) {
                element.removeEventListener('click', element._quickEditInlineClickHandler);
                delete element._quickEditInlineClickHandler;
            }
        });
    } catch (error) {
        // 清除编辑高亮时出错
    }
}

// 使元素直接可编辑
function makeElementDirectlyEditable(element, clickEvent = null) {
    if (!canDirectEditElement(element)) {
        if (typeof showToolbarStatus === 'function') {
            showToolbarStatus('请选择具体文字，不要直接编辑布局容器', 'info');
        }
        return;
    }

    // 如果已经有元素在编辑中，先完成编辑
    if (currentInlineEditor) {
        finishDirectEdit();
    }

    if (selectedQuickEditElement === element) {
        removeResizeHandles(element);
        element.classList.remove('quick-edit-element-selected', 'quick-edit-relative');
    }
    // Commit any earlier formatting before typing can change the pending snapshot.
    if (typeof saveQuickEditTimeout !== 'undefined' && saveQuickEditTimeout) {
        clearTimeout(saveQuickEditTimeout);
        saveQuickEditTimeout = null;
        doSaveQuickEditChanges();
    }
    // Snapshot only the author's markup, never the editor handles.
    const originalText = element.textContent;
    const originalHTML = element.innerHTML;

    // 设置当前编辑元素
    currentInlineEditor = {
        element: element,
        originalText: originalText,
        originalHTML: originalHTML,
        editable: element.getAttribute('contenteditable')
    };

    // 使元素可编辑
    element.contentEditable = true;
    element.classList.add('direct-editing');

    // 确保iframe内的样式正确应用
    const slideFrame = document.getElementById('slideFrame');
    if (slideFrame && slideFrame.contentDocument) {
        const iframeDoc = slideFrame.contentDocument;

        // 在iframe内添加直接编辑样式
        let styleElement = iframeDoc.getElementById('quick-edit-styles');
        if (!styleElement) {
            styleElement = iframeDoc.createElement('style');
            styleElement.id = 'quick-edit-styles';
            styleElement.textContent = `
                .direct-editing {
                    outline: 2px solid #4facfe !important;
                    outline-offset: 2px !important;
                    transition: outline-color 0.2s ease, outline-offset 0.2s ease, box-shadow 0.2s ease !important;
                    box-shadow: 0 0 0 2px rgba(79, 172, 254, 0.16) !important;
                }
                .direct-editing:focus {
                    outline-color: #2980b9 !important;
                    box-shadow: 0 0 0 2px rgba(79, 172, 254, 0.22) !important;
                }
            `;
            iframeDoc.head.appendChild(styleElement);
        }
    }

    // 聚焦元素并设置光标位置
    element.focus();

    // 设置光标位置
    try {
        if (clickEvent) {
            // 如果有点击事件，尝试根据点击位置设置光标
            const range = element.ownerDocument.createRange();
            const selection = element.ownerDocument.getSelection();

            // 使用点击位置设置光标
            if (element.ownerDocument.caretRangeFromPoint) {
                const clickRange = element.ownerDocument.caretRangeFromPoint(clickEvent.clientX, clickEvent.clientY);
                if (clickRange && element.contains(clickRange.startContainer)) {
                    selection.removeAllRanges();
                    selection.addRange(clickRange);
                } else {
                    // 如果点击位置无效，设置到文本末尾
                    range.selectNodeContents(element);
                    range.collapse(false);
                    selection.removeAllRanges();
                    selection.addRange(range);
                }
            } else {
                // 浏览器不支持caretRangeFromPoint，设置到文本末尾
                range.selectNodeContents(element);
                range.collapse(false);
                selection.removeAllRanges();
                selection.addRange(range);
            }
        } else {
            // 没有点击事件，设置到文本末尾
            const range = element.ownerDocument.createRange();
            const selection = element.ownerDocument.getSelection();
            range.selectNodeContents(element);
            range.collapse(false);
            selection.removeAllRanges();
            selection.addRange(range);
        }
    } catch (error) {
        // 光标设置失败，至少确保元素获得焦点
        element.focus();
    }

    // 添加键盘事件监听
    element.addEventListener('keydown', handleDirectEditKeydown);
    element.addEventListener('blur', handleDirectEditBlur);
    element.addEventListener('input', handleDirectEditInput);
}

// 处理直接编辑的键盘事件
function handleDirectEditKeydown(e) {
    // Text deletion, undo and Chinese IME confirmation belong to the native editor.
    e.stopPropagation();
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === 'Enter' && !e.shiftKey) {
        // Enter键完成编辑
        e.preventDefault();
        finishDirectEdit(true);
    } else if (e.key === 'Escape') {
        // ESC键取消编辑
        e.preventDefault();
        finishDirectEdit(false);
        setMode('preview');
    }
}

// 处理直接编辑失去焦点
function handleDirectEditBlur(e) {
    const active = currentInlineEditor;
    if (!active || active.element !== e.target || active.element.contains(e.relatedTarget)) return;
    queueMicrotask(() => {
        if (currentInlineEditor === active && active.element.ownerDocument.activeElement !== active.element) {
            finishDirectEdit(true);
        }
    });
}

// 处理直接编辑输入事件
function handleDirectEditInput(e) {
    // 可以在这里添加实时预览更新逻辑
}

// 完成直接编辑
function finishDirectEdit(save = true) {
    if (!currentInlineEditor) return;

    const element = currentInlineEditor.element;
    const originalText = currentInlineEditor.originalText;
    const originalHTML = currentInlineEditor.originalHTML;
    const newText = element.textContent;

    // 移除事件监听器
    element.removeEventListener('keydown', handleDirectEditKeydown);
    element.removeEventListener('blur', handleDirectEditBlur);
    element.removeEventListener('input', handleDirectEditInput);

    // 恢复元素状态
    if (currentInlineEditor.editable == null) element.removeAttribute('contenteditable');
    else element.setAttribute('contenteditable', currentInlineEditor.editable);
    element.classList.remove('direct-editing');
    currentInlineEditor = null;

    if (save && newText !== originalText) {
        // 保存更改
        saveDirectEdit(element, newText);
    } else if (!save && element.innerHTML !== originalHTML) {
        element.innerHTML = originalHTML;
        initQuickEditElementSelection();
    }

    // 结束文字编辑后同步清理当前元素的选择框与手柄，避免布局边框残留
    if (selectedQuickEditElement === element) {
        deselectQuickEditElement({ keepAiPopover: typeof isQuickAiPopoverVisible === 'function' && isQuickAiPopoverVisible() });
    }

}

// Serialize saves for the same logical slide. Each request uses the digest
// returned by the previous one, even when users switch text very quickly.
const quickEditWrites = new WeakMap();
const failedQuickEdits = new WeakSet();

async function flushQuickEditsForBatch() {
    if (currentInlineEditor) finishDirectEdit(true);
    if (typeof saveQuickEditTimeout !== 'undefined' && saveQuickEditTimeout) {
        clearTimeout(saveQuickEditTimeout);
        saveQuickEditTimeout = null;
        doSaveQuickEditChanges();
    }
    // A second edit may already be queued behind the first request for this page.
    let pending;
    do {
        pending = slidesData.map(page => quickEditWrites.get(page));
        await Promise.all(pending);
    } while (slidesData.some((page, index) => quickEditWrites.get(page) !== pending[index]));
    const failed = slidesData.findIndex(page => failedQuickEdits.has(page));
    if (failed !== -1) throw new Error('快速编辑尚未保存，请先保存第 ' + (failed + 1) + ' 页再试');
}

function persistQuickEdit(slide, html) {
    const previous = quickEditWrites.get(slide) || Promise.resolve();
    const next = previous.then(async () => {
        const index = slidesData.indexOf(slide);
        if (index < 0) return;
        await saveSingleSlideToServer(index, html, { slideData: slide, isUserEdited: true });
    }).catch(error => {
        failedQuickEdits.add(slide);
        if (typeof showNotification === 'function') showNotification('保存失败：' + error.message, 'error');
    });
    quickEditWrites.set(slide, next);
    return next;
}

// 保存直接编辑
function saveDirectEdit(element, newText) {
    if (!element || newText === undefined) return;

    // 获取更新后的HTML内容
    const slideFrame = document.getElementById('slideFrame');
    if (slideFrame && slideFrame.contentDocument) {
        const updatedHtml = getCleanSlideHtmlForQuickEdit({
            slideFrame,
            stripQuickAiIds: true
        });
        if (typeof syncIframeCurrentContent === 'function') {
            syncIframeCurrentContent(slideFrame, updatedHtml);
        }

        // 更新幻灯片数据
        if (typeof slidesData !== 'undefined' && slidesData[currentSlideIndex]) {
            slidesData[currentSlideIndex].html_content = updatedHtml;
            slidesData[currentSlideIndex].is_user_edited = true;

            // 更新代码编辑器
            if (typeof codeMirrorEditor !== 'undefined' && codeMirrorEditor && typeof isCodeMirrorInitialized !== 'undefined' && isCodeMirrorInitialized) {
                codeMirrorEditor.setValue(updatedHtml);
            } else {
                const codeEditor = document.getElementById('codeEditor');
                if (codeEditor) {
                    codeEditor.value = updatedHtml;
                }
            }

            // 更新缩略图
            const thumbnailIframe = document.querySelectorAll('.slide-thumbnail .slide-preview iframe')[currentSlideIndex];
            if (thumbnailIframe && typeof setSafeIframeContent === 'function') {
                setSafeIframeContent(thumbnailIframe, updatedHtml);
            }

            // 只保存当前编辑的幻灯片，而不是保存所有幻灯片
            // 这样可以避免在生成过程中覆盖其他正在生成的幻灯片
            if (typeof saveSingleSlideToServer === 'function') {
                persistQuickEdit(slidesData[currentSlideIndex], updatedHtml);
            }
        }
    }
}

