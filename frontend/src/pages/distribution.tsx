import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Alert, App, Button, Card, Empty, Input, Modal, Segmented, Select, Slider, Space, Spin, Switch, Tag,
} from 'antd';
import { CopyOutlined, ExportOutlined, ReloadOutlined, ShareAltOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import '../components/distribution.css';

type Kind = 'landppt' | 'banana' | 'video';
type Channel = 'ppt' | 'video';
type Settings = {
  watermark_enabled: boolean;
  watermark_text: string;
  watermark_opacity: number;
  watermark_spacing: number;
  watermark_size: number;
  pointer_enabled: boolean;
  pointer_shape: 'hand' | 'arrow' | 'diamond' | 'pin' | 'dot' | 'crosshair';
};
type Policy = Settings & {
  id?: string | null;
  inherited?: boolean;
  share_ppt_enabled: boolean;
  share_ppt_url?: string | null;
  share_video_enabled: boolean;
  share_video_url?: string | null;
  ppt_page_count?: number;
  video_page_count?: number;
  ppt_published_at?: number;
  video_published_at?: number;
};

type Target = {
  target_kind: Kind;
  target_id: string;
  source_kind?: string;
  source_id?: string;
  latest_video_id?: string;
  artwork_id?: string;
  master_id?: string;
  title: string;
  subtitle: string;
  page_count: number;
  has_ppt: boolean;
  has_video: boolean;
  legacy_share_enabled?: boolean;
  legacy_share_url?: string;
  updated_at: number;
  policy: Policy;
};

type Preview = { revision: string; pages: { title: string; script: string; has_audio: boolean }[] };
const kinds = { landppt: '课件', banana: '图像课件', video: '讲解视频' };
const shapes = [
  ['hand', '手势'], ['arrow', '箭头'], ['diamond', '菱形'],
  ['pin', '图钉'], ['dot', '高亮点'], ['crosshair', '十字准星'],
].map(([value, label]) => ({ value, label }));
const settings = (p: Policy): Settings => ({
  watermark_enabled: p.watermark_enabled, watermark_text: p.watermark_text, watermark_opacity: p.watermark_opacity,
  watermark_spacing: p.watermark_spacing, watermark_size: p.watermark_size,
  pointer_enabled: p.pointer_enabled, pointer_shape: p.pointer_shape,
});
const keyOf = (t: Target) => t.target_kind + ':' + t.target_id;
const pathOf = (t: Target) => t.target_kind + '/' + encodeURIComponent(t.target_id);
const isLive = (t: Target) => t.legacy_share_enabled || t.policy.share_ppt_enabled || t.policy.share_video_enabled;
const dateOf = (timestamp: number) => new Date(timestamp * 1000).toLocaleString('zh-CN', { hour12: false });
const local = /^(localhost[.]?|127(?:[.]\d{1,3}){3}|0[.]0[.]0[.]0|\[::1\]|\[::\])$/i.test(location.hostname);

function LinkActions({ url }: { url: string }) {
  const { message } = App.useApp();
  const field = useRef<HTMLInputElement>(null);
  const full = new URL(url, location.origin).href;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(full);
      message.success('链接已复制');
    } catch {
      field.current?.focus();
      field.current?.select();
      message.info('已选中地址，请手动复制');
    }
  };
  return <>
    <Space wrap>
      <Button icon={<ExportOutlined />} href={url} target="_blank" rel="noopener noreferrer">
        {local ? '仅本机预览' : '打开链接'}
      </Button>
      <Button icon={<CopyOutlined />} onClick={() => void copy()}>复制链接</Button>
    </Space>
    <input ref={field} className="dist-link-box" aria-label="分享地址" value={full} readOnly onFocus={e => e.target.select()} />
  </>;
}

