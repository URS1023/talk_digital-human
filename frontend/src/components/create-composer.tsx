import { lazy, Suspense, useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Alert, Button, Card, Checkbox, Empty, Form, Input, InputNumber, Modal, Select, Space, Spin, Tag, Tooltip, Upload } from 'antd';
import {
  ArrowLeftOutlined,
  ArrowRightOutlined,
  CheckOutlined,
  DownOutlined,
  EditOutlined,
  InboxOutlined,
  InfoCircleOutlined,
  LinkOutlined,
  PaperClipOutlined,
  ReloadOutlined,
  UpOutlined,
} from '@ant-design/icons';
import { errorText, request, type ApiData } from '../api';
import { useCreationDraft } from './creation-draft';
import CreationAssistant from './creation-assistant';
import { creationModeFields, pptStyleChanges, pptStyleOptions, pptStyleSelection, videoExplainer } from '../creation-content-mode';
import { modalFocus } from './modal-focus';
import { useTemplateModalFocus } from './templates';
import { contentSource, sourceExtensions as extensions } from './source-materials';
import { YUNZHI_ICONS, YunzhiIcon } from './yunzhi-assets';
import { navigatePage } from '../navigation';

const TemplatePackages = lazy(() => import('../pages/template-packages'));

const AUDIENCE_META: Array<{ value: string; desc: string; icon: string }> = [
  { value: '普通大众', desc: '通俗易懂，逻辑清晰直观', icon: YUNZHI_ICONS.wizSmart },
  { value: '学生群体', desc: '知识拆解与课堂互动导向', icon: YUNZHI_ICONS.sceneEducation },
  { value: '企业管理层', desc: '结论先行，突出战略与数据', icon: YUNZHI_ICONS.sceneBusiness },
  { value: '技术团队', desc: '架构图解、原理与工程细节', icon: YUNZHI_ICONS.sceneTech },
  { value: '培训学员', desc: '实操步骤与案例拆解为主', icon: YUNZHI_ICONS.sceneTraining },
  { value: '销售团队', desc: '卖点提炼、场景对比与转化', icon: YUNZHI_ICONS.sceneMarketing },
  { value: '学术研究者', desc: '严谨论证、实验方法与文献', icon: YUNZHI_ICONS.sceneReport },
  { value: '投资人', desc: '商业模式、增长与财务指标', icon: YUNZHI_ICONS.sceneFinance },
  { value: '客户群体', desc: '价值主张、方案演示与落地', icon: YUNZHI_ICONS.sceneBusiness },
  { value: '项目团队', desc: '里程碑、分工与进度复盘', icon: YUNZHI_ICONS.sceneReport },
  { value: '行业专家', desc: '前沿趋势与专业深度洞察', icon: YUNZHI_ICONS.sceneMedical },
  { value: '自定义', desc: '手动填写专属受众画像', icon: YUNZHI_ICONS.wizCustomStyle },
];

const LANGUAGE_META = [
  { value: 'zh', label: '中文', desc: '简体中文专业排版', icon: YUNZHI_ICONS.wizOutline },
  { value: 'en', label: 'English', desc: 'English Keynote Layout', icon: YUNZHI_ICONS.wizEditorial },
];

const PAGE_COUNT_META = [
  { value: 'ai_decide', label: '智能决策', desc: 'AI 自动规划 8~15 页最佳节奏', icon: YUNZHI_ICONS.wizSmart },
  { value: 'custom_range', label: '自定义页数', desc: '手动设定最少与最多页数范围', icon: YUNZHI_ICONS.wizDetailed },
];

const choices = (pairs: string[][]) => pairs.map(([value, label]) => ({ value, label }));
const speechStages = ['speech_script', 'narration_audio', 'video'];
const stages = choices([['outline', '生成大纲'], ['template', '选择模板'], ['ppt', '生成 PPT'], ['speech_script', '生成演讲稿'], ['narration_audio', '生成配音'], ['video', '导出讲解视频']]);
const defaults = { topic: '', requirements: '', content_mode: 'presentation', scenario: 'general', audience_type: '普通大众', custom_audience: '', page_count_mode: 'ai_decide', min_pages: 8, max_pages: 15, ppt_style: 'general', custom_style_prompt: '', language: 'zh', render_mode: 'html', generation_mode: 'freeform', package_version_id: '', network_mode: false, include_transition_pages: false, include_page_numbers: true, file_processing_mode: 'markitdown', content_analysis_depth: 'fast', content_urls: '', unattended_mode: false, unattended_template_mode: 'auto', unattended_template_id: '', unattended_speech_template_id: '', stop_at_stage: 'ppt', unattended_notify_in_app: true, unattended_notify_email: false };
const urls = (value: string) => String(value || '').split(/[\n,;\t ]+/).map(item => item.trim()).filter(Boolean).slice(0, 50);

