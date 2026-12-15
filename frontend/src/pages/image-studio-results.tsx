import { useState } from 'react';
import { Alert, App, Button, Drawer, Empty, Image, Spin, Tooltip } from 'antd';
import { CheckOutlined, DeleteOutlined, DownloadOutlined, ExpandOutlined, PlusOutlined, SaveOutlined } from '@ant-design/icons';
import { request } from '../api';
import { downloadImageFile } from '../components/images';
import { YUNZHI_ASSETS } from '../components/yunzhi-assets';
import { picturePath, type StudioJob } from './image-studio-data';

type ResultsProps = {
  job?: StudioJob; supportsReferences: boolean; busy: boolean;
  onContinue: (url: string) => Promise<void>; onStop: () => Promise<void>;
  onExample: (text: string) => void; onSaved: (index: number, imageId: string) => void;
};

function ImageActions({ url, saved, supportsReferences, busy, onContinue, onSaved }: Pick<ResultsProps, 'supportsReferences' | 'busy' | 'onContinue'> & {
  url: string; saved: boolean; onSaved: (imageId: string) => void;
}) {
  const { message } = App.useApp();
  const [progress, setProgress] = useState('');
  const [error, setError] = useState('');
  async function action(name: string, perform: () => Promise<void>) {
    if (progress) return;
    setProgress(name); setError('');
    try { await perform(); }
    catch (e) { setError((e as Error).message || '图片操作失败，请重试。'); }
    finally { setProgress(''); }
  }

  return <>
    <div className="is-actions">
      <Button icon={<PlusOutlined aria-hidden />} disabled={!!progress || !supportsReferences || busy} loading={progress === 'continue'}
        onClick={() => void action('continue', () => onContinue(url))}>以图继续</Button>
      <Button icon={<DownloadOutlined aria-hidden />} disabled={!!progress} loading={progress === 'download'}
        onClick={() => void action('download', () => downloadImageFile(url + '?download=true'))}>下载图片</Button>
      <Button type="primary" disabled={!!progress || saved} loading={progress === 'save'} icon={saved ? <CheckOutlined aria-hidden /> : <SaveOutlined aria-hidden />}
        onClick={() => void action('save', async () => {
          const result = await request(url + '/save', 'POST');
          if (!result.image_id) throw new Error('保存状态不明，请先在图床核对。');
          onSaved(result.image_id); message.success('图片已存入本地图床，可在课件编辑器中选择。');
        })}>{saved ? '已存入图床' : '保存到图床'}</Button>
    </div>
    {error && <Alert showIcon type="error" title={error} />}
  </>;
}

