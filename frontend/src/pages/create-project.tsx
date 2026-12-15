import { useEffect, useState, type ReactNode } from 'react';
import { App, Button, Empty, Flex, InputNumber, Select, Space, Tag } from 'antd';
import {
  ArrowRightOutlined,
  BookOutlined,
  FileTextOutlined,
  RocketOutlined,
  ThunderboltOutlined,
  VideoCameraOutlined,
} from '@ant-design/icons';
import type { ApiData } from '../api';
import CreateComposer from '../components/create-composer';
import { bananaApi, type BananaStylePreset } from '../components/banana-slides/types';
import { navigatePage } from '../navigation';
import '../components/ambient-wizard.css';

type WizardMode = 'vector' | 'image2k' | 'textbook' | 'document' | 'video';

const MODE_CARDS: Array<{
  key: WizardMode;
  title: string;
  desc: string;
  badge?: { text: string; tone: 'new' | 'hot' };
  icon: ReactNode;
}> = [
  {
    key: 'vector',
    title: '主题一键生成',
    desc: '分层可编辑矢量 PPT，支持企业母版与流式大纲',
    icon: <RocketOutlined aria-hidden />,
  },
  {
    key: 'image2k',
    title: '2K 视觉生图 PPT',
    desc: 'GPT-Image-2.6 整页海报直出，支持框选局部重绘',
    badge: { text: '上新', tone: 'new' },
    icon: <ThunderboltOutlined aria-hidden />,
  },
  {
    key: 'textbook',
    title: '教材 PDF 拆章',
    desc: 'MinerU 4.4.6 自动分章、识公式并裁剪原书插图',
    badge: { text: '热门', tone: 'hot' },
    icon: <BookOutlined aria-hidden />,
  },
  {
    key: 'document',
    title: '导入文档 / 文本',
    desc: '上传 DOCX / PDF / MD / TXT 快速提炼成页',
    icon: <FileTextOutlined aria-hidden />,
  },
  {
    key: 'video',
    title: 'PPT 转数字人视频',
    desc: '选用已有课件一键合成 1080p 真人绿幕播讲成片',
    icon: <VideoCameraOutlined aria-hidden />,
  },
];

