import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Checkbox, Collapse, Drawer, Empty, Input, InputNumber, Popconfirm, Select, Space, Spin, Tag } from 'antd';
import { BookOutlined, DeleteOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons';
import { request } from '../api';
import type { Job } from './textbook-jobs';
import '../components/ambient-wizard.css';
import './eduslide.css';

const Start = lazy(() => import('./textbook-start'));
const Reader = lazy(() => import('./textbook-reader'));
const Review = lazy(() => import('./textbook-review'));
const base = '/api/eduslide';
const booksApi = base + '/projects';
const active = (status?: string) => status === 'queued' || status === 'running';
const errorMessage = (err: unknown) => (err as Error).message || '操作失败，请稍后重试';
export type Summary = { id: string; name: string; page_count: number };
export type Chapter = { title: string; start: number; end: number };
export type Unit = Chapter & { slide_count: number; minutes: number; instructions: string };
export type Book = Summary & { units: Unit[]; jobs: string[]; chapters: Chapter[]; parse?: { status: string; message: string }; warnings?: string[] };
const asUnit = (chapter: Chapter): Unit => ({ ...chapter, slide_count: 0, minutes: 35, instructions: '' });

async function getJobForRetry(api: string, id: string, signal: AbortSignal) {
  const value = await request(api + '/jobs/' + encodeURIComponent(id), 'GET', undefined, signal) as Job;
  if (active(value.status) || value.recoverable_lesson || !value.units?.length || value.done >= value.units.length)
    throw new Error('原任务状态已变化，请从生成记录重新选择。');
  return value;
}

export default function EduSlidePage() {
  const bookId = new URLSearchParams(location.search).get('project');
  if (!bookId) return <Suspense fallback={<Spin />}><Start /></Suspense>;
  return <TextbookPlan bookId={bookId} />;
}

function TextbookPlan({ bookId }: { bookId: string }) {
  const { message, modal } = App.useApp();
  const [reading, setReading] = useState(false);
  const [review, setReview] = useState(false);
  const submitted = useRef(false);
  const [book, setBook] = useState<Book | null>(null);
  const retryId = new URLSearchParams(location.search).get('retry');
  const [jobId, setJobId] = useState('');
  const [retry, setRetry] = useState<Job>();
  const [job, setJob] = useState<Job | null>(null);
  const [revision, setRevision] = useState(0);
  const [jobRevision, setJobRevision] = useState(0);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');
  const [units, setUnits] = useState<Unit[]>([]);
  const [selected, setSelected] = useState<number[]>([]);
  const [dirty, setDirty] = useState(false);
  const [mode, setMode] = useState('chapters');
  const [size, setSize] = useState(1);
  const initiallyLoaded = useRef('');
  const api = booksApi + '/' + encodeURIComponent(bookId);
  const parsing = active(book?.parse?.status);
  const disabled = working || parsing;
  const generating = !!jobId && (!job || active(job.status));
  const refresh = () => setRevision(n => n + 1);
  const refreshJob = () => setJobRevision(n => n + 1);
  function run(task: () => Promise<void>) {
    setError(''); setWorking(true);
    void task().catch(e => setError(errorMessage(e))).finally(() => setWorking(false));
  }
  function loadUnits(items: Unit[], initial = false) {
    const params = new URLSearchParams(location.search);
    const indices = items.map((_, i) => i);
    const scope = new Set(params.get('lessons')?.split(','));
    const restored = initial && params.has('lessons') ? indices.filter(i => scope.has(String(i + 1))) : indices;
    setUnits(items); setSelected(restored); setDirty(false);
    setReview(initial && params.get('step') === 'review' && params.has('lessons') && !!restored.length);
  }
  function showReview(next: boolean) {
    const url = new URL(location.href);
    if (next) {
      url.searchParams.set('step', 'review');
      url.searchParams.set('lessons', selected.map(i => i + 1).join(','));
      history.pushState({ textbookReview: true }, '', url);
    } else {
      url.searchParams.delete('step'); url.searchParams.delete('lessons');
      history.replaceState(null, '', url);
    }
    setReview(next);
    window.scrollTo(0, 0);
  }
  useEffect(() => {
    const restoreStep = () => {
      const params = new URLSearchParams(location.search);
      setReview(params.get('step') === 'review' && params.has('lessons') && !!selected.length);
    };
    window.addEventListener('popstate', restoreStep);
    return () => window.removeEventListener('popstate', restoreStep);
  }, [selected]);
  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    async function load() {
      try {
        const item = await request(api, 'GET', undefined, controller.signal) as Book;
        if (controller.signal.aborted) return;
        setBook(item);
        setJobId(item.jobs.at(-1) || '');
        if (initiallyLoaded.current !== item.id) {
          if (retryId) {
            if (!item.jobs.includes(retryId)) throw new Error('找不到原任务，请从生成记录重新选择。');
            const past = await getJobForRetry(api, retryId, controller.signal);
            if (controller.signal.aborted) return;
            setRetry(past); loadUnits(past.units!.slice(past.done), true);
          } else loadUnits(item.units || [], true);
          initiallyLoaded.current = item.id;
          setMode(item.chapters.length ? 'chapters' : 'pages');
        }
        if (active(item.parse?.status)) timer = window.setTimeout(load, 2500);
      } catch (e) { if (!controller.signal.aborted) setError(errorMessage(e)); }
    }
    void load();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [api, bookId, revision]);
  useEffect(() => {
    if (!bookId || !jobId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function check() {
      try {
        const item = await request(api + '/jobs/' + encodeURIComponent(jobId), 'GET', undefined, controller.signal) as Job;
        if (controller.signal.aborted) return;
        setJob(item);
        if (active(item.status)) timer = window.setTimeout(check, 2000);
      } catch (e) { if (!controller.signal.aborted) setError(errorMessage(e)); }
    }
    void check();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [api, bookId, jobId, jobRevision]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { if (submitted.current) return; e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  function add(chapter: Chapter) {
    setSelected([...selected, units.length]); setUnits([...units, asUnit(chapter)]); setDirty(true);
  }
  function edit(index: number, fields: Partial<Unit>) {
    setUnits(prev => prev.map((u, i) => i === index ? { ...u, ...fields } : u)); setDirty(true);
  }
  function split() {
    const execute = () => run(async () => loadUnits(await request(api + '/split', 'POST', { mode, size }) as Unit[]));
    if (units.length) modal.confirm({ title: '重新划分将替换当前课次', content: '已生成的课件和历史任务都会保留。', okText: '重新划分', cancelText: '保留课次', onOk: execute });
    else execute();
  }
  async function save() {
    await request(api + '/units', 'PUT', units); setDirty(false);
  }
  async function prepare() {
    if (!retry && dirty) await save();
    showReview(true);
  }
  async function generate(options: object) {
    const value = await request(api + '/generate', 'POST', options);
    submitted.current = true; setDirty(false);
    location.assign('/eduslide/jobs?project=' + encodeURIComponent(bookId) + '&job=' + encodeURIComponent(value.id));
  }
  const records = '/eduslide/jobs?project=' + encodeURIComponent(bookId);
  const blocked = disabled || generating || !selected.length || (!!retryId && !retry);
  return <div data-unsaved={dirty} className="book-workspace book-plan ac-wizard-wrap">
    <div className="ac-ambient-bg" aria-hidden="true">
      <div className="ac-ambient-blob ac-ambient-blob--blue" />
      <div className="ac-ambient-blob ac-ambient-blob--pink" />
      <div className="ac-ambient-blob ac-ambient-blob--purple" />
      <div className="ac-glass-ring ac-glass-ring--left" />
      <div className="ac-glass-ring ac-glass-ring--right" />
    </div>
    <div className="book-line">
      <div><h1>{review ? '核对生成范围' : retryId ? '核对剩余课次' : '编排课次'}</h1><span className="subtle">{book?.name}</span></div>
      <Space wrap>
        {book && book.jobs.length > 0 && <Button href={records}>生成记录 · {book.jobs.length}</Button>}
        {!review && <Button href="/eduslide" icon={<BookOutlined />}>选择教材</Button>}
        <Button disabled={working} icon={<ReloadOutlined />} onClick={() => { setError(''); refresh(); refreshJob(); }}>刷新</Button>
      </Space>
    </div>
    {error && <Alert type="error" showIcon title={error} closable onClose={() => setError('')} />}
    {!book ? error ? <Empty description="无法打开这本教材，请重新选择。" /> : <Spin /> : <>
      {retry && <Alert type="info" title={'仅准备原任务未完成的 ' + (retry.total - retry.done) + ' 课'} description="本次修改只用于新任务，原课次安排和历史记录都会保留。" />}
      {generating && <Alert type="info" title={job?.message || '正在核对最近任务'} action={<Button href={records}>查看进度</Button>} />}
      {!retryId && !review && job && ['failed', 'interrupted', 'cancelled'].includes(job.status) && <Alert type="warning" showIcon
        title={'上次生成未完成 · 已完成 ' + job.done + ' / ' + job.total + ' 课'}
        description={job.recoverable_lesson ? '第 ' + job.recoverable_lesson + ' 课已保留讲稿，可直接恢复，无需重新编写。' : job.message}
        action={<Button href={records + '&job=' + encodeURIComponent(job.id)}>{job.recoverable_lesson ? '查看恢复方案' : '查看未完成课次'}</Button>} />}
      {review ? <Suspense fallback={<Spin />}><Review units={units.filter((_, i) => selected.includes(i))} initial={retry?.options}
        disabled={blocked} working={working} run={run} submit={generate} back={() => showReview(false)} /></Suspense> : <>
      <div className="book-panel">
        <div className="book-line"><strong>{book.page_count} 页 · {book.chapters.length} 章</strong>
          <Button icon={<BookOutlined />} onClick={() => setReading(true)}>查阅原文与插图</Button></div>
        {book.parse && book.parse.status !== 'completed' && <Alert showIcon title={book.parse.message} type={parsing ? 'info' : 'warning'} />}
        {book.warnings?.map((w, i) => <span key={i} className="subtle">{w}</span>)}
        <Drawer title="教材原文与插图" size={Math.min(640, window.innerWidth)} open={reading} onClose={() => setReading(false)} destroyOnHidden>
          {reading && <Suspense fallback={<Spin />}><Reader book={book} key={book.id} add={chapter => { add(chapter); message.success('已加入课次'); }}
            disabled={disabled || units.length >= 300 || !!retryId} /></Suspense>}
        </Drawer>
            <div className="book-line"><h3>课次安排</h3>{dirty && <Tag color="warning">课次尚未保存</Tag>}</div>
            {!retryId && <Space wrap><Select aria-label="课次划分方式" value={mode} onChange={setMode} disabled={disabled}
              options={[{ value: 'chapters', label: '每课章节数', disabled: !book.chapters.length }, { value: 'pages', label: '每课页数' }, { value: 'count', label: '平均分课数' }]} />
              <InputNumber aria-label="划分数量" min={1} max={2000} precision={0} value={size} onChange={v => setSize(v || 1)} />
              <Button type="primary" disabled={disabled || !!retry} onClick={split}>{units.length ? '重新划分' : '划分课次'}</Button>
              <Button icon={<PlusOutlined />} disabled={disabled || units.length >= 300} onClick={() => add({ title: '第 ' + (units.length + 1) + ' 课', start: 1, end: book.page_count })}>手动添加</Button>
            </Space>}
            {units.length > 0 && <>
              <div className="book-line"><Checkbox checked={selected.length === units.length} indeterminate={!!selected.length && selected.length < units.length}
                onChange={e => setSelected(e.target.checked ? units.map((_, i) => i) : [])}>选中 {selected.length} / {units.length} 课</Checkbox>
                {!retryId && <Button disabled={disabled} onClick={() => run(async () => { await save(); message.success('课次已保存'); })}>保存课次</Button>}</div>
              <div className="book-units"><Collapse size="small" defaultActiveKey={['0']} items={units.map((u, i) => ({
                key: String(i), label: u.title + ' · 第 ' + u.start + '–' + u.end + ' 页',
                extra: <Checkbox aria-label={'选择第 ' + (i + 1) + ' 课'} checked={selected.includes(i)} onClick={e => e.stopPropagation()}
                  onChange={e => setSelected(e.target.checked ? [...selected, i] : selected.filter(n => n !== i))} />,
                children: <div className="book-unit">
                  <Input disabled={disabled} value={u.title} maxLength={160} aria-label="课次名称" onChange={e => edit(i, { title: e.target.value })} />
                  <Space wrap>{([['start', '起始页', book.page_count], ['end', '结束页', book.page_count], ['slide_count', '课件页数', 80], ['minutes', '分钟', 120]] as const).map(([field, label, max]) =>
                    <label key={field}>{label} <InputNumber disabled={disabled} aria-label={label} min={field === 'start' || field === 'end' ? 1 : 0} max={max} precision={0} value={u[field]} onChange={n => edit(i, { [field]: n ?? 0 })} /></label>)}</Space>
                  <span className="subtle">课件页数填 0 自动安排，或指定 2–80 页。分钟填 0 表示不限时长。</span>
                  <Input.TextArea disabled={disabled} value={u.instructions} maxLength={4000} autoSize={{ minRows: 2, maxRows: 6 }} placeholder="本课重点、教学要求或案例" aria-label="本课教学要求" onChange={e => edit(i, { instructions: e.target.value })} />
                  <Button type="link" danger disabled={disabled || units.length === 1 || !!retryId} onClick={() => {
                    setUnits(units.filter((_, n) => n !== i)); setSelected(selected.filter(n => n !== i).map(n => n > i ? n - 1 : n)); setDirty(true);
                  }}>移除本课</Button>
                </div>,
              }))} /></div>
            </>}
          </div>
      {!!units.length && <Button size="large" type="primary" disabled={blocked} loading={working} onClick={() => run(prepare)}>
        核对生成设置 · {selected.length} 课</Button>}
      {!retryId && <Collapse ghost items={[{ key: 'manage', label: '解析与教材管理', children: <Space wrap>
        {book.parse && <span>{book.parse.message}</span>}
        <Button loading={parsing} disabled={disabled || generating} onClick={() => run(async () => { await request(api + '/parse', 'POST'); refresh(); })}>
          {book.parse ? '重新深度解析' : '深度解析并提取插图'}</Button>
        <Popconfirm title="删除这本教材和生成记录？" description="已转入作品库的课件会保留。" okText="删除" cancelText="取消"
          onConfirm={() => run(async () => { await request(api, 'DELETE'); submitted.current = true; location.replace('/library/textbooks'); })}>
          <Button danger disabled={disabled || generating} icon={<DeleteOutlined />}>删除教材</Button>
        </Popconfirm>
      </Space> }]} />}
      </>}
    </>}
  </div>;
}
