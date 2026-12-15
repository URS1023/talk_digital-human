import { useEffect, useRef, useState } from 'react';
import { App, Button, Drawer, Dropdown, Input, Select, Segmented, Tooltip } from 'antd';
import { CheckOutlined, CloseOutlined, DeleteOutlined, DownOutlined, EyeOutlined, FileSearchOutlined, FormOutlined, LoadingOutlined, PaperClipOutlined, PlusOutlined, RightOutlined, StopOutlined, WarningOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { modalFocus } from './modal-focus';
import { AgentContextControl, readAgentContextSettings } from './agent-context';
import { AgentPagePreview } from './agent-page-preview';
import { nativeSelectIsOpen } from './native-controls';
import './project-agent.css';

const LIVE = ['pending', 'queued', 'running'];
const LINK = /^\/(projects\/[^?#]+\/(todo|edit|fullscreen)|image-gallery\?tab=sources&project=)/;
const EXAMPLES = [
  { text: '检查所选页之间有没有重复或矛盾的内容', edit: false },
  { text: '统一所选页的标题语气，改成结论先行', edit: true },
  { text: '把所选页的正文精简成面向管理层的版本', edit: true },
];
const MAX_PAGES = 10;
function readableAgentText(value: unknown) {
  return typeof value === 'string' ? value.replace(/\x60{3}[\s\S]*?(?:\x60{3}|$)/g, '')
    .replace(/<[a-z][^>]*>[\s\S]*/ig, '').replace(/(?:^|\s)[{\[]\s*(?:[{\[]|["']|\w+\s*:)[\s\S]*/g, '').trim() : '';
}
const same = (a: number[], b: number[]) => a.length === b.length && a.every((value, index) => value === b[index]);

type PanelProps = { projectId: string; active: boolean; selection?: number[]; current?: number; onReload?: () => void };

/** Project-scope assistant: questions about the whole deck, and batch edits of chosen pages that are previewed before saving. */
export function ProjectAgentPanel({ projectId, active: visible, selection, current, onReload }: PanelProps) {
  const { modal, message } = App.useApp();
  const [instruction, setInstruction] = useState(''), [indices, setIndices] = useState<number[]>([]);
  const [task, setTask] = useState<ApiData | null>(null), [error, setError] = useState('');
  // A cleared conversation hides the last task and starts the next one without its history.
  // Persisted per project so a reload does not bring the cleared conversation back.
  const clearedKey = `landppt.projectAgent.cleared.${projectId}`;
  const [detached, setDetached] = useState<string | null>(() => { try { return localStorage.getItem(clearedKey); } catch { return null; } });
  const [scope, setScope] = useState<ApiData | null>(null);
  const [loading, setLoading] = useState(false), [pending, setPending] = useState(false), [refresh, setRefresh] = useState(0);
  const [stepsOpen, setStepsOpen] = useState(false), [diffOpen, setDiffOpen] = useState<number | null>(null), [pickerOpen, setPickerOpen] = useState(false), [previewAt, setPreviewAt] = useState<number | null>(null);
  const scopeRevision = useRef(''), locked = useRef(false), mounted = useRef(true), followed = useRef<number[] | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const endpoint = `/api/projects/${encodeURIComponent(projectId)}/agent`;
  const running = !!task && LIVE.includes(task.status);
  const shown = task && task.task_id !== detached ? task : null;
  const result = shown?.result || {};
  const changes: ApiData[] = Array.isArray(result.pages) ? result.pages : [];
  const steps: string[] = Array.isArray(result.steps) ? result.steps.map(readableAgentText).filter(Boolean) : [];
  const pageCount = scope?.pages?.length || 0;
  const busy = running || pending || loading;
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    if (!visible) return;
    const controller = new AbortController(); let timer: ReturnType<typeof setTimeout>;
    setLoading(true); setError('');
    async function poll() {
      try {
        const value = await request(endpoint, 'GET', undefined, controller.signal);
        if (controller.signal.aborted) return;
        if (!value.context || typeof value.context.revision !== 'string' || !Array.isArray(value.context.pages)) throw new Error('项目页面范围不完整，请刷新重试');
        if (value.context.revision !== scopeRevision.current) {
          if (scopeRevision.current) void message.info('项目已更新，页面范围已重置；要求草稿已保留');
          setScope(value.context); scopeRevision.current = value.context.revision; setIndices([]); followed.current = null;
        }
        setTask(value.task); setError(''); setLoading(false);
        if (value.task && LIVE.includes(value.task.status)) timer = setTimeout(poll, 1200);
      } catch (reason) { if (!controller.signal.aborted) { setError((reason as Error).message); setLoading(false); } }
    }
    void poll(); return () => { controller.abort(); clearTimeout(timer); };
  }, [visible, endpoint, refresh, message]);
  // Follow the editor's slide-rail selection until the user edits the scope by hand.
  useEffect(() => {
    if (!selection || !scope || running) return;
    const next = selection.filter(index => index < pageCount).slice(0, MAX_PAGES);
    if (followed.current && !same(followed.current, indices)) return;
    if (!same(next, indices)) setIndices(next);
    followed.current = next;
  }, [selection, scope, pageCount, running, indices]);
  useEffect(() => { if (running) setStepsOpen(true); else if (task?.status === 'completed') setStepsOpen(false); }, [running, task?.status]);
  useEffect(() => { const node = log.current; if (node) node.scrollTop = node.scrollHeight; }, [steps.length, task?.status, changes.length, error]);

  async function start() {
    if (locked.current || !instruction.trim() || busy || !scope) return;
    locked.current = true; setPending(true); setError('');
    try {
      const value = await request(endpoint, 'POST', { instruction: instruction.trim(), indices, project_revision: scope.revision, previous_task_id: shown?.task_id || undefined, context_window: readAgentContextSettings().window, compact_threshold: readAgentContextSettings().threshold });
      if (mounted.current) { setTask({ task_id: value.task_id, status: 'pending', instruction: instruction.trim(), result: {} }); setInstruction(''); setDiffOpen(null); setRefresh(value => value + 1); }
    } catch (reason) { if (mounted.current) setError((reason as Error).message); }
    finally { locked.current = false; if (mounted.current) setPending(false); }
  }
  async function cancel() {
    if (locked.current || !task) return;
    locked.current = true; setPending(true);
    try { await request(`${endpoint}/${encodeURIComponent(task.task_id)}/cancel`, 'POST'); if (mounted.current) setRefresh(value => value + 1); }
    catch (reason) { if (mounted.current) setError((reason as Error).message); }
    finally { locked.current = false; if (mounted.current) setPending(false); }
  }
  /** Hide the last task and start the next request without its history (nothing is deleted). */
  function clearConversation() {
    if (!task || running) return;
    const clear = () => {
      setDetached(task.task_id);
      try { localStorage.setItem(clearedKey, task.task_id); } catch { /* storage unavailable */ }
      setDiffOpen(null); setPreviewAt(null); setError('');
    };
    if (changes.length && !result.applied && task.status === 'completed') {
      modal.confirm({ title: '清空会话历史？', content: `还有 ${changes.length} 页修改预览未应用，清空后将无法再应用。下一次请求不会带上之前的对话。`, okText: '清空', okButtonProps: { danger: true }, cancelText: '取消', modalRender: modalFocus, onOk: clear });
      return;
    }
    clear();
  }

  function apply() {
    modal.confirm({ title: `应用这 ${changes.length} 页修改？`, content: '只更新页面画面，大纲和讲稿不变。任一页冲突时整批不保存。', okText: '应用', cancelText: '再看看', modalRender: modalFocus,
      onOk: async () => {
        if (locked.current || !task) return;
        locked.current = true; setPending(true); setError('');
        try { await request(`${endpoint}/${encodeURIComponent(task.task_id)}/apply`, 'POST'); if (mounted.current) { setRefresh(value => value + 1); void message.success(`已保存 ${changes.length} 页修改`); } }
        catch (reason) { if (mounted.current) setError((reason as Error).message); throw reason; }
        finally { locked.current = false; if (mounted.current) setPending(false); }
      },
    });
  }

  const state = running ? 'running' : task?.status === 'completed' ? 'done' : 'failed';
  const statusText = running ? (task?.cancel_requested ? '正在停止…' : steps[steps.length - 1] || '排队中…')
    : task?.status === 'completed' ? '已完成' : task?.status === 'cancelled' ? '已停止' : '未完成';
  const pageLabel = (index: number) => `第 ${index + 1} 页`;
  const pages: ApiData[] = scope?.pages || [];
  const titleOf = (index: number) => pages.find(page => page.index === index)?.title || '未命名';
  const allIndices = pages.map(page => Number(page.index));
  const allSelected = allIndices.length > 0 && same(allIndices, indices);
  const hasCurrent = current !== undefined && current >= 0 && current < pages.length;
  function pick(keys: string[]) {
    const next = keys.filter(key => !key.startsWith('@')).map(Number).sort((a, b) => a - b);
    if (next.length > MAX_PAGES) { void message.warning(`一次最多 ${MAX_PAGES} 页`); return; }
    setIndices(next);
  }
  return <div className="pa-panel" data-picker-open={pickerOpen || undefined}>
    <div className="pa-log" ref={log} aria-live="polite">
      {!shown && <div className="pa-empty">
        <div className="pa-intro">
          <strong>多页助手</strong>
          <p>对多页做统一检查和修改。修改会先生成逐页预览，确认后才保存。</p>
        </div>
        <section className="pa-scope-card" aria-label="作用范围">
          <header><span>作用范围</span><em>{indices.length ? `${indices.length} / ${MAX_PAGES} 页` : '未选页面'}</em></header>
          {indices.length
            ? <ol>{indices.map(index => <li key={index}><b>{index + 1}</b><span>{titleOf(index)}</span></li>)}</ol>
            : <p>在左侧缩略图 Ctrl+点击多选，或点下方「范围」选择。不选页面时只回答项目问题，不修改页面。</p>}
        </section>
        <div className="pa-suggest">
          <span>试试</span>
          {EXAMPLES.map(item => <button key={item.text} type="button" onClick={() => setInstruction(item.text)}>
            {item.edit ? <FormOutlined aria-hidden /> : <FileSearchOutlined aria-hidden />}<span>{item.text}</span>
          </button>)}
        </div>
      </div>}
      {shown && task && <>
        <div className="pa-user">{task.instruction}</div>
        <div className={`pa-run is-${state}`}>
          <button type="button" className="pa-status" aria-expanded={stepsOpen} disabled={!steps.length} onClick={() => setStepsOpen(value => !value)}>
            {state === 'running' ? <LoadingOutlined aria-hidden /> : state === 'done' ? <CheckOutlined aria-hidden /> : <WarningOutlined aria-hidden />}
            <span className="pa-status-text">{statusText}</span>
            {!running && steps.length > 0 && <span className="pa-count">{steps.length} 步</span>}
            {steps.length > 0 && (stepsOpen ? <DownOutlined className="pa-caret" aria-hidden /> : <RightOutlined className="pa-caret" aria-hidden />)}
          </button>
          {stepsOpen && <ol className="pa-steps">{steps.map((step, index) =>
            <li key={index} className={running && index === steps.length - 1 ? 'is-running' : ''}>{step}</li>)}</ol>}
          {task.error && <p className="pa-error">{result.error || task.error}</p>}
          {result.summary && <p className="pa-summary">{readableAgentText(result.summary) || "本次处理已完成"}</p>}
          {!!changes.length && <ul className="pa-changes">{changes.map(page => {
            const open = diffOpen === page.slide_index;
            return <li key={page.slide_index}>
              <div className="pa-change-head">
                <button type="button" aria-expanded={open} onClick={() => setDiffOpen(open ? null : page.slide_index)}>
                  {open ? <DownOutlined className="pa-caret" aria-hidden /> : <RightOutlined className="pa-caret" aria-hidden />}
                  <span className="pa-change-page">{pageLabel(page.slide_index)}</span><span className="pa-change-title">{page.title || '未命名'}</span>
                </button>
                <Tooltip title="预览修改前后"><button type="button" className="pa-change-preview" aria-label={`预览${pageLabel(page.slide_index)}`} onClick={() => setPreviewAt(page.slide_index)}><EyeOutlined aria-hidden /></button></Tooltip>
              </div>
              {open && <p>{readableAgentText(page.summary) || '页面画面已修改，可预览前后效果'}</p>}
            </li>;
          })}</ul>}
          <div className="pa-actions">
            {!!changes.length && <Button size="small" icon={<EyeOutlined aria-hidden />} onClick={() => setPreviewAt(changes[0].slide_index)}>预览</Button>}
            {!!changes.length && (result.applied
              ? <><span className="pa-applied"><CheckOutlined aria-hidden /> 已保存{onReload ? '' : '，重新打开编辑器可查看'}</span>{onReload && <Button size="small" onClick={onReload}>刷新编辑器</Button>}</>
              : <Button size="small" type="primary" loading={pending} disabled={running || loading || task.status !== 'completed' || task.cancel_requested} onClick={apply}>应用 {changes.length} 页修改</Button>)}
            {result.link && LINK.test(result.link) && <Button size="small" href={result.link}>前往相关页面</Button>}
          </div>
        </div>
      </>}
      {error && <p className="pa-error" role="alert">{error}</p>}
    </div>
    {shown && !!changes.length && <AgentPagePreview endpoint={endpoint} taskId={shown.task_id} pages={changes} at={previewAt} onAt={setPreviewAt} onClose={() => setPreviewAt(null)}
      footer={result.applied
        ? <span className="pa-applied"><CheckOutlined aria-hidden /> 已保存</span>
        : <Button type="primary" loading={pending} disabled={running || loading || shown.status !== 'completed' || shown.cancel_requested} onClick={apply}>应用 {changes.length} 页修改</Button>} />}
    <div className="pa-composer">
      <Input.TextArea aria-label="项目助手要求" variant="borderless" autoSize={{ minRows: 2, maxRows: 6 }} maxLength={8000} disabled={busy} value={instruction}
        onChange={event => setInstruction(event.target.value)} placeholder={indices.length ? `要对这 ${indices.length} 页做什么？` : '问问这个项目，或先选择页面再修改…'}
        onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void start(); } }} />
      <div className="pa-composer-foot">
        <Dropdown trigger={['click']} disabled={busy || !pages.length} open={pickerOpen} onOpenChange={(open, info) => { if (info.source === 'trigger') setPickerOpen(open); }}
          menu={{ selectable: true, multiple: true, selectedKeys: indices.map(String), className: 'pa-page-menu',
            onSelect: ({ key, selectedKeys }) => {
              if (key === '@current') { if (hasCurrent) setIndices([current!]); }
              else if (key === '@all') setIndices(allSelected ? [] : allIndices);
              else pick(selectedKeys);
            },
            onDeselect: ({ selectedKeys }) => pick(selectedKeys),
            items: [
              ...(hasCurrent ? [{ key: '@current', className: 'pa-page-shortcut', label: <span className="pa-page-option"><span>仅当前页</span><em>第 {current! + 1} 页</em></span> }] : []),
              { key: '@all', className: 'pa-page-shortcut', disabled: allIndices.length > MAX_PAGES,
                label: <span className="pa-page-option"><span>{allSelected ? '取消全选' : '全选'}</span><em>{allIndices.length > MAX_PAGES ? `超过 ${MAX_PAGES} 页上限` : `${allIndices.length} 页`}</em></span> },
              { type: 'divider' as const },
              ...pages.map(page => ({ key: String(page.index), label: <span className="pa-page-option"><b>{page.index + 1}</b><span>{page.title || '未命名'}</span></span> })),
            ] }}>
          <button type="button" className="pa-scope-btn" aria-label="项目助手页面范围" data-active={indices.length > 0 || undefined}>
            <span>范围</span><b>{indices.length ? `${indices.length} 页` : '全项目'}</b><DownOutlined aria-hidden />
          </button>
        </Dropdown>
        {indices.length > 0 && !busy && <Tooltip title="清空页面范围"><button type="button" className="pa-scope-clear" aria-label="清空页面范围" onClick={() => setIndices([])}><CloseOutlined aria-hidden /></button></Tooltip>}
        <span className="pa-foot-spacer" />
        <Tooltip title="清空会话历史"><Button type="text" size="small" className="pa-clear-history" aria-label="清空会话历史" icon={<DeleteOutlined aria-hidden />} disabled={running || !shown} onClick={clearConversation} /></Tooltip>
        <AgentContextControl snapshot={result.context} clearDisabled={running || !shown} onClear={clearConversation} />
        {running
          ? <Button size="small" aria-label="停止任务" icon={<StopOutlined aria-hidden />} loading={pending} disabled={task?.cancel_requested} onClick={() => void cancel()}>{task?.cancel_requested ? '停止中' : '停止'}</Button>
          : <Button size="small" type="primary" aria-label="发送" loading={pending} disabled={loading || !instruction.trim()} onClick={() => void start()}>发送</Button>}
      </div>
    </div>
  </div>;
}

/** Stand-alone entry (project overview): the same panel in a narrow drawer. */
export function ProjectAgent({ projectId, disabled = false }: { projectId: string; disabled?: boolean }) {
  const [open, setOpen] = useState(() => new URLSearchParams(location.search).get('agent') === '1');
  const trigger = useRef<HTMLButtonElement>(null);
  return <>
    <Button ref={trigger} disabled={disabled} onClick={() => setOpen(true)}>项目助手</Button>
    <Drawer title="项目助手" open={open} size={440} className="pa-drawer" styles={{ wrapper: { maxWidth: '100vw' }, body: { padding: 0, display: 'flex' } }} onClose={() => setOpen(false)}
      afterOpenChange={value => { if (!value) trigger.current?.focus(); }}
      drawerRender={node => <div style={{ height: '100%' }} onKeyDown={event => { event.stopPropagation(); if (event.key === 'Escape' && !nativeSelectIsOpen(event.target) && !event.currentTarget.querySelector('[data-picker-open]')) setOpen(false); if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') event.preventDefault(); }}>{modalFocus(node, { height: '100%' })}</div>}>
      <ProjectAgentPanel projectId={projectId} active={open} />
    </Drawer>
  </>;
}

export type EditorScope = 'slide' | 'selected' | 'all';

type ChatSnapshot = {
  active?: string;
  sessions: { id: string; title: string }[];
  queued: number;
  pending: boolean;
  references: { name: string; truncated?: boolean }[];
};

type ChatBridge = {
  show: (scope: EditorScope, index: number, selection: number[]) => void;
  switchSession: (id?: string) => void;
  attach: (files: File[]) => void;
  detach: (index: number) => void;
  review: () => void;
};

export function EditorAgentControls({ scope, onScope, current, count, selection, titles }: {
  scope: EditorScope; onScope: (scope: EditorScope) => void; current: number; count: number;
  selection?: number[]; titles: string[];
}) {
  const [snapshot, setSnapshot] = useState<ChatSnapshot>({ sessions: [], queued: 0, pending: false, references: [] });
  const [picked, setPicked] = useState<number[]>([]);
  const input = useRef<HTMLInputElement>(null);
  const bridge = () => (window as unknown as { landpptEditorChat?: ChatBridge }).landpptEditorChat;
  const selectedKey = (selection || []).join(',');
  useEffect(() => {
    const receive = (e: Event) => setSnapshot((e as CustomEvent<ChatSnapshot>).detail);
    const clearPicked = () => setPicked([]);
    window.addEventListener('landppt:editor-conversation', receive);
    window.addEventListener('landppt:editor-page-order-changed', clearPicked);
    return () => {
      window.removeEventListener('landppt:editor-conversation', receive);
      window.removeEventListener('landppt:editor-page-order-changed', clearPicked);
    };
  }, []);
  useEffect(() => {
    setPicked((selection || []).filter(i => i >= 0 && i < count));
  }, [selectedKey, count]);
  useEffect(() => {
    const sync = () => bridge()?.show(scope, current, picked);
    sync();
    window.addEventListener('landppt:editor-chat-ready', sync);
    return () => window.removeEventListener('landppt:editor-chat-ready', sync);
  }, [scope, current, picked, count]);
  return <div className="editor-chat-controls">
    <Segmented block className="workspace-assistant-scope" aria-label="AI 助手作用范围" value={scope} onChange={onScope}
      options={[{ value: 'slide', label: '当前页', disabled: !count }, { value: 'selected', label: '已选多页', disabled: !count }, { value: 'all', label: '全部页面', disabled: !count }]} />
    {scope === 'selected' && <Select mode="multiple" aria-label="选择要编辑的页面" maxTagCount="responsive" placeholder="选择要编辑的页面"
      value={picked} onChange={setPicked} options={Array.from({ length: count }, (_, i) => ({ value: i, label: `第 ${i + 1} 页 ${titles[i] || ''}` }))} />}
    <div className="editor-chat-session">
      <Select size="small" aria-label="历史会话" placeholder="历史会话" value={snapshot.active || undefined}
        options={snapshot.sessions.map(row => ({ label: row.title, value: row.id }))} onChange={id => bridge()?.switchSession(id)} />
      <Button size="small" type="text" icon={<PlusOutlined />} disabled={!count} onClick={() => bridge()?.switchSession()}>新建会话</Button>
    </div>
    <div className="editor-chat-attachments">
      <Tooltip title="支持 TXT、Markdown、PDF、DOCX 和 PPTX，每份不超过 8 MB"><Button type="text" size="small" icon={<PaperClipOutlined />} onClick={() => input.current?.click()}>参考资料</Button></Tooltip>
      <input hidden type="file" ref={input} aria-label="选择参考资料" multiple accept=".txt,.md,.docx,.pptx,.pdf" onChange={e => { bridge()?.attach(Array.from(e.target.files || [])); e.target.value = ''; }} />
      {scope !== 'slide' && <Button size="small" disabled={!count || (scope === 'selected' && !picked.length)} onClick={() => bridge()?.review()}>{scope === 'all' ? '全页体检' : '检查所选页'}</Button>}
      {scope === 'slide' && <span>本页 · {current + 1}</span>}
      <span role="status">{snapshot.pending ? '提取正文中' : snapshot.queued ? `排队中 ${snapshot.queued}` : ''}</span>
    </div>
    {snapshot.references.map((ref, i) => <Button className="editor-reference" size="small" type="dashed" key={i} onClick={() => bridge()?.detach(i)} aria-label={`移除资料 ${ref.name}`}>{ref.name}{ref.truncated ? '（已截取）' : ''} ×</Button>)}
  </div>;
}
