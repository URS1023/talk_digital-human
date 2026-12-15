import { useContext, type MouseEvent, type ReactNode } from 'react';
import { navigatePage, sectionPaths } from '../navigation';
import { NavigationPending } from '../shell';
import { Button, Result, Select } from 'antd';
import {
  ApiOutlined, AppstoreOutlined, ArrowLeftOutlined, AuditOutlined, CreditCardOutlined,
  DashboardOutlined, KeyOutlined, MailOutlined, NotificationOutlined, RobotOutlined,
  SafetyCertificateOutlined, SettingOutlined, TeamOutlined,
} from '@ant-design/icons';
import type { ApiData } from '../api';
import { AppearanceToggle } from '../components/appearance';
import './admin-shell.css';

const sections = [
  { group: '运行状态', items: [
    { href: '/admin', title: '系统总览', icon: DashboardOutlined },
    { href: '/admin/operations', title: '运维日志', icon: AuditOutlined },
  ] },
  { group: '模型与资产', items: [
    { href: '/ai-config', title: '系统配置', icon: SettingOutlined },
    { href: '/admin/ai-providers', title: 'AI 提供商', icon: ApiOutlined },
    { href: '/admin/model-center', title: '数字人模型中心', icon: RobotOutlined },
    { href: '/admin/assets', title: '公共资产与模板', icon: AppstoreOutlined },
  ] },
  { group: '账户与运营', items: [
    { href: '/admin/users', title: '用户管理', icon: TeamOutlined },
    { href: '/admin/credits', title: '积分管理', icon: CreditCardOutlined },
    { href: '/admin/community', title: '运营设置', icon: NotificationOutlined },
  ] },
  { group: '安全与通知', items: [
    { href: '/admin/oauth', title: '第三方登录', icon: KeyOutlined },
    { href: '/admin/smtp', title: '邮件服务', icon: MailOutlined },
  ] },
];

export function isAdminPage(page: string) {
  return page.startsWith('admin-') || page === 'settings' || page === 'model-center';
}

function openAdminLink(event: MouseEvent<HTMLDivElement>) {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[href]') : null;
  if (!link || link.target || link.hasAttribute('download') || link.origin !== location.origin) return;
  if (!Object.hasOwn(sectionPaths, link.pathname) || document.querySelector('[data-unsaved="true"]')) return;
  event.preventDefault();
  if (link.href !== location.href) navigatePage(link.href);
}

export function AdminShell({ data, children }: { data: ApiData; children: ReactNode }) {
  const pending = useContext(NavigationPending);
  if (!data.user?.is_admin) return <Result status="403" title="需要管理员权限" extra={<Button href="/dashboard">返回创作空间</Button>} />;
  const nav = sections.map(section => ({
    ...section, items: section.items.filter(item => data.creditsEnabled || item.href !== '/admin/credits'),
  }));
  const path = location.pathname.replace(/\/$/, '');
  return <div className="lp-admin" onClick={openAdminLink}>
    <header className="lp-admin-header">
      <a href="/admin" className="lp-admin-brand"><SafetyCertificateOutlined aria-hidden />管理后台</a>
      <span className="lp-admin-user">{data.user.username}</span>
      <AppearanceToggle />
      <Button href="/dashboard" icon={<ArrowLeftOutlined aria-hidden />}>返回创作空间</Button>
    </header>
    <div className="lp-admin-body">
      <nav className="lp-admin-links" aria-label="管理工具">
        {nav.map(({ group, items }) => <div key={group}>
          <strong>{group}</strong>
          {items.map(({ href, title, icon: Icon }) =>
            <a href={href} key={href} aria-current={path === href ? 'page' : undefined}><Icon aria-hidden />{title}</a>)}
        </div>)}
      </nav>
      <div className="lp-admin-mobile">
        <Select aria-label="切换管理页面" virtual={false} value={path} onChange={navigatePage}
          options={nav.map(({ group, items }) => ({ label: group, options: items.map(i => ({ value: i.href, label: i.title })) }))} />
      </div>
      <main id="appMain" tabIndex={-1} aria-busy={!!pending}>{children}</main>
    </div>
  </div>;
}
