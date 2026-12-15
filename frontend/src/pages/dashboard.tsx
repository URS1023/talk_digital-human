import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { App, Button, Card, ConfigProvider, Empty, Flex, Grid, Modal, Progress, Tag, Typography } from 'antd';
import {
  ArrowRightOutlined,
  BookOutlined,
  FileTextOutlined,
  FolderOutlined,
  LayoutOutlined,
  PlayCircleOutlined,
  RocketOutlined,
  ShareAltOutlined,
  ThunderboltOutlined,
  VideoCameraOutlined,
} from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { progressPercent } from '../progress';
import { projectPath, ProjectCover, ProjectLibraryTitle, ProjectStatus, useProjectActions, type Project } from '../components/projects';
import CreateComposer from '../components/create-composer';
import '../components/workspace-bento.css';

const summaries = [
  ['总项目数', '/projects'],
  ['已完成', '/projects?status=completed'],
  ['进行中', '/projects?status=in_progress'],
  ['草稿', '/projects?status=draft'],
];
const MIN_RECENT_CARDS = 4;

const DH_BACKDROPS = [
  'linear-gradient(180deg, #ffbbb25c, #ffe5e020)',
  'linear-gradient(180deg, #0083ff5c, #0083ff14)',
  'linear-gradient(180deg, #0501fe33, #0501fe4d)',
  'linear-gradient(180deg, #006bff5c, #006bff66)',
  'linear-gradient(180deg, #ff8f005c, #ff8f0014)',
  'linear-gradient(180deg, #b2f8e3, #e8f9f4)',
];

const HERO_SLIDES = [
  { kicker: '课件制作', title: '从一个主题开始', desc: '写下课程主题或上传已有资料。先核对大纲，再逐页编辑图文和讲稿。', cta: '创建课件', href: '/create' },
  { kicker: '讲解视频', title: '给现有课件配讲解', desc: '导入 PPTX 或打开已有课件，选择要讲的页面、音色和讲解形象。', cta: '选择课件', href: '/create?mode=video' },
  { kicker: '教材备课', title: '按章节安排课程', desc: '上传 PDF 后参照原书文字和插图划分课次。每节课都可单独编辑和发布。', cta: '打开教材', href: '/create?mode=textbook' },
];

const HOT_TILES = [
  { title: '主题课件', sub: '从大纲开始', href: '/create', bg: 'var(--ac-pastel-indigo)', icon: <RocketOutlined aria-hidden /> },
  { title: '图像课件', sub: '生成和重绘图片页', href: '/create?mode=image2k', bg: 'var(--ac-pastel-violet)', icon: <ThunderboltOutlined aria-hidden /> },
  { title: '教材拆章', sub: '按原书安排课次', href: '/create?mode=textbook', bg: 'var(--ac-pastel-cream)', icon: <BookOutlined aria-hidden /> },
  { title: '视频制作', sub: '选页、配音和字幕', href: '/digital-human?tab=video', bg: 'var(--ac-pastel-azure)', icon: <VideoCameraOutlined aria-hidden /> },
  { title: '模板广场', sub: '选择课件版式', href: '/global-master-templates', bg: 'var(--ac-pastel-sky)', icon: <LayoutOutlined aria-hidden /> },
  { title: '我的课件', sub: '查找和整理作品', href: '/projects', bg: 'var(--ac-pastel-mint)', icon: <FolderOutlined aria-hidden /> },
  { title: '发布与分享', sub: '设置水印和访问权限', href: '/distribution', bg: 'var(--ac-pastel-blush)', icon: <ShareAltOutlined aria-hidden /> },
];
function recentCardCount(columns: number) {
  return columns * Math.max(1, Math.ceil(MIN_RECENT_CARDS / columns));
}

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
  banana_decks: Array<{
    id: string;
    title: string;
    page_count: number;
    ready_pages: number;
    cover_url?: string | null;
    href: string;
  }>;
  video_jobs: Array<{
    id: string;
    title: string;
    status: string;
    finished: number;
    total: number;
    video_url?: string | null;
  }>;
}

type RecentWork = Project & { href?: string; kind?: string; source_kind?: string };

