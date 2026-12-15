import { useEffect, useState } from 'react';
import { Alert, Button, Empty, Image, Input, Pagination, Tabs } from 'antd';
import { request } from '../api';
import type { Book, Chapter } from './eduslide';

const booksApi = '/api/eduslide/projects';
const errorMessage = (err: unknown) => (err as Error).message || '教材读取失败';
type Figure = { id: string; url: string; caption: string; page: number };

export default function Reader({ book, add, disabled }: { book: Book; add: (chapter: Chapter) => void; disabled: boolean }) {
  const [page, setPage] = useState(1);
  const [text, setText] = useState('');
  const [figures, setFigures] = useState<Figure[]>([]);
  const [count, setCount] = useState(0);
  const [sheet, setSheet] = useState(1);
  const [search, setSearch] = useState('');
  const [error, setError] = useState('');
  const api = booksApi + '/' + book.id;
  useEffect(() => {
    const controller = new AbortController();
    setText('');
    void request(api + '/page/' + page, 'GET', undefined, controller.signal).then(data => {
      if (!controller.signal.aborted) setText(data.text || '本页没有可读文字，可尝试深度解析。');
    }).catch(e => { if (!controller.signal.aborted) setText(errorMessage(e)); });
    return () => controller.abort();
  }, [api, page, book.parse?.status]);
  useEffect(() => {
    const controller = new AbortController();
    setError('');
    void request(api + '/figures?page_size=6&page=' + sheet + '&q=' + encodeURIComponent(search), 'GET', undefined, controller.signal)
      .then(data => { if (!controller.signal.aborted) { setFigures(data.items); setCount(data.total); } })
      .catch(e => { if (!controller.signal.aborted) setError(errorMessage(e)); });
    return () => controller.abort();
  }, [api, sheet, search, book.parse?.status]);
  return <Tabs size="small" items={[
    { key: 'text', label: '原文与章节', children: <>
      {!!book.chapters.length && <div className="book-chapters">{book.chapters.map((chapter, i) =>
        <div key={i}><Button type="text" title={chapter.title} onClick={() => setPage(chapter.start)}>{chapter.title}</Button>
          <Button size="small" type="link" disabled={disabled} onClick={() => add(chapter)}>加入课次</Button></div>)}</div>}
      <Pagination simple showSizeChanger={false} size="small" current={page} pageSize={1} total={book.page_count} onChange={setPage} />
      <div className="book-excerpt" tabIndex={0}>{text || '正在读取原文…'}</div>
    </> },
    { key: 'figures', label: '原书插图 (' + count + ')', children: <>
      <Input.Search allowClear placeholder="按图注或页码查找" aria-label="搜索原书插图" maxLength={160} onSearch={value => { setSearch(value); setSheet(1); }} />
      {error && <Alert type="warning" title={error} />}
      {figures.length ? <Image.PreviewGroup><div className="book-pictures">{figures.map(f =>
        <figure key={f.id}><Image src={f.url} alt={f.caption || '教材第 ' + f.page + ' 页插图'} loading="lazy" />
          <figcaption>第 {f.page} 页 {f.caption}</figcaption></figure>)}</div></Image.PreviewGroup>
        : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={search ? '没有匹配插图' : '完成深度解析后可查阅原书插图'} />}
      <Pagination simple showSizeChanger={false} size="small" hideOnSinglePage current={sheet} total={count} pageSize={6} onChange={setSheet} />
    </> },
  ]} />;
}