const STYLE_CARDS: Record<string, { desc: string; image: string; swatches: string[] }> = {
  general: { desc: '智能平衡排版密度与视觉层次，适合大多数汇报', image: YUNZHI_ICONS.wizSmart, swatches: ['#4f6ef7', '#8b5cf6', '#e0e7ff'] },
  keynote: { desc: '大气留白与强对比金句卡片，适合公开演讲', image: YUNZHI_ICONS.wizKeynote, swatches: ['#0f172a', '#3b82f6', '#38bdf8'] },
  editorial: { desc: '杂志网格与精炼排版逻辑，重点清晰克制', image: YUNZHI_ICONS.wizEditorial, swatches: ['#1e293b', '#f97316', '#fef3c7'] },
  [videoExplainer]: { desc: '面向无旁白动态图解与视觉化演绎的分镜镜头', image: YUNZHI_ICONS.wizDiagram, swatches: ['#0d9488', '#6366f1', '#ccfbf1'] },
  custom: { desc: '自行描述主色、字体或行业氛围视觉语言', image: YUNZHI_ICONS.wizCustomStyle, swatches: ['#ec4899', '#8b5cf6', '#fbcfe8'] },
};

function projectURL(value: unknown) {
  if (typeof value !== 'string' || !value) return '';
  try { const url = new URL(value, location.origin); return url.origin === location.origin && url.pathname.startsWith('/projects/') ? url.pathname + url.search + url.hash : ''; } catch { return ''; }
}

function CreationTemplatePicker({ children, onClose }: { children: ReactNode; onClose: () => void }) {
  useTemplateModalFocus();
  return <Modal open title="选择模板包" width={1100} onCancel={onClose} footer={<Button onClick={onClose}>返回创建</Button>} modalRender={modalFocus}>{children}</Modal>;
}

