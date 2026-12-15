import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  App,
  Button,
  Card,
  Empty,
  Input,
  InputNumber,
  Popconfirm,
  Progress,
  Segmented,
  Select,
  Space,
  Spin,
  Switch,
  Tabs,
  Tag,
  Tooltip,
} from 'antd';
import {
  ArrowDownOutlined,
  ArrowLeftOutlined,
  ArrowUpOutlined,
  CheckCircleOutlined,
  DeleteOutlined,
  DownloadOutlined,
  FilePdfOutlined,
  FilePptOutlined,
  FullscreenOutlined,
  HistoryOutlined,
  PictureOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SaveOutlined,
  SendOutlined,
  StopOutlined,
  ThunderboltOutlined,
  UploadOutlined,
} from '@ant-design/icons';
import type { ApiData } from '../api';
import { MaskCanvas, SlideshowOverlay } from '../components/banana-slides/mask-canvas';
import {
  bananaApi,
  type BananaModuleStatus,
  type BananaPageItem,
  type BananaPageVersionItem,
  type BananaProjectItem,
  type MaskBBox,
} from '../components/banana-slides/types';
import '../components/banana-slides/banana-slides.css';

type WorkspaceStep = 'config' | 'outline' | 'descriptions' | 'studio';

import { openImageDeck } from '../components/courseware/import-pptx';

const QUICK_EDIT_CHIPS = [
  '放大主标题字号，提高文字对比度和清晰度',
  '精简正文文字，增加页面留白和视觉呼吸感',
  '优化信息图与数据可视化，让核心结论一眼可见',
  '把框选区域改成更干净的极简图表',
  '擦除框选区域多余文字并自然修补背景',
];

