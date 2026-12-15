import { useEffect, useState } from 'react';
import { Button, Popover, Tag } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import { request } from '../api';

const tools = { renderer: 'PPTX 转换', textbook: '教材深度解析', presenter: '数字人制作', llm: '教材编写', tts: '教材批量配音' };
const labels: Record<string, string> = { online: '在线', offline: '暂不可用', configured: '已配置', unconfigured: '未启用', unverified: '未验证' };
export default function WorkspaceAvailability({ admin }: { admin: boolean }) {
  const [states, setStates] = useState<Record<string, string>>();
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setFailed(false);
    void request('/api/workspace/availability', 'GET', undefined, controller.signal).then(body => {
      if (!body.tools) throw new Error();
      if (!controller.signal.aborted) setStates(body.tools);
    }).catch(() => { if (!controller.signal.aborted) { setStates(undefined); setFailed(true); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [revision]);
  const items = Object.entries(tools);
  const unavailable = items.filter(([key]) => states?.[key] === 'offline').length;
  const optional = items.filter(([key]) => states?.[key] === 'unconfigured').length;
  const detail = <div className="cw-availability">
    {states && items.map(([key, label]) => {
      const state = states[key];
      return <div key={key}><span>{label}</span><Tag color={state === 'online' ? 'success' : state === 'offline' ? 'warning' : undefined}>{labels[state] || '未验证'}</Tag></div>;
    })}
    {failed && <span>暂时无法读取状态。</span>}
    <span className="subtle">已配置仅表示保存了服务设置。</span>
    <div><Button type="link" loading={loading} icon={<ReloadOutlined />} onClick={() => setRevision(v => v + 1)}>重新检查</Button>
      {admin && <Button type="link" href="/ai-config">系统配置</Button>}</div>
  </div>;
  return <Popover trigger="click" title="创作工具状态" content={detail} placement="bottomRight">
    <button className="ac-pill-status" type="button" aria-label="查看创作工具状态">
      {loading ? '检查工具中…' : failed ? '状态未获取' : unavailable ? unavailable + ' 项暂不可用' : optional ? optional + ' 项未启用' : '创作工具状态'}
    </button>
  </Popover>;
}
