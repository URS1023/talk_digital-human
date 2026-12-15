import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Button, Empty, Space, Spin } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { formatTime } from '../forms';
import { useAdminActions } from '../components/admin-data';

export function useAdminResource(url: string, poll = 0) {
  const [data, setData] = useState<ApiData>();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const reading = useRef<AbortController | null>(null);
  const reload = useCallback(async () => {
    reading.current?.abort();
    const controller = new AbortController();
    reading.current = controller;
    setLoading(true);
    try {
      const result = await request(url, 'GET', undefined, controller.signal);
      const valid = url === '/admin/api/operations/health'
        ? [result?.nodes, result?.queue].every(value => value && typeof value === 'object' && !Array.isArray(value))
        : Array.isArray(result?.items);
      if (!valid) throw new Error('服务返回的数据不完整，请重新读取。');
      if (!controller.signal.aborted) { setData(result); setError(''); }
    } catch (err) {
      if (!controller.signal.aborted) setError((err as Error).message);
    } finally {
      if (!controller.signal.aborted) { setLoading(false); reading.current = null; }
    }
  }, [url]);
  useEffect(() => {
    setData(undefined); setError('');
    void reload();
    const timer = poll ? window.setInterval(() => {
      if (!document.hidden && !reading.current) void reload();
    }, poll) : undefined;
    return () => { reading.current?.abort(); window.clearInterval(timer); };
  }, [reload, poll]);
  return { data, error, loading, reload };
}

export function ResourceState({ state }: { state: ReturnType<typeof useAdminResource> }) {
  if (state.error) return <Alert type="error" showIcon title={state.error} action={<Button onClick={state.reload}>重试</Button>} />;
  return !state.data && state.loading ? <Spin aria-label="正在读取" /> : null;
}

const taskTypes: Record<string, string> = {
  pdf_generation: 'PDF 导出', pdf_to_pptx_conversion: 'PPTX 转换', html_to_pptx_screenshot: '截图版 PPTX 导出',
  narration_audio_export: '讲解音频导出', narration_video_export: '讲解视频导出',
  project_agent: '项目助手', unattended_generation: '自动生成课件',
};

export function AdminOperations() {
  const state = useAdminResource('/admin/api/operations/failures', 30000);
  const actions = useAdminActions();
  function handle(item: ApiData, retry: boolean) {
    const task = taskTypes[item.task_type] || item.task_type;
    actions.confirm(retry ? '重试任务' : '清理记录', retry
      ? '将用原账号、原项目和原任务参数重新执行“' + task + '”，可能产生模型调用费用。'
      : '将这条记录移出待处理列表，原作品和任务历史会保留。', async () => {
      const path = '/admin/api/operations/failures/' + encodeURIComponent(item.id);
      try {
        await actions.run(retry ? path + '/retry' : path, retry ? 'POST' : 'DELETE');
        actions.message.success(retry ? '已重新提交任务' : '记录已清理');
      } finally { await state.reload(); }
    }, !retry);
  }
  return <div className="lp-admin-stack">
    <div className="page-heading"><div><h1>运维日志</h1><p>最近 50 条待处理的失败任务，每 30 秒更新。</p></div>
      <Button icon={<ReloadOutlined />} loading={state.loading} onClick={state.reload}>刷新</Button>
    </div>
    <ResourceState state={state} />
    {state.data && <section className="lp-admin-stat" aria-label="失败任务">
      {!state.data.items.length && <Empty description="暂无待处理的失败任务" />}
      {state.data.items.map((item: ApiData) => <article className="lp-admin-record" key={item.id}>
        <div>
          <strong>{taskTypes[item.task_type] || item.task_type}</strong>
          <p>{formatTime(item.updated_at)} · {item.user_id ? '用户 ' + item.user_id : '系统任务'} · {item.id}</p>
          <p>{item.error}</p>
          {!item.retryable && <p>原任务缺少可重放的参数或处理器，请从原作品重新提交。</p>}
        </div>
        <Space wrap>
          {item.retryable && <Button disabled={actions.pending} onClick={() => handle(item, true)}>重试</Button>}
          <Button disabled={actions.pending} onClick={() => handle(item, false)}>清理</Button>
        </Space>
      </article>)}
    </section>}
  </div>;
}
