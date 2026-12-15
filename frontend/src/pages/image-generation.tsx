import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Alert, App, Button, Input, Select, Spin } from 'antd';
import { ArrowLeftOutlined, CloseOutlined, HistoryOutlined, PictureOutlined, PlusOutlined, ReloadOutlined, ThunderboltOutlined } from '@ant-design/icons';
import { request, type ApiData } from '../api';
import { AppearanceToggle } from '../components/appearance';
import { GalleryPicker, pictureFile } from '../components/gallery-picker';
import { YUNZHI_ICONS, YunzhiIcon } from '../components/yunzhi-assets';
import {
  blankDraft, checkedJob, draftFromJob, jobPath, ratios, readStudio, studioApi, submissionId, submitStudio, validateReferences,
  type StudioDraft, type StudioJob, type StudioSettings,
} from './image-studio-data';
import { StudioHistory, StudioResults } from './image-studio-results';
import './image-generation.css';

function Reference({ file, index, disabled, remove }: { file: File; index: number; disabled: boolean; remove: () => void }) {
  const [src, setSrc] = useState('');
  useEffect(() => {
    const url = URL.createObjectURL(file); setSrc(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return <div className="is-reference">
    {src && <img src={src} alt={'参考图 ' + (index + 1)} title={file.name} />}
    <button type="button" disabled={disabled} aria-label={'移除参考图 ' + (index + 1)} onClick={remove}><CloseOutlined /></button>
  </div>;
}

function Choices({ label, choices, value, onChange, disabled, shapes }: {
  label: string; choices: string[]; value: string; onChange: (v: string) => void; disabled: boolean; shapes?: boolean;
}) {
  return <div className="is-field">
    <strong>{label}</strong>
    <div className={'is-options' + (shapes ? ' is-ratios' : '')} role="radiogroup" aria-label={label}>
      {choices.map(choice => {
        const [w, h] = choice.split(':').map(Number);
        return <label key={choice}>
          <input type="radio" name={label} value={choice} checked={choice === value} disabled={disabled}
            onChange={() => onChange(choice)} />
          {shapes && <span aria-hidden><i style={{ width: 22 * w / Math.max(w, h), height: 22 * h / Math.max(w, h) }} /></span>}
          {choice}
        </label>;
      })}
    </div>
  </div>;
}

export default function ImageGeneration({ data }: { data: ApiData }) {
  const { message, modal } = App.useApp();
  const [draft, setDraft] = useState<StudioDraft>(blankDraft);
  const [files, setFiles] = useState<File[]>([]);
  const [jobs, setJobs] = useState<StudioJob[]>([]);
  const [max, setMax] = useState(20);
  const [current, setCurrent] = useState('');
  const [settings, setSettings] = useState<StudioSettings>();
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [reading, setReading] = useState(false);
  const [failure, setFailure] = useState('');
  const [statusError, setStatusError] = useState('');
  const [history, setHistory] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const upload = useRef<HTMLInputElement>(null);
  const retryId = useRef('');
  const submitting = useRef(false);
  const hydrated = useRef(false);
  const active = jobs.find(job => job.running);
  const id = active?.id;
  const job = active || jobs.find(item => item.id === current);
  const busy = sending || !!active || reading;
  const allowRefs = settings?.references !== false || !settings?.configured;

  useEffect(() => {
    if (location.pathname === '/image-generation-test') {
      window.history.replaceState(window.history.state, '', '/image-studio' + location.search + location.hash);
      document.title = 'AI 生图台 · 云智课件';
    }
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setStatusError('');
    const lookup = retryId.current;
    void readStudio(controller.signal, lookup).then(({ settings, jobs, maxBatches, recoveredId }) => {
      if (controller.signal.aborted) return;
      setJobs(jobs); setSettings(settings); setMax(maxBatches);
      if (jobs.length) {
        const recent = jobs.find(item => item.running) || jobs[0];
        if (lookup && lookup === retryId.current && jobs.some(item => item.id === recoveredId)) {
          setCurrent(recoveredId!); setFailure(''); retryId.current = '';
          message.success('已找回本次生成记录。');
        } else if (!hydrated.current || recent.running) setCurrent(recent.id);
        else setCurrent(old => old && !jobs.some(item => item.id === old) ? recent.id : old);
        if (!hydrated.current) setDraft(old => old.prompt ? old : draftFromJob(recent));
      } else setCurrent('');
      hydrated.current = true;
    }).catch(e => {
      if (!controller.signal.aborted) setStatusError(e.message || '暂时无法读取生图台状态。');
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refresh]);

  function updateJob(next: StudioJob) {
    setCurrent(next.id);
    setJobs(list => [next, ...list.filter(item => item.id !== next.id)]);
  }
  useEffect(() => {
    if (!id || loading) return;
    const controller = new AbortController();
    let timer: number;
    async function poll(key: string) {
      let delay = 1400;
      try {
        const result = checkedJob(await request(jobPath(key), 'GET', undefined, controller.signal));
        if (controller.signal.aborted || result.id !== key) return;
        updateJob(result); setStatusError('');
        if (!result.running) return;
      } catch {
        if (controller.signal.aborted) return;
        setStatusError('进度连接暂时中断，正在重新连接。请勿重复提交。'); delay = 4500;
      }
      timer = window.setTimeout(() => void poll(key), delay);
    }
    timer = window.setTimeout(() => void poll(id), 750);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [id, loading, refresh]);

  function change(patch: Partial<StudioDraft>) {
    retryId.current = ''; setFailure(''); setDraft(old => ({ ...old, ...patch }));
  }
  function replaceFiles(next: File[]) {
    retryId.current = ''; setFiles(next); setFailure('');
  }
  async function appendFiles(incoming: File[]) {
    if (!incoming.length || busy) return;
    setReading(true);
    try {
      const next = [...files, ...incoming]; await validateReferences(next); replaceFiles(next);
    } finally { setReading(false); }
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || submitting.current || loading || statusError || !settings?.configured) return;
    if (!draft.prompt.trim()) { setFailure('请填写正向提示词，描述想要的画面。'); return; }
    if (!settings.references && files.length) { setFailure('当前绘图服务仅支持文字生成，请先移除参考图。'); return; }
    submitting.current = true; setSending(true); setFailure('');
    try {
      retryId.current ||= submissionId();
      const item = await submitStudio(draft, files, retryId.current);
      retryId.current = ''; updateJob(item);
      if (matchMedia('(max-width: 850px)').matches) document.getElementById('studio-output')?.scrollIntoView({ block: 'start' });
    } catch (e) {
      setFailure(e instanceof TypeError ? '提交连接中断，请先刷新进度。原样重试会核对已有记录。' : (e as Error).message);
    } finally { submitting.current = false; setSending(false); }
  }
  async function continueFrom(url: string) {
    if (!job || busy) return;
    if (files.length && !await modal.confirm({ title: '用这张结果替换当前参考图？',
      content: '只替换本次输入，不会修改原有图片。', okText: '替换', cancelText: '取消' })) return;
    setReading(true);
    try {
      const file = await pictureFile(url, '生图结果');
      await validateReferences([file]);
      replaceFiles([file]); change({ ...draftFromJob(job), count: 1 });
      message.success('已作为参考图，请补充修改要求。');
      requestAnimationFrame(() => document.getElementById('studio-prompt')?.focus());
    } finally { setReading(false); }
  }
  async function remove(key?: string) {
    await request(key ? jobPath(key) : studioApi + '/jobs', 'DELETE');
    const next = key ? jobs.filter(item => item.id !== key) : [];
    setJobs(next);
    if (!key || current === key) setCurrent(next[0]?.id || '');
    retryId.current = '';
    message.success('已删除生成记录，图床素材不受影响。');
  }
  function choose(item: StudioJob) {
    setHistory(false); setCurrent(item.id); change(draftFromJob(item)); replaceFiles([]);
    if (item.options.reference_count) message.info('参数已恢复，请重新添加原始参考图或选择“以图继续”。');
  }
  const styleChoices = [{ value: '', label: '跟随画面描述' }, ...(settings?.styles || []).map(style => ({
    value: style.id, label: <span className="is-style"><i style={{ background: 'linear-gradient(135deg,' + style.color + ' 50%,' + style.accent + ' 50%)' }} />{style.name}</span>,
  }))];
  return <main className="image-studio" id="appMain" aria-busy={loading}>
    <header className="is-top">
      <Button href="/dashboard" type="text" icon={<ArrowLeftOutlined />} aria-label="返回创作空间"><span>创作空间</span></Button>
      <div className="is-heading"><YunzhiIcon src={YUNZHI_ICONS.modImageGallery} size={34} /><h1>AI 生图台</h1></div>
      <div className="is-top__actions">
        <AppearanceToggle />
        <Button href="/image-gallery" icon={<PictureOutlined />} aria-label="本地图床"><span>本地图床</span></Button>
        <Button onClick={() => setHistory(true)} disabled={loading} icon={<HistoryOutlined />} aria-label="生成历史"><span>生成历史</span></Button>
      </div>
    </header>
    <div className="is-workspace">
      {statusError && <Alert type="error" showIcon title="状态加载失败" description={statusError}
        action={<Button onClick={() => setRefresh(v => v + 1)}>重试</Button>} />}
      {settings && !settings.configured && <Alert type="warning" showIcon title={settings.reason || '绘图服务暂不可用，请联系管理员。'}
        description="可以先编辑描述，或查看和下载以前生成的图片。"
        action={data.user?.is_admin && <Button href="/ai-config#image-service">系统配置</Button>} />}
      <div className="is-layout">
        <form className="is-panel is-composer" onSubmit={submit}>
          <div className="is-title"><h2>画面设置</h2><Button type="link" disabled={busy} onClick={() => {
            change(blankDraft); replaceFiles([]); setCurrent('');
          }}>重置输入</Button></div>
          <div className="is-field">
            <label htmlFor="studio-prompt">正向提示词</label>
            <Input.TextArea id="studio-prompt" value={draft.prompt} rows={3} maxLength={3000} disabled={busy}
              placeholder="描述画面主体、环境、光线和构图…" onChange={e => change({ prompt: e.target.value })} />
          </div>
          <div className="is-field">
            <label htmlFor="studio-negative">负向提示词 <small>选填</small></label>
            <Input.TextArea id="studio-negative" aria-label="负向提示词" autoSize={{ minRows: 1, maxRows: 4 }} value={draft.negative_prompt} maxLength={1000} disabled={busy}
              placeholder="想要避免的内容，如杂乱背景、水印" onChange={e => change({ negative_prompt: e.target.value })} />
          </div>
          <div className="is-field">
            <div className="is-title"><strong>参考图 <small>{files.length}/4</small></strong>
              <GalleryPicker label="从图床选择" small disabled={busy || !allowRefs || files.length >= 4} studioLink={false}
                onPick={file => appendFiles([file])} /></div>
            <input ref={upload} type="file" multiple hidden aria-label="上传参考图" accept="image/jpeg,image/png,image/webp"
              disabled={busy || !allowRefs || files.length >= 4} onChange={e => {
                const incoming = Array.from(e.target.files || []); e.target.value = '';
                void appendFiles(incoming).catch(reason => setFailure(reason.message));
              }} />
            <div className="is-refs">
              {files.map((file, index) => <Reference file={file} key={index} index={index}
                disabled={busy} remove={() => replaceFiles(files.filter((_, i) => i !== index))} />)}
              {files.length < 4 && <button className="is-add" aria-label="添加参考图" type="button" disabled={busy || !allowRefs}
                onClick={() => upload.current?.click()} onDragOver={e => e.preventDefault()} onDrop={e => {
                  e.preventDefault();
                  if (!busy && allowRefs) void appendFiles(Array.from(e.dataTransfer.files)).catch(reason => setFailure(reason.message));
                }}>
                {reading ? <Spin size="small" /> : <PlusOutlined />} {!files.length && <span>点击或拖入图片</span>}
              </button>}
            </div>
            <small>{allowRefs ? 'JPG、PNG、WebP，单张不超过 12 MB，合计 24 MB。' : '当前服务仅支持文字生成，图生图需管理员启用。'}</small>
          </div>
          <Choices label="画幅比例" choices={ratios} shapes value={draft.aspect_ratio} disabled={busy}
            onChange={v => change({ aspect_ratio: v })} />
          <div className="is-specs">
            <Choices label="分辨率" choices={['1K', '2K']} value={draft.resolution} disabled={busy} onChange={v => change({ resolution: v })} />
            <Choices label="生成数量" choices={['1', '2', '3', '4']} value={String(draft.count)} disabled={busy} onChange={v => change({ count: Number(v) })} />
          </div>
          <div className="is-field"><label htmlFor="studio-style">风格预设</label>
            <Select id="studio-style" aria-label="风格预设" disabled={busy} value={draft.style} options={styleChoices}
              onChange={v => change({ style: v })} />
          </div>
          {failure && <Alert showIcon type="error" title={failure} />}
          <Button type="primary" size="large" block className="is-generate" htmlType="submit" icon={<ThunderboltOutlined />}
            loading={sending} disabled={busy || loading || !settings?.configured || !!statusError} aria-label="生成图片">
            {active ? '正在生成' : '生成 ' + draft.count + ' 张图片'}
          </Button>
          <small>绘图服务将收到描述和参考图，可能产生费用。实际尺寸以返回的图片为准。{settings?.auto_gallery && '当前服务会自动存入图床，持有链接可查看。'}</small>
        </form>
        <section className="is-panel is-results" id="studio-output" aria-label="生成结果">
          <div className="is-title"><h2>生成结果</h2>
            <Button type="text" icon={<ReloadOutlined />} aria-label="刷新进度" loading={loading} disabled={sending || reading}
              onClick={() => setRefresh(v => v + 1)}>刷新进度</Button>
          </div>
          {loading && !job ? <div className="is-wait" role="status"><Spin /> 正在读取生成记录</div> :
            <StudioResults key={job?.id} job={job} busy={busy} supportsReferences={allowRefs} onContinue={continueFrom}
              onSaved={(index, imageId) => setJobs(list => list.map(item => item.id === job?.id ? {
                ...item, results: item.results.map(row => row.index === index ? { ...row, image_id: imageId } : row),
              } : item))}
              onStop={async () => { if (id) updateJob(checkedJob(await request(jobPath(id) + '/stop', 'POST'))); }}
              onExample={text => { change({ prompt: text }); document.getElementById('studio-prompt')?.focus(); }} />}
        </section>
      </div>
    </div>
    <StudioHistory jobs={jobs} busy={busy || loading} open={history} max={max}
      onClose={() => setHistory(false)} onChoose={choose} onDelete={remove} />
  </main>;
}
