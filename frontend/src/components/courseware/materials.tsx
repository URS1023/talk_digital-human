import { useEffect, useState } from 'react';
import { Alert, App, Button, Checkbox, Empty, Input, Pagination, Select, Space, Upload } from 'antd';
import { PictureOutlined, PlusOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../../api';
import { bananaApi, type BananaPageItem, type BananaProjectItem } from '../banana-slides/types';

export type Illustration = { url: string; book_id?: string; figure_id?: string; image?: string };
export const dragKey = 'application/x-courseware-figure';

export async function readPicture(file: File) {
  if (!/^image\/(png|jpe?g|webp)$/i.test(file.type) || file.size > 16 * 1024 * 1024)
    throw new Error('请选择 16 MB 内的 JPG、PNG 或 WebP 图片');
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('无法读取图片'));
    reader.onload = () => resolve(String(reader.result));
    reader.readAsDataURL(file);
  });
}

export function Figures({ pick, busy, bookId }: { pick: (pic: Illustration) => void; busy: boolean; bookId?: string }) {
  const [books, setBooks] = useState<ApiData[]>([]);
  const [book, setBook] = useState('');
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<ApiData>();
  const [page, setPage] = useState(1);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const { message } = App.useApp();
  useEffect(() => {
    const ac = new AbortController();
    void request('/api/eduslide/projects', 'GET', undefined, ac.signal).then(list => {
      if (ac.signal.aborted) return;
      setBooks(list as ApiData[]); setBook(prev => (list as ApiData[]).some(item => item.id === (prev || bookId)) ? (prev || bookId || '') : list[0]?.id || '');
    }).catch(e => { if (!ac.signal.aborted) setError(e.message); });
    return () => ac.abort();
  }, [retry, bookId]);
  useEffect(() => {
    if (!book) return;
    const ac = new AbortController();
    setResult(undefined); setError('');
    const id = setTimeout(() => {
      void request('/api/eduslide/projects/' + encodeURIComponent(book) + '/figures?page_size=12&page=' + page + '&q=' + encodeURIComponent(query),
        'GET', undefined, ac.signal).then(r => { if (!ac.signal.aborted) setResult(r); })
        .catch(e => { if (!ac.signal.aborted) setError(e.message); });
    }, 200);
    return () => { clearTimeout(id); ac.abort(); };
  }, [book, query, page, retry]);

  return <div className="cw-tools">
    <Upload disabled={busy} accept=".jpg,.jpeg,.png,.webp" showUploadList={false} beforeUpload={file => {
      void readPicture(file).then(image => pick({ image, url: image })).catch(e => message.error(e.message)); return false;
    }}><Button icon={<PictureOutlined />}>插入本地图片</Button></Upload>
    <h3>原书插图</h3>
    {error && <Alert title={error} type="error" action={<Button onClick={() => setRetry(v => v + 1)}>重试</Button>} />}
    {books.length > 0 ? <>
      <Select aria-label="选择教材" value={book} options={books.map(item => ({ value: item.id, label: item.name }))}
        onChange={id => { setBook(id); setPage(1); setQuery(''); }} />
      <Input allowClear placeholder="搜索图注或页码" value={query} onChange={e => { setQuery(e.target.value); setPage(1); }} />
      <p>点击或拖到画布，调整位置和大小后应用。</p>
      <div className="cw-grid">{result?.items.map((item: ApiData) => {
        const pic = { url: item.url, book_id: book, figure_id: item.id };
        return <button key={item.id} type="button" disabled={busy} draggable onDragStart={e => {
          e.dataTransfer.setData(dragKey, JSON.stringify(pic)); e.dataTransfer.effectAllowed = 'copy';
        }} onClick={() => pick(pic)} title={item.caption}>
          <img src={item.url} loading="lazy" alt="" draggable={false} /><span>第 {item.page} 页 · {item.caption || '插图'}</span>
        </button>;
      })}</div>
      {result?.total === 0 && <Empty description="未找到插图，请切换教材或更换关键词" />}
      {result?.total > 12 && <Pagination size="small" simple current={page} total={result?.total} pageSize={12} onChange={setPage} />}
    </> : <a href="/create?mode=textbook">导入教材，提取原书插图</a>}
  </div>;
}

export function NewPages({ insert, busy }: { insert: (values: ApiData) => Promise<boolean>; busy: boolean }) {
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [sources, setSources] = useState<BananaProjectItem[]>([]);
  const [source, setSource] = useState<string>();
  const [pages, setPages] = useState<BananaPageItem[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const { message } = App.useApp();
  useEffect(() => {
    let active = true;
    setError('');
    void bananaApi.listProjects().then(items => {
      if (!active) return;
      const list = items.filter(it => it.completed_image_count > 0);
      setSources(list); setSource(value => value || list[0]?.id);
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [retry]);
  useEffect(() => {
    let active = true;
    setPages([]); setSelected([]);
    if (source) void bananaApi.getProject(source).then(deck => {
      if (active) setPages(deck.pages?.filter(p => p.image_url) || []);
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [source, retry]);

  return <div className="cw-tools">
    <h3>在当前页后插入</h3>
    <Input aria-label="新页标题" maxLength={80} placeholder="新页标题" value={title} onChange={e => setTitle(e.target.value)} />
    <Input.TextArea rows={3} placeholder="输入要点，同时作为初始讲稿" maxLength={3000} value={body} onChange={e => setBody(e.target.value)} />
    <Space wrap>
      <Button disabled={busy || !title.trim()} icon={<PlusOutlined />} onClick={async () => {
        if (await insert({ title: title.trim(), body })) { setTitle(''); setBody(''); }
      }}>矢量页</Button>
      <Upload disabled={busy} accept=".png,.webp,.jpg,.jpeg" showUploadList={false} beforeUpload={file => {
        void readPicture(file).then(image => insert({ title: title || file.name, image })).catch(e => message.error(e.message));
        return false;
      }}><Button icon={<PictureOutlined />}>图片页</Button></Upload>
    </Space>
    <h3>从视觉课件取页</h3>
    {error && <Alert type="error" title={error} action={<Button onClick={() => setRetry(n => n + 1)}>重试</Button>} />}
    {sources.length ? <>
      <Select aria-label="选择视觉课件" value={source} onChange={setSource} options={sources.map(d => ({ label: d.title, value: d.id }))} />
      <div className="cw-grid">{pages.map((p, i) => <label key={p.id}>
        <img loading="lazy" src={p.image_url!} alt={p.title} />
        <Checkbox checked={selected.includes(p.id)} onChange={e => setSelected(old => e.target.checked ? [...old, p.id] : old.filter(id => id !== p.id))}>
          {selected.includes(p.id) ? '顺序 ' + (selected.indexOf(p.id) + 1) : '第 ' + (p.order_index + 1 || i + 1) + ' 页'}
        </Checkbox>
      </label>)}</div>
      <Button type="primary" loading={busy} disabled={!selected.length} onClick={async () => {
        if (await insert({ source_id: source, page_ids: selected })) setSelected([]);
      }}>按所选顺序插入 {selected.length} 页</Button>
    </> : <a href="/create?mode=image2k">创建视觉课件</a>}
  </div>;
}
