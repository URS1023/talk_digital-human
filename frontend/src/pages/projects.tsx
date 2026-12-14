import { useEffect, useRef, useState } from 'react';
import { Button, Empty, Input, Pagination, Select, Space, Tabs, Tag } from 'antd';
import {
  SearchOutlined,
  CloseCircleFilled,
  ThunderboltOutlined,
  BookOutlined,
  VideoCameraOutlined,
  DownloadOutlined,
  PlayCircleOutlined,
} from '@ant-design/icons';
import { ProjectCollection, projectStates, useProjectActions, type Project } from '../components/projects';
import type { ApiData } from '../api';
import { navigatePage } from '../navigation';
import '../components/workspace-bento.css';

interface UnifiedAssets {
  banana_decks: Array<{
    id: string;
    title: string;
    status: string;
    page_count: number;
    ready_pages: number;
    cover_url?: string | null;
    href: string;
  }>;
  textbook_books: Array<{
    id: string;
    title: string;
    chapters: number;
    pages: number;
    mineru_parsed: boolean;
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

export default function Projects({ data }: { data: ApiData }) {
  const [{ projects, currentPage, total }, setListing] = useState({
    projects: data.projects as Project[],
    currentPage: data.currentPage as number,
    total: data.total as number,
  });
  const [search, setSearch] = useState<string>(data.searchQuery || '');
  const initialTab = (() => {
    const t = new URLSearchParams(location.search).get('tab');
    if (t === 'banana' || t === 'textbooks' || t === 'videos') return t;
    return data.favoriteFilter ? 'favorites' : 'all';
  })();
  const [activeTab, setActiveTab] = useState<string>(initialTab);
  const [unified, setUnified] = useState<UnifiedAssets | null>(null);
  const revision = useRef(0);
  const hasActiveProjects = projects.some(project => project.status === 'in_progress');

  const { actions, renameDialog } = useProjectActions((id, title) => {
    revision.current += 1;
    setListing(previous => ({
      ...previous,
      projects: previous.projects.map(project => project.project_id === id ? { ...project, title } : project),
    }));
  });

  useEffect(() => {
    const controller = new AbortController();
    void fetch('/api/workspace/overview?live=false', { credentials: 'same-origin', cache: 'no-store', signal: controller.signal })
      .then(res => (res.ok ? res.json() : null))
      .then(json => {
        if (!controller.signal.aborted && json?.success && Array.isArray(json?.banana_decks)) {
          setUnified({
            banana_decks: json.banana_decks || [],
            textbook_books: json.textbook_books || [],
            video_jobs: json.video_jobs || [],
          });
        }
      })
      .catch(() => { /* Graceful fallback in isolated test mode. */ });
    return () => controller.abort();
  }, []);

  function navigate(
    page: number,
    status = data.statusFilter || '',
    query = data.searchQuery || '',
    favorite = !!data.favoriteFilter,
    sort = data.sortOrder || 'pinned',
  ) {
    const url = new URL(location.href);
    url.searchParams.delete('tab');
    if (status) url.searchParams.set('status', status); else url.searchParams.delete('status');
    if (query.trim()) url.searchParams.set('search', query.trim()); else url.searchParams.delete('search');
    if (page > 1) url.searchParams.set('page', String(page)); else url.searchParams.delete('page');
    if (favorite) url.searchParams.set('favorite', 'true'); else url.searchParams.delete('favorite');
    if (sort !== 'pinned') url.searchParams.set('sort', sort); else url.searchParams.delete('sort');
    navigatePage(url.toString());
  }

  useEffect(() => {
    if (!hasActiveProjects) return;
    const path = location.pathname;
    let query = location.search;
    let timer: number | undefined;
    let pending: AbortController | undefined;
    const isCurrentPage = () => location.pathname === path && location.search === query;

    function schedule() {
      if (!document.hidden && !pending) timer = window.setTimeout(refresh, 30000);
    }

    async function refresh() {
      if (document.hidden || pending || !isCurrentPage()) return;
      const controller = new AbortController();
      const version = revision.current;
      pending = controller;
      try {
        const url = path + query;
        const response = await fetch(url, { credentials: 'same-origin', cache: 'no-store', signal: controller.signal, headers: { Accept: 'text/html' } });
        if (!response.ok) return;
        const target = new URL(response.url || url, location.origin);
        if (target.origin !== location.origin || target.pathname !== path) return;
        const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
        const updated = JSON.parse(doc.getElementById('antdData')?.textContent || '{}') as ApiData;
        if (controller.signal.aborted || !isCurrentPage() || version !== revision.current) return;
        if (updated.page !== 'projects' || updated.user?.username !== data.user?.username || !!updated.user?.is_admin !== !!data.user?.is_admin || !Array.isArray(updated.projects)) return;
        if (target.search !== query) {
          target.hash = location.hash;
          history.replaceState(history.state, '', target.href);
          query = target.search;
        }
        setListing({ projects: updated.projects, currentPage: updated.currentPage, total: updated.total });
      } catch {
        // Keep current rows and retry at next check.
      } finally {
        if (pending === controller) {
          pending = undefined;
          schedule();
        }
      }
    }

    function stop() {
      window.clearTimeout(timer);
      pending?.abort();
      pending = undefined;
    }

    function onVisibilityChange() {
      stop();
      if (!document.hidden) void refresh();
    }

    schedule();
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      stop();
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [data.user, hasActiveProjects]);

  const handleTabChange = (key: string) => {
    setActiveTab(key);
    if (key === 'all' || key === 'favorites') {
      navigate(1, data.statusFilter || '', data.searchQuery || '', key === 'favorites');
    } else {
      const url = new URL(location.href);
      url.searchParams.set('tab', key);
      history.replaceState(history.state, '', url.toString());
    }
  };

  const tabItems = [
    { key: 'all', label: '全部项目' },
    { key: 'favorites', label: '我的收藏' },
    { key: 'banana', label: `2K 视觉课件${unified ? ` (${unified.banana_decks.length})` : ''}` },
    { key: 'textbooks', label: `教材拆章${unified ? ` (${unified.textbook_books.length})` : ''}` },
    { key: 'videos', label: `我的视频${unified ? ` (${unified.video_jobs.length})` : ''}` },
  ];

  return (
    <div className="projects-page">
      <div className="page-heading dashboard-header">
        <h1>项目列表</h1>
      </div>
      <Tabs className="project-library-tabs" activeKey={activeTab} items={tabItems} onChange={handleTabChange} />

      {(activeTab === 'all' || activeTab === 'favorites') && (
        <>
          <div className="projects-toolbar">
            <Input.Search
              className="projects-search"
              role="searchbox"
              aria-label="搜索项目"
              placeholder="搜索标题、主题或项目 ID"
              value={search}
              onChange={event => setSearch(event.target.value)}
              allowClear={{ clearIcon: <CloseCircleFilled aria-label="清除搜索" /> }}
              enterButton={<Button aria-label="搜索" title="搜索" icon={<SearchOutlined aria-hidden />} />}
              onSearch={query => navigate(1, data.statusFilter || '', query)}
            />
            <div className="projects-status-filter">
              <label className="sr-only" htmlFor="statusFilter">状态筛选</label>
              <Select
                id="statusFilter"
                value={data.statusFilter || ''}
                onChange={status => navigate(1, status)}
                options={[{ value: '', label: '全部状态' }, ...Object.entries(projectStates).map(([value, [label]]) => ({ value, label }))]}
              />
            </div>
            <div className="projects-sort-filter">
              <label className="sr-only" htmlFor="projectSort">排序</label>
              <Select
                id="projectSort"
                value={data.sortOrder || 'pinned'}
                onChange={sort => navigate(1, data.statusFilter || '', data.searchQuery || '', !!data.favoriteFilter, sort)}
                options={[{ value: 'pinned', label: '置顶优先' }, { value: 'updated', label: '最近更新' }]}
              />
            </div>
            <span className="subtle">共 {total} 个项目</span>
          </div>
          <ProjectCollection
            projects={projects}
            actions={actions}
            empty={
              <Empty description={data.searchQuery ? '没有找到匹配的项目' : data.statusFilter ? '没有符合当前状态的项目' : data.favoriteFilter ? '还没有收藏的项目' : '暂无项目'}>
                <Space>
                  <Button type="primary" href="/scenarios">创建项目</Button>
                  {(data.statusFilter || data.searchQuery || data.favoriteFilter) && <Button href="/projects">查看全部</Button>}
                </Space>
              </Empty>
            }
          />
          <div className="projects-pagination">
            <Pagination current={currentPage} pageSize={data.pageSize} total={total} showSizeChanger={false} showLessItems onChange={page => navigate(page)} />
          </div>
        </>
      )}

      {activeTab === 'banana' && (
        <div className="ac-section-card">
          <div className="ac-section-head">
            <h2 className="ac-section-title">2K 视觉生图课件（Banana Slides）</h2>
            <a className="ac-btn-ai" href="/banana-slides"><ThunderboltOutlined aria-hidden />新建 2K 图像课件</a>
          </div>
          {unified?.banana_decks.length ? (
            <div className="ac-works-grid">
              {unified.banana_decks.map(item => (
                <article key={item.id} className="ac-media-card">
                  <div className="ac-media-thumb">
                    {item.cover_url ? (
                      <img src={item.cover_url} alt={item.title} loading="lazy" />
                    ) : (
                      <ThunderboltOutlined style={{ fontSize: 32, color: '#a5b4fc' }} />
                    )}
                    <div className="ac-media-badges">
                      <span className="ac-chip-glass">2K 视觉生图</span>
                      <span className="ac-chip-glass">{item.ready_pages}/{item.page_count} 页</span>
                    </div>
                  </div>
                  <div className="ac-media-body">
                    <div className="ac-media-title" title={item.title}>{item.title}</div>
                    <div className="ac-media-actions">
                      <Button size="small" type="primary" href="/banana-slides">打开画布编辑</Button>
                      <Button size="small" href="/digital-human">转数字人视频</Button>
                      <Button size="small" href={`/distribution?kind=banana&id=${encodeURIComponent(item.id)}`}>水印外链</Button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <Empty description="暂无 2K 图像课件">
              <Button type="primary" href="/banana-slides">前往生成首份 2K 图像 PPT</Button>
            </Empty>
          )}
        </div>
      )}

      {activeTab === 'textbooks' && (
        <div className="ac-section-card">
          <div className="ac-section-head">
            <h2 className="ac-section-title">教材拆章课件（MinerU 4.4.6 · EduSlide）</h2>
            <a className="ac-btn-ai" href="/eduslide"><BookOutlined aria-hidden />上传教材 PDF 拆章</a>
          </div>
          {unified?.textbook_books.length ? (
            <div className="ac-works-grid">
              {unified.textbook_books.map(book => (
                <article key={book.id} className="ac-media-card">
                  <div className="ac-media-thumb" style={{ background: 'linear-gradient(135deg, #065f46, #0ea5a4)' }}>
                    <BookOutlined style={{ fontSize: 34, color: '#ffffff' }} />
                    <div className="ac-media-badges">
                      <span className="ac-chip-glass">{book.mineru_parsed ? 'MinerU 已解析' : '待解析'}</span>
                      <span className="ac-chip-glass">{book.chapters} 章节</span>
                    </div>
                  </div>
                  <div className="ac-media-body">
                    <div className="ac-media-title" title={book.title}>{book.title}</div>
                    <div className="ac-media-meta">{book.pages ? `共 ${book.pages} 页原书` : '章节课件包'}</div>
                    <div className="ac-media-actions">
                      <Button size="small" type="primary" href="/eduslide">进入教材工坊</Button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <Empty description="暂无教材拆章项目">
              <Button type="primary" href="/eduslide">前往导入 PDF 教材</Button>
            </Empty>
          )}
        </div>
      )}

      {activeTab === 'videos' && (
        <div className="ac-section-card">
          <div className="ac-section-head">
            <h2 className="ac-section-title">我的讲解视频（数字人演播室）</h2>
            <a className="ac-btn-ai" href="/digital-human"><VideoCameraOutlined aria-hidden />制作新讲解视频</a>
          </div>
          {unified?.video_jobs.length ? (
            <div className="ac-works-grid">
              {unified.video_jobs.map(job => {
                const running = job.status === 'queued' || job.status === 'running';
                const pct = job.total > 0 ? Math.round((job.finished / job.total) * 100) : 0;
                return (
                  <article key={job.id} className="ac-media-card">
                    <div className="ac-media-thumb" style={{ background: 'linear-gradient(135deg, #1e3a8a, #6d28d9)' }}>
                      <PlayCircleOutlined style={{ fontSize: 38, color: 'rgba(255,255,255,0.9)' }} />
                      <div className="ac-media-badges">
                        <span className="ac-chip-glass">{job.finished}/{job.total} 页</span>
                        <Tag color={job.status === 'completed' ? 'success' : running ? 'processing' : 'error'} style={{ margin: 0 }}>
                          {job.status === 'completed' ? '已完成' : running ? '合成中' : job.status === 'partial' ? '部分完成' : '未完成'}
                        </Tag>
                      </div>
                      {running && (
                        <div className="ac-stream-bar">
                          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                            <span>正在合成 1080p 视频…</span>
                            <span>{pct}%</span>
                          </div>
                          <div className="ac-stream-track">
                            <div className="ac-stream-fill" style={{ width: `${Math.max(15, pct)}%` }} />
                          </div>
                        </div>
                      )}
                    </div>
                    <div className="ac-media-body">
                      <div className="ac-media-title" title={job.title}>{job.title}</div>
                      <div className="ac-media-actions">
                        <Button size="small" type="primary" href="/digital-human">管理任务</Button>
                        {job.video_url && (
                          <>
                            <Button size="small" icon={<DownloadOutlined />} href={`${job.video_url}?download=1`}>下载 MP4</Button>
                            <Button size="small" href={`/distribution?kind=video&id=${encodeURIComponent(job.id)}`}>水印外链</Button>
                          </>
                        )}
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          ) : (
            <Empty description="暂无讲解视频任务">
              <Button type="primary" href="/digital-human">制作第一部数字人视频</Button>
            </Empty>
          )}
        </div>
      )}

      {renameDialog}
    </div>
  );
}
