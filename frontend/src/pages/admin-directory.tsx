import { Alert, Badge, Button, Result, Space } from 'antd';
import { ArrowRightOutlined, ReloadOutlined } from '@ant-design/icons';
import type { ApiData } from '../api';
import { AdminOperations, ResourceState, useAdminResource } from './admin-operations';
import AdminAssets from './admin-assets';

const nodes = [
  ['app', '主应用', '本地服务与数据库'], ['renderer', 'PPTX 渲染', '渲染工作进程心跳'],
  ['mineru', 'MinerU', '教材解析服务'], ['avatar', '数字人算力节点', '口型与声音推理'],
];
const statuses: Record<string, string> = {
  online: '在线', offline: '离线', unconfigured: '未配置', unverified: '未收到心跳',
};
const metrics = [['pending', '排队中'], ['running', '运行中'], ['completed', '已完成'], ['unhandled', '待处理失败']];

function Overview() {
  const state = useAdminResource('/admin/api/operations/health', 30000);
  const data = state.data;
  return <div className="lp-admin-stack">
    <div className="page-heading"><div><h1>系统总览</h1><p>服务连通性与任务队列每 30 秒更新。</p></div>
      <Button icon={<ReloadOutlined />} loading={state.loading} onClick={state.reload}>刷新状态</Button>
    </div>
    <ResourceState state={state} />
    {data && <>
      <section className="lp-admin-grid" aria-label="系统健康">
        {nodes.map(([id, title, description]) => <article className="lp-admin-stat" key={id}>
          <h3>{title}</h3>
          <Badge status={data.nodes[id] === 'online' ? 'success' : data.nodes[id] === 'offline' ? 'error' : 'warning'}
            text={statuses[data.nodes[id]] || '状态未知'} />
          <p>{description}</p>
        </article>)}
      </section>
      {(data.nodes.avatar !== 'online' || data.nodes.mineru !== 'online') &&
        <Alert type="info" showIcon title="算力节点离线，不影响本地管理"
          description="可继续管理账号、模板、数字人和音色。需要远端服务的解析或合成任务请在相应节点恢复后执行。" />}
      <div className="page-heading"><div><h2>后台任务队列</h2><p>{data.mode === 'queue' ? '独立队列执行' : '应用内执行'} · 统计已持久化的后台任务</p></div>
        <Button href="/admin/operations" icon={<ArrowRightOutlined />}>查看运维日志</Button>
      </div>
      <section className="lp-admin-grid" aria-label="后台任务队列">
        {metrics.map(([key, title]) => <article key={key} className="lp-admin-stat"><h3>{title}</h3><strong>{data.queue[key] || 0}</strong></article>)}
      </section>
    </>}
    <section className="lp-admin-stat">
      <h3>全局模型与系统配置</h3>
      <p>系统配置统一管理角色模型路由、GPT-Image 生图接口、自动排版修复、并发和超时。保存后对全站用户生效。</p>
      <Space wrap style={{ marginTop: 16 }}>
        <Button type="primary" href="/ai-config">打开系统配置</Button>
        <Button href="/admin/ai-providers">维护提供商目录</Button>
        <Button href="/admin/model-center">查看数字人模型</Button>
      </Space>
    </section>
  </div>;
}

export default function AdminDirectory({ data }: { data: ApiData }) {
  if (!data.user?.is_admin) return <Result status="403" title="需要管理员权限" />;
  if (location.pathname === '/admin/assets') return <AdminAssets />;
  if (location.pathname === '/admin/operations') return <AdminOperations />;
  return <Overview />;
}
