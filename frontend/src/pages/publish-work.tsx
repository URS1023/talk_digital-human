import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Input, Modal, Segmented, Select, Slider, Space, Switch, Tag } from 'antd';
import { CopyOutlined, ExportOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { dateOf, isLive, keyOf, pathOf, targetSubtitle, type Channel, type Policy, type Settings, type Target } from './distribution-model';

type Preview = { revision: string; pages: { title: string; script: string; has_audio: boolean }[] };
const shapes = [
  ['hand', '手势'], ['arrow', '箭头'], ['diamond', '菱形'],
  ['pin', '图钉'], ['dot', '高亮点'], ['crosshair', '十字准星'],
].map(([value, label]) => ({ value, label }));
const settings = (p: Policy): Settings => ({
  watermark_enabled: p.watermark_enabled, watermark_text: p.watermark_text, watermark_opacity: p.watermark_opacity,
  watermark_spacing: p.watermark_spacing, watermark_size: p.watermark_size,
  pointer_enabled: p.pointer_enabled, pointer_shape: p.pointer_shape,
});
const local = /^(?:([a-z0-9-]+[.])*localhost[.]?|127(?:[.]\d{1,3}){3}|0[.]0[.]0[.]0|\[::1\]|\[::\])$/i.test(location.hostname);

function LinkActions({ url }: { url: string }) {
  const { message } = App.useApp();
  const field = useRef<HTMLInputElement>(null);
  let full: string;
  try {
    const address = new URL(url, location.origin);
    if (address.origin !== location.origin || !['http:', 'https:'].includes(address.protocol)) throw new Error();
    full = address.href;
  } catch {
    return <Alert type="warning" title="分享地址不可用，请刷新页面后重试。" />;
  }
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

export default function PublishPanel({ item, targets, busy, setBusy, setDirty, update, choose }: {
  item: Target; targets: Target[]; busy: boolean; setBusy: (busy: boolean) => void;
  setDirty: (value: boolean) => void; update: (item: Target) => void; choose: (item: Target) => void;
}) {
  const { message, modal } = App.useApp();
  const [draft, setDraft] = useState(() => settings(item.policy));
  const [preview, setPreview] = useState<Preview>();
  const [dark, setDark] = useState(false);
  const lock = useRef(false);
  const policy = item.policy;
  const dirty = JSON.stringify(draft) !== JSON.stringify(settings(policy));
  useEffect(() => { setDirty(dirty); }, [dirty, setDirty]);
  useEffect(() => {
    if (!dirty && !busy) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty, busy]);
  const validBrand = !!draft.watermark_text.trim();
  const video = item.has_video ? (item.target_kind === 'video' ? item :
    targets.find(t => t.target_kind === 'video' && t.target_id === item.latest_video_id && t.has_video)) : undefined;
  const originKey = item.target_kind === 'video' ? item.source_kind + ':' + item.source_id : keyOf(item);
  const artworkKey = item.artwork_id ? 'banana:' + item.artwork_id : undefined;
  const related = targets.filter(t => t !== item && (keyOf(t) === originKey ||
    (t.target_kind === 'landppt' && (t.target_id === item.master_id || (!!t.artwork_id && 'banana:' + t.artwork_id === originKey))) ||
    (t.master_id && t.master_id === item.target_id) ||
    (t.target_kind === 'video' && [originKey, artworkKey].includes(t.source_kind + ':' + t.source_id) && t.source_id && isLive(t))));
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
    update({ ...item, policy: result.policy, has_video: result.has_video ?? item.has_video });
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
    return <section aria-label={label} className={'dist-share-card' + (enabled ? ' is-live' : '')}>
      <Space wrap><strong>{label}</strong><Tag color={enabled ? 'green' : 'default'}>{enabled ? '已发布' : '未发布'}</Tag></Space>
      <div className="dist-info">
        {ppt ? (item.target_kind === 'video' ? '仅发布这次制片选中的页面、讲稿和可用配音。' : '发布已保存的课件页、讲稿和可用配音。')
          : video ? '成片《' + video.title + '》 · ' + dateOf(video.updated_at) : '还没有可播放的成片。'}
      </div>
      {enabled && <div>{date ? '已发布 ' + (count || 0) + ' 页 · ' + dateOf(date) : '历史链接 · 首次打开时固定内容'}</div>}
      {enabled && (url ? <LinkActions url={url} /> :
        <Alert type="warning" title="暂时无法读取分享地址，请刷新页面或更换链接。" />)}
      <Space wrap>
        {ready && !item.master_id && <Button disabled={busy || dirty} type={enabled ? 'default' : 'primary'} onClick={() => publish(ch)}>
          {enabled ? '更新发布内容' : ppt ? '核对并发布' : '发布视频'}
        </Button>}
        {!ready && !ppt && !item.master_id && item.target_kind !== 'video' &&
          <Button disabled={busy || dirty} href={'/video-studio?source=' + item.target_kind + '&project=' + encodeURIComponent(item.target_id)}>去制作视频</Button>}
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

  return <div className="dist-detail" data-unsaved={dirty || busy} aria-busy={busy}>
    <Card>
      <h2>{item.title}</h2>
      <div className="dist-info">{targetSubtitle(item)} · 更新于 {dateOf(item.updated_at)}</div>
      {item.master_id && <Alert type="info" showIcon title={isLive(item)
        ? '这里保留原图的历史链接。请在关联的图像课件中发布新版本。'
        : '原图的历史链接已撤回。请在关联的图像课件中发布新版本。'} />}
      {related.length > 0 && <div className="dist-related">关联作品与其他已发布版本
        {related.map(t => <Button key={keyOf(t)} type="link" disabled={busy || dirty} onClick={() => choose(t)}>
          {t.master_id ? '原图旧链接' : t.title} · {dateOf(t.updated_at)}{isLive(t) ? ' · 分享中' : ''}
        </Button>)}
      </div>}
      {local && <Alert type="warning" showIcon title="当前地址仅本机可用" description="可以复制和预览本机链接。其他设备需要使用可访问的站点地址。只有确认发布后才会创建免登录链接。" />}
      {dirty && <Alert type="info" showIcon title="水印或指针有未保存的更改，请先在下方保存设置或还原，再离开或发布。" />}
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
    <details className="dist-options"><summary>水印与讲解指针</summary><Card>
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
          <Space wrap>显示品牌水印<Switch aria-label="显示品牌水印" disabled={busy} checked={draft.watermark_enabled} onChange={v => setDraft({ ...draft, watermark_enabled: v })} /></Space>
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
            <Switch aria-label="显示讲解指针" disabled={busy} checked={draft.pointer_enabled} onChange={v => setDraft({ ...draft, pointer_enabled: v })} />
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
    </Card></details>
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
