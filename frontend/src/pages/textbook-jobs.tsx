import { useEffect, useState } from 'react';
import { Alert, Button, Empty, Image, Progress, Select, Space, Spin } from 'antd';
import { request, type ApiData } from '../api';
import type { Unit } from './eduslide';
import '../components/ambient-wizard.css';
import './eduslide.css';

const booksApi = '/api/eduslide/projects';
const active = (status: string) => ['queued', 'running'].includes(status);
type Result = { title: string; slides: number; seconds: number; pptx: string; script: string; plan: string; video: string; subtitles: string; preview: string; project_id?: string; warning?: string; registration_error?: string };
export type Job = { recoverable_lesson?: number; units?: Unit[]; options?: ApiData; id: string; project_id: string; status: string; done: number; total: number; message: string; results: Result[]; archive?: string; cancel_requested: boolean };
export function JobOutput({ job, onRefresh, run, working }: { job: Job; onRefresh: () => void; run: (task: () => Promise<void>) => void; working: boolean }) {
  const api = booksApi + '/' + job.project_id + '/jobs/' + job.id;
  return <div className="book-output" aria-live="polite">
    <div className="book-line"><strong>{job.message || '正在准备'}</strong>
      {active(job.status) && <Button disabled={job.cancel_requested || working} danger onClick={() => run(async () => { await request(api + '/cancel', 'POST'); onRefresh(); })}>{job.cancel_requested ? '取消中' : '取消任务'}</Button>}
      {job.archive && <Button href={job.archive}>下载整套课程</Button>}
    </div>
    <span>完成 {job.done} / {job.total} 课</span>
    {job.recoverable_lesson && <Alert type="info" showIcon title={'第 ' + job.recoverable_lesson + ' 课已有完整讲稿'}
      description="使用已保存的讲稿和插图恢复 PPTX，不会调用模型、生成配音或重做其他课次。"
      action={<Button loading={working} onClick={() => run(async () => {
        await request(api + '/recover/' + job.recoverable_lesson, 'POST'); onRefresh();
      })}>从讲稿恢复课件</Button>} />}
    {!active(job.status) && !job.recoverable_lesson && job.done < job.total && job.units?.length === job.total &&
      <Button href={'/eduslide?project=' + encodeURIComponent(job.project_id) + '&retry=' + encodeURIComponent(job.id)}>核对剩余 {job.total - job.done} 课</Button>}
    <Progress percent={Math.round(100 * job.done / Math.max(job.total, 1))} status={job.status === 'failed' ? 'exception' : active(job.status) ? 'active' : undefined} />
    {job.results.map((result, i) => <article className="book-result" key={i}>
      <Image width={144} src={result.preview} alt={result.title + ' 封面'} />
      <div><strong>{result.title}</strong> <span className="subtle">{result.slides} 页{result.seconds > 0 && ' · ' + result.seconds + ' 秒'}</span>
        {result.warning && <p>{result.warning}</p>}{result.registration_error && <p>{result.registration_error}</p>}
        <div><Space wrap size={4}>
          {result.project_id && <>
            <Button type="primary" size="small" href={'/projects/' + result.project_id + '/edit'}>编辑课件</Button>
            <Button size="small" href={'/video-studio?source=landppt&project=' + result.project_id}>转视频</Button>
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

export default function TextbookJobs() {
  const params = new URLSearchParams(location.search);
  const project = params.get('project') || '';
  const url = booksApi + '/' + encodeURIComponent(project);
  const [book, setBook] = useState<{ name: string; jobs: string[] }>();
  const [id, setId] = useState(params.get('job') || '');
  const [job, setJob] = useState<Job>();
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const refresh = () => setRevision(v => v + 1);
  function run(task: () => Promise<void>) {
    if (working) return;
    setWorking(true); setError('');
    void task().catch(e => setError(e.message)).finally(() => setWorking(false));
  }
  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    async function load() {
      if (!project) throw new Error('请先选择教材。');
      const data = await request(url, 'GET', undefined, controller.signal);
      if (controller.signal.aborted) return;
      setBook(data as typeof book);
      const target = id || data.jobs.at(-1);
      if (!target) return;
      if (!data.jobs.includes(target)) throw new Error('所选任务不存在或无权访问。');
      const check = async () => {
        const current = await request(url + '/jobs/' + encodeURIComponent(target), 'GET', undefined, controller.signal) as Job;
        if (controller.signal.aborted) return;
        setJob(current);
        if (active(current.status)) timer = window.setTimeout(() => void check().catch(report), 2000);
      };
      await check();
    }
    const report = (e: Error) => { if (!controller.signal.aborted) setError(e.message); };
    setError(''); void load().catch(report);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [url, id, revision]);
  return <div className="book-workspace ac-wizard-wrap">
    <div className="ac-ambient-bg" aria-hidden="true">
      <div className="ac-ambient-blob ac-ambient-blob--blue" />
      <div className="ac-ambient-blob ac-ambient-blob--pink" />
      <div className="ac-ambient-blob ac-ambient-blob--purple" />
      <div className="ac-glass-ring ac-glass-ring--left" />
      <div className="ac-glass-ring ac-glass-ring--right" />
    </div>
    <div className="book-line"><div><h1>生成记录</h1><span>{book?.name}</span></div>
      <Space wrap><Button href={project ? '/eduslide?project=' + encodeURIComponent(project) : '/library/textbooks'}>返回教材</Button>
        <Button onClick={refresh} disabled={working}>刷新记录</Button></Space></div>
    {error && <Alert type="error" title={error} showIcon />}
    {book && book.jobs.length > 0 && <section className="book-panel">
      <Select aria-label="选择生成任务" value={id || book.jobs.at(-1)} disabled={working} onChange={next => {
        setId(next); setJob(undefined);
        const target = new URL(location.href); target.searchParams.set('job', next);
        history.replaceState(history.state, '', target);
      }} options={book.jobs.map((value, i) => ({ value, label: '第 ' + (i + 1) + ' 次生成' })).reverse()} />
      {job && <JobOutput key={job.id} job={job} working={working} run={run} onRefresh={refresh} />}
    </section>}
    {book && !book.jobs.length && <Empty description="这本教材还没有生成记录" />}
    {!error && !job && !!(book?.jobs.length ?? 1) && <Spin />}
  </div>;
}
