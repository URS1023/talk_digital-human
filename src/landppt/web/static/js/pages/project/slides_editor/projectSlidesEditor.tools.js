// 图片上传相关函数
        function triggerImageUpload() {
            if (visibleChat?.composer.uploading) {
                showNotification('正在上传中，请稍候...', 'warning');
                return;
            }
            showImageSelectMenu();
        }

        // 初始化图片上传功能
        function initImageUpload() {
            const fileInput = document.getElementById('aiImageFileInput');
            const uploadBtn = document.getElementById('aiImageUploadBtn');
            const inputContainer = document.querySelector('.ai-input-container');



            if (!fileInput || !uploadBtn || !inputContainer) {
                return;
            }

            // 文件选择处理
            fileInput.addEventListener('change', handleFileSelect);

            // 拖拽事件处理 - 使用重命名的函数避免冲突
            inputContainer.addEventListener('dragenter', handleImageDragEnter);
            inputContainer.addEventListener('dragover', handleImageDragOver);
            inputContainer.addEventListener('dragleave', handleImageDragLeave);
            inputContainer.addEventListener('drop', handleImageFileDrop);

            // 阻止默认拖拽行为
            ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
                inputContainer.addEventListener(eventName, preventImageDefaults, false);
            });


        }

        // 检查是否为文件拖拽
        function isFileDrag(e) {
            return e.dataTransfer &&
                e.dataTransfer.types &&
                (e.dataTransfer.types.includes('Files') ||
                    e.dataTransfer.types.includes('application/x-moz-file'));
        }

        function preventImageDefaults(e) {
            // 只处理文件拖拽，不影响其他拖拽操作
            if (isFileDrag(e)) {
                e.preventDefault();
                e.stopPropagation();
            }
        }

        function handleImageDragEnter(e) {
            if (isFileDrag(e)) {
                e.preventDefault();
                const inputContainer = document.querySelector('.ai-input-container');
                inputContainer.classList.add('drag-over');
            }
        }

        function handleImageDragOver(e) {
            if (isFileDrag(e)) {
                e.preventDefault();
                e.dataTransfer.dropEffect = 'copy';
            }
        }

        function handleImageDragLeave(e) {
            if (isFileDrag(e)) {
                // 检查是否真的离开了容器区域
                const inputContainer = document.querySelector('.ai-input-container');
                const rect = inputContainer.getBoundingClientRect();
                const x = e.clientX;
                const y = e.clientY;

                if (x < rect.left || x > rect.right || y < rect.top || y > rect.bottom) {
                    inputContainer.classList.remove('drag-over');
                }
            }
        }

        function handleImageFileDrop(e) {
            // 总是阻止默认行为
            e.preventDefault();
            e.stopPropagation();

            const inputContainer = document.querySelector('.ai-input-container');
            inputContainer.classList.remove('drag-over');

            if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                const files = e.dataTransfer.files;

                // 过滤出图片文件
                const imageFiles = Array.from(files).filter(file => file.type.startsWith('image/'));

                if (imageFiles.length > 0) {
                    handleFiles(imageFiles);
                    showNotification(`检测到 ${imageFiles.length} 张图片，正在上传...`, 'info');
                } else {
                    showNotification('请拖拽图片文件到此区域', 'warning');
                }
            } else {
                showNotification('拖拽失败，请重试', 'error');
            }
        }

        function handleFileSelect(e) {
            const files = Array.from(e.target.files);
            e.target.value = '';
            handleFiles(files);
        }

        function handleFiles(files) {
            if (visibleChat?.composer.uploading) {
                showNotification('正在上传中，请稍候...', 'warning');
                return;
            }

            // 支持的图片格式
            const supportedTypes = [
                'image/jpeg', 'image/jpg', 'image/png', 'image/gif',
                'image/webp', 'image/bmp', 'image/x-ms-bmp', 'image/x-bmp', 'image/svg+xml'
            ];

            const validFiles = [];
            const errors = [];

            Array.from(files).forEach(file => {
                // 验证文件类型
                if (!supportedTypes.includes(file.type.toLowerCase())) {
                    errors.push(`${file.name}: 不支持的图片格式 (${file.type})`);
                    return;
                }

                // 验证文件大小 (10MB)
                if (file.size > 10 * 1024 * 1024) {
                    errors.push(`${file.name}: 文件大小超过10MB限制 (${formatFileSize(file.size)})`);
                    return;
                }

                // 验证文件名
                if (file.name.length > 100) {
                    errors.push(`${file.name}: 文件名过长，请使用较短的文件名`);
                    return;
                }

                validFiles.push(file);
            });

            // 显示错误信息
            if (errors.length > 0) {
                const errorMessage = '以下文件无法上传：\n' + errors.join('\n');
                showNotification(errorMessage, 'error');
            }

            if (validFiles.length === 0) {
                if (errors.length === 0) {
                    showNotification('没有选择有效的图片文件', 'warning');
                }
                return;
            }

            // 检查是否超过最大上传数量
            const maxImages = 10;
            if (uploadedImages.length + validFiles.length > maxImages) {
                showNotification(`最多只能上传${maxImages}张图片，当前已有${uploadedImages.length}张`, 'warning');
                return;
            }

            // 上传文件
            uploadFiles(validFiles);
        }

        // Keep the original file for the gallery. The model accepts raster
        // images only, so prepare a bounded copy without inserting SVG markup.
        async function editorReferenceData(file) {
            const source = new Image();
            const blobUrl = URL.createObjectURL(file);
            try {
                await new Promise((resolve, reject) => {
                    source.onload = resolve;
                    source.onerror = () => reject(new Error('图片已损坏或格式不支持，请重新选择'));
                    source.src = blobUrl;
                });
                const width = source.naturalWidth;
                const height = source.naturalHeight;
                if (!width || !height || width * height > 32000000 || Math.max(width, height) > 32768) {
                    throw new Error('图片尺寸过大或无效，请缩小后再试');
                }
                if (!/^(?:image\/(?:svg\+xml|(?:x-(?:ms-)?)?bmp))$/i.test(file.type)) {
                    return await readFileAsDataUrl(file);
                }
                const scale = Math.min(1, 2048 / Math.max(width, height));
                const canvas = document.createElement('canvas');
                canvas.width = Math.max(1, Math.round(width * scale));
                canvas.height = Math.max(1, Math.round(height * scale));
                const context = canvas.getContext('2d');
                if (!context) throw new Error('无法转换参考图片，请另存为 PNG 后重试');
                context.drawImage(source, 0, 0, canvas.width, canvas.height);
                const copy = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
                if (!copy || copy.size > 12 * 1024 * 1024) {
                    throw new Error('转换后的参考图过大，请缩小后再试');
                }
                return await readFileAsDataUrl(copy);
            } finally {
                URL.revokeObjectURL(blobUrl);
            }
        }

        async function uploadFiles(files) {
            if (files.length === 0) return;

            const composer = visibleChat?.composer;
            if (!composer || composer.uploading) return;
            composer.uploading = true;
            showUploadProgress(true);

            try {
                let addedCount = 0;
                for (let i = 0; i < files.length; i++) {
                    const file = files[i];
                    if (visibleChat?.composer === composer) updateUploadProgress((i / files.length) * 100, `上传中 ${i + 1}/${files.length}: ${file.name}`);

                    let dataUrl;
                    try {
                        dataUrl = await editorReferenceData(file);
                    } catch (error) {
                        showNotification(file.name + '：' + (error.message || '无法读取图片，请重新选择'), 'error');
                        continue;
                    }

                    const result = await uploadSingleFile(file);
                    // A failed gallery write must not discard the local reference.
                    const image = result.success ? result.data : {
                        id: null, name: file.name, size: file.size, url: '', file,
                    };
                    addUploadedImage({ ...image, dataUrl }, composer.images);
                    addedCount++;
                    if (!result.success && visibleChat?.composer === composer) {
                        showNotification('上传失败，已改用本地图片参与对话：' + file.name, 'warning');
                    }
                }

                if (visibleChat?.composer !== composer) return;
                updateUploadProgress(100, '上传完成');

                if (addedCount > 0) {
                    showNotification(`已添加 ${addedCount} 张图片`, 'success');
                } else {
                    showNotification('未能添加图片，请重试', 'error');
                }

            } catch (error) {
                showNotification('上传失败，请重试', 'error');
            } finally {
                composer.uploading = false;
                if (visibleChat?.composer === composer) showUploadProgress(false);
            }
        }

        async function uploadSingleFile(file) {
            const formData = new FormData();
            formData.append('file', file);
            formData.append('title', file.name.split('.')[0]);
            formData.append('description', `AI编辑助手上传的图片: ${file.name}`);
            formData.append('category', 'ai_assistant');
            formData.append('tags', 'ai_assistant,ppt_edit');

            try {
                const response = await fetch('/api/image/upload', {
                    method: 'POST',
                    body: formData
                });

                const result = await response.json();

                if (result.success) {
                    // 获取图片的绝对URL
                    const imageUrl = await getImageAbsoluteUrl(result.image_id);
                    return {
                        success: true,
                        data: {
                            id: result.image_id,
                            name: file.name,
                            size: file.size,
                            url: imageUrl,
                            file: file
                        }
                    };
                } else {
                    return {
                        success: false,
                        message: result.message || '上传失败'
                    };
                }
            } catch (error) {
                return {
                    success: false,
                    message: '网络错误'
                };
            }
        }

        async function getImageAbsoluteUrl(imageId) {
            try {
                const response = await fetch(`/api/image/${imageId}/info`);
                const result = await response.json();

                if (result.success && result.image_info) {
                    return `/api/image/view/${encodeURIComponent(imageId)}`;
                } else {
                    // 如果获取失败，使用默认的URL格式
                    return `${window.location.origin}/api/image/view/${encodeURIComponent(imageId)}`;
                }
            } catch (error) {
                return `${window.location.origin}/api/image/view/${encodeURIComponent(imageId)}`;
            }
        }

        function showUploadProgress(show) {
            const progressDiv = document.getElementById('aiUploadProgress');
            if (!progressDiv) return;
            progressDiv.style.display = show ? 'block' : 'none';

            if (!show) {
                updateUploadProgress(0, '');
            }
        }

        function updateUploadProgress(percent, text) {
            const progressFill = document.getElementById('aiProgressFill');
            const progressText = document.getElementById('aiProgressText');

            progressFill.style.width = `${percent}%`;
            progressText.textContent = text;
        }

        function addUploadedImage(imageData, target = uploadedImages) {
            target.push(imageData);
            if (target === uploadedImages) renderUploadedImages();
        }

        function renderUploadedImages() {
            const container = document.getElementById('aiUploadedImages');
            const uploadBtn = document.getElementById('aiImageUploadBtn');

            if (!container || !uploadBtn) return;
            container.innerHTML = '';

            // 更新上传按钮状态
            if (uploadedImages.length === 0) {
                uploadBtn.classList.remove('has-images');
                uploadBtn.removeAttribute('data-count');
                return;
            } else {
                uploadBtn.classList.add('has-images');
                uploadBtn.setAttribute('data-count', uploadedImages.length);
            }

            uploadedImages.forEach((image, index) => {
                const imageDiv = document.createElement('div');
                imageDiv.className = 'ai-uploaded-image';
                const previewBtn = document.createElement('button');
                previewBtn.type = 'button';
                previewBtn.className = 'editor-image-preview';
                previewBtn.title = `${image.name} (${formatFileSize(image.size)}) - 点击查看大图`;
                previewBtn.setAttribute('aria-label', '预览图片 ' + image.name);
                previewBtn.addEventListener('click', () => showImagePreview(image));

                // 创建图片预览
                const img = document.createElement('img');
                // Reuse the data URL read for the model instead of leaking a blob URL per render.
                img.src = image.dataUrl || image.url;
                img.alt = image.name;

                // 创建删除按钮
                const removeBtn = document.createElement('button');
                removeBtn.className = 'ai-image-remove';
                removeBtn.type = 'button';
                removeBtn.setAttribute('aria-label', '移除图片 ' + image.name);
                removeBtn.textContent = '×';
                removeBtn.onclick = (e) => {
                    e.stopPropagation();
                    removeUploadedImage(index);
                };

                // 创建信息显示
                const infoDiv = document.createElement('div');
                infoDiv.className = 'ai-image-info';
                infoDiv.textContent = formatFileSize(image.size);

                previewBtn.appendChild(img);
                imageDiv.appendChild(previewBtn);
                imageDiv.appendChild(removeBtn);
                imageDiv.appendChild(infoDiv);

                container.appendChild(imageDiv);
            });
        }

        function removeUploadedImage(index) {
            if (index >= 0 && index < uploadedImages.length) {
                uploadedImages.splice(index, 1);
                renderUploadedImages();
                showNotification('图片已移除', 'info');
            }
        }



        function formatFileSize(bytes) {
            if (bytes === 0) return '0 B';
            const k = 1024;
            const sizes = ['B', 'KB', 'MB', 'GB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
        }

        function clearUploadedImages() {
            uploadedImages.length = 0;
            renderUploadedImages();
        }



        // Attach binary image content separately from the human-readable message.
        function autoEmbedUploadedImages(message) { return message; }

        // 获取所有已上传的图片信息
        function getAllUploadedImages(images = uploadedImages) {
            return images.map(image => ({
                name: image.name,
                // 视觉模式优先使用 dataUrl，避免外部模型无法访问私有URL
                url: image.dataUrl || (image.id && !image.url?.startsWith('data:') ? '/api/image/view/' + encodeURIComponent(image.id) : image.url || ''),
                size: image.size > 0 ? formatFileSize(image.size) : '未知大小',
                id: image.id
            }));
        }

        let visionCaptureError = '';
        // 捕获当前幻灯片截图
        async function captureSlideScreenshot({ index = currentSlideIndex, source, onLayout } = {}) {

            visionCaptureError = '';
            try {
                if (!slidesData[index]) throw new Error('请先选择一个幻灯片');
                return await withSlideCaptureFrame(index, async (renderer, doc) => {
                    if (onLayout) onLayout(inspectRenderedPage(doc));
                    const canvas = await renderer(doc.body, {
                        width: 1280, height: 720, windowWidth: 1280, windowHeight: 720,
                        scrollX: 0, scrollY: 0, x: 0, y: 0, scale: 1,
                        useCORS: true, allowTaint: false, backgroundColor: '#ffffff', logging: false
                    });
                    return canvas.toDataURL('image/jpeg', 0.8);
                }, source);
            } catch (error) {
                console.error('captureSlideScreenshot failed:', error);
                visionCaptureError = error?.name === 'SecurityError'
                    ? '当前页包含无法读取的资源，请检查图片权限后重试'
                    : /截图组件|当前页尚未就绪|页面已切换|请先选择/.test(error?.message || '')
                        ? error.message : '当前页截图失败，请稍后重试';
                return null;
            }
        }



        // 全屏图片预览相关函数
        function showImagePreview(image) {
            currentPreviewImage = image;

            const overlay = document.getElementById('imagePreviewOverlay');
            const title = document.getElementById('imagePreviewTitle');
            const details = document.getElementById('imagePreviewDetails');
            const img = document.getElementById('imagePreviewImg');
            const loading = document.getElementById('imagePreviewLoading');

            // 显示遮罩层
            overlay.style.display = 'flex';

            // 设置图片信息
            title.textContent = image.name;
            details.textContent = `大小: ${formatFileSize(image.size)} | 发送消息时自动包含此图片`;

            // 显示加载状态
            loading.style.display = 'block';
            img.style.display = 'none';

            // 加载图片
            img.onload = function () {
                loading.style.display = 'none';
                img.style.display = 'block';
            };

            img.onerror = function () {
                loading.style.display = 'none';
                img.style.display = 'block';
                img.src = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjIwMCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48cmVjdCB3aWR0aD0iMTAwJSIgaGVpZ2h0PSIxMDAlIiBmaWxsPSIjZGRkIi8+PHRleHQgeD0iNTAlIiB5PSI1MCUiIGZvbnQtZmFtaWx5PSJBcmlhbCwgc2Fucy1zZXJpZiIgZm9udC1zaXplPSIxNCIgZmlsbD0iIzk5OSIgdGV4dC1hbmNob3I9Im1pZGRsZSIgZHk9Ii4zZW0iPuWbvueJh+WKoOi9veWksei0pTwvdGV4dD48L3N2Zz4=';
            };

            // 设置图片源
            img.src = image.dataUrl || image.url;

            // 阻止页面滚动
            document.body.style.overflow = 'hidden';
        }

        function closeImagePreview() {
            const overlay = document.getElementById('imagePreviewOverlay');
            overlay.style.display = 'none';
            currentPreviewImage = null;
            window.currentPreviewOwner = null;
            window.currentPreviewNativeIndex = null;

            // 恢复页面滚动
            document.body.style.overflow = '';
        }

        function downloadCurrentImage() {
            if (!currentPreviewImage) return;

            const link = document.createElement('a');
            link.href = currentPreviewImage.dataUrl || currentPreviewImage.url;
            link.download = currentPreviewImage.name;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);

            showNotification(`开始下载: ${currentPreviewImage.name}`, 'success');
        }



        async function removeCurrentImage() {
            if (!currentPreviewImage) return;

            if (window.currentPreviewOwner === 'native_dialog') {
                const idx = Number(window.currentPreviewNativeIndex);
                if (Number.isInteger(idx) && idx >= 0) {
                    if (await Notify.confirm(`确定要移除图片 "${currentPreviewImage.name}" 吗？`, { danger: true })) {
                        removeNativeUploadedImage(idx);
                        closeImagePreview();
                    }
                }
                return;
            }

            const index = uploadedImages.indexOf(currentPreviewImage);
            if (index !== -1) {
                if (await Notify.confirm(`确定要删除图片 "${currentPreviewImage.name}" 吗？`, { danger: true })) {
                    removeUploadedImage(index);
                    closeImagePreview();
                }
            }
        }

        // 键盘事件处理
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && currentPreviewImage) {
                closeImagePreview();
            }
        });

        // 点击遮罩层关闭预览
        document.addEventListener('click', function (e) {
            if (e.target.id === 'imagePreviewOverlay') {
                closeImagePreview();
            }
        });

        // 图片选择菜单相关函数
