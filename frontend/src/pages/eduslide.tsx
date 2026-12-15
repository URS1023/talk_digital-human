import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Checkbox, Collapse, Empty, Image, Input, InputNumber, Pagination, Popconfirm, Progress, Select, Space, Spin, Tabs, Tag, Upload } from 'antd';
import { BookOutlined, DeleteOutlined, FilePdfOutlined, PlusOutlined, ReloadOutlined, SoundOutlined } from '@ant-design/icons';
import { errorText, request, type ApiData } from '../api';
import './eduslide.css';

const base = '/api/eduslide';
const booksApi = base + '/projects';
const active = (status?: string) => status === 'queued' || status === 'running';
const errorMessage = (err: unknown) => (err as Error).message || '操作失败，请稍后重试';
type Summary = { id: string; name: string; page_count: number };
type Chapter = { title: string; start: number; end: number };
type Unit = Chapter & { slide_count: number; minutes: number; instructions: string };
type Book = Summary & { units: Unit[]; jobs: string[]; chapters: Chapter[]; parse?: { status: string; message: string }; warnings?: string[] };
type Figure = { id: string; url: string; caption: string; page: number };
type Option = { id: string; name: string };
type Result = { title: string; slides: number; seconds: number; pptx: string; script: string; plan: string; video: string; subtitles: string; preview: string; project_id?: string; warning?: string; registration_error?: string };
type Job = { id: string; project_id: string; status: string; done: number; total: number; message: string; results: Result[]; archive?: string; cancel_requested: boolean };
const optionItems = (options: Option[]) => options.map(o => ({ label: o.name, value: o.id }));
const asUnit = (chapter: Chapter): Unit => ({ ...chapter, slide_count: 0, minutes: 35, instructions: '' });
function remember(book: string, job = '') {
  const url = new URL(location.href);
  if (book) url.searchParams.set('project', book); else url.searchParams.delete('project');
  if (job) url.searchParams.set('job', job); else url.searchParams.delete('job');
  history.replaceState(history.state, '', url);
}

function Reader({ book, add, disabled }: { book: Book; add: (chapter: Chapter) => void; disabled: boolean }) {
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
      <Pagination simple size="small" current={page} pageSize={1} total={book.page_count} onChange={setPage} />
      <div className="book-excerpt" tabIndex={0}>{text || '正在读取原文…'}</div>
    </> },
    { key: 'figures', label: '原书插图 (' + count + ')', children: <>
      <Input.Search allowClear placeholder="按图注或页码查找" aria-label="搜索原书插图" maxLength={160} onSearch={value => { setSearch(value); setSheet(1); }} />
      {error && <Alert type="warning" title={error} />}
      {figures.length ? <Image.PreviewGroup><div className="book-pictures">{figures.map(f =>
        <figure key={f.id}><Image src={f.url} alt={f.caption || '教材第 ' + f.page + ' 页插图'} loading="lazy" />
          <figcaption>第 {f.page} 页 {f.caption}</figcaption></figure>)}</div></Image.PreviewGroup>
        : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={search ? '没有匹配插图' : '完成深度解析后可查阅原书插图'} />}
      <Pagination simple size="small" hideOnSinglePage current={sheet} total={count} pageSize={6} onChange={setSheet} />
    </> },
  ]} />;
}

function JobOutput({ job, onRefresh, run, working }: { job: Job; onRefresh: () => void; run: (task: () => Promise<void>) => void; working: boolean }) {
  const api = booksApi + '/' + job.project_id + '/jobs/' + job.id;
  return <div className="book-output" aria-live="polite">
    <div className="book-line"><strong>{job.message || '正在准备'}</strong>
      {active(job.status) && <Button disabled={job.cancel_requested || working} danger onClick={() => run(async () => { await request(api + '/cancel', 'POST'); onRefresh(); })}>{job.cancel_requested ? '取消中' : '取消任务'}</Button>}
      {job.archive && <Button href={job.archive}>下载整套课程</Button>}
    </div>
    <Progress percent={Math.round(100 * job.done / Math.max(job.total, 1))} status={job.status === 'failed' ? 'exception' : active(job.status) ? 'active' : undefined} />
    {job.results.map((result, i) => <article className="book-result" key={i}>
      <Image width={144} src={result.preview} alt={result.title + ' 封面'} />
      <div><strong>{result.title}</strong> <span className="subtle">{result.slides} 页{result.seconds > 0 && ' · ' + result.seconds + ' 秒'}</span>
        {result.warning && <p>{result.warning}</p>}{result.registration_error && <p>{result.registration_error}</p>}
        <div><Space wrap size={4}>
          {result.project_id && <>
            <Button type="primary" size="small" href={'/projects/' + result.project_id + '/edit?workspace=studio'}>精修课件</Button>
            <Button size="small" href={'/digital-human?tab=video&source=landppt&project=' + result.project_id}>转视频</Button>
            <Button size="small" href={'/distribution?kind=landppt&id=' + result.project_id}>发布</Button>
          </>}
          {!active(job.status) && <Button type="link" size="small" disabled={working} onClick={() => run(async () => {
            await request(api + '/lessons/' + (i + 1) + '/register', 'POST'); onRefresh();
          })}>{result.project_id ? '恢复到作品库' : '存入作品库'}</Button>}
        </Space></div>
        <Space wrap size={12}><a href={result.pptx}>下载原始 PPTX</a><a href={result.script}>讲稿</a><a href={result.plan}>课程方案</a>
          {result.video && <><a href={result.video} target="_blank" rel="noopener">播放</a><a href={result.video} download>下载视频</a></>}
          {result.subtitles && <a href={result.subtitles}>字幕</a>}</Space>
      </div>
    </article>)}
  </div>;
}

