// Extracted share/export helpers for project slides editor.

let pptxExportInProgress = false;
let pptxExportPollingTimer = null;

let pdfExportInProgress = false;
let pdfExportPollingTimer = null;

async function exportToPDF() {
    if (pdfExportInProgress) {
        showNotification('PDF导出正在进行中，请稍候...', 'warning');
        return;
    }

    pdfExportInProgress = true;
    const progressToast = showProgressToast('正在准备PDF导出任务...');
    updateProgressToast(progressToast, '正在准备导出文件...', 10);

    try {
        // 使用新的异步导出端点
        const response = await fetch(`/api/projects/${window.landpptEditorConfig.projectId}/export/pdf/async`, {
            method: 'POST'
        });

        if (!response.ok) {
            throw new Error(`服务返回异常(${response.status})`);
        }

        const contentType = response.headers.get('content-type') || '';
        let data = {};
        if (contentType.includes('application/json')) {
            data = await response.json();
        } else {
            throw new Error('服务器返回了未知的响应格式。');
        }

        if ((data.status === 'processing' || data.status === 'queued' || data.status === 'pending') && data.task_id) {
            const slideCount = data.slide_count || '多个';
            updateProgressToast(progressToast, `PDF生成任务已启动（共${slideCount}页），正在后台处理...`, 15);
            await trackPdfExportTask(data.task_id, progressToast);
        } else if (data.status === 'already_processing' && data.task_id) {
            updateProgressToast(progressToast, '已有PDF任务在处理中，正在跟踪进度...', 20);
            await trackPdfExportTask(data.task_id, progressToast);
        } else if (data.download_url) {
            updateProgressToast(progressToast, '生成完成，正在下载...', 100);
            triggerFileDownload(data.download_url);
            closeProgressToast(progressToast);
            showNotification('PDF生成完成，正在下载...', 'success');
        } else {
            throw new Error(data.error || data.message || 'PDF导出请求未能启动。');
        }
    } catch (error) {
        console.error('PDF export error:', error);
        clearPdfExportPolling();
        closeProgressToast(progressToast);
        showNotification(`PDF导出失败: ${error.message || error}`, 'error');
    } finally {
        pdfExportInProgress = false;
        clearPdfExportPolling();
    }
}

function clearPdfExportPolling() {
    if (pdfExportPollingTimer) {
        clearTimeout(pdfExportPollingTimer);
        pdfExportPollingTimer = null;
    }
}

async function trackPdfExportTask(taskId, progressToast) {
    return new Promise((resolve, reject) => {
        const pollInterval = 2000;
        const maxAttempts = 1800; // 1 hour max wait (1800 * 2s)
        let attempts = 0;

        const poll = async () => {
            attempts += 1;
            try {
                const response = await fetch(`/api/landppt/tasks/${taskId}`);
                if (!response.ok) {
                    throw new Error(`任务状态查询失败(${response.status})`);
                }

                const data = await response.json();

                if (data.status === 'completed' && data.result && data.result.success) {
                    updateProgressToast(progressToast, 'PDF生成完成，正在准备下载...', 100);
                    clearPdfExportPolling();
                    setTimeout(() => closeProgressToast(progressToast), 400);
                    const downloadUrl = data.download_url || `/api/landppt/tasks/${taskId}/download`;
                    triggerFileDownload(downloadUrl);
                    showNotification('PDF生成完成，正在下载...', 'success');
                    resolve();
                    return;
                }

                if (data.status === 'failed') {
                    const errorMessage = data.error || (data.result && data.result.error) || 'PDF生成失败';
                    throw new Error(errorMessage);
                }

                // 显示进度信息
                const statusTextMap = {
                    pending: '任务已排队，等待开始...',
                    running: '正在生成PDF，请稍候...',
                };
                const message = statusTextMap[data.status] || 'PDF生成进行中，请稍候...';

                // 计算进度：使用服务器报告的进度（如果有）
                let progressValue = 15;
                if (typeof data.progress === 'number' && data.progress > 0) {
                    // 服务器返回的是0-100的进度
                    progressValue = Math.min(95, Math.round(15 + data.progress * 0.8));
                } else {
                    // 没有进度信息时，基于尝试次数估算
                    progressValue = Math.min(95, 15 + Math.round((attempts / 30) * 60));
                }

                updateProgressToast(progressToast, message, progressValue);
            } catch (pollError) {
                clearPdfExportPolling();
                reject(pollError);
                return;
            }

            if (attempts >= maxAttempts) {
                clearPdfExportPolling();
                reject(new Error('等待PDF生成超时，请稍后重试。'));
                return;
            }

            pdfExportPollingTimer = setTimeout(poll, pollInterval);
        };

        pdfExportPollingTimer = setTimeout(poll, pollInterval);
    });
}



function exportToPDFClientSide() {
    // 显示提示信息
    // showNotification('正在打开客户端PDF导出页面...', 'info');

    // 打开客户端PDF导出页面（原html2pdf.js方式）
    // window.open(`/api/projects/${window.landpptEditorConfig.projectId}/export/pdf?fallback=true`, '_blank');
}