export function StudioResults({ job, onContinue, supportsReferences, busy, onStop, onExample, onSaved }: ResultsProps) {
  const [selected, setSelected] = useState<number>();
  const [zoom, setZoom] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [broken, setBroken] = useState('');
  const [reload, setReload] = useState(0);
  const { message } = App.useApp();
  if (!job) return <div className="is-empty">
    <img src={YUNZHI_ASSETS.modeImage2k} alt="" />
    <h3>想给课件配一张什么图？</h3>
    <p>可以从一句描述开始，也可以加入参考图。</p>
    <div className="is-examples">
      {[
        ['自然科学', '为小学科学课画一张森林水循环示意图，含蒸发、云层、降雨和地下径流，用彩色箭头连接。'],
        ['产品摄影', '柔和的清晨侧光照亮一台白色便携相机，浅灰石台，背景虚化，右侧留白。'],
        ['抽象背景', '冰蓝色半透明玻璃曲面，在画面右下角层叠，左侧留出放置标题的空白。'],
      ].map(([name, text]) => <button key={name} type="button" disabled={busy} onClick={() => onExample(text)}>{name}</button>)}
    </div>
  </div>;
  const successes = job.results.filter(r => !r.error);
  const current = job.results.find(r => r.index === selected) || successes[0] || (!job.running ? job.results[0] : undefined);
  const url = current && !current.error ? picturePath(job.id, current.index) : '';
  const failures = job.results.length - successes.length;
  async function stop() {
    setStopping(true);
    try { await onStop(); }
    catch (e) { message.error((e as Error).message || '停止失败，请刷新进度。'); }
    finally { setStopping(false); }
  }
  return <div className="is-output">
    <div className="is-output__status">
      <span role="status">{job.running ? <><Spin size="small" /> {job.stopping ? '正在结束本批' : '正在绘制'} · 已处理 {job.results.length}/{job.options.count}</> :
        failures ? '成功 ' + successes.length + ' 张，未生成 ' + failures + ' 张' : '已生成 ' + successes.length + ' 张'}</span>
      {job.running && !job.stopping && <Tooltip title="已发出的请求仍会完成，可能产生费用">
        <Button size="small" loading={stopping} onClick={() => void stop()}>停止后续绘制</Button>
      </Tooltip>}
      {current && !current.error && <span>原图 {current.width} × {current.height} px</span>}
    </div>
    <div className="is-stage" aria-busy={job.running && !url}>
      {current?.error ? <Alert type="warning" showIcon title={current.error} description="可调整画面描述或生成数量后再试。" /> :
        url && broken === url ? <Alert type="warning" title="图片无法预览" showIcon action={<Button
          onClick={() => { setBroken(''); setReload(n => n + 1); }}>重新加载图片</Button>} /> :
        url ? <>
          <Image src={url + (reload ? '?reload=' + reload : '')} alt={'生成结果 ' + (current!.index + 1)}
            onError={() => setBroken(url)} preview={{ open: zoom, onOpenChange: setZoom, cover: false }} />
          <Button className="is-zoom" aria-label="放大预览" icon={<ExpandOutlined />} onClick={() => setZoom(true)} />
        </> :
          <div className="is-wait" role="status"><Spin size="large" /><strong>正在绘制图片</strong>
            <p>可以先离开，回来后会恢复进度。</p></div>}
    </div>
    {job.options.count > 1 && <div className="is-strip" aria-label="本次生成的图片">
      {Array.from({ length: job.options.count }, (_, index) => {
        const row = job.results.find(r => r.index === index);
        return <button key={index} aria-label={'第 ' + (index + 1) + ' 张' + (row?.error ? ' 未生成' : '')}
          aria-pressed={current?.index === index} disabled={!row} type="button" onClick={() => setSelected(index)}>
          {row ? row.error ? <span>未生成</span> : <img src={picturePath(job.id, index)} alt="" /> : <Spin size="small" />}
        </button>;
      })}
    </div>}
    {url && current && <ImageActions key={url} url={url} busy={busy} saved={!!current.image_id}
      onSaved={imageId => onSaved(current.index, imageId)}
      onContinue={onContinue} supportsReferences={supportsReferences} />}
    <p className="is-caption">{job.options.prompt}</p>
    {url && <small>保存后可在课件编辑器中使用。持有图床链接的人也可查看该图片。</small>}
  </div>;
}

type HistoryProps = {
  jobs: StudioJob[]; open: boolean; busy: boolean; max: number; onClose: () => void;
  onChoose: (job: StudioJob) => void; onDelete: (id?: string) => Promise<void>;
};
export function StudioHistory({ jobs, open, busy, max, onClose, onChoose, onDelete }: HistoryProps) {
  const { modal } = App.useApp();
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState('');
  async function remove(id?: string) {
    if (removing || busy || !await modal.confirm({
      title: id ? '删除这条生成记录？' : '清空生成历史？',
      content: '未保存的结果也会删除，已存入本地图床的素材会保留。',
      okText: '确认删除', okButtonProps: { danger: true }, cancelText: '取消',
    })) return;
    setRemoving(true); setError('');
    try { await onDelete(id); }
    catch (e) { setError((e as Error).message || '无法删除记录，请重试。'); }
    finally { setRemoving(false); }
  }
  return <Drawer title="生成历史" open={open} onClose={onClose} size="min(440px, 100vw)"
    extra={<Button danger disabled={busy || removing || !jobs.length} onClick={() => void remove()}>清空历史</Button>}>
    <div className="is-history">
      <p>当前账号最多保留 {max} 批记录。选择记录可恢复参数，原始参考图需要重新添加。</p>
      {error && <Alert type="error" title={error} />}
      {!jobs.length && <Empty description="暂无生成记录" />}
      {jobs.map(job => {
        const pic = job.results.find(r => !r.error);
        return <div key={job.id}>
          <button type="button" disabled={removing || busy} onClick={() => onChoose(job)} aria-label={'查看历史 ' + job.options.prompt}>
            {pic ? <img src={picturePath(job.id, pic.index)} alt="" loading="lazy" /> :
              <span>{job.running ? '绘制中' : '未生成'}</span>}
            <div><strong>{job.options.prompt}</strong>
              <small>{job.options.aspect_ratio} · {job.options.resolution} · {job.options.count} 张</small>
              <small>{new Date(job.created_at * 1000).toLocaleString('zh-CN')}</small>
            </div>
          </button>
          <Button type="text" icon={<DeleteOutlined />} disabled={busy || removing}
            aria-label={'删除记录 ' + job.options.prompt} onClick={() => void remove(job.id)} />
        </div>;
      })}
    </div>
  </Drawer>;
}
