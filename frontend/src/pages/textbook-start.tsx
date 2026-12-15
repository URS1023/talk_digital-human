import { useEffect, useState } from 'react';
import { Alert, Button, Select, Upload } from 'antd';
import { BookOutlined, FilePdfOutlined } from '@ant-design/icons';
import { errorText, request, type ApiData } from '../api';
import type { Summary } from './eduslide';

const booksApi = '/api/eduslide/projects';

export default function TextbookStart() {
  const [books, setBooks] = useState<Summary[]>([]);
  const [working, setWorking] = useState(false);
  const [parser, setParser] = useState('fast');
  const [capabilities, setCapabilities] = useState<ApiData>({});
  const [error, setError] = useState('');
  const open = (id: string) => location.assign('/eduslide?project=' + encodeURIComponent(id));
  useEffect(() => {
    const controller = new AbortController();
    void request(booksApi, 'GET', undefined, controller.signal)
      .then(items => { if (!controller.signal.aborted) setBooks(items as Summary[]); })
      .catch(e => { if (!controller.signal.aborted) setError(e.message); });
    void request('/api/eduslide/status', 'GET', undefined, controller.signal)
      .then(data => { if (!controller.signal.aborted) setCapabilities(data); }).catch(() => {});
    return () => controller.abort();
  }, []);
  async function upload(file: File) {
    setWorking(true); setError('');
    try {
      if (file.size > 150 * 1024 * 1024 || !file.name.toLowerCase().endsWith('.pdf')) throw new Error('请选择不超过 150 MB 的 PDF 教材。');
      const form = new FormData(); form.append('file', file); form.append('parser', parser);
      const response = await fetch(booksApi, { method: 'POST', body: form, credentials: 'same-origin' });
      const value = await response.json();
      if (!response.ok) throw new Error(errorText(value.detail));
      open(value.id);
    } catch (err) { setError((err as Error).message); setWorking(false); }
    return false;
  }
  return <section className="book-workspace book-start">
    <div className="book-line"><h1>教材拆章</h1><Button href="/library/textbooks" icon={<BookOutlined />}>我的教材</Button></div>
    {error && <Alert type="error" showIcon title={error} />}
    <div className="book-panel"><h3>上传新教材</h3>
        <Select aria-label="教材解析方式" value={parser} disabled={working} onChange={setParser}
          options={[{ value: 'fast', label: '快速提取 · 文字版 PDF' }, { value: 'mineru', label: '深度解析 · 扫描件、公式与原图' }]} />
        <Upload.Dragger accept=".pdf,application/pdf" maxCount={1} disabled={working} showUploadList={false} beforeUpload={file => { void upload(file); return false; }}>
          <FilePdfOutlined style={{ fontSize: 27, color: 'var(--lp-info)' }} />
          <p>{working ? '正在上传教材…' : '拖入或选择 PDF 教材'}</p><span className="subtle">最大 150 MB</span>
        </Upload.Dragger>
        {parser === 'mineru' && capabilities.mineru?.reachable === false && <Alert type="warning" title="深度解析暂不可用，可先快速提取文字。" />}
    </div>
    {!!books.length && <div className="book-panel"><h3>继续编排</h3>
      <Select aria-label="打开已有教材" placeholder="搜索并打开已有教材" showSearch optionFilterProp="label"
        disabled={working} options={books.map(b => ({ label: b.name, value: b.id }))} onChange={open} />
    </div>}
  </section>;
}