export default function CreateProject({ data }: { data: ApiData }) {
  const initialMode = (() => {
    const m = new URLSearchParams(location.search).get('mode');
    if (m === 'image2k' || m === 'textbook' || m === 'document' || m === 'video') return m;
    return 'vector';
  })();

  const [mode, setMode] = useState<WizardMode>(initialMode);
  const [presets, setPresets] = useState<BananaStylePreset[]>([]);
  const [styleError, setStyleError] = useState('');
  const [retry, setRetry] = useState(0);
  const [imgTitle, setImgTitle] = useState('');
  const [imgPrompt, setImgPrompt] = useState('');
  const [imgPages, setImgPages] = useState<number>(8);
  const [imgStyle, setImgStyle] = useState('business-simple');
  const [imgDetail, setImgDetail] = useState('default');
  const [creatingImageDeck, setCreatingImageDeck] = useState(false);

  const [videoSources, setVideoSources] = useState<{ landppt: any[]; banana: any[] } | null>(null);
  const { message } = App.useApp();

  useEffect(() => {
    if (mode !== 'video' || videoSources) return;
    const controller = new AbortController();
    void fetch('/api/digital-human/sources', { credentials: 'same-origin', cache: 'no-store', signal: controller.signal })
      .then(res => (res.ok ? res.json() : null))
      .then(json => {
        if (!controller.signal.aborted && json?.success) {
          setVideoSources({ landppt: json.landppt || [], banana: json.banana || [] });
        }
      })
      .catch(() => { /* ignore in isolated test mode */ });
    return () => controller.abort();
  }, [mode, videoSources]);

  useEffect(() => {
    if (mode !== 'image2k' || presets.length) return;
    let current = true;
    setStyleError('');
    void bananaApi.getStatus().then(status => {
      if (!current) return;
      if (!status.presets?.length) throw new Error('暂时没有可用的视觉风格');
      setPresets(status.presets);
      setImgStyle(value => status.presets.some(p => p.id === value) ? value : status.presets[0].id);
    }).catch(err => { if (current) setStyleError(err.message || '风格载入失败'); });
    return () => { current = false; };
  }, [mode, presets.length, retry]);

  async function handleCreateBananaDeck() {
    const topic = imgTitle.trim();
    const idea = [topic, imgPrompt.trim()].filter(Boolean).join('\n');
    if (!idea) return void message.warning('请输入课件主题或内容要求');
    if (!presets.some(p => p.id === imgStyle) || creatingImageDeck) return;
    setCreatingImageDeck(true);
    let draftId = '';
    try {
      const draft = await bananaApi.createProject({
        title: topic || idea.slice(0, 40), creation_type: 'idea', idea_prompt: idea,
        target_page_count: imgPages, style_preset_id: imgStyle, resolution: '2K',
        detail_level: imgDetail, language: 'zh',
      });
      draftId = draft.id;
      await bananaApi.generateOutline(draftId);
    } catch (err) {
      const reason = (err as Error).message || '请稍后重试';
      if (!draftId) return void message.error(reason);
      message.warning('大纲生成失败，已保留草稿。' + reason, 8);
    } finally {
      setCreatingImageDeck(false);
    }
    if (draftId) navigatePage('/banana-slides?project=' + encodeURIComponent(draftId));
  }

  return (
    <div className="create-project-page ac-wizard-wrap">
      <div className="ac-ambient-bg" aria-hidden="true">
        <div className="ac-ambient-blob ac-ambient-blob--blue" />
        <div className="ac-ambient-blob ac-ambient-blob--pink" />
        <div className="ac-ambient-blob ac-ambient-blob--purple" />
        <div className="ac-glass-ring ac-glass-ring--left" />
        <div className="ac-glass-ring ac-glass-ring--right" />
      </div>

      <div className="page-heading ac-wizard-hero">
        <div>
          <h1>创建 PPT</h1>
          <p>云智课件统一创作向导：一处入口直达矢量可编辑、2K 视觉生图、MinerU 教材拆章与数字人视频</p>
        </div>
        <Button href="/projects">项目列表</Button>
      </div>

      {/* 5 Creation Mode Cards */}
      <div className="ac-mode-grid" role="tablist" aria-label="创作模式选择">
        {MODE_CARDS.map(item => (
          <button
            key={item.key}
            type="button"
            role="tab"
            aria-selected={mode === item.key}
            className={`ac-mode-card${mode === item.key ? ' is-active' : ''}`}
            onClick={() => setMode(item.key)}
          >
            <span className="ac-mode-card__check" aria-hidden="true">✓</span>
            <div className="ac-mode-card__title">
              {item.icon}
              <span>{item.title}</span>
              {item.badge && <span className={`ac-badge ac-badge--${item.badge.tone}`}>{item.badge.text}</span>}
            </div>
            <div className="ac-mode-card__desc">{item.desc}</div>
          </button>
        ))}
      </div>

      {/* Mode 1 & Mode 4: LandPPT Full Vector Composer */}
      {(mode === 'vector' || mode === 'document') && (
        <div className="ac-wizard-panel">
          {mode === 'document' && (
            <div style={{ marginBottom: 14, padding: '10px 14px', borderRadius: 12, background: 'var(--ac-primary-soft)', fontSize: 13, color: 'var(--ac-ink-secondary)' }}>
              <strong>文档导入提示：</strong>在下方创作面板中直接上传 Word / PDF / Markdown / TXT 参考资料，系统会自动抽取结构并生成可编辑矢量 PPT。
            </div>
          )}
          <CreateComposer data={data} />
        </div>
      )}

      {/* Mode 2: 2K Full-Page Image PPT (Real POST /api/banana-slides/projects) */}
      {mode === 'image2k' && (
        <div className="ac-wizard-panel">
          <div className="ac-ai-prompt-box">
            <input
              type="text"
              value={imgTitle}
              onChange={e => setImgTitle(e.target.value)}
              placeholder="输入 2K 视觉课件标题（例如：2026 AIGC 智慧园区全景发布）…"
              aria-label="2K 视觉课件标题"
            />
            <textarea
              value={imgPrompt}
              onChange={e => setImgPrompt(e.target.value)}
              placeholder="描述目标受众、核心要点、数据指标与画面风格要求。先生成大纲，确认页面内容后再生成整页图片。"
              aria-label="2K 视觉课件内容要求"
            />
          </div>

          {styleError && <div role="alert">{styleError} <Button size="small" onClick={() => setRetry(n => n + 1)}>重新读取风格</Button></div>}
          <div className="ac-wizard-param-bar">
            <Space wrap size={14}>
              <Flex align="center" gap={6}>
                <span style={{ fontSize: 13, color: 'var(--ac-ink-secondary)' }}>目标页数</span>
                <InputNumber min={3} max={30} value={imgPages} onChange={v => setImgPages(Number(v || 8))} style={{ width: 76 }} />
              </Flex>
              <Flex align="center" gap={6}>
                <span style={{ fontSize: 13, color: 'var(--ac-ink-secondary)' }}>视觉风格</span>
                <Select value={presets.length ? imgStyle : undefined} placeholder="选择风格" onChange={setImgStyle} loading={!presets.length && !styleError} disabled={!presets.length} options={presets.map(p => ({ value: p.id, label: p.name }))} style={{ width: 150 }} />
              </Flex>
              <Flex align="center" gap={6}>
                <span style={{ fontSize: 13, color: 'var(--ac-ink-secondary)' }}>内容详略</span>
                <Select
                  value={imgDetail}
                  onChange={setImgDetail}
                  style={{ width: 110 }}
                  options={[
                    { value: 'concise', label: '精简路演' },
                    { value: 'default', label: '标准汇报' },
                    { value: 'detailed', label: '详细讲解' },
                  ]}
                />
              </Flex>
            </Space>
            <Space>
              <Button href="/banana-slides">打开已有 2K 工程</Button>
              <button
                type="button"
                className="ac-btn-ai"
                disabled={creatingImageDeck || !presets.length}
                onClick={() => void handleCreateBananaDeck()}
              >
                <ThunderboltOutlined aria-hidden />
                <span>{creatingImageDeck ? '正在生成大纲…' : '生成大纲并确认'}</span>
              </button>
            </Space>
          </div>
        </div>
      )}

      {/* Mode 3: Textbook PDF Split via MinerU 4.4.6 */}
      {mode === 'textbook' && (
        <div className="ac-wizard-panel">
          <div className="ac-dropzone">
            <Tag color="processing" style={{ position: 'absolute', top: 14, left: 16 }}>
              已对接内网 MinerU 4.4.6 深度版面解析
            </Tag>
            <div className="ac-fan-stack" aria-hidden="true">
              <div className="ac-fan-card">PDF</div>
              <div className="ac-fan-card">章节</div>
              <div className="ac-fan-card">插图</div>
              <div className="ac-fan-card">公式</div>
              <div className="ac-fan-card">PPTX</div>
            </div>
            <div style={{ fontSize: 16, fontWeight: 700, color: 'var(--ac-ink-primary)' }}>
              整本教材 / 长文档 PDF 一键拆章建课
            </div>
            <div style={{ fontSize: 13, color: 'var(--ac-ink-muted)', maxWidth: 560 }}>
              自动识别教材章节目录、保留数学公式与表格、精准裁剪原书高清插图及图注，一键批量导出章节教学 PPTX 与 ZIP 交付包。
            </div>
            <div style={{ marginTop: 10 }}>
              <a className="ac-btn-ai" href="/eduslide">
                <BookOutlined aria-hidden />
                <span>进入教材工坊上传 PDF</span>
                <ArrowRightOutlined aria-hidden />
              </a>
            </div>
          </div>
        </div>
      )}

      {/* Mode 5: PPT to Digital Human Video */}
      {mode === 'video' && (
        <div className="ac-wizard-panel">
          <Flex justify="space-between" align="center" wrap="wrap" gap={10}>
            <div>
              <strong style={{ fontSize: 15, color: 'var(--ac-ink-heading)' }}>
                从已有课件一键转 1080p 数字人播讲视频
              </strong>
              <div style={{ fontSize: 12.5, color: 'var(--ac-ink-muted)', marginTop: 2 }}>
                自动载入 LandPPT 演讲稿或 Banana 2K 图像课件，对接 Qwen 3 TTS · MiMo TTS · QuickTalk HD 绿幕合成
              </div>
            </div>
            <a className="ac-btn-ai" href="/digital-human?tab=video">
              <VideoCameraOutlined aria-hidden />
              <span>打开数字人演播室</span>
            </a>
          </Flex>

          {videoSources && (videoSources.landppt.length > 0 || videoSources.banana.length > 0) ? (
            <div className="ac-source-deck-grid">
              {videoSources.landppt.slice(0, 4).map(item => (
                <div key={`lp-${item.id}`} className="ac-source-deck-card">
                  <div>
                    <Tag color="blue">矢量课件</Tag>
                    <div style={{ fontWeight: 700, marginTop: 6 }}>{item.title}</div>
                    <div style={{ fontSize: 12, color: 'var(--ac-ink-muted)' }}>{item.slide_count} 页</div>
                  </div>
                  <Button size="small" type="primary" href={`/digital-human?tab=video&source=landppt&project=${encodeURIComponent(item.id)}`}>选此课件配数字人</Button>
                </div>
              ))}
              {videoSources.banana.slice(0, 4).map(item => (
                <div key={`bn-${item.id}`} className="ac-source-deck-card">
                  <div>
                    <Tag color="purple">2K 图像课件</Tag>
                    <div style={{ fontWeight: 700, marginTop: 6 }}>{item.title}</div>
                    <div style={{ fontSize: 12, color: 'var(--ac-ink-muted)' }}>{item.slide_count} 页已生图</div>
                  </div>
                  <Button size="small" type="primary" href={`/digital-human?tab=video&source=banana&project=${encodeURIComponent(item.id)}`}>选此课件配数字人</Button>
                </div>
              ))}
            </div>
          ) : (
            <Empty style={{ marginTop: 24 }} description="可直接进入数字人演播室自由口播，或先创建一份课件">
              <Button type="primary" href="/digital-human?tab=video">进入数字人演播室</Button>
            </Empty>
          )}
        </div>
      )}
    </div>
  );
}
