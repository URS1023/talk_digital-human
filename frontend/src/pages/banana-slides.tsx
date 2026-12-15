import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  App,
  Button,
  Card,
  Empty,
  Input,
  Progress,
  Segmented,
  Select,
  Space,
  Spin,
  Tabs,
  Tag,
  Tooltip,
} from 'antd';
import {
  DownloadOutlined,
  ShareAltOutlined,
  VideoCameraOutlined,
  FilePdfOutlined,
  FilePptOutlined,
  FullscreenOutlined,
  HistoryOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SaveOutlined,
  SendOutlined,
  StopOutlined,
  UploadOutlined,
} from '@ant-design/icons';
import type { ApiData } from '../api';
import { GalleryPicker } from '../components/gallery-picker';
import { MaskCanvas, SlideshowOverlay } from '../components/banana-slides/mask-canvas';
import {
  bananaApi,
  type BananaPageItem,
  type BananaPageVersionItem,
  type BananaProjectItem,
  type MaskBBox,
} from '../components/banana-slides/types';
import '../components/ambient-wizard.css';
import '../components/banana-slides/banana-slides.css';

const stages = { config: '原稿设置', outline: '编排大纲', descriptions: '逐页描述', studio: '绘制原图' };
type WorkspaceStep = keyof typeof stages;
const ArtworkSettings = lazy(() => import('./artwork/settings'));
const ArtworkOutline = lazy(() => import('./artwork/outline'));
const ArtworkDescriptions = lazy(() => import('./artwork/descriptions'));

import { openImageDeck } from '../components/courseware/import-pptx';

const QUICK_EDIT_CHIPS = [
  '放大主标题字号，提高文字对比度和清晰度',
  '精简正文文字，增加页面留白和视觉呼吸感',
  '优化信息图与数据可视化，让核心结论一眼可见',
  '把框选区域改成更干净的极简图表',
  '擦除框选区域多余文字并自然修补背景',
];

function inferInitialStep(project: BananaProjectItem): WorkspaceStep {
  if (project.active_task?.status === 'running') return 'studio';
  const requested = new URLSearchParams(location.search).get('step');
  if (requested && Object.hasOwn(stages, requested)) return requested as WorkspaceStep;
  const pages = project.pages || [];
  if (pages.some(p => p.image_url || p.status === 'GENERATING' || p.status === 'COMPLETED')) {
    return 'studio';
  }
  if (pages.some(p => p.description_text)) {
    return 'descriptions';
  }
  if (pages.length > 0) {
    return 'outline';
  }
  return 'config';
}

export default function ArtworkPage({ data }: { data: ApiData }) {
  if (!data.artwork?.id) return <Alert type="error" showIcon title="没有找到这份视觉原稿"
    action={<Button href="/library/images">查看图像课件</Button>} />;
  return <ArtworkSession key={data.artwork.id} initial={data.artwork} linkedProject={data.linkedProject} />;
}

