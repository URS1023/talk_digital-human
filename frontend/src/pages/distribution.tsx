import { lazy, Suspense, useEffect, useState } from 'react';
import { Alert, Button, Card, Empty, Input, Select, Space, Spin, Tag } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { YUNZHI_BG, YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import {
  dateOf, displayKind, distributionUrl, filterOf, findTarget, isLive, keyOf, targetKinds, targetSubtitle,
  type Target, type TargetFilter,
} from './distribution-model';
import '../components/distribution.css';

const PublishPanel = lazy(() => import('./publish-work'));

export default function DistributionPage(_props: { data: ApiData }) {
  const [initial] = useState(() => new URLSearchParams(location.search));
  const [filter, setFilter] = useState<TargetFilter>(() => filterOf(initial.get('type')));
  const [search, setSearch] = useState(initial.get('q') || '');
  const [targets, setTargets] = useState<Target[]>([]);
  const [selected, setSelected] = useState('');
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const item = targets.find(t => keyOf(t) === selected);
  const refresh = () => setRevision(n => n + 1);

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams(location.search);
    setLoading(true);
    setError('');
    void request('/api/distribution/targets', 'GET', undefined, controller.signal).then(data => {
      if (controller.signal.aborted) return;
      if (!Array.isArray(data.targets)) throw new Error('作品列表加载失败，请重试');
      const result = findTarget(data.targets, params);
      setTargets(data.targets);
      setSelected(result ? keyOf(result) : '');
      setMissing(!result && (params.has('id') || params.has('kind')));
    }).catch(e => {
      if (!controller.signal.aborted) setError((e as Error).message);
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [revision]);

  useEffect(() => {
    if (!loading && !error) {
      // Normalise obsolete source links and remove invalid selection parameters.
      // The picker keeps its own query when opening a work and returning to it.
      history.replaceState(history.state, '', distributionUrl(filter, search, item));
    }
  }, [filter, search, item, loading, error]);

  useEffect(() => {
    const restored = (event: PageTransitionEvent) => {
      if (event.persisted && !busy && !dirty) refresh();
    };
    window.addEventListener('pageshow', restored);
    return () => window.removeEventListener('pageshow', restored);
  }, [busy, dirty]);

  const keyword = search.trim().toLowerCase();
  const filtered = targets.filter(t => (filter === 'all' || (filter === 'live' ? isLive(t) : filter === displayKind(t))) &&
    t.title.toLowerCase().includes(keyword));
  const choose = (t: Target) => {
    if (!busy && !dirty) location.assign(distributionUrl(filter, search, t));
  };
  const update = (next: Target) => setTargets(prev => prev.map(t => {
    if (keyOf(t) === keyOf(next)) return next;
    if (t.source_id === next.target_id && t.source_kind === next.target_kind && !t.policy.id) {
      const { watermark_enabled, watermark_text, watermark_opacity, watermark_size, watermark_spacing } = next.policy;
      return { ...t, policy: { ...t.policy, watermark_enabled, watermark_text, watermark_opacity, watermark_size, watermark_spacing, inherited: true } };
    }
    return t;
  }));

  return <div className="dist-page">
    <div className="dist-hero ac-module-banner" style={{ backgroundImage: `url(${YUNZHI_BG.moduleShare})` }}>
      <div className="ac-module-banner__lead">
        <span className="ac-module-banner__badge" aria-hidden="true">
          <YunzhiIcon src={YUNZHI_ICONS.navShare} size={36} />
        </span>
        <div className="ac-module-banner__copy">
          <h1>发布与分享</h1>
          <p>{item ? '核对观看范围，分别管理互动讲解和视频链接。' : '选择要管理的作品，支持防盗水印与双链独立发布。打开作品不会自动发布。'}</p>
        </div>
      </div>
      <div className="ac-module-banner__actions">
        {item ? <Button size="large" href={distributionUrl(filter, search)} disabled={busy || dirty}>返回作品选择</Button> :
          !error && <Button size="large" loading={loading} onClick={refresh} icon={<ReloadOutlined />}>刷新作品</Button>}
      </div>
    </div>
    {loading ? <Spin size="large" /> : error ? <Alert type="error" showIcon title="暂时无法载入作品" description={error}
      action={<Button onClick={refresh}>重试</Button>} /> :
      item ? <Suspense fallback={<Spin />}><PublishPanel key={keyOf(item)} {...{ item, targets, busy, setBusy, setDirty, update, choose }} /></Suspense> :
      <>
        {missing && <Alert type="warning" showIcon title="指定的作品不存在或不可访问，请重新选择。" />}
        {!targets.length ? (
          <Card className="ac-section-card">
            <Empty className="ac-lib-empty" image={YUNZHI_BG.emptyStudio} description="还没有课件或讲解视频">
              <Button type="primary" size="large" href="/dashboard">返回创作空间</Button>
            </Empty>
          </Card>
        ) : (
          <Card
            className="ac-section-card dist-list-card"
            title={
              <span className="dist-card-title">
                <YunzhiIcon src={YUNZHI_ICONS.navShare} size={22} />
                <span>可发布作品 · {filtered.length}</span>
              </span>
            }
            extra={
              <Select
                aria-label="作品类型"
                style={{ width: 156 }}
                value={filter}
                onChange={setFilter}
                options={[
                  { value: 'all', label: '全部类型' },
                  { value: 'live', label: '正在分享' },
                  ...Object.entries(targetKinds).map(([value, label]) => ({ value, label })),
                ]}
              />
            }
          >
            <Input
              size="large"
              aria-label="搜索作品"
              placeholder="搜索作品名称…"
              value={search}
              allowClear
              onChange={e => setSearch(e.target.value)}
            />
            {!filtered.length && (
              <Empty className="ac-lib-empty" image={YUNZHI_BG.emptyStudio} description="没有匹配的作品">
                <Button onClick={() => { setSearch(''); setFilter('all'); }}>清除筛选</Button>
              </Empty>
            )}
            <div className="dist-target-list ac-stagger">
              {filtered.map(t => {
                const kindKey = String(displayKind(t));
                const iconSrc =
                  kindKey === 'video'
                    ? YUNZHI_ICONS.navVideos
                    : kindKey === 'banana' || kindKey === 'image_ppt'
                      ? YUNZHI_ICONS.mod2kRedraw
                      : YUNZHI_ICONS.navDecks;
                return (
                  <button key={keyOf(t)} type="button" className="dist-target-item" onClick={() => choose(t)}>
                    <div className="dist-target-row">
                      <span className="dist-target-icon" aria-hidden="true">
                        <YunzhiIcon src={iconSrc} size={28} />
                      </span>
                      <div className="dist-target-copy">
                        <span className="dist-target-title" title={t.title}>{t.title}</span>
                        <span className="dist-target-meta">{targetSubtitle(t)} · {dateOf(t.updated_at)}</span>
                      </div>
                    </div>
                    {isLive(t) && (
                      <Space size={6} wrap>
                        {t.policy.share_ppt_enabled && <Tag color="green">互动讲解</Tag>}
                        {t.policy.share_video_enabled && <Tag color="blue">视频</Tag>}
                        {t.legacy_share_enabled && <Tag color="orange">旧链接</Tag>}
                      </Space>
                    )}
                  </button>
                );
              })}
            </div>
          </Card>
        )}
      </>}
  </div>;
}