async function exportToPPTX() {
    if (pptxExportInProgress) {
        showNotification('PPTX导出正在进行中，请稍候...', 'warning');
        return;
    }

    pptxExportInProgress = true;
    const progressToast = showProgressToast('正在准备PPTX导出任务...');
    updateProgressToast(progressToast, '正在准备导出文件...', 10);

    try {
        const response = await fetch(`/api/projects/${window.landpptEditorConfig.projectId}/export/pptx`);
        if (!response.ok) {
            throw new Error(`服务返回异常(${response.status})`);
        }

        const contentType = response.headers.get('content-type') || '';
        let data = {};
        if (contentType.includes('application/json')) {
            data = await response.json();
        } else {
            throw new Error('服务器返回了未知的响应格式。');
        }

        if ((data.status === 'processing' || data.status === 'queued' || data.status === 'pending') && data.task_id) {
            updateProgressToast(progressToast, 'PPTX转换任务已启动，正在后台处理...', 20);
            await trackPptxExportTask(data.task_id, progressToast);
        } else if (data.download_url) {
            updateProgressToast(progressToast, '转换完成，正在下载...', 100);
            triggerFileDownload(data.download_url);
            closeProgressToast(progressToast);
            showNotification('PPTX转换完成，正在下载...', 'success');
        } else {
            throw new Error(data.error || data.message || 'PPTX导出请求未能启动。');
        }
    } catch (error) {
        console.error('PPTX export error:', error);
        clearPptxExportPolling();
        closeProgressToast(progressToast);
        showNotification(`PPTX导出失败: ${error.message || error}`, 'error');
    } finally {
        pptxExportInProgress = false;
        clearPptxExportPolling();
    }
}

function clearPptxExportPolling() {
    if (pptxExportPollingTimer) {
        clearTimeout(pptxExportPollingTimer);
        pptxExportPollingTimer = null;
    }
}

async function trackPptxExportTask(taskId, progressToast, options = {}) {
    return new Promise((resolve, reject) => {
        const pollInterval = 2000;
        const maxAttempts = 3000;
        let attempts = 0;
        const startProgress = Number.isFinite(options.startProgress) ? options.startProgress : 20;
        const maxInProgress = Number.isFinite(options.maxInProgress) ? options.maxInProgress : 95;

        const poll = async () => {
            attempts += 1;
            try {
                const response = await fetch(`/api/landppt/tasks/${taskId}`);
                if (!response.ok) {
                    throw new Error(`任务状态查询失败(${response.status})`);
                }

                const data = await response.json();

                if (data.status === 'completed' && data.result && data.result.success) {
                    updateProgressToast(progressToast, '转换完成，正在准备下载...', 100);
                    clearPptxExportPolling();
                    setTimeout(() => closeProgressToast(progressToast), 400);
                    const downloadUrl = data.download_url || `/api/landppt/tasks/${taskId}/download`;
                    triggerFileDownload(downloadUrl);
                    showNotification('PPTX转换完成，正在下载...', 'success');
                    resolve();
                    return;
                }

                if (data.status === 'failed') {
                    const errorMessage = data.error || (data.result && data.result.error) || 'PPTX转换失败';
                    throw new Error(errorMessage);
                }

                const statusTextMap = {
                    pending: options.pendingMessage || '任务已排队，等待开始...',
                    running: options.runningMessage || '正在转换PPTX，请稍候...',
                };
                const message = data.message
                    || (data.metadata && data.metadata.progress_message)
                    || statusTextMap[data.status]
                    || options.defaultMessage
                    || '转换任务进行中，请稍候...';

                let progressValue = startProgress + Math.round((attempts / maxAttempts) * Math.max(1, maxInProgress - startProgress));
                if (typeof data.progress === 'number') {
                    const reported = Math.round(data.progress);
                    progressValue = Math.max(startProgress, Math.min(maxInProgress, reported));
                }
                progressValue = Math.min(maxInProgress, progressValue);

                updateProgressToast(progressToast, message, progressValue);
            } catch (pollError) {
                clearPptxExportPolling();
                reject(pollError);
                return;
            }

            if (attempts >= maxAttempts) {
                clearPptxExportPolling();
                reject(new Error('等待PPTX转换超时，请稍后重试。'));
                return;
            }

            pptxExportPollingTimer = setTimeout(poll, pollInterval);
        };

        pptxExportPollingTimer = setTimeout(poll, pollInterval);
    });
}

function triggerFileDownload(url) {
    const link = document.createElement('a');
    link.href = url;
    link.download = '';
    link.style.display = 'none';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}

