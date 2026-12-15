import { useEffect, useState } from 'react';
import { App, Button, Empty, Modal, Progress, Tag } from 'antd';
import {
  ArrowRightOutlined,
  BookOutlined,
  FilePptOutlined,
  PlayCircleOutlined,
  RocketOutlined,
  ShareAltOutlined,
  TeamOutlined,
  ThunderboltOutlined,
  VideoCameraOutlined,
} from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { progressPercent } from '../progress';
import { projectDestination, ProjectCover, ProjectStatus, useProjectActions, type Project } from '../components/projects';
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
    kicker: '专业级 PPT 播讲视频',
    title: '一份课件，一键成片与双链交付',
    desc: '选定已有课件或导入本地 PPTX，支持极速 2D 与真人绿幕双轨播讲、智能小手指针与品牌防盗水印。',
    cta: '立即制作视频',
    href: '/video-studio',
  },
  {
    kicker: '矢量 + 2K 视觉双模创作',
    title: '从主题、文档或大纲快速成稿',
    desc: '可编辑矢量排版与 2K 整页视觉生图随心组合，同一份工程内自由混排、OCR 校对与框选重绘。',
    cta: '开始 AI 创作',
    href: '/create',
  },
  {
    kicker: '教材 PDF 智能拆章备课',
    title: '按章节拆解原书，自动保留高清插图',
    desc: '深度解析长教材章节与原书图注，批量生成每节课次课件与讲稿，直接进入精修与数字人制片。',
    cta: '导入教材 PDF',
    href: '/eduslide',
  },
];

const HOT_TILES: Array<{
  title: string;
  sub: string;
  href: string;
  bg: string;
  badge?: { text: string; tone: 'new' | 'hot' | 'indigo' };
  icon: React.ReactNode;
}> = [
  { title: '主题生成 PPT', sub: '流式大纲 · 可编辑', href: '/create/topic', bg: 'var(--ac-pastel-indigo)', icon: <RocketOutlined aria-hidden /> },
  { title: '2K 视觉生图', sub: '海报感 · 局部重绘', href: '/create/image2k', bg: 'var(--ac-pastel-violet)', badge: { text: '上新', tone: 'new' }, icon: <ThunderboltOutlined aria-hidden /> },
  { title: '教材 PDF 拆章', sub: '保留原书插图', href: '/eduslide', bg: 'var(--ac-pastel-cream)', badge: { text: '热门', tone: 'hot' }, icon: <BookOutlined aria-hidden /> },
  { title: '导入已有 PPTX', sub: '保留原页与备注', href: '/create/pptx', bg: 'var(--ac-pastel-sky)', icon: <FilePptOutlined aria-hidden /> },
  { title: '数字人播讲', sub: '2D 极速 · 真人绿幕', href: '/video-studio', bg: 'var(--ac-pastel-azure)', icon: <VideoCameraOutlined aria-hidden /> },
  { title: '数字人形象', sub: '影棚形象试看配置', href: '/avatars', bg: 'var(--ac-pastel-mint)', icon: <TeamOutlined aria-hidden /> },
  { title: '发布与双链', sub: '品牌水印 · 只读外链', href: '/distribution', bg: 'var(--ac-pastel-blush)', badge: { text: '双链', tone: 'indigo' }, icon: <ShareAltOutlined aria-hidden /> },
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

      {/* Section 1: 300px Three-Column Hero Bento */}
      <section className="ac-bento-hero" aria-label="核心创作入口">
        <div className="ac-bento-carousel">
          <div className="ac-carousel-slide">
            <div className="ac-carousel-copy">
              <span className="ac-carousel-kicker">{activeHero.kicker}</span>
              <h2>{activeHero.title}</h2>
              <p>{activeHero.desc}</p>
              <a className="ac-btn-ai" href={activeHero.href}>
                {activeHero.cta}
                <ArrowRightOutlined aria-hidden />
              </a>
            </div>
            <div className="ac-carousel-art" aria-hidden="true">
              <svg width="160" height="145" viewBox="0 0 180 155" fill="none">
                <rect x="16" y="16" width="132" height="88" rx="12" fill="#fff" stroke="#c7d2fe" strokeWidth="2" transform="rotate(-5 82 60)" />
                <rect x="30" y="30" width="132" height="88" rx="12" fill="url(#yzHeroGrad)" stroke="#fff" strokeWidth="2.5" />
                <rect x="44" y="46" width="62" height="9" rx="4.5" fill="#fff" />
                <rect x="44" y="62" width="48" height="6.5" rx="3" fill="rgba(255,255,255,.72)" />
                <rect x="44" y="75" width="56" height="6.5" rx="3" fill="rgba(255,255,255,.55)" />
                <circle cx="134" cy="78" r="20" fill="rgba(255,255,255,.94)" />
                <polygon points="129,70 143,78 129,86" fill="#6366f1" />
                <defs>
                  <linearGradient id="yzHeroGrad" x1="30" y1="30" x2="162" y2="118">
                    <stop stopColor="#4f6ef7" />
                    <stop offset="1" stopColor="#9b5cf6" />
                  </linearGradient>
                </defs>
              </svg>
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

        <a className="ac-bento-video" href="/video-studio">
          <div>
            <h3>视频制作</h3>
            <p>导入 PPTX 或选已有课件<br />2D 极速 / 真人绿幕 + 智能指针</p>
          </div>
          <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-video-cta-ink)' }}>立即制作</span>
        </a>

        <div className="ac-bento-stack">
          <a className="ac-bento-mini ac-bento-mini--ppt" href="/create">
            <span className="ac-upgrade-tip">双模升级</span>
            <div>
              <h3>PPT 制作</h3>
              <p>矢量可编辑 · 2K 视觉 · 教材拆章</p>
            </div>
            <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-ppt-cta-ink)' }}>立即制作</span>
          </a>
          <a className="ac-bento-mini ac-bento-mini--avatar" href="/my-customizations">
            <div>
              <h3>形象 / 声音定制</h3>
              <p>上传专属形象，克隆个人音色</p>
            </div>
            <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-avatar-cta-ink)' }}>去定制</span>
          </a>
        </div>
      </section>

      {/* Section 2: 7-Column Pastel Quick Recommendations */}
      <section className="ac-section-card" aria-labelledby="hotRecommendTitle">
        <div className="ac-section-head">
          <h2 id="hotRecommendTitle" className="ac-section-title">热门推荐</h2>
          <a className="ac-more-link" href="/create">全部创作方式 &gt;&gt;</a>
        </div>
        <div className="ac-hot-grid">
          {HOT_TILES.map(tile => (
            <a key={tile.title} className="ac-hot-tile" style={{ background: tile.bg }} href={tile.href}>
              <div>
                <div className="ac-hot-tile__title">
                  <span>{tile.title}</span>
                  {tile.badge && <span className={`ac-badge ac-badge--${tile.badge.tone}`}>{tile.badge.text}</span>}
                </div>
                <div className="ac-hot-tile__sub">{tile.sub}</div>
              </div>
              <div className="ac-hot-tile__icon">{tile.icon}</div>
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
            <h2 id="dhWallTitle" className="ac-section-title">数字人专区</h2>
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
            {projects.some(row => row.is_pinned) ? '置顶与最近作品' : '最近作品'}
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
          <Empty description="还没有作品，点击上方任意方式开始创作吧">
            <Button type="primary" href="/create">创建第一份课件</Button>
          </Empty>
        )}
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
    </div>
  );
}
