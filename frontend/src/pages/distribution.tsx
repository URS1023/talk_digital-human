import { lazy, Suspense, useCallback, useEffect, useState } from 'react';
import { Alert, App, Button, Card, Empty, Input, Select, Space, Spin, Tag } from 'antd';
import { ReloadOutlined, ShareAltOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { dateOf, isLive, keyOf, type Kind, type Target } from './distribution-model';
import '../components/distribution.css';

const PublishPanel = lazy(() => import('./publish-work'));
const kinds = { landppt: '课件', banana: '图像课件', video: '讲解视频' };
export default function DistributionPage(_props: { data: ApiData }) {
  const { message } = App.useApp();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [targets, setTargets] = useState<Target[]>([]);
  const params = new URLSearchParams(location.search);
  const initialFilter = params.get('type') || '';
  const [filter, setFilter] = useState<Kind | 'all' | 'live'>(() =>
    Object.hasOwn(kinds, initialFilter) || initialFilter === 'live' ? initialFilter as Kind | 'live' : 'all');
  const [search, setSearch] = useState(params.get('q') || '');
  const detail = params.has('id') || params.has('kind');
  function link(item?: Target) {
    const query = new URLSearchParams();
    if (item) { query.set('kind', item.target_kind); query.set('id', item.target_id); }
    if (filter !== 'all') query.set('type', filter);
    if (search.trim()) query.set('q', search.trim());
    return '/distribution' + (query.size ? '?' + query : '');
  }
  useEffect(() => {
    if (!detail) history.replaceState(history.state, '', link());
  }, [filter, search, detail]);
  const [selected, setSelected] = useState('');
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await request('/api/distribution/targets');
      if (!Array.isArray(data.targets)) throw new Error('作品列表加载失败，请重试');
      const list: Target[] = data.targets;
      setTargets(list);
      const params = new URLSearchParams(location.search);
      const requested = params.get('kind') + ':' + params.get('id');
      const master = params.get('kind') === 'banana' && params.get('id')
        ? list.find(t => t.target_kind === 'landppt' && t.artwork_id === params.get('id')) : undefined;
      const exact = list.find(t => keyOf(t) === requested);
      setSelected(params.has('id') || params.has('kind')
        ? !exact && master ? keyOf(master) : requested
        : '');
    } catch (e) {
      setError((e as Error).message);
      message.error((e as Error).message);
    } finally { setLoading(false); }
  }, [message]);
  useEffect(() => { void load(); }, [load]);
  const filtered = targets.filter(t => (filter === 'all' || (filter === 'live' ? isLive(t) : filter === t.target_kind)) &&
    t.title.toLowerCase().includes(search.trim().toLowerCase()));
  const item = targets.find(t => keyOf(t) === selected);
  const choose = (t: Target) => location.assign(link(t));
  const update = (next: Target) => setTargets(prev => prev.map(t => {
    if (keyOf(t) === keyOf(next)) return next;
    if (t.source_id === next.target_id && t.source_kind === next.target_kind && !t.policy.id) {
      const { watermark_enabled, watermark_text, watermark_opacity, watermark_size, watermark_spacing } = next.policy;
      return { ...t, policy: { ...t.policy, watermark_enabled, watermark_text, watermark_opacity, watermark_size, watermark_spacing, inherited: true } };
    }
    return t;
  }));

  return <div className="dist-page">
    <div className="dist-hero">
      <div><h1><ShareAltOutlined /> 发布与分享</h1><p>先核对观看范围，再发布互动讲解或视频。两种链接可以分别更新和撤回。</p></div>
      {detail ? <Button href={link()} disabled={busy}>返回作品选择</Button> :
        <Button loading={loading} onClick={() => void load()} icon={<ReloadOutlined />}>刷新作品</Button>}
    </div>
    {loading ? <Spin size="large" /> : error ? <Alert type="error" title={error} /> : !targets.length ?
      <Card><Empty description="还没有课件或讲解视频"><Button href="/dashboard">返回工作台</Button></Empty></Card> :
      detail && item ? <Suspense fallback={<Spin />}><PublishPanel key={keyOf(item)} {...{ item, targets, busy, setBusy, update, choose }} /></Suspense> :
      <>
        {detail && <Alert type="warning" title="指定的作品不存在或不可访问，请重新选择。" />}
        <Card size="small" title={'作品 · ' + filtered.length} extra={
          <Select aria-label="作品类型" style={{ width: 124 }} value={filter} disabled={busy} onChange={setFilter}
            options={[{ value: 'all', label: '全部类型' }, { value: 'live', label: '正在分享' },
              ...Object.entries(kinds).map(([value, label]) => ({ value, label }))]} />
        }>
          <Input aria-label="搜索作品" placeholder="搜索作品名称" value={search} disabled={busy} allowClear onChange={e => setSearch(e.target.value)} />
          <div className="dist-target-list">
            {!filtered.length && <Empty description="没有匹配的作品" />}
            {filtered.map(t => <button key={keyOf(t)} disabled={busy} type="button" aria-pressed={item === t}
              className={'dist-target-item' + (item === t ? ' is-active' : '')} onClick={() => choose(t)}>
              <span className="dist-target-title" title={t.title}>{t.title}</span>
              <span className="dist-target-meta">{t.subtitle} · {dateOf(t.updated_at)}</span>
              {isLive(t) && <Space size={4} wrap>
                {t.policy.share_ppt_enabled && <Tag color="green">互动讲解</Tag>}
                {t.policy.share_video_enabled && <Tag color="blue">视频</Tag>}
                {t.legacy_share_enabled && <Tag color="orange">旧链接</Tag>}
              </Space>}
            </button>)}
          </div>
        </Card>
      </>}
  </div>;
}