// 将HTML页面转换为图片并导出为PPTX（使用后端Playwright截图）
async function exportToPPTXAsImages() {
    if (pptxExportInProgress) {
        showNotification('PPTX导出正在进行中，请稍候...', 'warning');
        return;
    }

    pptxExportInProgress = true;
    const progressToast = showProgressToast('正在准备图片导出...');

    try {
        // 使用slidesData数组
        if (!slidesData || slidesData.length === 0) {
            throw new Error('未找到幻灯片内容');
        }

        updateProgressToast(progressToast, `正在准备 ${slidesData.length} 张幻灯片...`, 10);

        // 提取每张幻灯片的HTML内容
        const slides = slidesData.map((slide, index) => ({
            index: index,
            html_content: slide.html_content,
            title: slide.title || `幻灯片 ${index + 1}`
        }));

        updateProgressToast(progressToast, '正在发送到服务器进行高质量渲染...', 20);

        // 发送HTML内容到后端，让后端使用Playwright进行截图和生成PPTX
        const response = await fetch(`/api/projects/${window.landpptEditorConfig.projectId}/export/pptx-images`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                slides: slides
            })
        });

        if (!response.ok) {
            throw new Error(`服务返回异常(${response.status})`);
        }

        const contentType = response.headers.get('content-type') || '';
        let data = {};
        if (contentType.includes('application/json')) {
            data = await response.json();
        } else {
            throw new Error('服务器返回了未知的响应格式。');
        }

        if ((data.status === 'processing' || data.status === 'queued' || data.status === 'pending') && data.task_id) {
            updateProgressToast(progressToast, '图片PPTX生成任务已启动，正在后台处理...', 25);
            await trackPptxExportTask(data.task_id, progressToast, {
                startProgress: 25,
                maxInProgress: 97,
                pendingMessage: '图片导出任务已排队，等待开始...',
                runningMessage: '正在渲染幻灯片图片并生成PPTX...',
                defaultMessage: '图片导出任务进行中，请稍候...'
            });
        } else if (data.download_url) {
            updateProgressToast(progressToast, '转换完成，正在下载...', 100);
            triggerFileDownload(data.download_url);
            closeProgressToast(progressToast);
            showNotification('PPTX转换完成，正在下载...', 'success');
        } else {
            throw new Error(data.error || data.message || 'PPTX导出请求未能启动。');
        }

    } catch (error) {
        console.error('PPTX image export error:', error);
        clearPptxExportPolling();
        closeProgressToast(progressToast);
        showNotification(`图片导出失败: ${error.message || error}`, 'error');
    } finally {
        pptxExportInProgress = false;
        clearPptxExportPolling();
    }
}


async function downloadHTML() {
    showNotification('正在生成HTML文件包...', 'info');

    try {
        // 先取回文件再触发下载，保证提示顺序与实际一致
        const response = await fetch(`/api/projects/${window.landpptEditorConfig.projectId}/export/html`);
        if (!response.ok) {
            let detail = `服务返回异常(${response.status})`;
            try {
                const data = await response.json();
                if (data && data.detail) detail = data.detail;
            } catch (e) { /* 非JSON响应 */ }
            throw new Error(detail);
        }

        const blob = await response.blob();

        // 从Content-Disposition中解析文件名
        let filename = 'PPT.zip';
        const disposition = response.headers.get('content-disposition') || '';
        const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i);
        if (utf8Match) {
            filename = decodeURIComponent(utf8Match[1]);
        }

        const url = URL.createObjectURL(blob);
        const downloadLink = document.createElement('a');
        downloadLink.href = url;
        downloadLink.download = filename;
        downloadLink.style.display = 'none';
        document.body.appendChild(downloadLink);
        downloadLink.click();
        document.body.removeChild(downloadLink);
        URL.revokeObjectURL(url);

        showNotification('HTML文件包已生成，开始下载', 'success');
    } catch (error) {
        console.error('HTML export error:', error);
        showNotification(`HTML导出失败: ${error.message || error}`, 'error');
    }
}

function showNotification(message, type = 'info') {
    // 统一委托给共享通知组件
    Notify.toast(message, { type });
}

function exportSingleSlideHTML() {
    hideContextMenu();
    if (contextMenuSlideIndex >= 0 && contextMenuSlideIndex < slidesData.length) {
        const slide = slidesData[contextMenuSlideIndex];
        if (slide && slide.html_content) {
            // Create a blob with the HTML content
            const blob = new Blob([slide.html_content], { type: 'text/html' });

            // Create download link
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `slide_${contextMenuSlideIndex + 1}_${slide.title || 'untitled'}.html`;

            // Trigger download
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);

            // Clean up
            URL.revokeObjectURL(url);

            Notify.success(`第${contextMenuSlideIndex + 1}页已导出为HTML文件`);
        } else {
            Notify.warning('该幻灯片没有可导出的HTML内容');
        }
    }
}

function showShareDialog() {
    // Keep dirty editor state in this tab. Only an explicit publish in the manager creates a link.
    const project = window.landpptEditorConfig?.projectId;
    if (!project) {
        showNotification('课件尚未保存，请先保存再管理分享', 'warning');
        return;
    }
    const query = new URLSearchParams({ kind: 'landppt', id: project });
    window.open('/distribution?' + query.toString(), '_blank', 'noopener');
}
