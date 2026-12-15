import { createContext, memo, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { App, Button, Dropdown, Space, Tooltip } from 'antd';
import {
  BellOutlined,
  ArrowLeftOutlined,
  UserOutlined, SettingOutlined, LogoutOutlined, GithubOutlined, MailOutlined, HeartOutlined,
} from '@ant-design/icons';
import { AppearanceToggle } from './components/appearance';
import { BrandSymbol } from './components/brand-symbol';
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

export const Shell = memo(function Shell({ data, children }: { data: ShellData; children: ReactNode }) {
  const authPage = data.page === 'auth';
  const home = data.page === 'home';
  const dashboard = data.page === 'dashboard';
  const adminTool = !!data.user?.is_admin &&
    ((data.page.startsWith('admin-') && data.page !== 'admin-directory') || data.page === 'model-center');
  const parent = adminTool ? { href: '/admin', label: '返回管理后台' }
    : data.user ? { href: '/dashboard', label: '创作空间' } : { href: '/home', label: '返回首页' };
  const fullScreen = ['slides-editor', 'generator-workspace'].includes(data.page);
  const { modal, message } = App.useApp();
  const [notice, setNotice] = useState<ApiData>();
  const [sponsorsEnabled, setSponsorsEnabled] = useState(false);
  const [notifications, setNotifications] = useState<ApiData>({});
  const [notificationOpen, setNotificationOpen] = useState(false);
  const center = useRef<any>(null);
  const accountButton = useRef<HTMLButtonElement>(null);
  const [accountOpen, setAccountOpen] = useState(false);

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

  const profileLink = (href: string, text: string) => <a href={href}
    aria-current={window.location.pathname === href ? 'page' : undefined}>{text}</a>;
  const account = data.user ? [
    { key: 'profile', label: profileLink('/auth/profile', '个人资料'), icon: <UserOutlined aria-hidden /> },
    { key: 'preferences', label: profileLink('/ai-config', data.user.is_admin ? '系统配置' : '个人设置'), icon: <SettingOutlined aria-hidden /> },
    ...(data.user.is_admin ? [{ key: 'models', label: profileLink('/admin/model-center', '模型中心') }] : []),
    ...(sponsorsEnabled || data.user.is_admin ? [{ key: 'sponsors', label: profileLink('/sponsors', sponsorsEnabled ? '赞助感谢' : '赞助预览') }] : []),
    ...(data.creditsEnabled ? [{ key: 'credits', label: profileLink('/credits', '我的积分') }] : []),
    ...(data.user.is_admin ? [{ key: 'admin', label: profileLink('/admin', '管理后台'), icon: <SettingOutlined aria-hidden /> }] : []),
    { key: 'logout', label: '退出登录', icon: <LogoutOutlined aria-hidden />, onClick: logout },
  ] : [];

  return (
    <div className={`app-shell cw-standalone${home ? ' home-shell' : ''}${authPage ? ' auth-shell' : ''}${fullScreen ? ' workspace-shell' : ''}`}>
      <a className="skip-link" href="#appMain">跳到主内容</a>
      <div className="app-body">
        {!fullScreen && <header className="app-header">
          {dashboard || home || authPage
            ? <a className="app-brand cw-brand" href={dashboard ? '/home' : data.user ? '/dashboard' : '/home'}><BrandSymbol /> 云智课件</a>
            : <div className="cw-back"><a href={parent.href}><ArrowLeftOutlined aria-hidden />{parent.label}</a></div>}
          {authPage ? (
            <Space size={8} className="app-account">
              <AppearanceToggle />
              <Button href="/home">返回首页</Button>
            </Space>
          ) : (
            <Space size={10} className="app-account">
              <AppearanceToggle className="app-appearance" />
              {data.user ? (
                <>
                  <Button type="text" id="navNotificationBell" aria-label="通知" icon={<BellOutlined aria-hidden />}>
                    <span id="navNotificationBadge" hidden>0</span>
                  </Button>
                  <Dropdown classNames={{ root: 'app-account-menu' }} menu={{ items: account }} trigger={['click']}
                    open={accountOpen} onOpenChange={setAccountOpen} autoFocus placement="bottomRight"
                    popupRender={menu => <div onKeyDownCapture={event => {
                      if (event.key === 'Escape') {
                        setAccountOpen(false);
                        queueMicrotask(() => accountButton.current?.focus());
                      }
                    }}>{menu}</div>}>
                    <Button ref={accountButton} type="text" icon={<UserOutlined aria-hidden />}
                      aria-label="账户菜单" aria-haspopup="menu" aria-expanded={accountOpen}>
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
        </header>}
        <NavigationProgress />
        {(dashboard || home) && <SiteAnnouncement notice={notice} />}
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

    </div>
  );
});
