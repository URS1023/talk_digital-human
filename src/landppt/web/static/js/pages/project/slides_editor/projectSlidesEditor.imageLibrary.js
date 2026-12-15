        function showImageSelectMenu() {
            const menu = document.getElementById('imageSelectMenu');
            menu.style.display = 'flex';
            document.body.style.overflow = 'hidden';
        }

        function closeImageSelectMenu() {
            const menu = document.getElementById('imageSelectMenu');
            menu.style.display = 'none';
            document.body.style.overflow = '';
        }

        function selectFromLocal() {
            closeImageSelectMenu();
            const fileInput = document.getElementById('aiImageFileInput');
            fileInput.click();
        }

        function selectFromLibrary() {
            closeImageSelectMenu();
            showImageLibrary();
        }

        const editorLibraryPageSize = 24;
        let editorLibraryRequest;
        let editorLibraryOwner;

        // 图床选择器相关函数
        function showImageLibrary() {
            editorLibraryOwner = visibleChat?.composer;
            const overlay = document.getElementById('imageLibraryOverlay');
            const loading = document.getElementById('imageLibraryLoading');
            const grid = document.getElementById('imageLibraryGrid');
            const empty = document.getElementById('imageLibraryEmpty');

            overlay.style.display = 'flex';
            loading.style.display = 'block';
            grid.style.display = 'none';
            empty.style.display = 'none';

            selectedLibraryImages = [];
            updateSelectionCount();

            document.body.style.overflow = 'hidden';

            // 初始化搜索功能
            initImageLibrarySearch();

            // 加载图床图片
            loadLibraryImages();
        }

        function closeImageLibrary() {
            editorLibraryRequest?.abort();
            editorLibraryRequest = null;
            editorLibraryOwner = null;
            const overlay = document.getElementById('imageLibraryOverlay');
            overlay.style.display = 'none';
            selectedLibraryImages = [];
            document.body.style.overflow = '';

            // 重置搜索状态
            const searchInput = document.getElementById('imageLibrarySearchInput');
            const clearBtn = document.getElementById('imageLibrarySearchClear');
            if (searchInput) {
                searchInput.value = '';
            }
            if (clearBtn) {
                clearBtn.style.display = 'none';
            }
            currentSearchTerm = '';

            // 重置分页状态
            currentPage = 1;
            totalPages = 1;
            totalCount = 0;
            hidePaginationUI();
        }

        async function loadLibraryImages(searchTerm = '', page = 1) {
            editorLibraryRequest?.abort();
            const controller = editorLibraryRequest = new AbortController();
            const params = new URLSearchParams({
                page, per_page: editorLibraryPageSize, category: '', search: searchTerm, sort: 'created_desc',
            });
            const loading = document.getElementById('imageLibraryLoading');
            const grid = document.getElementById('imageLibraryGrid');
            const empty = document.getElementById('imageLibraryEmpty');
            loading.style.display = 'block';
            loading.textContent = '正在加载图片…';
            grid.style.display = empty.style.display = 'none';
            hidePaginationUI();
            try {
                const response = await fetch('/api/image/gallery/list?' + params, { signal: controller.signal });
                const result = await response.json();
                if (controller.signal.aborted) return;
                if (!response.ok || !result.success || !Array.isArray(result.images)) throw new Error();
                const libraryImages = result.images.filter(image => image.image_id || image.id)
                    .map(image => ({ ...image, image_id: image.image_id || image.id }));
                currentPage = result.pagination?.current_page || page;
                totalPages = result.pagination?.total_pages || 1;
                totalCount = result.pagination?.total_count ?? libraryImages.length;
                if (totalPages > 1) updatePaginationUI();
                if (libraryImages.length) {
                    renderLibraryImages(libraryImages);
                    grid.style.display = 'grid';
                } else {
                    empty.textContent = searchTerm ? '没有匹配的图片' : '图床里还没有图片，请先从本地上传';
                    empty.style.display = 'block';
                }
            } catch (error) {
                if (controller.signal.aborted) return;
                empty.replaceChildren();
                const text = document.createElement('p');
                text.textContent = '图床暂时不可用，请重试';
                const retry = document.createElement('button');
                retry.type = 'button';
                retry.textContent = '重试';
                retry.addEventListener('click', () => loadLibraryImages(searchTerm, page));
                empty.append(text, retry);
                empty.style.display = 'block';
            } finally {
                if (!controller.signal.aborted) loading.style.display = 'none';
            }
        }

        function renderLibraryImages(images) {
            const grid = document.getElementById('imageLibraryGrid');
            grid.replaceChildren();
            images.forEach(image => {
                const name = image.title || image.filename || '未命名图片';
                const item = document.createElement('button');
                item.type = 'button';
                item.className = 'image-library-item';
                item.dataset.imageId = image.image_id;
                item.setAttribute('aria-label', name);
                const selected = selectedLibraryImages.some(row => row.image_id === image.image_id);
                item.classList.toggle('selected', selected);
                item.setAttribute('aria-pressed', String(selected));

                const preview = new Image();
                preview.alt = '';
                preview.loading = 'lazy';
                preview.onerror = () => {
                    preview.onerror = null;
                    preview.src = '/static/images/placeholder.svg';
                };
                preview.src = '/api/image/thumbnail/' + encodeURIComponent(image.image_id);
                const info = document.createElement('span');
                info.className = 'image-info';
                info.textContent = name;
                info.title = name;
                const check = document.createElement('span');
                check.className = 'selection-indicator';
                check.setAttribute('aria-hidden', 'true');
                check.textContent = '✓';
                const size = image.file_size || image.metadata?.file_size || image.metadata?.size;
                if (size) item.title = name + ' · ' + formatFileSize(size);
                item.append(preview, info, check);
                item.addEventListener('click', () => toggleImageSelection(image, item));
                grid.appendChild(item);
            });
        }

        function toggleImageSelection(image, element) {
            const index = selectedLibraryImages.findIndex(row => row.image_id === image.image_id);
            if (index === -1) {
                const current = editorLibraryOwner?.images || [];
                if (current.some(row => row.id === image.image_id)) {
                    return showNotification('该图片已在当前对话中', 'info');
                }
                if (current.length + selectedLibraryImages.length >= 10) {
                    return showNotification('一次最多附带 10 张参考图', 'warning');
                }
                selectedLibraryImages.push(image);
            } else {
                selectedLibraryImages.splice(index, 1);
            }
            element.classList.toggle('selected', index === -1);
            element.setAttribute('aria-pressed', String(index === -1));
            updateSelectionCount();
        }

        function updateSelectionCount() {
            document.getElementById('selectedCount').textContent = selectedLibraryImages.length;
            document.getElementById('confirmSelectionBtn').disabled = selectedLibraryImages.length === 0;
        }

        async function confirmImageSelection() {
            const composer = editorLibraryOwner;
            if (!composer || composer.uploading || !selectedLibraryImages.length) return;
            const selection = [...selectedLibraryImages];
            closeImageLibrary();
            composer.uploading = true;
            if (visibleChat?.composer === composer) showUploadProgress(true);
            let added = 0;
            try {
                for (const image of selection) {
                    const id = image.image_id;
                    if (composer.images.length >= 10 || composer.images.some(row => row.id === id)) continue;
                    const name = image.title || image.filename || '未命名图片';
                    const safeId = encodeURIComponent(id);
                    const reference = { id, name, size: image.file_size || image.metadata?.file_size || 0,
                        url: '/api/image/view/' + safeId };
                    // Only formats unsupported by the vision provider need a
                    // client-side raster copy. Other originals are resolved by owner on send.
                    if (/\.(svg|bmp)$/i.test(image.filename || name)) {
                        try {
                            const response = await fetch('/api/image/download/' + safeId);
                            if (!response.ok) throw new Error();
                            const blob = await response.blob();
                            if (blob.size > 10 * 1024 * 1024) throw new Error();
                            const type = /\.svg$/i.test(image.filename || name) ? 'image/svg+xml' : 'image/bmp';
                            reference.dataUrl = await editorReferenceData(blob.slice(0, blob.size, type));
                        } catch (error) {
                            if (visibleChat?.composer === composer) {
                                showNotification('无法读取图片“' + name + '”，请检查原图或改用 PNG', 'error');
                            }
                            continue;
                        }
                    }
                    composer.images.push(reference);
                    added++;
                }
            } finally {
                composer.uploading = false;
                if (visibleChat?.composer === composer) {
                    showUploadProgress(false);
                    renderUploadedImages();
                    if (added) showNotification('已添加 ' + added + ' 张图片', 'success');
                }
            }
        }

        // 分页相关函数
        function updatePaginationUI() {
            const pagination = document.getElementById('imageLibraryPagination');
            const paginationInfo = document.getElementById('paginationInfo');
            const prevBtn = document.getElementById('prevPageBtn');
            const nextBtn = document.getElementById('nextPageBtn');

            if (!pagination) return;

            // 显示分页控件
            pagination.style.display = 'flex';

            // 更新分页信息
            paginationInfo.textContent = `第 ${currentPage} 页，共 ${totalPages} 页 (总计 ${totalCount} 张图片)`;

            // 更新按钮状态
            prevBtn.disabled = currentPage <= 1;
            nextBtn.disabled = currentPage >= totalPages;
        }

        function hidePaginationUI() {
            const pagination = document.getElementById('imageLibraryPagination');
            if (pagination) {
                pagination.style.display = 'none';
            }
        }

        function loadPreviousPage() {
            if (currentPage > 1) {
                loadLibraryImages(currentSearchTerm, currentPage - 1);
            }
        }

        function loadNextPage() {
            if (currentPage < totalPages) {
                loadLibraryImages(currentSearchTerm, currentPage + 1);
            }
        }

        // 图片库搜索相关函数
        function initImageLibrarySearch() {
            const searchInput = document.getElementById('imageLibrarySearchInput');
            const clearBtn = document.getElementById('imageLibrarySearchClear');

            if (!searchInput || searchInput.dataset.searchBound) return;
            searchInput.dataset.searchBound = '1';
            searchInput.addEventListener('input', () => {
                const search = searchInput.value.trim();
                if (currentSearchTerm === search) return;
                currentSearchTerm = search;
                clearBtn.style.display = search ? 'block' : 'none';
                loadLibraryImages(search, 1);
            });
            searchInput.addEventListener('keydown', event => {
                if (event.key === 'Enter') event.preventDefault();
            });
        }

        function clearImageLibrarySearch() {
            const searchInput = document.getElementById('imageLibrarySearchInput');
            const clearBtn = document.getElementById('imageLibrarySearchClear');

            searchInput.value = '';
            clearBtn.style.display = 'none';
            currentSearchTerm = '';

            // 重新加载第一页数据
            loadLibraryImages('', 1);
        }

        // AI增强所有要点功能
