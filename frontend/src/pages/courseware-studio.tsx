import { useEffect, useRef, useState, type CSSProperties, type PointerEvent } from 'react';
import { Alert, App, Button, Dropdown, Empty, Input, Modal, Popconfirm, Segmented, Space, Spin, Tag } from 'antd';
import { ArrowLeftOutlined, CheckOutlined, DownloadOutlined, EditOutlined, MoreOutlined, HistoryOutlined, RedoOutlined, ShareAltOutlined, VideoCameraOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { asRect, asRegion, centeredRegion, cropRegion, RegionMaskOverlay } from '../components/region-mask-overlay';
import { fitPicture } from '../components/region-editor';
import { GalleryPicker } from '../components/gallery-picker';
import { SlideDocument } from '../components/slide-document';
import { Figures, NewPages, dragKey, readPicture, type Illustration } from '../components/courseware/materials';
import PageTools, { type PageTool } from '../components/courseware/page-tools';
import './courseware-studio.css';

type Rect = { x: number; y: number; w: number; h: number };
type Line = Rect & { text: string; confidence: number; suggestion?: string };
type Slide = { id: string; index: number; kind: string; title: string; script: string; digest: string };
type Info = { artwork_id?: string; artwork_page?: string; artwork_change?: { image: string; version: number }; book_id?: string; source_pages?: number[]; html: string; digest: string; version: number; reference: string; regions: Line[]; history: { version: number; label: string; created: number }[] };
type Deck = { version: number; title: string; slides: Slide[] };
type Tool = '校对' | '插图' | '重绘' | '插页' | '历史';
const fit = (num: number, max = 1) => Math.max(0, Math.min(max, num));
const position = (r: Rect): CSSProperties => ({ left: r.x * 100 + '%', top: r.y * 100 + '%', width: r.w * 100 + '%', height: r.h * 100 + '%' });
const boxOnly = ({ x, y, w, h }: Rect) => ({ x: fit(x), y: fit(y), w: fit(w, 1 - fit(x)), h: fit(h, 1 - fit(y)) });
const modeLabel = (kind: string) => kind === 'mixed' ? '混排' : kind === 'image' ? '图片' : '矢量';
const slidePath = (base: string, id: string) => base + '/slides/' + encodeURIComponent(id);

function Thumbnail({ slide, base, active, choose }: { slide: Slide; base: string; active: boolean; choose: () => void }) {
  const ref = useRef<HTMLButtonElement>(null);
  const [html, setHtml] = useState('');
  useEffect(() => {
    const ac = new AbortController();
    const watch = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      watch.disconnect();
      void request(slidePath(base, slide.id), 'GET', undefined, ac.signal)
        .then(r => { if (!ac.signal.aborted) setHtml(r.html); }).catch(() => {});
    });
    if (ref.current) watch.observe(ref.current);
    return () => { ac.abort(); watch.disconnect(); };
  }, [base, slide.id, slide.digest]);
  useEffect(() => { if (active) ref.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' }); }, [active]);
  return <button ref={ref} type="button" aria-current={active ? 'page' : undefined} onClick={choose}
    aria-label={'第 ' + (slide.index + 1) + ' 页 ' + slide.title}>
    <div className="cw-mini">{html && <SlideDocument sandboxed title={'缩略图 ' + (slide.index + 1)} html={html} />}</div>
    <span><b>{slide.index + 1}</b>{slide.title}</span>
  </button>;
}

export default function CoursewareStudio({ data }: { data: ApiData }) {
  const pid = encodeURIComponent(data.projectId);
  const base = '/api/courseware/projects/' + pid;
  const { message } = App.useApp();
  const [pageTool, setPageTool] = useState<PageTool>();
  const [deck, setDeck] = useState<Deck>();
  const [row, setRow] = useState<Slide>();
  const [info, setInfo] = useState<Info>();
  const [tool, setTool] = useState<Tool>('校对');
  const [busy, setBusy] = useState('正在打开课件');
  const [error, setError] = useState('');
  const [toolBlocked, setToolBlocked] = useState(false);
  const [script, setScript] = useState('');
  const [compareSource, setCompareSource] = useState(false);
  const [draftOpen, setDraftOpen] = useState(false);
  const [draft, setDraft] = useState('');
  const [instruction, setInstruction] = useState('');
  const [draftError, setDraftError] = useState('');
  const [drafting, setDrafting] = useState(false);
  const [hot, setHot] = useState(-1);
  const [selected, setSelected] = useState(-1);
  const [rect, setRect] = useState<Rect>();
  const [text, setText] = useState('');
  const [ink, setInk] = useState('#17253c');
  const [paper, setPaper] = useState('#ffffff');
  const [picture, setPicture] = useState<Illustration>();
  const [prompt, setPrompt] = useState('');
  const [preview, setPreview] = useState('');
  const [original, setOriginal] = useState(false);
  const [reference, setReference] = useState('');
  const canvas = useRef<HTMLDivElement>(null);
  const localPicture = useRef<HTMLInputElement>(null);
  const drawing = useRef<{ x: number; y: number; before?: Rect; mode: 'draw' | 'move' | 'size' } | null>(null);
  const guard = useRef(false);
  const path = row ? slidePath(base, row.id) : '';
  const scriptDirty = !!row && script !== row.script;
  const pending = !!(picture || preview || (text && rect && text !== info?.regions[selected]?.text));
  const dirty = pending || scriptDirty || !!(draftOpen && draft.trim()) || (tool === '重绘' && !!prompt.trim());
  useEffect(() => { if (!dirty) setToolBlocked(false); }, [dirty]);
  function openTool(next: PageTool) {
    if (dirty) { setToolBlocked(true); return; }
    if (!busy && row) setPageTool(next);
  }
  const reset = () => {
    setHot(-1); setSelected(-1); setRect(undefined); setPicture(undefined); setText(''); setPreview(''); setOriginal(false);
  };
  const discard = () => !dirty || window.confirm('当前讲稿或画面尚未应用，确定放弃这些修改吗？');
  function go(url: string) { if (!busy && discard()) { guard.current = true; location.assign(url); } }
  useEffect(() => {
    const prevent = (event: BeforeUnloadEvent) => {
      if (!guard.current && dirty) { event.preventDefault(); event.returnValue = ''; }
    };
    window.addEventListener('beforeunload', prevent);
    return () => window.removeEventListener('beforeunload', prevent);
  }, [dirty]);
  async function run(label: string, job: () => Promise<void>) {
    setError(''); setBusy(label);
    try { await job(); return true; }
    catch (e) { setError((e as Error).message || '操作未完成，请重试'); return false; }
    finally { setBusy(''); }
  }
  async function load(id?: string, existing?: Deck) {
    const next = existing || await request(base) as Deck;
    const current = next.slides.find(slide => slide.id === id) || next.slides[0];
    if (!current) { setDeck(next); setRow(undefined); setInfo(undefined); reset(); return; }
    const detail = await request(slidePath(base, current.id)) as Info;
    if (detail.version !== next.version || detail.digest !== current.digest) throw new Error('编辑期间课件已更新，请重新载入。');
    setDeck(next); setRow(current); setInfo(detail); setScript(current.script);
    reset(); setPrompt(''); setReference(detail.reference); setDraft(''); setInstruction(''); setDraftError('');
    const url = new URL(location.href);
    url.searchParams.set('slide', current.id);
    history.replaceState(history.state, '', url);
  }
  useEffect(() => { void run('正在打开课件', () => load(new URLSearchParams(location.search).get('slide') || undefined)); }, [base]);
  const switchTo = (next: Tool) => {
    if (busy || next === tool || ((pending || (tool === '重绘' && prompt.trim())) && !window.confirm('放弃当前未应用的画面修改吗？'))) return;
    reset(); setPrompt(''); setTool(next);
  };
  const edit = async (payload: ApiData, note: string) => {
    if (!row || !info || busy) return false;
    return run(note, async () => {
      await request(path, 'PATCH', { version: info.version, digest: info.digest, ...(scriptDirty ? { script } : {}), ...payload });
      await load(row.id); message.success('已保存到课件');
    });
  };
  const insert = async (values: ApiData) => {
    if (busy || !info || !discard()) return false;
    return run('正在插入页面', async () => {
      const result = await request(base + '/slides', 'POST', { ...values, after: row?.id, version: info.version });
      await load(result.slide_id);
      message.success('已插入 ' + result.inserted.length + ' 页');
    });
  };
  function chooseLine(line: Line, i: number) {
    if (busy) return;
    setSelected(i); setText(line.text); setRect(boxOnly(line));
    document.getElementById('cw-line-' + i)?.scrollIntoView({ block: 'nearest' });
  }
  function pick(pic: Illustration, x = .5, y = .5) {
    reset(); setTool('插图'); setPicture(pic);
    setRect({ x: fit(x - .19, .62), y: fit(y - .19, .62), w: .38, h: .38 });
  }
  function point(e: { clientX: number; clientY: number }) {
    const b = canvas.current!.getBoundingClientRect();
    return { x: fit((e.clientX - b.left) / b.width), y: fit((e.clientY - b.top) / b.height) };
  }
  const pointerDown = (e: PointerEvent<HTMLDivElement>) => {
    if (busy || preview || tool === '重绘' || e.button !== 0 || (e.target as Element).closest('.cw-hit')) return;
    const grip = (e.target as Element).closest('[data-grip]')?.getAttribute('data-grip');
    if (!grip && tool !== '校对') return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drawing.current = { ...point(e), before: rect, mode: grip === 'size' ? 'size' : grip ? 'move' : 'draw' };
    if (!grip) { setRect(undefined); setText(''); setSelected(-1); }
  };
  const pointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const drag = drawing.current;
    if (!drag) return;
    const { x, y } = point(e);
    const r = drag.before;
    if (r && drag.mode === 'move') setRect({ ...r, x: fit(r.x + x - drag.x, 1 - r.w), y: fit(r.y + y - drag.y, 1 - r.h) });
    else if (r && drag.mode === 'size') setRect({ ...r, w: fit(Math.max(.01, x - r.x), 1 - r.x), h: fit(Math.max(.01, y - r.y), 1 - r.y) });
    else setRect({ x: Math.min(x, drag.x), y: Math.min(y, drag.y), w: Math.abs(x - drag.x), h: Math.abs(y - drag.y) });
  };
  const finish = () => { drawing.current = null; setRect(r => r && r.w > .004 && r.h > .004 ? r : undefined); };
  const projectUrl = '/projects/' + pid;
  const resourceQuery = new URLSearchParams({ project: data.projectId, ...(row ? { slide: row.id } : {}) });
  const active = hot >= 0 ? hot : selected;
  const line = info?.regions[selected];
  const match = line?.suggestion || (line && reference.split(/[\n。！？]/).map(s => s.trim()).find(s => s.length > 1 && s !== line.text && s.includes(line.text)));
  const saving = !!busy;
  const notice = error && <Alert type="error" showIcon title={error} action={<Button size="small" onClick={() => {
    if (discard()) void run('正在载入课件', () => load(row?.id));
  }}>重新载入</Button>} />;
  return <section className="cw-studio">
    <header className="cw-head">
      <Button type="text" icon={<ArrowLeftOutlined aria-hidden />} onClick={() => go('/projects')}>我的课件</Button>
      <div className="cw-title"><strong>{data.title}</strong><small>编辑课件 {deck && ' · v' + deck.version}{dirty && ' · 待应用'}</small></div>
      <Space wrap size={6}>
        <Button onClick={() => openTool('design')} disabled={!row || saving} icon={<EditOutlined aria-hidden />}>页面设计</Button>
        <Button onClick={() => openTool('export')} disabled={!row || saving} icon={<DownloadOutlined aria-hidden />}>导出</Button>
        <Button disabled={!row || saving} icon={<VideoCameraOutlined aria-hidden />} onClick={() => go('/video-studio?source=landppt&project=' + pid)}>转成视频</Button>
        <Button type="primary" disabled={!row || saving} aria-label="分享" icon={<ShareAltOutlined aria-hidden />} onClick={() => go('/distribution?kind=landppt&id=' + pid)}>分享</Button>
        <Dropdown trigger={['click']} menu={{ items: [
          { key: 'present', label: '放映课件', disabled: !row, onClick: () => window.open(projectUrl + '/fullscreen', '_blank', 'noopener') },
          { key: 'detail', label: '项目详情与版本', onClick: () => go(projectUrl) },
          ...(data.hasPlanning ? [{ key: 'outline', label: '课件大纲', onClick: () => go(projectUrl + '/todo?view=planning') }] : []),
          { key: 'sources', label: '项目资料', onClick: () => go('/project-sources?' + resourceQuery) },
          { key: 'exports', label: '导出文件', onClick: () => go('/exports?' + resourceQuery) },
          ...(info?.artwork_id && info?.artwork_page ? [{ key: 'original', label: '维护本页原图', onClick: () =>
            go('/courseware/artwork/' + encodeURIComponent(info.artwork_id!) + '?' +
              new URLSearchParams({ source: '1', step: 'studio', page: info.artwork_page!, slide: row!.id })) }] : []),
        ] }}><Button disabled={saving} aria-label="更多课件操作" icon={<MoreOutlined />} /></Dropdown>
      </Space>
    </header>
    {pageTool && row && <PageTools tool={pageTool} pid={pid} slide={row.id} onClose={sid => {
      setPageTool(undefined);
      if (pageTool === 'design') void run('正在同步页面', () => load(sid));
    }} />}
    {notice}
    {dirty && toolBlocked && <Alert type="info" showIcon title="请先保存讲稿、应用画面修改或清空重绘描述。" />}
    {!row || !info || !deck ? <div className="cw-empty">{busy ? <Spin description={busy} /> : <Empty description={error || '课件还没有页面，请先完成生成'}><Button onClick={() => go(projectUrl)}>查看项目详情</Button></Empty>}</div> :
    <div className="cw-layout">
      <aside className="cw-rail" aria-label="课件页面">
        {deck.slides.map(slide => <Thumbnail key={slide.id} slide={slide} base={base} active={slide.id === row.id}
          choose={() => { if (!saving && slide.id !== row.id && discard()) void run('正在切换页面', () => load(slide.id, deck)); }} />)}
      </aside>
      <main className="cw-work">
        <div className="cw-context"><Tag color="blue">{modeLabel(row.kind)}</Tag>
          <b>{row.index + 1} / {deck.slides.length}　{row.title}</b>
          {info.artwork_change && <Button size="small" disabled={saving || pending} onClick={() => setCompareSource(true)}>原图有更新</Button>}
          <Button type="text" size="small" icon={<HistoryOutlined />} onClick={() => switchTo('历史')}>版本</Button>
        </div>
        <div className="cw-canvas-wrap">
          <div className="cw-canvas" ref={canvas} data-drawing={tool === '重绘' || tool === '校对' || !!picture}
            onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={finish} onPointerCancel={finish}
            onDragOver={e => { if (!busy && (e.dataTransfer.types.includes(dragKey) || e.dataTransfer.types.includes('Files'))) e.preventDefault(); }}
            onDrop={e => {
              e.preventDefault(); if (busy) return;
              const p = point(e);
              const item = e.dataTransfer.getData(dragKey);
              if (item) {
                try {
                  const pic = JSON.parse(item);
                  if (String(pic.url).startsWith('/api/eduslide/projects/')) pick(pic, p.x, p.y);
                } catch { message.error('无法读取插图'); }
              } else if (e.dataTransfer.files[0]) {
                void readPicture(e.dataTransfer.files[0]).then(image => pick({ image, url: image }, p.x, p.y)).catch(e => message.error(e.message));
              }
            }}>
            {preview && !original && !rect ? <img src={preview} alt="重绘预览" /> : <SlideDocument html={info.html} title="精修画布" sandboxed />}
            {tool === '重绘' && !preview && <RegionMaskOverlay key={row.id} enabled disabled={saving}
              regions={rect ? [asRegion(rect)] : []} onChange={boxes => setRect(boxes.length ? asRect(boxes[0]) : undefined)} />}
            {tool === '重绘' && preview && !original && rect &&
              <img src={preview} style={{ position: 'absolute', ...position(rect) }} alt="选区修改预览" />}
            {tool === '校对' && info.regions.map((r, i) => <button type="button" key={i} title={r.text} aria-label={'定位 ' + r.text}
              className={'cw-hit' + (active === i ? ' is-active' : '')} style={position(r)}
              onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(-1)} onClick={() => chooseLine(r, i)} />)}
            {rect && !preview && tool !== '重绘' && <div className="cw-box" style={position(rect)} data-grip="move">
              {picture && <img src={picture.url} alt="待插入图片" draggable={false} />}
              {tool === '校对' && text && text !== line?.text && <span style={{ color: ink, background: paper,
                fontSize: Math.min(rect.h * 56.25 * .88, rect.w * 100 / text.length) + 'cqw' }}>{text}</span>}
              <i data-grip="size" />
            </div>}
            {saving && <div className="cw-busy" role="status"><Spin />{busy}</div>}
          </div>
        </div>
        <div className="cw-script">
          <div className="cw-context"><b>本页讲稿</b><small>{script.length} 字</small>
            <Button size="small" disabled={saving} onClick={() => setDraftOpen(true)}>{script.trim() ? 'AI 改稿' : 'AI 写稿'}</Button>
            <Button size="small" type="primary" disabled={!scriptDirty || pending || saving} onClick={() => void edit({ script }, '保存讲稿')}>保存讲稿</Button></div>
          <Input.TextArea aria-label="本页讲稿" disabled={saving} value={script} onChange={e => setScript(e.target.value)}
            autoSize={{ minRows: 2, maxRows: 5 }} maxLength={40000} variant="borderless" placeholder="输入本页讲解内容，制片和互动发布都会沿用。" />
        </div>
        {info.artwork_change && <Modal title="核对原图更新" width={920} open={compareSource} confirmLoading={saving}
          okText="用新版替换本页" cancelText="保留当前画面" onCancel={() => setCompareSource(false)}
          onOk={async () => { if (await edit({ source_version: info.artwork_change?.version }, '正在更新原图')) setCompareSource(false); }}>
          <div className="cw-source-compare">
            <div><strong>当前课件</strong><SlideDocument html={info.html} title="当前课件" sandboxed /></div>
            <div><strong>新版原图 · v{info.artwork_change.version}</strong><img src={info.artwork_change.image} alt="新版原图" /></div>
          </div>
          <p>替换时保留讲稿，清除旧画面的识别框和标点。当前画面、插图与标点可在历史中恢复。</p>
        </Modal>}
        <Modal title={'第 ' + (row.index + 1) + ' 页 · ' + row.title} open={draftOpen} closable={!drafting}
          onCancel={() => { if (!drafting) setDraftOpen(false); }} footer={<Space wrap>
            <Button disabled={drafting} onClick={() => setDraftOpen(false)}>保留原稿</Button>
            <Button loading={drafting} onClick={async () => {
              setDrafting(true); setDraftError('');
              try {
                const result = await request(path + '/draft-script', 'POST', { version: info.version, digest: info.digest, current: script, instruction });
                if (result.slide_id !== row.id) throw new Error('课件页已变更，请重新拟稿');
                setDraft(result.script);
              } catch (e) { setDraftError((e as Error).message); }
              finally { setDrafting(false); }
            }}>{draft ? '重新拟稿' : '生成建议稿'}</Button>
            <Button type="primary" disabled={!draft.trim() || drafting} onClick={() => { setScript(draft); setDraftOpen(false); }}>采用到讲稿栏</Button>
          </Space>}>
          <div className="cw-tools">
            {script && <><strong>当前讲稿</strong><Input.TextArea readOnly autoSize={{ minRows: 2, maxRows: 5 }} value={script} /></>}
            <Input.TextArea value={instruction} onChange={e => setInstruction(e.target.value)} maxLength={800} disabled={drafting}
              placeholder="例如，用初中生能听懂的语言，控制在 40 秒以内" />
            <small>点击生成会使用已配置的讲稿模型，可能产生费用。采用后仍需保存讲稿。</small>
            {draftError && <Alert type="error" title={draftError} />}
            {draft && <Input.TextArea aria-label="建议稿" value={draft} disabled={drafting} onChange={e => setDraft(e.target.value)}
              maxLength={40000} autoSize={{ minRows: 4, maxRows: 9 }} />}
          </div>
        </Modal>
      </main>
      <aside className="cw-panel" aria-label="精修工具">
        <div className="cw-context"><strong>AI 编辑与选区</strong>
          {tool !== '重绘' && <Button size="small" disabled={saving} onClick={() => switchTo('重绘')}>选区编辑</Button>}
        </div>
        <Segmented block aria-label="精修工具" options={['校对', '插图', '重绘', '插页', '历史']} value={tool} onChange={v => switchTo(v as Tool)} />
        <div className="cw-panel-scroll">
        {tool === '校对' && <div className="cw-tools">
          <Space wrap><Button type="primary" icon={<RedoOutlined />} loading={saving} onClick={() => {
            if (pending && !window.confirm('放弃当前校对并重新识别吗？')) return;
            void run('正在本地识别文字', async () => {
              const result = await request(path + '/recognize', 'POST', { version: info.version, digest: info.digest });
              setInfo({ ...info, regions: result.regions, version: result.version }); setDeck({ ...deck, version: result.version });
              reset(); message.success('识别完成，共 ' + result.regions.length + ' 行');
            });
          }}>{info.regions.length ? '重新识别' : '识别本页文字'}</Button><small>本地 OCR</small></Space>
          <p>点击文字定位。也可以在画面上直接框出需要改字的区域。</p>
          {rect && <div className="cw-tools cw-card">
            <Input.TextArea aria-label="校对文字" maxLength={500} autoSize={{ minRows: 1, maxRows: 5 }} value={text} onChange={e => setText(e.target.value)} placeholder="输入正确文字" />
            {match && <button type="button" className="cw-suggestion" onClick={() => setText(match)}>采用原文 · {match}</button>}
            <Space wrap><label>文字 <input type="color" value={ink} onChange={e => setInk(e.target.value)} /></label>
              <label>底色 <input type="color" value={paper} onChange={e => setPaper(e.target.value)} /></label></Space>
            <Space><Button type="primary" disabled={!text.trim() || saving} onClick={() => void edit({ layer: { text, rect, color: ink, background: paper } }, '保存校对')}>应用校对</Button>
              <Button onClick={reset}>取消</Button></Space>
            <small>校对会添加可编辑的文字层。复杂背景可使用框选重绘。</small>
          </div>}
          <details><summary>{info.source_pages?.length ? '教材原文 · 第 ' + info.source_pages.join('、') + ' 页' : '查看原文与大纲'}</summary><Input.TextArea readOnly value={reference} rows={5} />
            {rect && <Button size="small" onClick={() => {
              const area = document.querySelector<HTMLTextAreaElement>('.cw-tools details textarea');
              const segment = area?.value.slice(area.selectionStart, area.selectionEnd);
              if (segment) setText(segment.slice(0, 500)); else message.info('请先在原文中选择文字');
            }}>采用选中的原文</Button>}</details>
          <h3>页面文字 · {info.regions.length} 行</h3>
          {info.regions.map((r, i) => <button key={i} type="button" id={'cw-line-' + i} className={'cw-line' + (active === i ? ' is-active' : '')}
            onMouseEnter={() => setHot(i)} onMouseLeave={() => setHot(-1)} onFocus={() => setHot(i)} onBlur={() => setHot(-1)} onClick={() => chooseLine(r, i)}>
            <span>{r.text}</span><small>{r.confidence < .9 ? '待核对' : Math.round(r.confidence * 100) + '%'}</small></button>)}
        </div>}
        {tool === '插图' && <>
          {picture && rect && <div className="cw-tools cw-card"><p>拖动画面中的插图，拖动右下角调整大小。</p>
            <Space><Button type="primary" disabled={saving} onClick={() => void edit({ layer: { rect, image: picture.image,
              book_id: picture.book_id, figure_id: picture.figure_id } }, '保存插图')}>应用插图</Button><Button onClick={reset}>取消</Button></Space></div>}
          <GalleryPicker disabled={saving} onPick={async file => {
            const image = await readPicture(file); pick({ image, url: image });
          }} />
          <Figures key={info.book_id} bookId={info.book_id} pick={pick} busy={saving} />
        </>}
        {tool === '插页' && <NewPages busy={saving} insert={insert} />}
        {tool === '重绘' && <div className="cw-tools">
          <h3>{rect ? '框选局部重绘' : '整页重绘'}</h3>
          <p>{rect ? '仅修改选区。应用后会保留原有文字和矢量图层。' : '拖动框选局部区域。未框选时重绘整页，应用后本页会转成图片，可从历史恢复。'}</p>
          <Input.TextArea value={prompt} disabled={saving || !!preview} onChange={e => setPrompt(e.target.value)}
            rows={4} maxLength={3000} placeholder="描述要修改的内容、布局或文字" />
          {!preview ? <>
            <Button disabled={saving} onClick={() => setRect(rect ? undefined : asRect(centeredRegion))}>{rect ? '清除选区' : '选择画面中央'}</Button>
            <Button type="primary" disabled={!prompt.trim()} loading={saving} onClick={() => void run('正在生成预览', async () => {
              const result = await request(path + '/redraw', 'POST', { version: info.version, digest: info.digest, prompt, rect });
              setPreview(rect ? await cropRegion(result.preview, rect) : result.preview);
            })}>生成重绘预览</Button>
            <small>AI 重绘会将本页发送给绘图服务，可能产生费用。替换本地配图无需调用模型。</small>
            <input type="file" hidden ref={localPicture} aria-label="选区配图文件" accept="image/png,image/jpeg,image/webp"
              onChange={e => {
                const file = e.target.files?.[0]; e.target.value = '';
                if (file && rect) void run('正在准备配图', async () => setPreview(await fitPicture(file, rect)));
              }} />
            <Button disabled={!rect || saving} onClick={() => localPicture.current?.click()}>替换配图</Button>
            <GalleryPicker disabled={!rect || saving} onPick={async file => {
              if (rect) setPreview(await fitPicture(file, rect));
            }} />
          </> : <>
            <Button disabled={saving} onClick={() => setOriginal(v => !v)}>{original ? '查看重绘效果' : '对比原页'}</Button>
            <Button type="primary" disabled={saving} icon={<CheckOutlined />} onClick={() => {
              if (!rect) { void edit({ replacement: preview }, '正在替换画面'); return; }
              void run('正在保存选区', async () => {
                const result = await request(path + '/region', 'PATCH', { version: info.version, digest: info.digest, rect, image: preview });
                setInfo({ ...info, ...result, regions: [], history: [
                  { version: info.version, label: '选区修改', created: Date.now() / 1000 }, ...info.history,
                ] });
                const updated = { ...row, digest: result.digest, kind: 'mixed' };
                setRow(updated);
                setDeck({ ...deck, version: result.version, slides: deck.slides.map(s => s.id === row.id ? updated : s) });
                reset(); setPrompt(''); message.success('已保存选区修改');
              });
            }}>应用这一版</Button>
            <Button disabled={saving} onClick={() => { setPreview(''); setOriginal(false); }}>放弃预览</Button>
          </>}
        </div>}
        {tool === '历史' && <div className="cw-tools"><h3>本页版本</h3>
          <p>恢复画面、讲稿和标点。当前版本会保留，可随时恢复。</p>
          {!info.history.length && <Empty description="还没有精修记录" />}
          {info.history.map((rev, i) => <div className="cw-card" key={rev.version}>
            <strong>v{rev.version} · {rev.label}前</strong><p>{new Date(rev.created * 1000).toLocaleString()}</p>
            <Popconfirm title="恢复这一版的画面与讲稿？" description="未保存的讲稿将丢失。" onConfirm={() => void edit({ restore: rev.version }, '正在恢复')}>
              <Button disabled={saving} size="small">{i === 0 ? '撤销上次修改' : '恢复此版本'}</Button>
            </Popconfirm>
          </div>)}
        </div>}
        </div>
      </aside>
    </div>}
  </section>;
}
