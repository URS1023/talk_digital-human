import { lazy, Suspense, Component, useLayoutEffect, useMemo, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { createRoot } from 'react-dom/client';
import { App, Result, Button } from 'antd';
import { AppearanceProvider } from './components/appearance';
import { NavigationPending, Shell, type ShellData } from './shell';
import { sectionPaths, useSectionNavigation, type SectionLoaders } from './navigation';
import { CreationDraftProvider } from './components/creation-draft';
import { EditorStartup } from './components/editor-startup';
import { AdminShell, isAdminPage } from './pages/admin-shell';
import '../../src/landppt/web/static/css/shared/design-tokens.css';
import './scrollbars.css';
import './styles.css';
import './workspace.css';
import './luminous-courseware.css';

// All three administration views use the authenticated directory template.
sectionPaths['/admin/assets'] = 'admin-directory';
sectionPaths['/admin/operations'] = 'admin-directory';

const sectionLoaders: SectionLoaders = {
  dashboard: () => import('./pages/dashboard'), settings: () => import('./pages/settings'), projects: () => import('./pages/projects'),
  'image-gallery': () => import('./pages/image-gallery'), templates: () => import('./pages/templates'),
  'banana-slides': () => import('./pages/banana-slides'),
  eduslide: () => import('./pages/eduslide'),
  'avatars': () => import('./pages/avatars'),
  'voices': () => import('./pages/voices'),
  'video-studio': () => import('./pages/video-studio'),
  'my-customizations': () => import('./pages/my-customizations'),
  'model-center': () => import('./pages/model-center'),
  resources: () => import('./pages/tool-directory'),
  presenters: () => import('./pages/tool-directory'),
  'template-packages': () => import('./pages/package-library'),
  'project-sources': () => import('./pages/project-sources'),
  exports: () => import('./pages/exports'),
  'textbook-jobs': () => import('./pages/textbook-jobs'),
  'library-all': () => import('./pages/library/all'),
  'library-courseware': () => import('./pages/library/courseware'),
  'library-images': () => import('./pages/library/images'),
  'library-imports': () => import('./pages/library/imports'),
  'library-lessons': () => import('./pages/library/lessons'),
  'library-favorites': () => import('./pages/library/favorites'),
  'library-videos': () => import('./pages/library/videos'),
  'library-textbooks': () => import('./pages/library/textbooks'),
  distribution: () => import('./pages/distribution'),
  'create-project': () => import('./pages/create-project'), home: () => import('./pages/home'),
  'project-detail': () => import('./pages/project-detail'), profile: () => import('./pages/profile'), credits: () => import('./pages/credits'),
  research: () => import('./pages/research'), 'image-generation': () => import('./pages/image-generation'), 'sponsor-thanks': () => import('./pages/sponsor-thanks'),
  'admin-directory': () => import('./pages/admin-directory'),
  'admin-settings': () => import('./pages/admin-settings'), 'admin-users': () => import('./pages/admin-users'),
  'admin-credits': () => import('./pages/admin-credits'), 'admin-community': () => import('./pages/admin-community'),
  'admin-ai-providers': () => import('./pages/admin-ai-providers'),
};
const pages = Object.fromEntries(Object.entries({
  ...sectionLoaders,
  'template-selection': sectionLoaders.templates,
  'courseware-studio': () => import('./pages/courseware-studio'),
  'image-studio': () => import('./pages/image-generation'),
  auth: () => import('./pages/auth'),
  'generator-workspace': () => import('./pages/generator-chrome'),
  presentation: () => import('./pages/presentation'),
  todo: () => import('./pages/todo'),
  'slides-editor': () => import('./pages/slides-editor'),
  error: () => import('./pages/error'),
} satisfies SectionLoaders).map(([key, loader]) => [key, lazy(loader as SectionLoaders[string])]));

class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <Result status="error" title="页面加载失败" subTitle="请刷新页面后重试。" extra={<Button onClick={() => location.reload()}>刷新页面</Button>} /> : this.props.children;
  }
}

const root = document.getElementById('antdRoot');
function AdminEntry({ page }: { page: string }) {
  const [host, setHost] = useState<Element | null>(null);
  useLayoutEffect(() => {
    setHost(document.querySelector('.app-header .app-account'));
  }, [page]);
  return host && createPortal(<Button className="lp-admin-entry" href="/admin">进入管理后台</Button>, host);
}

function LandPPT({ initial }: { initial: ShellData & Record<string, any> }) {
  const { view, pending } = useSectionNavigation(initial, sectionLoaders);
  const data = view.data as typeof initial;
  const page = useMemo(() => {
    const Page = view.Page || pages[data.page];
    const animated = !['slides-editor', 'presentation', 'courseware-studio'].includes(data.page);
    const content = Page ? <Page data={data} /> : <Result status="404" title="页面不存在" extra={<Button href="/dashboard">返回首页</Button>} />;
    return <PageBoundary key={view.key}><Suspense fallback={data.page === 'slides-editor' ? <EditorStartup /> : <div className="page-loading page-placeholder" role="status" aria-label="正在打开页面"><span /><span /><span /></div>}>
      {animated ? <div className="ac-route-stage">{content}</div> : content}
    </Suspense></PageBoundary>;
  }, [view]);
  const workspace = isAdminPage(data.page) ? <AdminShell data={data}>{page}</AdminShell>
    : ['presentation', 'courseware-studio', 'image-studio', 'image-generation'].includes(data.page) ? page
    : <Shell data={data}>{data.user?.is_admin && <AdminEntry page={data.page} />}{page}</Shell>;
  return <CreationDraftProvider key={`${data.user?.username || 'guest'}:${!!data.user?.is_admin}`}>
    <NavigationPending.Provider value={pending}>{workspace}</NavigationPending.Provider>
  </CreationDraftProvider>;
}
if (root) {
  const initial = JSON.parse(document.getElementById('antdData')!.textContent!) as ShellData & Record<string, any>;
  createRoot(root).render(<AppearanceProvider><App><LandPPT initial={initial} /></App></AppearanceProvider>);
}
