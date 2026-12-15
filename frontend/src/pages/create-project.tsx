import { lazy, Suspense, useState } from 'react';
import { App, Button, Input, Upload } from 'antd';
import {
  ArrowRightOutlined,
  CheckOutlined,
  InboxOutlined,
  ReloadOutlined,
} from '@ant-design/icons';
import type { ApiData } from '../api';
import { useCreationDraft } from '../components/creation-draft';
import { sourceExtensions as extensions } from '../components/source-materials';
import { YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import { navigatePage } from '../navigation';
import '../components/ambient-wizard.css';
import './creation/creation.css';

const TopicPage = lazy(() => import('./creation/topic'));
const DocumentPage = lazy(() => import('./creation/document'));
const ImagePage = lazy(() => import('./creation/image'));
const UploadPage = lazy(() => import('./creation/pptx'));

type ModeKey = 'topic' | 'document' | 'image2k' | 'import';

const SAMPLE_SETS: string[][] = [
  ['产品介绍', '大学生职业规划', '团建活动策划案'],
  ['人工智能赋能教育创新', '季度工作汇报总结', '新能源汽车市场分析'],
  ['企业数字化转型实践', '毕业论文开题答辩', '新媒体品牌营销方案'],
];

const HERO_MODES: Array<{
  key: ModeKey;
  title: string;
  desc: string;
  tint: string;
  icon: string;
}> = [
  {
    key: 'topic',
    title: '输入主题',
    desc: '描述一个主题，AI 生成专业 PPT 大纲',
    tint: 'linear-gradient(135deg, rgba(224, 234, 255, 0.94) 0%, rgba(235, 229, 255, 0.92) 100%)',
    icon: YUNZHI_ICONS.navCreate,
  },
  {
    key: 'document',
    title: '上传文档',
    desc: '上传文档或链接，AI 提取内容生成 PPT',
    tint: 'linear-gradient(135deg, rgba(238, 236, 255, 0.94) 0%, rgba(244, 238, 255, 0.92) 100%)',
    icon: YUNZHI_ICONS.wizUpload,
  },
  {
    key: 'image2k',
    title: '2K 视觉画册',
    desc: '整页高清艺术生图，支持框选局部重绘',
    tint: 'linear-gradient(135deg, rgba(224, 248, 243, 0.94) 0%, rgba(232, 245, 255, 0.92) 100%)',
    icon: YUNZHI_ICONS.mod2kRedraw,
  },
  {
    key: 'import',
    title: '导入 / 拆章',
    desc: '上传 PPTX 美化或教材 PDF 智能拆章',
    tint: 'linear-gradient(135deg, rgba(255, 242, 236, 0.94) 0%, rgba(252, 237, 252, 0.92) 100%)',
    icon: YUNZHI_ICONS.modChapterSplit,
  },
];

const SUB_PAGES: Record<string, { title: string; Page: typeof TopicPage }> = {
  topic: { title: 'PPT 参数配置', Page: TopicPage },
  document: { title: '文档转 PPT 配置', Page: DocumentPage },
  image2k: { title: '2K 视觉画册配置', Page: ImagePage },
  pptx: { title: '导入已有 PPTX', Page: UploadPage },
};

function CreateStartHero() {
  const { message } = App.useApp();
  const { draft } = useCreationDraft();
  const [mode, setMode] = useState<ModeKey>(() => draft.current.image ? 'image2k' : 'topic');
  const [topic, setTopic] = useState(() => String(draft.current.image?.title ?? draft.current.fields?.topic ?? ''));
  const [notes, setNotes] = useState(() => String(draft.current.image?.notes ?? draft.current.fields?.requirements ?? ''));
  const [urlText, setUrlText] = useState(() => String(draft.current.fields?.content_urls || ''));
  const [files, setFiles] = useState<File[]>(() => draft.current.files || []);
  const [sampleIdx, setSampleIdx] = useState(0);

  const samples = SAMPLE_SETS[sampleIdx % SAMPLE_SETS.length];

  function addFile(file: File) {
    if (!extensions.includes(file.name.split('.').pop()?.toLowerCase() || '')) {
      message.warning(`不支持的文件类型：${file.name}`);
    } else if (file.size > 100 * 1024 * 1024) {
      message.warning(`文件超过 100MB：${file.name}`);
    } else {
      setFiles(prev => (prev.some(f => f.name === file.name && f.size === file.size) ? prev : [...prev, file]));
    }
    return false;
  }

  function proceedTopic() {
    const trimmed = topic.trim();
    if (!trimmed) {
      message.warning('请先输入您想要生成的 PPT 主题');
      return;
    }
    draft.current.image = undefined;
    draft.current.fields = { ...(draft.current.fields || {}), topic: trimmed, requirements: notes.trim() };
    draft.current.sourceTab = 'manual';
    navigatePage('/create/topic?step=params');
  }

  function proceedDocument() {
    const hasUrl = !!urlText.trim();
    if (!files.length && !hasUrl && !topic.trim()) {
      message.warning('请先上传参考文档或填写网页链接');
      return;
    }
    draft.current.image = undefined;
    draft.current.files = files;
    draft.current.fields = {
      ...(draft.current.fields || {}),
      topic: topic.trim() || (files[0]?.name.replace(/\.[^.]+$/, '') || ''),
      requirements: notes.trim(),
      content_urls: urlText.trim(),
    };
    draft.current.sourceTab = files.length ? 'file' : hasUrl ? 'url' : 'file';
    navigatePage(`/create/document?step=params${!files.length && hasUrl ? '&source=url' : ''}`);
  }

  function proceedImage2k() {
    const previous = draft.current.image;
    const title = topic.trim();
    const brief = notes.trim();
    const sameTopic = previous?.title.trim() === title;
    // A pasted outline can be much longer than a URL. Keep it in the account-scoped draft.
    const params = new URLSearchParams({ step: 'params' });
    if (title) params.set('topic', title);
    const entry = '/create/image2k?' + params;
    draft.current.image = {
      entry, title, notes: brief,
      options: sameTopic ? previous?.options : undefined,
      submission: sameTopic && previous?.notes.trim() === brief ? previous?.submission : undefined,
    };
    navigatePage(entry);
  }

  return (
    <div className="ac-create-hero">
      <header className="ac-studio-hero">
        <h1>
          专业 <span className="ac-studio-hero__accent">PPT</span> 创作
        </h1>
        <p className="ac-studio-hero__sub">
          输入主题、上传资料或导入已有 PPT，快速生成结构清晰、样式美观的专业演示文稿。
        </p>
        <div className="ac-studio-hero__dots" aria-hidden="true">
          <span><i />专业母版</span>
          <span><i />智能排版</span>
          <span><i />高保真导出</span>
        </div>
      </header>

      <div className="ac-mode-row ac-stagger" role="tablist" aria-label="选择创作方式">
        {HERO_MODES.map(item => {
          const active = mode === item.key;
          return (
            <button
              key={item.key}
              type="button"
              role="tab"
              aria-selected={active}
              className={`ac-mode-tile${active ? ' is-active' : ''}`}
              style={{ background: item.tint }}
              onClick={() => setMode(item.key)}
            >
              <div className="ac-mode-tile__copy">
                <strong>{item.title}</strong>
                <span>{item.desc}</span>
              </div>
              <span className="ac-mode-tile__art" aria-hidden="true">
                <YunzhiIcon src={item.icon} size={60} />
              </span>
              {active && (
                <span className="ac-mode-tile__check" aria-hidden="true">
                  <CheckOutlined />
                </span>
              )}
            </button>
          );
        })}
      </div>

      <section className="ac-prompt-shell" aria-label="快速输入内容">
        {mode === 'topic' && (
          <>
            <div className="ac-ai-prompt-box ac-prompt-shell__box">
              <Input
                variant="borderless"
                aria-label="输入 PPT 主题"
                maxLength={120}
                value={topic}
                onChange={e => setTopic(e.target.value)}
                onPressEnter={proceedTopic}
                placeholder="输入您想要生成 PPT 的主题（必填）…"
              />
              <Input.TextArea
                variant="borderless"
                aria-label="补充说明"
                maxLength={1200}
                autoSize={{ minRows: 4, maxRows: 7 }}
                value={notes}
                onChange={e => setNotes(e.target.value)}
                placeholder="补充说明（选填）：风格偏好、目标受众、重点要素等…"
              />
              <span className="ac-prompt-shell__count">{notes.length} / 1200</span>
            </div>

            <div className="ac-prompt-shell__footer">
              <div className="ac-try-row">
                <span className="ac-try-row__label">
                  <YunzhiIcon src={YUNZHI_ICONS.actAiMagic} size={18} />
                  <span>试试：</span>
                </span>
                {samples.map(sample => (
                  <button
                    key={sample}
                    type="button"
                    className="ac-try-chip"
                    onClick={() => setTopic(sample)}
                  >
                    {sample}
                  </button>
                ))}
                <button
                  type="button"
                  className="ac-try-refresh"
                  onClick={() => setSampleIdx(i => i + 1)}
                >
                  <ReloadOutlined aria-hidden />
                  <span>换一换</span>
                </button>
              </div>

              <button
                type="button"
                className="ac-btn-ai ac-btn-ai--start"
                disabled={!topic.trim()}
                onClick={proceedTopic}
              >
                <YunzhiIcon src={YUNZHI_ICONS.actAiMagic} size={20} />
                <span>开始创作</span>
                <ArrowRightOutlined aria-hidden />
              </button>
            </div>
          </>
        )}

        {mode === 'document' && (
          <>
            <div className="ac-prompt-shell__doc">
              <Upload.Dragger
                multiple
                accept={extensions.map(ext => '.' + ext).join(',')}
                beforeUpload={addFile}
                showUploadList={false}
              >
                <InboxOutlined className="create-upload-icon" aria-hidden />
                <p style={{ fontSize: 16, fontWeight: 700, margin: '8px 0 4px' }}>点击选择或拖入 Word / PDF / Markdown 文档</p>
                <p className="subtle" style={{ margin: 0 }}>AI 将自动提炼核心章节结构并带你进入参数配置页（单个最大 100MB）</p>
              </Upload.Dragger>

              {files.length > 0 && (
                <div className="create-files" style={{ marginTop: 12 }}>
                  {files.map((file, index) => (
                    <div className="create-file" key={file.name + ':' + file.size}>
                      <span>{file.name}<small className="subtle"> ({(file.size / 1024).toFixed(1)} KB)</small></span>
                      <Button size="small" onClick={() => setFiles(prev => prev.filter((_, i) => i !== index))}>移除</Button>
                    </div>
                  ))}
                </div>
              )}

              <div className="ac-prompt-shell__doc-extra">
                <Input
                  size="large"
                  value={topic}
                  onChange={e => setTopic(e.target.value)}
                  placeholder="可选：自定义课件标题（留空则自动使用文件名）"
                />
                <Input
                  size="large"
                  value={urlText}
                  onChange={e => setUrlText(e.target.value)}
                  placeholder="或粘贴参考网页链接（https://...，多个用逗号分隔）"
                />
              </div>
            </div>

            <div className="ac-prompt-shell__footer">
              <span className="creation-composer__hint">下一步将进入清爽参数配置页，选择受众、页数与视觉风格</span>
              <button
                type="button"
                className="ac-btn-ai ac-btn-ai--start"
                onClick={proceedDocument}
              >
                <YunzhiIcon src={YUNZHI_ICONS.actAiMagic} size={20} />
                <span>下一步：参数配置</span>
                <ArrowRightOutlined aria-hidden />
              </button>
            </div>
          </>
        )}

        {mode === 'image2k' && (
          <>
            <div className="ac-ai-prompt-box ac-prompt-shell__box">
              <Input
                variant="borderless"
                aria-label="2K 视觉画册主题"
                maxLength={255}
                value={topic}
                onChange={e => setTopic(e.target.value)}
                onPressEnter={proceedImage2k}
                placeholder="输入 2K 视觉课件主题，例如：人工智能通识导论…"
              />
              <Input.TextArea
                variant="borderless"
                aria-label="画面风格与要点说明"
                autoSize={{ minRows: 4, maxRows: 7 }}
                value={notes}
                onChange={e => setNotes(e.target.value)}
                placeholder="补充说明（选填）：期望画面风格、信息图重点或授课对象…"
              />
            </div>

            <div className="ac-prompt-shell__footer">
              <span className="creation-composer__hint">只需要一张插图？<a href="/image-studio" target="_blank" rel="noopener">打开 AI 生图台</a></span>
              <button
                type="button"
                className="ac-btn-ai ac-btn-ai--start"
                onClick={proceedImage2k}
              >
                <YunzhiIcon src={YUNZHI_ICONS.actAiMagic} size={20} />
                <span>进入 2K 参数配置</span>
                <ArrowRightOutlined aria-hidden />
              </button>
            </div>
          </>
        )}

        {mode === 'import' && (
          <div className="ac-import-jump-grid ac-stagger">
            <a className="ac-import-jump-card" href="/create/pptx">
              <span className="ac-import-jump-card__badge"><YunzhiIcon src={YUNZHI_ICONS.actExportPptx} size={44} /></span>
              <div>
                <strong>导入已有 PPTX</strong>
                <p>保留原始可见页画面与演讲者备注，直接进入 AI 编辑或数字人制片。</p>
              </div>
              <ArrowRightOutlined aria-hidden />
            </a>
            <a className="ac-import-jump-card" href="/eduslide">
              <span className="ac-import-jump-card__badge"><YunzhiIcon src={YUNZHI_ICONS.modChapterSplit} size={44} /></span>
              <div>
                <strong>教材 PDF 深度拆章</strong>
                <p>智能识别长教材目录并裁剪保留原书高清插图，按课次批量备课。</p>
              </div>
              <ArrowRightOutlined aria-hidden />
            </a>
            <a className="ac-import-jump-card" href="/video-studio">
              <span className="ac-import-jump-card__badge"><YunzhiIcon src={YUNZHI_ICONS.modPptVideo} size={44} /></span>
              <div>
                <strong>PPT 转数字人视频</strong>
                <p>挑选已有课件或自由口播，双轨切换极速 2D / 真人绿幕播讲成片。</p>
              </div>
              <ArrowRightOutlined aria-hidden />
            </a>
          </div>
        )}
      </section>
    </div>
  );
}

export default function CreateProject({ data }: { data: ApiData }) {
  const activeSub = data.creationMode ? SUB_PAGES[data.creationMode] : undefined;
  const Page = activeSub?.Page;

  return (
    <div className="create-project-page ac-wizard-wrap">
      <div className="ac-ambient-bg" aria-hidden="true">
        <div className="ac-ambient-blob ac-ambient-blob--blue" />
        <div className="ac-ambient-blob ac-ambient-blob--pink" />
        <div className="ac-ambient-blob ac-ambient-blob--purple" />
        <div className="ac-glass-ring ac-glass-ring--left" />
        <div className="ac-glass-ring ac-glass-ring--right" />
      </div>

      {Page ? (
        <Suspense fallback={<p role="status">正在加载创作工作台…</p>}>
          <Page data={data} />
        </Suspense>
      ) : (
        <CreateStartHero />
      )}
    </div>
  );
}