function inferInitialStep(project: BananaProjectItem): WorkspaceStep {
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

export default function BananaSlidesPage({ data: _data }: { data?: ApiData }) {
  const { message } = App.useApp();

  // Global status & projects list
  const [status, setStatus] = useState<BananaModuleStatus | null>(null);
  const [projects, setProjects] = useState<BananaProjectItem[]>([]);
  const [loadingHub, setLoadingHub] = useState(true);

  // Active project workspace state
  const [activeProject, setActiveProject] = useState<BananaProjectItem | null>(null);
  const [step, setStep] = useState<WorkspaceStep>('outline');
  const [selectedPageId, setSelectedPageId] = useState<string>('');
  const [busyAction, setBusyAction] = useState<string>('');

  // New project creation form (Hub)
  const [creationType, setCreationType] = useState<'idea' | 'outline' | 'descriptions'>('idea');
  const [newIdea, setNewIdea] = useState('');
  const [newOutlineText, setNewOutlineText] = useState('');
  const [newDescText, setNewDescText] = useState('');
  const [newPresetId, setNewPresetId] = useState('business-simple');
  const [newStylePrompt, setNewStylePrompt] = useState('');
  const [newAspectRatio, setNewAspectRatio] = useState('16:9');
  const [newResolution, setNewResolution] = useState('2K');
  const [newPageCount, setNewPageCount] = useState(8);
  const [newLanguage, setNewLanguage] = useState('zh');

  // Project config editor (Step 1)
  const [cfgTitle, setCfgTitle] = useState('');
  const [cfgPresetId, setCfgPresetId] = useState('business-simple');
  const [cfgStylePrompt, setCfgStylePrompt] = useState('');
  const [cfgAspectRatio, setCfgAspectRatio] = useState('16:9');
  const [cfgResolution, setCfgResolution] = useState('2K');
  const [cfgDetailLevel, setCfgDetailLevel] = useState('default');
  const [cfgExtraReq, setCfgExtraReq] = useState('');

  // Vibe refine bars
  const [outlineRefineText, setOutlineRefineText] = useState('');
  const [descRefineText, setDescRefineText] = useState('');

  // Deck generation toggles
  const [useCoverAsRef, setUseCoverAsRef] = useState(true);
  const [onlyMissing, setOnlyMissing] = useState(true);

  // Studio canvas + inspector state
  const [selectMode, setSelectMode] = useState(false);
  const [maskBBoxes, setMaskBBoxes] = useState<MaskBBox[]>([]);
  const [editMode, setEditMode] = useState<'redraw' | 'erase'>('redraw');
  const [editInstruction, setEditInstruction] = useState('');
  const [pickedMaterialIds, setPickedMaterialIds] = useState<string[]>([]);
  const [versions, setVersions] = useState<BananaPageVersionItem[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [slideshowOpen, setSlideshowOpen] = useState(false);

  // Local editable drafts for current page in Studio
  const [draftPageTitle, setDraftPageTitle] = useState('');
  const [draftPageDesc, setDraftPageDesc] = useState('');
  const [draftPageVisual, setDraftPageVisual] = useState('');
  const [draftPageLayout, setDraftPageLayout] = useState('');

  const styleFileRef = useRef<HTMLInputElement>(null);
  const materialFileRef = useRef<HTMLInputElement>(null);

  const syncConfigFields = useCallback((project: BananaProjectItem) => {
    setCfgTitle(project.title);
    const legacy: Record<string, string> = { 'tech-dark': 'tech-modern', 'academic-clean': 'academic-formal', 'editorial-magazine': 'editorial' };
    const preset = project.style_preset_id || 'business-simple';
    setCfgPresetId(legacy[preset] || preset);
    setCfgStylePrompt(project.style_prompt || '');
    setCfgAspectRatio(project.aspect_ratio || '16:9');
    setCfgResolution(project.resolution || '2K');
    setCfgDetailLevel(project.detail_level || 'default');
    setCfgExtraReq(project.extra_requirements || '');
  }, []);

  const loadHub = useCallback(async () => {
    setLoadingHub(true);
    try {
      const [st, list] = await Promise.all([bananaApi.getStatus(), bananaApi.listProjects()]);
      setStatus(st);
      setProjects(list);
    } catch (err) {
      message.error((err as Error).message || '加载图像 PPT 状态失败');
    } finally {
      setLoadingHub(false);
    }
  }, [message]);

  const openProject = useCallback(
    async (projectId: string, preferredStep?: WorkspaceStep) => {
      setBusyAction('load');
      try {
        const proj = await bananaApi.getProject(projectId);
        setActiveProject(proj);
        syncConfigFields(proj);
        setStep(preferredStep || inferInitialStep(proj));
        const firstPage = proj.pages?.[0]?.id || '';
        setSelectedPageId(firstPage);
        const url = new URL(location.href);
        url.searchParams.set('project', projectId);
        history.replaceState(history.state, '', url.toString());
      } catch (err) {
        message.error((err as Error).message || '打开项目失败');
      } finally {
        setBusyAction('');
      }
    },
    [message, syncConfigFields],
  );

  const closeProject = useCallback(() => {
    setActiveProject(null);
    setSelectedPageId('');
    setMaskBBoxes([]);
    setSelectMode(false);
    const url = new URL(location.href);
    url.searchParams.delete('project');
    history.replaceState(history.state, '', url.toString());
    void loadHub();
  }, [loadHub]);

  useEffect(() => {
    void loadHub();
    const projectParam = new URLSearchParams(location.search).get('project');
    if (projectParam) {
      void openProject(projectParam);
    }
  }, [loadHub, openProject]);

  const pages = activeProject?.pages || [];
  const selectedPage: BananaPageItem | undefined = useMemo(
    () => pages.find(p => p.id === selectedPageId) || pages[0],
    [pages, selectedPageId],
  );
  const selectedPageIndex = useMemo(
    () => (selectedPage ? pages.findIndex(p => p.id === selectedPage.id) : 0),
    [pages, selectedPage],
  );

  // Keep draft fields and versions synchronized when switching active slide
  useEffect(() => {
    setMaskBBoxes([]);
    setSelectMode(false);
    if (!selectedPage || !activeProject) {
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
  }, [activeProject?.id, selectedPage?.id, selectedPage?.current_version_number]);

  // Poll live deck image generation progress
  const taskRunning = activeProject?.active_task?.status === 'running';
  useEffect(() => {
    if (!activeProject?.id || !taskRunning) return;
    let disposed = false;
    const timer = window.setInterval(async () => {
      try {
        const res = await bananaApi.pollTask(activeProject.id);
        if (disposed) return;
        setActiveProject(res.project);
        if (res.task && res.task.status !== 'running') {
          if (res.task.status === 'completed') message.success(res.task.current_message || '批量生图完成');
          else if (res.task.status === 'failed') message.error(res.task.current_message || '批量生图失败');
        }
      } catch {
        /* keep polling until manual refresh or stop */
      }
    }, 2200);
    return () => {
      disposed = true;
      window.clearInterval(timer);
    };
  }, [activeProject?.id, taskRunning, message]);

  // ------------------------------------------------------------------
  // Actions
  // ------------------------------------------------------------------

  const handleCreateAndGenerate = async () => {
    const sourceText =
      creationType === 'idea' ? newIdea.trim() : creationType === 'outline' ? newOutlineText.trim() : newDescText.trim();
    if (!sourceText) {
      message.warning('请先输入你的 PPT 主题、大纲或页面描述');
      return;
    }
    setBusyAction('create');
    try {
      const created = await bananaApi.createProject({
        creation_type: creationType,
        idea_prompt: creationType === 'idea' ? sourceText : '',
        outline_text: creationType === 'outline' ? sourceText : '',
        description_text: creationType === 'descriptions' ? sourceText : '',
        target_page_count: newPageCount,
        style_preset_id: newPresetId,
        style_prompt: newStylePrompt,
        aspect_ratio: newAspectRatio,
        resolution: newResolution,
        language: newLanguage,
      });
      setActiveProject(created);
      syncConfigFields(created);
      const url = new URL(location.href);
      url.searchParams.set('project', created.id);
      history.replaceState(history.state, '', url.toString());

      message.loading({ content: '正在生成结构化大纲…', key: 'banana-create', duration: 0 });
      const withOutline = await bananaApi.generateOutline(created.id);
      message.success({ content: `已生成 ${withOutline.pages?.length || 0} 页大纲`, key: 'banana-create' });
      setActiveProject(withOutline);
      syncConfigFields(withOutline);
      setSelectedPageId(withOutline.pages?.[0]?.id || '');
      setStep(creationType === 'descriptions' ? 'descriptions' : 'outline');
    } catch (err) {
      message.error({ content: (err as Error).message || '创建失败', key: 'banana-create' });
    } finally {
      setBusyAction('');
    }
  };

  const handleDeleteProject = async (projectId: string) => {
    try {
      await bananaApi.deleteProject(projectId);
      setProjects(prev => prev.filter(p => p.id !== projectId));
      message.success('项目已删除');
    } catch (err) {
      message.error((err as Error).message || '删除失败');
    }
  };

  const handleSaveProjectConfig = async () => {
    if (!activeProject) return;
    setBusyAction('save-config');
    try {
      const updated = await bananaApi.updateProject(activeProject.id, {
        title: cfgTitle.trim() || activeProject.title,
        style_preset_id: cfgPresetId,
        style_prompt: cfgStylePrompt,
        aspect_ratio: cfgAspectRatio,
        resolution: cfgResolution,
        detail_level: cfgDetailLevel,
        extra_requirements: cfgExtraReq,
      });
      setActiveProject(updated);
      syncConfigFields(updated);
      message.success('风格与生成参数已保存');
    } catch (err) {
      message.error((err as Error).message || '保存配置失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleUploadStyleImage = async (file: File) => {
    if (!activeProject) return;
    setBusyAction('upload-style');
    try {
      const updated = await bananaApi.uploadStyleImage(activeProject.id, file);
      setActiveProject(updated);
      message.success('风格参考图已上传');
    } catch (err) {
      message.error((err as Error).message || '上传参考图失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleDeleteStyleImage = async () => {
    if (!activeProject) return;
    try {
      const updated = await bananaApi.deleteStyleImage(activeProject.id);
      setActiveProject(updated);
      message.success('已移除风格参考图');
    } catch (err) {
      message.error((err as Error).message || '移除失败');
    }
  };

  const handleGenerateOutline = async () => {
    if (!activeProject) return;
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

  const handleRefineOutline = async () => {
    if (!activeProject || !outlineRefineText.trim()) return;
    setBusyAction('refine-outline');
    try {
      const updated = await bananaApi.refineOutline(activeProject.id, outlineRefineText.trim());
      setActiveProject(updated);
      setSelectedPageId(updated.pages?.[0]?.id || '');
      setOutlineRefineText('');
      message.success('已按指令更新大纲');
    } catch (err) {
      message.error((err as Error).message || '大纲调整失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleGenerateDescriptions = async () => {
    if (!activeProject) return;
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

  const handleRefineDescriptions = async () => {
    if (!activeProject || !descRefineText.trim()) return;
    setBusyAction('refine-descriptions');
    try {
      const updated = await bananaApi.refineDescriptions(activeProject.id, descRefineText.trim());
      setActiveProject(updated);
      setDescRefineText('');
      message.success('已批量修订所有页面视觉描述');
    } catch (err) {
      message.error((err as Error).message || '修订失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleInlinePagePatch = async (pageId: string, patch: Record<string, unknown>) => {
    if (!activeProject) return;
    try {
      const updatedPage = await bananaApi.updatePage(activeProject.id, pageId, patch);
      setActiveProject(prev =>
        prev
          ? {
              ...prev,
              pages: (prev.pages || []).map(p => (p.id === pageId ? updatedPage : p)),
            }
          : prev,
      );
    } catch (err) {
      message.error((err as Error).message || '保存页面失败');
    }
  };

  const handleAddPage = async () => {
    if (!activeProject) return;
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
    if (!activeProject) return;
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
    if (!activeProject) return;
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
    if (!activeProject) return;
    setBusyAction('start-deck');
    try {
      const task = await bananaApi.startDeckImages(activeProject.id, {
        only_missing: overrideOnlyMissing ?? onlyMissing,
        use_cover_as_ref: useCoverAsRef,
      });
      setActiveProject(prev => (prev ? { ...prev, active_task: task } : prev));
      setStep('studio');
      message.info(`已启动 GPT-Image 并发生成（共 ${task.total} 页）`);
    } catch (err) {
      message.error((err as Error).message || '启动生图失败');
    } finally {
      setBusyAction('');
    }
  };

  const handleCancelDeckTask = async () => {
    if (!activeProject) return;
    try {
      await bananaApi.cancelTask(activeProject.id);
      const res = await bananaApi.pollTask(activeProject.id);
      setActiveProject(res.project);
      message.warning('已请求取消批量生图');
    } catch (err) {
      message.error((err as Error).message || '取消失败');
    }
  };

  const handleGenerateSinglePage = async (pageId: string) => {
    if (!activeProject) return;
    setBusyAction(`gen-${pageId}`);
    try {
      const updatedPage = await bananaApi.generateSinglePage(activeProject.id, pageId, {
        use_cover_as_ref: useCoverAsRef,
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
    if (!activeProject || !selectedPage) return;
    if (editMode === 'redraw' && !editInstruction.trim()) {
      message.warning('请输入自然语言修改指令');
      return;
    }
    setBusyAction('edit-page');
    try {
      const updatedPage = await bananaApi.editPageImage(activeProject.id, selectedPage.id, {
        edit_instruction: editInstruction.trim(),
        edit_mode: editMode,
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
    if (!activeProject || !selectedPage) return;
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
    if (!activeProject) return;
    try {
      const mat = await bananaApi.uploadMaterial(activeProject.id, file);
      setActiveProject(prev => (prev ? { ...prev, materials: [mat, ...(prev.materials || [])] } : prev));
      setPickedMaterialIds(prev => [...prev, mat.id]);
      message.success('素材已上传并选中');
    } catch (err) {
      message.error((err as Error).message || '素材上传失败');
    }
  };

  const handleSaveDescAndRegen = async () => {
    if (!activeProject || !selectedPage) return;
    await handleInlinePagePatch(selectedPage.id, {
      title: draftPageTitle,
      description_text: draftPageDesc,
      visual_notes: draftPageVisual,
      layout_notes: draftPageLayout,
    });
    await handleGenerateSinglePage(selectedPage.id);
  };

  // ------------------------------------------------------------------
  // Render helpers
  // ------------------------------------------------------------------

  const presets = status?.presets || [];
  const completedCount = pages.filter(p => Boolean(p.image_url)).length;

  const renderStatusBanner = () => (
    <div className="banana-header">
      <div className="banana-title-group">
        <div>
          <h1>视觉课件</h1>
          <p className="banana-subtitle">
            确认大纲、绘制页面，完成后可与矢量页混排，继续配音和发布。
          </p>
        </div>
      </div>
      <div className="banana-status-bar">
        {status && (
          <>
            <Tag color={status.llm.configured ? 'success' : 'warning'}>
              大纲{status.llm.configured ? '已配置' : '未配置'}
            </Tag>
            <Tag color={status.image.configured ? 'gold' : 'error'}>
              绘图{status.image.configured ? '已配置' : '未配置'}
            </Tag>
          </>
        )}
        <Button size="small" href="/projects">我的课件</Button>
      </div>
    </div>
  );

  // ------------------------------------------------------------------
  // View A: Project Hub & Quick Creation
  // ------------------------------------------------------------------

  if (!activeProject) {
    return (
      <div className="banana-studio">
        {renderStatusBanner()}

        {status && !status.image.configured && (
          <Alert
            type="warning"
            showIcon
            title="尚未检测到 OpenAI 图像生成（GPT-Image）API Key"
            description="请前往「系统配置 → 图片服务 → OpenAI 图像生成」填写 API Key、接口地址和模型名称（如 gpt-image-2.6），配置后本模块即可自动读取。"
            action={
              <Button size="small" type="primary" href="/ai-config#image-service">
                前往配置
              </Button>
            }
          />
        )}

        <Card
          title="新建图像直出 PPT"
          extra={
            <Segmented
              value={creationType}
              onChange={v => setCreationType(v as 'idea' | 'outline' | 'descriptions')}
              options={[
                { label: '一句话构思', value: 'idea' },
                { label: '粘贴已有大纲', value: 'outline' },
                { label: '粘贴页面描述', value: 'descriptions' },
              ]}
            />
          }
        >
          <Space orientation="vertical" size={16} style={{ width: '100%' }}>
            {creationType === 'idea' && (
              <Input.TextArea
                rows={4}
                value={newIdea}
                onChange={e => setNewIdea(e.target.value)}
                placeholder="例如：为企业高管做一份《2026 企业级 AI Agent 落地路线图》，包含痛点诊断、三阶段演进架构、ROI 测算与风险治理，专业克制有数据感…"
              />
            )}
            {creationType === 'outline' && (
              <Input.TextArea
                rows={5}
                value={newOutlineText}
                onChange={e => setNewOutlineText(e.target.value)}
                placeholder="直接粘贴你准备好的分页大纲，AI 会保持原意结构化拆分为每一页…"
              />
            )}
            {creationType === 'descriptions' && (
              <Input.TextArea
                rows={5}
                value={newDescText}
                onChange={e => setNewDescText(e.target.value)}
                placeholder="粘贴详细的逐页文案、版式和配图描述，AI 会自动拆页并保留视觉说明…"
              />
            )}

            <div>
              <div style={{ marginBottom: 8, fontWeight: 600, fontSize: 13 }}>选择视觉风格预设</div>
              <div className="banana-preset-grid">
                {presets.map(preset => (
                  <button
                    key={preset.id}
                    type="button"
                    className={`banana-preset-card${newPresetId === preset.id ? ' is-selected' : ''}`}
                    onClick={() => setNewPresetId(preset.id)}
                  >
                    <div className="banana-preset-swatch" style={{ background: preset.bg_preview }}>
                      <span className="banana-preset-dot" style={{ background: preset.accent }} />
                    </div>
                    <div className="banana-preset-name">{preset.name}</div>
                    <div className="banana-preset-tagline">{preset.tagline}</div>
                  </button>
                ))}
              </div>
            </div>

            <Input
              value={newStylePrompt}
              onChange={e => setNewStylePrompt(e.target.value)}
              placeholder="可选：补充自定义风格说明（例如：品牌主色 #0052D9，极简苹果发布会质感，全中文无衬线字体）"
            />

            <Space wrap size={14} style={{ justifyContent: 'space-between', width: '100%' }}>
              <Space wrap size={12}>
                <span>
                  目标页数：
                  <InputNumber min={3} max={30} value={newPageCount} onChange={v => setNewPageCount(Number(v || 8))} style={{ width: 72 }} />
                </span>
                <span>
                  比例：
                  <Select
                    value={newAspectRatio}
                    onChange={setNewAspectRatio}
                    style={{ width: 96 }}
                    options={['16:9', '4:3', '9:16', '1:1'].map(v => ({ label: v, value: v }))}
                  />
                </span>
                <span>
                  清晰度：
                  <Select
                    value={newResolution}
                    onChange={setNewResolution}
                    style={{ width: 96 }}
                    options={[
                      { label: '1K 快速', value: '1K' },
                      { label: '2K 推荐', value: '2K' },
                      { label: '4K 超清', value: '4K' },
                    ]}
                  />
                </span>
                <span>
                  语言：
                  <Select
                    value={newLanguage}
                    onChange={setNewLanguage}
                    style={{ width: 96 }}
                    options={[
                      { label: '中文', value: 'zh' },
                      { label: 'English', value: 'en' },
                      { label: '日本語', value: 'ja' },
                      { label: '自动', value: 'auto' },
                    ]}
                  />
                </span>
              </Space>

              <Button
                type="primary"
                size="large"
                icon={<ThunderboltOutlined />}
                loading={busyAction === 'create'}
                onClick={handleCreateAndGenerate}
              >
                创建项目并生成大纲
              </Button>
            </Space>
          </Space>
        </Card>

        <Card
          title={`我的图像 PPT 项目 (${projects.length})`}
          extra={
            <Button size="small" icon={<ReloadOutlined />} loading={loadingHub} onClick={() => void loadHub()}>
              刷新
            </Button>
          }
        >
          {loadingHub ? (
            <div style={{ textAlign: 'center', padding: 36 }}>
              <Spin />
            </div>
          ) : projects.length === 0 ? (
            <Empty description="还没有图像 PPT 项目，在上方输入主题即可一键体验端到端出图" />
          ) : (
            <div className="banana-project-grid">
              {projects.map(project => (
                <div key={project.id} className="banana-project-card">
                  <div className="banana-project-cover" onClick={() => void openProject(project.id)}>
                    {project.cover_image_url ? (
                      <img src={project.cover_image_url} alt={project.title} loading="lazy" />
                    ) : (
                      <PictureOutlined style={{ fontSize: 32, opacity: 0.35 }} />
                    )}
                  </div>
                  <div className="banana-project-body">
                    <div className="banana-project-title" title={project.title} onClick={() => void openProject(project.id)}>
                      {project.title}
                    </div>
                    <div className="banana-project-meta">
                      <span>
                        {project.completed_image_count}/{project.page_count} 页已出图
                      </span>
                      <Space size={4}>
                        <Tag>{project.aspect_ratio}</Tag>
                        <Tag>{project.resolution}</Tag>
                      </Space>
                    </div>
                    <Space style={{ justifyContent: 'space-between', width: '100%' }}>
                      <Button size="small" type="primary" onClick={() => void openProject(project.id)}>
                        打开工作台
                      </Button>
                      <Popconfirm title="确认删除该图像 PPT 项目及所有图片？" onConfirm={() => void handleDeleteProject(project.id)}>
                        <Button size="small" danger type="text" icon={<DeleteOutlined />} />
                      </Popconfirm>
                    </Space>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    );
  }

  // ------------------------------------------------------------------
  // View B: Active Project 4-Step Studio
  // ------------------------------------------------------------------

  const activeTask = activeProject.active_task;
  const taskPercent =
    activeTask && activeTask.total > 0
      ? Math.round(((activeTask.completed + activeTask.failed) / activeTask.total) * 100)
      : 0;

  return (
    <div className="banana-studio">
      {renderStatusBanner()}

      <div className="banana-workspace-top">
        <Space wrap size={10}>
          <Button icon={<ArrowLeftOutlined />} onClick={closeProject}>
            项目列表
          </Button>
          <strong style={{ fontSize: 15 }}>{activeProject.title}</strong>
          <Tag>{activeProject.aspect_ratio}</Tag>
          <Tag color="gold">{activeProject.resolution}</Tag>
          <Tag color={completedCount > 0 ? 'success' : 'default'}>
            已出图 {completedCount}/{pages.length}
          </Tag>
        </Space>

        <div className="banana-step-nav">
          {(
            [
              ['config', '1. 风格配置'],
              ['outline', `2. 大纲编排 (${pages.length})`],
              ['descriptions', '3. 视觉描述'],
              ['studio', '4. 图像工作台'],
            ] as [WorkspaceStep, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`banana-step-pill${step === key ? ' is-active' : ''}`}
              onClick={() => setStep(key)}
            >
              {label}
            </button>
          ))}
        </div>

        <Space wrap size={8}>
          <Button type="primary" loading={busyAction === 'unify'} disabled={!completedCount || completedCount !== pages.length || !!busyAction}
            title="首次将所有完成页存入我的课件。再次打开保留精修结果，可在素材中重新选取源页。"
            onClick={async () => {
              setBusyAction('unify');
              try { await openImageDeck(activeProject.id, 'studio_url'); }
              catch (e) { message.error((e as Error).message); }
              finally { setBusyAction(''); }
            }}>精修、制片与发布</Button>
          <Button
            icon={<FullscreenOutlined />}
            disabled={completedCount === 0}
            onClick={() => setSlideshowOpen(true)}
          >
            全屏放映
          </Button>
          <Button
            icon={<FilePptOutlined />}
            disabled={completedCount === 0}
            href={bananaApi.pptxExportUrl(activeProject.id)}
            target="_blank"
          >
            导出 PPTX
          </Button>
          <Button
            icon={<FilePdfOutlined />}
            disabled={completedCount === 0}
            href={bananaApi.pdfExportUrl(activeProject.id)}
            target="_blank"
          >
            导出 PDF
          </Button>
        </Space>
      </div>

      {activeTask && activeTask.status === 'running' && (
        <Card size="small">
          <Space orientation="vertical" size={6} style={{ width: '100%' }}>
            <Space style={{ justifyContent: 'space-between', width: '100%' }}>
              <span>
                <Spin size="small" style={{ marginRight: 8 }} />
                <strong>{activeTask.current_message || '正在并发生成幻灯片图片…'}</strong>
              </span>
              <Button size="small" danger icon={<StopOutlined />} onClick={() => void handleCancelDeckTask()}>
                停止任务
              </Button>
            </Space>
            <Progress percent={taskPercent} status="active" />
          </Space>
        </Card>
      )}

      {/* STEP 1: Style & Settings */}
      {step === 'config' && (
        <Card
          title="风格与输出参数"
          extra={
            <Space>
              <Button icon={<SaveOutlined />} loading={busyAction === 'save-config'} onClick={() => void handleSaveProjectConfig()}>
                保存设置
              </Button>
              <Button type="primary" icon={<ThunderboltOutlined />} loading={busyAction === 'outline'} onClick={() => void handleGenerateOutline()}>
                重新生成大纲
              </Button>
            </Space>
          }
        >
          <Space orientation="vertical" size={16} style={{ width: '100%' }}>
            <Input addonBefore="项目标题" value={cfgTitle} onChange={e => setCfgTitle(e.target.value)} />

            <div>
              <div style={{ marginBottom: 8, fontWeight: 600, fontSize: 13 }}>视觉风格预设</div>
              <div className="banana-preset-grid">
                {presets.map(preset => (
                  <button
                    key={preset.id}
                    type="button"
                    className={`banana-preset-card${cfgPresetId === preset.id ? ' is-selected' : ''}`}
                    onClick={() => setCfgPresetId(preset.id)}
                  >
                    <div className="banana-preset-swatch" style={{ background: preset.bg_preview }}>
                      <span className="banana-preset-dot" style={{ background: preset.accent }} />
                    </div>
                    <div className="banana-preset-name">{preset.name}</div>
                    <div className="banana-preset-tagline">{preset.tagline}</div>
                  </button>
                ))}
              </div>
            </div>

            <Input.TextArea
              rows={3}
              value={cfgStylePrompt}
              onChange={e => setCfgStylePrompt(e.target.value)}
              placeholder="补充自定义风格描述（会叠加在所选预设之上）"
            />

            <Card size="small" title="自定义风格参考图（可选）">
              <Space align="center" wrap>
                <input
                  ref={styleFileRef}
                  type="file"
                  accept="image/*"
                  hidden
                  onChange={e => {
                    const f = e.target.files?.[0];
                    if (f) void handleUploadStyleImage(f);
                    e.target.value = '';
                  }}
                />
                <Button icon={<UploadOutlined />} loading={busyAction === 'upload-style'} onClick={() => styleFileRef.current?.click()}>
                  上传参考图
                </Button>
                {activeProject.style_ref_image_url && (
                  <>
                    <img
                      src={activeProject.style_ref_image_url}
                      alt="风格参考图"
                      style={{ height: 64, borderRadius: 8, border: '1px solid var(--lp-border)' }}
                    />
                    <Button size="small" danger onClick={() => void handleDeleteStyleImage()}>
                      移除参考图
                    </Button>
                  </>
                )}
                <span style={{ fontSize: 12, color: 'var(--lp-secondary)' }}>
                  上传后，每页生图都会通过 GPT-Image 多图参考延续该图的视觉配色与版面气质。
                </span>
              </Space>
            </Card>

            <Space wrap size={14}>
              <span>
                比例：
                <Select
                  value={cfgAspectRatio}
                  onChange={setCfgAspectRatio}
                  style={{ width: 96 }}
                  options={['16:9', '4:3', '9:16', '1:1'].map(v => ({ label: v, value: v }))}
                />
              </span>
              <span>
                清晰度：
                <Select
                  value={cfgResolution}
                  onChange={setCfgResolution}
                  style={{ width: 108 }}
                  options={[
                    { label: '1K 快速', value: '1K' },
                    { label: '2K 推荐', value: '2K' },
                    { label: '4K 超清', value: '4K' },
                  ]}
                />
              </span>
              <span>
                文字密度：
                <Select
                  value={cfgDetailLevel}
                  onChange={setCfgDetailLevel}
                  style={{ width: 112 }}
                  options={[
                    { label: '极简精炼', value: 'concise' },
                    { label: '均衡推荐', value: 'default' },
                    { label: '详实完整', value: 'detailed' },
                  ]}
                />
              </span>
            </Space>

            <Input.TextArea
              rows={2}
              value={cfgExtraReq}
              onChange={e => setCfgExtraReq(e.target.value)}
              placeholder="全局额外要求（例如：不要使用饼图、右下角不要出现页码或水印）"
            />
          </Space>
        </Card>
      )}

      {/* STEP 2: Outline Editor & Vibe Refine */}
      {step === 'outline' && (
        <Space orientation="vertical" size={14} style={{ width: '100%' }}>
          <div className="banana-vibe-bar">
            <Input
              value={outlineRefineText}
              onChange={e => setOutlineRefineText(e.target.value)}
              onPressEnter={() => void handleRefineOutline()}
              placeholder="Vibe 调整大纲：例如「精简到 6 页」「在第 3 页后增加一页竞品对比」「把语气改得更适合投资人」…"
            />
            <Button
              type="primary"
              icon={<SendOutlined />}
              loading={busyAction === 'refine-outline'}
              onClick={() => void handleRefineOutline()}
            >
              AI 调整大纲
            </Button>
          </div>

          <Space wrap style={{ justifyContent: 'space-between', width: '100%' }}>
            <Space>
              <Button icon={<PlusOutlined />} onClick={() => void handleAddPage()}>
                新增一页
              </Button>
              <Button icon={<ReloadOutlined />} loading={busyAction === 'outline'} onClick={() => void handleGenerateOutline()}>
                重新生成大纲
              </Button>
            </Space>
            <Space>
              <Button onClick={() => void handleStartDeckGeneration(false)} loading={busyAction === 'start-deck'}>
                跳过描述直接生图
              </Button>
              <Button
                type="primary"
                icon={<ThunderboltOutlined />}
                loading={busyAction === 'descriptions'}
                disabled={pages.length === 0}
                onClick={() => void handleGenerateDescriptions()}
              >
                下一步：生成页面视觉描述
              </Button>
            </Space>
          </Space>

          {pages.length === 0 ? (
            <Empty description="暂无大纲页面，点击「重新生成大纲」或「新增一页」" />
          ) : (
            <div className="banana-outline-list">
              {pages.map((page, idx) => (
                <div key={page.id} className="banana-page-card">
                  <div className="banana-page-card-head">
                    <Space size={6}>
                      <Tag color={idx === 0 ? 'gold' : 'default'}>{idx === 0 ? '封面 P1' : `P${idx + 1}`}</Tag>
                      {page.part && <Tag>{page.part}</Tag>}
                    </Space>
                    <Space size={4}>
                      <Button size="small" type="text" icon={<ArrowUpOutlined />} disabled={idx === 0} onClick={() => void handleMovePage(page.id, -1)} />
                      <Button size="small" type="text" icon={<ArrowDownOutlined />} disabled={idx === pages.length - 1} onClick={() => void handleMovePage(page.id, 1)} />
                      <Popconfirm title="删除该页？" onConfirm={() => void handleDeletePage(page.id)}>
                        <Button size="small" type="text" danger icon={<DeleteOutlined />} />
                      </Popconfirm>
                    </Space>
                  </div>
                  <Input
                    defaultValue={page.title}
                    key={`${page.id}-t-${page.updated_at}`}
                    onBlur={e => {
                      const val = e.target.value.trim();
                      if (val && val !== page.title) void handleInlinePagePatch(page.id, { title: val });
                    }}
                    placeholder="页面标题"
                  />
                  <Input.TextArea
                    rows={3}
                    defaultValue={page.outline_points.join('\n')}
                    key={`${page.id}-p-${page.updated_at}`}
                    onBlur={e => {
                      const pts = e.target.value
                        .split('\n')
                        .map(s => s.trim())
                        .filter(Boolean);
                      if (pts.join('\n') !== page.outline_points.join('\n')) {
                        void handleInlinePagePatch(page.id, { outline_points: pts });
                      }
                    }}
                    placeholder="每行一条核心要点"
                  />
                </div>
              ))}
            </div>
          )}
        </Space>
      )}

      {/* STEP 3: Visual Page Descriptions */}
      {step === 'descriptions' && (
        <Space orientation="vertical" size={14} style={{ width: '100%' }}>
          <div className="banana-vibe-bar">
            <Input
              value={descRefineText}
              onChange={e => setDescRefineText(e.target.value)}
              onPressEnter={() => void handleRefineDescriptions()}
              placeholder="Vibe 批量修订描述：例如「所有内容页减少 30% 文字」「每页增加一个明确的数据图表建议」…"
            />
            <Button
              type="primary"
              icon={<SendOutlined />}
              loading={busyAction === 'refine-descriptions'}
              onClick={() => void handleRefineDescriptions()}
            >
              AI 批量修订
            </Button>
          </div>

          <Card size="small">
            <Space wrap style={{ justifyContent: 'space-between', width: '100%' }}>
              <Space wrap size={16}>
                <Tooltip title="未上传自定义风格参考图时，先生成第 1 页封面再作为后续各页的视觉参考，显著提升整套一致性">
                  <Space size={6}>
                    <Switch checked={useCoverAsRef} onChange={setUseCoverAsRef} size="small" />
                    <span style={{ fontSize: 13 }}>首图风格锚定</span>
                  </Space>
                </Tooltip>
                <Space size={6}>
                  <Switch checked={onlyMissing} onChange={setOnlyMissing} size="small" />
                  <span style={{ fontSize: 13 }}>仅生成尚未出图的页面</span>
                </Space>
              </Space>

              <Space>
                <Button icon={<ReloadOutlined />} loading={busyAction === 'descriptions'} onClick={() => void handleGenerateDescriptions()}>
                  重新生成全部描述
                </Button>
                <Button
                  type="primary"
                  size="large"
                  icon={<PlayCircleOutlined />}
                  loading={busyAction === 'start-deck' || taskRunning}
                  disabled={pages.length === 0}
                  onClick={() => void handleStartDeckGeneration()}
                >
                  开始并发整页生图 (GPT-Image)
                </Button>
              </Space>
            </Space>
          </Card>

          <div className="banana-outline-list">
            {pages.map((page, idx) => (
              <div key={page.id} className="banana-page-card">
                <div className="banana-page-card-head">
                  <Space>
                    <Tag color={idx === 0 ? 'gold' : 'default'}>P{idx + 1}</Tag>
                    <strong>{page.title}</strong>
                  </Space>
                  {page.image_url && (
                    <Tag color="success" icon={<CheckCircleOutlined />}>
                      已出图 v{page.current_version_number}
                    </Tag>
                  )}
                </div>
                <Input.TextArea
                  rows={4}
                  defaultValue={page.description_text}
                  key={`${page.id}-desc-${page.updated_at}`}
                  onBlur={e => {
                    if (e.target.value !== page.description_text) {
                      void handleInlinePagePatch(page.id, { description_text: e.target.value });
                    }
                  }}
                  placeholder="页面文字（将直接渲染到幻灯片画面上）"
                />
                <Input
                  addonBefore="配图/图表"
                  defaultValue={page.visual_notes}
                  key={`${page.id}-vis-${page.updated_at}`}
                  onBlur={e => {
                    if (e.target.value !== page.visual_notes) {
                      void handleInlinePagePatch(page.id, { visual_notes: e.target.value });
                    }
                  }}
                  placeholder="需要绘制的图表、插画或可视化元素"
                />
                <Input
                  addonBefore="版式重点"
                  defaultValue={page.layout_notes}
                  key={`${page.id}-lay-${page.updated_at}`}
                  onBlur={e => {
                    if (e.target.value !== page.layout_notes) {
                      void handleInlinePagePatch(page.id, { layout_notes: e.target.value });
                    }
                  }}
                  placeholder="版面分区结构与第一视觉焦点"
                />
              </div>
            ))}
          </div>
        </Space>
      )}

      {/* STEP 4: Slide Image Studio (Filmstrip + Mask Canvas + Vibe Inspector) */}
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
                    icon={<PlayCircleOutlined />}
                    loading={taskRunning}
                    onClick={() => void handleStartDeckGeneration(true)}
                  />
                </Tooltip>
                <Tooltip title="新增页面">
                  <Button size="small" icon={<PlusOutlined />} onClick={() => void handleAddPage()} />
                </Tooltip>
              </Space>
            </Space>

            {pages.map((page, idx) => (
              <button
                key={page.id}
                type="button"
                className={`banana-thumb-item${selectedPage?.id === page.id ? ' is-active' : ''}`}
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
          <div>
            {selectedPage ? (
              <Space orientation="vertical" size={12} style={{ width: '100%' }}>
                {selectedPage.error_message && (
                  <Alert type="error" showIcon title="本页上次生成出现异常" description={selectedPage.error_message} />
                )}

                <MaskCanvas
                  imageUrl={selectedPage.image_url}
                  title={selectedPage.title}
                  aspectRatio={activeProject.aspect_ratio}
                  selectMode={selectMode}
                  onToggleSelectMode={setSelectMode}
                  bboxes={maskBBoxes}
                  onChangeBBoxes={setMaskBBoxes}
                  busy={busyAction === `gen-${selectedPage.id}` || busyAction === 'edit-page'}
                  onOpenFullscreen={() => setSlideshowOpen(true)}
                />

                <Card size="small">
                  <Space wrap style={{ justifyContent: 'space-between', width: '100%' }}>
                    <Space wrap>
                      <Button
                        type="primary"
                        icon={<ReloadOutlined />}
                        loading={busyAction === `gen-${selectedPage.id}`}
                        onClick={() => void handleGenerateSinglePage(selectedPage.id)}
                      >
                        {selectedPage.image_url ? '重新生成本页' : '生成本页幻灯片'}
                      </Button>
                      <Button
                        icon={<PlayCircleOutlined />}
                        loading={taskRunning}
                        onClick={() => void handleStartDeckGeneration(false)}
                      >
                        全部重新并发生成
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
              <Empty description="请先在左侧添加或选择页面" />
            )}
          </div>

          {/* Right Vibe Inspector */}
          <div className="banana-inspector-col">
            <Tabs
              size="small"
              items={[
                {
                  key: 'vibe',
                  label: 'Vibe 改图',
                  children: (
                    <Space orientation="vertical" size={12} style={{ width: '100%' }}>
                      <Segmented
                        block
                        value={editMode}
                        onChange={v => setEditMode(v as 'redraw' | 'erase')}
                        options={[
                          { label: '局部 / 整页重绘', value: 'redraw' },
                          { label: '框选智能擦除', value: 'erase' },
                        ]}
                      />

                      {maskBBoxes.length > 0 ? (
                        <Alert
                          type="info"
                          title={`已锁定 ${maskBBoxes.length} 处框选区域，将优先修改框选内画面并保持其余部分不变`}
                        />
                      ) : (
                        <div style={{ fontSize: 12, color: 'var(--lp-secondary)' }}>
                          提示：点击画布上方「框选局部区域」可直接拉框指定修改位置；不框选则对整页执行自然语言精修。
                        </div>
                      )}

                      <Input.TextArea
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

                      <div>
                        <Space style={{ justifyContent: 'space-between', width: '100%', marginBottom: 6 }}>
                          <span style={{ fontSize: 12, fontWeight: 600 }}>附加参考素材（可多选）</span>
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
                            <Button size="small" icon={<UploadOutlined />} onClick={() => materialFileRef.current?.click()}>
                              上传素材
                            </Button>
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
                                    onClick={() =>
                                      setPickedMaterialIds(prev =>
                                        prev.includes(mat.id) ? prev.filter(id => id !== mat.id) : [...prev, mat.id],
                                      )
                                    }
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
                        disabled={!selectedPage?.image_url}
                        loading={busyAction === 'edit-page'}
                        onClick={() => void handleEditCurrentPage()}
                      >
                        {editMode === 'erase' ? '执行智能擦除 (GPT-Image)' : '执行 Vibe 改图 (GPT-Image)'}
                      </Button>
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
                            await handleInlinePagePatch(selectedPage.id, {
                              title: draftPageTitle,
                              description_text: draftPageDesc,
                              visual_notes: draftPageVisual,
                              layout_notes: draftPageLayout,
                            });
                            message.success('本页描述已保存');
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
