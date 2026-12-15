import { useEffect, useState } from 'react';
import { Alert, App, Button, Card, Popconfirm, Progress, Space, Tag } from 'antd';
import { DeleteOutlined, DownloadOutlined, PlayCircleOutlined, ReloadOutlined, ShareAltOutlined, StopOutlined } from '@ant-design/icons';
import { request } from '../../api';
import type { Waypoint } from './PointerEditor';
import { useMediaPreview } from './use-media-preview';

export type SourceMode = 'landppt' | 'banana' | 'custom';

interface DHJobPage {
  slide_id?: string;
  script?: string;
  waypoints?: Waypoint[];
  position: number;
  slide_index?: number;
  title: string;
  status: string;
  detail?: string | null;
  duration?: number | null;
  video_url?: string | null;
}

export interface DHJobItem {
  id: string;
  source_type: SourceMode;
  source_project_id?: string | null;
  title: string;
  status: string;
  avatar_id: string;
  voice_id: string;
  options?: {
    source_version?: number;
    speech_rate?: number;
    background?: 'green' | 'original';
    subtitles?: boolean;
    presenter_mode?: 'realtime_dh' | 'fast_2d' | string;
    fast_2d_avatar?: string;
    edge_fallback?: string;
    pointer_enabled?: boolean;
    pointer_shape?: string;
    pointer_color?: string;
  };
  finished: number;
  total: number;
  output_filename?: string | null;
  video_url?: string | null;
  error?: string | null;
  cancel_requested: boolean;
  pages: DHJobPage[];
  created_at: number;
}

const STATUS_LABELS: Record<string, { text: string; color: string }> = {
  queued: { text: '排队中', color: 'default' },
  running: { text: '生成中', color: 'processing' },
  submitting: { text: '提交中', color: 'processing' },
  rendering: { text: '口播渲染中', color: 'processing' },
  completed: { text: '已完成', color: 'success' },
  partial: { text: '部分完成', color: 'warning' },
  failed: { text: '失败', color: 'error' },
  cancelled: { text: '已取消', color: 'default' },
};

function jobActive(job: DHJobItem): boolean {
  return job.status === 'queued' || job.status === 'running';
}