export default function EduSlidePage({ embedded = false }: { data?: ApiData; embedded?: boolean }) {
  const { message, modal } = App.useApp();
  const [books, setBooks] = useState<Summary[]>([]);
  const [bookId, setBookId] = useState(() => new URLSearchParams(location.search).get('project') || '');
  const [book, setBook] = useState<Book | null>(null);
  const [jobId, setJobId] = useState(() => new URLSearchParams(location.search).get('job') || '');
  const [job, setJob] = useState<Job | null>(null);
  const [revision, setRevision] = useState(0);
  const [jobRevision, setJobRevision] = useState(0);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');
  const [units, setUnits] = useState<Unit[]>([]);
  const [selected, setSelected] = useState<number[]>([]);
  const [dirty, setDirty] = useState(false);
  const [parser, setParser] = useState('fast');
  const [mode, setMode] = useState('chapters');
  const [size, setSize] = useState(1);
  const [template, setTemplate] = useState('academic');
  const [style, setStyle] = useState('explain');
  const [video, setVideo] = useState(false);
  const [draft, setDraft] = useState(false);
  const [subtitles, setSubtitles] = useState(true);
  const [useFigures, setUseFigures] = useState(true);
  const [voice, setVoice] = useState('茉莉');
  const [voices, setVoices] = useState<Option[]>([]);
  const [templates, setTemplates] = useState<Option[]>([]);
  const [audio, setAudio] = useState('');
  const [capabilities, setCapabilities] = useState<ApiData>({});
  const initiallyLoaded = useRef('');
  const api = booksApi + '/' + encodeURIComponent(bookId);
  const parsing = active(book?.parse?.status);
  const disabled = working || parsing;
  const generating = active(job?.status);
  const refresh = () => setRevision(n => n + 1);
  const refreshJob = () => setJobRevision(n => n + 1);
  function run(task: () => Promise<void>) {
    setError(''); setWorking(true);
    void task().catch(e => setError(errorMessage(e))).finally(() => setWorking(false));
  }
  function guard(next: () => void) {
    if (dirty) modal.confirm({ title: '当前课次尚未保存', content: '继续将放弃本次改动。', okText: '放弃改动', cancelText: '继续编辑', onOk: next });
    else next();
  }
  function openBook(id: string) {
    initiallyLoaded.current = ''; setDirty(false); setError(''); setBookId(id); setBook(null); setUnits([]); setSelected([]);
    setJob(null); setJobId(''); remember(id); refresh();
  }
  function loadUnits(items: Unit[]) {
    setUnits(items); setSelected(items.map((_, i) => i)); setDirty(false);
  }
  function chooseJob(id: string) { setJob(null); setJobId(id); remember(bookId, id); }
  useEffect(() => {
    const controller = new AbortController();
    const get = (url: string) => request(url, 'GET', undefined, controller.signal);
    void get(booksApi).then(items => { if (!controller.signal.aborted) setBooks(items as Summary[]); })
      .catch(e => { if (!controller.signal.aborted) setError(errorMessage(e)); });
    void get(base + '/creation-options').then(r => { if (!controller.signal.aborted) { setTemplates(r.templates); setVoices(r.voices.mimo); } })
      .catch(e => { if (!controller.signal.aborted) setError(errorMessage(e)); });
    void get(base + '/status').then(r => { if (!controller.signal.aborted) setCapabilities(r); }).catch(() => {});
    return () => controller.abort();
  }, [revision]);
  useEffect(() => {
    if (!bookId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function load() {
      try {
        const item = await request(api, 'GET', undefined, controller.signal) as Book;
        if (controller.signal.aborted) return;
        setBook(item);
        if (initiallyLoaded.current !== item.id) {
          initiallyLoaded.current = item.id; loadUnits(item.units || []);
          const fromUrl = new URLSearchParams(location.search).get('job') || '';
          if (fromUrl && !item.jobs.includes(fromUrl)) setError('所选任务不存在或无权访问。');
          else setJobId(fromUrl || item.jobs.at(-1) || '');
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
  useEffect(() => () => { if (audio) URL.revokeObjectURL(audio); }, [audio]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  function upload(file: File) {
    guard(() => run(async () => {
      if (file.size > 150 * 1024 * 1024 || !file.name.toLowerCase().endsWith('.pdf')) throw new Error('请选择不超过 150 MB 的 PDF 教材。');
      const form = new FormData(); form.append('file', file); form.append('parser', parser);
      const response = await fetch(booksApi, { method: 'POST', body: form, credentials: 'same-origin' });
      const value = await response.json();
      if (!response.ok) throw new Error(errorText(value.detail));
      openBook(value.id);
    }));
    return false;
  }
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
  async function generate() {
    await save();
    const value = await request(api + '/generate', 'POST', { units: units.filter((_, i) => selected.includes(i)), template,
      teaching_style: style, subtitles, draft, video: video && capabilities.tts?.configured !== false, tts: { voice }, use_figures: useFigures });
    setBook(prev => prev ? { ...prev, jobs: [...prev.jobs, value.id] } : null);
    chooseJob(value.id); setJob(value as Job); message.success('已开始生成，离开页面后可在教材中查看结果。');
  }
  async function preview() {
    const response = await fetch(base + '/voice-preview', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ voice }) });
    if (!response.ok) throw new Error(errorText((await response.json()).detail));
    setAudio(URL.createObjectURL(await response.blob()));
  }
  return <div className={'book-workspace' + (embedded ? ' book-embedded' : '')}>
    <div className="book-line">
      <div>{embedded ? <h2>教材拆章</h2> : <h1>教材拆章</h1>}<span className="subtle">按章节或页码编排课程，每节课单独保存到作品库。</span></div>
      <Space wrap><Button href="/projects?tab=textbooks" icon={<BookOutlined />}>我的教材</Button>
        <Button disabled={working} icon={<ReloadOutlined />} onClick={() => { setError(''); refresh(); refreshJob(); }}>刷新</Button></Space>
    </div>
    {error && <Alert type="error" showIcon title={error} closable onClose={() => setError('')} />}
    <div className="book-grid">
      <aside className="book-panel">
        <h3>选择教材</h3>
        <Select aria-label="打开已有教材" placeholder="打开已有教材" showSearch optionFilterProp="label" value={bookId || undefined}
          disabled={working} options={books.map(b => ({ label: b.name, value: b.id }))} onChange={id => guard(() => openBook(id))} />
        <Select aria-label="教材解析方式" value={parser} disabled={working} onChange={setParser}
          options={[{ value: 'fast', label: '快速提取 · 文字版 PDF' }, { value: 'mineru', label: '深度解析 · 扫描件、公式与原图' }]} />
        <Upload.Dragger accept=".pdf,application/pdf" maxCount={1} disabled={working} showUploadList={false} beforeUpload={upload}>
          <FilePdfOutlined style={{ fontSize: 27, color: 'var(--lp-info)' }} />
          <p>拖入或选择 PDF 教材</p><span className="subtle">最大 150 MB</span>
        </Upload.Dragger>
        {parser === 'mineru' && capabilities.mineru?.reachable === false && <Alert type="warning" title="深度解析暂不可用，可先快速提取文字。" />}
        {book && <>
          <div className="book-line"><strong>{book.page_count} 页 · {book.chapters.length} 章</strong>
            <Popconfirm title="删除这本教材和生成记录？" description="已转入作品库的课件会保留。" okText="删除" cancelText="取消"
              onConfirm={() => run(async () => { await request(api, 'DELETE'); openBook(''); })}>
              <Button danger type="text" disabled={disabled || generating} icon={<DeleteOutlined />} aria-label="删除教材" /></Popconfirm></div>
          {book.parse && <Alert showIcon title={book.parse.message} type={parsing ? 'info' : book.parse.status === 'completed' ? 'success' : 'warning'} />}
          {book.warnings?.map((w, i) => <span key={i} className="subtle">{w}</span>)}
          <Button loading={parsing} disabled={disabled || generating} onClick={() => run(async () => { await request(api + '/parse', 'POST'); refresh(); })}>
            {book.parse ? '重新深度解析' : '深度解析并提取插图'}</Button>
          <Reader book={book} key={book.id} add={add} disabled={disabled || units.length >= 300} />
        </>}
      </aside>
      <section className="book-content">
        {!book ? <div className="book-panel book-empty"><Spin spinning={working || (!!bookId && !error)}>
          <Empty description={bookId ? error ? '无法打开这本教材，请重新选择。' : '正在读取教材…' : '先上传或选择一本教材，再划分课次。'} /></Spin></div> : <>
          <div className="book-panel">
            <div className="book-line"><h3>{book.name}</h3>{dirty && <Tag color="warning">课次尚未保存</Tag>}</div>
            <Space wrap><Select aria-label="课次划分方式" value={mode} onChange={setMode} disabled={disabled}
              options={[{ value: 'chapters', label: '每课章节数', disabled: !book.chapters.length }, { value: 'pages', label: '每课页数' }, { value: 'count', label: '平均分课数' }]} />
              <InputNumber aria-label="划分数量" min={1} max={2000} precision={0} value={size} onChange={v => setSize(v || 1)} />
              <Button type="primary" disabled={disabled} onClick={split}>{units.length ? '重新划分' : '划分课次'}</Button>
              <Button icon={<PlusOutlined />} disabled={disabled || units.length >= 300} onClick={() => add({ title: '第 ' + (units.length + 1) + ' 课', start: 1, end: book.page_count })}>手动添加</Button>
            </Space>
            {units.length > 0 && <>
              <div className="book-line"><Checkbox checked={selected.length === units.length} indeterminate={!!selected.length && selected.length < units.length}
                onChange={e => setSelected(e.target.checked ? units.map((_, i) => i) : [])}>选中 {selected.length} / {units.length} 课</Checkbox>
                <Button disabled={disabled} onClick={() => run(async () => { await save(); message.success('课次已保存'); })}>保存课次</Button></div>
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
                  <Button type="link" danger disabled={disabled} onClick={() => {
                    setUnits(units.filter((_, n) => n !== i)); setSelected(selected.filter(n => n !== i).map(n => n > i ? n - 1 : n)); setDirty(true);
                  }}>移除本课</Button>
                </div>,
              }))} /></div>
            </>}
          </div>
          {units.length > 0 && <div className="book-panel"><h3>生成设置</h3>
            <Space wrap><Select aria-label="课件模板" value={template} options={optionItems(templates)} onChange={setTemplate} />
              <Select aria-label="教学方式" value={style} onChange={setStyle} options={[{ value: 'explain', label: '知识讲解' }, { value: 'case', label: '案例教学' }, { value: 'socratic', label: '启发式提问' }]} />
              <Checkbox checked={useFigures} onChange={e => setUseFigures(e.target.checked)}>使用原书插图</Checkbox>
              <Checkbox checked={draft} onChange={e => setDraft(e.target.checked)}>本地草稿</Checkbox>
              {capabilities.tts?.configured !== false &&
                <Checkbox checked={video} onChange={e => setVideo(e.target.checked)}>同时生成配音视频</Checkbox>}
            </Space>
            {capabilities.llm?.configured === false && !draft && <Alert type="info" title="智能编写暂未启用，可勾选本地草稿直接生成课件。" />}
            {capabilities.tts?.configured === false && <Alert type="info" showIcon title="教材批量配音未启用"
              description="课件和逐页讲稿可正常生成。完成后点击课次旁的「转视频」，即可在演播室选择配音和讲师。" />}
            {video && capabilities.tts?.configured !== false && <Space wrap><Select aria-label="配音音色" value={voice} options={optionItems(voices)} onChange={v => { setVoice(v); setAudio(''); }} />
              <Button disabled={working} icon={<SoundOutlined />} onClick={() => run(preview)}>试听</Button>
              <Checkbox checked={subtitles} onChange={e => setSubtitles(e.target.checked)}>生成字幕</Checkbox>
              {audio && <audio controls autoPlay src={audio} />}</Space>}
            <Button type="primary" size="large" loading={working} disabled={disabled || generating || !selected.length} onClick={() => run(generate)}>生成选中的 {selected.length} 节课</Button>
          </div>}
          {book.jobs.length > 0 && <div className="book-panel">
            <div className="book-line"><h3>生成记录</h3><Select aria-label="选择生成任务" value={jobId || undefined} onChange={chooseJob}
              options={book.jobs.map((id, i) => ({ label: '第 ' + (i + 1) + ' 次生成', value: id })).reverse()} /></div>
            {job && <JobOutput job={job} working={working} run={run} onRefresh={refreshJob} />}
          </div>}
        </>}
      </section>
    </div>
  </div>;
}
