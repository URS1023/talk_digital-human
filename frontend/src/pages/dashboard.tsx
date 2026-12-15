import { useEffect, useState } from 'react';
import { App, Button, Card, Empty, Flex, Progress, Tag } from 'antd';
import { ArrowRightOutlined, FileAddOutlined, FolderOpenOutlined, VideoCameraOutlined, SendOutlined, TeamOutlined, AppstoreOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { progressPercent } from '../progress';
import { projectDestination, ProjectCover, ProjectStatus, useProjectActions, type Project } from '../components/projects';
import WorkspaceAvailability from '../components/workspace-availability';
import './dashboard.css';

const destinations = [
  { title: '新建课件', note: '从主题、文档、教材或 PPTX 开始', path: '/create', icon: FileAddOutlined },
  { title: '作品库', note: '按来源整理课件、教材与视频', path: '/projects', icon: FolderOpenOutlined },
  { title: '视频制作', note: '选页、配音与合成讲解视频', path: '/video-studio', icon: VideoCameraOutlined },
  { title: '发布与分享', note: '核对版本，管理课件和视频链接', path: '/distribution', icon: SendOutlined },
  { title: '数字人与声音', note: '浏览形象、试听音色与管理定制', path: '/presenters', icon: TeamOutlined },
  { title: '设计与资料', note: '模板、图库、项目资料与导出文件', path: '/resources', icon: AppstoreOutlined },
];

type RecentWork = Project & { href?: string; kind?: string; source_kind?: string };

export default function Dashboard({ data }: { data: ApiData }) {
  const [projects, setProjects] = useState<RecentWork[]>(data.projects || []);
  const [stats, setStats] = useState<number[]>(data.stats || []);
  const [libraryRevision, setLibraryRevision] = useState(0);
  const { message } = App.useApp();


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

  async function refreshProjects(id: string, flags: Pick<Project, 'is_favorite' | 'is_pinned'>) {
    setProjects(previous => previous.map(project => project.project_id === id ? { ...project, ...flags } : project));
    setLibraryRevision(n => n + 1);
  }

  const { actions, renameDialog } = useProjectActions(
    (id, title) => setProjects(previous => previous.map(project => project.project_id === id ? { ...project, title } : project)),
    refreshProjects,
  );

  return <div id="dashboardRoot" className="cw-dashboard">
    <div className="cw-welcome"><div><h1>创作空间</h1><span className="subtle">选择要做的事，或继续最近的作品。</span></div>
      <WorkspaceAvailability admin={!!data.user?.is_admin} />
    </div>
    <nav className="cw-destinations" aria-label="创作工具">
      {destinations.map(({ title, path, note, icon: Icon }) => <a key={path} href={path}>
        <span className="cw-destination-icon"><Icon aria-hidden /></span>
        <div><strong>{title}</strong><span>{note}</span></div>
        <ArrowRightOutlined aria-hidden />
      </a>)}
    </nav>
    {!!data.todos?.length && <section aria-label="进行中的任务" className="cw-progress-list">
      {data.todos.map((todo: ApiData) => <a key={todo.id} href={'/projects/' + encodeURIComponent(todo.id) + '/todo'}>
        <b>{todo.title}</b><span>{todo.stage}</span><Progress percent={progressPercent(todo.progress)} /></a>)}
    </section>}
    <section aria-labelledby="recentTitle">
      <div className="cw-welcome"><h2 id="recentTitle">{projects.some(row => row.is_pinned) ? '置顶与最近作品' : '最近作品'}</h2>
        <Button className="dashboard-stat" type="text" href="/library/all">查看全部 {stats[0] || 0} 件 <ArrowRightOutlined /></Button>
      </div>
      <div className="cw-recent">
        {projects.slice(0, 4).map(project => {
          const regular = !project.kind || project.kind === 'landppt';
          const href = regular ? projectDestination(project) : project.href;
          return <article className="dashboard-project-item" key={(project.kind || 'landppt') + project.project_id}>
            <Card size="small" cover={<a className="project-cover-link" href={href} aria-label={'打开项目 ' + project.title}><ProjectCover project={project} /></a>}>
              <a href={href} className="project-title" title={project.title}>{project.title}</a>
              <Flex align="center" justify="space-between" gap={6}>
                {['failed', 'interrupted', 'cancelled'].includes(project.status) ? <Tag color="warning">{project.status === 'cancelled' ? '已取消' : '待重试'}</Tag> : <ProjectStatus project={project} />}
                {regular ? actions(project) : <span className="subtle">{project.kind === 'video' ? '讲解视频' : project.kind === 'textbook' ? '教材' : '2K 图像'}</span>}
              </Flex>
            </Card>
          </article>;
        })}
      </div>
      {!projects.length && <Empty description="还没有作品"><Button href="/create">创建第一份课件</Button></Empty>}
    </section>
    {renameDialog}
  </div>;
}