function PublishPanel({ item, targets, busy, setBusy, update, choose }: {
  item: Target; targets: Target[]; busy: boolean; setBusy: (busy: boolean) => void;
  update: (item: Target) => void; choose: (item: Target) => void;
}) {
  const { message, modal } = App.useApp();
  const [draft, setDraft] = useState(() => settings(item.policy));
  const [preview, setPreview] = useState<Preview>();
  const [dark, setDark] = useState(false);
  const lock = useRef(false);
  const policy = item.policy;
  const dirty = JSON.stringify(draft) !== JSON.stringify(settings(policy));
  const validBrand = !!draft.watermark_text.trim();
  const video = item.target_kind === 'video' ? item : targets.find(t => t.target_kind === 'video' && t.target_id === item.latest_video_id);
  const originKey = item.target_kind === 'video' ? item.source_kind + ':' + item.source_id : keyOf(item);
  const related = targets.filter(t => t !== item && (keyOf(t) === originKey ||
    (t.target_kind === 'landppt' && (t.target_id === item.master_id || (!!t.artwork_id && 'banana:' + t.artwork_id === originKey))) ||
    (t.master_id && t.master_id === item.target_id) ||
    (t.target_kind === 'video' && t.source_kind + ':' + t.source_id === originKey && t.source_id && isLive(t))));
  const wmPreview = draft.watermark_enabled && validBrand ? '/api/distribution/watermark-preview?' + new URLSearchParams({
    text: draft.watermark_text.trim(), opacity: String(draft.watermark_opacity),
    spacing: String(draft.watermark_spacing), size: String(draft.watermark_size),
  }) : '';
  const run = async (work: () => Promise<void>) => {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try { await work(); }
    catch (e) { message.error((e as Error).message || '操作未完成，请重试'); }
    finally { lock.current = false; setBusy(false); }
  };
  const save = (changes: ApiData, text: string, resetDraft = false) => run(async () => {
    const result = await request('/api/distribution/policy/' + pathOf(item), 'PUT', changes);
    if (!result.policy) throw new Error('更新失败，请刷新后重试');
    if (resetDraft) setDraft(settings(result.policy));
    update({ ...item, policy: result.policy, has_video: result.has_video });
    message.success(text);
  });
  const confirm = (title: string, content: string, onOk: () => Promise<void>, danger = false) => {
    modal.confirm({ title, content, okText: '确认', cancelText: '取消', okButtonProps: { danger }, onOk });
  };
  const review = () => run(async () => {
    const data = await request('/api/distribution/preview/' + pathOf(item));
    if (!data.pages?.length || !data.revision) throw new Error('没有可供核对的页面');
    setPreview(data as Preview);
  });
  const publish = (ch: Channel) => {
    if (ch === 'ppt') return void review();
    if (!video) return;
    confirm(policy.share_video_enabled ? '替换已发布的视频？' : '发布讲解视频？',
      '将发布《' + video.title + '》' + dateOf(video.updated_at) + ' 的成片。拿到链接的人都能免登录观看。' +
      (policy.share_video_enabled ? '原链接会播放更新后的版本。' : ''),
      () => save({ [policy.share_video_enabled ? 'republish_video' : 'share_video_enabled']: true, expected_video_id: video.target_id }, '视频已发布'));
  };
  const channelCard = (ch: Channel) => {
    const ppt = ch === 'ppt';
    const label = ppt ? '互动讲解' : '讲解视频';
    const enabled = policy[`share_${ch}_enabled`];
    const url = policy[`share_${ch}_url`];
    const date = policy[`${ch}_published_at`];
    const count = policy[`${ch}_page_count`];
    const ready = ppt ? item.has_ppt : item.has_video && !!video;
    return <section className={'dist-share-card' + (enabled ? ' is-live' : '')}>
      <Space wrap><strong>{label}</strong><Tag color={enabled ? 'green' : 'default'}>{enabled ? '已发布' : '未发布'}</Tag></Space>
      <div className="dist-info">
        {ppt ? (item.target_kind === 'video' ? '仅发布这次制片选中的页面、讲稿和可用配音。' : '发布已保存的课件页、讲稿和可用配音。')
          : video ? '成片《' + video.title + '》 · ' + dateOf(video.updated_at) : '还没有可播放的成片。'}
      </div>
      {enabled && <div>{date ? '已发布 ' + (count || 0) + ' 页 · ' + dateOf(date) : '历史链接 · 首次打开时固定内容'}</div>}
      {enabled && url && <LinkActions url={url} />}
      <Space wrap>
        {ready && !item.master_id && <Button disabled={busy || dirty} type={enabled ? 'default' : 'primary'} onClick={() => publish(ch)}>
          {enabled ? '更新发布内容' : ppt ? '核对并发布' : '发布视频'}
        </Button>}
        {!ready && !ppt && !item.master_id && item.target_kind !== 'video' &&
          <Button href={'/video-studio?source=' + item.target_kind + '&project=' + encodeURIComponent(item.target_id)}>去制作视频</Button>}
        {enabled && <>
          <Button disabled={busy} onClick={() => confirm('更换' + label + '链接？', '原地址会立即失效，已发布的内容保持不变。',
            () => save({ [`rotate_${ch}_token`]: true }, '已更换链接'))}>更换链接</Button>
          <Button disabled={busy} danger onClick={() => confirm('撤回' + label + '？', '原链接会失效，其他分享不受影响。',
            () => save({ [`share_${ch}_enabled`]: false }, label + '已撤回'), true)}>撤回</Button>
        </>}
      </Space>
      {ppt && !ready && <span className="dist-info">请先完成课件页面制作。</span>}
    </section>;
  };

  return <div className="dist-detail" aria-busy={busy}>
    <Card>
      <h2>{item.title}</h2>
      <div className="dist-info">{item.subtitle} · 更新于 {dateOf(item.updated_at)}</div>
      {item.master_id && <Alert type="info" showIcon title="这里保留原图的旧链接，新版本请从已精修的课件发布。" />}
      {related.length > 0 && <div className="dist-related">关联作品与其他已发布版本
        {related.map(t => <Button key={keyOf(t)} type="link" disabled={busy} onClick={() => choose(t)}>
          {t.master_id ? '原图旧链接' : t.title} · {dateOf(t.updated_at)}{isLive(t) ? ' · 分享中' : ''}
        </Button>)}
      </div>}
      {local && <Alert type="warning" showIcon title="当前地址仅本机可用" description="可以复制和预览本机链接。其他设备需要使用可访问的站点地址。只有确认发布后才会创建免登录链接。" />}
      {dirty && <Alert type="info" showIcon title="水印或指针有未保存的更改，请保存或还原后再发布。" />}
      <div className="dist-share-grid">{channelCard('ppt')}{channelCard('video')}</div>
      {item.legacy_share_enabled && item.legacy_share_url && <div className="dist-share-card dist-legacy">
        <strong>旧版演示链接仍在分享</strong>
        <div>观看者可查看所有已保存的页面和讲稿，内容随编辑更新。撤回后可改用上方固定版本的互动讲解。</div>
        <LinkActions url={item.legacy_share_url} />
        <Button danger disabled={busy} onClick={() => confirm('撤回旧版演示链接？', '演示与讲解两个旧地址会同时失效，已发布的新链接不受影响。',
          () => run(async () => {
            await request('/api/projects/' + encodeURIComponent(item.target_id) + '/share/disable', 'POST');
            update({ ...item, legacy_share_enabled: false, legacy_share_url: undefined });
            message.success('旧链接已撤回');
          }), true)}>撤回旧链接</Button>
      </div>}
    </Card>
    <Card title="水印与讲解指针">
      <div className="dist-settings">
        <div>
          <div className={'dist-wm-stage' + (dark ? ' dist-wm-stage--dark' : '')}>
            <div className="dist-wm-stage-kicker">水印预览</div>
            <h3>{item.title}</h3>
            {wmPreview && <img className="dist-wm-overlay" src={wmPreview} alt="水印示例" />}
          </div>
          <Segmented size="small" options={['浅色背景', '深色背景']} value={dark ? '深色背景' : '浅色背景'} onChange={v => setDark(v === '深色背景')} />
        </div>
        <div className="dist-controls">
          <Space wrap>显示品牌水印<Switch disabled={busy} checked={draft.watermark_enabled} onChange={v => setDraft({ ...draft, watermark_enabled: v })} /></Space>
          {policy.inherited && <div className="dist-info">沿用源课件的水印。保存本作品的设置或发布后，将单独保留当前样式。</div>}
          {draft.watermark_enabled && <>
            <Input aria-label="水印文字" placeholder="输入品牌或机构名称" maxLength={24} showCount disabled={busy}
              value={draft.watermark_text} onChange={e => setDraft({ ...draft, watermark_text: e.target.value })} />
            {!validBrand && <span role="alert">请输入 1 至 24 个字的单行水印。</span>}
            {([['watermark_opacity', '不透明度', 2, 35, 1, 100, '%'], ['watermark_spacing', '间距', 65, 200, 5, 1, '%'],
              ['watermark_size', '字号', 14, 42, 1, 1, ' px']] as const).map(([key, label, min, max, step, scale, unit]) =>
              <label key={key}>{label} {Math.round(draft[key] * scale)}{unit}
                <Slider min={min} max={max} step={step} disabled={busy} value={Math.round(draft[key] * scale)}
                  onChange={v => setDraft({ ...draft, [key]: v / scale })} />
              </label>)}
          </>}
          <Space wrap>显示讲解指针
            <Switch disabled={busy} checked={draft.pointer_enabled} onChange={v => setDraft({ ...draft, pointer_enabled: v })} />
            {draft.pointer_enabled && <Select aria-label="指针样式" style={{ minWidth: 115 }} options={shapes} value={draft.pointer_shape}
              disabled={busy} onChange={v => setDraft({ ...draft, pointer_shape: v })} />}
          </Space>
          <div className="dist-info">保存后立即应用于此作品的新链接、已发布链接和后续下载。指针样式仅影响互动讲解。</div>
          <Space wrap>
            <Button type="primary" disabled={busy || !dirty || (draft.watermark_enabled && !validBrand)}
              onClick={() => void save({ ...draft, watermark_text: draft.watermark_text.trim() || policy.watermark_text }, '设置已保存', true)}>保存设置</Button>
            <Button disabled={busy || !dirty} onClick={() => setDraft(settings(policy))}>还原</Button>
          </Space>
        </div>
      </div>
    </Card>
    <Modal open={!!preview} title={'核对《' + item.title + '》的 ' + (preview?.pages.length || 0) + ' 页内容'}
      okText={policy.share_ppt_enabled ? '更新原链接内容' : '确认发布'} cancelText="取消" onCancel={() => setPreview(undefined)}
      onOk={() => {
        if (!preview) return;
        setPreview(undefined);
        void save({ [policy.share_ppt_enabled ? 'republish_ppt' : 'share_ppt_enabled']: true, expected_ppt_revision: preview.revision }, '互动讲解已发布');
      }}>
      <p>任何获得链接的人都能免登录查看以下页面和讲稿。后续编辑不会自动更新已发布内容。</p>
      <ol className="dist-review">{preview?.pages.map((page, i) =>
        <li key={i}><b>{page.title}</b> <Tag>{page.has_audio ? '已配音' : page.script ? '可用设备朗读' : '仅页面'}</Tag><p>{page.script || '本页未填写讲稿'}</p></li>)}</ol>
    </Modal>
  </div>;
}