export default function VideoTask({ job, onUpdate, onDelete }: {
  job: DHJobItem;
  onUpdate: (job: DHJobItem) => void;
  onDelete: () => void;
}) {
  const { message } = App.useApp();
  const { preview, openVideoPlayerModal } = useMediaPreview();
  const [pollError, setPollError] = useState(false);
  const [acting, setActing] = useState(false);
  const endpoint = '/api/digital-human/jobs/' + encodeURIComponent(job.id);

  // Only the active task is live here. History and search belong to the video library.
  useEffect(() => {
    if (acting || !jobActive(job)) return;
    const controller = new AbortController();
    let timer: number;
    const check = async () => {
      try {
        const data = await request(endpoint, 'GET', undefined, controller.signal);
        if (!controller.signal.aborted) {
          setPollError(false);
          onUpdate(data.job);
        }
      } catch {
        if (!controller.signal.aborted) setPollError(true);
      }
      if (!controller.signal.aborted) timer = window.setTimeout(check, 2400);
    };
    timer = window.setTimeout(check, 2400);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [acting, endpoint, job.status, onUpdate]);

  const handleJobAction = async (action: 'retry' | 'cancel' | 'delete') => {
    if (acting) return;
    setActing(true);
    try {
      if (action === 'delete') {
        await request(endpoint, 'DELETE');
        onDelete();
        message.success('任务已删除');
      } else {
        const result = await request(endpoint + '/' + action, 'POST', {});
        onUpdate(result.job);
        setPollError(false);
        message.info(action === 'retry' ? '已重试未完成页（已完成片段自动复用）' : '已请求取消任务');
      }
    } catch (err) {
      message.error((err as Error).message || '操作失败');
    } finally {
      setActing(false);
    }
  };

  const st = STATUS_LABELS[job.status] || { text: job.status, color: 'default' };
  const pct = job.total > 0 ? Math.round((job.finished / job.total) * 100) : 0;
  return <>
    <Card
      key={job.id}
      className="dh-current-job"
      size="small"
      title={
        <Space size={6} wrap>
          <span>{job.title}</span>
          <Tag color={job.options?.presenter_mode === 'fast_2d' ? 'cyan' : 'purple'} style={{ margin: 0 }}>
            {job.options?.presenter_mode === 'fast_2d' ? '轻量 2D' : '真人演播室'}
          </Tag>
          {job.options?.pointer_enabled && (
            <Tag color="geekblue" style={{ margin: 0 }}>
              智能指针
            </Tag>
          )}
        </Space>
      }
      extra={<Tag color={st.color}>{st.text}</Tag>}
    >
      {pollError && <Alert type="warning" title="进度暂时未更新，正在重试。" />}
      <Progress percent={pct} status={job.status === 'failed' ? 'exception' : jobActive(job) ? 'active' : undefined} />
      <div style={{ fontSize: 12, color: 'var(--lp-secondary)', marginBottom: 6 }}>
        已完成 {job.finished} / {job.total} 页 · {new Date(job.created_at * 1000).toLocaleString('zh-CN')}
      </div>
      {job.error && <Alert type="error" title={job.error} style={{ marginBottom: 8 }} />}

      <details className="dh-job-details">
        <summary>逐页进度与预览</summary>
        <div className="dh-job-pages">
          {job.pages.map(pg => {
            const pst = STATUS_LABELS[pg.status] || { text: pg.status, color: 'default' };
            return (
              <div key={pg.position} className="dh-job-page-row">
                <span>
                  第 {pg.position} 页 · {pg.title}
                  {pg.duration ? ` (${pg.duration}s)` : ''}
                  {pg.detail ? ` · ${pg.detail}` : ''}
                </span>
                <Space size={6}>
                  <Tag color={pst.color} style={{ margin: 0 }}>
                    {pst.text}
                  </Tag>
                  {pg.video_url && (
                    <Button
                      size="small"
                      type="link"
                      style={{ padding: 0 }}
                      onClick={() => openVideoPlayerModal(`${job.title} · 第 ${pg.position} 页`, pg.video_url!)}
                    >
                      播放
                    </Button>
                  )}
                </Space>
              </div>
            );
          })}
        </div>
      </details>
      <Space wrap size={8} style={{ marginTop: 10 }}>
        {job.video_url && (
          <>
            <Button
              size="small"
              type="primary"
              icon={<PlayCircleOutlined />}
              onClick={() => openVideoPlayerModal(job.title, job.video_url!)}
            >
              播放成片
            </Button>
            <Button size="small" icon={<DownloadOutlined />} href={`${job.video_url}?download=true`}>
              下载 MP4
            </Button>
            <Button
              size="small"
              icon={<ShareAltOutlined />}
              href={`/distribution?kind=video&id=${encodeURIComponent(job.id)}`}
            >
              分享与水印
            </Button>
          </>
        )}
        {(job.status === 'failed' || job.status === 'partial' || job.status === 'cancelled') && (
          <Button size="small" icon={<ReloadOutlined />} disabled={acting} onClick={() => void handleJobAction('retry')}>
            继续未完成页
          </Button>
        )}
        {jobActive(job) && !job.cancel_requested && (
          <Button size="small" danger icon={<StopOutlined />} disabled={acting} onClick={() => void handleJobAction('cancel')}>
            取消任务
          </Button>
        )}
        {!jobActive(job) && (
          <Popconfirm title="删除该视频任务及成片？" onConfirm={() => void handleJobAction('delete')}>
            <Button size="small" aria-label="删除视频任务" type="text" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        )}
      </Space>
    </Card>
    {preview}
  </>;
}