function ArtworkSession({ initial, linkedProject }: { initial: BananaProjectItem; linkedProject?: string }) {
  const { message, modal } = App.useApp();
  const [activeProject, setActiveProject] = useState(initial);
  const [step, setStep] = useState<WorkspaceStep>(() => inferInitialStep(initial));
  const [selectedPageId, setSelectedPageId] = useState(() => new URLSearchParams(location.search).get('page') || initial.pages?.[0]?.id || '');
  const [busyAction, setBusyAction] = useState('');
  const [openingError, setOpeningError] = useState('');
  const [pollError, setPollError] = useState(false);
  const [maintenance, setMaintenance] = useState(() => new URLSearchParams(location.search).get('source') === '1');
  const autoOpened = useRef(false);

  // Deck generation toggles
  const [useCoverAsRef, setUseCoverAsRef] = useState(true);
  const [onlyMissing, setOnlyMissing] = useState(true);

  // Original image tools
  const [selectMode, setSelectMode] = useState(false);
  const [maskBBoxes, setMaskBBoxes] = useState<MaskBBox[]>([]);
  const [editMode, setEditMode] = useState<'redraw' | 'erase' | 'replace'>('redraw');
  const [detailLevels, setDetailLevels] = useState<Record<string, string>>({});
  const [editInstruction, setEditInstruction] = useState('');
  const [pickedMaterialIds, setPickedMaterialIds] = useState<string[]>([]);
  const [versions, setVersions] = useState<BananaPageVersionItem[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [slideshowOpen, setSlideshowOpen] = useState(false);

  // Editable fields for the current original page
  const [draftPageTitle, setDraftPageTitle] = useState('');
  const [draftPageDesc, setDraftPageDesc] = useState('');
  const [draftPageVisual, setDraftPageVisual] = useState('');
  const [draftPageLayout, setDraftPageLayout] = useState('');

  const materialFileRef = useRef<HTMLInputElement>(null);

  const pages = activeProject?.pages || [];
  const selectedPage: BananaPageItem | undefined = useMemo(
    () => pages.find(p => p.id === selectedPageId) || pages[0],
    [pages, selectedPageId],
  );
  const selectedPageIndex = useMemo(
    () => (selectedPage ? pages.findIndex(p => p.id === selectedPage.id) : 0),
    [pages, selectedPage],
  );

  const completedCount = pages.filter(page => Boolean(page.image_url)).length;
  const taskRunning = activeProject.active_task?.status === 'running';
  const ready = pages.length > 0 && completedCount === pages.length && !taskRunning && !pages.some(page => page.status === 'GENERATING');
  const autoOpen = ready && !maintenance;
  const linkedSlide = initial.linked_slides?.[selectedPage?.id ?? ''];
  const deliveryId = encodeURIComponent(linkedProject || activeProject.id);
  const deliveryKind = linkedProject ? 'landppt' : 'banana';
  const canDeliver = !!linkedProject || completedCount > 0;
  const pageDetail = detailLevels[selectedPage?.id ?? ''] ?? 'default';
  const openDeck = async (replace = false) => {
    setOpeningError('');
    setBusyAction('unify');
    try {
      if (linkedProject) {
        const slide = linkedSlide?.id || (!initial.linked_slides && new URLSearchParams(location.search).get('slide'));
        const target = '/projects/' + encodeURIComponent(linkedProject) + '/edit';
        const href = target + (slide ? '?slide=' + encodeURIComponent(slide) : '');
        if (replace) location.replace(href);
        else location.assign(href);
      } else await openImageDeck(activeProject.id, 'edit_url', replace);
    } catch (reason) {
      setOpeningError((reason as Error).message || '打开课件失败，请重试。');
      setBusyAction('');
    }
  };
  useEffect(() => {
    if (autoOpen && !autoOpened.current && !busyAction) {
      autoOpened.current = true;
      void openDeck(true);
    }
  }, [autoOpen, busyAction]);
  useEffect(() => {
    const url = new URL(location.href);
    url.searchParams.set('step', step);
    if (selectedPage?.id) url.searchParams.set('page', selectedPage.id);
    else url.searchParams.delete('page');
    if (maintenance) url.searchParams.set('source', '1');
    if (linkedSlide) url.searchParams.set('slide', linkedSlide.id);
    else if (initial.linked_slides) url.searchParams.delete('slide');
    history.replaceState(history.state, '', url);
  }, [step, selectedPage?.id, maintenance, linkedSlide?.id]);

  // Keep draft fields and versions synchronized when switching active slide
  useEffect(() => {
    setMaskBBoxes([]);
    setSelectMode(false);
    setEditInstruction('');
    setPickedMaterialIds([]);
    setEditMode('redraw');
    if (!selectedPage || step !== 'studio' || autoOpen) {
      setVersions([]);
      return;
    }
    setDraftPageTitle(selectedPage.title);
    setDraftPageDesc(selectedPage.description_text);
    setDraftPageVisual(selectedPage.visual_notes);
    setDraftPageLayout(selectedPage.layout_notes);

    let cancelled = false;
    setLoadingVersions(true);
    void bananaApi
      .listVersions(activeProject.id, selectedPage.id)
      .then(list => {
        if (!cancelled) setVersions(list);
      })
      .catch(() => {
        if (!cancelled) setVersions([]);
      })
      .finally(() => {
        if (!cancelled) setLoadingVersions(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeProject.id, selectedPage?.id, selectedPage?.current_version_number, step, autoOpen]);

  // Only poll a running task. Never restart an upstream job when a page is reopened.
  useEffect(() => {
    if (!taskRunning) return;
    let disposed = false;
    let timer: number;
    const poll = async () => {
      try {
        const res = await bananaApi.pollTask(activeProject.id);
        if (disposed) return;
        setPollError(false);
        setActiveProject(res.project);
        if (res.task && res.task.status !== 'running') {
          if (res.task.status === 'completed') message.success(res.task.current_message || '批量生图完成');
          else if (res.task.status === 'failed') message.error(res.task.current_message || '批量生图失败');
          return;
        }
      } catch {
        if (!disposed) setPollError(true);
      }
      if (!disposed) timer = window.setTimeout(poll, 2200);
    };
    timer = window.setTimeout(poll, 2200);
    return () => { disposed = true; window.clearTimeout(timer); };
  }, [activeProject.id, taskRunning, message]);

  const handleDeleteProject = async () => {
    setBusyAction('delete');
    try {
      await bananaApi.deleteProject(activeProject.id);
      location.replace('/library/images');
    } catch (reason) {
      message.error((reason as Error).message || '删除失败');
      setBusyAction('');
    }
  };

  const confirmReplace = async () => !pages.length || await modal.confirm({
    title: '替换现有大纲和原图？',
    content: '重新编排会移除原稿的全部页面和原图版本。要保留原画，请直接修改单页内容。',
    okText: '确认替换', okButtonProps: { danger: true }, cancelText: '取消',
  });

  const handleGenerateOutline = async () => {
    if (busyAction || taskRunning || linkedProject || !await pendingSave.current || !await confirmReplace()) return;
    setBusyAction('outline');
    try {
      const updated = await bananaApi.generateOutline(activeProject.id);
      setActiveProject(updated);
      setSelectedPageId(updated.pages?.[0]?.id || '');
      setStep('outline');
      message.success(`大纲已生成（共 ${updated.pages?.length || 0} 页）`);
    } catch (err) {
      message.error((err as Error).message || '生成大纲失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleRefineOutline = async (outlineRefineText: string) => {
    if (!outlineRefineText.trim() || busyAction || taskRunning || linkedProject || !await pendingSave.current || !await confirmReplace()) return false;
    setBusyAction('refine-outline');
    try {
      const updated = await bananaApi.refineOutline(activeProject.id, outlineRefineText.trim());
      setActiveProject(updated);
      setSelectedPageId(updated.pages?.[0]?.id || '');
      message.success('已按指令更新大纲');
      return true;
    } catch (err) {
      message.error((err as Error).message || '大纲调整失败');
      return false;
    } finally {
      setBusyAction('');
    }
  };

  const handleGenerateDescriptions = async () => {
    if (busyAction || taskRunning || !await pendingSave.current) return;
    setBusyAction('descriptions');
    try {
      const updated = await bananaApi.generateDescriptions(activeProject.id);
      setActiveProject(updated);
      setStep('descriptions');
      message.success('已生成全部页面的视觉描述');
    } catch (err) {
      message.error((err as Error).message || '生成页面视觉描述失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleRefineDescriptions = async (descRefineText: string) => {
    if (!descRefineText.trim() || busyAction || taskRunning || !await pendingSave.current) return false;
    setBusyAction('refine-descriptions');
    try {
      const updated = await bananaApi.refineDescriptions(activeProject.id, descRefineText.trim());
      setActiveProject(updated);
      message.success('已批量修订所有页面视觉描述');
      return true;
    } catch (err) {
      message.error((err as Error).message || '修订失败');
      return false;
    } finally {
      setBusyAction('');
    }
  };

  // A blur save and the next button can fire in the same browser tick.
  // Serialize updates, and never submit a generation after a failed save.
  const pendingSave = useRef(Promise.resolve(true));
  const failedPatches = useRef(new Map<string, Record<string, unknown>>());
  const [failedSaveCount, setFailedSaveCount] = useState(0);
  const handleInlinePagePatch = (pageId: string, patch: Record<string, unknown>) => {
    pendingSave.current = pendingSave.current.then(async () => {
      try {
        const values = { ...failedPatches.current.get(pageId), ...patch };
        const updated = await bananaApi.updatePage(activeProject.id, pageId, values);
        failedPatches.current.delete(pageId);
        setFailedSaveCount(failedPatches.current.size);
        setActiveProject(prev => ({ ...prev, pages: (prev.pages || []).map(p => p.id === pageId ? updated : p) }));
        return !failedPatches.current.size;
      } catch (reason) {
        failedPatches.current.set(pageId, { ...failedPatches.current.get(pageId), ...patch });
        setFailedSaveCount(failedPatches.current.size);
        message.error((reason as Error).message || '保存页面失败');
        return false;
      }
    });
    return pendingSave.current;
  };

  const handleAddPage = async () => {
    if (linkedProject || taskRunning || busyAction || !await pendingSave.current) return;
    try {
      const page = await bananaApi.addPage(activeProject.id, {
        title: `新页面 ${(activeProject.pages?.length || 0) + 1}`,
        outline_points: ['核心论断与要点'],
      });
      setActiveProject(prev => (prev ? { ...prev, pages: [...(prev.pages || []), page] } : prev));
      setSelectedPageId(page.id);
      message.success('已添加新页面');
    } catch (err) {
      message.error((err as Error).message || '添加失败');
    }
  };

  const handleDeletePage = async (pageId: string) => {
    if (linkedProject || taskRunning || busyAction || !await pendingSave.current) return;
    try {
      await bananaApi.deletePage(activeProject.id, pageId);
      const refreshed = await bananaApi.getProject(activeProject.id);
      setActiveProject(refreshed);
      if (selectedPageId === pageId) {
        setSelectedPageId(refreshed.pages?.[0]?.id || '');
      }
      message.success('页面已删除');
    } catch (err) {
      message.error((err as Error).message || '删除页面失败');
    }
  };

  const handleMovePage = async (pageId: string, direction: -1 | 1) => {
    if (linkedProject || taskRunning || busyAction || !await pendingSave.current) return;
    const ids = (activeProject.pages || []).map(p => p.id);
    const idx = ids.indexOf(pageId);
    const swap = idx + direction;
    if (idx < 0 || swap < 0 || swap >= ids.length) return;
    [ids[idx], ids[swap]] = [ids[swap], ids[idx]];
    try {
      const updated = await bananaApi.reorderPages(activeProject.id, ids);
      setActiveProject(updated);
    } catch (err) {
      message.error((err as Error).message || '排序失败');
    }
  };

  const handleStartDeckGeneration = async (overrideOnlyMissing?: boolean) => {
    if (busyAction || taskRunning || !await pendingSave.current) return;
    if (!(overrideOnlyMissing ?? onlyMissing) && completedCount && !await modal.confirm({
      title: '重新绘制全部页面？', content: '这会重新生成所有原图，并使用相应的绘图额度。已有版本将保留。',
      okText: '重新绘制', cancelText: '取消',
    })) return;
    setBusyAction('start-deck');
    try {
      const task = await bananaApi.startDeckImages(activeProject.id, {
        only_missing: overrideOnlyMissing ?? onlyMissing,
        use_cover_as_ref: useCoverAsRef,
      });
      setActiveProject(prev => (prev ? { ...prev, active_task: task } : prev));
      setStep('studio');
      message.info(`已开始绘图（共 ${task.total} 页）`);
    } catch (err) {
      message.error((err as Error).message || '启动生图失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleCancelDeckTask = async () => {
    if (!taskRunning || busyAction) return;
    setBusyAction('stopping');
    try {
      const result = await bananaApi.cancelTask(activeProject.id);
      const res = await bananaApi.pollTask(activeProject.id);
      setActiveProject(res.project);
      if (result.cancelled) message.info('绘制已取消，已完成的原图会保留。');
      else message.info('本次绘制已经结束。');
    } catch (err) {
      message.error((err as Error).message || '取消失败');
    } finally { setBusyAction(''); }
  };

  const handleGenerateSinglePage = async (pageId: string) => {
    if (taskRunning || busyAction) return;
    setBusyAction(`gen-${pageId}`);
    try {
      const updatedPage = await bananaApi.generateSinglePage(activeProject.id, pageId, {
        use_cover_as_ref: useCoverAsRef,
        detail_level: detailLevels[pageId] ?? 'default',
        material_ids: pickedMaterialIds,
      });
      setActiveProject(prev =>
        prev
          ? {
              ...prev,
              pages: (prev.pages || []).map(p => (p.id === pageId ? updatedPage : p)),
            }
          : prev,
      );
      message.success(`第 ${updatedPage.order_index + 1} 页已生成 (v${updatedPage.current_version_number})`);
    } catch (err) {
      message.error((err as Error).message || '生成本页失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleEditCurrentPage = async () => {
    if (!selectedPage || taskRunning || busyAction) return;
    if (editMode !== 'redraw' && !maskBBoxes.length) return void message.warning('请先在原图上框选区域');
    if (editMode === 'replace' && pickedMaterialIds.length !== 1) return void message.warning('请选择一张配图');
    if (editMode === 'redraw' && !editInstruction.trim()) {
      message.warning('请输入自然语言修改指令');
      return;
    }
    setBusyAction('edit-page');
    try {
      const updatedPage = await bananaApi.editPageImage(activeProject.id, selectedPage.id, {
        edit_instruction: editInstruction.trim(),
        edit_mode: editMode,
        version: selectedPage.current_version_number,
        detail_level: pageDetail,
        mask_bboxes: maskBBoxes,
        material_ids: pickedMaterialIds,
      });
      setActiveProject(prev =>
        prev
          ? {
              ...prev,
              pages: (prev.pages || []).map(p => (p.id === selectedPage.id ? updatedPage : p)),
            }
          : prev,
      );
      setMaskBBoxes([]);
      setSelectMode(false);
      setEditInstruction('');
      message.success(`改图完成，已生成 v${updatedPage.current_version_number}`);
    } catch (err) {
      message.error((err as Error).message || '改图失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleActivateVersion = async (versionId: string) => {
    if (!selectedPage || busyAction || taskRunning) return;
    setBusyAction(`ver-${versionId}`);
    try {
      const updatedPage = await bananaApi.activateVersion(activeProject.id, selectedPage.id, versionId);
      setActiveProject(prev =>
        prev
          ? {
              ...prev,
              pages: (prev.pages || []).map(p => (p.id === selectedPage.id ? updatedPage : p)),
            }
          : prev,
      );
      message.success(`已切换回 v${updatedPage.current_version_number}`);
    } catch (err) {
      message.error((err as Error).message || '切换版本失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleUploadMaterial = async (file: File) => {
    if (!activeProject || busyAction || taskRunning) return;
    if (editMode !== 'replace' && pickedMaterialIds.length >= 7) return void message.warning('最多选择 7 张参考素材，请先取消部分选择。');
    setBusyAction('upload');
    try {
      const mat = await bananaApi.uploadMaterial(activeProject.id, file);
      setActiveProject(prev => (prev ? { ...prev, materials: [mat, ...(prev.materials || [])] } : prev));
      setPickedMaterialIds(prev => editMode === 'replace' ? [mat.id] : [...prev, mat.id].slice(-7));
      message.success('素材已上传并选中');
    } catch (err) {
      message.error((err as Error).message || '素材上传失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleSaveDescAndRegen = async () => {
    if (!selectedPage || taskRunning || busyAction) return;
    const saved = await handleInlinePagePatch(selectedPage.id, {
      title: draftPageTitle,
      description_text: draftPageDesc,
      visual_notes: draftPageVisual,
      layout_notes: draftPageLayout,
    });
    if (saved) await handleGenerateSinglePage(selectedPage.id);
  };

  if (autoOpen) {
    return <div className="banana-studio">
      <h1>{activeProject.title}</h1>
      {openingError ? <Alert type="error" showIcon title="课件暂时无法打开" description={openingError} action={<Space wrap>
        <Button onClick={() => setMaintenance(true)}>查看原稿</Button>
        <Button type="primary" onClick={() => void openDeck(true)}>重试</Button>
      </Space>} /> : <div role="status"><Spin size="small" /> 正在打开课件…</div>}
    </div>;
  }

  const activeTask = activeProject.active_task;
  const taskPercent =
    activeTask && activeTask.total > 0
      ? Math.round(((activeTask.completed + activeTask.failed) / activeTask.total) * 100)
      : 0;

  return (
    <div className={'banana-studio ac-wizard-wrap' + (step === 'studio' ? ' banana-studio--editing' : '')}>
      <div className="ac-ambient-bg" aria-hidden="true">
        <div className="ac-ambient-blob ac-ambient-blob--blue" />
        <div className="ac-ambient-blob ac-ambient-blob--pink" />
        <div className="ac-ambient-blob ac-ambient-blob--purple" />
        <div className="ac-glass-ring ac-glass-ring--left" />
        <div className="ac-glass-ring ac-glass-ring--right" />
      </div>
      <header className="banana-header">
        <div className="banana-title-group">
          <div>
            <h1>{activeProject.title}</h1>
            <p className="banana-subtitle">视觉原稿 · {activeProject.resolution} · {activeProject.aspect_ratio} · 已出图 {completedCount} / {pages.length} 页</p>
          </div>
        </div>
        <Space wrap size={8}>
          <Select aria-label="当前制作步骤" value={step} style={{ width: 140 }} disabled={!!busyAction || taskRunning}
            onChange={async value => { if (await pendingSave.current) setStep(value); }}
            options={Object.entries(stages).map(([value, label]) => ({ value, label }))} />
          <Button href="/library/images">图像课件</Button>
          {(linkedProject || ready) && <Button type="default" loading={busyAction === 'unify'} disabled={!!busyAction}
            onClick={() => void openDeck()}>{linkedProject ? '返回课件' : '打开课件'}</Button>}
          {step === 'studio' && <>
            <Button disabled={!canDeliver || !!busyAction || taskRunning} icon={<VideoCameraOutlined aria-hidden />}
              href={'/video-studio?source=' + deliveryKind + '&project=' + deliveryId} target="_blank" rel="noopener">转成视频</Button>
            <Button type="primary" disabled={!canDeliver || !!busyAction || taskRunning} icon={<ShareAltOutlined aria-hidden />}
              href={'/distribution?kind=' + deliveryKind + '&id=' + deliveryId} target="_blank" rel="noopener">分享</Button>
          </>}
        </Space>
      </header>
      {linkedProject && <div className="banana-link-note">
        视频和分享沿用主课件。修改原图后，请先核对并采用新版本。
        {linkedSlide && linkedSlide.version !== selectedPage?.current_version_number &&
          <Button size="small" href={'/projects/' + deliveryId + '/studio?slide=' + encodeURIComponent(linkedSlide.id)}>核对本页原图</Button>}
      </div>}
      {openingError && <Alert type="error" showIcon title={openingError} />}
      {failedSaveCount > 0 && <Alert type="error" showIcon title={failedSaveCount + ' 页修改未保存，请重试后再继续。'}
        action={<Button onClick={() => {
          for (const id of failedPatches.current.keys()) void handleInlinePagePatch(id, {});
        }}>重试保存</Button>} />}
      {pollError && taskRunning && <Alert type="warning" showIcon title="暂时无法读取绘图进度，正在重试。无需重新提交。" />}
      {activeTask?.status === 'failed' && !ready && <Alert type="warning" showIcon
        title={activeTask.current_message || '部分页面未能生成，请检查出错页面并重试。'}
        action={completedCount < pages.length && <Button type="primary" disabled={!!busyAction}
          onClick={() => void handleStartDeckGeneration(true)}>仅重试缺失页</Button>} />}

      {activeTask && activeTask.status === 'running' && (
        <Card size="small">
          <Space orientation="vertical" size={6} style={{ width: '100%' }}>
            <Space style={{ justifyContent: 'space-between', width: '100%' }}>
              <span>
                <Spin size="small" style={{ marginRight: 8 }} />
                <strong>{activeTask.current_message || '正在并发生成幻灯片图片…'}</strong>
              </span>
              <Button size="small" danger loading={busyAction === 'stopping'} icon={<StopOutlined />} onClick={() => void handleCancelDeckTask()}>
                停止任务
              </Button>
            </Space>
            <Progress percent={taskPercent} status="active" />
          </Space>
        </Card>
      )}

      <Suspense fallback={<span role="status">正在加载原稿…</span>}>
        {step === 'config' && <ArtworkSettings project={activeProject} onChange={setActiveProject}
          busy={!!busyAction || taskRunning} linked={!!linkedProject} onOutline={handleGenerateOutline}
          onDelete={handleDeleteProject} onContinue={() => setStep('outline')} />}
        {step === 'outline' && <ArtworkOutline pages={pages} busyAction={busyAction} linked={!!linkedProject}
          handleGenerateOutline={handleGenerateOutline} handleAddPage={handleAddPage} handleDeletePage={handleDeletePage}
          handleGenerateDescriptions={handleGenerateDescriptions} handleInlinePagePatch={handleInlinePagePatch}
          handleMovePage={handleMovePage} handleStartDeckGeneration={handleStartDeckGeneration} refine={handleRefineOutline} />}
        {step === 'descriptions' && <ArtworkDescriptions pages={pages} busyAction={busyAction} taskRunning={taskRunning}
          onlyMissing={onlyMissing} setOnlyMissing={setOnlyMissing} useCoverAsRef={useCoverAsRef} setUseCoverAsRef={setUseCoverAsRef}
          handleGenerateDescriptions={handleGenerateDescriptions} handleInlinePagePatch={handleInlinePagePatch}
          handleStartDeckGeneration={handleStartDeckGeneration} refine={handleRefineDescriptions} />}
      </Suspense>
      {step === 'studio' && completedCount > 0 && <Space wrap className="banana-export-actions">
        <Button icon={<FullscreenOutlined />} onClick={() => setSlideshowOpen(true)}>预览原图</Button>
        <Button icon={<FilePptOutlined />} href={bananaApi.pptxExportUrl(activeProject.id)} download>下载原稿 PPTX</Button>
        <Button icon={<FilePdfOutlined />} href={bananaApi.pdfExportUrl(activeProject.id)} download>下载原稿 PDF</Button>
      </Space>}
      {step === 'studio' && (
        <div className="banana-editor-layout">
          {/* Left Filmstrip */}
          <div className="banana-filmstrip">
            <Space style={{ justifyContent: 'space-between', width: '100%' }}>
              <strong style={{ fontSize: 13 }}>幻灯片 ({pages.length})</strong>
              <Space size={4}>
                <Tooltip title="生成全部未出图页面">
                  <Button
                    size="small"
                    type="primary"
                    aria-label="生成全部未出图页面"
                    icon={<PlayCircleOutlined />}
                    loading={taskRunning}
                    disabled={!!busyAction || completedCount === pages.length}
                    onClick={() => void handleStartDeckGeneration(true)}
                  />
                </Tooltip>
                <Tooltip title="新增页面">
                  <Button size="small" aria-label="新增页面" disabled={!!linkedProject || taskRunning} icon={<PlusOutlined />} onClick={() => void handleAddPage()} />
                </Tooltip>
              </Space>
            </Space>

            {pages.map((page, idx) => (
              <button
                key={page.id}
                type="button"
                className={`banana-thumb-item${selectedPage?.id === page.id ? ' is-active' : ''}`}
                aria-current={selectedPage?.id === page.id ? 'page' : undefined}
                disabled={!!busyAction}
                onClick={() => setSelectedPageId(page.id)}
              >
                <div className="banana-thumb-preview">
                  {page.image_url ? (
                    <img src={page.image_url} alt={page.title} loading="lazy" />
                  ) : page.status === 'GENERATING' ? (
                    <Spin size="small" />
                  ) : (
                    <span>{page.status === 'FAILED' ? '生成失败' : '待生图'}</span>
                  )}
                </div>
                <div className="banana-thumb-foot">
                  <span className="banana-thumb-title">
                    {idx + 1}. {page.title}
                  </span>
                  {page.current_version_number > 0 && <Tag style={{ margin: 0 }}>v{page.current_version_number}</Tag>}
                </div>
              </button>
            ))}
          </div>

          {/* Center Stage */}
          <div className="banana-main-canvas">
            {selectedPage ? (
              <Space orientation="vertical" size={12} style={{ width: '100%' }}>
                {selectedPage.error_message && (
                  <Alert type="error" showIcon title="本页上次生成出现异常" description={selectedPage.error_message} />
                )}

                <MaskCanvas
                  key={selectedPage.id}
                  imageUrl={selectedPage.image_url}
                  title={selectedPage.title}
                  aspectRatio={activeProject.aspect_ratio}
                  selectMode={selectMode}
                  onToggleSelectMode={setSelectMode}
                  bboxes={maskBBoxes}
                  onChangeBBoxes={setMaskBBoxes}
                  busy={!!busyAction || taskRunning}
                  onOpenFullscreen={() => setSlideshowOpen(true)}
                />

                <Card size="small">
                  <Space wrap style={{ justifyContent: 'space-between', width: '100%' }}>
                    <Space wrap>
                      <Button
                        type="primary"
                        icon={<ReloadOutlined />}
                        loading={busyAction === `gen-${selectedPage.id}`}
                        disabled={taskRunning || !!busyAction}
                        onClick={() => void handleGenerateSinglePage(selectedPage.id)}
                      >
                        {selectedPage.image_url ? '重新生成本页' : '生成本页'}
                      </Button>
                      <Button
                        icon={<PlayCircleOutlined />}
                        loading={taskRunning}
                        onClick={() => void handleStartDeckGeneration(false)}
                      >
                        重新绘制全部页面
                      </Button>
                    </Space>
                    {selectedPage.image_url && (
                      <Button
                        icon={<DownloadOutlined />}
                        href={selectedPage.image_url}
                        download={`slide_${selectedPage.order_index + 1}.png`}
                      >
                        下载单页 PNG
                      </Button>
                    )}
                  </Space>
                </Card>
              </Space>
            ) : (
              <Empty description="请先添加或选择页面" />
            )}
          </div>

          {/* Current page tools */}
          <div className="banana-inspector-col">
            <strong>AI 编辑与选区</strong>
            {selectedPage && <div className="banana-page-depth">
              <span>本页详略</span>
              <Segmented block aria-label="本页详略" value={pageDetail} disabled={!!busyAction || taskRunning}
                onChange={level => setDetailLevels(prev => ({ ...prev, [selectedPage.id]: String(level) }))}
                options={[{ label: '视觉精简', value: 'concise' }, { label: '适中', value: 'default' }, { label: '内容充实', value: 'detailed' }]} />
            </div>}
            <Tabs
              size="small"
              items={[
                {
                  key: 'vibe',
                  label: '选区编辑',
                  children: (
                    <Space orientation="vertical" size={12} style={{ width: '100%' }}>
                      <Segmented
                        block
                        value={editMode}
                        aria-label="原图编辑方式"
                        disabled={!!busyAction || taskRunning}
                        onChange={v => {
                          setEditMode(v as typeof editMode);
                          if (v === 'replace') setPickedMaterialIds(prev => prev.slice(0, 1));
                        }}
                        options={[
                          { label: 'AI 重绘', value: 'redraw' },
                          { label: '擦除选区', value: 'erase' },
                          { label: '替换配图', value: 'replace' },
                        ]}
                      />

                      {maskBBoxes.length > 0 ? (
                        <Alert
                          type="info"
                          title={`已选 ${maskBBoxes.length} 处区域，框外画面保持不变`}
                        />
                      ) : (
                        <div style={{ fontSize: 12, color: 'var(--lp-secondary)' }}>
                          {editMode === 'redraw' ? '画布上拖动框选可局部重绘。未框选时会重绘整页。' : '在画布上选择「框选局部区域」后，拖动指定修改位置。'}
                        </div>
                      )}

                      {editMode !== 'replace' && <>
                      <Input.TextArea
                        aria-label="原图修改要求"
                        disabled={!!busyAction || taskRunning}
                        rows={4}
                        value={editInstruction}
                        onChange={e => setEditInstruction(e.target.value)}
                        placeholder={
                          editMode === 'erase'
                            ? '可选说明要擦除的内容（如：移除右下角多余文字与水印）'
                            : '用自然语言描述修改需求（如：把主标题字体放大 20%、右侧换成三柱对比柱状图…）'
                        }
                      />

                      <div className="banana-chip-row">
                        {QUICK_EDIT_CHIPS.map(chip => (
                          <button
                            key={chip}
                            type="button"
                            className="banana-chip"
                            onClick={() => setEditInstruction(chip)}
                          >
                            {chip}
                          </button>
                        ))}
                      </div>

                      </>}
                      <div>
                        <Space wrap style={{ justifyContent: 'space-between', width: '100%', marginBottom: 6 }}>
                          <span style={{ fontSize: 12, fontWeight: 600 }}>{editMode === 'replace' ? '选择一张配图' : '参考素材（最多 7 张）'}</span>
                          <>
                            <input
                              ref={materialFileRef}
                              type="file"
                              accept="image/*"
                              hidden
                              onChange={e => {
                                const f = e.target.files?.[0];
                                if (f) void handleUploadMaterial(f);
                                e.target.value = '';
                              }}
                            />
                            <Button size="small" disabled={!!busyAction || taskRunning} icon={<UploadOutlined />} onClick={() => materialFileRef.current?.click()}>
                              上传素材
                            </Button>
                            <GalleryPicker small disabled={!!busyAction || taskRunning} onPick={handleUploadMaterial} />
                          </>
                        </Space>
                        {(activeProject.materials || []).length > 0 ? (
                          <div className="banana-material-strip">
                            {(activeProject.materials || []).map(mat => {
                              const picked = pickedMaterialIds.includes(mat.id);
                              return (
                                <Tooltip key={mat.id} title={mat.filename}>
                                  <button
                                    type="button"
                                    className={`banana-material-tile${picked ? ' is-picked' : ''}`}
                                    aria-pressed={picked}
                                    disabled={!!busyAction || taskRunning || (!picked && editMode !== 'replace' && pickedMaterialIds.length >= 7)}
                                    onClick={() => setPickedMaterialIds(prev => prev.includes(mat.id)
                                      ? prev.filter(id => id !== mat.id) : editMode === 'replace' ? [mat.id] : [...prev, mat.id])}
                                  >
                                    <img src={mat.url} alt={mat.filename} />
                                  </button>
                                </Tooltip>
                              );
                            })}
                          </div>
                        ) : (
                          <div style={{ fontSize: 12, color: 'var(--lp-muted)' }}>上传产品图/Logo/数据图，改图时可直接勾选融入画面</div>
                        )}
                      </div>

                      <Button
                        type="primary"
                        block
                        size="large"
                        icon={<SendOutlined />}
                        disabled={!selectedPage?.image_url || taskRunning || !!busyAction}
                        loading={busyAction === 'edit-page'}
                        onClick={() => void handleEditCurrentPage()}
                      >
                        {editMode === 'erase' ? '确认擦除' : editMode === 'replace' ? '应用配图' : '按要求重绘'}
                      </Button>
                      <small>{editMode === 'replace' ? '本地裁切并填满选区，无需调用模型。' : 'AI 修改可能产生绘图费用。'}新版本可在「版本」中恢复。</small>
                    </Space>
                  ),
                },
                {
                  key: 'desc',
                  label: '本页描述',
                  children: selectedPage ? (
                    <Space orientation="vertical" size={10} style={{ width: '100%' }}>
                      <Input
                        addonBefore="标题"
                        value={draftPageTitle}
                        onChange={e => setDraftPageTitle(e.target.value)}
                      />
                      <Input.TextArea
                        rows={5}
                        value={draftPageDesc}
                        onChange={e => setDraftPageDesc(e.target.value)}
                        placeholder="页面文字"
                      />
                      <Input.TextArea
                        rows={2}
                        value={draftPageVisual}
                        onChange={e => setDraftPageVisual(e.target.value)}
                        placeholder="配图与素材建议"
                      />
                      <Input.TextArea
                        rows={2}
                        value={draftPageLayout}
                        onChange={e => setDraftPageLayout(e.target.value)}
                        placeholder="版式与视觉重点"
                      />
                      <Space style={{ width: '100%' }}>
                        <Button
                          icon={<SaveOutlined />}
                          onClick={async () => {
                            const saved = await handleInlinePagePatch(selectedPage.id, {
                              title: draftPageTitle,
                              description_text: draftPageDesc,
                              visual_notes: draftPageVisual,
                              layout_notes: draftPageLayout,
                            });
                            if (saved) message.success('本页描述已保存');
                          }}
                        >
                          仅保存
                        </Button>
                        <Button
                          type="primary"
                          icon={<ReloadOutlined />}
                          loading={busyAction === `gen-${selectedPage.id}`}
                          onClick={() => void handleSaveDescAndRegen()}
                        >
                          保存并重新生图
                        </Button>
                      </Space>
                    </Space>
                  ) : null,
                },
                {
                  key: 'versions',
                  label: (
                    <span>
                      <HistoryOutlined /> 版本 ({versions.length})
                    </span>
                  ),
                  children: loadingVersions ? (
                    <div style={{ textAlign: 'center', padding: 24 }}>
                      <Spin size="small" />
                    </div>
                  ) : versions.length === 0 ? (
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无出图版本" />
                  ) : (
                    <div className="banana-version-list">
                      {versions.map(ver => (
                        <div key={ver.id} className={`banana-version-row${ver.is_current ? ' is-current' : ''}`}>
                          <img src={ver.image_url} alt={`v${ver.version_number}`} className="banana-version-thumb" />
                          <div className="banana-version-meta">
                            <div>
                              <strong>v{ver.version_number}</strong> {ver.is_current && <Tag color="gold">当前</Tag>}
                            </div>
                            <div style={{ color: 'var(--lp-secondary)', marginTop: 2 }}>
                              {ver.edit_instruction || '整页生成'}
                            </div>
                          </div>
                          {!ver.is_current && (
                            <Button
                              size="small"
                              loading={busyAction === `ver-${ver.id}`}
                              onClick={() => void handleActivateVersion(ver.id)}
                            >
                              恢复
                            </Button>
                          )}
                        </div>
                      ))}
                    </div>
                  ),
                },
              ]}
            />
          </div>
        </div>
      )}

      <SlideshowOverlay
        open={slideshowOpen}
        pages={pages}
        initialIndex={selectedPageIndex}
        onClose={() => setSlideshowOpen(false)}
      />
    </div>
  );
}