export default function DistributionPage(_props: { data: ApiData }) {
  const { message } = App.useApp();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [targets, setTargets] = useState<Target[]>([]);
  const [filter, setFilter] = useState<Kind | 'all' | 'live'>('all');
  const [search, setSearch] = useState('');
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
        : list.length ? keyOf(list[0]) : '');
    } catch (e) {
      setError((e as Error).message);
      message.error((e as Error).message);
    } finally { setLoading(false); }
  }, [message]);
  useEffect(() => { void load(); }, [load]);
  const filtered = targets.filter(t => (filter === 'all' || (filter === 'live' ? isLive(t) : filter === t.target_kind)) &&
    t.title.toLowerCase().includes(search.trim().toLowerCase()));
  const item = filtered.find(t => keyOf(t) === selected);
  const choose = (t: Target) => {
    if (!filtered.includes(t)) { setFilter('all'); setSearch(''); }
    setSelected(keyOf(t));
    const url = new URL(location.href);
    url.searchParams.set('kind', t.target_kind);
    url.searchParams.set('id', t.target_id);
    history.replaceState(history.state, '', url);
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
    <div className="dist-hero">
      <div><h1><ShareAltOutlined /> 发布与分享</h1><p>先核对观看范围，再发布互动讲解或视频。两种链接可以分别更新和撤回。</p></div>
      <Button disabled={busy} loading={loading} onClick={() => void load()} icon={<ReloadOutlined />}>刷新作品</Button>
    </div>
    {loading ? <Spin size="large" /> : error ? <Alert type="error" title={error} /> : !targets.length ?
      <Card><Empty description="还没有课件或讲解视频"><Button href="/dashboard">返回工作台</Button></Empty></Card> :
      <div className="dist-grid">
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
        {item ? <PublishPanel key={keyOf(item)} {...{ item, targets, busy, setBusy, update, choose }} /> :
          <Card><Empty description={targets.some(t => keyOf(t) === selected)
            ? '当前作品不在筛选结果中，请选择要管理的作品。' : '指定的作品不存在或不可访问，请重新选择。'} /></Card>}
      </div>}
  </div>;
}
