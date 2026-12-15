import { createContext, memo, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { App, Button, Drawer, Dropdown, Input, Space, Tooltip } from 'antd';
import {
  ArrowLeftOutlined,
  BellOutlined,
  DownOutlined,
  HeartOutlined,
  LogoutOutlined,
  MenuFoldOutlined,
  MenuOutlined,
  MenuUnfoldOutlined,
  SearchOutlined,
  SettingOutlined,
  UpOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { AppearanceToggle } from './components/appearance';
import WorkspaceAvailability from './components/workspace-availability';
import { BrandSymbol } from './components/brand-symbol';
import { YUNZHI_ICONS, YunzhiIcon } from './components/yunzhi-assets';
import { version } from '../package.json';
import { modalFocus } from './components/modal-focus';
import { NotificationDrawer, SiteAnnouncement } from './components/shell-feedback';
import type { ApiData } from './api';
import './components/account-menu.css';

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
  match?: (pathname: string, page: string) => boolean;
};

// Standalone full-screen creation & studio pages: NO portal sidebar, NO right dock.
const STANDALONE_PAGES = new Set([
  'create-project',
  'template-selection',
  'eduslide',
  'textbook-jobs',
  'banana-slides',
  'video-studio',
  'project-detail',
  'todo',
  'research',
  'image-generation',
]);

// Full-viewport legacy editors & generators.
const FULLSCREEN_EDITOR_PAGES = new Set(['slides-editor', 'generator-workspace']);

// Pending navigation updates only the progress line and main accessibility state.
export const Shell = memo(function Shell({ data, children }: { data: ShellData; children: ReactNode }) {
  const authPage = data.page === 'auth';
  const home = data.page === 'home';
  const fullScreen = FULLSCREEN_EDITOR_PAGES.has(data.page);
  const scopedProjectTool =
    (data.page === 'project-sources' || data.page === 'exports') &&
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).has('project');
  const standalone = STANDALONE_PAGES.has(data.page) || scopedProjectTool;
  const showSidebar = !authPage && !home && !fullScreen && !standalone;
  const brandHref = data.page === 'dashboard' ? '/home' : '/dashboard';

  const [menuOpen, setMenuOpen] = useState(false);
  const [dockCollapsed, setDockCollapsed] = useState(false);
  const [collapsed, setCollapsed] = useState(() => {
    try {
      const saved = localStorage.getItem('landppt:sidebar-collapsed');
      if (saved !== null) return saved === '1';
    } catch { /* Use viewport default. */ }
    return window.matchMedia('(min-width: 1024px) and (max-width: 1279px)').matches;
  });
  const [search, setSearch] = useState('');
  const menuTrigger = useRef<HTMLButtonElement>(null);
  const accountButton = useRef<HTMLButtonElement>(null);
  const [accountOpen, setAccountOpen] = useState(false);
  const { modal, message } = App.useApp();
  const [notice, setNotice] = useState<ApiData>();
  const [sponsorsEnabled, setSponsorsEnabled] = useState(false);
  const [notifications, setNotifications] = useState<ApiData>({});
  const [notificationOpen, setNotificationOpen] = useState(false);
  const center = useRef<any>(null);

  useEffect(() => {
    try { localStorage.setItem('landppt:sidebar-collapsed', collapsed ? '1' : '0'); } catch { /* ignore */ }
  }, [collapsed]);

  useEffect(() => { setMenuOpen(false); }, [data.page]);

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
    if (data.user && !fullScreen) {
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
  }, [data.user?.username, fullScreen]);

  const logout = () => modal.confirm({
    title: '退出登录',
    content: '确定要退出登录吗？',
    okText: '退出',
    cancelText: '取消',
    modalRender: modalFocus,
    onOk: () => { location.href = '/auth/logout'; },
  });

  // Promoted 1-level Portal Navigation with custom transparent vector-glass icons
  const primaryLinks: NavEntry[] = [
    { label: '创作空间', href: '/dashboard', icon: <YunzhiIcon src={YUNZHI_ICONS.navWorkspace} size={22} /> },
    { label: 'AI 创作', href: '/create', icon: <YunzhiIcon src={YUNZHI_ICONS.navCreate} size={22} />, badge: { text: 'NEW', tone: 'new' } },
    { label: '视频制作', href: '/video-studio', icon: <YunzhiIcon src={YUNZHI_ICONS.navVideo} size={22} /> },
    { label: '数字人形象', href: '/avatars', icon: <YunzhiIcon src={YUNZHI_ICONS.navAvatars} size={22} /> },
    { label: '音色工坊', href: '/voices', icon: <YunzhiIcon src={YUNZHI_ICONS.navVoices} size={22} /> },
    {
      label: '模板广场',
      href: '/global-master-templates',
      icon: <YunzhiIcon src={YUNZHI_ICONS.navTemplates} size={22} />,
      match: (_p, pg) => pg === 'templates' || pg === 'template-packages',
    },
  ];

  const assetLinks: NavEntry[] = [
    {
      label: '我的课件',
      href: '/projects',
      icon: <YunzhiIcon src={YUNZHI_ICONS.navDecks} size={22} />,
      match: (pathname, pg) =>
        pathname === '/projects' ||
        pathname.startsWith('/projects/') ||
        ['library-courseware', 'library-images', 'library-imports', 'library-lessons', 'library-favorites', 'library-all'].includes(pg),
    },
    {
      label: '我的视频',
      href: '/library/videos',
      icon: <YunzhiIcon src={YUNZHI_ICONS.navVideos} size={22} />,
      match: (_p, pg) => pg === 'library-videos',
    },
    {
      label: '我的定制',
      href: '/my-customizations',
      icon: <YunzhiIcon src={YUNZHI_ICONS.navCustom} size={22} />,
      match: (_p, pg) => pg === 'my-customizations',
    },
    {
      label: '教材与资料',
      href: '/library/textbooks',
      icon: <YunzhiIcon src={YUNZHI_ICONS.navTextbooks} size={22} />,
      match: (_p, pg) => ['library-textbooks', 'image-gallery', 'project-sources', 'exports', 'resources'].includes(pg),
    },
    {
      label: '发布与分享',
      href: '/distribution',
      icon: <YunzhiIcon src={YUNZHI_ICONS.navShare} size={22} />,
      badge: { text: '双链', tone: 'indigo' },
      match: (_p, pg) => pg === 'distribution',
    },
  ];

  const isCurrent = (item: NavEntry) => {
    if (item.match) return item.match(location.pathname, data.page);
    return location.pathname === item.href;
  };

  const renderLinkItem = (item: NavEntry) => (
    <Tooltip key={item.href} title={collapsed && !menuOpen ? item.label : undefined} placement="right">
      <a href={item.href} aria-label={item.label} aria-current={isCurrent(item) ? 'page' : undefined}>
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
    <form className="sidebar-search" action="/library/all" role="search">
      <Input
        aria-label="搜索项目"
        name="search"
        placeholder="搜索课件或视频…"
        prefix={<SearchOutlined aria-hidden />}
        value={search}
        onChange={event => setSearch(event.target.value)}
      />
      <button className="sr-only" type="submit">搜索</button>
    </form>
  );

  const profileLink = (href: string, text: string) => (
    <a href={href} aria-current={window.location.pathname === href ? 'page' : undefined}>{text}</a>
  );
  const account = data.user ? [
    { key: 'profile', label: profileLink('/auth/profile', '个人资料'), icon: <UserOutlined aria-hidden /> },
    { key: 'preferences', label: profileLink('/ai-config', data.user.is_admin ? '系统配置' : '个人设置'), icon: <SettingOutlined aria-hidden /> },
    ...(data.user.is_admin ? [{ key: 'models', label: profileLink('/admin/model-center', '模型中心') }] : []),
    ...(sponsorsEnabled || data.user.is_admin ? [{ key: 'sponsors', label: profileLink('/sponsors', sponsorsEnabled ? '赞助感谢' : '赞助预览') }] : []),
    ...(data.creditsEnabled ? [{ key: 'credits', label: profileLink('/credits', '我的积分') }] : []),
    ...(data.user.is_admin ? [{ key: 'admin', label: profileLink('/admin', '管理后台'), icon: <SettingOutlined aria-hidden /> }] : []),
    { key: 'logout', label: '退出登录', icon: <LogoutOutlined aria-hidden />, onClick: logout },
  ] : [];

  const backTarget = (() => {
    if (data.page === 'template-selection') {
      const m = location.pathname.match(/^\/projects\/([^/]+)\/template-selection/);
      return m
        ? { href: `/projects/${m[1]}/todo?view=planning`, label: '返回大纲', homeHref: '/dashboard' }
        : { href: '/projects', label: '我的课件', homeHref: '/dashboard' };
    }
    if (data.page === 'video-studio') return { href: '/library/videos', label: '我的视频', homeHref: '/dashboard' };
    if (data.page === 'eduslide' || data.page === 'textbook-jobs') return { href: '/library/textbooks', label: '教材与资料', homeHref: '/dashboard' };
    if (data.page === 'banana-slides') return { href: '/projects', label: '我的课件', homeHref: '/dashboard' };
    if (data.page === 'project-detail' || data.page === 'todo') return { href: '/projects', label: '我的课件', homeHref: '/dashboard' };
    return { href: '/dashboard', label: '创作空间', homeHref: '' };
  })();

  const shellClasses = [
    'app-shell',
    home ? 'home-shell cw-standalone' : '',
    authPage ? 'auth-shell cw-standalone' : '',
    standalone ? 'cw-standalone' : '',
    fullScreen ? 'workspace-shell cw-standalone' : '',
    showSidebar && collapsed ? 'sidebar-collapsed' : '',
  ].filter(Boolean).join(' ');

  return (
    <div className={shellClasses}>
      <a className="skip-link" href="#appMain">跳到主内容</a>

      {showSidebar && (
        <aside className="app-sidebar" aria-label="应用侧栏">
          <div className="sidebar-brand-row">
            <a className="app-brand" href={brandHref} aria-label="云智课件">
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
            <Tooltip title="搜索作品" placement="right">
              <Button type="text" aria-label="搜索项目" href="/library/all" icon={<SearchOutlined aria-hidden />} />
            </Tooltip>
          ) : searchForm}
          {navigation}
          <div className="sidebar-bottom">
            {data.creditsEnabled && (
              <a className="sidebar-credits" href="/credits" aria-current={location.pathname === '/credits' ? 'page' : undefined}>
                <YunzhiIcon src={YUNZHI_ICONS.navCredits} size={20} />
                <span className="app-nav-label">我的积分</span>
              </a>
            )}
            {data.user?.is_admin && (
              <a href="/ai-config" aria-label="系统配置" aria-current={location.pathname === '/ai-config' ? 'page' : undefined}>
                <YunzhiIcon src={YUNZHI_ICONS.navSettings} size={20} />
                <span className="app-nav-label">系统配置</span>
              </a>
            )}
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
        {!fullScreen && (
          <header className="app-header">
            {showSidebar ? (
              <>
                <Button
                  ref={menuTrigger}
                  className="mobile-menu"
                  type="text"
                  aria-label="菜单"
                  aria-expanded={menuOpen}
                  icon={<MenuOutlined aria-hidden />}
                  onClick={() => setMenuOpen(true)}
                />
                <a className="app-brand mobile-brand" href={brandHref}>云智课件</a>
              </>
            ) : home || authPage ? (
              <a className="app-brand cw-brand" href={data.user ? '/dashboard' : '/home'}>
                <BrandSymbol /> 云智课件
              </a>
            ) : (
              <nav className="cw-back" aria-label="返回作品空间">
                <a href={backTarget.href}><ArrowLeftOutlined aria-hidden />{backTarget.label}</a>
                {backTarget.homeHref && backTarget.href !== backTarget.homeHref && (
                  <a href={backTarget.homeHref} className="subtle">创作空间</a>
                )}
              </nav>
            )}

            {authPage ? (
              <Space size={8} className="app-account">
                <AppearanceToggle />
                <Button href="/home">返回首页</Button>
              </Space>
            ) : (
              <Space size={10} className="app-account">
                {showSidebar && data.user && (
                  <div className="ac-header-pills">
                    <WorkspaceAvailability admin={!!data.user.is_admin} />
                    <a className="ac-pill-ai-create" href="/create">
                      <YunzhiIcon src={YUNZHI_ICONS.actAiMagic} size={18} />
                      <span>AI 创作</span>
                    </a>
                  </div>
                )}
                <AppearanceToggle className="app-appearance" />
                {showSidebar && data.user?.is_admin && (
                  <Tooltip title="系统配置" trigger={['hover', 'focus']}>
                    <Button className="app-settings" type="text" href="/ai-config" aria-label="系统配置" icon={<SettingOutlined aria-hidden />} />
                  </Tooltip>
                )}
                {data.user ? (
                  <>
                    <Button type="text" id="navNotificationBell" aria-label="通知" icon={<BellOutlined aria-hidden />}>
                      <span id="navNotificationBadge" hidden>0</span>
                    </Button>
                    <Dropdown
                      classNames={{ root: 'app-account-menu' }}
                      menu={{ items: account }}
                      trigger={['click']}
                      open={accountOpen}
                      onOpenChange={setAccountOpen}
                      autoFocus
                      placement="bottomRight"
                      popupRender={menu => (
                        <div
                          onKeyDownCapture={event => {
                            if (event.key === 'Escape') {
                              setAccountOpen(false);
                              queueMicrotask(() => accountButton.current?.focus());
                            }
                          }}
                        >
                          {menu}
                        </div>
                      )}
                    >
                      <Button
                        ref={accountButton}
                        type="text"
                        icon={<UserOutlined aria-hidden />}
                        aria-label="账户菜单"
                        aria-haspopup="menu"
                        aria-expanded={accountOpen}
                      >
                        <span className="account-name">{data.user.username}</span>
                      </Button>
                    </Dropdown>
                  </>
                ) : (
                  <div className="cw-guest-actions">
                    <Button type="text" href="/auth/login">登录</Button>
                    <Button href="/auth/login?tab=register">注册</Button>
                  </div>
                )}
              </Space>
            )}
          </header>
        )}

        <NavigationProgress />

        {showSidebar && (
          <Drawer
            title="云智课件 · 导航"
            open={menuOpen}
            onClose={() => setMenuOpen(false)}
            afterOpenChange={open => { if (!open) menuTrigger.current?.focus(); }}
            size={280}
          >
            {searchForm}
            {navigation}
            <nav aria-label="辅助导航" className="app-nav account-nav">
              <a href="/home">产品首页</a>
              {data.user && <a href="/ai-config">{data.user.is_admin ? '系统配置' : '个人设置'}</a>}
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
        )}

        {(showSidebar || home) && <SiteAnnouncement notice={notice} />}
        <NotificationDrawer open={notificationOpen} state={notifications} center={center.current} />

        <ShellMain className={`app-main${authPage ? ' auth-main' : ''}${home ? ' home-main' : ''}`}>
          {children}
        </ShellMain>

        {home && (
          <footer className="app-footer">
            <span>云智课件 · v{version}</span>
            <a href="/home">产品首页</a>
            <a href="/dashboard">进入创作空间</a>
            {(sponsorsEnabled || data.user?.is_admin) && (
              <a id="footerSponsorLink" className="app-footer-sponsor" href="/sponsors">
                <HeartOutlined aria-hidden />
                {sponsorsEnabled ? '赞助感谢' : '赞助预览'}
              </a>
            )}
          </footer>
        )}
      </div>

      {showSidebar && (
        <aside className={`ac-service-dock${dockCollapsed ? ' is-collapsed' : ''}`} aria-label="快捷工具坞">
          <div className="ac-service-dock__list">
            <a className="ac-service-dock__item is-active" href="/create">
              <YunzhiIcon src={YUNZHI_ICONS.navCreate} size={22} />
              <span>创作</span>
            </a>
            <a className="ac-service-dock__item" href="/create/image2k">
              <YunzhiIcon src={YUNZHI_ICONS.mod2kRedraw} size={22} />
              <span>2K图</span>
            </a>
            <a className="ac-service-dock__item" href="/video-studio">
              <YunzhiIcon src={YUNZHI_ICONS.navVideo} size={22} />
              <span>制片</span>
            </a>
            <a className="ac-service-dock__item" href="/distribution">
              <YunzhiIcon src={YUNZHI_ICONS.navShare} size={22} />
              <span>发布</span>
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
