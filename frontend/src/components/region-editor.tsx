import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Input, Modal, Space, Spin } from 'antd';
import { PictureOutlined, UndoOutlined } from '@ant-design/icons';
import { request } from '../api';
import { readPicture } from './courseware/materials';
import { SlideDocument } from './slide-document';
import { asRect, centeredRegion, cropRegion, RegionMaskOverlay, type Region, type RegionRect } from './region-mask-overlay';
import { GalleryPicker } from './gallery-picker';
import './region-editor.css';

type Snapshot = { html: string; version: number; digest: string };
type Props = {
  projectId: string; slideId: string; initialHtml: string;
  check: (html: string) => boolean;
  sync: (before: string, html: string) => boolean;
  onClose: () => void;
};

export async function fitPicture(file: File, rect: RegionRect) {
  const img = new Image();
  img.src = await readPicture(file);
  await img.decode();
  if (img.naturalWidth * img.naturalHeight > 25_000_000) throw new Error('请使用 2500 万像素以内的图片');
  const aspect = 1280 * rect.w / (720 * rect.h);
  const width = Math.min(img.naturalWidth, img.naturalHeight * aspect);
  const height = width / aspect;
  const canvas = document.createElement('canvas');
  const scale = Math.min(1, 2560 / Math.max(width, height));
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('无法处理配图，请重新打开页面。');
  ctx.drawImage(img, (img.naturalWidth - width) / 2, (img.naturalHeight - height) / 2,
    width, height, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/png');
}

export function RegionEditor({ projectId, slideId, initialHtml, check, sync, onClose }: Props) {
  const { message, modal } = App.useApp();
  const path = '/api/courseware/projects/' + encodeURIComponent(projectId) + '/slides/' + encodeURIComponent(slideId);
  const [info, setInfo] = useState<Snapshot>();
  const [undo, setUndo] = useState<Snapshot>();
  const [boxes, setBoxes] = useState<Region[]>([]);
  const [prompt, setPrompt] = useState('');
  const [preview, setPreview] = useState('');
  const [original, setOriginal] = useState(false);
  const [busy, setBusy] = useState('正在读取当前页');
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [stale, setStale] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const task = useRef(false);
  const rect = boxes.length ? asRect(boxes[0]) : undefined;
  useEffect(() => {
    const controller = new AbortController();
    setBusy('正在读取当前页'); setError('');
    void request(path, 'GET', undefined, controller.signal).then(r => {
      if (controller.signal.aborted) return;
      if (!r.digest || !r.version || r.html?.trim() !== initialHtml.trim()) {
        throw new Error('当前画面与已保存版本不同，请先保存或重新载入课件。');
      }
      setInfo(r as Snapshot);
    }).catch(e => { if (!controller.signal.aborted) setError(e.message); })
      .finally(() => { if (!controller.signal.aborted) setBusy(''); });
    return () => controller.abort();
  }, [path, initialHtml, retry]);

  async function run(label: string, action: (current: Snapshot) => Promise<void>) {
    if (!info || busy || task.current || stale) return;
    if (!check(info.html)) { setError('当前页有新改动，请先保存或撤销，再重新框选。'); return; }
    task.current = true; setBusy(label); setError('');
    try { await action(info); }
    catch (reason) { setError((reason as Error).message || '未能完成修改，请重试。'); }
    finally { task.current = false; setBusy(''); }
  }

  function showPreview(image: string) { setOriginal(false); setPreview(image); }
  function finish(before: Snapshot, after: Snapshot) {
    if (!sync(before.html, after.html)) {
      setStale(true); setError('已保存到课件。当前窗口已有其他修改，请核对后重新载入。'); return;
    }
    setInfo(after); showPreview(''); setBoxes([]); setPrompt('');
  }
  async function close() {
    if (task.current) return;
    if ((preview || prompt.trim()) && !stale && !await modal.confirm({
      title: '放弃本次未应用的选区修改？', okText: '放弃修改', cancelText: '继续编辑',
    })) return;
    onClose();
  }
  const disabled = !!busy || stale || !info;
  return <Modal open title="选区编辑" width="min(1180px, 96vw)" footer={null} centered
    mask={{ closable: false }} closable={!task.current} keyboard={!task.current} onCancel={() => void close()}>
    <div className="region-editor">
      <div className="region-editor__stage">
        <SlideDocument html={info?.html ?? initialHtml} title="选区画布" sandboxed />
        {preview && rect && !original && <img src={preview} alt="选区修改预览" style={{
          left: rect.x * 100 + '%', top: rect.y * 100 + '%', width: rect.w * 100 + '%', height: rect.h * 100 + '%',
        }} />}
        {!preview && <RegionMaskOverlay enabled disabled={disabled} regions={boxes} onChange={setBoxes} />}
      </div>
      <div className="region-editor__controls">
        {error && <Alert type="error" title={error} showIcon action={!info &&
          <Button size="small" onClick={() => setRetry(v => v + 1)}>重试</Button>} />}
        {busy && <div role="status"><Spin size="small" /> {busy}</div>}
        {preview ? <>
          <strong>核对选区效果</strong>
          <p>应用后将添加一个局部图片图层。原有文字和矢量图形仍可编辑。</p>
          <Button disabled={disabled} onClick={() => setOriginal(v => !v)}>{original ? '查看修改' : '对比原页'}</Button>
          <Button type="primary" disabled={disabled} onClick={() => void run('正在保存选区', async current => {
            const saved = await request(path + '/region', 'PATCH', {
              digest: current.digest, version: current.version, rect, image: preview,
            });
            setUndo(current); finish(current, saved as Snapshot);
            message.success('已保存选区修改');
          })}>应用选区修改</Button>
          <Button disabled={disabled} onClick={() => showPreview('')}>放弃预览</Button>
        </> : <>
          <strong>{rect ? '已框选一处区域' : '在画面上拖动框选'}</strong>
          <p>拖动选区移动，拖动右下角调整大小。也可以用方向键移动，按住 Shift 调整大小。</p>
          <Button disabled={disabled} onClick={() => setBoxes(rect ? [] : [centeredRegion])}>{rect ? '清除选区' : '选择画面中央'}</Button>
          <Input.TextArea aria-label="局部重绘要求" value={prompt} disabled={disabled} maxLength={3000} rows={4}
            placeholder="描述框内需要修改的画面" onChange={e => setPrompt(e.target.value)} />
          <Button type="primary" disabled={disabled || !rect || !prompt.trim()} onClick={() => void run('正在生成选区预览', async current => {
            if (!rect) return;
            const result = await request(path + '/redraw', 'POST', {
              version: current.version, digest: current.digest, prompt: prompt.trim(), rect,
            });
            showPreview(await cropRegion(result.preview, rect));
          })}>生成局部重绘预览</Button>
          <small>AI 重绘会将本页发送给绘图服务，可能产生费用。替换本地配图无需调用模型。</small>
          <input type="file" hidden ref={fileRef} aria-label="选区配图文件" accept="image/png,image/jpeg,image/webp"
            onChange={e => {
              const file = e.target.files?.[0]; e.target.value = '';
              if (file && rect) void run('正在准备配图', async () => showPreview(await fitPicture(file, rect)));
            }} />
          <Button disabled={disabled || !rect} icon={<PictureOutlined />} onClick={() => fileRef.current?.click()}>替换配图</Button>
          <GalleryPicker disabled={disabled || !rect} onPick={file => run('正在准备配图', async () => {
            if (rect) showPreview(await fitPicture(file, rect));
          })} />
          {undo && <Button disabled={disabled} icon={<UndoOutlined />} onClick={() => void run('正在撤销', async current => {
            const result = await request(path, 'PATCH', { version: current.version, digest: current.digest, restore: undo.version });
            finish(current, { ...undo, version: result.version }); setUndo(undefined); message.success('已撤销选区修改');
          })}>撤销上次选区修改</Button>}
        </>}
        <Space><Button onClick={() => void close()} disabled={task.current}>返回编辑器</Button></Space>
      </div>
    </div>
  </Modal>;
}
