import { useEffect, useState } from 'react';
import { Alert, Button, Checkbox, Select, Space } from 'antd';
import { SoundOutlined } from '@ant-design/icons';
import { errorText, request, type ApiData } from '../api';
import type { Unit } from './eduslide';

const base = '/api/eduslide';
type Option = { id: string; name: string };
const optionItems = (options: Option[]) => options.map(o => ({ label: o.name, value: o.id }));

type Props = {
  units: Unit[]; initial?: ApiData; disabled: boolean; working: boolean;
  run: (task: () => Promise<void>) => void; back: () => void;
  submit: (options: ApiData) => Promise<void>;
};
export default function TextbookReview({ units, initial = {}, disabled, working, run, back, submit }: Props) {
  const [template, setTemplate] = useState<string>(initial.template || 'academic');
  const [style, setStyle] = useState<string>(initial.teaching_style || 'explain');
  const [video, setVideo] = useState(!!initial.video);
  const [draft, setDraft] = useState(!!initial.draft);
  const [subtitles, setSubtitles] = useState(initial.subtitles !== false);
  const [useFigures, setUseFigures] = useState(initial.use_figures !== false);
  const [voice, setVoice] = useState<string>(initial.voice || '茉莉');
  const [voices, setVoices] = useState<Option[]>([]);
  const [templates, setTemplates] = useState<Option[]>([]);
  const [audio, setAudio] = useState('');
  const [capabilities, setCapabilities] = useState<ApiData>({});
  const [error, setError] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const get = (url: string) => request(base + url, 'GET', undefined, controller.signal);
    setError('');
    void Promise.all([get('/creation-options'), get('/status')]).then(([options, status]) => {
      if (controller.signal.aborted) return;
      setTemplates(options.templates); setVoices(options.voices.mimo); setCapabilities(status); setLoaded(true);
    }).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [revision]);
  useEffect(() => () => { if (audio) URL.revokeObjectURL(audio); }, [audio]);
  async function preview() {
    const response = await fetch(base + '/voice-preview', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ voice }) });
    if (!response.ok) throw new Error(errorText((await response.json()).detail));
    setAudio(URL.createObjectURL(await response.blob()));
  }
  const generate = () => submit({ units, template, teaching_style: style, subtitles, draft,
    video: video && capabilities.tts?.configured !== false, tts: { voice }, use_figures: useFigures });
  return <>
    <section className="book-panel">
      <div className="book-line"><h3>本次生成 {units.length} 节课</h3><Button disabled={working} onClick={back}>返回编排</Button></div>
      <ol className="book-summary">{units.map((u, i) => <li key={i}>{u.title} · 第 {u.start}–{u.end} 页</li>)}</ol>
    </section>
    <section className="book-panel">
      <h3>生成设置</h3>
      {error && <Alert type="error" title={error} action={<Button onClick={() => setRevision(n => n + 1)}>重新加载</Button>} />}
            <Space wrap><Select aria-label="课件模板" value={template} options={optionItems(templates)} onChange={setTemplate} />
              <Select aria-label="教学方式" value={style} onChange={setStyle} options={[{ value: 'explain', label: '知识讲解' }, { value: 'case', label: '案例教学' }, { value: 'socratic', label: '启发式提问' }]} />
              <Checkbox checked={useFigures} onChange={e => setUseFigures(e.target.checked)}>使用原书插图</Checkbox>
              <Checkbox checked={draft} onChange={e => setDraft(e.target.checked)}>本地草稿</Checkbox>
              {capabilities.tts?.configured !== false &&
                <Checkbox checked={video} onChange={e => setVideo(e.target.checked)}>同时生成配音视频</Checkbox>}
            </Space>
            {capabilities.llm?.configured === false && !draft && <Alert type="info" title="智能编写暂未启用，可勾选本地草稿直接生成课件。" />}
            {capabilities.tts?.configured === false && <Alert type="info" showIcon title="教材批量配音未启用"
              description="课件和逐页讲稿可正常生成。完成后点击课次旁的「转视频」，即可在视频制作选择配音和讲师。" />}
            {video && capabilities.tts?.configured !== false && <Space wrap><Select aria-label="配音音色" value={voice} options={optionItems(voices)} onChange={v => { setVoice(v); setAudio(''); }} />
              <Button disabled={working} icon={<SoundOutlined />} onClick={() => run(preview)}>试听</Button>
              <Checkbox checked={subtitles} onChange={e => setSubtitles(e.target.checked)}>生成字幕</Checkbox>
              {audio && <audio controls autoPlay src={audio} />}</Space>}
      <p className="subtle">{draft ? '本地草稿不调用智能编写。' : '确认生成后将使用智能编写，可能产生费用。'}{video && capabilities.tts?.configured !== false && '配音可能另行计费。'}</p>
      <Button type="primary" size="large" loading={working} disabled={!loaded || disabled || !units.length || (!draft && capabilities.llm?.configured === false)}
        onClick={() => run(generate)}>生成选中的 {units.length} 节课</Button>
    </section>
  </>;
}
