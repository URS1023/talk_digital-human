import { createContext, memo, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { App, Button, Drawer, Dropdown, Input, Space, Tooltip } from 'antd';
import {
  BellOutlined,
  MenuOutlined,
  UserOutlined,
  SettingOutlined,
  LogoutOutlined,
  GithubOutlined,
  MailOutlined,
  HeartOutlined,
  SearchOutlined,
  HomeOutlined,
  FolderOutlined,
  PictureOutlined,
  LayoutOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  FileTextOutlined,
  ThunderboltOutlined,
  BookOutlined,
  VideoCameraOutlined,
  RocketOutlined,
  ShareAltOutlined,
  DownOutlined,
  UpOutlined,
} from '@ant-design/icons';
import { AppearanceToggle } from './components/appearance';
import { BrandSymbol } from './components/brand-symbol';
import { version } from '../package.json';
import { modalFocus } from './components/modal-focus';
import { NotificationDrawer, SiteAnnouncement } from './components/shell-feedback';
import type { ApiData } from './api';

export interface ShellData {
  page: string;
  user: { username: string; is_admin?: boolean } | null;
  creditsEnabled: boolean;
}

declare global {
  interface Window {
    NotificationCenter?: { mount(options: Record<string, unknown>): any };
  }
}

export const NavigationPending = createContext('');

function NavigationProgress() {
  const pending = useContext(NavigationPending);
  return pending ? <div className="navigation-progress" role="status" aria-label="正在打开页面" /> : null;
}

function ShellMain({ className, children }: { className: string; children: ReactNode }) {
  const pending = useContext(NavigationPending);
  return <main id="appMain" tabIndex={-1} aria-busy={!!pending} className={className}>{children}</main>;
}

type NavEntry = {
  label: string;
  href: string;
  icon: ReactNode;
  badge?: { text: string; tone: 'new' | 'hot' | 'indigo' };
};

// Pending navigation updates only the progress line and main accessibility state.
// Keep the sidebar, account menus and notification surfaces out of that render.
export const Shell = memo(function Shell({ data, children }: { data: ShellData; children: ReactNode }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [dockCollapsed, setDockCollapsed] = useState(false);
  const [collapsed, setCollapsed] = useState(() => {
    try { const saved = localStorage.getItem('landppt:sidebar-collapsed'); if (saved !== null) return saved === '1'; } catch { /* Use viewport default. */ }
    return window.matchMedia('(min-width: 1024px) and (max-width: 1279px)').matches;
  });
  const [search, setSearch] = useState('');
  const [recent, setRecent] = useState<ApiData[]>([]);
  const authPage = data.page === 'auth';
  const menuTrigger = useRef<HTMLButtonElement>(null);
  const { modal, message } = App.useApp();
  const [notice, setNotice] = useState<ApiData>();
  const [sponsorsEnabled, setSponsorsEnabled] = useState(false);
  const [notifications, setNotifications] = useState<ApiData>({});
  const [notificationOpen, setNotificationOpen] = useState(false);
  const center = useRef<any>(null);

  useEffect(() => {
    try { localStorage.setItem('landppt:sidebar-collapsed', collapsed ? '1' : '0'); } catch { /* Ignore private mode storage errors. */ }
  }, [collapsed]);

  useEffect(() => {
    if (!data.user || data.page === 'home' || data.page === 'auth') { setRecent([]); return; }
    const controller = new AbortController();
    void fetch('/api/projects?page=1&page_size=6', { credentials: 'same-origin', cache: 'no-store', signal: controller.signal })
      .then(response => response.ok ? response.json() : null)
      .then(value => { if (!controller.signal.aborted) setRecent(Array.isArray(value?.projects) ? value.projects.slice(0, 6) : []); })
      .catch(() => { /* Navigation remains usable if recent projects fail. */ });
    return () => controller.abort();
  }, [data]);

  useEffect(() => {
    let disposed = false;
    let reading: AbortController | undefined;
    async function refresh() {
      reading?.abort();
      const controller = new AbortController(); reading = controller;
      try {
        const response = await fetch('/api/community/public-settings', { credentials: 'same-origin', cache: 'no-store', signal: controller.signal });
        if (!response.ok) return;
        const settings = await response.json();
        if (!disposed && !controller.signal.aborted) {
          setNotice(settings.site_notice);
          setSponsorsEnabled(settings.sponsor_page_enabled === true);
        }
      } catch { /* Retain last known settings. */ }
    }
    const visible = () => { if (document.visibilityState === 'visible') void refresh(); };
    void refresh();
    window.addEventListener('landppt:community-settings-saved', refresh);
    document.addEventListener('visibilitychange', visible);
    return () => {
      disposed = true; reading?.abort();
      window.removeEventListener('landppt:community-settings-saved', refresh);
      document.removeEventListener('visibilitychange', visible);
    };
  }, [data]);

  useEffect(() => {
    let disposed = false;
    if (data.user) {
      center.current = window.NotificationCenter?.mount({
        bell: 'navNotificationBell',
        badge: 'navNotificationBadge',
        renderUI: (value: ApiData) => { if (!disposed) setNotifications(value); },
        onOpenChange: (open: boolean) => { if (!disposed) setNotificationOpen(open); },
        notifyUI: (type: 'error' | 'success' | 'warning', content: string) => { if (!disposed) message[type](content); },
      });
      if (center.current?.panel) {
        center.current.panel.classList.add('app-notification-host');
        center.current.panel.setAttribute('role', 'presentation');
      }
    }
    return () => { disposed = true; center.current?.dispose(); center.current = null; };
  }, [data.user?.username]);

  useEffect(() => { setMenuOpen(false); }, [data.page]);

  const primaryLinks: NavEntry[] = [
    { label: '创作空间', href: '/dashboard', icon: <HomeOutlined aria-hidden /> },
    { label: 'AI 一键创作', href: '/create', icon: <RocketOutlined aria-hidden />, badge: { text: 'NEW', tone: 'new' } },
    { label: '数字人专区', href: '/digital-human', icon: <VideoCameraOutlined aria-hidden /> },
    { label: '模板广场', href: '/global-master-templates', icon: <LayoutOutlined aria-hidden /> },
  ];

  const assetLinks: NavEntry[] = [
    { label: '我的课件', href: '/projects', icon: <FolderOutlined aria-hidden /> },
    { label: '图像 PPT', href: '/banana-slides', icon: <ThunderboltOutlined aria-hidden />, badge: { text: '2K', tone: 'indigo' } },
    { label: '教材工坊', href: '/eduslide', icon: <BookOutlined aria-hidden />, badge: { text: '热门', tone: 'hot' } },
    { label: '素材图库', href: '/image-gallery', icon: <PictureOutlined aria-hidden /> },
    { label: '水印与外链', href: '/distribution', icon: <ShareAltOutlined aria-hidden />, badge: { text: '双链', tone: 'indigo' } },
  ];

  const current = (href: string) =>
    location.pathname === href ||
    (href === '/projects' && location.pathname.startsWith('/projects/')) ||
    (href === '/create' && location.pathname === '/scenarios');

  const logout = () => modal.confirm({
    title: '退出登录',
    content: '确定要退出登录吗？',
    okText: '退出',
    cancelText: '取消',
    modalRender: modalFocus,
    onOk: () => { location.href = '/auth/logout'; },
  });

  const renderLinkItem = (item: NavEntry) => (
    <Tooltip key={item.href} title={collapsed && !menuOpen ? item.label : undefined} placement="right">
      <a href={item.href} aria-label={item.label} aria-current={current(item.href) ? 'page' : undefined}>
        {item.icon}
        <span className="app-nav-label">{item.label}</span>
        {item.badge && <span className={`ac-badge ac-badge--${item.badge.tone}`}>{item.badge.text}</span>}
      </a>
    </Tooltip>
  );

  const navigation = (
    <nav aria-label="主导航" className="app-nav">
      {primaryLinks.map(renderLinkItem)}
      <div className="ac-sidebar-group-label" aria-hidden="true">我的</div>
      {assetLinks.map(renderLinkItem)}
    </nav>
  );

  const searchForm = (
    <form className="sidebar-search" action="/projects" role="search">
      <Input
        aria-label="搜索项目"
        name="search"
        placeholder="搜索课件…"
        prefix={<SearchOutlined aria-hidden />}
        value={search}
        onChange={event => setSearch(event.target.value)}
      />
      <button className="sr-only" type="submit">搜索</button>
    </form>
  );

  const recentProjects = (
    <section className="sidebar-recent" aria-label="最近项目">
      <div className="sidebar-section-label">最近课件</div>
      {recent.length ? recent.map(project => (
        <a
          key={project.project_id}
          href={`/projects/${encodeURIComponent(project.project_id)}`}
          title={project.title}
          aria-current={location.pathname.startsWith(`/projects/${encodeURIComponent(project.project_id)}`) ? 'page' : undefined}
        >
          <FileTextOutlined aria-hidden />
          <span>{project.title || '未命名课件'}</span>
        </a>
      )) : <p className="subtle">最近作品将显示在这里</p>}
    </section>
  );

  const account = data.user ? [
    { key: 'profile', label: <a href="/auth/profile">个人资料</a>, icon: <UserOutlined aria-hidden /> },
    ...(data.creditsEnabled ? [{ key: 'credits', label: <a href="/credits">我的积分</a> }] : []),
    ...(data.user.is_admin ? [{ key: 'admin', label: <a href="/admin">管理后台</a>, icon: <SettingOutlined aria-hidden /> }] : []),
    { key: 'logout', label: '退出登录', icon: <LogoutOutlined aria-hidden />, onClick: logout },
  ] : [];

  const isEditorShell = ['slides-editor', 'generator-workspace', 'project-detail', 'todo'].includes(data.page);

  return (
    <div className={`app-shell${data.page === 'home' ? ' home-shell' : ''}${authPage ? ' auth-shell' : ''}${collapsed ? ' sidebar-collapsed' : ''}${isEditorShell ? ' workspace-shell' : ''}`}>
      <a className="skip-link" href="#appMain">跳到主内容</a>
      {!authPage && (
        <aside className="app-sidebar" aria-label="应用侧栏">
          <div className="sidebar-brand-row">
            <a className="app-brand" href="/home" aria-label="云智课件 首页">
              <BrandSymbol />
              <span className="sidebar-wordmark">云智课件</span>
            </a>
            <Button
              type="text"
              aria-label={collapsed ? '展开导航' : '收起导航'}
              aria-expanded={!collapsed}
              icon={collapsed ? <MenuUnfoldOutlined aria-hidden /> : <MenuFoldOutlined aria-hidden />}
              onClick={() => setCollapsed(value => !value)}
            />
          </div>
          {collapsed ? (
            <Tooltip title="搜索课件" placement="right">
              <Button type="text" aria-label="搜索项目" href="/projects" icon={<SearchOutlined aria-hidden />} />
            </Tooltip>
          ) : searchForm}
          {navigation}
          {data.page !== 'home' && recentProjects}
          <div className="sidebar-bottom">
            {data.creditsEnabled && (
              <a className="sidebar-credits" href="/credits" aria-current={location.pathname === '/credits' ? 'page' : undefined}>
                <span aria-hidden>◈</span>
                <span className="app-nav-label">我的积分</span>
              </a>
            )}
            <a href="/ai-config" aria-label="系统配置" aria-current={location.pathname === '/ai-config' ? 'page' : undefined}>
              <SettingOutlined aria-hidden />
              <span className="app-nav-label">引擎与配置</span>
            </a>
            {(sponsorsEnabled || data.user?.is_admin) && (
              <a id="navSponsorLink" href="/sponsors">
                <HeartOutlined aria-hidden />
                <span className="app-nav-label">{sponsorsEnabled ? '赞助感谢' : '赞助预览'}</span>
              </a>
            )}
          </div>
        </aside>
      )}
      <div className="app-body">
        <header className="app-header">
          {!authPage && (
            <Button
              ref={menuTrigger}
              className="mobile-menu"
              type="text"
              aria-label="菜单"
              aria-expanded={menuOpen}
              icon={<MenuOutlined aria-hidden />}
              onClick={() => setMenuOpen(true)}
            />
          )}
          <a className="app-brand mobile-brand" href="/home">云智课件</a>
          {authPage ? (
            <Space size={8} className="app-account">
              <AppearanceToggle />
              <Button href="/home">返回首页</Button>
            </Space>
          ) : (
            <Space size={10} className="app-account">
              {!isEditorShell && data.user && (
                <div className="ac-header-pills">
                  <a className="ac-pill-status" href="/ai-config" title="查看底层算力与模型引擎配置">
                    <span className="ac-dot-live" />
                    <span>多引擎就绪</span>
                  </a>
                  <a className="ac-pill-ai-create" href="/create">
                    <RocketOutlined aria-hidden />
                    <span>AI 创作</span>
                  </a>
                </div>
              )}
              <AppearanceToggle className="app-appearance" />
              <Tooltip title="系统配置" trigger={['hover', 'focus']}>
                <Button className="app-settings" type="text" href="/ai-config" aria-label="系统配置" icon={<SettingOutlined aria-hidden />} />
              </Tooltip>
              {data.user ? (
                <>
                  <Button type="text" id="navNotificationBell" aria-label="通知" icon={<BellOutlined aria-hidden />}>
                    <span id="navNotificationBadge" hidden>0</span>
                  </Button>
                  <Dropdown classNames={{ root: 'app-account-menu' }} menu={{ items: account }} trigger={['click']}>
                    <Button type="text" icon={<UserOutlined aria-hidden />} aria-label="账户菜单">
                      <span className="account-name">{data.user.username}</span>
                    </Button>
                  </Dropdown>
                </>
              ) : (
                <Button href="/auth/login">登录</Button>
              )}
            </Space>
          )}
        </header>
        <NavigationProgress />
        <Drawer
          title="云智课件 · 导航"
          open={menuOpen}
          onClose={() => setMenuOpen(false)}
          afterOpenChange={open => { if (!open) menuTrigger.current?.focus(); }}
          size={280}
        >
          {searchForm}
          {navigation}
          {data.page !== 'home' && recentProjects}
          <nav aria-label="辅助导航" className="app-nav account-nav">
            <a href="/dashboard">创作空间</a>
            <a href="/home">产品首页</a>
            <a href="/ai-config">系统配置</a>
            {(sponsorsEnabled || data.user?.is_admin) && (
              <a id="mobileSponsorLink" href="/sponsors">{sponsorsEnabled ? '赞助感谢' : '赞助预览'}</a>
            )}
          </nav>
          <nav aria-label="账户导航" className="app-nav account-nav">
            {data.user ? (
              <>
                <a href="/auth/profile">个人资料</a>
                {data.creditsEnabled && <a href="/credits">我的积分</a>}
                {data.user.is_admin && <a href="/admin">管理后台</a>}
                <Button type="text" onClick={logout}>退出登录</Button>
              </>
            ) : (
              <>
                <a href="/auth/login">登录</a>
                <a href="/auth/login?tab=register">注册</a>
              </>
            )}
          </nav>
        </Drawer>
        <SiteAnnouncement notice={notice} />
        <NotificationDrawer open={notificationOpen} state={notifications} center={center.current} />
        <ShellMain className={`app-main${authPage ? ' auth-main' : ''}${data.page === 'home' ? ' home-main' : ''}`}>
          {children}
        </ShellMain>
        {data.page === 'home' && (
          <footer className="app-footer">
            <span>云智课件 · v{version}</span>
            <a href="/home">产品首页</a>
            <Tooltip title="GitHub" trigger={['hover', 'focus']}>
              <a className="app-footer-icon" aria-label="GitHub" href="https://github.com/sligter/LandPPT" target="_blank" rel="noreferrer">
                <GithubOutlined aria-hidden />
              </a>
            </Tooltip>
            {(sponsorsEnabled || data.user?.is_admin) && (
              <a id="footerSponsorLink" className="app-footer-sponsor" href="/sponsors">
                <HeartOutlined aria-hidden />
                {sponsorsEnabled ? '赞助感谢' : '赞助预览'}
              </a>
            )}
            <Tooltip title="商务合作" trigger={['hover', 'focus']}>
              <a className="app-footer-icon" aria-label="商务合作" href="mailto:support@landppt.com">
                <MailOutlined aria-hidden />
              </a>
            </Tooltip>
          </footer>
        )}
      </div>

      {!authPage && !isEditorShell && data.page !== 'home' && (
        <aside className={`ac-service-dock${dockCollapsed ? ' is-collapsed' : ''}`} aria-label="快捷工具坞">
          <div className="ac-service-dock__list">
            <a className="ac-service-dock__item is-active" href="/create">
              <RocketOutlined aria-hidden />
              <span>创作</span>
            </a>
            <a className="ac-service-dock__item" href="/banana-slides">
              <ThunderboltOutlined aria-hidden />
              <span>2K图</span>
            </a>
            <a className="ac-service-dock__item" href="/digital-human">
              <VideoCameraOutlined aria-hidden />
              <span>数字人</span>
            </a>
            <a className="ac-service-dock__item" href="/ai-config">
              <SettingOutlined aria-hidden />
              <span>引擎</span>
            </a>
          </div>
          <button
            type="button"
            className="ac-service-dock__trigger"
            aria-label={dockCollapsed ? '展开快捷工具坞' : '收起快捷工具坞'}
            onClick={() => setDockCollapsed(v => !v)}
          >
            {dockCollapsed ? <UpOutlined aria-hidden /> : <DownOutlined aria-hidden />}
          </button>
        </aside>
      )}
    </div>
  );
});
