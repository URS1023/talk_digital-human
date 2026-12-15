import { useEffect, useState } from 'react';
import { Alert, Button, Empty, Input, Modal, Pagination, Spin } from 'antd';
import { PictureOutlined, ReloadOutlined } from '@ant-design/icons';
import { request } from '../api';
import { imageEndpoint } from './images';
import './gallery-picker.css';

type Asset = { image_id: string; filename?: string; title?: string; width?: number; height?: number };
type Props = {
  onPick: (file: File) => void | Promise<void>;
  disabled?: boolean;
  studioLink?: boolean;
  small?: boolean;
  label?: string;
};

export async function pictureFile(url: string, name: string) {
  const response = await fetch(url, { credentials: 'same-origin' });
  if (!response.ok) throw new Error('图片已移除或无权访问，请刷新后重新选择。');
  const blob = await response.blob();
  if (!/^image\/(jpeg|png|webp)$/i.test(blob.type) || blob.size > 16 * 1024 * 1024 || !blob.size) {
    throw new Error('请选择 16 MB 以内的 JPG、PNG 或 WebP 图片。');
  }
  const filename = name.replace(/[\\/:*?"<>|\s]/g, '_').slice(0, 72) || '素材';
  return new File([blob], filename + '.' + blob.type.split('/')[1], { type: blob.type });
}

export function GalleryPicker({ onPick, disabled, studioLink = true, small, label = '从图床选择' }: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [items, setItems] = useState<Asset[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [fetching, setFetching] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setLoading(true); setError('');
    const timer = window.setTimeout(async () => {
      try {
        const params = new URLSearchParams({ search: query.trim(), page: String(page), per_page: '12', sort: 'created_desc' });
        const data = await request('/api/image/gallery/list?' + params, 'GET', undefined, controller.signal);
        if (controller.signal.aborted) return;
        const values = (data.images || []) as Asset[];
        setItems(values.filter(item => /^[\w.-]+$/.test(item.image_id) && !item.image_id.includes('..')));
        setTotal(data.pagination?.total_count ?? values.length);
      } catch {
        if (!controller.signal.aborted) { setItems([]); setTotal(0); setError('未能读取图床，请稍后刷新。'); }
      } finally { if (!controller.signal.aborted) setLoading(false); }
    }, query ? 220 : 0);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [open, query, page, revision]);

  async function select(item: Asset) {
    if (fetching || loading || disabled) return;
    setFetching(item.image_id); setError('');
    try {
      const file = await pictureFile(imageEndpoint('download', item.image_id), item.title || '图床素材');
      await onPick(file); setOpen(false);
    } catch (e) { setError((e as Error).message || '未能读取图片，请重试。'); }
    finally { setFetching(''); }
  }
  return <>
    <Button size={small ? 'small' : 'middle'} disabled={disabled} icon={<PictureOutlined />}
      onClick={() => { setPage(1); setQuery(''); setItems([]); setOpen(true); }}>{label}</Button>
    <Modal title="选择图床图片" open={open} width={760} centered footer={null} keyboard={!fetching}
      mask={{ closable: !fetching }} closable={!fetching} onCancel={() => !fetching && setOpen(false)}>
      <section className="gallery-picker" aria-busy={loading || !!fetching}>
        <div className="gallery-picker__bar">
          <Input type="search" aria-label="搜索图床图片" placeholder="搜索标题、标签" allowClear value={query}
            disabled={!!fetching} onChange={e => { setQuery(e.target.value); setPage(1); }} />
          <Button aria-label="刷新图床" icon={<ReloadOutlined />} disabled={!!fetching} onClick={() => setRevision(n => n + 1)} />
          {studioLink && <Button href="/image-studio" target="_blank" rel="noopener">AI 生图台</Button>}
        </div>
        {error && <Alert type="error" showIcon title={error} />}
        {loading ? <div role="status"><Spin size="small" /> 正在读取图床</div> :
          !items.length && !error ? <Empty description={query ? '未找到匹配的图片' : '图床暂无图片，可先上传或生成图片'} /> :
          <div className="gallery-picker__items">{items.map(item => {
            const title = item.title || item.filename || '未命名图片';
            return <button key={item.image_id} type="button" aria-label={'使用图片 ' + title} title={title}
              disabled={!!fetching || disabled} onClick={() => void select(item)}>
              <img src={imageEndpoint('thumbnail', item.image_id)} alt="" loading="lazy" />
              <span>{fetching === item.image_id ? '正在读取…' : title}</span>
            </button>;
          })}</div>}
        {total > 12 && <Pagination current={page} total={total} size="small" simple pageSize={12}
          disabled={!!fetching} onChange={setPage} showSizeChanger={false} />}
      </section>
    </Modal>
  </>;
}
