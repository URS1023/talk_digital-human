import { Result } from 'antd';
import { ArrowRightOutlined, ApiOutlined, CreditCardOutlined, KeyOutlined, MailOutlined,
  NotificationOutlined, RobotOutlined, SettingOutlined, TeamOutlined } from '@ant-design/icons';
import type { ApiData } from '../api';
import './dashboard.css';

const tools = [
  { path: '/admin/users', title: '用户管理', note: '管理账号、角色和访问权限', icon: TeamOutlined },
  { path: '/admin/credits', title: '积分管理', note: '查看积分流水和兑换码', icon: CreditCardOutlined },
  { path: '/admin/community', title: '运营设置', note: '公告、邀请和社区活动', icon: NotificationOutlined },
  { path: '/admin/ai-providers', title: 'AI 提供商', note: '维护可供选择的模型服务', icon: ApiOutlined },
  { path: '/admin/model-center', title: '数字人模型中心', note: '检查口型和语音服务状态', icon: RobotOutlined },
  { path: '/ai-config', title: '系统配置', note: '管理生成参数和服务设置', icon: SettingOutlined },
  { path: '/admin/oauth', title: '第三方登录', note: '管理登录方式和回调地址', icon: KeyOutlined },
  { path: '/admin/smtp', title: '邮件服务', note: '管理邮件发送与测试', icon: MailOutlined },
];

export default function AdminDirectory({ data }: { data: ApiData }) {
  if (!data.user?.is_admin) return <Result status="403" title="需要管理员权限" />;
  return <div className="cw-hub">
    <h1>管理后台</h1>
    <nav className="cw-destinations" aria-label="管理工具">
      {tools.filter(tool => data.creditsEnabled || tool.path !== '/admin/credits').map(({ path, title, note, icon: Icon }) =>
        <a key={path} href={path}>
          <span className="cw-destination-icon"><Icon aria-hidden /></span>
          <div><strong>{title}</strong><span>{note}</span></div>
          <ArrowRightOutlined aria-hidden />
        </a>)}
    </nav>
  </div>;
}
