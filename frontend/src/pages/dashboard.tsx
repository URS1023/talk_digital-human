import { useEffect, useState } from 'react';
import { App, Button, Empty, Modal, Progress, Tag } from 'antd';
import {
  ArrowRightOutlined,
  PlayCircleOutlined,
} from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { progressPercent } from '../progress';
import { projectDestination, ProjectCover, ProjectStatus, useProjectActions, type Project } from '../components/projects';
import { YUNZHI_BG, YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import { DigitalHumanOnboardingGuide } from '../components/onboarding-guide';
import '../components/workspace-bento.css';
import './dashboard.css';

const DH_BACKDROPS = [
  'linear-gradient(180deg, #ffbbb25c, #ffe5e020)',
  'linear-gradient(180deg, #0083ff5c, #0083ff14)',
  'linear-gradient(180deg, #0501fe33, #0501fe4d)',
  'linear-gradient(180deg, #006bff5c, #006bff66)',
  'linear-gradient(180deg, #ff8f005c, #ff8f0014)',
  'linear-gradient(180deg, #b2f8e3, #e8f9f4)',
];

const HERO_SLIDES = [
  {
    kicker: 'AI 智能生成 PPT · 一键创作',
    title: '专业级 AI 课件与播讲视频',
    desc: '输入主题或上传资料，一键规划大纲、匹配母版，并无缝衔接 2D 极速 / 真人绿幕播讲与双链交付。',
    cta: '立即体验',
    href: '/create',
    bg: YUNZHI_BG.modulePpt,
    icon: YUNZHI_ICONS.navCreate,
    chips: ['自动生成大纲', 'AI 逐页精修', '海量母版'],
  },
  {
    kicker: '专业级 PPT 播讲视频',
    title: '一份课件，一键成片与双链交付',
    desc: '选定已有课件或导入本地 PPTX，支持极速 2D 与真人绿幕双轨播讲、智能小手指针与品牌防盗水印。',
    cta: '立即制作视频',
    href: '/video-studio',
    bg: YUNZHI_BG.moduleVideo,
    icon: YUNZHI_ICONS.modPptVideo,
    chips: ['1080p 真人绿幕', '智能手势指针', '实时字幕'],
  },
  {
    kicker: '教材 PDF 智能拆章备课',
    title: '按章节拆解原书，自动保留高清插图',
    desc: '深度解析长教材章节与原书图注，批量生成每节课次课件与讲稿，直接进入精修与数字人制片。',
    cta: '导入教材 PDF',
    href: '/eduslide',
    bg: YUNZHI_BG.moduleTextbook,
    icon: YUNZHI_ICONS.modChapterSplit,
    chips: ['原书插图提取', '按课次分章', '批量入库'],
  },
];

const HOT_TILES: Array<{
  title: string;
  sub: string;
  href: string;
  bg: string;
  badge?: { text: string; tone: 'new' | 'hot' | 'indigo' };
  iconSrc: string;
}> = [
  { title: 'AI 创作 PPT', sub: '输入主题一键成稿', href: '/create', bg: 'var(--ac-pastel-indigo)', badge: { text: '上新', tone: 'new' }, iconSrc: YUNZHI_ICONS.wizSmart },
  { title: 'PPT 转视频', sub: '课件一键转播讲视频', href: '/video-studio', bg: 'var(--ac-pastel-azure)', badge: { text: '热门', tone: 'hot' }, iconSrc: YUNZHI_ICONS.modPptVideo },
  { title: '2K 视觉画册', sub: '海报感整页 · 框选重绘', href: '/create/image2k', bg: 'var(--ac-pastel-violet)', badge: { text: '热门', tone: 'hot' }, iconSrc: YUNZHI_ICONS.mod2kRedraw },
  { title: 'AI 生图台', sub: '参考图生图 · 一键存素材', href: '/image-studio', bg: 'var(--ac-pastel-sky)', badge: { text: '上新', tone: 'new' }, iconSrc: YUNZHI_ICONS.modImageGallery },
  { title: '教材 PDF 拆章', sub: '保留原书插图分课', href: '/eduslide', bg: 'var(--ac-pastel-cream)', badge: { text: '热门', tone: 'hot' }, iconSrc: YUNZHI_ICONS.modChapterSplit },
  { title: '导入文档 / PPTX', sub: 'Word · PDF · 原页备注', href: '/create/pptx', bg: 'var(--ac-pastel-azure)', iconSrc: YUNZHI_ICONS.actExportPptx },
  { title: '形象 / 声音定制', sub: '定制专属数字分身', href: '/my-customizations', bg: 'var(--ac-pastel-mint)', iconSrc: YUNZHI_ICONS.navAvatars },
  { title: '发布与双链', sub: '互动课件与视频双链', href: '/distribution', bg: 'var(--ac-pastel-blush)', badge: { text: '双链', tone: 'indigo' }, iconSrc: YUNZHI_ICONS.navShare },
];

const SCENE_TEMPLATES = [
  {
    tag: '高校 / K12 授课',
    title: '课堂教学课件',
    desc: '自动拆解知识点脉络、图标化流程图与例题互动环节，兼顾课堂投影清晰度。',
    href: '/create/topic?topic=' + encodeURIComponent('人工智能核心原理与课堂实践'),
    bg: 'linear-gradient(145deg, #eef4ff 0%, #f4f0ff 100%)',
    icon: YUNZHI_ICONS.sceneEducation,
  },
  {
    tag: '企业高管汇报',
    title: '年度 / 季度经营复盘',
    desc: '结构化指标看板、同比趋势对照与行动项分工，告别空洞白板与错位排版。',
    href: '/create/topic?topic=' + encodeURIComponent('2026 年度业务增长与季度经营复盘'),
    bg: 'linear-gradient(145deg, #ecfdf5 0%, #e6f9ff 100%)',
    icon: YUNZHI_ICONS.sceneBusiness,
  },
  {
    tag: '研发架构评审',
    title: '技术架构与产品发布',
    desc: '系统链路架构图、核心性能指标对比与迭代路线图，科技感视觉一气呵成。',
    href: '/create/topic?topic=' + encodeURIComponent('新一代智能平台架构升级与发布方案'),
    bg: 'linear-gradient(145deg, #f3e8ff 0%, #eef2ff 100%)',
    icon: YUNZHI_ICONS.sceneTech,
  },
  {
    tag: '品牌传播 / 画册',
    title: '2K 视觉宣传手册',
    desc: '整页海报级视觉表达，支持横屏路演与竖屏宣传页，并可在画布上框选局部重绘。',
    href: '/create/image2k',
    bg: 'linear-gradient(145deg, #fff1f2 0%, #fdf2f8 100%)',
    icon: YUNZHI_ICONS.sceneMarketing,
  },
  {
    tag: '专题分析报告',
    title: '行业研究与可行性分析',
    desc: '支持上传 PDF / Word 资料与网页链接，结合证据链自动生成详实研究报告。',
    href: '/create/document',
    bg: 'linear-gradient(145deg, #fff7ed 0%, #fefce8 100%)',
    icon: YUNZHI_ICONS.sceneReport,
  },
  {
    tag: '企业内训 / 微课',
    title: '数字人播讲培训课程',
    desc: '先出课件再选本地数字人形象与音色，一键合成带手势指针的 1080p 播讲视频。',
    href: '/video-studio',
    bg: 'linear-gradient(145deg, #e0f2fe 0%, #eef2ff 100%)',
    icon: YUNZHI_ICONS.sceneTraining,
  },
];

const WORKFLOW_LOOP = [
  {
    step: 'STEP 01',
    title: '多源起稿 · 两步定型',
    desc: '输入一句话、上传文档或拆解整本教材 PDF，实时动画呈现可编辑大纲并即时预览模板效果。',
    href: '/create',
    cta: '进入创作中心',
    icon: YUNZHI_ICONS.wizOutline,
    bg: YUNZHI_BG.modulePpt,
  },
  {
    step: 'STEP 02',
    title: '默认自动修排 · AI 精修',
    desc: '自动排查空白空洞、组件错位与内容重复；支持多轮记忆对话、视觉审查与整套批量微调。',
    href: '/projects',
    cta: '管理我的课件',
    icon: YUNZHI_ICONS.actAiMagic,
    bg: YUNZHI_BG.moduleTemplates,
  },
  {
    step: 'STEP 03',
    title: '本地数字人 · 一键成片',
    desc: '统一维护本地数字人形象库与音色工坊，支持 2D 极速与真人绿幕播讲、智能讲解指针。',
    href: '/video-studio',
    cta: '前往视频制作',
    icon: YUNZHI_ICONS.modPptVideo,
    bg: YUNZHI_BG.moduleVideo,
  },
  {
    step: 'STEP 04',
    title: '双链交付 · 品牌保护',
    desc: '同一作品分别交付互动课件链接与成片视频链接，可叠加防盗水印、密码访问与随时启停。',
    href: '/distribution',
    cta: '打开发布中心',
    icon: YUNZHI_ICONS.navShare,
    bg: YUNZHI_BG.moduleShare,
  },
];

interface OverviewPayload {
  counts: {
    vector_decks: number;
    image_decks: number;
    textbook_books: number;
    video_jobs: number;
    active_videos: number;
  };
  engines: {
    mineru_configured: boolean;
    digital_human_online: boolean;
    digital_human_models: number;
  };
  avatars_preview: Array<{
    id: string;
    name: string;
    media_type?: string;
    green_screen?: boolean;
    gender?: string;
  }>;
}

type RecentWork = Project & { href?: string; kind?: string; source_kind?: string };

function workKindTag(project: RecentWork): string {
  if (project.kind === 'video') return '讲解视频';
  if (project.kind === 'textbook') return '原书教材';
  if (project.kind === 'banana' || project.source_kind === 'banana') return '2K 视觉';
  if (project.source_kind === 'textbook') return '教材课件';
  if (project.source_kind === 'pptx') return '导入 PPTX';
  return '矢量课件';
}

export default function Dashboard({ data }: { data: ApiData }) {
  const [projects, setProjects] = useState<RecentWork[]>(data.projects || []);
  const [totalWorks, setTotalWorks] = useState<number>(Number(data.stats?.[0] || 0));
  const [libraryRevision, setLibraryRevision] = useState(0);
  const [slideIdx, setSlideIdx] = useState(0);
  const [overview, setOverview] = useState<OverviewPayload | null>(null);
  const [previewAvatar, setPreviewAvatar] = useState<OverviewPayload['avatars_preview'][number] | null>(null);
  const { message } = App.useApp();

  useEffect(() => {
    const timer = window.setInterval(() => setSlideIdx(i => (i + 1) % HERO_SLIDES.length), 6500);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void request('/api/workspace/assets?page_size=8', 'GET', undefined, controller.signal).then(json => {
      if (!controller.signal.aborted && Array.isArray(json.items)) {
        if (typeof json.total === 'number') setTotalWorks(json.total);
        setProjects(
          json.items.map((row: RecentWork & { id: string; updated_at: number }) => ({
            ...row,
            project_id: row.id,
            updated: new Date(row.updated_at * 1000).toLocaleDateString(),
          })),
        );
      }
    }).catch(() => {
      if (libraryRevision && !controller.signal.aborted) message.warning('整理已保存，暂时无法刷新作品列表。');
    });
    return () => controller.abort();
  }, [libraryRevision, message]);

  useEffect(() => {
    const controller = new AbortController();
    void fetch('/api/workspace/overview', { credentials: 'same-origin', cache: 'no-store', signal: controller.signal })
      .then(res => (res.ok ? res.json() : null))
      .then(json => {
        if (!controller.signal.aborted && json?.success && json?.counts && json?.engines) {
          setOverview(json as OverviewPayload);
        }
      })
      .catch(() => { /* Graceful fallback in isolated test / offline states. */ });
    return () => controller.abort();
  }, []);

  async function refreshProjects(id: string, flags: Pick<Project, 'is_favorite' | 'is_pinned'>) {
    setProjects(previous => previous.map(project => project.project_id === id ? { ...project, ...flags } : project));
    setLibraryRevision(n => n + 1);
  }

  const { actions, renameDialog } = useProjectActions(
    (id, title) => setProjects(previous => previous.map(project => project.project_id === id ? { ...project, title } : project)),
    refreshProjects,
  );

  const activeHero = HERO_SLIDES[slideIdx];

  return (
    <div id="dashboardRoot" className="ac-bento-home">
      <h1 className="sr-only">创作空间</h1>

      {/* Section 1: Enlarged Luminous Three-Column Hero Bento */}
      <section className="ac-bento-hero" aria-label="核心创作入口">
        <div
          className="ac-bento-carousel"
          style={{ backgroundImage: `url(${activeHero.bg})` }}
        >
          <div className="ac-carousel-slide" key={activeHero.title}>
            <div className="ac-carousel-copy">
              <span className="ac-carousel-kicker">{activeHero.kicker}</span>
              <h2>{activeHero.title}</h2>
              <p>{activeHero.desc}</p>
              <a className="ac-btn-ai ac-btn-ai--hero" href={activeHero.href}>
                <span>{activeHero.cta}</span>
                <ArrowRightOutlined aria-hidden />
              </a>
            </div>
            <div className="ac-carousel-art" aria-hidden="true">
              <div className="ac-carousel-stage-card">
                <YunzhiIcon src={activeHero.icon} size={96} className="ac-carousel-stage-icon" />
                <div className="ac-carousel-stage-chips">
                  {activeHero.chips.map(chip => (
                    <span key={chip}>{chip}</span>
                  ))}
                </div>
              </div>
            </div>
          </div>
          <div className="ac-carousel-dots" role="tablist" aria-label="精选轮播">
            {HERO_SLIDES.map((s, idx) => (
              <button
                key={s.title}
                type="button"
                role="tab"
                aria-selected={idx === slideIdx}
                aria-label={`切换到第 ${idx + 1} 张`}
                className={`ac-carousel-dot${idx === slideIdx ? ' is-active' : ''}`}
                onClick={() => setSlideIdx(idx)}
              />
            ))}
          </div>
        </div>

        <a
          className="ac-bento-video"
          href="/video-studio"
          style={{ backgroundImage: `linear-gradient(155deg, rgba(64, 134, 255, 0.88) 0%, rgba(105, 102, 248, 0.90) 100%), url(${YUNZHI_BG.moduleVideo})` }}
        >
          <div className="ac-bento-video__head">
            <h3>视频制作</h3>
            <p>简单操作，打造高品质<br />PPT 播讲与数字人视频</p>
          </div>
          <div className="ac-bento-video__visual" aria-hidden="true">
            <YunzhiIcon src={YUNZHI_ICONS.modPptVideo} size={86} />
          </div>
          <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-video-cta-ink)' }}>立即制作</span>
        </a>

        <div className="ac-bento-stack">
          <a
            className="ac-bento-mini ac-bento-mini--ppt"
            href="/create"
            style={{ backgroundImage: `linear-gradient(125deg, rgba(255, 128, 72, 0.90) 0%, rgba(255, 166, 98, 0.88) 100%), url(${YUNZHI_BG.modulePpt})` }}
          >
            <span className="ac-upgrade-tip">全新升级!</span>
            <div className="ac-bento-mini__copy">
              <h3>PPT 制作</h3>
              <p>AI 一键智能生成专业 PPT</p>
              <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-ppt-cta-ink)' }}>立即制作</span>
            </div>
            <div className="ac-bento-mini__art" aria-hidden="true">
              <YunzhiIcon src={YUNZHI_ICONS.navCreate} size={74} />
            </div>
          </a>
          <a
            className="ac-bento-mini ac-bento-mini--avatar"
            href="/my-customizations"
            style={{ backgroundImage: `linear-gradient(125deg, rgba(111, 88, 255, 0.90) 0%, rgba(154, 102, 255, 0.88) 100%), url(${YUNZHI_BG.moduleAvatar})` }}
          >
            <div className="ac-bento-mini__copy">
              <h3>形象 / 声音定制</h3>
              <p>为您量身定制专属数字分身</p>
              <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-avatar-cta-ink)' }}>立即制作</span>
            </div>
            <div className="ac-bento-mini__art" aria-hidden="true">
              <YunzhiIcon src={YUNZHI_ICONS.navAvatars} size={74} />
            </div>
          </a>
        </div>
      </section>

      {/* Section 2: Enlarged Pastel Quick Recommendations with 3D Vector Icons */}
      <section className="ac-section-card" aria-labelledby="hotRecommendTitle">
        <div className="ac-section-head">
          <h2 id="hotRecommendTitle" className="ac-section-title">
            <YunzhiIcon src={YUNZHI_ICONS.actAiMagic} size={24} />
            <span>热门推荐</span>
          </h2>
          <a className="ac-more-link" href="/create">全部创作方式 &gt;&gt;</a>
        </div>
        <div className="ac-hot-grid ac-stagger">
          {HOT_TILES.map(tile => (
            <a key={tile.title} className="ac-hot-tile" style={{ background: tile.bg }} href={tile.href}>
              <div>
                <div className="ac-hot-tile__title">
                  <span>{tile.title}</span>
                  {tile.badge && <span className={`ac-badge ac-badge--${tile.badge.tone}`}>{tile.badge.text}</span>}
                </div>
                <div className="ac-hot-tile__sub">{tile.sub}</div>
              </div>
              <div className="ac-hot-tile__icon" aria-hidden="true">
                <span className="ac-hot-tile__pedestal">
                  <YunzhiIcon src={tile.iconSrc} size={56} />
                </span>
              </div>
            </a>
          ))}
        </div>
      </section>

      {/* Section 3: In-Progress Creation Tasks */}
      {!!data.todos?.length && (
        <section aria-label="进行中的任务" className="cw-progress-list">
          {data.todos.map((todo: ApiData) => (
            <a key={todo.id} href={`/projects/${encodeURIComponent(todo.id)}/todo`}>
              <b>{todo.title}</b>
              <span>{todo.stage}</span>
              <Progress percent={progressPercent(todo.progress)} />
            </a>
          ))}
        </section>
      )}

      {/* Section 4: Glassmorphic Live Digital Human Studio Wall */}
      {overview?.avatars_preview?.length ? (
        <section className="ac-dh-wall" aria-labelledby="dhWallTitle">
          <div className="ac-section-head">
            <h2 id="dhWallTitle" className="ac-section-title">
              <YunzhiIcon src={YUNZHI_ICONS.navAvatars} size={24} />
              <span>数字人专区</span>
            </h2>
            <a className="ac-more-link" href="/avatars">查看更多 &gt;&gt;</a>
          </div>
          <div className="ac-dh-wall-grid">
            {overview.avatars_preview.map((av, idx) => (
              <button
                key={av.id}
                type="button"
                className="ac-dh-portrait"
                style={{ background: DH_BACKDROPS[idx % DH_BACKDROPS.length] }}
                onClick={() => setPreviewAvatar(av)}
              >
                <img
                  src={`/api/digital-human/avatars/${encodeURIComponent(av.id)}/preview`}
                  alt={av.name}
                  loading="lazy"
                />
                <span className="ac-dh-portrait__tag">
                  {av.green_screen ? '绿幕' : av.media_type === 'video' ? '视频' : '照片'}
                </span>
                <div className="ac-dh-portrait__bar">
                  <span>{av.name}</span>
                  {av.media_type === 'video' && <PlayCircleOutlined aria-hidden />}
                </div>
              </button>
            ))}
          </div>
        </section>
      ) : null}

      {/* Section 5: Recent Works (Luminous Media Cards) */}
      <section className="ac-section-card" aria-labelledby="recentTitle">
        <div className="ac-section-head">
          <h2 id="recentTitle" className="ac-section-title">
            <YunzhiIcon src={YUNZHI_ICONS.navDecks} size={24} />
            <span>{projects.some(row => row.is_pinned) ? '置顶与最近作品' : '最近作品'}</span>
          </h2>
          <a className="ac-more-link dashboard-stat" href="/projects">
            查看全部{totalWorks ? ` (${totalWorks})` : ''} &gt;&gt;
          </a>
        </div>

        {projects.length ? (
          <div className="ac-works-grid">
            {projects.slice(0, 8).map(project => {
              const regular = !project.kind || project.kind === 'landppt';
              const href = regular ? projectDestination(project) : (project.href || '/projects');
              return (
                <article className="ac-media-card dashboard-project-item" key={(project.kind || 'landppt') + ':' + project.project_id}>
                  <a className="ac-media-thumb project-cover-link" href={href} aria-label={'打开项目 ' + project.title}>
                    <ProjectCover project={project} />
                    <div className="ac-media-badges">
                      <span className="ac-chip-glass">{workKindTag(project)}</span>
                    </div>
                  </a>
                  <div className="ac-media-body">
                    <a href={href} className="ac-media-title project-title" title={project.title}>
                      {project.title}
                    </a>
                    <div className="ac-media-meta" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, marginTop: 8 }}>
                      {['failed', 'interrupted', 'cancelled'].includes(project.status) ? (
                        <Tag color="warning" style={{ margin: 0 }}>{project.status === 'cancelled' ? '已取消' : '待重试'}</Tag>
                      ) : (
                        <ProjectStatus project={project} />
                      )}
                      {regular ? actions(project) : <span className="subtle">{project.updated}</span>}
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <Empty
            className="ac-lib-empty"
            image={YUNZHI_BG.emptyStudio}
            description="还没有作品，点击上方任意方式开始创作吧"
          >
            <Button type="primary" size="large" href="/create">创建第一份课件</Button>
          </Empty>
        )}
      </section>

      {/* Section 6: Curated Industry Scenarios Quick-Start */}
      <section className="ac-section-card" aria-labelledby="sceneQuickTitle">
        <div className="ac-section-head">
          <h2 id="sceneQuickTitle" className="ac-section-title">
            <YunzhiIcon src={YUNZHI_ICONS.wizTemplate} size={24} />
            <span>行业场景一键起稿</span>
          </h2>
          <a className="ac-more-link" href="/global-master-templates">浏览全部母版 &gt;&gt;</a>
        </div>
        <div className="ac-scene-grid ac-stagger">
          {SCENE_TEMPLATES.map(item => (
            <a key={item.title} className="ac-scene-card" href={item.href} style={{ background: item.bg }}>
              <div className="ac-scene-card__top">
                <span className="ac-scene-card__tag">{item.tag}</span>
                <span className="ac-scene-card__icon" aria-hidden="true">
                  <YunzhiIcon src={item.icon} size={46} />
                </span>
              </div>
              <h3>{item.title}</h3>
              <p>{item.desc}</p>
              <span className="ac-scene-card__cta">
                立即套用起稿 <ArrowRightOutlined aria-hidden />
              </span>
            </a>
          ))}
        </div>
      </section>

      {/* Section 7: Full Multimodal Courseware Workflow Loop */}
      <section className="ac-section-card" aria-labelledby="workflowLoopTitle">
        <div className="ac-section-head">
          <h2 id="workflowLoopTitle" className="ac-section-title">
            <YunzhiIcon src={YUNZHI_ICONS.modInteractive} size={24} />
            <span>全链路创作与交付闭环</span>
          </h2>
          <a className="ac-more-link" href="/home">了解产品全景 &gt;&gt;</a>
        </div>
        <div className="ac-journey-grid ac-stagger">
          {WORKFLOW_LOOP.map(step => (
            <a key={step.step} className="ac-journey-card" href={step.href}>
              <div className="ac-journey-card__banner" style={{ backgroundImage: `url(${step.bg})` }}>
                <span className="ac-journey-card__step">{step.step}</span>
                <span className="ac-journey-card__icon" aria-hidden="true">
                  <YunzhiIcon src={step.icon} size={42} />
                </span>
              </div>
              <div className="ac-journey-card__body">
                <h3>{step.title}</h3>
                <p>{step.desc}</p>
                <span className="ac-journey-card__cta">
                  {step.cta} <ArrowRightOutlined aria-hidden />
                </span>
              </div>
            </a>
          ))}
        </div>
      </section>

      <Modal
        open={!!previewAvatar}
        title={previewAvatar ? `数字人试看 · ${previewAvatar.name}` : ''}
        footer={
          previewAvatar ? (
            <Button type="primary" href="/avatars">前往数字人形象库</Button>
          ) : null
        }
        onCancel={() => setPreviewAvatar(null)}
        destroyOnHidden
        width={520}
      >
        {previewAvatar && (
          previewAvatar.media_type === 'video' ? (
            <video
              src={`/api/digital-human/avatars/${encodeURIComponent(previewAvatar.id)}/video`}
              controls
              autoPlay
              playsInline
              style={{ width: '100%', maxHeight: 440, borderRadius: 12, background: '#0f172a' }}
            />
          ) : (
            <img
              src={`/api/digital-human/avatars/${encodeURIComponent(previewAvatar.id)}/preview`}
              alt={previewAvatar.name}
              style={{ width: '100%', maxHeight: 440, objectFit: 'contain', borderRadius: 12 }}
            />
          )
        )}
      </Modal>

      {renameDialog}
      <DigitalHumanOnboardingGuide />
    </div>
  );
}