export default function Dashboard({ data }: { data: ApiData }) {
  const [projects, setProjects] = useState<RecentWork[]>(data.projects || []);
  const [stats, setStats] = useState<number[]>(data.stats || []);
  const [libraryRevision, setLibraryRevision] = useState(0);
  const [columns, setColumns] = useState(MIN_RECENT_CARDS);
  const [slideIdx, setSlideIdx] = useState(0);
  const [overview, setOverview] = useState<OverviewPayload | null>(null);
  const [previewAvatar, setPreviewAvatar] = useState<OverviewPayload['avatars_preview'][number] | null>(null);

  const recentList = useRef<HTMLUListElement | null>(null);
  const { message } = App.useApp();
  const screens = Grid.useBreakpoint();

  useEffect(() => {
    const controller = new AbortController();
    void request('/api/workspace/assets?page_size=12', 'GET', undefined, controller.signal).then(json => {
      if (!controller.signal.aborted && Array.isArray(json.items) && json.statuses) {
        setStats([json.total, json.statuses.completed, json.statuses.in_progress, json.statuses.draft]);
        setProjects(json.items.map((row: RecentWork & { id: string; updated_at: number }) => ({ ...row, project_id: row.id,
          updated: new Date(row.updated_at * 1000).toLocaleDateString() })));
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

  useLayoutEffect(() => {
    const list = recentList.current;
    if (!list) return;
    const measure = () => {
      const tracks = getComputedStyle(list).gridTemplateColumns.split(' ').filter(Boolean).length;
      const next = Math.max(1, tracks);
      setColumns(current => (current === next ? current : next));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(list);
    return () => observer.disconnect();
  }, [projects.length]);

  const visibleProjects = projects.slice(0, recentCardCount(columns));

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
      <div className="page-heading dashboard-header">
        <h1 className="sr-only">首页</h1>
        <nav className="dashboard-summary" aria-label="项目概览">
          {summaries.map(([label, href], index) => (
            <Button
              className="dashboard-stat"
              key={label}
              href={href}
              aria-label={`${label} ${Number(stats[index] || 0).toLocaleString()}`}
            >
              <span className="stat-title">{label}</span>
              <Typography.Text strong className="stat-number">
                {Number(stats[index] || 0).toLocaleString()}
              </Typography.Text>
            </Button>
          ))}
        </nav>
      </div>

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
                <rect x="30" y="30" width="132" height="88" rx="12" fill="url(#yzGrad)" stroke="#fff" strokeWidth="2.5" />
                <rect x="44" y="46" width="62" height="9" rx="4.5" fill="#fff" />
                <rect x="44" y="62" width="48" height="6.5" rx="3" fill="rgba(255,255,255,.7)" />
                <rect x="44" y="75" width="56" height="6.5" rx="3" fill="rgba(255,255,255,.55)" />
                <circle cx="134" cy="78" r="20" fill="rgba(255,255,255,.94)" />
                <polygon points="129,70 143,78 129,86" fill="#6366f1" />
                <defs>
                  <linearGradient id="yzGrad" x1="30" y1="30" x2="162" y2="118">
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

        <a className="ac-bento-video" href="/create?mode=video">
          <div>
            <h3>视频制作</h3>
            <p>导入 PPTX 或选择已有课件<br />逐页调整讲稿和字幕</p>
          </div>
          <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-video-cta-ink)' }}>立即制作</span>
        </a>

        <div className="ac-bento-stack">
          <a className="ac-bento-mini ac-bento-mini--ppt" href="/create">
            <div>
              <h3>PPT 制作</h3>
              <p>矢量可编辑 · 2K 生图 · 教材拆章</p>
            </div>
            <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-ppt-cta-ink)' }}>立即制作</span>
          </a>
          <a className="ac-bento-mini ac-bento-mini--avatar" href="/digital-human?tab=custom">
            <div>
              <h3>形象 / 声音定制</h3>
              <p>管理个人形象和声音</p>
            </div>
            <span className="ac-hero-cta" style={{ color: 'var(--ac-hero-avatar-cta-ink)' }}>去定制</span>
          </a>
        </div>
      </section>

      {/* Section 2: 7-Column Pastel Hot Recommendations */}
      <section className="ac-section-card" aria-labelledby="hotRecommendTitle">
        <div className="ac-section-head">
          <h2 id="hotRecommendTitle" className="ac-section-title">常用工具</h2>
          <span style={{ fontSize: 12, color: 'var(--ac-ink-muted)' }}>按任务选择入口</span>
        </div>
        <div className="ac-hot-grid">
          {HOT_TILES.map(tile => (
            <a key={tile.title} className="ac-hot-tile" style={{ background: tile.bg }} href={tile.href}>
              <div>
                <div className="ac-hot-tile__title">
                  <span>{tile.title}</span>
                </div>
                <div className="ac-hot-tile__sub">{tile.sub}</div>
              </div>
              <div className="ac-hot-tile__icon">{tile.icon}</div>
            </a>
          ))}
        </div>
      </section>

      {/* Section 3: Inline Quick Creation Composer */}
      <section className="dashboard-create" aria-labelledby="dashboardCreateTitle">
        <Typography.Title level={2} id="dashboardCreateTitle" className="dashboard-create-title" style={{ color: 'var(--ac-ink-heading)' }}>
          快速创建课件
        </Typography.Title>
        <CreateComposer data={data} compact />
      </section>

      {/* Section 4: Glassmorphic Live Digital Human Wall (when studio is online) */}
      {overview?.avatars_preview?.length ? (
        <section className="ac-dh-wall" aria-labelledby="dhWallTitle">
          <div className="ac-section-head">
            <h2 id="dhWallTitle" className="ac-section-title">
              数字人专区
            </h2>
            <a className="ac-more-link" href="/digital-human">查看更多 &gt;&gt;</a>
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

      {/* Section 5: Recent Projects & Active Tasks */}
      <div className={`dashboard-workspace${data.todos?.length ? ' dashboard-workspace--with-tasks' : ''}`}>
        <section className="dashboard-recent ac-section-card" aria-labelledby="recentProjectsTitle">
          <div className="section-heading recent-projects-header">
            <h2 id="recentProjectsTitle" className="ac-section-title" style={{ marginBottom: 0 }}>
              {projects.some(project => project.is_pinned) ? '置顶与最近项目' : '最近项目'}
            </h2>
            <Flex gap={6} wrap="wrap">
              <Button type="text" href="/projects?favorite=true">我的收藏</Button>
              <Button type="text" href="/projects?tab=banana">2K 图像课件</Button>
              <Button type="text" href="/projects?tab=videos">我的视频</Button>
              <Button type="text" className="dashboard-all-projects" href="/projects">
                所有项目<ArrowRightOutlined aria-hidden />
              </Button>
            </Flex>
          </div>
          <div className="dashboard-projects">
            {projects.length ? (
              <ul ref={recentList}>
                {visibleProjects.map(project => (
                  <li className="dashboard-project-item" key={(project.kind || 'landppt') + project.project_id}>
                    <Card
                      hoverable
                      size="small"
                      cover={
                        <a className="project-cover-link" href={project.href || projectPath(project)} aria-label={`打开项目 ${project.title}`}>
                          <ProjectCover project={project} />
                        </a>
                      }
                    >
                      <Card.Meta title={project.kind && project.kind !== 'landppt'
                        ? <a href={project.href} className="project-title" title={project.title}>{project.title}</a>
                        : <ProjectLibraryTitle project={project} />} description={`更新于 ${project.updated}`} />
                      <Flex className="dashboard-project-footer" justify="space-between" align="center" gap={8}>
                        {['failed', 'interrupted', 'cancelled'].includes(project.status)
                          ? <Tag color="warning">{project.status === 'cancelled' ? '已取消' : '待重试'}</Tag> : <ProjectStatus project={project} />}
                        {project.kind && project.kind !== 'landppt' ?
                          <Button size="small" type="link" href={project.href}>{project.kind === 'video' ? '查看任务' : project.kind === 'textbook' ? '编排课次' : '打开画布'}</Button>
                          : <ConfigProvider componentSize={screens.md ? 'small' : undefined}>{actions(project)}</ConfigProvider>}
                      </Flex>
                    </Card>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty image={<FileTextOutlined aria-hidden />} description="还没有项目">
                <Button type="primary" href="/scenarios">创建第一份演示文稿</Button>
              </Empty>
            )}
          </div>
        </section>

        {!!data.todos?.length && (
          <aside className="dashboard-tasks ac-section-card" aria-labelledby="dashboardTasksTitle">
            <div className="section-heading">
              <h2 id="dashboardTasksTitle" className="ac-section-title" style={{ marginBottom: 0 }}>进行中的任务</h2>
              <span className="subtle">{data.todos.length} 项</span>
            </div>
            <div className="dashboard-task-list">
              {data.todos.map((todo: ApiData) => (
                <article key={todo.id}>
                  <a className="dashboard-task-title" href={`/projects/${encodeURIComponent(todo.id)}/todo`}>{todo.title}</a>
                  <Progress percent={progressPercent(todo.progress)} strokeColor="var(--lp-primary)" />
                  <p className="subtle">当前阶段：{todo.stage}</p>
                  <Button href={`/projects/${encodeURIComponent(todo.id)}/todo`} icon={<ArrowRightOutlined aria-hidden />}>查看进度</Button>
                </article>
              ))}
            </div>
          </aside>
        )}
      </div>

      {/* Digital Human Popup Video / Image Preview Modal (Honors Codex 01a25f43) */}
      <Modal
        open={!!previewAvatar}
        title={previewAvatar ? `数字人预览 · ${previewAvatar.name}` : '数字人预览'}
        onCancel={() => setPreviewAvatar(null)}
        footer={
          <Flex justify="end" gap={8}>
            <Button onClick={() => setPreviewAvatar(null)}>关闭</Button>
            <Button type="primary" href="/digital-human">进入数字人专区</Button>
          </Flex>
        }
        destroyOnHidden
        width={620}
      >
        {previewAvatar && (
          <div style={{ textAlign: 'center', background: '#0f172a', borderRadius: 12, overflow: 'hidden', padding: 12 }}>
            {previewAvatar.media_type === 'video' ? (
              <video
                key={previewAvatar.id}
                src={`/api/digital-human/avatars/${encodeURIComponent(previewAvatar.id)}/video`}
                controls
                autoPlay
                playsInline
                style={{ maxWidth: '100%', maxHeight: 420, borderRadius: 8 }}
              />
            ) : (
              <img
                src={`/api/digital-human/avatars/${encodeURIComponent(previewAvatar.id)}/preview`}
                alt={previewAvatar.name}
                style={{ maxWidth: '100%', maxHeight: 420, objectFit: 'contain', borderRadius: 8 }}
              />
            )}
          </div>
        )}
      </Modal>

      {renameDialog}
    </div>
  );
}