export default function CreateComposer({ data }: { data: ApiData }) {
  const { draft, feedback, setFeedback } = useCreationDraft();
  const [form] = Form.useForm();
  const fromStartStep = new URLSearchParams(location.search).get('step') === 'params';
  const [initial] = useState(() => ({
    ...defaults,
    scenario: data.selectedScenario || 'general',
    ...data.createDefaults,
    unattended_template_id: String(data.templateOptions?.[0]?.id || ''),
    ...draft.current.fields,
    ...(data.creationMode === 'document' ? { content_mode: 'presentation' } : {}),
    ...(new URLSearchParams(location.search).has('scenario') ? { scenario: data.selectedScenario || 'general' } : {}),
  }));
  const [pickingTemplate, setPickingTemplate] = useState(false);
  const [topicExpanded, setTopicExpanded] = useState(() => !(fromStartStep && String(initial.topic || '').trim()));
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const pptStyleId = useId();
  const advancedId = useId();
  const topicId = useId();
  const advancedTrigger = useRef<HTMLButtonElement>(null);
  const watched = Form.useWatch(values => values, { form, preserve: true });
  const values = creationModeFields({ ...initial, ...watched });
  const isVideo = values.content_mode === videoExplainer;
  const selectedStyle = pptStyleSelection(values);
  const [sourceTab, setSourceTab] = useState<string>(() => {
    if (data.initialSourceTab === 'url') return 'url';
    if (draft.current.sourceTab === 'url' && urls(initial.content_urls).length) return 'url';
    if (draft.current.files.length) return 'file';
    if (urls(initial.content_urls).length) return 'url';
    return data.initialSourceTab || draft.current.sourceTab;
  });
  const [files, setFiles] = useState<File[]>(draft.current.files);
  const [warning, setWarning] = useState('');
  const [chatOpen, setChatOpen] = useState(!!draft.current.chatOpen);
  const { pending, error, redirect } = feedback;
  const locked = draft;
  const mounted = useRef(true);
  useEffect(() => () => { mounted.current = false; }, []);
  const remember = () => { draft.current.fields = form.getFieldsValue(true); };
  const chooseSource = (value: string) => { draft.current.sourceTab = value; setSourceTab(value); };
  const changeFiles = (update: (current: File[]) => File[]) => setFiles(current => { const next = update(current); draft.current.files = next; return next; });
  const [packages, setPackages] = useState<ApiData[]>([]);
  const [packageError, setPackageError] = useState('');
  const [packageLoading, setPackageLoading] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const fast = values.generation_mode === 'package';
  const links = urls(values.content_urls);
  const source = contentSource(files.length, links.length);
  const sourceSummary = [files.length ? `${files.length} 个附件` : '', links.length ? `${links.length} 个链接` : ''].filter(Boolean).join(' · ') || '仅主题与需求';
  const [speechTemplates, setSpeechTemplates] = useState<ApiData[] | null>(null);
  const [speechUnavailable, setSpeechUnavailable] = useState(false);
  const wantsSpeechTemplates = !!data.user?.is_admin && !!values.unattended_mode && speechStages.includes(values.stop_at_stage);
  const selectedPackage = packages.find(item => String(item.id) === String(values.package_version_id));

  useEffect(() => {
    if (!wantsSpeechTemplates || speechTemplates || speechUnavailable) return;
    const controller = new AbortController();
    request('/api/speech-style-templates', 'GET', undefined, controller.signal).then(result => {
      if (controller.signal.aborted) return;
      if (!Array.isArray(result.templates)) throw new Error('讲稿模板列表无效');
      const list = result.templates;
      setSpeechTemplates(list);
      const current = form.getFieldValue('unattended_speech_template_id');
      if (current && !list.some((item: ApiData) => String(item.id) === String(current))) form.setFieldValue('unattended_speech_template_id', '');
    }).catch(() => { if (!controller.signal.aborted) setSpeechUnavailable(true); });
    return () => controller.abort();
  }, [wantsSpeechTemplates, speechTemplates, speechUnavailable, form]);

  useEffect(() => {
    if (!fast) return;
    const controller = new AbortController();
    setPackageLoading(true);
    setPackageError('');
    request('/api/global-master-templates/packages', 'GET', undefined, controller.signal).then(result => {
      if (controller.signal.aborted) return;
      if (!Array.isArray(result.packages)) throw new Error('模板包列表无效，请重试');
      const published = result.packages.filter(item => item.status === 'published');
      setPackages(published);
      const current = form.getFieldValue('package_version_id');
      if (!current || !published.some(item => String(item.id) === String(current))) {
        const preferred = published.find(item => item.is_default);
        form.setFieldValue('package_version_id', preferred ? String(preferred.id) : '');
      }
    }).catch(reason => { if (!controller.signal.aborted) setPackageError(reason.message); })
      .finally(() => { if (!controller.signal.aborted) setPackageLoading(false); });
    return () => controller.abort();
  }, [fast, refresh, form]);

  function addFile(file: File) {
    if (!extensions.includes(file.name.split('.').pop()?.toLowerCase() || '')) setWarning(`不支持的文件类型：${file.name}`);
    else if (file.size > 100 * 1024 * 1024) setWarning(`文件超过 100MB：${file.name}`);
    else changeFiles(current => current.some(item => item.name === file.name && item.size === file.size) ? current : [...current, file]);
    return false;
  }

  async function submit(submitted: ApiData) {
    if (locked.current.locked) return;
    const input = creationModeFields({ ...initial, ...form.getFieldsValue(true), ...submitted });
    const usePackage = input.generation_mode === 'package';
    const inputFiles = input.content_mode === videoExplainer ? [] : files;
    const inputLinks = urls(input.content_urls);
    const inputSource = contentSource(inputFiles.length, inputLinks.length);
    setFeedback({ pending: false, error: '', redirect: '' });
    if (usePackage && (packageLoading || packageError || !packages.some(item => String(item.id) === input.package_version_id))) {
      setFeedback({ pending: false, redirect: '', error: '快速模式需要先选择一个已发布的模板包。' });
      form.scrollToField('package_version_id', { focus: true });
      return;
    }
    let min = Math.min(50, Math.max(5, Math.trunc(Number(input.min_pages) || 8)));
    let max = Math.min(50, Math.max(5, Math.trunc(Number(input.max_pages) || 15)));
    if (min > max) [min, max] = [max, min];
    form.setFieldsValue({ min_pages: min, max_pages: max });
    remember();
    Object.assign(input, {
      min_pages: min,
      max_pages: max,
      render_mode: usePackage ? 'svg' : input.render_mode,
      package_version_id: usePackage ? input.package_version_id : '0',
      unattended_mode: !!data.user?.is_admin && !!input.unattended_mode,
      unattended_template_id: input.unattended_template_mode === 'global' ? input.unattended_template_id : '',
      unattended_speech_template_id: speechStages.includes(input.stop_at_stage) ? input.unattended_speech_template_id : '',
    });
    const body = new FormData();
    for (const key of Object.keys(defaults).filter(key => key !== 'content_urls')) {
      const value = input[key];
      body.append(key, typeof value === 'boolean' ? String(value) : String(value ?? '').trim());
    }
    body.append('content_source', inputSource);
    if (inputLinks.length) body.append('content_urls', inputLinks.join('\n'));
    inputFiles.forEach(file => body.append('file_upload', file));
    locked.current.locked = true;
    setFeedback({ pending: true, error: '', redirect: '' });
    let navigating = false;
    try {
      const response = await fetch('/projects/create-and-confirm', { method: 'POST', credentials: 'same-origin', headers: { Accept: 'application/json' }, body });
      const result = await response.json().catch(() => ({}));
      const target = projectURL(result.redirect_url);
      if (response.ok && result.status === 'success' && target) {
        navigating = true;
        draft.current.fields = undefined;
        draft.current.files = [];
        draft.current.sourceTab = 'manual';
        location.assign(target);
        return;
      }
      setFeedback({ pending: false, redirect: target, error: errorText(result.detail || result.message || `创建失败（HTTP ${response.status}）`) });
    } catch (reason) {
      setFeedback({ pending: false, redirect: '', error: (reason as Error).message });
    } finally {
      if (!navigating) {
        locked.current.locked = false;
        setFeedback(current => ({ ...current, pending: false }));
      }
    }
  }

  const select = (name: string, label: string, options: { value: string; label: string }[], disabled = false) => (
    <Form.Item name={name} label={label}>
      <Select aria-label={label} options={options} disabled={pending || disabled} />
    </Form.Item>
  );
  const check = (name: string, label: string) => (
    <Form.Item name={name} valuePropName="checked" className="create-checkbox">
      <Checkbox>{label}</Checkbox>
    </Form.Item>
  );

  const availableStyles = data.creationMode === 'document'
    ? pptStyleOptions.filter(item => item.value !== videoExplainer)
    : pptStyleOptions;

  const chooseGenerationMode = (mode: 'freeform' | 'package') => {
    if (pending) return;
    form.setFieldsValue({ generation_mode: mode, ...(mode === 'package' ? { render_mode: 'svg' } : {}) });
    remember();
  };

  const chooseStyle = (value: string) => {
    if (pending) return;
    form.setFieldsValue(pptStyleChanges(value));
    remember();
  };

  async function selectPackage(pkg: ApiData) {
    if (pending || pkg.status !== 'published') return;
    setPackages(current => [pkg, ...current.filter(item => item.id !== pkg.id)]);
    form.setFieldsValue({ generation_mode: 'package', package_version_id: String(pkg.id), render_mode: 'svg' });
    remember();
    setPickingTemplate(false);
  }

  const openChat = (open: boolean) => { draft.current.chatOpen = open; setChatOpen(open); };
  const scenarioList = (data.scenarios?.length ? data.scenarios : [{ id: 'general', name: '通用' }]).map((item: ApiData) => ({ value: item.id, label: item.name }));

  const formProps = {
    name: 'create',
    form,
    layout: 'vertical' as const,
    initialValues: initial,
    disabled: pending,
    scrollToFirstError: { focus: true },
    onFinish: submit,
    onValuesChange: (changed: ApiData) => {
      if (changed.generation_mode === 'package') form.setFieldValue('render_mode', 'svg');
      remember();
    },
    onKeyDown: (event: KeyboardEvent<HTMLFormElement>) => {
      if (!event.nativeEvent.isComposing && (event.ctrlKey || event.metaKey) && event.key === 'Enter') {
        event.preventDefault();
        if (!locked.current.locked) form.submit();
      }
    },
    onFinishFailed: ({ errorFields }: { errorFields: { name: (string | number)[] }[] }) => {
      const first = errorFields[0];
      if (!first) return;
      if (first.name.includes('topic')) setTopicExpanded(true);
      requestAnimationFrame(() => { if (mounted.current) form.scrollToField(first.name, { focus: true }); });
    },
  };

  const picker = pickingTemplate && (
    <CreationTemplatePicker onClose={() => setPickingTemplate(false)}>
      <Suspense fallback={<div role="status"><Spin />正在加载模板包…</div>}>
        <TemplatePackages admin={!!data.user?.is_admin} preferred={Number(values.package_version_id) || 0} selecting pickOnly onSelect={selectPackage} />
      </Suspense>
    </CreationTemplatePicker>
  );

  const extraActiveCount = [
    values.network_mode,
    values.include_transition_pages,
    values.render_mode === 'svg',
    values.unattended_mode,
    values.scenario && values.scenario !== 'general',
  ].filter(Boolean).length;

  return (
    <div className="creation-composer">
      <div className="ac-wizard-topbar">
        <div className="ac-guide-bubble">
          <span className="ac-guide-bubble__dot" aria-hidden="true" />
          <span>已进入参数配置。确认后，我会为你生成可编辑的 PPT 大纲。</span>
        </div>

        <Space size={8} wrap className="creation-composer__step-actions">
          {String(values.topic || '').trim() && (
            <button
              type="button"
              className="ac-topic-pill"
              aria-expanded={topicExpanded}
              aria-controls={topicId}
              onClick={() => setTopicExpanded(v => !v)}
            >
              <EditOutlined style={{ color: 'var(--ac-primary)' }} aria-hidden />
              <span className="ac-topic-pill__text">{values.topic}</span>
              <span className="ac-topic-pill__edit">{topicExpanded ? '收起' : '修改'}</span>
            </button>
          )}
          <Button
            icon={<ArrowLeftOutlined aria-hidden />}
            onClick={() => { remember(); navigatePage('/create'); }}
          >
            上一步
          </Button>
        </Space>
      </div>

      <Form {...formProps}>
        <div className="ac-config-card">
          <div className="ac-config-card__header">
            <span className="ac-config-card__title">
              <YunzhiIcon src={YUNZHI_ICONS.navSettings} size={26} />
              <span>PPT 参数配置</span>
            </span>
            <Space size={8} wrap>
              {!topicExpanded && (
                <Tag color="geekblue" style={{ margin: 0, borderRadius: 999, padding: '2px 10px' }}>
                  {sourceSummary}
                </Tag>
              )}
              <Button
                size="small"
                icon={<YunzhiIcon src={YUNZHI_ICONS.wizAiChat} size={18} />}
                aria-pressed={chatOpen}
                disabled={pending}
                onClick={() => openChat(!chatOpen)}
              >
                {chatOpen ? '收起 AI 对话' : 'AI 对话填写'}
              </Button>
            </Space>
          </div>

          {chatOpen && (
            <Card size="small" title="AI 对话需求助手" className="ac-assistant-inline">
              <CreationAssistant form={form} files={files} disabled={pending} draft={draft} addFile={isVideo ? undefined : addFile} onChange={remember} />
            </Card>
          )}

          {/* Compact Topic / Reference Block (hidden neatly when already entered on Step 1) */}
          <div id={topicId} style={{ display: topicExpanded ? 'flex' : 'none', flexDirection: 'column', gap: 14 }}>
            <div className="ac-ai-prompt-box" style={{ minHeight: 132 }}>
              <Form.Item name="topic" rules={[{ required: true, whitespace: true, message: '请先填写 PPT 主题' }]} style={{ margin: 0 }}>
                <Input
                  variant="borderless"
                  aria-label="PPT 主题"
                  placeholder="输入您想要生成的 PPT 主题（必填）…"
                  onPressEnter={event => {
                    if (!event.nativeEvent.isComposing && !event.ctrlKey && !event.metaKey) {
                      event.preventDefault();
                      form.getFieldInstance('requirements')?.focus();
                    }
                  }}
                />
              </Form.Item>
              <Form.Item name="requirements" style={{ margin: 0 }}>
                <Input.TextArea
                  variant="borderless"
                  aria-label="具体需求"
                  autoSize={{ minRows: 2, maxRows: 5 }}
                  placeholder="补充说明（选填）：重点内容、章节思路、目标受众或风格偏好…"
                />
              </Form.Item>
            </div>

            {!isVideo && (
              <>
                <div className="creation-composer__source-pills" role="group" aria-label="添加参考资料方式">
                  {[
                    { value: 'manual', label: '仅用主题与需求', icon: <YunzhiIcon src={YUNZHI_ICONS.wizOutline} size={18} />, disabled: source !== 'manual' },
                    { value: 'file', label: '上传参考文档', icon: <YunzhiIcon src={YUNZHI_ICONS.wizUpload} size={18} />, disabled: false },
                    { value: 'url', label: '添加网页链接', icon: <YunzhiIcon src={YUNZHI_ICONS.wizUrl} size={18} />, disabled: false },
                  ].map(tab => (
                    <button
                      key={tab.value}
                      type="button"
                      disabled={pending || tab.disabled}
                      className={`creation-composer__source-pill${sourceTab === tab.value ? ' is-active' : ''}`}
                      onClick={() => chooseSource(tab.value)}
                    >
                      {tab.icon}
                      <span>{tab.label}</span>
                    </button>
                  ))}
                </div>

                {sourceTab === 'file' && (
                  <Upload.Dragger multiple disabled={pending} accept={extensions.map(ext => '.' + ext).join(',')} beforeUpload={addFile} showUploadList={false}>
                    <InboxOutlined aria-hidden className="create-upload-icon" />
                    <p>点击选择或拖入参考资料文件</p>
                    <p className="subtle">PDF / DOCX / PPTX / XLSX / TXT / MD / 图片，单个最大 100MB</p>
                  </Upload.Dragger>
                )}

                {sourceTab === 'url' && (
                  <Form.Item name="content_urls" label="参考网页链接" extra="每行一个或逗号分隔，最多使用前 50 个链接。">
                    <Input.TextArea aria-label="内容链接" autoSize={{ minRows: 2, maxRows: 5 }} placeholder="https://example.com/article" />
                  </Form.Item>
                )}

                {(sourceTab !== 'manual' || source !== 'manual') && (
                  <div className="ac-spec-row">
                    <div className="ac-spec-pill">
                      <span className="ac-spec-pill__label">PDF 解析</span>
                      <Form.Item name="file_processing_mode" style={{ flex: 1, margin: 0 }}>
                        <Select aria-label="PDF 处理方式" disabled={pending} options={choices([['markitdown', '标准处理 · MarkItDown'], ['magic_pdf', '高质量 · Mineru（提取图片）']])} />
                      </Form.Item>
                    </div>
                    <div className="ac-spec-pill">
                      <span className="ac-spec-pill__label">解析深度</span>
                      <Form.Item name="content_analysis_depth" style={{ flex: 1, margin: 0 }}>
                        <Select aria-label="解析深度" disabled={pending} options={choices([['fast', '快速解析'], ['standard', '标准解析'], ['deep', '深度解析']])} />
                      </Form.Item>
                    </div>
                  </div>
                )}

                {source !== 'manual' && (
                  <Space wrap className="create-source-summary" role="status" aria-label="已添加资料">
                    {!!files.length && <Tag icon={<PaperClipOutlined aria-hidden />}>{files.length} 个附件</Tag>}
                    {!!links.length && (
                      <>
                        <Tag icon={<LinkOutlined aria-hidden />}>{links.length} 个链接</Tag>
                        <Button type="text" size="small" disabled={pending} onClick={() => { form.setFieldValue('content_urls', ''); remember(); }}>清空链接</Button>
                      </>
                    )}
                  </Space>
                )}
                {files.length > 0 && (
                  <div className="create-files" aria-label="已选附件">
                    {files.map((file, index) => (
                      <div className="create-file" key={file.name + ':' + file.size}>
                        <span>{file.name}<small className="subtle">{(file.size / 1024).toFixed(1)} KB</small></span>
                        <Button size="small" disabled={pending} aria-label={`移除附件 ${file.name}`} onClick={() => changeFiles(current => current.filter((_, i) => i !== index))}>移除</Button>
                      </div>
                    ))}
                  </div>
                )}
                {source === 'mixed' && <Alert type="info" title="附件与网页链接将合并用于生成大纲。" />}
                {warning && <Alert className="page-error" type="warning" title={warning} closable onClose={() => setWarning('')} />}
              </>
            )}
          </div>

          {/* Section 1: Core Specifications (Image 3 Clean 3-Pill Bar with Rich Dropdown Previews) */}
          <div className="ac-config-section">
            <div className="ac-config-section__label">
              <span>1. 核心参数 (Specifications)</span>
            </div>
            <div className="ac-spec-row">
              <div className="ac-spec-pill">
                <span className="ac-spec-pill__label">语言</span>
                <Form.Item name="language" style={{ flex: 1, margin: 0 }}>
                  <Select
                    aria-label="语言"
                    disabled={pending}
                    options={LANGUAGE_META.map(item => ({ value: item.value, label: item.label, data: item }))}
                    optionRender={opt => (
                      <div className="ac-select-opt">
                        <YunzhiIcon src={opt.data.data.icon} size={24} />
                        <div className="ac-select-opt__copy">
                          <strong>{opt.data.label}</strong>
                          <small>{opt.data.data.desc}</small>
                        </div>
                      </div>
                    )}
                    labelRender={item => {
                      const found = LANGUAGE_META.find(m => m.value === item.value);
                      return (
                        <span className="ac-select-val">
                          {found && <YunzhiIcon src={found.icon} size={18} />}
                          <span>{item.label}</span>
                        </span>
                      );
                    }}
                  />
                </Form.Item>
              </div>

              <div className="ac-spec-pill">
                <span className="ac-spec-pill__label">受众</span>
                <Form.Item name="audience_type" style={{ flex: 1, margin: 0 }}>
                  <Select
                    aria-label="目标受众"
                    virtual={false}
                    disabled={pending}
                    options={AUDIENCE_META.map(item => ({ value: item.value, label: item.value, data: item }))}
                    optionRender={opt => (
                      <div className="ac-select-opt">
                        <YunzhiIcon src={opt.data.data.icon} size={24} />
                        <div className="ac-select-opt__copy">
                          <strong>{opt.data.label}</strong>
                          <small>{opt.data.data.desc}</small>
                        </div>
                      </div>
                    )}
                    labelRender={item => {
                      const found = AUDIENCE_META.find(m => m.value === item.value);
                      return (
                        <span className="ac-select-val">
                          {found && <YunzhiIcon src={found.icon} size={18} />}
                          <span>{item.label}</span>
                        </span>
                      );
                    }}
                  />
                </Form.Item>
              </div>

              <div className="ac-spec-pill">
                <span className="ac-spec-pill__label">页数</span>
                <Form.Item name="page_count_mode" style={{ flex: 1, margin: 0 }}>
                  <Select
                    aria-label="页数"
                    disabled={pending}
                    options={PAGE_COUNT_META.map(item => ({ value: item.value, label: item.label, data: item }))}
                    optionRender={opt => (
                      <div className="ac-select-opt">
                        <YunzhiIcon src={opt.data.data.icon} size={24} />
                        <div className="ac-select-opt__copy">
                          <strong>{opt.data.label}</strong>
                          <small>{opt.data.data.desc}</small>
                        </div>
                      </div>
                    )}
                    labelRender={item => {
                      const found = PAGE_COUNT_META.find(m => m.value === item.value);
                      return (
                        <span className="ac-select-val">
                          {found && <YunzhiIcon src={found.icon} size={18} />}
                          <span>{item.label}</span>
                        </span>
                      );
                    }}
                  />
                </Form.Item>
              </div>
            </div>

            {values.audience_type === '自定义' && (
              <Form.Item name="custom_audience" label="自定义受众描述" rules={[{ required: true, whitespace: true, message: '请描述自定义受众' }]}>
                <Input aria-label="自定义受众描述" placeholder="例如：高二理科生 / 初级前端工程师" />
              </Form.Item>
            )}
            {values.page_count_mode === 'custom_range' && (
              <div className="ac-spec-row">
                <Form.Item name="min_pages" label="最少页数"><InputNumber aria-label="最少页数" min={5} max={50} precision={0} style={{ width: '100%' }} /></Form.Item>
                <Form.Item name="max_pages" label="最多页数"><InputNumber aria-label="最多页数" min={5} max={50} precision={0} style={{ width: '100%' }} /></Form.Item>
              </div>
            )}
          </div>

          {/* Section 2: Generation Mode Visual Cards */}
          {!isVideo && (
            <div className="ac-config-section">
              <div className="ac-config-section__label">
                <span>2. 生成方式 (Generation Mode)</span>
                <Form.Item name="generation_mode" hidden><Input /></Form.Item>
              </div>
              <div className="ac-select-grid" role="radiogroup" aria-label="生成方式">
                <button
                  type="button"
                  role="radio"
                  aria-checked={!fast}
                  disabled={pending}
                  className={`ac-select-card${!fast ? ' is-active' : ''}`}
                  onClick={() => chooseGenerationMode('freeform')}
                >
                  <YunzhiIcon src={YUNZHI_ICONS.wizFreeform} size={52} className="ac-select-card__img" />
                  <div className="ac-select-card__body">
                    <div className="ac-select-card__title">智能自由设计</div>
                    <div className="ac-select-card__desc">AI 按大纲自动设计专属配色与版式，支持单页与超级母版</div>
                  </div>
                  {!fast && <span className="ac-select-card__check" aria-hidden><CheckOutlined /></span>}
                </button>

                <button
                  type="button"
                  role="radio"
                  aria-checked={fast}
                  disabled={pending}
                  className={`ac-select-card${fast ? ' is-active' : ''}`}
                  onClick={() => chooseGenerationMode('package')}
                >
                  <YunzhiIcon src={YUNZHI_ICONS.wizPackage} size={52} className="ac-select-card__img" />
                  <div className="ac-select-card__body">
                    <div className="ac-select-card__title">快速模式 · 模板包</div>
                    <div className="ac-select-card__desc">按已发布模板包规范快速填充版式，统一视觉标准</div>
                  </div>
                  {fast && <span className="ac-select-card__check" aria-hidden><CheckOutlined /></span>}
                </button>
              </div>

              {fast && (
                <div className="create-package-field">
                  <Form.Item name="package_version_id" label="已发布模板包">
                    <Select
                      aria-label="已发布模板包"
                      disabled={pending || packageLoading || !!packageError}
                      loading={packageLoading}
                      placeholder="请选择已发布的模板包"
                      options={packages.map(item => ({
                        value: String(item.id),
                        label: `${item.template_name} · v${item.version}`,
                        item,
                      }))}
                      optionRender={opt => (
                        <div className="ac-select-opt">
                          <YunzhiIcon src={YUNZHI_ICONS.wizPackage} size={26} />
                          <div className="ac-select-opt__copy">
                            <strong>{opt.data.item.template_name} <Tag color="blue" style={{ marginLeft: 4 }}>v{opt.data.item.version}</Tag></strong>
                            <small>{opt.data.item.description || opt.data.item.manifest?.description || `包含 ${(opt.data.item.manifest?.components || []).length} 个版式组件`}</small>
                          </div>
                        </div>
                      )}
                    />
                  </Form.Item>
                  {selectedPackage && (
                    <div className="ac-preview-card">
                      <Space size={12}>
                        <YunzhiIcon src={YUNZHI_ICONS.wizPackage} size={36} />
                        <div>
                          <strong style={{ display: 'block', fontSize: 14.5 }}>{selectedPackage.template_name} · v{selectedPackage.version}</strong>
                          <span className="subtle" style={{ fontSize: 12.5 }}>
                            {selectedPackage.description || selectedPackage.manifest?.description || `已就绪 ${(selectedPackage.manifest?.components || []).length} 套规范版式`}
                          </span>
                        </div>
                      </Space>
                      <Space size={8}>
                        <Button size="small" onClick={() => setPickingTemplate(true)}>可视预览选择</Button>
                        <Button size="small" href="/template-packages" target="_blank" rel="noopener">管理模板包</Button>
                      </Space>
                    </div>
                  )}
                  <Space wrap style={{ marginTop: 10 }}>
                    <Button disabled={pending || packageLoading} onClick={() => setPickingTemplate(true)}>浏览全部模板包</Button>
                    <Button icon={<ReloadOutlined aria-hidden />} loading={packageLoading} disabled={pending} onClick={() => setRefresh(v => v + 1)}>刷新列表</Button>
                  </Space>
                  {packageError ? <Alert className="page-error" type="error" title={packageError} /> : !packageLoading && !packages.length ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无已发布模板包" /> : null}
                </div>
              )}
            </div>
          )}

          {/* Section 3: Visual Style Cards with Mini Color Swatch Previews */}
          <div className="ac-config-section">
            <div className="ac-config-section__label">
              <span id={pptStyleId}>3. 视觉风格 (Visual Style)</span>
              {isVideo && <small>采用 HTML 动态镜头与 AI 自由模板</small>}
            </div>
            <div className="ac-select-grid ac-select-grid--3" role="radiogroup" aria-labelledby={pptStyleId}>
              {availableStyles.map(opt => {
                const active = selectedStyle === opt.value;
                const meta = STYLE_CARDS[opt.value] || STYLE_CARDS.general;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    disabled={pending}
                    className={`ac-select-card${active ? ' is-active' : ''}`}
                    onClick={() => chooseStyle(opt.value)}
                  >
                    <img className="ac-select-card__img" src={meta.image} alt="" />
                    <div className="ac-select-card__body">
                      <div className="ac-select-card__title">{opt.label}</div>
                      <div className="ac-select-card__desc">{meta.desc}</div>
                      <div className="ac-style-swatches" aria-hidden="true">
                        {meta.swatches.map(color => (
                          <i key={color} style={{ background: color }} />
                        ))}
                      </div>
                    </div>
                    {active && <span className="ac-select-card__check" aria-hidden><CheckOutlined /></span>}
                  </button>
                );
              })}
            </div>

            {values.ppt_style === 'custom' && (
              <Form.Item name="custom_style_prompt" label="自定义风格描述" rules={[{ required: true, whitespace: true, message: '请填写自定义风格描述' }]}>
                <Input.TextArea aria-label="自定义风格描述" autoSize={{ minRows: 2, maxRows: 5 }} placeholder="描述主色调、版式氛围、字体或参考风格…" />
              </Form.Item>
            )}
          </div>

          {/* Section 4: Collapsible Advanced Settings (Tucked away cleanly by default) */}
          <div className="ac-config-section">
            <button
              type="button"
              className="ac-advanced-toggle"
              ref={advancedTrigger}
              aria-controls={advancedId}
              aria-expanded={advancedOpen}
              onClick={() => setAdvancedOpen(v => !v)}
            >
              <span>
                更多高级选项（应用场景、联网研究、过渡页、绘制方式{data.user?.is_admin ? '、无人值守' : ''}）
                {extraActiveCount > 0 && (
                  <Tag color="purple" style={{ marginLeft: 8, borderRadius: 999 }}>已启用 {extraActiveCount} 项</Tag>
                )}
              </span>
              {advancedOpen ? <UpOutlined aria-hidden /> : <DownOutlined aria-hidden />}
            </button>

            <div id={advancedId} role="region" aria-label="高级选项"
              style={{ display: advancedOpen ? 'flex' : 'none', flexDirection: 'column', gap: 14 }}
              onKeyDown={event => {
                if (event.key !== 'Escape' || event.defaultPrevented || event.currentTarget.querySelector('[aria-expanded="true"]')) return;
                event.stopPropagation();
                setAdvancedOpen(false);
                advancedTrigger.current?.focus();
              }}>
              <div className="ac-spec-row">
                <div className="ac-spec-pill">
                  <span className="ac-spec-pill__label">应用场景</span>
                  <Form.Item name="scenario" style={{ flex: 1, margin: 0 }}>
                    <Select aria-label="场景" disabled={pending} options={scenarioList} />
                  </Form.Item>
                </div>
                {!isVideo && (
                  <div className="ac-spec-pill">
                    <span className="ac-spec-pill__label">页面绘制</span>
                    <Form.Item name="render_mode" style={{ flex: 1, margin: 0 }}>
                      <Select aria-label="页面绘制方式" disabled={pending || fast} options={choices([['html', 'HTML（默认）'], ['svg', 'SVG（实验）']])} />
                    </Form.Item>
                  </div>
                )}
              </div>

              <div className="creation-composer__toggles">
                {check('network_mode', '联网深度研究')}
                <Tooltip title={data.user?.is_admin ? '联网研究需先在系统配置填写 Tavily Key / SearXNG 地址。' : '联网研究由管理员统一配置。可在研究页查看服务状态。'}>
                  <a className="create-research-help" href="/research" aria-label="查看研究状态"><InfoCircleOutlined aria-hidden /></a>
                </Tooltip>
                {check('include_transition_pages', '章节过渡页')}
                {check('include_page_numbers', '页码 / Footer')}
                {data.user?.is_admin && check('unattended_mode', '无人值守')}
              </div>

              {data.user?.is_admin && values.unattended_mode && (
                <div className="create-unattended">
                  <p className="subtle">自动执行到所选阶段，无需人工确认。</p>
                  <div className="create-field-grid">
                    {select('stop_at_stage', '停止阶段', stages)}
                    {!isVideo && select('unattended_template_mode', '无人值守模板', choices([['auto', '使用我的默认模板'], ['global', '指定已有模板'], ['free', '自由模板（AI 按大纲生成）']]))}
                    {values.unattended_template_mode === 'global' && (
                      <Form.Item name="unattended_template_id" label="选择模板">
                        <Select aria-label="选择模板" placeholder="暂无可用模板" options={(data.templateOptions || []).map((item: ApiData) => ({ value: String(item.id), label: item.name + (item.is_default ? '（默认）' : '') }))} />
                      </Form.Item>
                    )}
                    {wantsSpeechTemplates && (
                      <Form.Item name="unattended_speech_template_id" label="演讲稿风格模板"
                        extra={speechUnavailable ? <span role="alert">讲稿模板暂时无法读取。<Button type="link" size="small" onClick={() => setSpeechUnavailable(false)}>重新读取讲稿模板</Button></span>
                          : speechTemplates?.length === 0 ? '还没有风格模板，可在编辑器的“生成演讲稿”中保存。' : undefined}>
                        <Select aria-label="演讲稿风格模板" loading={!speechTemplates && !speechUnavailable} disabled={pending} options={[{ value: '', label: '默认风格' }, ...(speechTemplates || []).map((item: ApiData) => ({ value: String(item.id), label: item.name }))]} />
                      </Form.Item>
                    )}
                  </div>
                  <div className="create-option-row">{check('unattended_notify_in_app', '系统通知')}{check('unattended_notify_email', '邮件通知')}</div>
                </div>
              )}
            </div>
          </div>

          {error && (
            <Alert
              className="page-error"
              type="error"
              title={error}
              description={redirect ? <span>项目已创建，可<a href={redirect}>前往大纲页</a>手动确认需求，避免重复创建。</span> : undefined}
              showIcon
            />
          )}

          <div className="creation-composer__footer">
            <span className="creation-composer__hint">
              <InfoCircleOutlined aria-hidden />
              <span>{pending ? '正在创建项目并准备大纲…' : '确认参数后，AI 将为你生成可编辑的 PPT 大纲'}</span>
            </span>
            <button
              type="submit"
              className="ac-btn-ai"
              aria-label="开始生成"
              aria-busy={pending}
              disabled={pending || (fast && (packageLoading || !!packageError))}
            >
              <span>{pending ? '正在生成大纲…' : '生成大纲'}</span>
              <ArrowRightOutlined aria-hidden />
            </button>
          </div>
        </div>

        {picker}
      </Form>
    </div>
  );
}
